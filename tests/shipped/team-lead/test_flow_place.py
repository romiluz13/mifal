"""Review 49's findings: the judged checkout is recorded, shown and moved only by a visible event."""
import subprocess
import sys
import unittest

from flow_env import Env
from test_flow_close import Closing, subprocess_gate
from test_flow_reopen import F1, Team


class Placed(Team):
    def reviewed_team(self):
        env = self.team()
        self.ok(env.flow("done", "review", "--findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        return env

    def other_ticket(self, env, name="other.txt"):
        work, env.repo = env.repo, self.main
        env.write(name, "another ticket\n")
        env.commit("another ticket")
        env.repo = work

    def merge(self, env, *how):
        """Merge the task into main and go on there, keeping the worktree."""
        self.wt, env.repo = env.repo, self.main
        if "squash" in how:
            env.git("merge", "-q", "--squash", "task")
            env.commit("squash merge")
        else:
            env.git("merge", "-q", "--no-edit", "task")

    def view(self, env):
        return self.ok(env.flow(*self.named))


class Kept(Placed):
    """R3: the worktree is merged and kept, and the lead goes on in the main checkout."""

    def test_a_merged_checkout_becomes_the_judged_one_and_nothing_is_stuck(self):
        env = self.reviewed_team()
        self.other_ticket(env)
        self.merge(env)
        view = self.view(env)
        self.assertIn(f"Judged: {self.main}", view)
        self.assertIn("other.txt", view)
        self.ok(env.flow("findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        self.ok(env.flow("done", "review", "--check", env.check_run("after"), *self.named))
        report = self.ok(self.retro(env, env.check_run("final")))
        self.assertIn(f"Delivered: {self.main}", report)

    def test_a_refused_done_that_moves_the_judged_checkout_says_so_once(self):
        for found, closes in ((F1, False), ("none: the diff", True)):
            with self.subTest(closes=closes):
                env = self.team()
                self.merge(env)
                result = env.flow("done", "review", "--findings", self.findings(env, found, reviewer="reviewer-1"),
                                  *self.named)
                self.assertEqual(result.returncode == 0, closes, result.stderr)
                self.assertEqual(result.stdout.count("Judged checkout moved from"), 1, result.stdout)
                self.assertNotIn("Judged checkout moved", self.view(env))

    def test_after_a_squash_the_view_offers_here_and_the_report_never_stays_silent(self):
        env = self.reviewed_team()
        self.other_ticket(env)
        self.merge(env, "squash")
        view = self.view(env)
        self.assertIn(f"Judged: {self.wt}", view)
        self.assertIn("done --here", view)
        report = self.ok(self.retro(env, env.out / "check.json"))
        self.assertIn(f"Delivered: {self.wt}", report)
        self.assertIn("holds other content", report)

    def test_here_moves_the_judged_checkout_and_it_does_not_move_back(self):
        env = self.reviewed_team()
        self.other_ticket(env)
        self.merge(env, "squash")
        self.assertIn("moved from", self.ok(env.flow("done", "--here", *self.named)))
        env.repo = self.wt
        self.assertIn(f"Judged: {self.main}", self.view(env))

    def test_a_refusal_names_what_it_judged(self):
        env = self.reviewed_team()
        self.other_ticket(env)
        self.merge(env, "squash")
        refused = self.retro(env, env.check_run("main"))
        self.assertIn(f"judged: {self.wt} at ", refused.stderr)
        self.assertIn("done --here", refused.stderr)


class Reverted(Closing):
    """R2: a fix that was undone is not reported as the fix."""

    def ruled(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, F1)))
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("fix F1")
        self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", env.git("rev-parse", "HEAD")))
        return env

    def test_reverted_before_the_second_look(self):
        env = self.ruled()
        env.git("revert", "--no-edit", "HEAD")
        self.assertIn('rule F1 upheld "WHY" --fix COMMIT', self.ok(env.flow()))
        self.assertIn("undone", env.flow("done", "review").stderr)

    def test_reverted_after_review_closed(self):
        env = self.ruled()
        self.ok(env.flow("findings", self.findings(env)))
        self.ok(env.flow("done", "review", "--check", env.check_run("after")))
        env.git("revert", "--no-edit", "HEAD")
        self.ok(env.flow("findings", self.findings(env, name="again.md")))
        self.ok(env.flow("done", "review", "--check", env.check_run("again")))
        report = self.ok(env.flow("done", "retro", "--smooth", "s", "--met", f"sum: {env.check_run('final')}"))
        self.assertIn("undone", report)


class Names(Closing):
    """R1: a folder whose path holds what JSON escapes."""

    def test_an_awkward_folder_name_finishes(self):
        for name in ("projé", 'q"q', "back\\slash"):
            with self.subTest(name):
                env = Env(name=name)
                self.addCleanup(env.close)
                self.reviewed(env)
                self.ok(self.finish(env))
                gate = subprocess_gate(env, self.done_record(env))
                self.assertEqual(gate.returncode, 0, gate.stderr)


class Gone(Placed):
    def test_r4_a_tracked_record_folder_is_not_the_work(self):
        env = self.env()
        env.write(".gitignore", "__pycache__/\n")
        env.write(".team/lessons.md", "l\n")
        env.commit("track .team")
        self.main, work = env.repo, env.tmp / "wt"
        env.git("worktree", "add", "-q", str(work), "-b", "task")
        from test_flow_claims import START
        from test_flow_close import BODIES
        self.named = ("--record", str(self.main / ".team" / "state.md"))
        self.ok(env.flow(*START, "--single", "s", "--stated", "make add return the sum", "--source",
                         str(self.main / "request.md"), "--executor", "worker", "--read",
                         "engineering-workflow,ask-matt," + BODIES, *self.named, cwd=work))
        env.repo, env.out = work, self.main / ".team"
        self.ok(env.flow("done", "implement", *env.implemented(), *self.named))
        self.ok(env.flow("done", "review", "--findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        work, env.repo = env.repo, self.main
        env.git("merge", "-q", "--no-edit", "task")
        env.git("worktree", "remove", "--force", str(work))
        env.git("add", "-A")
        env.git("commit", "-qm", "the records")
        self.assertIn("done retro", self.view(env))
        self.ok(self.retro(env, env.out / "check.json"))

    def test_r5_objects_collected_after_a_squash(self):
        env = self.reviewed_team()
        self.merge(env, "squash")
        env.git("worktree", "remove", "--force", str(self.wt))
        env.git("branch", "-D", "task")
        env.git("reflog", "expire", "--expire=now", "--all")
        env.git("gc", "-q", "--prune=now")
        self.ok(self.retro(env, env.check_run("after-gc")))

    def test_r6_another_ticket_at_the_same_path(self):
        env = self.reviewed_team()
        self.merge(env)
        env.git("worktree", "remove", "--force", str(self.wt))
        env.git("worktree", "add", "-q", str(self.wt), "-b", "task2")
        (self.wt / "ticket2.txt").write_text("someone else's work\n")
        view = self.view(env)
        self.assertIn(f"Judged: {self.main}", view)
        self.assertNotIn("ticket2.txt", view)

    def test_r7_a_worktree_removed_unmerged_does_not_finish_without_the_work(self):
        env = self.reviewed_team()
        work, env.repo = env.repo, self.main
        env.git("worktree", "remove", "--force", str(work))
        refused = self.retro(env, env.run("claim", sys.executable, "-c", "pass"))
        self.assertIn("none of what implement changed", refused.stderr)

    def test_r7_here_does_not_move_to_a_checkout_without_the_work(self):
        env = self.reviewed_team()
        env.repo = self.main
        self.assertIn("none of what implement changed", env.flow("done", "--here", *self.named).stderr)

    def test_r10_a_persons_own_loose_file_is_named_not_refused(self):
        env = self.team()
        (self.main / "my-notes.txt").write_text("private\n")
        self.ok(env.flow("done", "review", "--findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        self.merge(env)
        env.git("worktree", "remove", "--force", str(self.wt))
        report = self.ok(self.retro(env, env.out / "check.json"))
        self.assertIn("In no commit, not looked at, first seen when the judging moved there: my-notes.txt", report)


class NotHere(Placed):
    def test_here_needs_a_checkout_of_the_repository(self):
        env = self.reviewed_team()
        refused = env.flow("done", "--here", *self.named, cwd=env.tmp)
        self.assertIn("--here needs a checkout of the repository", refused.stderr)


class Lines(Closing):
    def test_r8_a_finished_record_passes_after_a_rename(self):
        env = self.reviewed()
        self.ok(self.finish(env))
        moved = env.tmp / "renamed"
        env.repo.rename(moved)
        env.repo = moved
        gate = subprocess_gate(env, self.done_record(env))
        self.assertEqual(gate.returncode, 0, gate.stderr)

    def test_r9_a_linked_worktree_is_told_it_holds_the_record(self):
        env = self.env()
        work = env.tmp / "wt"
        env.git("worktree", "add", "-q", str(work), "-b", "side")
        env.repo = work
        self.built(env)
        self.assertIn("removing it removes this record", self.ok(env.flow()))
        self.ok(env.flow("done", "review", "--findings", self.findings(env)))
        self.assertIn("removing it removes this record", self.ok(self.finish(env)))

    def test_the_view_names_the_judged_folder_from_review_on(self):
        env = self.built()
        self.assertIn(f"Judged: {env.repo} at {env.git('rev-parse', '--short=12', 'HEAD')}", self.ok(env.flow()))
        self.assertLessEqual(len(self.ok(env.flow()).encode()), 1500)

    def test_r12_the_line_says_what_was_compared(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, F1)))
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("tidy")
        env.write("doc.txt", "d\n")
        env.commit("says it fixes F1")
        self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", env.git("rev-parse", "HEAD")))
        self.ok(env.flow("findings", self.findings(env, name="again.md")))
        self.ok(env.flow("done", "review", "--check", env.check_run("after")))
        report = self.ok(env.flow("done", "retro", "--smooth", "s", "--met", f"sum: {env.check_run('final')}"))
        self.assertIn("calc.py changed between the reviewed commit and the fix", report)


if __name__ == "__main__":
    unittest.main()
