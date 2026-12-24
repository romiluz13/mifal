"""Review 59's findings: where flow cannot be sure it refuses with a way on, or goes on and writes the fact."""
import sys
import unittest

from test_flow_claims import START
from test_flow_close import BODIES
from test_flow_reopen import F1
from test_flow_place import Placed


def main_of(case, env):
    """Merge the task into main, keep the worktree and go on in main."""
    work = env.repo
    case.merge(env)
    return work


class Work(Placed):
    """Builds whose work is not the usual calc.py fix."""

    def implemented(self, env, files, *how):
        for name, text in files.items():
            env.write(name, text)
        env.commit("work")
        self.ok(env.flow("done", "implement", "--no-behaviour", "texts", "--check",
                         env.run("check", sys.executable, "-c", "pass"), *how))

    def started(self):
        env = self.env()
        self.ok(env.flow(*START, "--single", "s", "--stated", "make add return the sum", "--source",
                         str(env.repo / "request.md"), "--read", "engineering-workflow,ask-matt," + BODIES))
        return env

    def review(self, env, *lines, name="findings.md"):
        return env.flow("findings", self.findings(env, *lines, name=name))

    def fixed(self, env, change):
        self.ok(self.review(env, F1))
        change()
        env.commit("fix F1")
        self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", env.git("rev-parse", "HEAD")))

    def closed(self, env):
        self.ok(self.review(env, name="again.md"))
        self.ok(env.flow("done", "review", "--check", env.run("after", sys.executable, "-c", "pass")))
        return self.ok(env.flow("done", "retro", "--smooth", "s", "--met", f"sum: {env.run('claim', 'true')}"))


class Moves(Work):
    def team_with(self, files):
        """A reviewed team build in a worktree whose implement added `files`."""
        env = self.env()
        env.write(".gitignore", "__pycache__/\n.team/\n")
        env.commit("ignore")
        (env.repo / ".team").mkdir()
        self.main, work = env.repo, env.tmp / "wt"
        env.git("worktree", "add", "-q", str(work), "-b", "task")
        self.named = ("--record", str(self.main / ".team" / "state.md"))
        self.ok(env.flow(*START, "--single", "s", "--stated", "make add return the sum", "--source",
                         str(self.main / "request.md"), "--executor", "worker", "--read",
                         "engineering-workflow,ask-matt," + BODIES, *self.named, cwd=work))
        env.repo, env.out = work, self.main / ".team"
        self.implemented(env, files, *self.named)
        self.ok(env.flow("done", "review", "--findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        return env, work

    def test_u1_a_fix_that_moves_the_work_goes_on(self):
        env = self.started()
        self.implemented(env, {"sub.py": "x = 1\n"})

        def move():
            (env.repo / "lib").mkdir()
            env.git("mv", "sub.py", "lib/sub.py")

        self.fixed(env, move)
        self.closed(env)

    def test_u1_work_under_other_names_is_accepted_with_a_reason_and_said(self):
        env, work = self.team_with({"sub.py": "x = 1\n"})
        env.repo = self.main
        env.write("add.py", "x = 1\n")
        env.commit("squashed and renamed by someone")
        env.git("worktree", "remove", "--force", str(work))
        refused = env.flow("findings", self.findings(env, reviewer="reviewer-1"), *self.named)
        self.assertIn("bring the work here first", refused.stderr)
        self.assertLess(refused.stderr.index("bring the work here first"), refused.stderr.index("--reason"))
        self.ok(env.flow("done", "--here", "--reason", "add.py", *self.named))
        self.ok(env.flow("findings", self.findings(env, reviewer="reviewer-1", name="main.md"), *self.named))
        self.ok(env.flow("done", "review", "--check", env.run("main", "true"), *self.named))
        report = self.ok(self.retro(env, env.run("final", "true")))
        self.assertIn("--reason add.py", report)
        self.assertIn("every file the work changed reads there as before the work", report)


    def test_u9_the_report_names_the_work_that_reads_as_before(self):
        env, work = self.team_with({"a.txt": "a\n", "b.txt": "b\n"})
        env.repo = self.main
        env.write("a.txt", "a\n")
        env.commit("only a reached main")
        env.git("worktree", "remove", "--force", str(work))
        self.ok(env.flow("findings", self.findings(env, reviewer="reviewer-1", name="main.md"), *self.named))
        self.ok(env.flow("done", "review", "--check", env.run("main", "true"), *self.named))
        report = self.ok(self.retro(env, env.run("final", "true")))
        self.assertIn("read as before the work: b.txt", report)


class Modes(Work):
    def mode(self, env, how="+x"):
        env.git("update-index", f"--chmod={how}", "calc.py")
        (env.repo / "calc.py").chmod(0o755 if how == "+x" else 0o644)

    def test_u2_a_mode_change_is_a_fix(self):
        env = self.started()
        self.implemented(env, {"doc.txt": "d\n"})
        self.fixed(env, lambda: self.mode(env))
        self.closed(env)

    def test_u2_a_mode_change_is_work(self):
        env = self.started()
        self.mode(env)
        self.implemented(env, {})
        self.ok(self.review(env))

    def test_u2_a_mode_change_after_review_is_seen(self):
        env = self.reviewed()
        self.mode(env)
        env.commit("mode")
        self.assertIn("calc.py", self.finish(env).stderr)


class Loose(Placed):
    def fix_without_its_file(self, env):
        env.write("helper.py", "def plus(a, b):\n    return a + b\n")
        env.write("calc.py", "from helper import plus\n\n\ndef add(a, b):\n    return plus(a, b)\n")
        env.git("commit", "-qam", "fix F1")
        return env.git("rev-parse", "HEAD")

    def test_u3_a_forgotten_new_file_holds_the_review_after_a_move(self):
        env = self.team()
        (self.main / "my-notes.txt").write_text("private\n")
        main_of(self, env)
        self.ok(env.flow("findings", self.findings(env, F1, reviewer="reviewer-1"), *self.named))
        fix = self.fix_without_its_file(env)
        self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", fix, *self.named))
        refused = env.flow("findings", self.findings(env, name="again.md", reviewer="reviewer-1"), *self.named)
        self.assertIn("helper.py", refused.stderr)
        self.assertNotIn("my-notes.txt", refused.stderr)

    def test_u3_a_solo_record_has_no_exception(self):
        env = self.built()
        env.repo = env.repo.rename(env.tmp / "renamed")
        env.write("stray.txt", "x\n")
        self.assertIn("stray.txt", env.flow("findings", self.findings(env)).stderr)

    def test_u10_a_claim_run_over_a_loose_file_is_refused(self):
        env = self.reviewed()
        env.write("helper.py", "x = 1\n")
        check = env.run("claim", sys.executable, "-B", "-c", "import helper")
        (env.repo / "helper.py").unlink()
        refused = env.flow("done", "retro", "--smooth", "the diff", "--met", f"sum: {check}")
        self.assertIn("helper.py", refused.stderr)
        self.assertIn("commit it, then run again", refused.stderr)

    def test_u10_a_persons_note_in_main_is_named_in_the_claim_line(self):
        env = self.team()
        self.ok(env.flow("done", "review", "--findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        (self.main / "my-notes.txt").write_text("private\n")
        main_of(self, env)
        report = self.ok(self.retro(env, env.check_run("final")))
        [claim] = [line for line in report.splitlines() if line.startswith("Claim sum")]
        self.assertIn("my-notes.txt", claim)
        self.assertIn("Loose there before flow judged it, not looked at: my-notes.txt", report)


class Said(Work):
    def test_u4_files_of_the_record_folder_are_named(self):
        env = self.env()
        env.write(".gitignore", "__pycache__/\ndocs/*.json*\ndocs/state.md\ndocs/re*.md\ndocs/findings.md\ndocs/x*\n")
        env.write("docs/guide.md", "g\n")
        env.commit("docs")
        named = ("--record", str(env.repo / "docs" / "state.md"))
        self.ok(env.flow(*START, "--single", "s", "--stated", "make add return the sum", "--source",
                         str(env.repo / "request.md"), "--executor", "worker", "--read",
                         "engineering-workflow,ask-matt," + BODIES, *named))
        env.out = env.repo / "docs"
        self.ok(env.flow("done", "implement", *env.implemented(), *named))
        self.ok(env.flow("done", "review", "--findings", self.findings(env, reviewer="reviewer-1"), *named))
        env.write("docs/guide.md", "nobody read this\n")
        env.commit("rewrite")
        self.main, self.named = env.repo, named
        report = self.ok(self.retro(env, env.check_run("final")))
        self.assertIn("docs/guide.md", report)

    def test_u5_a_new_branch_is_not_reported_as_a_folder_gone(self):
        env = self.built()
        env.git("checkout", "-q", "-b", "tidy")
        view = self.ok(env.flow())
        self.assertIn("its branch is no longer checked out there", view)
        self.assertNotIn("gone", view)

    def test_u6_a_caller_without_the_work_is_not_offered_here(self):
        env = self.team()
        work, env.repo = env.repo, self.main
        env.write("other.txt", "another ticket\n")
        env.commit("another ticket")
        view = self.view(env)
        self.assertNotIn("done --here", view)
        self.assertIn(f"Review in {work}", view)
        refused = env.flow("done", "review", "--check", env.run("x", "true"), *self.named)
        self.assertNotIn("done --here", refused.stderr)
        self.assertIn(f"review in {work}", refused.stderr)

    def test_u7_the_move_line_says_when_it_is_logged(self):
        env = self.team()
        main_of(self, env)
        self.assertIn("It is logged if you record from here.", self.view(env))

    def test_u8_no_automatic_move_onto_a_detached_head(self):
        env = self.team()
        work, env.repo = env.repo, self.main
        env.git("worktree", "add", "-q", "--detach", str(env.tmp / "detached"), "task")
        env.repo = env.tmp / "detached"
        out = self.ok(env.flow("findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        self.assertNotIn("moved from", out)
        self.assertIn(f"Judged: {work}", out)


if __name__ == "__main__":
    unittest.main()
