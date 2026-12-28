"""Mifal's own `verify` skill, run as a program on a copy of this tree."""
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
