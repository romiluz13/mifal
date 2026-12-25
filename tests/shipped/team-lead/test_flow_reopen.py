"""Review 46's findings: what closes review is a tree, later steps find the repository wherever it now is."""
import json
import sys
import unittest

from flow_env import READ_ENTRY
from test_flow_claims import START
from test_flow_close import BODIES, Closing, subprocess_gate

F1 = "- F1 | calc.py:2 | a float | the sum is off"


class Team(Closing):
    """A record in .team of the main checkout; the work and its review are in a worktree."""

    def team(self):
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
        self.ok(env.flow("done", "implement", *env.implemented(), *self.named))
        return env

    def merge_and_remove(self, env):
        work, env.repo = env.repo, self.main
        env.git("merge", "-q", "task")
        env.git("worktree", "remove", "--force", str(work))

    def retro(self, env, check):
        report = env.out / "retro.md"
        report.write_text("## Sources\n- the records\n## Findings\nnone: the run records\n", encoding="utf-8")
        return env.flow("done", "retro", "--retro", str(report), "--met", f"sum: {check}", *self.named)


class Reopen(Closing):
    """P1: a commit or an edit after review closed."""

    def test_a_commit_after_review_reopens_it_and_the_build_finishes(self):
        env = self.reviewed()
        env.write("LESSONS.md", "check the input\n")
        env.commit("lesson")
        refused = self.finish(env)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("LESSONS.md", refused.stderr)
        self.assertIn("findings FILE", refused.stderr)
        view = self.ok(env.flow())
        self.assertIn("nobody looked at", view)
        self.assertIn("findings FILE", view)
        self.ok(env.flow("findings", self.findings(env)))
        self.ok(env.flow("done", "review", "--check", env.check_run("after")))
        report = self.ok(env.flow("done", "retro", "--smooth", "the lesson", "--met",
                                  f"sum: {env.check_run('final')}"))
        self.assertEqual(report.count("Review: self-review"), 2)
        self.assertNotIn("not reviewed", report)

    def test_an_edit_left_loose_is_committed_or_ignored_first(self):
        env = self.reviewed()
        env.write("LESSONS.md", "check the input\n")
        refused = self.finish(env)
        self.assertIn("commit or ignore", refused.stderr)
        self.assertIn("commit or ignore", self.ok(env.flow()))
        env.write(".git/info/exclude", "LESSONS.md\n")
        self.ok(self.finish(env))

    def test_the_same_content_squashed_changes_nothing(self):
        env = self.reviewed()
        env.git("reset", "-q", "--soft", "HEAD~1")
        env.commit("squashed")
        self.ok(self.finish(env))

    def test_reopening_does_not_take_an_old_check_again(self):
        env = self.built()
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("more")
        old = env.check_run("after")
        self.ok(env.flow("done", "review", "--findings", self.findings(env), "--check", old))
        env.write("LESSONS.md", "x\n")
        env.commit("lesson")
        self.ok(env.flow("findings", self.findings(env)))
        refused = env.flow("done", "review", "--check", old)
        self.assertIn("already served another step", refused.stderr)

    def test_nothing_to_look_at_cannot_reopen(self):
        env = self.reviewed()
        refused = env.flow("findings", self.findings(env))
        self.assertIn("nothing to look at", refused.stderr)

    def test_a_retro_written_before_review_reopened_still_counts(self):
        env = self.reviewed()
        retro = env.repo / ".mifal" / "retro.md"
        retro.write_text("## Sources\n- s\n## Findings\nnone: the run records\n", encoding="utf-8")
        env.write("LESSONS.md", "x\n")
        env.commit("lesson")
        self.ok(env.flow("findings", self.findings(env)))
        self.ok(env.flow("done", "review", "--check", env.check_run("after")))
        self.ok(env.flow("done", "retro", "--retro", str(retro), "--met", f"sum: {env.check_run('final')}"))


class Gone(Team):
    """P2: the reviewed worktree was merged and removed."""

    def test_removed_before_review_closed(self):
        env = self.team()
        self.merge_and_remove(env)
        self.ok(env.flow("done", "review", "--findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        self.ok(self.retro(env, env.out.parent / ".team" / "check.json"))

    def test_removed_after_review_closed(self):
        env = self.team()
        self.ok(env.flow("done", "review", "--findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        self.merge_and_remove(env)
        self.ok(self.retro(env, env.out / "check.json"))
        gate = subprocess_gate(env, env.out / "state.md")
        self.assertEqual(gate.returncode, 0, gate.stderr)

    def test_merged_into_other_work_is_looked_at_again(self):
        env = self.team()
        self.ok(env.flow("done", "review", "--findings", self.findings(env, reviewer="reviewer-1"), *self.named))
        work, env.repo = env.repo, self.main
        env.write("other.txt", "another ticket\n")
        env.commit("another ticket")
        env.repo = work
        self.merge_and_remove(env)
        refused = self.retro(env, env.run("merged", sys.executable, "-B", "test_calc.py"))
        self.assertIn("other.txt", refused.stderr)


class DroppedFix(Closing):
    """P3: the report names no fix the delivered branch lacks without saying so."""

    def ruled(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, F1)))
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("fix F1")
        fix = env.git("rev-parse", "HEAD")
        self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", fix))
        return env, fix

    def test_a_fix_reset_away_must_be_ruled_again(self):
        env, _ = self.ruled()
        env.git("reset", "-q", "--hard", "HEAD~1")
        view = self.ok(env.flow())
        self.assertIn('rule F1 upheld "WHY" --fix COMMIT', view)
        refused = env.flow("done", "review")
        self.assertIn("is not in", refused.stderr)

    def test_a_fix_amended_after_the_close_is_reported_as_history(self):
        env, fix = self.ruled()
        self.ok(env.flow("findings", self.findings(env, name="again.md")))
        self.ok(env.flow("done", "review", "--check", env.check_run("after")))
        env.git("commit", "-q", "--amend", "-m", "fix F1, reworded")
        report = self.ok(self.finish_on(env, env.check_run("final")))
        self.assertIn(f"fix commit {fix[:12]}", report)
        self.assertIn("not in the delivered history", report)

    def finish_on(self, env, check):
        return env.flow("done", "retro", "--smooth", "s", "--met", f"sum: {check}")


class ForLater(Team):
    def test_p4_the_printed_report_names_the_retro_where_it_now_is(self):
        env = self.reviewed()
        retro = env.repo / ".mifal" / "retro.md"
        retro.write_text("## Sources\n- s\n## Findings\nnone: the run records\n", encoding="utf-8")
        report = self.ok(env.flow("done", "retro", "--retro", str(retro), "--met",
                                  f"sum: {env.repo / '.mifal' / 'check.json'}"))
        [line] = [x for x in report.splitlines() if x.startswith("Retrospective")]
        self.assertIn("/done/", line)

    def test_p5_a_claim_names_the_command_it_ran(self):
        env = self.reviewed()
        self.assertIn("test_calc.py`", self.ok(self.finish(env)))

    def test_p6_a_skipped_look_lists_what_changed(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, F1)))
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.write("extra.py", "DROP = 1\n")
        env.commit("fix F1")
        self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", env.git("rev-parse", "HEAD")))
        check = env.check_run("after")
        self.ok(env.flow("done", "review", "--no-rereview", "small", "--check", check))
        self.assertIn("calc.py, extra.py", self.ok(env.flow("done", "retro", "--smooth", "s", "--met", f"sum: {check}")))

    def test_p7_a_rewritten_or_deleted_ruling_fails_the_gate_without_git(self):
        env = self.team()
        self.ok(env.flow("findings", self.findings(env, F1, reviewer="reviewer-1"), *self.named))
        self.ok(env.flow("rule", "F1", "rejected", "no", *self.named))
        self.ok(env.flow("done", "review", *self.named))
        self.merge_and_remove(env)
        record = env.out / "state.md"
        text = record.read_text()
        record.write_text(text.replace('"verdict": "rejected"', '"verdict": "later"'))
        self.assertIn("rulings are not the ones", subprocess_gate(env, record).stderr)
        record.write_text("\n".join(x for x in text.splitlines() if '"event": "ruling"' not in x) + "\n")
        self.assertIn("F1 has no ruling", subprocess_gate(env, record).stderr)

    def test_p8_a_renamed_project_keeps_its_evidence(self):
        env = self.built()
        moved = env.tmp / "renamed"
        env.repo.rename(moved)
        env.repo = moved
        self.ok(env.flow("done", "review", "--findings", self.findings(env)))
        self.ok(self.finish(env))

    def test_p8_an_older_record_with_absolute_paths_still_reads(self):
        env = self.built()
        env.record.write_text(env.text().replace("././../", f"{env.repo}/").replace("././", f"{env.repo}/.mifal/"))
        self.ok(env.flow("done", "review", "--findings", self.findings(env)))

    def test_p9_a_printed_placeholder_is_no_reason_for_one_session(self):
        env = self.env()
        refused = env.flow(*START, "--single", "WHY", "--stated", "make add return the sum", "--source",
                           str(env.repo / "request.md"), *READ_ENTRY)
        self.assertIn("--single needs one line of why", refused.stderr)


if __name__ == "__main__":
    unittest.main()
