"""Small faults earlier reviews left: an install that could never update, a skills folder linked to the Pool, a
preview that differed from the run, and a half-saved Manifest that outlived uninstall. In a disposable HOME."""

import os
import shutil
import unittest

from support import Sandbox, snapshot
from test_rollback import other_filesystem

CLAUDE = ["--harness", "claude"]


class PoolOnAnotherFilesystem(Sandbox):
    def seed(self):
        self.harness_fakes("claude")
        (self.home / ".claude").mkdir()
        (self.home / ".agents").mkdir()
        pool = other_filesystem(self) / "skills"
        pool.mkdir()
        (self.home / ".agents/skills").symlink_to(pool)
        self.pool = pool
        return CLAUDE + ["--allow-root-outside-home"]

    def test_a_release_that_changes_and_drops_files_updates(self):
        flags = self.seed()
        (self.clone / "skills/grilling/going.md").write_text("going\n")
        going = self.clone / "skills/going"
        going.mkdir()
        (going / "SKILL.md").write_text("going\n")
        self.install(*flags)
        shutil.rmtree(going)
        self.release("9.9.9", **{"SKILL.md": "grilling 9.9.9\n", "going.md": None})
        self.install(*flags)
        self.assertEqual((self.pool / "grilling/SKILL.md").read_text(), "grilling 9.9.9\n")
        self.assertFalse(os.path.lexists(self.pool / "grilling/going.md"))
        self.assertFalse(os.path.lexists(self.pool / "going"))
        self.mifal("uninstall")
        self.assertEqual(os.listdir(self.pool), [])

    def assert_refused(self, flags):
        before = self.everything()
        for extra in (["--dry-run"], []):
            result = self.install(*flags, *extra, check=False)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("~/.agents/skills is a link to", result.stdout)
            self.assertIn("another filesystem", result.stdout)
            self.assertNotIn("rolled back", result.stdout + result.stderr)
            self.assertEqual(self.everything(), before)

    def everything(self):
        inode = lambda p: (os.lstat(p).st_ino, os.lstat(p).st_mode)
        return (snapshot(self.home), snapshot(self.pool),
                inode(self.pool / "grilling") if os.path.lexists(self.pool / "grilling") else None)

    def test_a_file_of_yours_is_refused_before_anything_is_written(self):
        flags = self.seed()
        (self.pool / "grilling").write_text("mine\n")
        self.assert_refused(flags)

    def test_a_link_of_yours_is_refused_before_anything_is_written(self):
        flags = self.seed()
        (self.pool / "grilling").symlink_to("nowhere")
        self.assert_refused(flags)

    def test_an_empty_folder_of_yours_is_refused_before_anything_is_written(self):
        flags = self.seed()
        (self.pool / "grilling").mkdir(mode=0o751)
        self.assert_refused(flags)

    def test_a_full_folder_of_yours_is_refused_before_anything_is_written(self):
        flags = self.seed()
        (self.pool / "grilling").mkdir()
        (self.pool / "grilling/SKILL.md").write_text("mine\n")
        self.assert_refused(flags)

    def test_your_edit_of_a_mifal_file_is_not_saved_across(self):
        flags = self.seed()
        self.install(*flags)
        (self.pool / "grilling/SKILL.md").write_text("my edit\n")
        self.release("9.9.9", **{"SKILL.md": "grilling 9.9.9\n"})
        self.assert_refused(flags + ["--overwrite-edits"])


# The command line with some folders reported on another filesystem, or on the engine's, than they are.
MOUNTS = """
import os, sys
sys.path.insert(0, sys.argv.pop(1))
from mifal import cli
under, device = sys.argv.pop(1), int(sys.argv.pop(1))
real = os.stat
def stat(path, *args, **kw):
    found = real(path, *args, **kw)
    if not str(path).startswith(under):
        return found
    fields = list(found)
    fields[2] = device
    return os.stat_result(fields)
os.stat = stat
sys.exit(cli.main(sys.argv[1:]))
"""


class Mounts(Sandbox):
    def run_with(self, under, device, *args):
        return self.run_cmd(self.fakebin / "python3", "-B", "-c", MOUNTS, self.clone / "lib", under, device, *args,
                            check=False)

    def unmounted(self, rel, crash):
        """A disk under rel that is not mounted: an empty folder where it goes, on the home's filesystem."""
        self.harness_fakes("claude")
        away = other_filesystem(self)
        disk = away / "disk"
        disk.mkdir()
        (self.home / rel).parent.mkdir(exist_ok=True)
        (self.home / rel).symlink_to(disk)
        (self.home / ".claude").mkdir(exist_ok=True)
        flags = CLAUDE + ["--allow-root-outside-home"]
        if crash:
            result = self.install(*flags, check=False, MIFAL_TEST_FAIL_AT="before-publication:exit")
            self.assertEqual(result.returncode, 70, result.stdout + result.stderr)
        else:
            self.install(*flags)
        disk.rename(away / "kept")
        disk.mkdir()
        before = snapshot(self.home)
        for extra in (["--dry-run"], []):
            result = self.run_with(disk, os.stat(self.home).st_dev, "uninstall", *extra)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("may not be mounted", result.stderr)
            self.assertEqual((snapshot(self.home), os.listdir(disk)), (before, []))
        disk.rmdir()
        (away / "kept").rename(disk)
        self.clone_mifal("uninstall")
        self.assertFalse((self.home / ".agents/mifal/install-manifest.json").exists())

    def test_recovery_without_the_pools_disk_stops(self):
        self.unmounted(".agents/skills", crash=True)

    def test_uninstall_without_the_pools_disk_stops(self):
        self.unmounted(".agents/skills", crash=False)

    def test_recovery_without_the_rules_disk_stops(self):
        self.unmounted(".claude", crash=True)

    def test_a_backup_that_is_now_on_another_filesystem_is_not_moved_back(self):
        for crash in (True, False):
            with self.subTest(crash=crash):
                self.setUp()
                self.harness_fakes("claude")
                (self.home / ".claude").mkdir()
                (self.home / ".agents/skills").mkdir(parents=True)
                (self.home / ".agents/skills/grilling").write_text("mine\n")
                if crash:
                    self.install(*CLAUDE, check=False, MIFAL_TEST_FAIL_AT="before-publication:exit")
                else:
                    self.install(*CLAUDE)
                before = snapshot(self.home)
                result = self.run_with(self.home / ".agents/mifal/backup", 1, "uninstall")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("does not move your files between filesystems", result.stderr)
                self.assertEqual(snapshot(self.home), before)


class SkillsFolderLinkedToThePool(Sandbox):
    def test_it_installs_reinstalls_and_uninstalls(self):
        self.harness_fakes("claude")
        (self.home / ".claude").mkdir()
        (self.home / ".agents/skills").mkdir(parents=True)
        (self.home / ".claude/skills").symlink_to("../.agents/skills")
        before = snapshot(self.home)
        self.install(*CLAUDE)
        self.assertTrue((self.home / ".claude/skills/grilling/SKILL.md").is_file())
        self.assertFalse((self.home / ".agents/skills/grilling").is_symlink())
        self.assertIn("Nothing to change", self.install(*CLAUDE).stdout)
        self.assertNotIn("FAIL  skills", self.mifal("doctor", check=False).stdout)
        self.release("9.9.9", **{"SKILL.md": "grilling 9.9.9\n"})
        self.install(*CLAUDE)
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)


class PreviewOfAnUninstallAfterAnInterruptedUpdate(Sandbox):
    def test_it_says_what_the_run_does(self):
        self.harness_fakes("claude", "codex")
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()
        (self.home / ".claude/CLAUDE.md").write_text("my rules\n")
        (self.home / ".ai").mkdir()
        (self.home / ".ai/AGENTS.md").write_text("shared\n")
        work = self.home / ".codex-work"
        work.mkdir()
        (work / "AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
        (work / "config.toml").write_text('model = "m"\n')
        flags = ["--harness", "claude", "--harness", "codex", "--home", f"codex={self.home / '.codex'}",
                 "--home", f"codex={work}"]
        self.install(*flags)
        self.release("9.9.9", **{"SKILL.md": "grilling 9.9.9\n"})
        result = self.install(*flags, check=False, MIFAL_TEST_FAIL_AT="before-publication:exit")
        self.assertEqual(result.returncode, 70, result.stdout + result.stderr)
        preview = self.clone_mifal("uninstall", "--dry-run").stdout.splitlines()
        real = self.clone_mifal("uninstall").stdout.splitlines()
        self.assertEqual(preview[1:], real[1:])


class HalfSavedManifest(Sandbox):
    def test_the_next_install_and_uninstall_leave_none(self):
        self.harness_fakes("claude")
        (self.home / ".claude").mkdir()
        # Killed where the Manifest is renamed into place, so the name is the one a real kill leaves.
        hook = """
import os, sys
sys.path.insert(0, sys.argv.pop(1))
from mifal import cli
real = os.replace
def replace(src, dst):
    if str(dst).endswith("install-manifest.json"):
        os._exit(70)
    real(src, dst)
os.replace = replace
sys.exit(cli.main(sys.argv[1:]))
"""
        result = self.run_cmd(self.fakebin / "python3", "-B", "-c", hook, self.clone / "lib", "install", *CLAUDE,
                              check=False)
        self.assertEqual(result.returncode, 70, result.stdout + result.stderr)
        engine = self.home / ".agents/mifal"
        self.assertEqual(len(list(engine.glob("*.mifal-tmp"))), 1)
        self.install(*CLAUDE)
        self.assertEqual(list(engine.glob("*.mifal-tmp")), [])
        self.clone_mifal("uninstall")
        # The killed run's empty folders stay; no file of Mifal's does.
        self.assertEqual({k for k, v in snapshot(self.home).items() if v != "dir"}, set())


class CachesLeftBehind(Sandbox):
    ENGINE = (".agents/mifal/tools/__pycache__/review-snapshot.cpython-315.pyc",
              ".agents/mifal/lib/mifal/__pycache__/cli.cpython-315.pyc", ".agents/mifal/.DS_Store")
    SKILL = ".agents/skills/team-lead/scripts/__pycache__/flow.cpython-315.pyc"

    def setUp(self):
        super().setUp()
        self.harness_fakes("claude")
        (self.home / ".claude").mkdir()

    def plant(self, *names):
        for name in names:
            (self.home / name).parent.mkdir(parents=True, exist_ok=True)
            (self.home / name).write_bytes(b"cache")

    def test_uninstall_removes_its_folders_when_only_caches_are_left_in_them(self):
        self.install(*CLAUDE)
        self.plant(*self.ENGINE, self.SKILL)
        before = snapshot(self.home)
        preview = self.mifal("uninstall", "--dry-run").stdout
        self.assertEqual(snapshot(self.home), before)
        done = self.mifal("uninstall").stdout
        for text in (preview, done):
            self.assertIn(f"remove ~/{self.ENGINE[0]}\n", text)
            self.assertIn("remove ~/.agents/mifal\n", text)
        self.assertFalse(os.path.lexists(self.home / ".agents/mifal"))
        self.assertFalse(os.path.lexists(self.home / ".agents/skills/team-lead"))

    def test_uninstall_keeps_what_is_not_a_cache(self):
        self.install(*CLAUDE)
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "theirs.pyc").write_bytes(b"theirs")
        (self.home / ".agents/mifal/lib/__pycache__").symlink_to(outside)
        mine = (".agents/mifal/tools/__pycache__/notes.txt", ".agents/mifal/third_party/loose.pyc",
                ".agents/skills/mine/__pycache__/mine.cpython-315.pyc")
        self.plant(*mine)
        self.mifal("uninstall")
        for name in mine:
            self.assertTrue((self.home / name).is_file(), name)
        self.assertTrue((self.home / ".agents/mifal/lib/__pycache__").is_symlink())
        self.assertTrue((outside / "theirs.pyc").is_file())

    def test_an_uninstall_stopped_among_the_caches_finishes_when_run_again(self):
        self.install(*CLAUDE)
        self.plant(*self.ENGINE)
        hook = """
import os, pathlib, sys
sys.path.insert(0, sys.argv[1])
from mifal import cli
real = pathlib.Path.unlink
def unlink(path, *a, **kw):
    real(path, *a, **kw)
    if path.suffix == ".pyc":
        os._exit(70)
pathlib.Path.unlink = unlink
sys.exit(cli.main(sys.argv[2:]))
"""
        result = self.run_cmd(self.fakebin / "python3", "-B", "-c", hook, self.clone / "lib", "uninstall", check=False)
        self.assertEqual(result.returncode, 70, result.stdout + result.stderr)
        self.clone_mifal("uninstall")
        self.assertFalse(os.path.lexists(self.home / ".agents/mifal"))

    def test_an_install_starts_over_caches_and_its_uninstall_clears_them(self):
        self.plant(*self.ENGINE)
        self.install(*CLAUDE)
        self.mifal("uninstall")
        self.assertFalse(os.path.lexists(self.home / ".agents/mifal"))

    def test_an_install_still_refuses_what_is_not_a_cache(self):
        engine = self.home / ".agents/mifal"
        for name in ("tools/__pycache__/notes.txt", "tools/loose.pyc", "tools/__pycache__/deeper/x.pyc"):
            self.plant(f".agents/mifal/{name}")
            result = self.install(*CLAUDE, check=False)
            self.assertIn("holds no Manifest", result.stdout + result.stderr, name)
            shutil.rmtree(engine)
        (engine / "tools").mkdir(parents=True)
        (engine / "tools/__pycache__").symlink_to(self.root)
        result = self.install(*CLAUDE, check=False)
        self.assertIn("holds no Manifest", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
