"""What the environment the flow tests run in changes: how fast `git` and `flow` start, and nothing they do."""
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from flow_env import Env
from paths import SCRIPTS


class SharedEnvironment(unittest.TestCase):
    """The environment the flow tests run in: on a Mac, Git itself and not Apple's launcher, which looks it up again
    at every call."""

    def test_git_is_called_directly_and_the_other_programs_stay(self):
        env = Env()
        self.addCleanup(env.close)
        ours, theirs = env.environment["PATH"], os.environ["PATH"]
        if sys.platform != "darwin":
            self.assertEqual(ours, theirs)
            return
        self.assertNotEqual(shutil.which("git", path=ours), "/usr/bin/git")
        self.assertTrue(Path(env.git("--exec-path"), "git-upload-pack").exists())
        # Git's folder also holds python3 and make: each name must still start the same program.
        for argv in (("python3", "-c", "import sys; print(sys.executable)"), ("make", "--version")):
            said = [subprocess.run(argv, capture_output=True, text=True, check=True,
                                   env=dict(env.environment, PATH=path)).stdout for path in (ours, theirs)]
            self.assertEqual(said[0], said[1], argv[0])

    def test_flow_starts_from_bytecode_compiled_outside_the_tree(self):
        env = Env()
        self.addCleanup(env.close)
        said = env.flow(env={"PYTHONVERBOSE": "1"})
        self.assertEqual(said.returncode, 0, said.stderr)
        read = [Path(name) for name in re.findall(r"(?m)^# code object from '?(.+?)'?$", said.stderr)]
        tree = SCRIPTS.parents[2]
        self.assertEqual([str(path) for path in read if path.suffix != ".pyc" and tree in path.parents], [])
        found = {path.name.split(".")[0]: path for path in read}
        for name in ("flow_record", "validate_contracts", "review-snapshot", "argparse", "subprocess"):
            self.assertEqual(found[name].suffix, ".pyc", name)
            self.assertNotIn(tree, found[name].parents, name)


if __name__ == "__main__":
    unittest.main()
