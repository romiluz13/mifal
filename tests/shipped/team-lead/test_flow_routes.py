"""Every route but build, from start to a finished record, by its own evidence."""
import sys
import unittest

from flow_routes import BUG, Routes, digest

WORDS = "sum: I compared it with the sources"


class Documents(Routes):
    """Research and plan deliver a document, which is reviewed by its digest."""

    def researched(self, env):
        self.start(env, "research")
        self.ok(env, "done", "source", "--file", self.note(env, "sources.md", "- the language reference\n"))
        self.have(env, "research")
        self.ok(env, "done", "investigate", "--file", self.note(env, "notes.md", "- plus adds\n"))
        result = env.write("docs/adding.md", "Plus adds (language reference, 6.7).\n")
        self.ok(env, "done", "synthesize", "--file", str(result))
        return result

    def test_research_from_start_to_finished(self):
        env = self.env()
        result = self.researched(env)
        self.assertIn(digest(result), self.ok(env))
        self.ok(env, "done", "review", "--findings", self.findings(env, reviewed=f"sha256:{digest(result)}"))
        self.ok(env, "done", "verify", "--source", "https://example.invalid/reference")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn(f"Delivered: {result} sha256:{digest(result)}", report)
        self.assertIn("self-review", report)
        self.assertIn("stated by the agent", report)
        self.finished(env, report)

    def test_a_document_finding_is_fixed_in_the_document_and_looked_at_again(self):
        env = self.env()
        result = self.researched(env)
        found = self.findings(env, "- F1 | adding.md:1 | no date | it may be old", reviewed=digest(result))
        self.ok(env, "findings", found)
        self.no(env, "F1 has no ruling", "done", "review")
        self.no(env, "the document reads the same", "rule", "F1", "upheld", "no date", "--fix", str(result))
        result.write_text(result.read_text() + "Read 2026-12-24.\n")
        self.ok(env, "rule", "F1", "upheld", "no date", "--fix", str(result))
        self.no(env, "nobody looked at", "done", "review")
        self.ok(env, "findings", self.findings(env, reviewed=digest(result), name="again.md"))
        self.ok(env, "done", "review")
        result.write_text("Something else.\n")
        self.no(env, "the review is not finished", "done", "verify", "--source", "https://example.invalid/reference")
        self.assertIn("findings FILE", self.ok(env))
        self.ok(env, "findings", self.findings(env, reviewed=digest(result), name="third.md"))
        self.ok(env, "done", "review")
        self.ok(env, "done", "verify", "--source", "https://example.invalid/reference")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn("F1 upheld", report)
        self.finished(env, report)

    def test_plan_from_start_to_finished_with_one_accepted_plan(self):
        env = self.env()
        self.start(env, "plan")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        plan = env.plan()
        refused = self.no(env, "has no source or reason", "done", "resolve", "--self-settled",
                          self.note(env, "d.md", "- x\n"))
        self.assertIn("done resolve --self-settled FILE", refused)
        self.ok(env, "done", "resolve", "--plan", str(plan))
        self.ok(env, "done", "plan", "--file", str(plan))
        self.ok(env, "done", "review", "--findings", self.findings(env, reviewed=digest(plan)))
        self.ok(env, "done", "verify", "--run", env.run("same", sys.executable, "-c", "pass"))
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.finished(env, report)


class Debug(Routes):
    def test_a_fix_from_start_to_finished_with_no_grilled_plan(self):
        env = self.env()
        self.fixed(env)
        self.assertNotIn("Grilling:", env.text())
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "regression", *self.again(env))
        self.have(env, "retro", "writing-for-agents")
        report = self.ok(env, "done", "retro", "--smooth", "the diff", "--met",
                         f"sum: {env.repo / '.mifal' / 'loop2.json'}")
        self.assertIn("easy to reverse, as the agent judged", report)
        self.assertIn("Delivered: ", report)
        self.finished(env, report)

    def test_the_bug_is_seen_failing_before_anything_else(self):
        env = self.env()
        self.start(env, "debug")
        self.have(env, "diagnosing-bugs")
        self.no(env, "it must fail", "done", "reproduce", "--red", env.run("ok", sys.executable, "-c", "pass"))
        self.no(env, "needs --red", "done", "reproduce")

    def test_the_fix_is_asked_about_and_a_hard_one_is_not_the_agents_alone(self):
        env = self.env()
        self.start(env, "debug")
        self.have(env, "diagnosing-bugs")
        self.ok(env, "done", "reproduce", "--red", env.run("bug", *BUG))
        self.assertIn("hard to reverse", self.ok(env))
        why = ["done", "hypothesis", "--file", self.note(env, "h.md", "1. a constant\n"), "--hard-to-reverse"]
        self.no(env, "is the fix you expect hard to reverse", *why[:-1])
        self.no(env, "a griller or the human", *why, "yes")
        self.no(env, "hard to reverse", *why, "maybe")
        self.no(env, "does not contain the quote", *why, "yes", *self.human(env, "never said"))
        self.ok(env, *why, "yes", *self.human(env))
        self.assertIn("Grilling: human: ", env.text())
        self.assertEqual(self.step(env), "diagnose")

    def test_a_hard_fix_goes_on_with_a_grilled_plan(self):
        env = self.env()
        self.start(env, "debug")
        self.have(env, "diagnosing-bugs")
        self.ok(env, "done", "reproduce", "--red", env.run("bug", *BUG))
        self.ok(env, "done", "hypothesis", "--file", self.note(env, "h.md", "1. a constant\n"),
                "--hard-to-reverse", "yes", "--plan", str(env.plan()))
        self.assertEqual(self.step(env), "diagnose")

    def test_a_regression_test_that_is_the_reproduction_needs_no_second_run(self):
        env = self.env()
        self.diagnosed(env)
        self.have(env, "tdd")
        red = env.run("red", *BUG)
        env.fix_code()
        green = env.run("green", *BUG)
        env.commit("fix")
        self.ok(env, "done", "diagnose", "--red", red, "--green", green, "--check", env.run("check", *BUG))

    def test_no_seam_is_said_and_offers_the_survey(self):
        env = self.env()
        self.diagnosed(env)
        env.fix_code()
        env.commit("fix")
        out = self.ok(env, "done", "diagnose", "--loop", env.run("loop", *BUG), "--no-seam", "two processes race",
                      "--check", env.run("check", sys.executable, "-c", "pass"))
        self.assertIn("improve-codebase-architecture", out)
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "regression", "--loop", env.run("loop2", *BUG))
        self.assertEqual(self.step(env), "retro")

    def test_a_diagnosis_with_no_fix_ends_there(self):
        env = self.env()
        self.diagnosed(env)
        only = ["done", "diagnose", "--diagnosis-only", "the owner fixes it"]
        env.fix_code()
        self.no(env, "calc.py", *only)
        env.commit("a fix")
        self.no(env, "calc.py", *only)
        env.git("reset", "-q", "--hard", "HEAD~1")
        self.ok(env, *only)
        self.assertEqual(self.step(env), "report")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn("the owner fixes it", report)
        self.assertIn("No code was changed", report)
        self.finished(env, report)

    def test_a_commit_after_regression_is_looked_at_and_run_again(self):
        env = self.env()
        self.fixed(env)
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "regression", *self.again(env))
        env.write("LESSONS.md", "x\n")
        env.commit("lesson")
        self.assertIn("nobody looked at", self.ok(env))
        self.ok(env, "findings", self.findings(env, name="again.md"))
        self.ok(env, "done", "review", "--check", env.run("after", sys.executable, "-c", "pass"))
        self.assertEqual(self.step(env), "regression")
        self.no(env, "already served", "done", "regression", *["--loop", str(env.repo / ".mifal" / "loop2.json"),
                                                               "--green", str(env.repo / ".mifal" / "green2.json")])
        self.ok(env, "done", "regression", *self.again(env, "3"))
        self.assertEqual(self.step(env), "retro")


class Review(Routes):
    """A review with no build before it."""

    def changed(self, env):
        env.git("checkout", "-qb", "feature")
        env.fix_code()
        env.commit("a feature")
        env.git("branch", "-f", "base", "HEAD~1")

    def inspected(self, env):
        self.changed(env)
        self.start(env, "review", "--base", "base")
        self.ok(env, "done", "inspect", "--file", self.note(env, "inspect.md", "one file, no spec\n"))
        self.have(env, "code-review")

    def finish(self, env):
        self.ok(env, "done", "substantiate", "--source", "calc.py:2")
        self.ok(env, "done", "verify", "--run", env.run("again", sys.executable, "-B", "test_calc.py"))
        return self.ok(env, "done", "report", "--met", f"sum: {env.run('claim', sys.executable, '-B', 'test_calc.py')}")

    def test_from_start_to_finished_with_a_finding_reported_and_not_fixed(self):
        env = self.env()
        self.inspected(env)
        self.assertIn("Judged: ", self.ok(env))
        self.ok(env, "findings", self.findings(env, "- F1 | calc.py:2 | a string | it joins"))
        self.no(env, "F1 has no ruling", "done", "review")
        self.ok(env, "rule", "F1", "upheld", "seen")
        self.ok(env, "done", "review")
        report = self.finish(env)
        self.assertIn("F1 upheld, reported and not fixed here", report)
        self.assertIn("Reviewed against ", report)
        self.finished(env, report)

    def test_a_fix_made_here_is_looked_at_again(self):
        env = self.env()
        self.inspected(env)
        self.ok(env, "findings", self.findings(env, "- F1 | calc.py:2 | a string | it joins"))
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("fix F1")
        self.ok(env, "rule", "F1", "upheld", "seen", "--fix", "HEAD")
        self.no(env, "ones nobody reviewed", "done", "review")
        self.ok(env, "findings", self.findings(env, name="again.md"))
        self.ok(env, "done", "review", "--check", env.run("after", sys.executable, "-B", "test_calc.py"))
        self.assertIn("F1 upheld (fix commit", self.finish(env))

    def test_a_commit_after_the_review_is_looked_at(self):
        env = self.env()
        self.inspected(env)
        self.ok(env, "done", "review", "--findings", self.findings(env))
        env.write("more.py", "x = 1\n")
        env.commit("more")
        self.no(env, "more.py", "done", "substantiate", "--source", "calc.py:2")

    def test_the_persons_own_loose_files_hold_nothing_and_are_named(self):
        env = self.env()
        self.changed(env)
        env.write("request.md", "the person edits this\n")
        env.write("draft.txt", "the person's\n")
        self.start(env, "review", "--base", "base")
        self.ok(env, "done", "inspect", "--source", "calc.py")
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        report = self.finish(env)
        self.assertIn("draft.txt, request.md", report)
        self.assertIn("the person edits", (env.repo / "request.md").read_text())

    def test_a_review_needs_something_to_measure_against(self):
        env = self.env()
        go = ["start", "review", "--goal", "g", "--done", "a: b", "--read", "engineering-workflow,ask-matt"]
        self.no(env, "--base", *go)
        self.no(env, "is no commit", *go, "--base", "nowhere")
        self.no(env, "nothing to review", *go, "--base", "HEAD")
        env.fix_code()
        refused = self.no(env, "nothing to review", *go, "--base", "HEAD")
        copy = refused.split("the uncommitted changes: ")[1].split(", and start there")[0]
        self.assertIn("git stash create", copy)
        import subprocess
        subprocess.run(copy, shell=True, cwd=env.repo, check=True, capture_output=True, env=env.environment)
        self.ok(env, *go, "--base", "HEAD~1", cwd=env.tmp / "repo-review")
        self.assertIn("a + b", (env.repo / "calc.py").read_text())

    def test_a_reviewed_worktree_that_is_merged_and_removed_is_found_again(self):
        env = self.env()
        self.changed(env)
        main, work = env.repo, env.tmp / "wt"
        env.git("checkout", "-q", "-")
        env.git("worktree", "add", "-q", str(work), "feature")
        (main / ".team").mkdir()
        env.write(".git/info/exclude", ".team/\n")
        named = ("--record", str(main / ".team" / "review.md"))
        self.ok(env, "start", "review", "--base", "base", "--goal", "g", "--done", "a: b", "--read",
                "engineering-workflow,ask-matt,code-review", *named, cwd=work)
        self.ok(env, "done", "inspect", "--source", "calc.py", *named, cwd=work)
        self.ok(env, "done", "review", "--findings", self.findings(env, reviewed=env.git("rev-parse", "feature")),
                *named, cwd=work)
        env.git("merge", "-q", "feature")
        env.git("worktree", "remove", "--force", str(work))
        self.ok(env, "done", "substantiate", "--source", "calc.py:2", *named)
        self.ok(env, "done", "verify", "--source", "calc.py:1", *named)
        self.assertIn("Reviewed against", self.ok(env, "done", "report", "--met", "a: seen", *named))


if __name__ == "__main__":
    unittest.main()
