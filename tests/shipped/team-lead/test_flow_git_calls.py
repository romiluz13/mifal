"""One flow command asks Git where a folder lies once, and still sees a folder made or changed while it runs."""
import collections
import os
import re
import shlex
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from flow_env import Env
from paths import SCRIPTS
from test_flow_close import Closing

QUESTIONS = ("--show-toplevel", "--git-common-dir", "--git-dir")


class GitCalls(Closing):
    def stand_in(self, env, then=":"):
        """A `git` first on the PATH that logs its words and passes them on. `then`, a shell line, runs once, right
        after the first question about a top folder. Returns the log and the environment that puts it there."""
        folder = env.tmp / "stand-in"
        folder.mkdir()
        real = str(shutil.which("git", path=env.environment["PATH"]))
        log, once = folder / "log", folder / "once"
        script = folder / "git"
        script.write_text(f"""#!/bin/sh
printf '%s\\t' "$@" >>{shlex.quote(str(log))}
echo >>{shlex.quote(str(log))}
{shlex.quote(real)} "$@"
status=$?
case "$*" in
*"rev-parse --show-toplevel") [ -e {shlex.quote(str(once))} ] || {{ : >{shlex.quote(str(once))}; {then}; }} ;;
esac
exit $status
""", encoding="utf-8")
        script.chmod(0o755)
        return log, {"PATH": f"{folder}{os.pathsep}{env.environment['PATH']}"}

    def asked(self, log):
        """How often each location question was asked of each folder."""
        counts = collections.Counter()
        for line in log.read_text(encoding="utf-8").splitlines():
            words = line.split("\t")
            for question in QUESTIONS:
                if question in words and "rev-parse" in words:
                    counts[(os.path.realpath(words[words.index("-C") + 1]), question)] += 1
        return counts

    def test_one_view_asks_each_location_question_once_per_folder(self):
        # A record in a linked worktree: its view asks all three questions.
        env = self.env()
        work = env.tmp / "wt"
        env.git("worktree", "add", "-q", str(work), "-b", "task")
        env.repo = work
        self.built(env)
        log, path = self.stand_in(env)
        self.ok(env.flow(env=path))
        counts = self.asked(log)
        self.assertEqual({question for _, question in counts}, set(QUESTIONS))
        self.assertEqual({key: n for key, n in counts.items() if n > 1}, {})

    def test_a_folder_that_became_a_repository_while_the_command_ran_is_seen(self):
        env = self.opened()
        inner = env.repo / "inner"
        inner.mkdir()
        _, path = self.stand_in(env, f"git init -q {shlex.quote(str(inner))}")
        view = self.ok(env.flow(cwd=inner, env=path))
        self.assertIn("No open flow record.", view)

    def test_a_folder_that_was_no_repository_when_first_asked_is_seen(self):
        env = self.env()
        outside = env.tmp / "new"
        outside.mkdir()
        _, path = self.stand_in(env, f"git init -q {shlex.quote(str(outside))}")
        view = self.ok(env.flow(cwd=outside, env=path))
        self.assertIn("No open flow record.", view)
        self.assertNotIn("outside Git", view)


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
        # Python's own account of where each module's code came from.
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
