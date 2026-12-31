"""Mifal's own `verify` skill, run as a program on a copy of this tree."""
import signal
import subprocess
from pathlib import Path

from support import PYTHON, Sandbox, snapshot

SCRIPT = ".agents/skills/verify/verify.py"


class Verify(Sandbox):
    def verify(self, **env):
        """Run the copy's script with the `-B` its skill gives, and a temporary folder of its own, so that what it
        leaves behind shows."""
        self.scratch = self.root / "tmp"
        self.scratch.mkdir(exist_ok=True)
        return self.run_cmd(PYTHON, "-B", self.clone / SCRIPT, check=False, TMPDIR=str(self.scratch), **env)

    def test_the_tree_as_it_is_passes_and_nothing_is_left_behind(self):
        tree = snapshot(self.clone)

        result = self.verify(LC_ALL="en_US.US-ASCII")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("verify: passed", result.stdout)
        self.assertEqual(snapshot(self.scratch), {})
        self.assertEqual(snapshot(self.home), {})
        self.assertEqual(snapshot(self.clone), tree)

    def test_a_report_that_loses_its_claims_is_named_as_the_failure(self):
        # One planted break: the flow still exits 0 at every step, and only what the report says shows it.
        report = self.clone / "skills/team-lead/scripts/flow_report.py"
        source = report.read_text()
        self.assertIn("def claim_lines(", source)
        report.write_text(source + "\n\ndef claim_lines(*_):\n    return []\n")

        result = self.verify()

        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("verify: FAIL at flow", result.stdout)
        self.assertIn("Claim sum: passed", result.stdout)
        self.assertEqual(snapshot(self.scratch), {})

    def test_a_list_of_lowered_bars_that_broke_is_named_as_the_failure(self):
        # It turns its own fault into a line and refuses nothing, so every step still exits 0.
        lowered = self.clone / "skills/team-lead/scripts/flow_lowered.py"
        source = lowered.read_text()
        self.assertIn("def look(", source)
        lowered.write_text(source + "\n\ndef look(*_):\n    raise ValueError('planted')\n")

        result = self.verify()

        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("verify: FAIL at flow", result.stdout)

    def test_a_run_that_is_told_to_stop_leaves_nothing_behind(self):
        scratch = self.root / "tmp"
        scratch.mkdir()
        environment = self.env(TMPDIR=str(scratch), PYTHONUNBUFFERED="1")
        for sent in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(sent.name):
                with subprocess.Popen([PYTHON, "-B", str(self.clone / SCRIPT)], cwd=self.root, env=environment,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True) as run:
                    self.assertEqual(run.stdout.readline(), "ok install\n")
                    run.send_signal(sent)
                    run.communicate(timeout=120)

                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(snapshot(scratch), {})

    def assert_stage(self, stage):
        result = self.verify()

        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"verify: FAIL at {stage}", result.stdout, result.stdout + result.stderr)

    def plant(self, module, code):
        path = self.clone / "lib/mifal" / module
        path.write_text(path.read_text() + "\n\n" + code)

    def test_an_installer_nobody_can_start_fails_the_install(self):
        (self.clone / "install.sh").chmod(0o644)
        self.assert_stage("install")

    def test_a_command_nobody_can_start_fails_the_doctor(self):
        (self.clone / "bin/mifal").chmod(0o644)
        self.assert_stage("doctor")

    def test_a_doctor_that_says_nothing_fails_the_doctor(self):
        self.plant("doctor.py", "def doctor(*_):\n    return 0\n")
        self.assert_stage("doctor")

    def test_an_install_that_wires_no_agent_fails_the_doctor(self):
        self.plant("harness.py", "def detect(*_):\n    return []\n")
        self.assert_stage("doctor")

    def test_the_installer_never_copies_it(self):
        self.assertTrue((self.clone / SCRIPT).is_file())
        self.harness_fakes("claude", "codex")

        self.install()

        self.assertEqual([path for path in snapshot(self.home) if "verify" in Path(path).parts
                          or Path(path).name == "verify.py"], [])
