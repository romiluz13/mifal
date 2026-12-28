import json
import os
import re
import shutil
import unittest
from pathlib import Path

from support import Sandbox, changed, snapshot

TIMESTAMP = re.compile(r"(backup|mifal-saved)/\d{8}T\d{6}Z")


def planned_paths(dry_run_output):
    """The paths a dry run says it will create, change or remove, relative to HOME."""
    paths = set()
    for line in dry_run_output.splitlines():
        m = re.match(r"^(create|update|remove|link|backup|save|block) (~/\S+)", line)
        if m:
            paths.add(m.group(2)[2:])
        m = re.match(r"^(?:backup|save) ~/\S+ -> (~/\S+)", line)
        if m:
            paths.add(m.group(1)[2:])
    return paths


def normalized(paths):
    return {TIMESTAMP.sub(r"\1/T", p) for p in paths}


class DryRunEqualsWrites(Sandbox):
    def test_dry_run_lists_exactly_what_install_writes(self):
        before = snapshot(self.home)
        preview = self.install("--dry-run")
        self.assertEqual(snapshot(self.home), before, "the dry run wrote something")
        self.install()
        written = changed(before, snapshot(self.home))
        self.assertTrue(written)
        self.assertEqual(normalized(planned_paths(preview.stdout)), normalized(written))


class Reinstall(Sandbox):
    def test_second_install_changes_nothing(self):
        self.install()
        before = snapshot(self.home)
        result = self.install()
        self.assertEqual(snapshot(self.home), before)
        self.assertIn("Nothing to change", result.stdout)


class Uninstall(Sandbox):
    def seed_user_home(self):
        (self.home / ".agents/skills/someone-elses-skill").mkdir(parents=True)
        (self.home / ".agents/skills/someone-elses-skill/SKILL.md").write_text("theirs\n")
        (self.home / ".zprofile").write_text("export EDITOR=vi\n")

    def test_uninstall_restores_the_home_exactly(self):
        self.seed_user_home()
        before = snapshot(self.home)
        self.install()
        self.assertNotEqual(snapshot(self.home), before)
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)

    def test_uninstall_restores_the_home_from_an_empty_start(self):
        before = snapshot(self.home)
        self.install()
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)

    def test_a_colliding_skill_is_backed_up_and_restored(self):
        theirs = self.their_grilling()
        before = snapshot(self.home)
        preview = self.install("--harness", "claude", "--dry-run")
        self.assertRegex(preview.stdout, r"backup ~/.agents/skills/grilling -> ~/.agents/mifal/backup/")
        self.install("--harness", "claude")
        self.assertNotEqual(theirs.read_text(), "a different grilling skill\n")
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)
        self.install("--harness", "claude")
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)

    def test_two_claude_homes_restore_only_the_users_link(self):
        skill = self.their_grilling().parent
        first, second = self.home / ".claude", self.home / ".claude-second"
        (first / "skills").mkdir(parents=True)
        (first / "skills/grilling").symlink_to(skill)
        second.mkdir()
        before = snapshot(self.home)
        self.install("--home", f"claude={first}", "--home", f"claude={second}")
        installed = snapshot(self.home)
        self.mifal("uninstall", "--dry-run")
        self.assertEqual(snapshot(self.home), installed)
        self.mifal("uninstall")
        self.assertEqual(os.readlink(first / "skills/grilling"), str(skill))
        self.assertFalse(os.path.lexists(second / "skills/grilling"))
        self.assertEqual(snapshot(self.home), before)

    def test_a_file_the_user_edited_is_kept(self):
        self.install()
        edited = self.home / ".agents/skills/grilling/SKILL.md"
        edited.write_text("my notes\n")
        result = self.mifal("uninstall")
        self.assertEqual(edited.read_text(), "my notes\n")
        self.assertIn("kept ~/.agents/skills/grilling/SKILL.md: changed since install", result.stdout)
        self.assertFalse((self.home / ".agents/mifal/install-manifest.json").exists())


    def test_a_file_the_user_added_inside_a_skill_survives(self):
        self.install()
        mine = self.home / ".agents/skills/grilling/mine.md"
        mine.write_text("my addition\n")
        self.assertIn("Nothing to change", self.install().stdout)
        self.mifal("uninstall")
        self.assertEqual(mine.read_text(), "my addition\n")
        self.assertFalse((self.home / ".agents/skills/grilling/SKILL.md").exists())

    def test_the_dry_run_changes_nothing(self):
        self.install()
        before = snapshot(self.home)
        result = self.mifal("uninstall", "--dry-run")
        self.assertIn("remove ~/.agents/skills/grilling/SKILL.md", result.stdout)
        self.assertEqual(snapshot(self.home), before)

    def test_uninstall_works_after_the_clone_is_deleted(self):
        before = snapshot(self.home)
        self.install()
        shutil.rmtree(self.clone)
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)


class InstallingAgentPreview(Sandbox):
    def test_the_agent_is_told_to_show_what_the_dry_run_prints_after_its_count(self):
        self.harness_fakes("codex")
        (self.home / ".codex").mkdir()
        (self.home / ".codex/AGENTS.override.md").write_text("mine\n")
        lines = self.install("--dry-run").stdout.splitlines()
        count = next(i for i, line in enumerate(lines) if line.startswith("Dry run: "))
        self.assertTrue(any(line.startswith("Not wired: Codex") for line in lines[count + 1:]), lines)
        step = (self.clone / "AGENTS.md").read_text().split("3. **Preview.**")[1].split("4. **Install.**")[0]
        self.assertIn("and every line after it", step)


class InterruptedUninstall(Sandbox):
    def setUp(self):
        super().setUp()
        journal = self.clone / "lib/mifal/journal.py"
        text = journal.read_text()
        hook = '''
_uninstall_count = [0]
def _uninstall_kill(line):
    log = os.environ.get("MIFAL_UNINSTALL_LOG")
    if log:
        with open(log, "a") as out:
            out.write(__import__("json").dumps([_uninstall_count[0], line]) + "\\n")
    if os.environ.get("MIFAL_UNINSTALL_KILL") == str(_uninstall_count[0]):
        os._exit(71)
    _uninstall_count[0] += 1
'''
        text = text.replace('FAIL_AT = "MIFAL_TEST_FAIL_AT"\n', 'FAIL_AT = "MIFAL_TEST_FAIL_AT"\n' + hook, 1)
        for signature in ("    def remove(self, path: Path, line=None):\n",
                          "    def move(self, src: Path, dst: Path, line, own: bool = False):\n",
                          "    def mkdir(self, path: Path, line):\n"):
            self.assertEqual(text.count(signature), 1)
            text = text.replace(signature, signature + '        if not self.dry_run:\n            _uninstall_kill(line)\n', 1)
        journal.write_text(text)

    def seed_links(self, shared=False):
        roots = (self.home / ".claude", self.home / ".claude-second")
        for name in ("grilling", "tdd"):
            skill = self.home / ".agents/skills" / name
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_bytes((self.clone / "skills" / name / "SKILL.md").read_bytes())
            for root in roots[:1] if shared else roots:
                (root / "skills").mkdir(parents=True, exist_ok=True)
                (root / "skills" / name).symlink_to(skill)
        if shared:
            roots[1].mkdir()
            (roots[1] / "skills").symlink_to("../.claude/skills")
        return [word for root in roots for word in ("--home", f"claude={root}")]

    def test_a_retry_reports_one_existing_folder_without_claiming_it_was_restored(self):
        flags = self.seed_links()
        self.install(*flags)
        log = self.root / "operations.jsonl"
        self.mifal("uninstall", MIFAL_UNINSTALL_LOG=str(log))
        point = next(index for index, line in map(json.loads, log.read_text().splitlines())
                     if line == "remove ~/.agents/mifal/install-manifest.json")
        self.setUp()
        flags = self.seed_links()
        before = snapshot(self.home)
        self.install(*flags)
        self.assertEqual(self.mifal("uninstall", check=False,
                                   MIFAL_UNINSTALL_KILL=str(point)).returncode, 71)
        result = self.clone_mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)
        self.assertNotIn("missing backup", result.stdout)
        lines = [line for line in result.stdout.splitlines()
                 if line.startswith("kept ~/.agents/skills/grilling")]
        self.assertEqual(lines, ["kept ~/.agents/skills/grilling: its saved copy is missing; leaving the existing path alone"])
        self.assertNotIn("restored", "\n".join(lines))

    def test_a_missing_original_and_saved_copy_are_reported(self):
        self.seed_links()
        self.install("--harness", "claude")
        backup = next(e for e in self.manifest()["entries"]
                      if e["kind"] == "backup" and e["path"].endswith("/skills/grilling"))
        shutil.rmtree(backup["backup"])
        shutil.rmtree(backup["path"])
        result = self.clone_mifal("uninstall")
        self.assertIn("missing backup", result.stdout)

    def test_every_restore_operation_and_manifest_removal_can_be_interrupted_and_rerun(self):
        self.check_interrupts(False)

    def test_shared_skills_folder_survives_every_restore_and_manifest_interrupt(self):
        self.check_interrupts(True)

    def check_interrupts(self, shared):
        flags = self.seed_links(shared)
        self.install(*flags)
        log = self.root / "operations.jsonl"
        self.mifal("uninstall", MIFAL_UNINSTALL_LOG=str(log))
        operations = [json.loads(line) for line in log.read_text().splitlines()]
        first = next(index for index, line in operations if line.startswith("restore "))
        last = next(index for index, line in operations if line == "remove ~/.agents/mifal/install-manifest.json")
        points = list(range(first, last + 1))
        self.assertGreater(len(points), 4)
        print("uninstall restore-to-Manifest kill points:", points)
        for point in points:
            with self.subTest(point=point):
                self.setUp()
                flags = self.seed_links(shared)
                before = snapshot(self.home)
                self.install(*flags)
                killed = self.mifal("uninstall", check=False, MIFAL_UNINSTALL_KILL=str(point))
                self.assertEqual(killed.returncode, 71, killed.stdout + killed.stderr)
                rerun = self.clone_mifal("uninstall")
                self.assertEqual(snapshot(self.home), before, rerun.stdout + rerun.stderr)
                print("PASS uninstall rerun kill point", point)


class StoppedUninstall(Sandbox):
    """An uninstall that stopped part-way: the installer says a second `mifal uninstall` finishes it, and it does."""

    # Runs mifal with a removal that goes wrong just after the file of that name is gone.
    STOP = """
import os, pathlib, sys
sys.path.insert(0, sys.argv[1])
from mifal import cli
real = pathlib.Path.unlink
def unlink(path, *a, **kw):
    real(path, *a, **kw)
    if path.name == "{name}":
        {how}
pathlib.Path.unlink = unlink
sys.exit(cli.main(sys.argv[2:]))
"""

    def setUp(self):
        super().setUp()
        self.harness_fakes("claude", "codex")
        for rules in (".claude/CLAUDE.md", ".codex/AGENTS.md"):
            (self.home / rules).parent.mkdir()
            (self.home / rules).write_text("my rules\n")
        self.before = snapshot(self.home)
        self.install()
        self.finish = f"{self.clone}/bin/mifal uninstall"

    def stop(self, how, *flags, name="NOTICE", lib=None):
        return self.run_cmd(self.fakebin / "python3", "-B", "-c", self.STOP.format(how=how, name=name),
                            lib or self.clone / "lib", "uninstall", *flags, check=False)

    def finished(self):
        self.clone_mifal("uninstall")
        self.assertEqual(snapshot(self.home), self.before)

    def test_after_a_killed_uninstall_the_installer_names_the_second_run_and_changes_nothing(self):
        self.assertEqual(self.stop("os._exit(70)").returncode, 70)
        half = snapshot(self.home)
        for flags in ((), ("--dry-run",), ("--overwrite-edits",)):
            with self.subTest(flags=flags):
                result = self.install(*flags, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"`{self.finish}`", result.stdout)
                self.assertEqual(snapshot(self.home), half)
        self.finished()
        self.install()

    def test_doctor_and_update_name_the_second_run_and_not_the_installer(self):
        self.stop("os._exit(70)")
        half = snapshot(self.home)
        doctor = self.clone_mifal("doctor", check=False)
        self.assertNotEqual(doctor.returncode, 0)
        self.assertIn("FAIL manifest: an uninstall was interrupted", doctor.stdout)
        self.assertIn(f"`{self.finish}`", doctor.stdout)
        self.assertNotIn("install.sh", doctor.stdout.split("interrupted", 1)[1])
        update = self.clone_mifal("update", "--yes", check=False)
        self.assertNotEqual(update.returncode, 0)
        self.assertIn(f"`{self.finish}`", update.stdout)
        self.assertEqual(snapshot(self.home), half)

    def test_an_uninstall_that_stops_on_its_own_names_the_second_run(self):
        for how in ('raise PermissionError(13, "denied", str(path))', "raise KeyboardInterrupt"):
            with self.subTest(how=how):
                result = self.stop(how)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(f"`{self.finish}`", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.finished()
                self.install()

    def test_with_the_clone_gone_the_second_run_comes_from_a_new_clone(self):
        away = self.clone.rename(self.root / "moved")
        result = self.stop('raise PermissionError(13, "denied", str(path))', lib=away / "lib")
        self.assertIn("git clone", result.stderr)
        self.assertIn("&& mifal/bin/mifal uninstall`", result.stderr)

    def test_a_stopped_uninstall_for_a_gone_disk_names_the_flag_again(self):
        result = self.stop("raise KeyboardInterrupt", "--disk-gone")
        self.assertIn(f"`{self.finish} --disk-gone`", result.stderr)

    def test_a_stop_while_an_interrupted_install_is_rolled_back_names_the_second_run(self):
        for how in ('raise PermissionError(13, "denied", str(path))', "raise KeyboardInterrupt", "os._exit(70)"):
            with self.subTest(how=how):
                self.clone_mifal("uninstall")
                crashed = self.install(check=False, MIFAL_TEST_FAIL_AT="before-publication:exit")
                self.assertEqual(crashed.returncode, 70, crashed.stdout + crashed.stderr)
                stopped = self.stop(how)
                if how.startswith("raise"):
                    self.assertIn(f"`{self.finish}", stopped.stderr)
                    self.assertNotIn("Traceback", stopped.stderr)
                half = snapshot(self.home)
                refused = self.install(check=False)
                self.assertIn(f"`{self.finish}`", refused.stdout)
                self.assertEqual(snapshot(self.home), half)
                self.finished()
                self.install()

    def test_a_stop_after_the_manifest_is_gone_does_not_ask_for_a_second_run(self):
        result = self.stop("raise KeyboardInterrupt", name="install-manifest.json")
        self.assertNotIn(self.finish, result.stderr)
        self.assertIn("only empty folders", result.stderr)
        self.install()

    def test_a_rules_file_that_is_not_utf8_any_more_does_not_stop_the_uninstall(self):
        rules = self.home / ".claude/CLAUDE.md"
        rules.write_bytes(rules.read_bytes() + b"caf\xe9\n")
        kept = rules.read_bytes()
        result = self.mifal("uninstall")
        self.assertIn("kept the Mifal block in ~/.claude/CLAUDE.md: it is not UTF-8", result.stdout)
        self.assertEqual(rules.read_bytes(), kept)
        self.assertFalse((self.home / ".agents/mifal/install-manifest.json").exists())

    def test_a_preview_of_uninstall_leaves_the_installer_free(self):
        self.mifal("uninstall", "--dry-run")
        self.assertIn("Nothing to change", self.install().stdout)


class EditProtection(Sandbox):
    def refused(self, path):
        before = snapshot(self.home)
        result = self.install(check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(path, result.stdout)
        self.assertIn("--overwrite-edits", result.stdout)
        self.assertEqual(snapshot(self.home), before)

    def test_a_reinstall_over_an_edited_file_stops_before_any_write(self):
        self.install()
        (self.home / ".agents/skills/grilling/SKILL.md").write_text("my notes\n")
        self.refused("~/.agents/skills/grilling/SKILL.md")

    def test_a_reinstall_that_reserves_a_name_you_already_use_stops_until_overwrite_edits(self):
        self.install()
        theirs = self.home / ".agents/skills/commit/SKILL.md"
        theirs.parent.mkdir(parents=True)
        theirs.write_text("my commit skill\n")
        (self.clone / "skills/commit").mkdir()
        (self.clone / "skills/commit/SKILL.md").write_text("mifal commit\n")
        self.refused("~/.agents/skills/commit")
        self.assertEqual(theirs.read_text(), "my commit skill\n")
        result = self.install("--overwrite-edits")
        self.assertRegex(result.stdout, r"backup ~/.agents/skills/commit -> ~/.agents/mifal/backup/")
        self.assertEqual(theirs.read_text(), "mifal commit\n")
        self.mifal("uninstall")
        self.assertEqual(theirs.read_text(), "my commit skill\n")

    def test_overwrite_edits_saves_a_copy_first(self):
        self.install()
        edited = self.home / ".agents/skills/grilling/SKILL.md"
        edited.write_text("my notes\n")
        preview = self.install("--overwrite-edits", "--dry-run")
        before = snapshot(self.home)
        result = self.install("--overwrite-edits")
        self.assertRegex(result.stdout, r"save ~/.agents/skills/grilling/SKILL.md -> ~/.agents/mifal-saved/")
        self.assertEqual(normalized(planned_paths(preview.stdout)), normalized(changed(before, snapshot(self.home))))
        self.assertEqual(edited.read_bytes(), (self.clone / "skills/grilling/SKILL.md").read_bytes())
        saved = list((self.home / ".agents/mifal-saved").rglob("SKILL.md"))
        self.assertEqual([p.read_text() for p in saved], ["my notes\n"])
        result = self.mifal("uninstall")
        self.assertIn("~/.agents/mifal-saved/", result.stdout)
        self.assertEqual([p.read_text() for p in saved], ["my notes\n"])

    def test_a_symlink_in_place_of_an_owned_file_is_an_edit(self):
        self.install()
        owned = self.home / ".agents/skills/grilling/SKILL.md"
        same = self.home / "same.md"
        same.write_bytes(owned.read_bytes())
        owned.unlink()
        owned.symlink_to(same)
        self.refused("~/.agents/skills/grilling/SKILL.md")
        result = self.mifal("uninstall")
        self.assertIn("kept ~/.agents/skills/grilling/SKILL.md", result.stdout)
        self.assertTrue(owned.is_symlink())

    def test_a_folder_in_place_of_an_owned_file_is_an_edit(self):
        self.install()
        owned = self.home / ".agents/skills/grilling/SKILL.md"
        owned.unlink()
        owned.mkdir()
        self.refused("~/.agents/skills/grilling/SKILL.md")


class Upgrade(Sandbox):
    def test_original_then_two_releases_then_uninstall_restores_the_original(self):
        self.their_grilling()
        original = snapshot(self.home)
        self.release("0.1.1", **{"old.md": "only in 0.1.1\n"})
        self.install()
        self.release("0.2.0", **{"old.md": None, "SKILL.md": "grilling 0.2.0\n"})
        result = self.install()
        self.assertIn("remove ~/.agents/skills/grilling/old.md", result.stdout)
        self.assertIn("update ~/.agents/skills/grilling/SKILL.md", result.stdout)
        self.assertFalse((self.home / ".agents/skills/grilling/old.md").exists())
        self.assertEqual((self.home / ".agents/skills/grilling/SKILL.md").read_text(), "grilling 0.2.0\n")
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), original)

    def test_an_edited_obsolete_file_is_kept_and_reported(self):
        self.release("0.1.1", **{"old.md": "only in 0.1.1\n"})
        self.install()
        old = self.home / ".agents/skills/grilling/old.md"
        old.write_text("I changed this\n")
        self.release("0.2.0", **{"old.md": None})
        result = self.install()
        self.assertIn("keep ~/.agents/skills/grilling/old.md", result.stdout)
        self.assertNotIn(str(old), {e["path"] for e in self.manifest()["entries"]})
        self.mifal("uninstall")
        self.assertEqual(old.read_text(), "I changed this\n")


class LinkedPool(Sandbox):
    def test_a_linked_pool_is_written_through_its_realpath(self):
        real = self.home / "shared/skills"
        real.mkdir(parents=True)
        (self.home / ".agents").mkdir()
        (self.home / ".agents/skills").symlink_to(real)
        before = snapshot(self.home)
        preview = self.install("--dry-run")
        self.assertIn("note ~/.agents/skills is a link to ~/shared/skills", preview.stdout)
        self.assertIn("create ~/shared/skills/grilling/SKILL.md", preview.stdout)
        self.install()
        self.assertEqual(normalized(planned_paths(preview.stdout)), normalized(changed(before, snapshot(self.home))))
        paths = {e["path"] for e in self.manifest()["entries"]}
        self.assertIn(str(real / "grilling/SKILL.md"), paths)
        self.assertFalse([p for p in paths if "/.agents/skills/" in p])
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)


class LeafLinks(Sandbox):
    def test_a_foreign_mifal_link_is_moved_as_the_link(self):
        tool = self.home / "tools/other-mifal"
        tool.parent.mkdir()
        tool.write_text("#!/bin/sh\necho another tool\n")
        (self.home / ".local/bin").mkdir(parents=True)
        link = self.home / ".local/bin/mifal"
        link.symlink_to(tool)
        before = snapshot(self.home)
        self.assertRegex(self.install("--dry-run").stdout, r"backup ~/.local/bin/mifal -> ~/.agents/mifal/backup/")
        self.install()
        self.assertEqual(tool.read_text(), "#!/bin/sh\necho another tool\n")
        self.assertEqual(Path(os.readlink(link)), self.home / ".agents/mifal/bin/mifal")
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)

    def test_a_skill_folder_that_is_a_link_is_moved_as_the_link(self):
        theirs = self.home / "my-skills/grilling"
        theirs.mkdir(parents=True)
        (theirs / "SKILL.md").write_text("mine\n")
        (self.home / ".agents/skills").mkdir(parents=True)
        (self.home / ".agents/skills/grilling").symlink_to(theirs)
        before = snapshot(self.home)
        self.install()
        self.assertEqual((theirs / "SKILL.md").read_text(), "mine\n")
        self.assertEqual(sorted(p.name for p in theirs.iterdir()), ["SKILL.md"])
        self.assertFalse((self.home / ".agents/skills/grilling").is_symlink())
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)

    def test_a_retargeted_owned_link_is_an_edit(self):
        self.install()
        link = self.home / ".local/bin/mifal"
        other = self.home / "other-tool"
        other.write_text("other\n")
        link.unlink()
        link.symlink_to(other)
        before = snapshot(self.home)
        result = self.install(check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("~/.local/bin/mifal: changed since Mifal wrote it", result.stdout)
        self.assertEqual(snapshot(self.home), before)
        result = self.clone_mifal("uninstall")
        self.assertIn("kept ~/.local/bin/mifal", result.stdout)
        self.assertEqual(Path(os.readlink(link)), other)


class PathHint(Sandbox):
    def test_the_hint_appears_only_when_the_bin_folder_is_off_path(self):
        bindir = str(self.home / ".local/bin")
        self.assertIn(f"Add {bindir} to your PATH", self.install().stdout)
        self.mifal("uninstall")
        on_path = self.install(PATH=":".join([bindir, str(self.fakebin), "/usr/bin", "/bin"]))
        self.assertNotIn("to your PATH", on_path.stdout)


class InstalledCommand(Sandbox):
    def test_mifal_runs_from_the_install_after_the_clone_is_deleted(self):
        self.install()
        link = self.home / ".local/bin/mifal"
        self.assertEqual(Path(os.readlink(link)), self.home / ".agents/mifal/bin/mifal")
        shutil.rmtree(self.clone)
        self.assertRegex(self.mifal("version").stdout, r"^mifal \d+\.\d+\.\d+")


if __name__ == "__main__":
    unittest.main()
