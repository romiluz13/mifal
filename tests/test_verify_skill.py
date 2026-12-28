"""Mifal's own `verify` skill, run as a program on a copy of this tree."""
from pathlib import Path

from support import PYTHON, Sandbox, snapshot

SCRIPT = ".agents/skills/verify/verify.py"


class Verify(Sandbox):
    def verify(self):
        """Run the copy's script as its skill says to, with a temporary folder of its own, so that what it leaves
        behind shows."""
        self.scratch = self.root / "tmp"
        self.scratch.mkdir(exist_ok=True)
        return self.run_cmd(PYTHON, "-B", self.clone / SCRIPT, check=False, TMPDIR=str(self.scratch))

    def test_the_tree_as_it_is_passes_and_nothing_is_left_behind(self):
        tree = snapshot(self.clone)

        result = self.verify()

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

    def test_the_installer_never_copies_it(self):
        self.assertTrue((self.clone / SCRIPT).is_file())
        self.harness_fakes("claude", "codex")

        self.install()

        self.assertEqual([path for path in snapshot(self.home) if "verify" in Path(path).parts
                          or Path(path).name == "verify.py"], [])
