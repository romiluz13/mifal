"""Every route but build, from start to a finished record, by its own evidence."""
import sys
import unittest

from flow_routes import BUG, SAID, Routes, digest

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
        owed = self.ok(env)
        self.assertIn(digest(result), owed)
        self.assertIn("told to start no agents", owed)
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
        self.have(env, "grilling")
        refused = self.no(env, "has no source or reason", "done", "resolve", "--away", "nobody is here",
                          "--self-settled", self.note(env, "d.md", "- x\n"))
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
        self.have(env, "diagnosing-bugs", "grilling")
        self.ok(env, "done", "reproduce", "--red", env.run("bug", *BUG))
        self.assertIn("hard to reverse", self.ok(env))
        why = [*self.guessed(env), "--hard-to-reverse"]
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
        self.ok(env, *self.guessed(env), "--hard-to-reverse", "yes", "--plan", str(env.plan()))
        self.assertEqual(self.step(env), "diagnose")

    def test_a_regression_test_that_is_the_reproduction_needs_no_second_run(self):
        env = self.env()
        self.diagnosed(env)
        self.have(env, "tdd")
        red = env.run("red", *BUG)
        env.fix_code()
        green = env.run("green", *BUG)
        env.commit("fix")
        self.ok(env, "done", "diagnose", "--red", red, "--green", green, "--check", env.run("check", *BUG),
                "--cause", "1")

    def test_no_seam_is_said_and_offers_the_survey(self):
        env = self.env()
        self.diagnosed(env)
        env.fix_code()
        env.commit("fix")
        out = self.ok(env, "done", "diagnose", "--loop", env.run("loop", *BUG), "--no-seam", "two processes race",
                      "--check", env.run("check", sys.executable, "-c", "pass"), "--cause", "1")
        self.assertIn("improve-codebase-architecture", out)
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "regression", "--loop", env.run("loop2", *BUG))
        self.assertEqual(self.step(env), "retro")

    def test_a_diagnosis_with_no_fix_ends_there(self):
        env = self.env()
        self.diagnosed(env)
        only = ["done", "diagnose", "--diagnosis-only", "the owner fixes it", "--cause", "1"]
        env.fix_code()
        self.no(env, "calc.py", *only)
        env.commit("a fix")
        self.no(env, "calc.py", *only)
        env.git("reset", "-q", "--hard", "HEAD~1")
        self.ok(env, *only)
        self.assertEqual(self.step(env), "report")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn("the owner fixes it", report)
        self.assertIn("reads as at the start", report)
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


class DebugByTheBook(Routes):
    """What diagnosing-bugs asks beside the fix: a minimal case, a ranked list the human sees, no probe left."""

    def reproduced(self, env):
        self.start(env, "debug")
        self.have(env, "diagnosing-bugs")
        self.ok(env, "done", "reproduce", "--red", env.run("bug", *BUG))

    def test_hypothesis_names_the_smallest_failing_command_and_the_ranked_list(self):
        env = self.env()
        self.reproduced(env)
        easy = ["--hard-to-reverse", "no"]
        good = self.guessed(env)
        self.no(env, "needs --minimised", *good[:4], *easy)
        self.no(env, "it must still fail", *good[:4], "--minimised", env.run("ok", sys.executable, "-c", "pass"), *easy)
        self.no(env, "3 to 5", *self.guessed(env, "it is the constant\n"), *easy)
        small = env.run("small", sys.executable, "-B", "-c", "from calc import add; assert add(0, 1)")
        out = self.ok(env, *self.guessed(env)[:4], "--minimised", small, *easy)
        self.assertIn("Show the human", out)
        self.ok(env, "done", "diagnose", "--diagnosis-only", "the owner fixes it", "--cause", "1")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn("assert add(0, 1)", report)
        self.assertNotIn("Show the human", report)
        self.assertLess(report.index("1. add returns a constant"), report.index("3. the arguments are swapped"))

    def test_a_tagged_probe_left_in_the_fix_is_refused(self):
        env = self.env()
        self.diagnosed(env)
        self.have(env, "tdd")
        env.write("probe.py", "print('[DEBUG-a4f2] here')\n")
        flags = self.fixing(env)
        self.no(env, "probe.py", "done", "diagnose", *flags)
        env.git("rm", "-q", "probe.py")
        env.write("notes.md", "grep for [DEBUG-...] when done\n")
        env.commit("take the probe out")
        flags[flags.index("--check") + 1] = env.run("check2", sys.executable, "-B", "-c", "import test_calc, test_add")
        self.ok(env, "done", "diagnose", *flags)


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
        self.assertIn("Judged against ", report)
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
        env.repo = env.repo.rename(env.tmp / "renamed")
        self.assertNotIn("uncommitted", self.ok(env))
        report = self.finish(env)
        self.assertIn("there when the review began", report)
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
        self.assertIn("Judged against", self.ok(env, "done", "report", "--met", "a: seen", *named))


ISSUE = "https://example.invalid/issues/7"


class Triage(Routes):
    def opened(self, env):
        self.start(env, "triage")
        self.assertEqual(self.step(env), "scope")
        self.no(env, "needs the read of triage", "done", "scope", "--tracker", ISSUE)
        self.have(env, "triage")
        self.ok(env, "done", "scope", "--tracker", ISSUE)

    def recommended(self, env):
        self.context(env)
        self.ok(env, *self.RECOMMEND, *self.human(env))

    RECOMMEND = ["done", "recommend", "--tracker", ISSUE, "--note", "bug, ready-for-agent"]

    def context(self, env):
        self.opened(env)
        self.ok(env, "done", "context", "--tracker", ISSUE, "--note", "no such function yet, none rejected before")

    def test_a_recommendation_waits_for_the_humans_direction(self):
        env = self.env()
        self.context(env)
        self.no(env, "--quote and --source", *self.RECOMMEND)
        self.no(env, "does not hold the words", *self.RECOMMEND, *self.human(env, "never said"))
        self.ok(env, *self.RECOMMEND, *self.human(env))
        self.assertEqual(self.step(env), "verify-claim")

    def test_with_nobody_there_the_issue_stays_needs_triage(self):
        env = self.env()
        self.context(env)
        away = [*self.RECOMMEND, "--away", "the maintainer is asleep"]
        self.no(env, "needs-triage", *away)
        self.no(env, "needs-triage", *away, "--state", "ready-for-agent")
        self.no(env, "--away", *self.RECOMMEND, "--away", "WHY", "--state", "needs-triage")
        self.no(env, "--away", *away, "--state", "needs-triage", *self.human(env))
        self.ok(env, *away, "--state", "needs-triage")
        self.ok(env, "done", "verify-claim", "--claim", "failed", "--source", "calc.py:1")
        self.ok(env, "done", "grill", "--no-grill", "nobody to ask")
        out = ["done", "outcome", "--tracker", ISSUE, "--category", "bug", "--state"]
        self.no(env, "needs-triage", *out, "ready-for-agent")
        self.no(env, "needs-triage", *out, "wontfix", *self.human(env))
        self.ok(env, *out, "needs-triage")
        report = self.ok(env, "done", "report", "--met", "sum: waiting")
        self.assertIn("the maintainer is asleep", report)

    def test_the_human_who_comes_back_directs_after_all(self):
        env = self.env()
        self.context(env)
        self.ok(env, *self.RECOMMEND, "--away", "asleep", "--state", "needs-triage")
        self.ok(env, "back", "recommend", "--reason", "the human is here")
        self.ok(env, *self.RECOMMEND[:-1], "bug, ready", *self.human(env))
        self.ok(env, "done", "verify-claim", "--claim", "failed", "--source", "calc.py:1")
        self.ok(env, "done", "grill", "--no-grill", "clear")
        self.ok(env, "done", "outcome", "--tracker", ISSUE, "--state", "ready-for-agent", "--category", "bug")

    def test_from_start_to_finished_with_a_bug_confirmed(self):
        env = self.env()
        self.recommended(env)
        self.ok(env, "done", "verify-claim", "--claim", "confirmed", "--run", env.run("bug", *BUG))
        self.ok(env, "done", "grill", "--no-grill", "the steps say it all")
        self.ok(env, "done", "outcome", "--state", "ready-for-agent", "--category", "bug", "--tracker",
                ISSUE + "#comment-1")
        report = self.ok(env, "done", "report", "--met", "sum: the brief is posted")
        self.assertIn("ready-for-agent", report)
        self.assertIn("as the agent recorded it", report)
        self.finished(env, report)

    def test_closing_someones_request_waits_for_the_human(self):
        env = self.env()
        self.recommended(env)
        self.ok(env, "done", "verify-claim", "--claim", "failed", "--source", "calc.py:1")
        self.have(env, "grilling", "domain-modeling")
        self.ok(env, "done", "grill", *self.human(env))
        out = ["done", "outcome", "--state", "wontfix", "--category", "bug", "--tracker", ISSUE]
        self.no(env, "--quote and --source", *out)
        self.no(env, "--quote and --source", *out, "--quote", "close it")
        self.no(env, "stand for", *out, "--quote", "WORDS", "--source", "WHERE")
        self.no(env, "does not hold the words", *out, *self.human(env, "never said"))
        self.ok(env, *out, *self.human(env))
        report = self.ok(env, "done", "report", "--met", "sum: closed")
        self.assertIn(f'The human at outcome: "{SAID}"', report)
        self.finished(env, report)

    def test_the_humans_side_of_the_interview_is_never_the_agents(self):
        env = self.env()
        self.recommended(env)
        self.ok(env, "done", "verify-claim", "--claim", "insufficient", "--note", "no steps to repeat it")
        settled = self.note(env, "d.md", "- a | source: x | cost: y | reversible: yes\n")
        self.no(env, "human's", "done", "grill", "--self-settled", settled)
        self.no(env, "human's", "done", "grill", "--plan", str(env.plan()))
        self.no(env, "human's", "done", "grill")
        self.have(env, "grilling", "domain-modeling")
        self.no(env, "--source", "done", "grill", "--quote", "yes")
        self.ok(env, "done", "grill", "--quote", "yes, only integers", "--source", "the chat of today")
        self.assertRegex(env.text(), r"Grilling: human: yes, only integers \| the chat of today")

    def test_a_pointer_says_what_it_shows_and_serves_one_step(self):
        env = self.env()
        self.opened(env)
        self.no(env, "--note", "done", "context", "--tracker", ISSUE)
        self.no(env, "is no web address", "done", "context", "--tracker", "the board", "--note", "x")
        self.ok(env, "done", "context", "--tracker", ISSUE, "--note", "nothing like it")
        self.no(env, "already closed step context", "done", "recommend", "--tracker", ISSUE, "--note", "nothing like it",
                *self.human(env))


class Wayfinder(Routes):
    def test_charting_from_start_to_finished(self):
        env = self.env()
        self.start(env, "wayfinder", "--mode", "chart")
        self.have(env, "wayfinder", "grilling", "domain-modeling")
        self.ok(env, "done", "scope", "--tracker", "docs/agents/issue-tracker.md")
        settled = self.note(env, "d.md", "- a | source: x | cost: y | reversible: yes\n")
        for step, words in (("destination", "take the plus operator"), ("frontier", "yes, close it")):
            self.no(env, "human's", "done", step, "--self-settled", settled)
            self.no(env, "human's", "done", step, "--no-grill", "it is clear")
            if step == "frontier":
                self.assertIn("no map is needed", self.ok(env))
            self.ok(env, "done", step, *self.human(env, words))
        env.write(".scratch/sums/map.md", "## Destination\n")
        env.write(".scratch/sums/issues/01.md", "Type: grilling\n")
        self.ok(env, "done", "map", "--tracker", ".scratch/sums/map.md")
        self.ok(env, "done", "tickets", "--tracker", ".scratch/sums/issues/01.md")
        self.have(env, "research")
        self.ok(env, "done", "research", "--tracker", ".scratch/sums/map.md", "--note", "no research tickets")
        report = self.ok(env, "done", "report", "--met", "sum: the map is there")
        self.assertIn("to-spec", report)
        self.finished(env, report)

    def worked(self, env):
        self.start(env, "wayfinder", "--mode", "work")
        self.have(env, "wayfinder")
        self.ok(env, "done", "scope", "--tracker", ISSUE)
        self.ok(env, "done", "claim", "--tracker", "#8")

    def test_working_a_ticket_from_start_to_finished(self):
        env = self.env()
        self.worked(env)
        resolve = ["done", "resolve", "--tracker", "#8", "--note", "plus", "--type"]
        for human in ("grilling", "prototype"):
            self.no(env, "--quote and --source", *resolve, human)
        self.no(env, "--type is", *resolve, "chat")
        self.have(env, "grilling", "domain-modeling")
        self.ok(env, *resolve, "grilling", *self.human(env))
        self.ok(env, "done", "record", "--tracker", "#8", "--tracker", ISSUE, "--note", "closed, and on the map")
        report = self.ok(env, "done", "report", "--met", "sum: resolved")
        self.assertIn("to-spec", report)
        self.assertIn("new session", report)
        self.finished(env, report)

    def test_a_research_ticket_is_the_agents_to_resolve(self):
        env = self.env()
        self.worked(env)
        resolve = ["done", "resolve", "--tracker", "#8", "--note", "the reference says so", "--type", "research"]
        self.no(env, "needs the read of research", *resolve)
        self.have(env, "research")
        self.ok(env, *resolve)
        self.assertEqual(self.step(env), "record")


class Tracker(Routes):
    def test_triage_and_wayfinder_wait_for_the_tracker_file(self):
        env = self.env(tracker=False)
        go = ["--goal", "g", "--done", "a: b", "--read", "engineering-workflow,ask-matt"]
        for route in (["triage"], ["wayfinder", "--mode", "chart"], ["wayfinder", "--mode", "work"]):
            refused = self.no(env, "issue-tracker.md", "start", *route, *go)
            self.assertIn("load setup-matt-pocock-skills", refused)
        env.write("docs/agents/issue-tracker.md", "")
        self.no(env, "issue-tracker.md", "start", "triage", *go)
        env.write("docs/agents/issue-tracker.md", "GitHub\n")
        self.no(env, "--mode", "start", "wayfinder", *go)
        self.ok(env, "start", "triage", *go)


class Words(Routes):
    """What flow prints beside the step."""

    def test_the_offers_and_the_boundary_follow_ask_matt(self):
        env = self.env()
        self.start(env, "build", "--single", "one line", "--stated", SAID, "--source", str(env.repo / "chat.md"))
        self.have(env, "implement", "tdd")
        out = self.ok(env)
        self.assertRegex(out, r"side task found mid-phase[^;]*: handoff")
        self.assertIn(": prototype", out)
        red = env.run("red", *BUG)
        env.fix_code()
        green = env.run("green", *BUG)
        env.commit("fix")
        out = self.ok(env, "done", "implement", "--red", red, "--green", green, "--check", env.run("check", *BUG))
        self.assertRegex(out, r"before its body is written: pr")
        line = next(r for r in out.splitlines() if r.startswith("Closed implement."))
        at = [line.index(word) for word in ("continue", "clear", "handoff", "subagent", "compact")]
        self.assertEqual(at, sorted(at), line)
        out = self.ok(env, "back", "implement", "--reason", "x")
        self.have(env)
        red = env.run("red2", sys.executable, "-B", "-c", "import nothing_there")
        env.write("nothing_there.py", "")
        green = env.run("green2", sys.executable, "-B", "-c", "import nothing_there")
        env.commit("more")
        out = self.ok(env, "done", "implement", "--red", red, "--green", green, "--check", env.run("check2", *BUG),
                      "--boundary", "clear", "--reason", "disposable")
        self.assertIn("Closed implement. Boundary: clear.\n", out)


class Turns(Routes):
    """cut, back and route: the human takes a step out, the agent goes back or changes its mind."""

    def built(self, env):
        """A small build, up to its review."""
        self.start(env, "build", "--single", "one line", "--stated", SAID, "--source", str(env.repo / "chat.md"))
        self.have(env, "implement", "tdd")
        red = env.run("red", *BUG)
        env.fix_code()
        green = env.run("green", *BUG)
        env.commit("fix")
        self.ok(env, "done", "implement", "--red", red, "--green", green, "--check", env.run("check", *BUG))
        self.have(env, "code-review")

    def close_review(self, env):
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.have(env, "retro", "writing-for-agents")

    def test_a_cut_from_a_source_too_long_to_check_asks_for_a_smaller_one(self):
        env = self.env()
        self.start(env, "build")
        long = self.note(env, "log.md", "x\n" * 1_100_000 + "skip the retro please\n")
        self.no(env, "cite the part the human wrote in a smaller file", "cut", "retro", "--quote", "skip the retro please",
                "--source", long)

    def test_only_the_human_cuts_a_step(self):
        env = self.env()
        self.start(env, "research")
        cut = ["cut", "review"]
        self.no(env, "--quote and --source", *cut)
        self.no(env, "--quote and --source", *cut, "--quote", "no review")
        self.no(env, "stand for", *cut, "--quote", "WORDS", "--source", "WHERE")
        self.no(env, "names the record itself", *cut, "--quote", "research", "--source", ".mifal/flow.md")
        self.no(env, "does not hold the words", *cut, *self.human(env, "skip it"))
        self.no(env, "no step", "cut", "retro", *self.human(env))
        self.no(env, "cannot be cut", "cut", "scope", *self.human(env))
        self.no(env, "cannot be cut", "cut", "report", *self.human(env))
        out = self.ok(env, *cut, *self.human(env))
        self.assertNotIn("review", out.split("Then: ")[1].splitlines()[0])
        self.assertIn("Review: cut by the human", env.text())
        self.no(env, "already cut", *cut, *self.human(env))
        self.have(env, "research")
        self.ok(env, "done", "source", "--source", "https://example.invalid/0")
        self.ok(env, "done", "investigate", "--source", "https://example.invalid/a")
        env.write("docs/out.md", "found\n")
        self.ok(env, "done", "synthesize", "--file", "docs/out.md")
        self.assertEqual(self.step(env), "verify")
        self.no(env, "already closed", "cut", "synthesize", *self.human(env))
        self.ok(env, "done", "verify", "--source", "https://example.invalid/b")
        report = self.ok(env, "done", "report", "--met", "sum: read")
        self.assertIn(f'Cut by the human: review: "{SAID}"', report)
        self.assertIn("as the agent recorded it", report)
        self.assertNotIn("could not check", report)
        self.finished(env, report)

    def test_a_cut_on_words_that_are_in_no_file_says_flow_could_not_check_them(self):
        env = self.env()
        self.start(env, "research")
        out = self.ok(env, "cut", "review", "--quote", SAID, "--source", "a phone call")
        self.have(env, "research")
        self.ok(env, "done", "source", "--source", "https://example.invalid/0")
        self.ok(env, "done", "investigate", "--source", "https://example.invalid/a")
        env.write("docs/out.md", "found\n")
        self.ok(env, "done", "synthesize", "--file", "docs/out.md")
        self.ok(env, "done", "verify", "--source", "https://example.invalid/b")
        report = self.ok(env, "done", "report", "--met", "sum: read")
        self.assertRegex(report, r"Cut by the human: review: .*a phone call \(.*flow could not check the source")

    def test_a_cut_review_and_retro_still_name_what_was_delivered(self):
        env = self.env()
        self.built(env)
        self.ok(env, "cut", "review", *self.human(env))
        self.ok(env, "cut", "retro", *self.human(env))
        self.assertEqual(self.step(env), "report")
        report = self.ok(env, "done", "report", "--met", f"sum: {env.run('claim', *BUG)}")
        self.assertIn("Cut by the human: review", report)
        self.assertIn("Delivered: ", report)
        self.assertNotIn("Review: ", report)
        self.finished(env, report)

    def test_a_cut_implement_leaves_the_checkout_to_review(self):
        env = self.env()
        self.start(env, "build", "--single", "one line", "--stated", SAID, "--source", str(env.repo / "chat.md"))
        env.fix_code()
        env.commit("someone's fix")
        self.ok(env, "cut", "implement", *self.human(env))
        self.assertIn("Judged: ", self.ok(env))
        self.have(env, "code-review")
        self.close_review(env)
        report = self.ok(env, "done", "retro", "--smooth", "the diff", "--met", "sum: seen")
        self.assertIn("Cut by the human: implement", report)
        self.finished(env, report)

    def test_a_cut_grilling_and_a_cut_reproduction(self):
        env = self.env()
        self.start(env, "build")
        self.ok(env, "cut", "grilling", *self.human(env))
        self.assertEqual(self.step(env), "branch")
        self.ok(env, "branch", "no", "--reason", "one line")
        self.assertEqual(self.step(env), "implement")
        other = self.env()
        self.start(other, "debug")
        self.ok(other, "cut", "reproduce", *self.human(other))
        self.ok(other, "cut", "hypothesis", *self.human(other))
        self.have(other, "diagnosing-bugs", "tdd")
        red = other.run("red", *BUG)
        other.fix_code()
        green = other.run("green", *BUG)
        other.commit("fix")
        self.ok(other, "done", "diagnose", "--red", red, "--green", green, "--check", other.run("check", *BUG),
                "--cause", "none: a constant")

    def test_back_makes_the_step_and_the_later_ones_owe_new_evidence(self):
        env = self.env()
        self.built(env)
        self.close_review(env)
        self.no(env, "--reason", "back", "implement")
        self.no(env, "--reason", "back", "implement", "--reason", "WHY")
        self.no(env, "is not closed", "back", "retro", "--reason", "x")
        self.no(env, "no step", "back", "verify", "--reason", "x")
        self.no(env, "start again", "back", "scope", "--reason", "x")
        out = self.ok(env, "back", "implement", "--reason", "negative numbers were missed")
        self.assertIn("step: implement", out)
        self.assertNotIn("Snapshot:", env.text())
        old = ["--red", ".mifal/red.json", "--green", ".mifal/green.json", "--check", ".mifal/check.json"]
        self.no(env, "refused", "done", "implement", *old)
        env.write("test_neg.py", "from calc import neg\nassert neg(1) == -1\n")
        test = [sys.executable, "-B", "test_neg.py"]
        red = env.run("red2", *test)
        env.write("calc.py", "def add(a, b):\n    return a + b\n\n\ndef neg(a):\n    return -a\n")
        green = env.run("green2", *test)
        env.commit("negatives")
        self.ok(env, "done", "implement", "--red", red, "--green", green, "--check", env.run("check2", *BUG))
        self.no(env, "is older than", "done", "review", "--findings", str(env.out / "findings.md"))
        self.ok(env, "done", "review", "--findings", self.findings(env, name="second.md"))
        report = self.ok(env, "done", "retro", "--smooth", "the diff", "--met", "sum: seen")
        self.assertIn("Went back to implement: negative numbers were missed", report)
        self.finished(env, report)

    def test_back_to_review_does_not_count_the_old_look(self):
        env = self.env()
        self.built(env)
        self.close_review(env)
        self.ok(env, "back", "review", "--reason", "read too fast")
        self.no(env, "history", "done", "review")
        self.ok(env, "done", "review", "--findings", self.findings(env, name="second.md"))
        self.assertEqual(self.step(env), "retro")

    def test_back_undoes_the_branch_and_what_its_steps_pinned(self):
        env = self.env()
        (env.repo / ".git" / "info" / "exclude").write_text("plans/\n")
        self.start(env, "build")
        self.have(env, "grilling", "domain-modeling")
        self.ok(env, "done", "grilling", *self.human(env))
        env.write("plans/spec.md", "the spec\n")
        env.write("plans/01.md", "ticket\n")
        self.ok(env, "branch", "yes", "--spec", "plans/spec.md", "--tickets", "plans/index.md",
                "--builder", "implement", "--request", "none: this test needs none")
        self.have(env, "to-spec")
        self.ok(env, "done", "to-spec")
        self.have(env, "to-tickets")
        self.ok(env, "done", "to-tickets", "--ticket", "plans/01.md")
        index = env.repo / "plans" / "index.md"
        self.assertIn("01.md sha256:", index.read_text())
        self.ok(env, "back", "to-tickets", "--reason", "one more ticket")
        line = [r for r in env.text().splitlines() if r.startswith("Route decision:")][0]
        self.assertEqual(line.count("sha256:"), 1, line)
        self.assertNotIn("01.md sha256:", index.read_text())
        self.assertIn("no longer accepted", index.read_text())
        env.write("plans/02.md", "another\n")
        self.ok(env, "done", "to-tickets", "--ticket", "plans/01.md", "--ticket", "plans/02.md")
        env.write("plans/spec.md", "the spec, changed\n")
        self.ok(env, "back", "to-spec", "--reason", "the spec was wrong")
        self.assertNotIn("sha256:", [r for r in env.text().splitlines() if r.startswith("Route decision:")][0])
        self.ok(env, "back", "branch", "--reason", "one session is enough")
        self.assertNotIn("Route decision:", env.text())
        self.assertEqual(self.step(env), "branch")
        self.ok(env, "branch", "no", "--reason", "small after all")
        self.assertEqual(self.step(env), "implement")
        self.ok(env, "back", "grilling", "--reason", "rethink")
        self.assertIn("Grilling: interview: not settled yet", env.text())
        self.assertNotIn("Route decision:", env.text())

    def test_back_brings_a_cut_step_back(self):
        env = self.env()
        self.start(env, "research")
        self.have(env, "research")
        self.ok(env, "cut", "investigate", *self.human(env))
        self.assertEqual(self.step(env), "source")
        self.ok(env, "done", "source", "--source", "https://example.invalid/0")
        self.assertIn("- [x] Investigate: cut by the human", env.text())
        self.assertEqual(self.step(env), "synthesize")
        self.ok(env, "back", "investigate", "--reason", "it is needed")
        self.assertEqual(self.step(env), "investigate")
        self.assertNotIn("Cut:", env.text())

    def test_a_route_change_keeps_the_shared_steps_and_drops_the_rest(self):
        env = self.env()
        self.start(env, "plan")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.have(env, "grilling", "domain-modeling")
        self.ok(env, "done", "resolve", *self.human(env))
        self.no(env, "--reason", "route", "build")
        self.no(env, "already", "route", "plan", "--reason", "x")
        self.no(env, "the route is one of", "route", "ship", "--reason", "x")
        self.no(env, "--mode", "route", "wayfinder", "--reason", "x")
        out = self.ok(env, "route", "build", "--reason", "the human wants it built")
        self.assertIn("Flow build | step: branch", out)
        self.assertIn(f"Grilling: human: {SAID}", env.text())
        self.ok(env, "route", "debug", "--reason", "it is a bug")
        self.assertEqual(self.step(env), "reproduce")
        self.assertNotIn("Grilling:", env.text())
        self.ok(env, "route", "plan", "--reason", "no, a plan")
        self.assertEqual(self.step(env), "inspect")
        self.assertIn("given again", self.ok(env, "done", "inspect", "--source", "calc.py:1"))

    def test_a_route_change_to_review_and_out_of_it(self):
        env = self.env()
        env.git("branch", "base")
        env.fix_code()
        env.commit("fix")
        self.start(env, "research")
        start = [r for r in env.text().splitlines() if r.startswith("Start:")]
        self.no(env, "--base", "route", "review", "--reason", "x")
        self.ok(env, "route", "review", "--base", "base", "--reason", "only a review")
        self.assertIn("Start: " + env.git("rev-parse", "base"), env.text())
        self.assertEqual(self.step(env), "inspect")
        self.ok(env, "route", "triage", "--reason", "an issue")
        self.assertEqual([r for r in env.text().splitlines() if r.startswith("Start:")], start)
        self.assertEqual(self.step(env), "scope")
        self.ok(env, "route", "build", "--reason", "build it")
        self.assertEqual(self.step(env), "grilling")


if __name__ == "__main__":
    unittest.main()
