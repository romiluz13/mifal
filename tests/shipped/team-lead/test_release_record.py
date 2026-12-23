"""The complete record of the 0.6.0 release, with names and paths replaced, still passes every gate.

`release-0.6.0/` holds the record and the files it names. Body and file digests are placeholders filled in
here, because bodies change between releases, and the review snapshot is taken of a repository made here.
"""
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from paths import SCRIPTS

SCRIPT = SCRIPTS / "validate_contracts.py"
FIXTURE = Path(__file__).resolve().parent / "release-0.6.0"
POOL = Path.home() / ".agents" / "skills"
SNAPSHOT = Path.home() / ".agents" / "mifal" / "tools" / "review-snapshot.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ReleaseRecordTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "team"
        shutil.copytree(FIXTURE, self.root)
        design = self.root / "design.md"
        digest = self.run_tool(SCRIPT, "design-digest", str(design)).stdout.strip()
        design.write_text(design.read_text().replace("sha256:@design@", digest))
        repo = Path(temp.name) / "repo"
        repo.mkdir()
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
            subprocess.run(["git", "-C", str(repo), *args], check=True)
        (repo / "code.py").write_text("one = 1\n")
        subprocess.run(["git", "-C", str(repo), "add", "code.py"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "base"], check=True)
        (repo / "code.py").write_text("one = 2\n")
        taken = self.run_tool(SNAPSHOT, "--repo", str(repo), "--base", "HEAD", "--path", "code.py")
        (self.root / "snapshot.json").write_text(taken.stdout)
        self.record = self.root / "state.md"
        text = re.sub(r"@skill:([a-z-]+)@", lambda m: sha(POOL / m[1] / "SKILL.md"), self.record.read_text())
        self.record.write_text(re.sub(r"@file:([\w.-]+)@", lambda m: sha(self.root / m[1]), text))

    def run_tool(self, tool, *args):
        result = subprocess.run([sys.executable, "-B", str(tool), *args], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def test_every_gate_passes(self):
        for gate in ("entry", "review", "accept"):
            with self.subTest(gate):
                self.run_tool(SCRIPT, "workflow", str(self.record), "--gate", gate)


if __name__ == "__main__":
    unittest.main()
