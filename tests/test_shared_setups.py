"""Two agents, or two Homes, that lead to one rules file or one skills folder, in a disposable HOME."""

import os
import shutil
import unittest

from support import REPO, Sandbox, snapshot
from test_update import Update

MINE = "my shared rules\n"


def share_by_link(case):
    (case.home / ".pi").mkdir()
    (case.home / ".pi/agent").symlink_to("../.codex")
    return {}


def share_by_variable(name):
    return lambda case: {name: str(case.home / ".codex")}


WAYS = {"pi link": share_by_link, "PI_CODING_AGENT_DIR": share_by_variable("PI_CODING_AGENT_DIR"),
        "OPENCODE_CONFIG_DIR": share_by_variable("OPENCODE_CONFIG_DIR")}


def seed(case, way="pi link"):
    case.harness_fakes("codex", "opencode" if way.startswith("OPENCODE") else "pi")
    (case.home / ".codex").mkdir()
    (case.home / ".codex/AGENTS.md").write_text(MINE)
    return WAYS[way](case)


def blocks(case):
    return [e for e in case.manifest()["entries"] if e["kind"] == "block"]


class OneRulesFile(Sandbox):
    def rules(self):
        return self.home / ".codex/AGENTS.md"

    def test_install_reinstall_and_uninstall_keep_one_block_and_record_every_home(self):
        for way in WAYS:
            with self.subTest(way):
                self.setUp()
                env = seed(self, way)
                before = snapshot(self.home)
                self.install(**env)
                self.assertEqual(self.rules().read_text().count("mifal:begin"), 1)
                self.assertTrue(self.rules().read_text().startswith(MINE))
                self.assertEqual(len(blocks(self)), 1)
                wired = [n for n, rs in self.manifest()["harnesses"].items() for r in rs if r["status"] == "wired"]
                self.assertEqual(len(wired), 2, wired)
                self.assertIn("Nothing to change", self.install(**env).stdout)
                self.mifal("uninstall", **env)
                self.assertEqual(snapshot(self.home), before)

    def test_a_crash_after_the_block_is_written_is_rolled_back(self):
        env = seed(self)
        before = snapshot(self.home)
        result = self.install(check=False, MIFAL_TEST_FAIL_AT="before-publication:exit", **env)
        self.assertEqual(result.returncode, 70, result.stdout + result.stderr)
        recovery = self.clone_mifal("uninstall")
        self.assertNotIn("saved copy is missing", recovery.stdout)
        self.assertEqual(snapshot(self.home), before)

    def test_an_edited_block_is_saved_once(self):
        seed(self)
        self.install()
        self.rules().write_text(self.rules().read_text().replace("<!-- mifal:end", "my line\n<!-- mifal:end"))
        edited = self.rules().read_text()
        self.release("9.9.9")
        self.install("--overwrite-edits")
        [copy] = list((self.home / ".agents/mifal-saved").rglob("AGENTS.md"))
        self.assertEqual(copy.read_text(), edited)
        self.assertEqual(self.rules().read_text().count("mifal:begin"), 1)

    def test_one_agent_starting_to_skip_leaves_one_record_of_the_block(self):
        # OpenCode does not read AGENTS.override.md, so it stays served when Codex starts to skip.
        env = seed(self, "OPENCODE_CONFIG_DIR")
        self.install(**env)
        (self.home / ".codex/AGENTS.override.md").write_text("override\n")
        self.release("9.9.9")
        self.assertIn("skip codex", self.install(**env).stdout)
        self.assertEqual(len(blocks(self)), 1)
        self.assertIn("version=9.9.9", self.rules().read_text())
        result = self.mifal("uninstall", **env)
        self.assertNotIn("kept the Mifal block", result.stdout)
        self.assertEqual(self.rules().read_text(), MINE)


class OneRulesFileUpdate(Update):
    def install(self, *args, **kw):
        if not (self.home / ".codex").exists():
            seed(self)
        return super().install(*args, **kw)

    def test_an_update_to_a_next_version_writes_the_block_once(self):
        self.publish(**{"VERSION": "9.9.9\n"})
        result = self.update("--yes")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = (self.home / ".codex/AGENTS.md").read_text()
        self.assertIn("version=9.9.9", text)
        self.assertEqual(text.count("mifal:begin"), 1)


class OneConfigFile(Sandbox):
    """Config-key and hooks-check steps belong to a Codex Home, so two names for one Home must plan them once."""

    def test_two_names_for_one_codex_home_add_one_key(self):
        (self.home / ".ai").mkdir()
        (self.home / ".ai/AGENTS.md").write_text(MINE)
        root = self.home / ".codex-work"
        root.mkdir()
        (root / "AGENTS.md").symlink_to(self.home / ".ai/AGENTS.md")
        (self.home / ".codex-alias").symlink_to(root)
        before = snapshot(self.home)
        flags = ["--home", f"codex={root}", "--home", f"codex={self.home / '.codex-alias'}"]
        self.install(*flags)
        self.release("9.9.9")
        self.install(*flags)
        self.assertEqual((root / "config.toml").read_text().count("mifal:begin"), 1)
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)


class OneSkillsFolder(Sandbox):
    """~/.claude-alt/skills is a link to ~/.claude/skills and both Homes are served."""

    def seed(self):
        self.harness_fakes("claude")
        (self.home / ".claude/skills").mkdir(parents=True)
        (self.home / ".claude-alt").mkdir()
        (self.home / ".claude-alt/skills").symlink_to("../.claude/skills")
        return ["--harness", "claude", "--home", f"claude={self.home / '.claude'}",
                "--home", f"claude={self.home / '.claude-alt'}"]

    def test_a_release_that_removes_a_skill_upgrades(self):
        flags = self.seed()
        before = snapshot(self.home)
        extra = self.clone / "skills/going"
        extra.mkdir()
        (extra / "SKILL.md").write_text("going\n")
        self.install(*flags)
        shutil.rmtree(extra)
        self.release("9.9.9")
        self.install(*flags)
        self.assertFalse(os.path.lexists(self.home / ".claude/skills/going"))
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)


@unittest.skipUnless(os.environ.get("MIFAL_RELEASE_REHEARSAL") == "1",
                     "the upgrade from a released version requires MIFAL_RELEASE_REHEARSAL=1")
class SharedRulesFrom053(Sandbox):
    def git(self, repo, *args):
        return self.run_cmd("/usr/bin/git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com",
                            *args, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null").stdout.strip()

    def test_it_updates_reinstalls_updates_again_and_uninstalls(self):
        self.upgrade(by_update=True)

    def test_it_installs_over_the_top_updates_again_and_uninstalls(self):
        self.upgrade(by_update=False)

    def upgrade(self, by_update):
        origin, old = self.root / "origin.git", self.root / "old"
        candidate = self.root / "candidate"
        self.git(REPO, "clone", "-q", "--bare", "--no-hardlinks", REPO, origin)
        self.git(origin, "config", "receive.autogc", "false")
        start = self.git(origin, "rev-parse", "v0.5.3^{commit}")
        self.git(origin, "symbolic-ref", "HEAD", "refs/heads/main")
        self.git(self.root, "clone", "-q", origin, candidate)
        self.git(candidate, "checkout", "-q", "-B", "main", self.git(REPO, "rev-parse", "HEAD"))
        shutil.copytree(self.clone, candidate, dirs_exist_ok=True)

        def publish(version):
            (candidate / "VERSION").write_text(version + "\n")
            self.git(candidate, "add", "-A")
            self.git(candidate, "commit", "-q", "--allow-empty", "-m", version)
            self.git(candidate, "push", "-q", "-f", "origin", "HEAD:main")
            self.git(origin, "update-ref", "refs/tags/v" + version, self.git(candidate, "rev-parse", "HEAD"))

        publish("9.0.0")
        self.git(self.root, "clone", "-q", origin, old)
        self.git(old, "checkout", "-q", "-B", "main", start)
        self.git(old, "branch", "-q", "--set-upstream-to=origin/main", "main")
        seed(self)
        before = snapshot(self.home)
        self.run_cmd("/bin/bash", old / "bin/mifal", "install")
        if by_update:
            self.mifal("update", "--yes")
        else:
            self.run_cmd("/bin/bash", candidate / "install.sh")
        self.assertEqual(self.manifest()["version"], "9.0.0")
        self.run_cmd("/bin/bash", (old if by_update else candidate) / "install.sh")
        publish("9.0.1")
        if not by_update:
            self.git(candidate, "branch", "-q", "--set-upstream-to=origin/main")
        self.mifal("update", "--yes")
        self.assertEqual(self.manifest()["version"], "9.0.1")
        self.assertEqual((self.home / ".codex/AGENTS.md").read_text().count("mifal:begin"), 1)
        self.mifal("uninstall")
        self.assertEqual(snapshot(self.home), before)


if __name__ == "__main__":
    unittest.main()
