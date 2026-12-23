"""An install holds what runs: no test file and no skill Mifal stopped shipping."""

import shutil
import unittest

from support import REPO, Sandbox

TESTS_060 = (".agents/skills/team-lead/scripts/test_resolve_role.py",
             ".agents/mifal/tools/herdr_adapter/tests/test_cli.py",
             ".agents/mifal/tools/test_review_snapshot.py",
             ".agents/skills/team-lead/stewardship/test_steward_freshness.py")
TEACH = ".agents/skills/teach/SKILL.md"


class Installed(Sandbox):
    def test_no_test_file_is_installed_and_both_selfchecks_pass(self):
        self.install()
        shutil.rmtree(self.clone)
        found = [str(p.relative_to(self.home)) for p in (self.home / ".agents").rglob("*")
                 if p.name.startswith(("test_", "live_", "fake_")) or p.name == "tests"]
        self.assertEqual(found, [])
        self.assertFalse((self.home / TEACH).parent.exists())
        scripts = self.home / ".agents/skills/team-lead/scripts"
        for name in ("validate_contracts.py", "check_compliance.py"):
            self.run_cmd("python3", "-B", scripts / name, "selfcheck")


class UpdateFrom060(Sandbox):
    """The installed 0.6.0 code plans the update to this tree, published as the next release."""

    def git(self, repo, *args):
        return self.run_cmd("/usr/bin/git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com",
                            *args, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null").stdout.strip()

    def install_060(self):
        origin, old, candidate = self.root / "origin.git", self.root / "old", self.root / "candidate"
        self.git(REPO, "clone", "-q", "--bare", "--no-hardlinks", REPO, origin)
        self.git(origin, "config", "receive.autogc", "false")
        start = self.git(origin, "rev-parse", "v0.6.0^{commit}")
        self.git(origin, "symbolic-ref", "HEAD", "refs/heads/main")
        self.git(self.root, "clone", "-q", origin, candidate)
        self.git(candidate, "checkout", "-q", "-B", "main", self.git(REPO, "rev-parse", "HEAD"))
        # The working tree replaces the commit's files, so an uncommitted removal is published too.
        for child in candidate.iterdir():
            if child.name != ".git":
                shutil.rmtree(child) if child.is_dir() else child.unlink()
        shutil.copytree(self.clone, candidate, dirs_exist_ok=True)
        self.version = "9.0.0"
        (candidate / "VERSION").write_text(self.version + "\n")
        self.git(candidate, "add", "-A")
        self.git(candidate, "commit", "-q", "--allow-empty", "-m", "candidate working tree")
        self.git(candidate, "push", "-q", "-f", "origin", "HEAD:main")
        self.git(origin, "update-ref", "refs/tags/v" + self.version, self.git(candidate, "rev-parse", "HEAD"))
        self.git(self.root, "clone", "-q", origin, old)
        self.git(old, "checkout", "-q", "-B", "main", start)
        self.git(old, "branch", "-q", "--set-upstream-to=origin/main", "main")
        self.run_cmd("/bin/bash", old / "bin/mifal", "install", "--harness", "claude")
        for rel in (*TESTS_060, TEACH):
            self.assertTrue((self.home / rel).is_file(), rel)

    def edit(self, rel):
        path = self.home / rel
        path.write_text(path.read_text() + "\n# mine\n")
        return path.read_text()

    def updated(self):
        result = self.mifal("update", "--yes")
        self.assertEqual(self.manifest()["version"], self.version)
        doctor = self.mifal("doctor", check=False)
        self.assertEqual([line for line in doctor.stdout.splitlines() if line.startswith("FAIL")], [],
                         doctor.stdout + doctor.stderr)
        return result.stdout + result.stderr

    def test_unedited_test_files_and_teach_go_and_an_edited_test_is_kept_with_a_note(self):
        self.install_060()
        mine = self.edit(TESTS_060[0])
        output = self.updated()
        self.assertEqual((self.home / TESTS_060[0]).read_text(), mine)
        self.assertRegex(output, r"keep .*test_resolve_role\.py: changed since install")
        for rel in TESTS_060[1:]:
            self.assertFalse((self.home / rel).exists(), rel)
        self.assertFalse((self.home / TEACH).parent.exists())
        self.assertFalse((self.home / ".claude/skills/teach").is_symlink())

    def test_an_edited_teach_is_kept_with_a_note(self):
        self.install_060()
        mine = self.edit(TEACH)
        output = self.updated()
        self.assertEqual((self.home / TEACH).read_text(), mine)
        self.assertRegex(output, r"keep .*skills/teach/SKILL\.md: changed since install")


if __name__ == "__main__":
    unittest.main()
