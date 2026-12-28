"""What was put before a reviewer beside what was made, in the report and by `route`; an interview is told alike."""
import re
import subprocess
import sys
import unittest

from flow_env import READ_ENTRY
from flow_routes import BUG, SAID, digest
from flow_ticket_env import Tickets
from test_flow_route_truth import ISSUE, WEB, WORDS, Truth

HEARD = "Interview closed{} on these words of the human, as the agent recorded them: \"{}\""


def none(*commits):
    """The part of a line that names commits no range holds."""
    return "in none of these ranges: " + ", ".join(f'{c} "[^"]*"' for c in commits)


class Looked(Truth):
    """Every commit since the record's first start beside the ranges that hold it, whatever base a review was given."""

    def look(self, env, base, **options):
        """A review route from its start to its report."""
        self.ok(env, "route", "review", "--base", base, "--reason", "only look at it")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env, **options))
        self.ok(env, "done", "substantiate", "--source", "calc.py:2")
        self.ok(env, "done", "verify", "--source", "test_calc.py:1")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertNotRegex(report, "not reviewed|[Nn]obody|looked at")
        self.assertEqual(report.count("a range says what was put before a reviewer, not what they read"), 1)
        return report

    def grown(self, env, text, message, name="calc.py"):
        """One more commit; returns its short name."""
        env.write(name, text)
        env.commit(message)
        return self.short(env)

    def test_a_base_after_the_fix_leaves_the_fix_in_no_range(self):
        for name in ("README", "calc.py"):
            with self.subTest(name):
                env = self.env()
                self.diagnosed(env)
                env.fix_code()
                env.commit("fix")
                made = self.short(env)
                later = self.grown(env, (env.repo / "calc.py").read_text() + "# a word\n", "a word", name)
                report = self.look(env, made)
                self.assertIn(f"Review: self-review of {made}..{later}, from the base given", report)
                self.assertRegex(report, f"In the history since the start: {later} in {made}..{later}; {none(made)}")
                self.finished(env, report)

    def test_a_base_older_than_the_start_holds_the_fix(self):
        env = self.env()
        main = env.git("symbolic-ref", "--short", "HEAD")
        base = self.short(env)
        env.git("checkout", "-qb", "work")
        self.grown(env, "# first part\ndef add(a, b):\n    return 0\n", "part one")
        self.diagnosed(env)
        made = self.grown(env, "# first part\ndef add(a, b):\n    return a + b\n", "fix")
        report = self.look(env, main)
        self.assertIn(f"Review: self-review of {main}..{made} ({main} was {base}), from the base given", report)
        self.assertIn(f"In the history since the start: {made} in {main}..{made}\n", report)

    def test_a_base_on_a_branch_that_moved_on(self):
        for reverted in (False, True):
            with self.subTest(reverted=reverted):
                env = self.env()
                main = env.git("symbolic-ref", "--short", "HEAD")
                env.git("checkout", "-qb", "work")
                self.diagnosed(env)
                made = self.grown(env, "def add(a, b):\n    return a + b\n", "fix")
                env.git("checkout", "-q", main)
                if reverted:
                    env.git("merge", "-q", "--ff-only", "work")
                    env.git("revert", "--no-edit", "HEAD")
                else:
                    self.grown(env, "# a colleague\ndef add(a, b):\n    return 0\n", "a colleague")
                aside = self.short(env)
                env.git("checkout", "-q", "work")
                report_of = self.grown(env, "def add(a, b):\n    return a + b\n# note\n", "note") if reverted else made
                report = self.look(env, main)
                held = f"In the history since the start: {report_of} in {main}..{report_of}"
                self.assertRegex(report, held + (f"; {none(made)}" if reverted else "\n"))
                self.assertRegex(report, f"In the history of another branch .* or another: {none(aside)}")

    def test_a_base_the_repository_no_longer_holds(self):
        env = self.env()
        self.built(env)
        made = self.short(env)
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        gone = "0" * 40
        env.record.write_text(re.sub(r'"base": "[0-9a-f]{40}"', f'"base": "{gone}"', env.text()))
        report = self.finish(env)
        self.assertIn(f"{gone[:12]}..{made}, from the base given, a range this repository no longer holds", report)
        self.assertRegex(report, f"In the history since the start: {none(made)}")

    def test_more_than_twelve_commits_are_told_by_count(self):
        env = self.env()
        self.diagnosed(env)
        made = [self.grown(env, f"def add(a, b):\n    return {n}\n", f"step {n}") for n in range(1, 14)]
        report = self.look(env, made[1])
        self.assertRegex(report, f"In the history since the start: 13 commits, 11 of them in these ranges; {none(*made[:2])}")

    def test_route_says_what_no_range_holds_and_refuses_nothing_for_it(self):
        for reviewed in (False, True):
            with self.subTest(reviewed=reviewed):
                env = self.env()
                start = self.short(env)
                self.built(env)
                made = self.short(env)
                if reviewed:
                    self.have(env, "code-review")
                    self.ok(env, "done", "review", "--findings", self.findings(env))
                said = self.ok(env, "route", "research", "--reason", "a question")
                self.assertNotRegex(said, "not reviewed|[Nn]obody|looked at")
                if reviewed:
                    self.assertNotIn("In the history since", said)
                else:
                    self.assertRegex(said, f"Put before a reviewer, in closed reviews that stand: none\nIn the history since the start: {none(made)}")
                self.assertEqual(self.step(env), "source")
                again = self.ok(env, "route", "review", "--base", start, "--reason", "look first")
                self.assertEqual("In the history since" in again, not reviewed, again)

    def finish(self, env):
        self.have(env, "retro", "writing-for-agents")
        return self.ok(env, "done", "retro", "--smooth", "the diff", "--met", "sum: seen")

    def test_a_squash_of_what_was_put_before_a_reviewer_is_a_commit_of_its_own(self):
        env = self.env()
        main = env.git("symbolic-ref", "--short", "HEAD")
        env.git("checkout", "-qb", "work")
        self.built(env)
        env.write("neg.py", "x = 1\n")
        env.commit("more")
        env.write("neg.py", "x = 2\n")
        env.commit("and more")
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env), "--check", env.run("after", *BUG))
        env.git("checkout", "-q", main)
        env.git("merge", "-q", "--squash", "work")
        env.commit("squashed")
        report = self.finish(env)
        self.assertRegex(report, f"In the history since the start: {none(self.short(env))}")
        self.assertRegex(report, r"In the history of another branch .* or another: (\w{12}, ){2}\w{12} in \w+\.\.\w+\n")

    def test_a_review_taken_back_holds_nothing(self):
        env = self.env()
        self.built(env)
        made = self.short(env)
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "back", "review", "--reason", "read too fast")
        self.ok(env, "cut", "review", *self.human(env))
        report = self.finish(env)
        self.assertIn(f"Review: self-review of {made}, in a review that `back` took back", report)
        self.assertRegex(report, f"Put before a reviewer, in closed reviews that stand: none\nIn the history since the start: {none(made)}")

    def reviewed(self, env):
        """A build whose review is due; returns (its start, its commit)."""
        start = self.short(env)
        self.built(env)
        self.have(env, "code-review")
        return start, self.short(env)

    def test_two_reviewers_of_one_commit_were_given_one_range(self):
        env = self.env()
        start, made = self.reviewed(env)
        self.ok(env, "findings", self.findings(env))
        self.ok(env, "findings", self.findings(env, reviewer="another agent", name="second.md"))
        self.ok(env, "done", "review")
        report = self.finish(env)
        self.assertEqual(report.count(f" of {start}..{made}, the whole;"), 2, report)
        self.assertNotIn(f"{made}..{made}", report)

    def test_a_later_round_is_of_the_fixes_only_when_a_ruled_fix_lies_in_it(self):
        for ruled in (True, False):
            with self.subTest(ruled=ruled):
                env = self.env()
                _, made = self.reviewed(env)
                finding = ["- S1 | calc.py:1 | short names | slow reading"] * ruled
                first = self.findings(env, *finding)
                self.ok(env, *(["findings", first] if ruled else ["done", "review", "--findings", first]))
                later = self.grown(env, "def add(first, second):\n    return first + second\n", "name them")
                if ruled:
                    self.ok(env, "rule", "S1", "upheld", "true", "--fix", later)
                self.ok(env, "findings", self.findings(env, name="again.md"))
                self.ok(env, "done", "review", "--check", env.run("after", *BUG))
                self.assertIn(f" of {made}..{later}, {'the fixes' if ruled else 'what came after'};", self.finish(env))

    def test_only_a_review_that_closed_was_taken_back(self):
        env = self.env()
        _, made = self.reviewed(env)
        self.ok(env, "findings", self.findings(env))
        self.ok(env, "route", "review", "--base", "HEAD~1", "--reason", "only look")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.ok(env, "done", "review", "--findings", self.findings(env, reviewer="another agent", name="second.md"))
        self.ok(env, "back", "review", "--reason", "again")
        self.ok(env, "cut", "review", *self.human(env))
        self.ok(env, "done", "substantiate", "--source", "calc.py:2")
        self.ok(env, "done", "verify", "--source", "test_calc.py:1")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn(f"Review: self-review of {made}, in a review that never closed", report)
        self.assertRegex(report, f"Review: review by another agent, .* of {made}, in a review that `back` took back")

    def test_a_merge_of_older_work_is_history_and_not_made_since(self):
        env = self.env()
        main = env.git("symbolic-ref", "--short", "HEAD")
        env.git("checkout", "-qb", "colleague")
        older = self.grown(env, "x = 1\n", "a colleague", "other.py")
        env.git("checkout", "-q", main)
        self.diagnosed(env)
        base = self.grown(env, "def add(a, b):\n    return a + b\n", "fix")
        env.git("merge", "-q", "--no-edit", "--no-ff", "colleague")
        report = self.look(env, base)
        self.assertRegex(report, f"In the history since the start: .*{older}")
        self.assertNotIn("Made since", report)

    def test_another_branch_is_named_apart_from_what_is_delivered(self):
        env = self.env()
        self.built(env)
        env.git("worktree", "add", "-qb", "aside", str(env.tmp / "aside"))
        (env.tmp / "aside" / "other.py").write_text("x = 1\n")
        subprocess.run("git add -A && git commit -qm aside", shell=True, cwd=env.tmp / "aside", check=True,
                       env=env.environment)
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        report = self.finish(env)
        self.assertRegex(report, "In the history of another branch or worktree since the start, by this task or another: "
                         + none(self.short(env, "aside")))
        self.assertRegex(report, r"In the history since the start: \w{12} in \w+\.\.\w+\n")

    def test_uncommitted_changes_beside_the_record_are_named_from_any_checkout(self):
        env = self.env()
        self.diagnosed(env)
        start = env.git("rev-parse", "HEAD")
        env.fix_code()
        clean = env.tmp / "clean"
        env.git("worktree", "add", "-q", "--detach", str(clean), start)
        named = ("--record", str(env.record))
        self.ok(env, "done", "diagnose", "--diagnosis-only", "the owner fixes it", "--cause", "1", *named, cwd=clean)
        report = self.ok(env, "done", "report", "--met", WORDS, *named, cwd=clean)
        self.assertRegex(report, rf"In no commit, in {env.repo}: calc\.py")


class DeliveredFolder(Truth):
    def test_a_claims_run_is_made_where_the_document_lies(self):
        env = self.env()
        doc = self.documented(env, "rollback: none\n")
        env.commit("document")
        there = env.tmp / "there"
        env.git("worktree", "add", "-q", "-b", "there", str(there))
        (there / "docs" / "found.md").write_text("Plus adds.\n")
        self.ok(env, "back", "synthesize", "--reason", "rewritten")
        self.ok(env, "done", "synthesize", "--file", str(there / "docs" / "found.md"))
        self.looked(env, there / "docs" / "found.md")
        self.ok(env, "done", "verify", "--source", WEB + "1")
        check = [sys.executable, "-c", "assert 'rollback' in open('docs/found.md').read()"]
        old = env.run("old", *check)
        refused = self.no(env, "did not run in the checkout that holds the document", "done", "report", "--met",
                          f"sum: {old}")
        self.assertIn(str(there), refused)
        self.assertTrue(doc.is_file())
        good = env.run("good", sys.executable, "-c", "pass", repo=there)
        self.assertIn("Claim sum: passed", self.ok(env, "done", "report", "--met", f"sum: {good}"))


class Changed(Truth):
    """Evidence taken again says so when what it speaks of has changed since."""
    SINCE = "though the content changed since"

    def test_a_document_that_changed_is_told_beside_the_old_note(self):
        for changes in (False, True):
            with self.subTest(changes=changes):
                env = self.env()
                doc = self.documented(env)
                self.looked(env, doc)
                verify = ["done", "verify", "--source", WEB + "1"]
                self.ok(env, *verify)
                if changes:
                    doc.write_text("Plus adds, always.\n")
                self.ok(env, "back", "review", "--reason", "one more look")
                self.looked(env, doc, "second.md")
                self.assertEqual(self.SINCE in self.ok(env, *verify), changes)
                self.assertEqual(self.SINCE in self.ok(env, "done", "report", "--met", WORDS), changes)

    def test_a_line_that_was_rewritten_is_not_the_same_source(self):
        env = self.env()
        env.write("README", "x\n")
        env.commit("a word")
        self.start(env, "review", "--base", "HEAD~1")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "substantiate", "--source", "calc.py:2")
        self.ok(env, "done", "verify", "--source", "test_calc.py:1")
        env.fix_code()
        env.commit("fix")
        self.ok(env, "back", "review", "--reason", "the code moved")
        self.ok(env, "done", "review", "--findings", self.findings(env, name="second.md"), "--check",
                env.run("after", *BUG))
        out = self.ok(env, "done", "substantiate", "--source", "calc.py:2")
        self.assertNotIn("the same source", out)
        self.assertIn("substantiate: calc.py:2 was given before; what stands there changed since", out)
        out = self.ok(env, "done", "verify", "--source", "test_calc.py:1")
        self.assertIn("the same source as before, given again after the step was reopened, " + self.SINCE, out)


class Turned(Truth):
    def test_the_same_plan_is_taken_again_after_two_changes_of_route(self):
        env = self.env()
        self.start(env, "plan")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.ok(env, "done", "resolve", "--plan", str(env.plan()))
        plan = env.write("docs/plan.md", "plus\n")
        self.ok(env, "done", "plan", "--file", str(plan))
        self.ok(env, "route", "build", "--reason", "go")
        self.ok(env, "route", "plan", "--reason", "not yet")
        out = self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.assertIn("the same source as before, given again", out)
        if self.step(env) == "resolve":
            self.ok(env, "done", "resolve", "--plan", str(env.plan()))
        self.assertIn("the same file as before, given again", self.ok(env, "done", "plan", "--file", str(plan)))

    def test_a_step_of_another_route_with_the_same_name_is_another_step(self):
        env = self.env()
        doc = self.documented(env)
        self.looked(env, doc)
        self.ok(env, "done", "verify", "--source", WEB + "1")
        self.ok(env, "route", "plan", "--reason", "go on with it")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.ok(env, "done", "resolve", "--plan", str(env.plan()))
        plan = env.write("docs/plan.md", "plus\n")
        self.ok(env, "done", "plan", "--file", str(plan))
        self.looked(env, plan, "plan-look.md")
        self.no(env, "already closed step verify", "done", "verify", "--source", WEB + "1")

    def test_every_dropped_cut_the_new_route_can_take_is_printed(self):
        env = self.env()
        self.start(env, "debug")
        for step in ("reproduce", "review", "retro"):
            self.ok(env, "cut", step, *self.human(env))
        out = self.ok(env, "route", "build", "--reason", "a feature")
        for step in ("review", "retro"):
            self.assertIn(f'cut {step} --quote "WORDS" --source WHERE', out)
        self.assertNotIn("cut reproduce", out)
        self.assertIn("no step reproduce", out)

    def test_a_copy_for_review_leaves_secrets_out_and_says_which(self):
        env = self.env()
        env.write("new_module.py", "x = 1\n")
        env.write(".env", "KEY=1\n")
        env.write("app/.env.local", "KEY=1\n")
        env.write(".envs/prod", "KEY=1\n")
        go = ["start", "review", "--goal", "g", "--done", "a: b", "--read", "engineering-workflow,ask-matt,code-review"]
        refused = self.no(env, "nothing to review", *go, "--base", "HEAD")
        self.assertIn("leaves out .env, .envs/prod, app/.env.local", refused)
        copy = refused.split("carries them: ")[1].split(", and start there")[0]
        for shell in ("sh", "bash"):
            subprocess.run([shell, "-c", copy], cwd=env.repo, check=True, capture_output=True, env=env.environment)
            there = env.tmp / "repo-review"
            held = subprocess.run(["git", "-C", str(there), "ls-files"], capture_output=True, text=True).stdout
            self.assertIn("new_module.py", held)
            self.assertNotIn(".env", held)
            if shell == "sh":
                env.git("worktree", "remove", "--force", str(there))
        self.ok(env, *go, "--base", "HEAD~1", cwd=there)
        self.assertIn('"files": [".env", ".envs/prod", "app/.env.local"]', (there / ".mifal" / "flow.md").read_text())
        only = self.env()
        only.write(".env", "KEY=1\n")
        self.assertNotIn("worktree add", self.no(only, ".env", *go, "--base", "HEAD"))


class Interviews(Truth):
    """The report says how every interview closed, on every route, in the words of a build's report."""

    def test_a_plan(self):
        for form in ("quote", "plan", "settled"):
            with self.subTest(form=form):
                env = self.env()
                self.start(env, "plan")
                self.ok(env, "done", "inspect", "--source", "calc.py:1")
                self.have(env, "grilling", "domain-modeling")
                notes = self.note(env, "d.md", "- use plus | source: x | cost: none | reversible: yes\n")
                plan = env.plan()
                self.ok(env, "done", "resolve", *{
                    "quote": self.human(env), "plan": ["--plan", str(plan)],
                    "settled": ["--self-settled", notes, "--away", "on a flight"]}[form])
                doc = env.write("docs/plan.md", "plus\n")
                self.ok(env, "done", "plan", "--file", str(doc))
                self.looked(env, doc)
                self.ok(env, "done", "verify", "--source", "calc.py:2")
                report = self.ok(env, "done", "report", "--met", WORDS)
                self.assertIn({"quote": HEARD.format(" at resolve", SAID),
                               "plan": "Interview at resolve held before this record, as the accepted plan says: "
                                       f"{plan} (Human-grilled: grill-me s1",
                               "settled": "No interview at resolve: the agent settled its own decisions, because on a "
                                          "flight"}[form], report)
                self.assertEqual(report.count("use plus | source: x"), form == "settled")
                self.assertNotIn("The human at", report)
                self.finished(env, report)

    def test_a_debug_whose_fix_is_hard_to_reverse(self):
        for form in ("quote", "plan"):
            with self.subTest(form=form):
                env = self.env()
                self.start(env, "debug")
                self.have(env, "diagnosing-bugs", "grilling")
                self.ok(env, "done", "reproduce", "--red", env.run("bug", *BUG))
                plan = env.plan()
                self.ok(env, *self.guessed(env), "--hard-to-reverse", "yes",
                        *(self.human(env) if form == "quote" else ["--plan", str(plan)]))
                self.ok(env, "done", "diagnose", "--diagnosis-only", "the owner fixes it", "--cause", "1")
                report = self.ok(env, "done", "report", "--met", WORDS)
                self.assertIn(HEARD.format(" at hypothesis", SAID) if form == "quote" else str(plan), report)
                self.assertIn("nterview", report)

    def triaged(self, env, *grill, read=()):
        self.start(env, "triage")
        self.have(env, "triage")
        note = ["--tracker", ISSUE, "--note"]
        self.ok(env, "done", "scope", "--tracker", ISSUE)
        self.ok(env, "done", "context", *note, "nothing like it")
        self.ok(env, "done", "recommend", *note, "bug, ready", *self.human(env))
        self.ok(env, "done", "verify-claim", "--claim", "failed", "--source", "calc.py:1")
        self.have(env, *read)
        self.ok(env, "done", "grill", *grill)
        self.ok(env, "done", "outcome", "--tracker", ISSUE, "--state", "ready-for-agent", "--category", "bug")
        return self.ok(env, "done", "report", "--met", "sum: posted")

    def test_a_triage(self):
        env = self.env()
        report = self.triaged(env, "--no-grill", "the steps say it all")
        self.assertIn("No interview at grill, as the agent judged: the steps say it all", report)
        self.assertIn("The human at recommend", report)
        env = self.env()
        report = self.triaged(env, "--quote", "only integers", "--source", "the chat of today",
                              read=("grilling", "domain-modeling"))
        self.assertIn(HEARD.format(" at grill", "only integers") + " (the chat of today); flow could not check", report)
        self.assertNotIn("The human at grill", report)

    def test_a_wayfinder(self):
        env = self.env()
        self.start(env, "wayfinder", "--mode", "work")
        self.have(env, "wayfinder", "grilling", "domain-modeling")
        self.ok(env, "done", "scope", "--tracker", ISSUE)
        self.ok(env, "done", "claim", "--tracker", "#8")
        self.ok(env, "done", "resolve", "--tracker", "#8", "--note", "plus", "--type", "grilling", *self.human(env))
        self.ok(env, "done", "record", "--tracker", "#8", "--note", "closed, and on the map")
        report = self.ok(env, "done", "report", "--met", "sum: resolved")
        self.assertIn(HEARD.format(" at resolve", SAID), report)
        self.assertNotIn("The human at resolve", report)


class Procedures(Truth):
    """An interview closes with its procedure read, on every route: Matt calls grilling and domain-modeling by name."""

    def owed(self, env, names, *close):
        for name in names:
            refused = self.no(env, f"needs the read of {name}", *close)
            self.assertIn(f"load {name}", refused)
            self.have(env, name)
        self.ok(env, *close)

    BOTH = ("grilling", "domain-modeling")

    def test_a_debug_whose_fix_is_hard_to_reverse(self):
        env = self.env()
        self.start(env, "debug")
        self.have(env, "diagnosing-bugs")
        self.ok(env, "done", "reproduce", "--red", env.run("bug", *BUG))
        self.owed(env, ("grilling",), *self.guessed(env), "--hard-to-reverse", "yes", *self.human(env))

    def test_a_build_or_a_plan_in_a_repository_owes_grill_with_docs(self):
        for route, step in (("build", "grilling"), ("plan", "resolve")):
            for form in ("quote", "griller"):
                with self.subTest(route=route, form=form):
                    env = self.env()
                    self.start(env, route)
                    if route == "plan":
                        self.ok(env, "done", "inspect", "--source", "calc.py:1")
                    self.assertIn("Next: ", self.ok(env))
                    self.assertRegex(self.ok(env), r"(?m)^Skills if you interview: grill-with-docs\n"
                                                    r"Evidence: the interview \(grilling and domain-modeling read, with a griller too\): ")
                    if form == "quote":
                        self.owed(env, self.BOTH, "done", step, *self.human(env))
                        continue
                    plan = env.plan()
                    plan.write_text(plan.read_text().replace("Human-grilled: grill-me s1", "Griller: sha256:" + "0" * 64))
                    for name in self.BOTH:
                        self.no(env, f"needs the read of {name}", "done", step, "--plan", str(plan))
                        self.have(env, name)
                    self.assertNotIn("needs the read", self.flow(env, "done", step, "--plan", str(plan)).stderr)

    def test_no_interview_owes_nothing_more(self):
        for form in ("plan", "settled"):
            with self.subTest(form=form):
                env = self.env()
                self.start(env, "build")
                notes = self.note(env, "d.md", "- use plus | source: x | cost: none | reversible: yes\n")
                self.have(env, *["grilling"] * (form == "settled"))
                self.ok(env, "done", "grilling", *(["--plan", str(env.plan())] if form == "plan" else
                                                   ["--self-settled", notes, "--away", "on a flight"]))

    def test_outside_git_grilling_alone_is_enough(self):
        env = self.env()
        folder = env.tmp / "no-git"
        folder.mkdir()
        named = ("--record", str(folder / "flow.md"))
        self.ok(env, "start", "plan", "--goal", "g", "--done", "a: b", "--read", "engineering-workflow,ask-matt", *named,
                cwd=folder)
        self.ok(env, "done", "inspect", "--source", WEB, *named, cwd=folder)
        self.assertIn("load grilling", self.ok(env, *named, cwd=folder))
        self.ok(env, "load", "grilling", "--have", *named, cwd=folder)
        self.assertIn("done resolve --quote", self.ok(env, *named, cwd=folder))
        self.ok(env, "done", "resolve", *self.human(env), *named, cwd=folder)

    def test_a_triage_that_grills(self):
        env = self.env()
        self.start(env, "triage")
        self.have(env, "triage")
        note = ["--tracker", ISSUE, "--note"]
        self.ok(env, "done", "scope", "--tracker", ISSUE)
        self.ok(env, "done", "context", *note, "nothing like it")
        self.ok(env, "done", "recommend", *note, "bug, ready", *self.human(env))
        self.ok(env, "done", "verify-claim", "--claim", "failed", "--source", "calc.py:1")
        self.assertIn("load grilling", self.ok(env))
        self.owed(env, self.BOTH, "done", "grill", *self.human(env))

    def test_a_wayfinder_that_charts(self):
        env = self.env()
        self.start(env, "wayfinder", "--mode", "chart")
        self.have(env, "wayfinder")
        self.ok(env, "done", "scope", "--tracker", "docs/agents/issue-tracker.md")
        self.assertIn("load grilling", self.ok(env))
        self.owed(env, self.BOTH, "done", "destination", *self.human(env, "take the plus operator"))
        self.ok(env, "done", "frontier", *self.human(env, "yes, close it"))

    def test_a_wayfinder_on_a_grilling_ticket(self):
        env = self.env()
        self.start(env, "wayfinder", "--mode", "work")
        self.have(env, "wayfinder")
        self.ok(env, "done", "scope", "--tracker", ISSUE)
        self.ok(env, "done", "claim", "--tracker", "#8")
        resolve = ["done", "resolve", "--tracker", "#8", "--note", "plus", "--type"]
        self.owed(env, self.BOTH, *resolve, "grilling", *self.human(env))


class ToldByKind(Truth):
    """Each round is told in the words of its own kind, on every route."""

    def document(self, env, text="# Doc\nplus\n", name="doc.md"):
        """A research from its sources to its document, before the review."""
        self.ok(env, "done", "source", "--source", WEB)
        self.have(env, "research")
        self.ok(env, "done", "investigate", "--file", self.note(env, "notes.md", "notes\n"))
        env.write(name, text)
        self.ok(env, "done", "synthesize", "--file", name)
        self.have(env, "code-review")

    def read(self, env, name="doc.md", *lines, file="read.md"):
        return self.findings(env, *lines, reviewed=digest(env.repo / name), name=file)

    def test_a_document_round_is_told_as_one_after_a_route_to_code(self):
        for closed in (True, False):
            with self.subTest(closed=closed):
                env = self.env()
                self.start(env, "research")
                self.document(env)
                self.ok(env, "findings", self.read(env, "doc.md", "- F1 | doc.md:2 | wrong word | unclear"))
                env.write("doc.md", "# Doc\nminus\n")
                self.ok(env, "rule", "F1", "upheld", "yes", "--fix", "doc.md")
                fixed = digest(env.repo / "doc.md")[:12]
                if closed:
                    self.ok(env, "done", "review", "--findings", self.read(env, file="again.md"))
                self.ok(env, "route", "build", "--reason", "now make it")
                self.have(env, "grilling", "domain-modeling")
                self.ok(env, "done", "grilling", *self.human(env))
                self.ok(env, "branch", "no", "--reason", "one line")
                self.have(env, "implement", "tdd")
                self.ok(env, "done", "implement", *env.implemented())
                self.have(env, "code-review")
                self.assertNotIn(fixed, self.ok(env))
                self.ok(env, "done", "review", "--findings", self.findings(env, name="code.md"))
                self.have(env, "retro", "writing-for-agents")
                report = self.ok(env, "done", "retro", "--smooth", "it", "--met", WORDS)
                self.assertIn(f"- F1 upheld (fixed in the document as sha256:{fixed}): doc.md:2", report)
                self.assertNotIn(f"fix commit {fixed}", report)
                self.assertEqual("in a review that never closed" in report, not closed, report)

    def test_a_later_look_at_a_document_is_of_the_fixes_only_after_a_ruled_one(self):
        for ruled in (True, False):
            with self.subTest(ruled=ruled):
                env = self.env()
                self.start(env, "research")
                self.document(env)
                self.ok(env, "findings", self.read(env, "doc.md", *["- F1 | doc.md:2 | wrong word | unclear"] * ruled))
                env.write("doc.md", "# Doc\nminus\n")
                if ruled:
                    self.ok(env, "rule", "F1", "upheld", "yes", "--fix", "doc.md")
                self.ok(env, "done", "review", "--findings", self.read(env, file="again.md"))
                self.ok(env, "done", "verify", "--source", "test_calc.py:1")
                report = self.ok(env, "done", "report", "--met", WORDS)
                read = digest(env.repo / "doc.md")[:12]
                self.assertIn(f"doc.md sha256:{read}, {'the fixes' if ruled else 'what came after'};", report)

    def test_a_code_round_is_told_as_one_after_a_route_to_a_document(self):
        env = self.env()
        self.built(env)
        self.have(env, "code-review")
        self.ok(env, "findings", self.findings(env, "- F1 | calc.py:1 | breaks on text | data loss"))
        made = self.short(env)
        self.ok(env, "route", "review", "--base", "HEAD~1", "--reason", "only look")
        self.ok(env, "route", "research", "--reason", "a question first")
        self.document(env)
        self.assertIn("F1", self.no(env, "was found in code", "rule", "F1", "upheld", "yes", "--fix", "doc.md"))
        self.ok(env, "rule", "F1", "upheld", "yes")
        self.ok(env, "done", "review", "--findings", self.read(env))
        self.ok(env, "done", "verify", "--source", "test_calc.py:1")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn(f"of {made}, in a review that never closed", report)
        self.assertIn("- F1 upheld, reported and not fixed here: calc.py:1", report)
        self.assertNotIn(f"sha256:{made}", report)
        self.assertRegex(report, f"In the history since the start: {none(made)}")

    def test_the_printed_copy_is_whole_from_a_subfolder(self):
        env = self.env()
        env.write("sub/a.py", "a = 1\n")
        env.commit("sub")
        env.write("sub/a.py", "a = 2\n")
        env.write("new.py", "new = 1\n")
        env.write("sub/.env.local", "x\n")
        env.write(".env", "x\n")
        refused = env.flow("start", "review", "--base", "HEAD", "--goal", "g", "--done", "sum: read", *READ_ENTRY,
                           cwd=env.repo / "sub").stderr
        copy = refused[refused.index("git worktree add"):].split(", and start there")[0]
        subprocess.run(["bash", "-c", copy], cwd=env.repo / "sub", check=True, capture_output=True, env=env.environment)
        made = env.git("-C", f"{env.repo}-review", "show", "--name-only", "--format=", "HEAD").split()
        self.assertEqual(sorted(made), ["new.py", "sub/a.py"])

    def test_a_review_alone_speaks_of_no_implement(self):
        env = self.env()
        env.write("neg.py", "def neg(a):\n    return -a\n")
        env.commit("neg")
        self.start(env, "review", "--base", "HEAD~1")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.have(env, "code-review")
        env.write("neg.py", "def neg(a):\n    return 0 - a\n")
        env.commit("more")
        # The findings are received before the close is refused.
        said = self.ok(env) + self.flow(env, "done", "review", "--findings", self.findings(env)).stderr
        self.assertNotIn("implement's", said)
        self.assertEqual(said.count("since this review began"), 2)


class TicketRanges(unittest.TestCase):
    """A build of several tickets: each return on a branch of its own, the whole branch under one review."""

    def squashed(self, builder, late=False):
        """The report of two tickets that share app.py, each squashed onto the branch."""
        build = Tickets(self, builder, count=2)
        build.env.write("app.py", "".join(f"T{n} = 0\n\n\n\n\n" for n in (1, 2)))
        build.env.commit("app")
        for n in (1, 2):
            build.brief(6 + n, f"0{n}")
        for n in (1, 2):
            repo = build.work(6 + n, n, shared="app.py")
            build.ok("accept", str(6 + n))
            build.git("merge", "-q", "--squash", f"task-{6 + n}")
            build.git("commit", "-qm", f"squash {n}")
        if late:
            (repo / "after.py").write_text("late = 1\n")
            build.git("add", "-A", repo=repo)
            build.git("commit", "-qm", "after the return", repo=repo)
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        build.have("retro", "writing-for-agents")
        return build.ok("done", "retro", "--smooth", "tasks/7.md and tasks/8.md", "--met",
                        f"all: {build.integration_check()}")

    def end(self, build, tickets=2):
        build.have("retro", "writing-for-agents")
        return build.ok("done", "retro", "--smooth", " and ".join(f"tasks/{6 + n}.md" for n in range(1, tickets + 1)), "--met",
                        f"all: {build.integration_check()}")

    def cut(self, build):
        build.ok("done", "implement", "--check", build.integration_check())
        build.ok("cut", "review", "--quote", "drop the last look", "--source", "chat.md")
        return self.end(build)

    def chat(self, build):
        build.env.write("chat.md", "The human: drop the last look\n")
        build.env.commit("chat")

    def test_a_squash_brings_the_work_of_a_ticket(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                report = self.squashed(builder)
                whole = re.search(r"Review: .* of (\w{12}\.\.\w{12}), the whole", report).group(1)
                for n in (1, 2):
                    self.assertRegex(report, rf"In the history since the start: .*\w{{12}} \(brings ticket 0{n}'s work\)[\w, ()']* in {whole}")
                self.assertNotIn("of another branch", report)

    def test_what_a_worker_committed_after_its_return_is_named(self):
        self.assertRegex(self.squashed("implement", late=True), r"In the history of another branch .*: in none of these ranges: \w{12} "
                                                                r'"after the return"')

    def test_tickets_with_reviews_of_their_own_and_no_last_one(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                build = Tickets(self, builder, count=2)
                self.chat(build)
                build.ticket(7, 1)
                build.ticket(8, 2)
                one = build.git("rev-parse", "task-7")[:12]
                report = self.cut(build)
                self.assertNotRegex(report, "not reviewed|[Nn]obody|as a whole")
                if builder == "implement":
                    self.assertIn(f"{one} in ticket 01's range", report)
                    self.assertRegex(report, rf"Ticket 01: .*; Review: review by fresh sub-agents, .* of \w+\.\.{one}; ")
                else:
                    self.assertRegex(report, f'in none of these ranges: .*{one} "t1"')

    def test_a_change_by_hand_that_a_ticket_merged_stands_beside_its_range(self):
        build = Tickets(self, count=2)
        self.chat(build)
        build.brief(7, "01")
        build.env.write("calc.py", "def add(a, b):\n    return a + b  # by hand\n")
        build.env.commit("by hand")
        hand = build.git("rev-parse", "HEAD")[:12]
        build.work(7, 1)
        build.ok("accept", "7")
        build.merge(7)
        build.ticket(8, 2)
        report = self.cut(build)
        self.assertRegex(report, rf"{hand}, \w{{12}} in ticket 01's range")
        self.assertRegex(report, rf"Ticket 01: return 7 at \w+; commits (?!.*{hand}.*files)")

    def test_two_tickets_on_one_file_are_told_by_their_commits(self):
        build = Tickets(self, count=2)
        self.chat(build)
        build.env.write("app.py", "".join(f"T{n} = 0\n\n\n\n\n" for n in (1, 2)))
        build.env.commit("app")
        for n in (1, 2):
            build.brief(6 + n, f"0{n}")
        apart = {n: build.worktree(6 + n) for n in (1, 2)}
        for n in (1, 2):
            build.work(6 + n, n, repo=apart[n], shared="app.py")
            build.ok("accept", str(6 + n))
            build.merge(6 + n)
        report = self.cut(build)
        for n in (1, 2):
            self.assertIn(f"{build.git('rev-parse', f'task-{6 + n}')[:12]} in ticket 0{n}'s range", report)
        self.assertRegex(report, f'in none of these ranges: .*{build.git("rev-parse", "HEAD")[:12]} "Merge branch')

    def test_a_ticket_with_two_reviewers_gave_both_one_range(self):
        build = Tickets(self, count=1)
        self.chat(build)
        start = build.git("rev-parse", "HEAD")[:12]
        build.brief(7, "01")
        repo = build.work(7, 1)
        second = build.findings(7, repo, name="second.md", reviewer="a second agent")
        path = build.brief_path(7)
        path.write_text(path.read_text().rstrip("\n") + f"\n- Findings: {second}\n")
        build.ok("accept", "7")
        build.merge(7)
        made = build.git("rev-parse", "task-7")[:12]
        build.ok("done", "implement", "--check", build.integration_check())
        build.ok("cut", "review", "--quote", "drop the last look", "--source", "chat.md")
        self.assertEqual(self.end(build, 1).count(f" of {start}..{made};"), 2)

    def test_a_ticket_s_range_and_reviewer_are_told_after_a_change_of_route(self):
        build = Tickets(self, count=2)
        build.ticket(7, 1)
        build.ticket(8, 2)
        one, two = (build.git("rev-parse", f"task-{n}")[:12] for n in (7, 8))
        build.ok("done", "implement", "--check", build.integration_check())
        said = build.ok("route", "review", "--base", one, "--reason", "only look")
        self.assertRegex(said, rf"in closed reviews that stand: \w+\.\.{one}, ticket 01; {one}\.\.{two}, ticket 02")
        build.ok("done", "inspect", "--source", "t1.py:1")
        build.env.commit("marks")
        build.have("code-review")
        build.ok("done", "review", "--findings", str(build.whole_review()), "--check", build.integration_check())
        build.ok("done", "substantiate", "--source", "t2.py:1")
        build.ok("done", "verify", "--source", "test_t1.py:1")
        report = build.ok("done", "report", "--met", "all: I read it")
        self.assertRegex(report, rf"\nTicket 01: return 7 at {one}; Review: review by fresh sub-agents, .* of \w+\.\.{one}; ")
        self.assertRegex(report, rf"\nTicket 02: return 8 at {two}; Review: review by fresh sub-agents, .* of {one}\.\.{two}; ")

    def test_a_build_with_everything_reviewed_is_told_in_no_more_lines(self):
        build = Tickets(self, count=2)
        build.ticket(7, 1)
        build.ticket(8, 2)
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        report = self.end(build)
        # The part to look at first, the running product and the proof lines are told apart from this: the rest stays
        # as short as it was.
        new = ("Look here first", "- Claim ", "Running product: ", "Proof ")
        lines = [line for line in report[report.index("Report: "):].splitlines() if not line.startswith(new)]
        self.assertLessEqual(len(lines), 12, report)
        self.assertRegex(report, r"In the history since the start: .* in ticket 01's range and \w+\.\.\w+|"
                                 r"In the history since the start: .* in \w+\.\.\w+ and ticket 01's range")
        self.assertNotIn("in none of these ranges", report)


if __name__ == "__main__":
    unittest.main()
