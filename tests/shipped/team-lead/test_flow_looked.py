"""One answer to "what was reviewed", asked by the report and by `route`; an interview is told alike on every route."""
import subprocess
import sys
import unittest

from flow_env import READ_ENTRY
from flow_routes import BUG, SAID, digest
from flow_ticket_env import Tickets
from test_flow_route_truth import ISSUE, WEB, WORDS, Truth

HEARD = "Interview closed{} on these words of the human, as the agent recorded them: \"{}\""


class Looked(Truth):
    """From the record's first start to what is delivered, whatever base a review was given."""

    def look(self, env, base):
        """A review route from its start to its report."""
        self.ok(env, "route", "review", "--base", base, "--reason", "only look at it")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "substantiate", "--source", "calc.py:2")
        self.ok(env, "done", "verify", "--source", "test_calc.py:1")
        return self.ok(env, "done", "report", "--met", WORDS)

    def test_a_base_after_the_fix_does_not_hide_it(self):
        env = self.env()
        self.diagnosed(env)
        env.fix_code()
        env.commit("fix")
        made = self.short(env)
        env.write("README", "more\n")
        env.commit("a word")
        later = self.short(env)
        report = self.look(env, made)
        self.assertRegex(report, rf"not reviewed here: calc\.py \(commit {made}\)")
        self.assertNotIn(later + ")", report)
        self.finished(env, report)
        whole = self.env()
        self.diagnosed(whole)
        start = self.short(whole)
        whole.fix_code()
        whole.commit("fix")
        self.assertNotIn("not reviewed here", self.look(whole, start))

    def test_a_base_inside_a_build_does_not_hide_its_first_commit(self):
        env = self.env()
        self.built(env)
        made = self.short(env)
        env.write("neg.py", "def neg(a):\n    return -a\n")
        env.commit("more")
        self.assertRegex(self.look(env, made), rf"not reviewed here: calc\.py \(commit {made}\)")

    def test_route_says_nobody_reviewed_only_while_nobody_did(self):
        env = self.env()
        self.built(env)
        self.no(env, "nobody reviewed", "route", "research", "--reason", "a question")
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        refused = self.no(env, "closed on committed code", "route", "research", "--reason", "a question")
        self.assertNotIn("nobody reviewed", refused)
        self.assertNotIn("route review", refused)
        self.assertIn("go on with this build", refused)

    def finish(self, env):
        self.have(env, "retro", "writing-for-agents")
        return self.ok(env, "done", "retro", "--smooth", "the diff", "--met", "sum: seen")

    def test_a_squash_of_what_was_reviewed_was_looked_at(self):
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
        self.assertNotIn("not reviewed here", self.finish(env))

    def test_a_review_taken_back_looked_at_nothing(self):
        env = self.env()
        self.built(env)
        made = self.short(env)
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "back", "review", "--reason", "read too fast")
        self.ok(env, "cut", "review", *self.human(env))
        self.assertRegex(self.finish(env), rf"not reviewed here: calc\.py \(commit {made}\)")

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
        self.assertRegex(report, r"On another branch or worktree since the start, by this task or another, not "
                                 r"reviewed here: other\.py \(commit ")
        self.assertNotIn("Committed since the start", report)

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
        self.assertRegex(report, rf"In no commit and not reviewed here, in {env.repo}: calc\.py")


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
        go = ["start", "review", "--goal", "g", "--done", "a: b", "--read", "engineering-workflow,ask-matt,code-review"]
        refused = self.no(env, "nothing to review", *go, "--base", "HEAD")
        self.assertIn("leaves out .env, app/.env.local", refused)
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
        self.assertIn('"files": [".env", "app/.env.local"]', (there / ".mifal" / "flow.md").read_text())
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
                self.have(env, "grilling")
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


class ToldByContent(Truth):
    """Review 78.3: what each look saw, by its content, and each round in the words of its own kind."""

    look = Looked.look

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

    def test_a_base_after_the_fix_does_not_hide_it_in_the_file_a_later_commit_touches(self):
        env = self.env()
        self.diagnosed(env)
        env.fix_code()
        env.commit("fix")
        made = self.short(env)
        env.write("calc.py", (env.repo / "calc.py").read_text() + "# a word\n")
        env.commit("a word")
        self.assertRegex(self.look(env, made), rf"not reviewed here: calc\.py \(commit {made}\)")

    def test_a_record_that_began_as_a_review_keeps_asking_from_its_base(self):
        env = self.env()
        first = self.short(env)
        env.write("neg.py", "def neg(a):\n    return -a\n")
        env.commit("before the record")
        self.start(env, "review", "--base", first)
        self.ok(env, "route", "research", "--reason", "a question first")
        self.document(env)
        self.ok(env, "done", "review", "--findings", self.read(env))
        self.ok(env, "done", "verify", "--source", "test_calc.py:1")
        self.assertIn("not reviewed here: neg.py", self.ok(env, "done", "report", "--met", WORDS))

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
                self.have(env, "grilling")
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
        self.assertIn(f"of {made}, in a review that never closed, since the route changed", report)
        self.assertIn("- F1 upheld, reported and not fixed here: calc.py:1", report)
        self.assertNotIn(f"sha256:{made}", report)
        self.assertRegex(report, rf"not reviewed here: calc\.py \(commit {made}\)")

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


class TicketsLooked(unittest.TestCase):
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

    def test_an_accepted_return_that_is_in_the_branch_is_not_named_elsewhere(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                self.assertNotIn("not reviewed here", self.squashed(builder))

    def test_what_a_worker_committed_after_its_return_is_named(self):
        self.assertRegex(self.squashed("implement", late=True), r"On another branch .*not reviewed here: after\.py \(commit ")

    def test_tickets_reviewed_one_by_one_are_told_so_by_the_report_and_by_route(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                build = Tickets(self, builder, count=2)
                build.env.write("chat.md", "The human: drop the last look\n")
                build.env.commit("chat")
                build.ticket(7, 1)
                build.ticket(8, 2)
                build.ok("done", "implement", "--check", build.integration_check())
                alone = builder == "implement-spec"
                refused = build.refused("would end with it while", "route", "research", "--reason", "a question")
                self.assertRegex(refused, r"nobody reviewed [^:(]*t1\.py" if alone else
                                 r"review saw [^:(]*t1\.py[^:(]* ticket by ticket, not as a whole")
                self.assertEqual("ticket by ticket" in refused, not alone, refused)
                self.assertIn("route review --base", refused)
                build.ok("cut", "review", "--quote", "drop the last look", "--source", "chat.md")
                build.have("retro", "writing-for-agents")
                report = build.ok("done", "retro", "--smooth", "tasks/7.md and tasks/8.md", "--met",
                                  f"all: {build.integration_check()}")
                code = next(line for line in report.splitlines() if "t1.py, " in line and "since the start" in line)
                self.assertEqual("not reviewed here" in code, alone, code)
                self.assertEqual("reviewed ticket by ticket, not as a whole" in code, not alone, code)



if __name__ == "__main__":
    unittest.main()
