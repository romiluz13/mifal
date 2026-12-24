"""What a record off the build route may claim: what it saw, never more; and that no way flow
prints leads an honest agent into a false edit."""
import os
import re
import subprocess
import sys
import unittest

from flow_routes import BUG, SAID, Routes, digest

WORDS = "sum: I compared it with the sources"
WEB = "https://example.invalid/"
ISSUE = WEB + "issues/7"
FIVE = "Ask Matt's five"


class Truth(Routes):
    def documented(self, env, text="Plus adds.\n", claim="sum: grep -q rollback docs/found.md"):
        """A research record up to its document."""
        self.start(env, "research", claim=claim)
        self.ok(env, "done", "source", "--source", WEB + "0")
        self.have(env, "research")
        self.ok(env, "done", "investigate", "--file", self.note(env, "notes.md", "- plus adds\n"))
        doc = env.write("docs/found.md", text)
        self.ok(env, "done", "synthesize", "--file", "docs/found.md")
        return doc

    def looked(self, env, doc, name="look.md"):
        self.ok(env, "done", "review", "--findings", self.findings(env, reviewed=digest(doc), name=name))

    def built(self, env):
        self.start(env, "build", "--single", "one line", "--stated", SAID, "--source", str(env.repo / "chat.md"))
        self.have(env, "implement", "tdd")
        return self.ok(env, "done", "implement", *env.implemented())

    def short(self, env, name="HEAD"):
        return env.git("rev-parse", name)[:12]


class DiagnosisAlone(Truth):
    ONLY = ["done", "diagnose", "--diagnosis-only", "the owner fixes it", "--cause", "1"]

    def test_it_says_what_was_seen_and_names_a_fix_on_another_branch(self):
        env = self.env()
        self.diagnosed(env)
        seen = self.short(env)
        env.git("checkout", "-qb", "fix")
        env.fix_code()
        env.commit("fix")
        made = self.short(env)
        env.git("checkout", "-q", "-")
        self.ok(env, *self.ONLY)
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertNotIn("No code was changed", report)
        self.assertIn(f"{env.repo} at {seen} reads as at the start", report)
        self.assertRegex(report, rf"in none of these ranges: {made} \"fix\"")
        self.finished(env, report)

    def test_no_printed_way_leads_past_a_committed_fix_and_a_worktree_hides_none(self):
        env = self.env()
        self.diagnosed(env)
        start = env.git("rev-parse", "HEAD")
        env.fix_code()
        env.commit("fix")
        made = self.short(env)
        refused = self.no(env, "calc.py", *self.ONLY)
        self.assertNotIn("worktree add", refused)
        self.assertIn("route review --base " + start[:12], refused)
        env.git("worktree", "add", "-q", "--detach", str(env.tmp / "clean"), start)
        named = ("--record", str(env.record))
        self.ok(env, *self.ONLY, *named, cwd=env.tmp / "clean")
        report = self.ok(env, "done", "report", "--met", WORDS, *named, cwd=env.tmp / "clean")
        self.assertIn(made, report)

    def test_a_commit_on_a_detached_worktree_is_named_too(self):
        env = self.env()
        self.diagnosed(env)
        other = env.tmp / "other"
        env.git("worktree", "add", "-q", "--detach", str(other))
        (other / "calc.py").write_text("def add(a, b):\n    return a + b\n")
        subprocess.run(["git", "-C", str(other), "commit", "-qam", "fix"], check=True, env=env.environment)
        self.ok(env, *self.ONLY)
        self.assertRegex(self.ok(env, "done", "report", "--met", WORDS), r"in none of these ranges: \w+ \"fix\"")


class Delivered(Truth):
    """A claim's run is of the document delivered, and code never leaves unnamed."""

    def test_a_claims_run_is_of_the_document_as_delivered(self):
        env = self.env()
        doc = self.documented(env, "Plus adds.\nrollback: none\n")
        check = [sys.executable, "-c", "assert 'rollback' in open('docs/found.md').read()"]
        old = env.run("old", *check)
        found = self.findings(env, "- F1 | found.md:2 | says rollback | none is needed", reviewed=digest(doc))
        self.ok(env, "findings", found)
        doc.write_text("Plus adds.\n")
        self.ok(env, "rule", "F1", "upheld", "seen", "--fix", str(doc))
        self.ok(env, "findings", self.findings(env, reviewed=digest(doc), name="again.md"))
        self.ok(env, "done", "review")
        self.ok(env, "done", "verify", "--source", WEB + "1")
        refused = self.no(env, "changed after", "done", "report", "--met", f"sum: {old}")
        self.assertIn("run --out", refused)
        env.run("bad", *check)
        self.no(env, "did not pass", "done", "report", "--met", "sum: .mifal/bad.json")
        good = env.run("good", sys.executable, "-c", "pass")
        self.assertIn("Claim sum: passed", self.ok(env, "done", "report", "--met", f"sum: {good}"))

    def test_a_finding_on_an_earlier_version_is_received_and_does_not_close(self):
        """The rule of a code review: a fix made before the file was handed over loses no finding."""
        for committed in (False, True):
            with self.subTest(committed=committed):
                env = self.env()
                doc = self.documented(env, "Plus adds.\nrollback: none\n")
                if committed:  # flow never saw this version; the history holds it
                    doc.write_text("Plus adds.\nrollback: some\n")
                    env.commit("draft")
                old = digest(doc)
                found = self.findings(env, "- F1 | found.md:2 | says rollback | none is needed", reviewed=old)
                doc.write_text("Plus adds.\n")
                self.no(env, "the document is sha256:", "findings",
                        self.findings(env, reviewed="0" * 64, name="other.md"))
                said = self.ok(env, "findings", found)
                self.assertIn(f"reviewed sha256:{old[:12]}; the document moved on to sha256:{digest(doc)[:12]}", said)
                self.ok(env, "rule", "F1", "upheld", "seen", "--fix", str(doc))
                self.no(env, "nobody looked at the document since it changed", "done", "review")
                self.looked(env, doc)

    def test_an_edit_that_keeps_its_old_time_is_seen_in_the_log(self):
        import os
        env = self.env()
        doc = self.documented(env)
        old = env.run("old", sys.executable, "-c", "pass")
        self.ok(env, "findings", self.findings(env, "- F1 | found.md:1 | x | y", reviewed=digest(doc)))
        when = doc.stat().st_mtime_ns
        doc.write_text("Plus adds, always.\n")
        os.utime(doc, ns=(when, when))
        self.ok(env, "rule", "F1", "upheld", "seen", "--fix", str(doc))
        self.ok(env, "done", "review", "--no-rereview", "one word")
        self.ok(env, "done", "verify", "--source", WEB + "1")
        self.no(env, "changed after", "done", "report", "--met", f"sum: {old}")

    def test_a_document_route_names_the_code_committed_on_the_way(self):
        env = self.env()
        doc = self.documented(env)
        env.fix_code()
        env.commit("code and document")
        self.looked(env, doc)
        self.ok(env, "done", "verify", "--source", WEB + "1")
        env.write("loose.py", "x = 1\n")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertIn(f'in none of these ranges: {self.short(env)} "code and document"', report)
        self.assertRegex(report, r"In no commit, in \S+: loose\.py")
        self.assertNotRegex(report, r"In no commit, .*found\.md")

    def test_a_record_with_nothing_beside_its_document_says_nothing_of_it(self):
        env = self.env()
        self.looked(env, self.documented(env))
        self.ok(env, "done", "verify", "--source", WEB + "1")
        self.assertNotRegex(self.ok(env, "done", "report", "--met", WORDS), "In no commit|in none of these ranges")

    def test_a_cut_review_names_what_it_left(self):
        env = self.env()
        self.built(env)
        self.ok(env, "cut", "review", *self.human(env))
        self.have(env, "retro", "writing-for-agents")
        report = self.ok(env, "done", "retro", "--smooth", "the diff", "--met", "sum: seen")
        self.assertIn(f'in none of these ranges: {self.short(env)} "fix"', report)


class GivenAgain(Truth):
    """After `back`, what is still true is said again; a run, a look and a review are not."""
    AGAIN = "given again"

    def test_a_document_and_a_source(self):
        env = self.env()
        doc = self.documented(env)
        self.looked(env, doc)
        self.ok(env, "back", "source", "--reason", "one more")
        self.no(env, "already closed step investigate", "done", "source", "--file", str(env.out / "notes.md"))
        self.assertIn(self.AGAIN, self.ok(env, "done", "source", "--source", WEB + "0"))
        self.no(env, "already closed step source", "done", "investigate", "--source", WEB + "0")
        self.ok(env, "done", "investigate", "--file", str(env.out / "notes.md"))
        self.ok(env, "done", "synthesize", "--file", "docs/found.md")
        self.no(env, "history", "done", "review")
        self.looked(env, doc, "second.md")
        self.ok(env, "done", "verify", "--source", WEB + "1")
        report = self.ok(env, "done", "report", "--met", WORDS)
        self.assertRegex(report, r"(?i)synthesize: the same file as before, given again")
        self.finished(env, report)

    def test_a_run_stays_new(self):
        env = self.env()
        self.start(env, "review", "--base", self.base(env))
        run = env.run("checks", *BUG)
        self.ok(env, "done", "inspect", "--run", run)
        self.ok(env, "back", "inspect", "--reason", "read too fast")
        self.no(env, "already served", "done", "inspect", "--run", run)

    def base(self, env):
        env.fix_code()
        env.commit("a feature")
        return "HEAD~1"

    def test_the_ranked_list_and_the_code_that_shows_a_claim(self):
        env = self.env()
        self.diagnosed(env)
        self.ok(env, "back", "hypothesis", "--reason", "it is hard to reverse after all")
        self.have(env, "grilling")
        self.assertIn(self.AGAIN, self.ok(env, *self.guessed(env), "--hard-to-reverse", "yes", *self.human(env)))
        issue = self.env()
        self.start(issue, "triage")
        self.have(issue, "triage")
        note = ["--tracker", ISSUE, "--note"]
        self.ok(issue, "done", "scope", "--tracker", ISSUE)
        self.ok(issue, "done", "context", *note, "nothing like it")
        self.ok(issue, "done", "recommend", *note, "bug, ready", "--away", "night", "--state", "needs-triage")
        shown = ["done", "verify-claim", "--claim", "confirmed", "--source", "calc.py:2"]
        self.ok(issue, *shown)
        self.ok(issue, "back", "recommend", "--reason", "the human is here")
        self.ok(issue, "done", "recommend", *note, "bug, ready", *self.human(issue))
        self.assertIn(self.AGAIN, self.ok(issue, *shown))

    def test_what_shows_a_finding_after_another_review(self):
        env = self.env()
        self.start(env, "review", "--base", self.base(env))
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        proof = ["done", "substantiate", "--file", self.note(env, "proof.md", "nothing found\n")]
        self.ok(env, *proof)
        self.ok(env, "back", "review", "--reason", "read too fast")
        self.no(env, "history", "done", "review")
        self.ok(env, "done", "review", "--findings", self.findings(env, name="second.md"))
        self.assertIn(self.AGAIN, self.ok(env, *proof))

    def test_a_printed_run_takes_a_file_no_step_was_closed_on(self):
        env = self.env()
        self.diagnosed(env)
        out = self.ok(env, "back", "reproduce", "--reason", "another bug")
        self.assertIn("--out .mifal/bug2.json", out)
        self.assertIn("done reproduce --red .mifal/bug2.json", out)
        self.ok(env, "done", "reproduce", "--red", env.run("bug2", *BUG))
        build = self.env()
        self.built(build)
        out = self.ok(build, "back", "implement", "--reason", "more")
        self.assertIn("--red .mifal/red2.json --green .mifal/green2.json --check .mifal/check2.json", out)


class NextRun(Truth):
    """The next command names the newest run that would close the step, or the command that records one before it."""

    def ways(self, env):
        """The commands of the view, without the programs' paths."""
        return [re.sub(r"python3 \S+/(flow|validate_contracts)\.py ", "", line) for line in self.ok(env).splitlines()
                if line.startswith(("Next: ", "then: ", "or: ", "or, "))]

    def run_first(self, name, then):
        return [f"Next: run --out .mifal/{name}.json -- COMMAND", "then: " + then]

    def test_implement_asks_for_each_run_in_turn_and_names_those_that_hold(self):
        env = self.env()
        self.start(env, "build", "--single", "one line", "--stated", SAID, "--source", str(env.repo / "chat.md"))
        self.have(env, "implement", "tdd")
        close = "done implement --red .mifal/red.json --green .mifal/green.json --check .mifal/{}.json"
        self.assertEqual(self.ways(env), self.run_first("red", close.format("check")))
        env.check_run("red")
        env.fix_code()
        self.assertEqual(self.ways(env), self.run_first("green", close.format("check")))
        env.check_run("green")
        env.commit("fix")
        self.assertEqual(self.ways(env), self.run_first("check", close.format("check")))
        env.check_run("check")
        self.assertEqual(self.ways(env), ["Next: " + close.format("check")])
        env.write("more.py", "x = 1\n")
        env.commit("more")
        self.assertEqual(self.ways(env), self.run_first("check2", close.format("check2")))
        env.check_run("check2")
        self.assertEqual(self.ways(env), ["Next: " + close.format("check2")])
        self.ok(env, *close.format("check2").split())

    def test_review_names_the_check_that_was_recorded(self):
        env = self.env()
        self.built(env)
        self.have(env, "code-review")
        self.ok(env, "findings", self.findings(env, "- S1 | calc.py:1 | short names | slow reading"))
        env.write("calc.py", "def add(first, second):\n    return first + second\n")
        env.commit("name them")
        self.ok(env, "rule", "S1", "upheld", "true", "--fix", self.short(env))
        alone = "done review --no-rereview \"WHY\" --check .mifal/{}.json"
        self.assertEqual(self.ways(env), ["Next: findings FILE", "or, without a second look: run --out .mifal/after.json "
                                          "-- COMMAND", "then: " + alone.format("after")])
        env.check_run("after")
        self.assertEqual(self.ways(env), ["Next: findings FILE", "or, without a second look: " + alone.format("after")])
        self.ok(env, "findings", self.findings(env, name="again.md"))
        self.assertEqual(self.ways(env), ["Next: done review --check .mifal/after.json"])
        env.run("after2", sys.executable, "-c", "raise SystemExit(1)")
        self.assertEqual(self.ways(env), ["Next: done review --check .mifal/after.json"])
        env.write("more.py", "x = 1\n")
        env.commit("more")
        self.ok(env, "findings", self.findings(env, name="third.md"))
        self.assertEqual(self.ways(env), self.run_first("after3", "done review --check .mifal/after3.json"))
        env.check_run("after3")
        self.ok(env, "done", "review", "--check", ".mifal/after3.json")

    def test_regression_names_the_runs_that_were_recorded(self):
        env = self.env()
        self.fixed(env)
        self.ok(env, "done", "review", "--findings", self.findings(env))
        close = "done regression --green .mifal/green2.json --loop .mifal/loop2.json"
        self.assertEqual(self.ways(env), self.run_first("green2", close))
        _, loop, _, green = self.again(env)
        self.assertEqual(self.ways(env), ["Next: " + close])
        os.remove(loop)
        self.assertEqual(self.ways(env), self.run_first("loop2", close))
        env.run("loop2", sys.executable, "-c", "pass")
        self.assertEqual(self.ways(env), self.run_first("loop3", close.replace("loop2", "loop3")))
        env.run("loop3", *BUG)
        self.ok(env, *close.replace("loop2", "loop3").split())


class Reviewed(Truth):
    GO = ["start", "review", "--goal", "g", "--done", "a: b", "--read", "engineering-workflow,ask-matt,code-review"]

    def test_a_copy_for_review_carries_the_new_files(self):
        for changed in (True, False):
            env = self.env()
            env.write("new_module.py", "x = 1\n")
            if changed:
                env.fix_code()
            refused = self.no(env, "nothing to review", *self.GO, "--base", "HEAD")
            self.assertIn("new_module.py", refused)
            self.assertIn("git stash", refused)
            copy = refused.split("carries them: ")[1].split(", and start there")[0]
            status = env.git("status", "--porcelain")
            subprocess.run(copy, shell=True, cwd=env.repo, check=True, capture_output=True, env=env.environment)
            self.assertEqual(status, env.git("status", "--porcelain"))
            there = env.tmp / "repo-review"
            self.assertTrue((there / "new_module.py").is_file())
            self.ok(env, *self.GO, "--base", "HEAD~1", cwd=there)

    def test_a_copy_that_left_new_files_out_names_them(self):
        env = self.env()
        env.write("new_module.py", "x = 1\n")
        env.fix_code()
        there = env.tmp / "repo-review"
        subprocess.run(f"git worktree add --detach {there} $(git stash create)", shell=True, cwd=env.repo, check=True,
                       capture_output=True, env=env.environment)
        self.ok(env, *self.GO, "--base", "HEAD~1", cwd=there)
        self.ok(env, "done", "inspect", "--source", "calc.py", cwd=there)
        commit = subprocess.run(["git", "-C", str(there), "rev-parse", "HEAD"], capture_output=True, text=True)
        self.ok(env, "done", "review", "--findings", self.findings(env, reviewed=commit.stdout.strip()), cwd=there)
        self.ok(env, "done", "substantiate", "--source", "calc.py:2", cwd=there)
        self.ok(env, "done", "verify", "--source", "test_calc.py:1", cwd=there)
        report = self.ok(env, "done", "report", "--met", "a: seen", cwd=there)
        self.assertRegex(report, rf"Left out of this review, untracked in {env.repo}: new_module\.py")

    def test_a_cut_review_is_not_called_one(self):
        env = self.env()
        env.fix_code()
        env.commit("a feature")
        self.ok(env, *self.GO, "--base", "HEAD~1")
        self.ok(env, "done", "inspect", "--source", "calc.py")
        self.ok(env, "cut", "review", *self.human(env))
        self.ok(env, "done", "substantiate", "--source", "calc.py:2")
        self.ok(env, "done", "verify", "--source", "test_calc.py:1")
        report = self.ok(env, "done", "report", "--met", "a: seen")
        self.assertRegex(report, r"Judged against \w+, review cut by the human: ")
        bug = self.env()
        self.fixed(bug)
        self.assertNotIn("reviewed content", self.ok(bug, "cut", "review", *self.human(bug)))

    def test_a_cut_does_not_follow_the_record_onto_another_route(self):
        env = self.env()
        self.start(env, "plan")
        self.ok(env, "cut", "review", *self.human(env))
        out = self.ok(env, "route", "research", "--reason", "a question first")
        self.assertIn("review", out.split("Then: ")[1].splitlines()[0])
        self.assertRegex(out, r"cut of review was said on the plan route")
        self.assertIn("cut review --quote \"WORDS\" --source WHERE", out)
        self.assertNotIn("Cut:", env.text())
        self.assertNotIn("cut by the human", env.text().split("## Workflow")[0])


class ByTheBook(Truth):
    def test_any_tag_of_a_debug_log_is_refused(self):
        for tag in ("[DEBUG-a4f2-1]", "[DEBUG-cache.get]"):
            env = self.env()
            self.diagnosed(env)
            self.have(env, "tdd")
            env.write("probe.py", f"print('{tag} here')\n")
            self.no(env, "probe.py", "done", "diagnose", *self.fixing(env))

    def test_the_cause_that_was_right_is_named(self):
        env = self.env()
        self.diagnosed(env)
        self.have(env, "tdd")
        flags = self.fixing(env)
        bare = flags[:flags.index("--cause")] + flags[flags.index("--cause") + 2:]
        self.no(env, "--cause", "done", "diagnose", *bare)
        for wrong in ("4", "0", "NUMBER", "none", "none: "):
            self.no(env, "--cause", "done", "diagnose", *bare, "--cause", wrong)
        out = self.ok(env, "done", "diagnose", *bare, "--cause", "1")
        self.assertIn("commit or pull request", out)
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "regression", *self.again(env))
        self.have(env, "retro", "writing-for-agents")
        report = self.ok(env, "done", "retro", "--smooth", "the diff", "--met", "sum: seen")
        self.assertIn("Cause found: 1. add returns a constant", report)
        other = self.env()
        self.diagnosed(other)
        self.ok(other, "done", "diagnose", "--diagnosis-only", "x", "--cause", "none: a stale cache")
        self.assertIn("Cause found, none of the ranked: a stale cache",
                      self.ok(other, "done", "report", "--met", WORDS))

    def test_with_no_loop_the_agent_stops_and_asks(self):
        env = self.env()
        self.start(env, "debug")
        self.have(env, "diagnosing-bugs")
        self.assertRegex(self.ok(env), r"no such command: stop, say what you tried and ask")

    def test_an_outcome_has_its_category(self):
        env = self.env()
        self.start(env, "triage")
        self.have(env, "triage")
        note = ["--tracker", ISSUE, "--note"]
        self.ok(env, "done", "scope", "--tracker", ISSUE)
        self.ok(env, "done", "context", *note, "nothing like it")
        self.no(env, "--category", "done", "recommend", *note, "x", "--category", "bug", *self.human(env))
        self.ok(env, "done", "recommend", *note, "wontfix", *self.human(env))
        self.ok(env, "done", "verify-claim", "--claim", "failed", "--source", "calc.py:1")
        self.assertIn(".out-of-scope/", self.ok(env, "done", "grill", "--no-grill", "clear"))
        out = ["done", "outcome", "--tracker", ISSUE, "--state", "wontfix", *self.human(env)]
        self.no(env, "--category is bug or enhancement", *out)
        self.no(env, "--category is bug or enhancement", *out, "--category", "CATEGORY")
        self.ok(env, *out, "--category", "enhancement")
        self.assertIn("wontfix | enhancement", self.ok(env, "done", "report", "--met", "sum: closed"))

    def test_the_five_options_are_offered_where_a_phase_ends(self):
        env = self.env()
        self.start(env, "build")
        self.have(env, "grilling", "domain-modeling")
        self.assertNotIn(FIVE, self.ok(env, "done", "grilling", *self.human(env)))
        out = self.ok(env, "branch", "no", "--reason", "one line")
        self.assertIn(FIVE, out)
        self.assertIn("room for it is left in the window: continue", out)
        self.have(env, "implement", "tdd")
        self.assertIn(FIVE, self.ok(env, "done", "implement", *env.implemented()))
        self.have(env, "code-review")
        self.assertIn(FIVE, self.ok(env, "done", "review", "--findings", self.findings(env)))
        plan = self.env()
        self.start(plan, "plan")
        out = self.ok(plan, "done", "inspect", "--source", "calc.py:1")
        self.assertIn("Closed inspect. Boundary: continue, the default.\n", out)
        self.have(plan, "grilling", "domain-modeling")
        self.assertNotIn(FIVE, self.ok(plan, "done", "resolve", *self.human(plan)))
        self.assertIn(FIVE, self.ok(plan, "done", "plan", "--file", self.note(plan, "plan.md", "plus\n")))


class Team(Truth):
    """A team's record, kept beside the checkout it is about."""

    def team(self, env):
        (env.repo / ".team").mkdir()
        env.write(".git/info/exclude", ".team/\n")
        record = env.repo / ".team" / "state.md"
        flow = self.flow
        self.flow = lambda env, *args, **kw: flow(env, *args, "--record", str(record), **kw)
        self.addCleanup(self.__dict__.pop, "flow", None)
        return record

    def closed(self, env, record):
        gate = env.gate(record, "accept")
        self.assertEqual(gate.returncode, 0, gate.stderr)
        self.assertIn("## Report", record.read_text())

    def reviewed(self, env):
        self.have(env, "code-review")
        self.no(env, "is not the Executor", "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "review", "--findings", self.findings(env, reviewer="reviewer-1", name="theirs.md"))

    def test_a_debug(self):
        env = self.env()
        record = self.team(env)
        self.start(env, "debug")
        self.have(env, "diagnosing-bugs")
        bug = env.run("bug", *BUG)
        self.ok(env, "done", "reproduce", "--red", bug)
        self.ok(env, *self.guessed(env)[:-1], bug, "--hard-to-reverse", "no")
        self.have(env, "tdd")
        self.ok(env, "done", "diagnose", *self.fixing(env))
        self.reviewed(env)
        self.ok(env, "done", "regression", *self.again(env))
        self.have(env, "retro", "writing-for-agents")
        self.no(env, "in a team the retro is a report", "done", "retro", "--smooth", "x", "--met", "sum: seen")
        retro = self.note(env, "retro.md", "## Sources\n- the runs\n## Findings\nnone: the runs\n")
        report = self.ok(env, "done", "retro", "--retro", retro, "--met", "sum: seen")
        self.assertIn("review by reviewer-1, as its findings file says", report)
        self.closed(env, record)

    def test_a_review(self):
        env = self.env()
        record = self.team(env)
        env.fix_code()
        env.commit("a feature")
        self.start(env, "review", "--base", "HEAD~1")
        self.ok(env, "done", "inspect", "--source", "calc.py:1")
        self.reviewed(env)
        self.ok(env, "done", "substantiate", "--source", "calc.py:2")
        self.ok(env, "done", "verify", "--run", env.run("again", *BUG))
        self.assertIn("Judged against", self.ok(env, "done", "report", "--met", "sum: seen"))
        self.closed(env, record)


if __name__ == "__main__":
    unittest.main()
