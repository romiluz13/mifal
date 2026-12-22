"""Mifal supports macOS and Linux: the installer refuses other systems, and its advice fits the one it runs on."""

import re
import sys
import unittest

from support import REPO, Sandbox

MAC = sys.platform == "darwin"


class Installer(Sandbox):
    def system(self, name):
        self.fake("uname", f"echo {name}")

    def test_linux_and_macos_install(self):
        for name in ("Linux", "Darwin"):
            with self.subTest(system=name):
                self.system(name)
                self.install()
                self.assertTrue((self.home / ".local/bin/mifal").exists())

    def test_another_system_is_refused_before_anything_is_written(self):
        self.system("FreeBSD")
        result = self.install(check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("supports macOS and Linux only (this system is FreeBSD)", result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_a_missing_python_is_answered_for_the_system(self):
        self.unfake("python3")
        self.fake("python3", "exit 1")
        for name, advice, other in (("Linux", "package manager", "xcode-select"),
                                    ("Darwin", "xcode-select --install", "package manager")):
            with self.subTest(system=name):
                self.system(name)
                result = self.install(check=False)
                self.assertEqual(result.returncode, 1)
                self.assertIn(advice, result.stderr)
                self.assertNotIn(other, result.stderr)

    def old_git(self, version):
        self.fake("git", f'if [ "$1" = "--version" ]; then echo "git version {version}"; else exec /usr/bin/git "$@"; fi')

    def test_an_old_git_is_told_the_minimum_and_still_installs(self):
        for version in ("2.34.1", "2.39.5 (Apple Git-154)", "1.9.0"):
            with self.subTest(git=version):
                self.old_git(version)
                result = self.install("--dry-run")
                self.assertIn("older than 2.45", result.stderr)

    def test_a_new_enough_git_is_not_warned_about(self):
        for version in ("2.45.0", "2.55.0", "3.0.0"):
            with self.subTest(git=version):
                self.old_git(version)
                self.assertNotIn("2.45", self.install("--dry-run").stderr)

    def test_the_path_hint_names_a_file_the_shell_reads(self):
        for shell, linux in (("/bin/bash", "~/.bashrc"), ("/usr/bin/zsh", "~/.zshrc"), ("/bin/fish", "~/.profile")):
            with self.subTest(shell=shell):
                result = self.install(SHELL=shell)
                self.assertIn(f">> {'~/.zprofile' if MAC else linux}", result.stdout)
                self.mifal("uninstall")


class HerdrAdvice(Sandbox):
    def test_without_homebrew_a_missing_herdr_is_answered_for_the_system(self):
        self.install()
        self.unfake("herdr")
        doctor = self.mifal("doctor", check=False).stdout
        refused = self.install(check=False)
        preview = self.install("--dry-run").stdout
        said = doctor + refused.stderr + preview
        self.assertIn("brew install herdr" if MAC else "--herdr-script", doctor)
        self.assertIn("--herdr-script", refused.stderr)
        (self.assertIn if MAC else self.assertNotIn)("brew", said.lower())

    def test_with_homebrew_a_missing_herdr_is_installed_with_it(self):
        self.install()
        self.unfake("herdr")
        self.fake("brew", "")
        self.assertIn("brew install herdr", self.mifal("doctor", check=False).stdout)


class Workflows(unittest.TestCase):
    """Both systems run the suite on pull requests, and the names main's ruleset requires stay with one job each."""

    def test_the_suite_runs_on_both_systems_on_pull_requests(self):
        for workflow, job in (("test.yml", "mifal"), ("release.yml", "release")):
            with self.subTest(workflow=workflow):
                text = (REPO / ".github/workflows" / workflow).read_text()
                self.assertRegex(text, r"(?m)^  pull_request:")
                block = re.search(rf"(?ms)^  {job}:\n(.*?)(?=^  \S|\Z)", text).group(1)
                self.assertIn("os: [macos-latest, ubuntu-24.04]", block)
                self.assertIn("runs-on: ${{ matrix.os }}", block)
                self.assertIn(f"name: ${{{{ matrix.os == 'macos-latest' && '{job}' || '{job} (Linux)' }}}}", block)
                self.assertIn("tests/run.sh", block)


if __name__ == "__main__":
    unittest.main()
