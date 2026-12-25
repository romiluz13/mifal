"""A build beside a person's unfinished edits: they stay in the person's checkout, and the task's branch holds none."""
import subprocess
import unittest

from flow_env import READ_ENTRY, Env

START = ["--goal", "add returns the sum", "--done", "sum: python3 test_calc.py", *READ_ENTRY]
SMALL = ["--single", "one function", "--stated", "make add return the sum", "--source", "chat"]
BODIES = ("implement", "tdd", "code-review", "retro", "writing-for-agents")


class Beside(unittest.TestCase):
    def env(self):
        """Two packages; the work is in calc.py, the person's in packages/b."""
        env = Env()
        self.addCleanup(env.close)
        for name in ("b.txt", "gone.txt", "old.txt", "run.sh"):
            env.write("packages/b/" + name, f"{name}\n" * 5)
        env.commit("packages")
        return env

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def refused(self, result, *says):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        for words in says:
            self.assertIn(words, result.stderr)
        return result.stderr

    def person(self, env):
        """All that is the person's: every file with its mode, the index and the branch with its commit."""
        files = {str(p.relative_to(env.repo)): (p.stat().st_mode, p.read_bytes()) for p in sorted(env.repo.rglob("*"))
                 if p.is_file() and ".git" not in p.relative_to(env.repo).parts and ".mifal" not in p.relative_to(env.repo).parts}
        return files, (env.repo / ".git" / "index").read_bytes(), env.git("symbolic-ref", "HEAD"), env.git("rev-parse", "HEAD")

    def follow(self, env, said, start):
        """Run the worktree line of a refusal, then the same start there."""
        line = said[said.index("git worktree add"):].split(", then start there")[0]
        subprocess.run(line, shell=True, cwd=env.repo, check=True, capture_output=True, env=env.environment)
        there = env.tmp / "repo-task"
        self.ok(env.flow(*start, cwd=there))
        return there

    def test_the_task_s_branch_holds_nothing_of_the_person_s_edits(self):
        env = self.env()
        env.write("packages/b/b.txt", "half a thought\n")
        before = self.person(env)
        start = ["start", "build", *START, *SMALL, "--read", ",".join(BODIES)]
        said = self.refused(env.flow(*start), "packages/b/b.txt")
        self.assertFalse(env.record.exists())
        there = self.follow(env, said, start)
        home, env.repo = env.repo, there
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.assertEqual(env.git("diff", "--name-only", "master", "HEAD"), "calc.py")
        self.assertEqual(env.git("symbolic-ref", "--short", "HEAD"), "repo-task")
        env.repo = home
        self.assertEqual(self.person(env), before)

    def test_every_kind_of_edit_to_a_tracked_file_is_named_and_left_alone(self):
        def staged(env):
            env.write("packages/b/b.txt", "staged\n")
            env.git("add", "packages/b/b.txt")

        def conflicted(env):
            env.git("switch", "-qc", "theirs")
            env.write("packages/b/b.txt", "theirs\n")
            env.commit("theirs")
            env.git("switch", "-q", "master")
            env.write("packages/b/b.txt", "ours\n")
            env.commit("ours")
            with self.assertRaises(subprocess.CalledProcessError):
                env.git("merge", "-q", "theirs")

        kinds = {"in an unfinished merge": (conflicted, "b.txt"), "staged": (staged, "b.txt"), "deleted": (lambda env: (env.repo / "packages/b/gone.txt").unlink(), "gone.txt"),
                 "renamed": (lambda env: env.git("mv", "packages/b/old.txt", "packages/b/new.txt"), "new.txt"),
                 "mode": (lambda env: (env.repo / "packages/b/run.sh").chmod(0o755), "run.sh")}
        for kind, (edit, name) in kinds.items():
            for route in ("build", "debug"):
                with self.subTest(kind=kind, route=route):
                    env = self.env()
                    edit(env)
                    before = self.person(env)
                    said = self.refused(env.flow("start", route, *START), "packages/b/" + name)
                    self.assertFalse((env.repo / ".mifal").exists())
                    there = self.follow(env, said, ["start", route, *START])
                    self.assertTrue((there / "packages/b/gone.txt").is_file())
                    self.assertEqual(self.person(env), before)

    def test_edits_that_are_the_task_s_own_go_into_a_commit_of_their_own(self):
        env = self.env()
        env.write("calc.py", "def add(a, b):\n    return 1\n")
        env.write("packages/b/b.txt", "half a thought\n")
        self.refused(env.flow("start", "build", *START), "calc.py, packages/b/b.txt", "git commit -m WHY -- FILES")
        env.git("commit", "-qm", "as asked", "--", "calc.py")
        self.assertNotIn("calc.py", self.refused(env.flow("start", "build", *START), "packages/b/b.txt"))
        env.git("checkout", "-q", "--", "packages/b/b.txt")
        self.ok(env.flow("start", "build", *START))

    def test_what_is_no_edit_beside_the_work_refuses_no_start(self):
        for route in ("plan", "research"):
            with self.subTest(route):
                env = self.env()
                env.write("packages/b/b.txt", "half a thought\n")
                self.ok(env.flow("start", route, *START))
        with self.subTest("the record's own folder is tracked"):
            env = self.env()
            env.write(".team/agreement.md", "one\n")
            env.commit("team")
            env.write(".team/agreement.md", "two\n")
            named = ("--record", ".team/state.md")
            env.write("packages/b/b.txt", "half a thought\n")
            said = self.refused(env.flow("start", "build", *START, *named), f"start there with --record {env.repo}/.team/state.md")
            self.assertNotIn("agreement.md", said)
            self.follow(env, said, ["start", "build", *START, "--record", str(env.repo / ".team/state.md")])
            env.git("checkout", "-q", "--", "packages/b/b.txt")
            (env.repo / ".team/state.md").unlink()
            self.ok(env.flow("start", "build", *START, *named))
        with self.subTest("an untracked file"):
            env = self.env()
            env.write("notes.txt", "mine\n")
            self.ok(env.flow("start", "build", *START))
        with self.subTest("a repository without a commit"):
            env = Env()
            self.addCleanup(env.close)
            env.git("update-ref", "-d", "HEAD")
            self.ok(env.flow("start", "build", *START))

    def test_each_worktree_answers_for_its_own_edits(self):
        env = self.env()
        env.write("packages/b/b.txt", "half a thought\n")
        env.git("worktree", "add", "-q", "-b", "repo-task", str(env.tmp / "linked one"))
        self.ok(env.flow("start", "build", *START, cwd=env.tmp / "linked one"))
        self.refused(env.flow("start", "build", *START), f"git worktree add -b repo-task-2 {env.tmp}/repo-task-2 HEAD")
        env.git("worktree", "add", "-q", "--detach", str(env.tmp / "linked two"))
        (env.tmp / "linked two" / "calc.py").write_text("# mine\n")
        self.refused(env.flow("start", "build", *START, cwd=env.tmp / "linked two"), "calc.py",
                     f"git worktree add -b linked-two-task {env.tmp}/linked-two-task HEAD")

    def test_what_a_person_edits_during_the_build_stays_theirs(self):
        env = self.env()
        env.git("switch", "-qc", "fix")
        self.ok(env.flow("start", "build", *START, *SMALL, "--read", ",".join(BODIES)))
        red = env.check_run("red")
        env.fix_code()
        runs = ["--red", red, "--green", env.check_run("green")]
        env.git("commit", "-qm", "fix", "--", "calc.py")
        env.write("packages/b/b.txt", "half a thought\n")
        before = self.person(env)
        self.refused(env.flow("done", "implement", *runs, "--check", env.check_run()),
                     "tracked files hold uncommitted changes: packages/b/b.txt", "commit what this task changed, by path",
                     "an edit that is a person's stays theirs")
        self.assertEqual(self.person(env), before)
        env.git("checkout", "-q", "--", "packages/b/b.txt")
        self.ok(env.flow("done", "implement", *runs, "--check", env.check_run("again")))


if __name__ == "__main__":
    unittest.main()
