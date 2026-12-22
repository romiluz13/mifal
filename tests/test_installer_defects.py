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

    def test_a_skill_of_your_own_that_cannot_be_moved_is_refused_before_anything_is_written(self):
        flags = self.seed()
        (self.pool / "grilling").mkdir()
        (self.pool / "grilling/SKILL.md").write_text("mine\n")
        before = snapshot(self.home), snapshot(self.pool)
        for extra in (["--dry-run"], []):
            result = self.install(*flags, *extra, check=False)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("~/.agents/skills is a link to", result.stdout)
            self.assertIn("another filesystem", result.stdout)
            self.assertNotIn("rolled back", result.stdout + result.stderr)
            self.assertEqual((snapshot(self.home), snapshot(self.pool)), before)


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
    def test_uninstall_removes_it(self):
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
        preview = self.clone_mifal("uninstall", "--dry-run").stdout
        self.assertIn(".mifal-tmp", preview)
        self.clone_mifal("uninstall")
        # The killed run's empty folders stay; no file of Mifal's does.
        self.assertEqual({k for k, v in snapshot(self.home).items() if v != "dir"}, set())


if __name__ == "__main__":
    unittest.main()
