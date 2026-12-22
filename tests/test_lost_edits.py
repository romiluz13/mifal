"""An install, a rollback and a recovery keep every edit they find in the way, in a disposable HOME."""

import hashlib
import json
import shutil
import unittest
from pathlib import Path

from support import Sandbox, snapshot

# The command line entry, with one edit made after planning and before the journal's first step.
LATE = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
from mifal import cli, journal
real, edit = journal.run, sys.argv.pop(1)
def run(plan, out, **kw):
    exec(edit, {"Path": Path, "plan": plan})
    return real(plan, out, **kw)
journal.run = run
sys.exit(cli.main(sys.argv[1:]))
"""


def edit_block(rules):
    lines = rules.read_text().split("\n")
    lines.insert(next(i for i, line in enumerate(lines) if "mifal:begin" in line) + 1, "my line")
    rules.write_text("\n".join(lines))


class Late(Sandbox):
    def late_install(self, edit, *args):
        result = self.run_cmd(self.fakebin / "python3", "-B", "-c", LATE, self.clone / "lib", edit, "install", *args,
                              check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def assert_kept(self, out, shown):
        self.assertRegex(out, rf"install failed \({shown} [^)]*Mifal kept it[^)]*run the command again")

    def claude(self, text=None):
        self.harness_fakes("claude")
        (self.home / ".claude").mkdir()
        rules = self.home / ".claude/CLAUDE.md"
        if text is not None:
            rules.write_text(text)
        return rules


class BetweenPlanningAndWriting(Late):
    def test_a_line_added_to_a_rules_file_is_kept(self):
        rules = self.claude("my rules\n")
        out = self.late_install(f"Path({str(rules)!r}).write_text('my rules\\nlate line\\n')")
        self.assertEqual(rules.read_text(), "my rules\nlate line\n")
        self.assert_kept(out, str(rules))
        self.assertFalse((self.home / ".agents/mifal").exists())

    def test_a_rules_file_created_meanwhile_is_kept(self):
        rules = self.claude()
        out = self.late_install(f"Path({str(rules)!r}).write_text('new rules\\n')")
        self.assertEqual(rules.read_text(), "new rules\n")
        self.assert_kept(out, str(rules))

    def test_a_file_created_where_mifal_would_write_one_is_kept(self):
        self.install()
        self.release("9.9.9", **{"new.md": "from the release\n"})
        mine = self.home / ".agents/skills/grilling/new.md"
        before = snapshot(self.home)
        out = self.late_install(f"Path({str(mine)!r}).write_text('mine\\n')")
        self.assertEqual(mine.read_text(), "mine\n")
        self.assert_kept(out, str(mine))
        self.assertEqual(set(snapshot(self.home)) - set(before), {".agents/skills/grilling/new.md"})

    def test_an_installed_file_edited_before_an_upgrade_moves_it_is_kept(self):
        for name, text in (("replaced", "grilling 0.2.0\n"), ("removed", None)):
            with self.subTest(name):
                self.setUp()
                self.release("0.1.1", **{"old.md": "only in 0.1.1\n"})
                self.install()
                self.release("0.2.0", **{"old.md": text})
                mine = self.home / ".agents/skills/grilling/old.md"
                before = snapshot(self.home)
                out = self.late_install(f"Path({str(mine)!r}).write_text('mine now\\n')")
                self.assertEqual(mine.read_text(), "mine now\n")
                self.assert_kept(out, str(mine))
                after = snapshot(self.home)
                del before[".agents/skills/grilling/old.md"], after[".agents/skills/grilling/old.md"]
                self.assertEqual(after, before)

    def test_a_file_put_where_mifal_would_make_a_folder_is_kept(self):
        self.claude()
        mine = self.home / ".claude/skills"
        out = self.late_install(f"Path({str(mine)!r}).write_text('mine\\n')")
        self.assertEqual(mine.read_text(), "mine\n")
        self.assert_kept(out, str(mine))

    def linked_codex_home(self):
        (self.home / ".ai").mkdir()
        (self.home / ".ai/AGENTS.md").write_text("shared\n")
        root = self.home / ".codex-work"
        root.mkdir()
        (root / "AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
        return root

    def test_a_config_created_before_mifal_writes_its_key_is_kept(self):
        root = self.linked_codex_home()
        config = root / "config.toml"
        out = self.late_install(f"Path({str(config)!r}).write_text('model = \"y\"\\n')", "--home", f"codex={root}")
        self.assertEqual(config.read_text(), 'model = "y"\n')
        self.assert_kept(out, str(config))

    def test_hooks_added_after_mifal_read_them_stop_the_key(self):
        root = self.linked_codex_home()
        hooks = root / "hooks.json"
        out = self.late_install(f"Path({str(hooks)!r}).write_text('{{}}\\n')", "--home", f"codex={root}")
        self.assertEqual(hooks.read_text(), "{}\n")
        self.assertFalse((root / "config.toml").exists())
        self.assert_kept(out, str(hooks))

    def test_a_file_put_where_mifal_would_link_is_kept(self):
        mine = self.home / ".local/bin/mifal"
        mine.parent.mkdir(parents=True)
        out = self.late_install(f"Path({str(mine)!r}).write_text('mine\\n')")
        self.assertEqual(mine.read_text(), "mine\n")
        self.assert_kept(out, str(mine))

    def test_a_file_put_in_a_folder_mifal_would_remove_is_kept(self):
        extra = self.clone / "skills/grilling/gone"
        extra.mkdir()
        (extra / "a.md").write_text("a\n")
        self.release("0.1.1")
        self.install()
        (extra / "a.md").unlink()
        extra.rmdir()
        self.release("0.2.0")
        folder = self.home / ".agents/skills/grilling/gone"
        out = self.late_install(f"Path({str(folder / 'mine.md')!r}).write_text('mine\\n')")
        self.assertEqual((folder / "mine.md").read_text(), "mine\n")
        self.assert_kept(out, str(folder))

    def folder_becomes_a_file(self):
        """Installed with skills/grilling/ref/deep/a.md and ref/b.md; the clone now ships a file skills/grilling/ref."""
        folder = self.clone / "skills/grilling/ref"
        (folder / "deep").mkdir(parents=True)
        (folder / "deep/a.md").write_text("a\n")
        (folder / "b.md").write_text("b\n")
        self.release("0.1.1")
        self.install()
        shutil.rmtree(folder)
        self.release("0.2.0", ref="now a file\n")
        return self.home / ".agents/skills/grilling/ref"

    def test_a_folder_of_mifals_own_files_that_becomes_a_file_upgrades(self):
        installed = self.folder_becomes_a_file()
        old = snapshot(self.home)
        for point in ("after-backup", "before-publication"):
            result = self.install(check=False, MIFAL_TEST_FAIL_AT=point)
            self.assertEqual(snapshot(self.home), old, result.stdout)
        self.install()
        self.assertEqual(installed.read_text(), "now a file\n")

    def test_a_folder_that_becomes_a_file_is_refused_naming_your_file_in_it(self):
        for name, mine in (("added", "deep/mine.md"), ("edited", "b.md")):
            with self.subTest(name):
                self.setUp()
                installed = self.folder_becomes_a_file()
                (installed / mine).write_text("mine\n")
                before = snapshot(self.home)
                result = self.install(check=False)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f"~/.agents/skills/grilling/ref/{mine}", result.stdout)
                self.assertIn("Nothing was written.", result.stdout)
                self.assertEqual(snapshot(self.home), before)
                self.install("--overwrite-edits")
                self.assertEqual(installed.read_text(), "now a file\n")
                [saved] = list((self.home / ".agents/mifal-saved").rglob(Path(mine).name))
                self.assertEqual(saved.read_text(), "mine\n")

    def test_a_file_put_in_that_folder_after_planning_is_kept(self):
        installed = self.folder_becomes_a_file()
        out = self.late_install(f"Path({str(installed / 'mine.md')!r}).write_text('mine\\n')")
        self.assertEqual((installed / "mine.md").read_text(), "mine\n")
        self.assert_kept(out, str(installed))

    def test_a_saved_copy_is_never_written_over(self):
        for op, key in (("move", "to"), ("copy", "to")):
            with self.subTest(op=op):
                self.setUp()
                rules = self.claude("my rules\n")
                self.install()
                skill = self.home / ".agents/skills/grilling/SKILL.md"
                skill.write_text("edited skill\n")
                edit_block(rules)
                self.release("9.9.9")
                record = self.root / "dest"
                self.late_install(
                    f"dest = Path(next(s.op[{key!r}] for s in plan.steps if s.op['op'] == {op!r} "
                    "and s.op.get('why') == 'save'))\n"
                    "dest.parent.mkdir(parents=True, exist_ok=True)\ndest.write_text('an earlier copy\\n')\n"
                    f"Path({str(record)!r}).write_text(str(dest))", "--overwrite-edits")
                self.assertEqual(Path(record.read_text()).read_text(), "an earlier copy\n")
                self.assertEqual(skill.read_text(), "edited skill\n")
                self.assertIn("my line", rules.read_text())

    def test_a_config_edited_before_its_backup_is_copied_leaves_no_stray_copy(self):
        (self.home / ".ai").mkdir()
        (self.home / ".ai/AGENTS.md").write_text("shared\n")
        root = self.home / ".codex-work"
        root.mkdir()
        (root / "AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
        config = root / "config.toml"
        config.write_text('model = "x"\n')
        out = self.late_install(f"Path({str(config)!r}).write_text('model = \"y\"\\n')", "--home", f"codex={root}")
        self.assertEqual(config.read_text(), 'model = "y"\n')
        self.assert_kept(out, str(config))
        self.assertFalse((self.home / ".agents/mifal").exists())


class Rollback(Sandbox):
    def crash(self, *args):
        result = self.install(*args, check=False, MIFAL_TEST_FAIL_AT="before-publication:exit")
        self.assertEqual(result.returncode, 70, result.stdout + result.stderr)
        self.assertEqual(self.manifest()["state"], "installing")

    def copies(self):
        return [Path(s["to"]) for s in self.manifest()["steps"] if s["op"] == "copy"]

    def recover(self, copy, mine):
        result = self.clone_mifal("uninstall")
        self.assertEqual(copy.read_text(), mine)
        self.assertIn(f"kept ~/{copy.relative_to(self.home)}: changed after the interrupted install", result.stdout)

    def test_recovery_puts_back_a_folder_the_interrupted_upgrade_removed(self):
        folder = self.clone / "skills/grilling/gone"
        folder.mkdir()
        (folder / "a.md").write_text("a\n")
        self.release("0.1.1")
        self.install()
        installed = snapshot(self.home)
        (folder / "a.md").unlink()
        folder.rmdir()
        self.release("0.2.0")
        self.crash()
        self.assertIn("rmdir", [s["op"] for s in self.manifest()["steps"]])
        self.assertFalse((self.home / ".agents/skills/grilling/gone").exists())
        result = self.install(check=False)
        self.assertIn("Rolled back", result.stdout, result.stdout + result.stderr)
        self.assertEqual(snapshot(self.home), installed)

    def test_an_edited_config_backup_survives_recovery(self):
        (self.home / ".ai").mkdir()
        (self.home / ".ai/AGENTS.md").write_text("shared\n")
        root = self.home / ".codex-work"
        root.mkdir()
        (root / "AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
        (root / "config.toml").write_text('model = "x"\n')
        self.crash("--home", f"codex={root}")
        [copy] = self.copies()
        copy.write_text("my notes\n")
        self.recover(copy, "my notes\n")
        self.assertEqual((root / "config.toml").read_text(), 'model = "x"\n')
        again = self.install("--home", f"codex={root}", check=False)
        self.assertIn("Move it aside and run the installer again", again.stdout + again.stderr)

    def test_an_edited_saved_rules_file_survives_recovery(self):
        self.harness_fakes("claude")
        (self.home / ".claude").mkdir()
        rules = self.home / ".claude/CLAUDE.md"
        rules.write_text("my rules\n")
        self.install()
        edit_block(rules)
        edited = rules.read_text()
        self.release("9.9.9")
        self.crash("--overwrite-edits")
        [copy] = self.copies()
        copy.write_text("reworked copy\n")
        self.recover(copy, "reworked copy\n")
        self.assertEqual(rules.read_text(), edited)

    def test_an_edit_moved_aside_by_a_released_version_is_not_deleted_with_the_journal(self):
        # v0.5.2 moved an installed file aside without checking it, so its journal folder can hold an edit.
        self.install()
        self.release("9.9.9", **{"SKILL.md": "grilling 0.2.0\n"})
        self.crash()
        skill = str(self.home / ".agents/skills/grilling/SKILL.md")
        [stash] = [Path(s["to"]) for s in self.manifest()["steps"] if s["op"] == "move" and s["from"] == skill]
        stash.write_text("my edit\n")
        Path(skill).write_text("written again\n")
        result = self.clone_mifal("uninstall")
        self.assertEqual(Path(skill).read_text(), "written again\n")
        saved = list((self.home / ".agents/mifal-saved").rglob("SKILL.md"))
        self.assertEqual([p.read_text() for p in saved], ["my edit\n"])
        self.assertIn(f"-> ~/{saved[0].relative_to(self.home)}", result.stdout)

    def test_a_journal_written_by_v0_5_2_recovers(self):
        # The record shape of v0.5.2, unchanged since: no step records what it expects to find.
        engine = self.home / ".agents/mifal"
        rules = self.home / ".claude/CLAUDE.md"
        saved = self.home / ".agents/mifal-saved/20261201T000000Z/.claude/CLAUDE.md"
        for folder in (engine / ".txn", rules.parent, saved.parent):
            folder.mkdir(parents=True)
        before, after = "edited block\n", "new block\n"
        rules.write_text(after)
        saved.write_text(before)
        (engine / ".txn/0").write_text(before)
        journal = {
            "format": 1, "state": "installing", "version": "0.5.2", "home": str(self.home), "entries": [],
            "previous": None, "pre": 0, "harnesses": {}, "folders": {}, "dependencies": {}, "source": {},
            "steps": [
                {"op": "copy", "from": str(rules), "to": str(saved), "why": "save"},
                {"op": "block", "path": str(rules), "sha256": hashlib.sha256(after.encode()).hexdigest(), "before": hashlib.sha256(before.encode()).hexdigest(),
                 "copy": str(engine / ".txn/0")},
            ],
        }
        (engine / "install-manifest.json").write_text(json.dumps(journal))
        self.clone_mifal("uninstall")
        self.assertEqual(rules.read_text(), before)
        self.assertFalse(saved.exists())
        self.assertFalse((engine / "install-manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
