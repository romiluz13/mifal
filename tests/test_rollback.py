"""A rollback never loses a user's file: not to a failed restore, not to a kill at any file operation, and not with
the file on another filesystem than Mifal's journal. In a disposable HOME."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from support import Sandbox, snapshot

SHM = Path("/dev/shm")
MINE = {"claude": "MY CLAUDE RULES\n", "codex": "MY CODEX RULES\n", "config": 'model = "MY SETTINGS"\n',
        "skill": "MY OWN SKILL\n"}
# The command line's own recovery, killed just before its Nth file operation. It prints how many it made.
KILLED = """
import atexit, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from mifal import journal, manifest as mf
at, made = int(sys.argv[2]), [0]
def counted(real):
    def op(*args, **kw):
        made[0] += 1
        if made[0] == at:
            os._exit(70)
        return real(*args, **kw)
    return op
for name in ("remove", "rename", "replace", "link", "unlink", "mkdir", "rmdir", "symlink"):
    setattr(os, name, counted(getattr(os, name)))
h = mf.Home(Path.home())
if sys.argv[3:]:
    atexit.register(lambda: print(made[0]))
    from mifal import cli
    sys.exit(cli.main(sys.argv[3:]))
loaded = mf.load(h)
if loaded and loaded[0]["state"] == "installing":
    journal.rollback(h, loaded[0], journal.Fs(False, lambda line: None))
else:
    journal.tidy(h)
print(made[0])
"""


def other_filesystem(case):
    """A folder on another filesystem than the test HOME, or a skip."""
    if not SHM.is_dir() or os.stat(SHM).st_dev == os.stat(case.home).st_dev:
        case.skipTest("/dev/shm is not another filesystem here")
    folder = Path(tempfile.mkdtemp(prefix="mifal-test-", dir=SHM))
    case.addCleanup(shutil.rmtree, folder, True)
    return folder


class Interrupted(Sandbox):
    """A user with rules files for two agents, a config.toml and a skill of their own, and an install cut short."""

    def trim(self):
        """A small release: the sweep repeats once per file operation."""
        for skill in (self.clone / "skills").iterdir():
            if skill.name != "grilling":
                shutil.rmtree(skill)
        for name in ("tools", "third_party", "lib/mifal/__pycache__"):
            for child in (self.clone / name).glob("*"):
                if child.name != "tomli":
                    shutil.rmtree(child) if child.is_dir() else child.unlink()

    def seed(self, elsewhere=None):
        self.harness_fakes("claude", "codex")
        roots = {}
        for name in (".claude", ".codex", ".codex-work"):
            root = self.home / name
            if elsewhere:
                (elsewhere / name).mkdir()
                root.symlink_to(elsewhere / name)
            else:
                root.mkdir()
            roots[name] = root
        (roots[".claude"] / "CLAUDE.md").write_text(MINE["claude"])
        (roots[".codex"] / "AGENTS.md").write_text(MINE["codex"])
        (self.home / ".ai").mkdir()
        (self.home / ".ai/AGENTS.md").write_text("shared\n")
        (roots[".codex-work"] / "AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
        (roots[".codex-work"] / "config.toml").write_text(MINE["config"])
        skill = self.home / ".agents/skills/grilling"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(MINE["skill"])
        self.flags = ["--home", f"codex={self.home / '.codex'}", "--home", f"codex={roots['.codex-work']}",
                      "--harness", "claude", "--harness", "codex"]
        if elsewhere:
            self.flags.append("--allow-root-outside-home")
        self.elsewhere = elsewhere

    def state(self):
        """Everything of the person's, temporary files of a killed write and empty Mifal folders aside."""
        found = snapshot(self.home)
        if self.elsewhere:
            found.update({"elsewhere/" + k: v for k, v in snapshot(self.elsewhere).items()})
        return {k: v for k, v in found.items() if not k.endswith(".mifal-tmp")
                and not (v == "dir" and k.startswith(".agents") and not any(o.startswith(k + "/") for o in found))}

    def lost(self):
        texts = []
        for top in filter(None, (self.home, self.elsewhere)):
            for folder, _, files in os.walk(top):
                texts += [Path(folder, f).read_bytes() for f in files if not Path(folder, f).is_symlink()]
        return [name for name, mine in MINE.items() if not any(mine.encode() in text for text in texts)]

    def crash(self, *args):
        result = self.install(*self.flags, *args, check=False, MIFAL_TEST_FAIL_AT="before-publication:exit")
        self.assertEqual(result.returncode, 70, result.stdout + result.stderr)

    def rules(self):
        return {"claude": self.home / ".claude/CLAUDE.md", "codex": self.home / ".codex/AGENTS.md",
                "config": self.home / ".codex-work/config.toml"}


class Restore(Interrupted):
    def test_a_failed_install_restores_files_on_another_filesystem(self):
        self.seed(other_filesystem(self))
        before = self.state()
        result = self.install(*self.flags, check=False, MIFAL_TEST_FAIL_AT="before-publication")
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.state(), before, result.stdout + result.stderr)

    def test_a_file_missing_from_a_cut_short_rollback_is_restored(self):
        # What a released version leaves when its rollback stops between removing a file and renaming its copy.
        for name in ("claude", "codex", "config"):
            with self.subTest(name):
                self.setUp()
                self.seed()
                before = self.state()
                self.crash()
                self.rules()[name].unlink()
                result = self.clone_mifal("uninstall")
                self.assertEqual(self.lost(), [], result.stdout)
                self.assertEqual(self.state(), before, result.stdout)

    def test_a_restore_that_fails_keeps_everything_and_the_next_run_finishes(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores folder permissions")
        self.seed()
        before = self.state()
        self.crash()
        folder = self.home / ".claude"
        folder.chmod(0o500)
        self.addCleanup(folder.chmod, 0o700)
        result = self.clone_mifal("uninstall", check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertRegex(result.stderr, r"could not restore ~/.claude/CLAUDE.md .*Your copy is ~/.agents/mifal/.txn/")
        self.assertEqual(self.lost(), [])
        folder.chmod(0o700)
        self.clone_mifal("uninstall")
        self.assertEqual(self.state(), before)

    def test_a_copy_of_the_original_is_saved_when_you_changed_the_file_after_the_crash(self):
        self.seed()
        self.crash()
        rules = self.rules()["claude"]
        rules.write_text("something else\n")
        result = self.clone_mifal("uninstall")
        self.assertEqual(rules.read_text(), "something else\n")
        [copy] = list((self.home / ".agents/mifal-saved").rglob("CLAUDE.md"))
        self.assertEqual(copy.read_text(), MINE["claude"])
        self.assertIn(f"-> ~/{copy.relative_to(self.home)}", result.stdout)

    def test_uninstall_saves_the_config_backup_when_the_config_has_changed_since(self):
        self.seed()
        self.install(*self.flags)
        config = self.rules()["config"]
        config.write_text(config.read_text().replace("MY SETTINGS", "new settings"))
        result = self.clone_mifal("uninstall")
        self.assertEqual(config.read_text(), 'model = "new settings"\n')
        self.assertEqual(self.lost(), [], result.stdout)
        self.assertEqual(self.install(*self.flags, "--dry-run", check=False).returncode, 0)

    def test_a_backup_is_kept_when_its_file_is_not_restored(self):
        self.seed()
        self.crash()
        config = self.rules()["config"]
        config.write_text("changed = true\n")
        self.clone_mifal("uninstall")
        self.assertEqual(config.read_text(), "changed = true\n")
        self.assertEqual(self.lost(), [])
        self.install(*self.flags, check=False)
        self.assertEqual(self.manifest()["state"], "complete")

    def rollback_copy(self, name):
        [copy] = [Path(s["copy"]) for s in self.manifest()["steps"]
                  if s["op"] in ("block", "key") and s["path"] == str(self.rules()[name])]
        return copy

    def test_a_half_written_copy_is_not_restored_over_a_missing_file(self):
        # A released version copied straight into the journal folder, so a kill left a part of the file there.
        self.seed()
        self.crash()
        copy = self.rollback_copy("claude")
        copy.write_text("MY CL")
        self.rules()["claude"].unlink()
        self.clone_mifal("uninstall")
        self.assertFalse(self.rules()["claude"].exists())
        [saved] = list((self.home / ".agents/mifal-saved").rglob("CLAUDE.md"))
        self.assertEqual(saved.read_text(), "MY CL")

    def test_the_backup_outlives_a_rollback_that_has_no_copy_to_restore_from(self):
        self.seed()
        self.crash()
        self.rollback_copy("config").unlink()
        config = self.rules()["config"]
        config.write_text("changed = true\n")
        self.clone_mifal("uninstall")
        self.assertEqual(self.lost(), [])

    def test_a_temporary_file_that_is_not_this_runs_is_left_alone(self):
        self.seed()
        planted = self.root / "planted"
        hook = f"""
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
from mifal import cli, journal
real, copy = os.stat, journal._copy
def stat(path, *args, **kw):
    found = real(path, *args, **kw)
    if not str(path).endswith(".txn"):
        return found
    fields = list(found)
    fields[2] += 1
    return os.stat_result(fields)
def planted(src, dst, private, tmp):
    mine = dst.with_name("." + dst.name + ".mifal-tmp")
    mine.write_text("not yours\\n")
    Path({str(planted)!r}).write_text(str(mine))
    copy(src, dst, private, tmp)
os.stat, journal._copy = stat, planted
sys.exit(cli.main(sys.argv[1:]))
"""
        self.run_cmd(self.fakebin / "python3", "-B", "-c", hook, self.clone / "lib", "install", *self.flags,
                     check=False)
        self.assertEqual(Path(planted.read_text()).read_text(), "not yours\n")


class KilledAtEveryOperation(Interrupted):
    """The rollback is killed before each of its file operations in turn, then run again. No sampling: the release is
    trimmed to one skill so that every operation can be tried."""

    def keep(self):
        kept = Path(tempfile.mkdtemp(dir=self.root))
        for i, top in enumerate(filter(None, (self.home, self.elsewhere))):
            shutil.copytree(top, kept / str(i), symlinks=True)

        def put_back():
            for i, top in enumerate(filter(None, (self.home, self.elsewhere))):
                shutil.rmtree(top)
                shutil.copytree(kept / str(i), top, symlinks=True)
        return put_back

    def recover(self, at):
        return self.run_cmd(self.fakebin / "python3", "-B", "-c", KILLED, self.clone / "lib", at, check=False)

    def sweep(self, expected, *retry_args):
        put_back = self.keep()
        clean = self.recover(0)
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertEqual(self.state(), expected)
        operations = int(clean.stdout)
        self.assertGreater(operations, 10)
        print(f"{self.id().rsplit('.', 1)[1]}: killed at each of {operations} file operations")
        for at in range(1, operations + 1):
            with self.subTest(killed_before_operation=at):
                put_back()
                self.assertEqual(self.recover(at).returncode, 70)
                self.assertEqual(self.lost(), [], "after the kill")
                again = self.recover(0)
                self.assertEqual(again.returncode, 0, again.stderr)
                self.assertEqual(self.state(), expected)
                retry = self.install(*self.flags, *retry_args, "--dry-run", check=False)
                self.assertEqual(retry.returncode, 0, retry.stdout + retry.stderr)

    def first_install(self, elsewhere=None):
        self.trim()
        self.seed(elsewhere)
        before = self.state()
        self.crash()
        self.sweep(before)

    def upgrade(self, elsewhere=None):
        self.trim()
        self.seed(elsewhere)
        self.install(*self.flags)
        for rules in (self.rules()["claude"], self.rules()["codex"]):
            rules.write_text(rules.read_text().replace("<!-- mifal:end", "my line\n<!-- mifal:end"))
        installed = self.state()
        self.release("9.9.9", **{"SKILL.md": "grilling 9.9.9\n"})
        self.crash("--overwrite-edits")
        self.sweep(installed, "--overwrite-edits")

    def uninstall_sweep(self, elsewhere=None):
        self.trim()
        self.seed(elsewhere)
        before = self.state()
        self.install(*self.flags)
        put_back = self.keep()
        run = lambda at: self.run_cmd(self.fakebin / "python3", "-B", "-c", KILLED, self.clone / "lib", at,
                                      "uninstall", check=False)
        clean = run(0)
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertEqual(self.state(), before)
        operations = int(clean.stdout.split()[-1])
        print(f"{self.id().rsplit('.', 1)[1]}: killed at each of {operations} file operations")
        for at in range(1, operations + 1):
            with self.subTest(killed_before_operation=at):
                put_back()
                self.assertEqual(run(at).returncode, 70)
                self.assertEqual(self.lost(), [], "after the kill")
                if (self.home / ".agents/mifal/install-manifest.json").exists():
                    self.clone_mifal("uninstall")
                self.assertEqual(self.lost(), [])
                retry = self.install(*self.flags, "--dry-run", check=False)
                self.assertEqual(retry.returncode, 0, retry.stdout + retry.stderr)
                for name, rules in self.rules().items():
                    self.assertEqual(rules.read_text(), MINE[name], name)
                self.assertEqual((self.home / ".agents/skills/grilling/SKILL.md").read_text(), MINE["skill"])

    def test_an_uninstall(self):
        self.uninstall_sweep()

    def test_an_uninstall_with_rules_on_another_filesystem(self):
        self.uninstall_sweep(other_filesystem(self))

    def test_a_first_install(self):
        self.first_install()

    def test_an_upgrade(self):
        self.upgrade()

    def test_a_first_install_with_rules_on_another_filesystem(self):
        self.first_install(other_filesystem(self))

    def test_an_upgrade_with_rules_on_another_filesystem(self):
        self.upgrade(other_filesystem(self))


if __name__ == "__main__":
    unittest.main()
