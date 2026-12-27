"""Mifal supports macOS and Linux: the installer refuses other systems, and its advice fits the one it runs on."""

import re
import subprocess
import sys
import textwrap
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

    def job(self, workflow, job):
        text = (REPO / ".github/workflows" / workflow).read_text()
        return re.search(rf"(?ms)^  {job}:\n(.*?)(?=^  \S|\Z)", text).group(1)

    def test_the_suite_runs_on_both_systems_on_pull_requests(self):
        for workflow, job in (("test.yml", "mifal"),):
            with self.subTest(workflow=workflow):
                text = (REPO / ".github/workflows" / workflow).read_text()
                self.assertRegex(text, r"(?m)^  pull_request:")
                block = re.search(rf"(?ms)^  {job}:\n(.*?)(?=^  \S|\Z)", text).group(1)
                self.assertIn("os: [macos-latest, ubuntu-24.04]", block)
                self.assertIn("runs-on: ${{ matrix.os }}", block)
                self.assertIn(f"name: ${{{{ matrix.os == 'macos-latest' && '{job}' || '{job} (Linux)' }}}}", block)
                self.assertIn("tests/run.sh", block)

    def test_the_release_checks_keep_their_required_names(self):
        self.assertRegex((REPO / ".github/workflows/release.yml").read_text(), r"(?m)^  pull_request:")
        names = re.findall(r"(?m)^    name: (.*)$", (REPO / ".github/workflows/release.yml").read_text())
        self.assertEqual([n for n in names if n in ("release", "release (Linux)")], ["release (Linux)", "release"])

    def test_the_parts_are_all_there_and_the_upgrade_is_rehearsed_in_one(self):
        for job, system, count in (("mac", "macos-latest", 4), ("linux", "ubuntu-24.04", 2)):
            with self.subTest(job=job):
                block = self.job("release.yml", job)
                self.assertIn(f"runs-on: {system}", block)
                parts = [int(n) for n in re.search(r"part: \[([\d, ]+)\]", block).group(1).split(",")]
                self.assertEqual(parts, list(range(1, count + 1)))
                self.assertIn("MIFAL_PART: ${{ matrix.part }}/${{ strategy.job-total }}\n", block)
                self.assertIn("run: /bin/bash tests/run.sh\n", block)
                self.assertIn("if: needs.need.outputs.run == 'true'", block)
                self.assertIn("if: matrix.part == 2\n", block)
                self.assertIn("maint/rehearse-upgrade.sh", block)

    def test_a_required_check_passes_only_when_every_part_that_had_to_run_passed(self):
        for name, job in (("release", "mac"), ("release_linux", "linux")):
            with self.subTest(job=job):
                gate = self.job("release.yml", name)
                self.assertIn("if: always()", gate)  # a skipped required check counts as passed
                self.assertIn(f"needs: [need, {job}]", gate)
                for line in ("NEED: ${{ needs.need.result }}", "RUN: ${{ needs.need.outputs.run }}",
                             f"PARTS: ${{{{ needs.{job}.result }}}}"):
                    self.assertIn(line, gate)
                script = textwrap.dedent(gate.split("run: |\n")[1].split("\n\n")[0])
                results = ("success", "failure", "cancelled", "skipped", "")
                passed = []
                for need in results:
                    for run in ("true", "false", ""):
                        for parts in results:
                            done = subprocess.run(
                                ["/bin/bash", "-eo", "pipefail", "-c", script], capture_output=True,
                                env={"PATH": "/usr/bin:/bin", "NEED": need, "RUN": run, "PARTS": parts})
                            if done.returncode == 0:
                                passed.append((need, run, parts))
                self.assertEqual(passed, [("success", "true", "success"), ("success", "false", "skipped")])


if __name__ == "__main__":
    unittest.main()
