"""What an agent leaves out with a reason is in the report, and what the workflow map offers is on the screen."""
import argparse
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import flow_walks.build
import flow_walks.code
import flow_walks.documents
import flow_walks.trackers
from flow_routes import BUG, SAID, Routes, digest
from flow_ticket_env import Tickets
from paths import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
import flow_commands  # noqa: E402
import flow_record  # noqa: E402
import validate_contracts  # noqa: E402

ISSUE = "https://example.invalid/issues/7"
PASS = [sys.executable, "-B", "-c", "pass"]
# Flags whose help asks for a reason and that leave out no step and no evidence of one.
KEEPS = {("done", "reason"): "a boundary, or where the work is", ("done", "retro"): "examined, and nothing found",
         ("back", "reason"): "a step done again", ("route", "reason"): "another route",
         ("stop", "reason"): "no report: the record closes unfinished"}


def asking():
    """Every (command, flag) whose help speaks of a reason, or of the word none in place of the thing."""
    found = set()
    for name, module in flow_commands.load().items():
        parser = argparse.ArgumentParser(add_help=False)
        module.add_arguments(parser)
        found |= {(name, a.dest) for a in parser._actions
                  if re.search(r"\bwhy\b|\bnone\b|in their words", a.help or "", re.I)}
    return found


class LeftOut(Routes):
    """Each build closes a record of one kind; it returns the report and {(command, flag): the agent's words}."""

    def reviewed(self, env):
        """A finding upheld and fixed, with no second look."""
        self.have(env, "code-review")
        self.ok(env, "findings", self.findings(env, "- F1 | calc.py:2 | a | b"))
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("fix F1")
        self.ok(env, "rule", "F1", "upheld", "seen", "--fix", "HEAD")
        self.ok(env, "done", "review", "--no-rereview", "a swap of two names", "--check", env.run("after", *PASS))
        self.have(env, "retro", "writing-for-agents")

    def retro(self, env):
        return self.ok(env, "done", "retro", "--smooth", "the whole diff", "--met", f"sum: {env.run('claim', *BUG)}")

    def small(self):
        env = self.env()
        self.start(env, "build", "--single", "one function", "--stated", SAID, "--source", str(env.repo / "chat.md"),
                   "--ddd", "n/a: plus is old", "--ux", "n/a: nobody sees it", "--request", "none: said by voice")
        self.have(env, "implement", "tdd")
        env.fix_code()
        env.commit("tidy")
        self.ok(env, "done", "implement", "--no-behaviour", "tidied the names", "--check", env.run("check", *PASS))
        self.reviewed(env)
        return self.retro(env), {
            ("start", "single"): "one function", ("start", "ddd"): "plus is old", ("start", "ux"): "nobody sees it",
            ("start", "request"): "said by voice", ("done", "no_behaviour"): "tidied the names",
            ("done", "no_rereview"): "a swap of two names", ("done", "smooth"): "the whole diff"}

    def alone(self):
        env = self.env()
        self.start(env, "build")
        self.have(env, "grilling")
        notes = self.note(env, "own.md", "- plus | source: request | cost: one line | reversible: yes\n")
        self.ok(env, "done", "grilling", "--self-settled", notes, "--away", "on a night flight")
        self.ok(env, "branch", "no", "--reason", "an hour of work", "--request", "none: a call")
        self.have(env, "implement", "tdd")
        env.fix_code()
        env.commit("tidy")
        self.ok(env, "done", "implement", "--no-behaviour", "comments", "--check", env.run("check", *PASS))
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.have(env, "retro", "writing-for-agents")
        return self.retro(env), {("done", "away"): "on a night flight", ("branch", "reason"): "an hour of work",
                                 ("branch", "request"): "a call"}

    def fix(self):
        env = self.env()
        self.diagnosed(env, "--ddd", "n/a: our own code")
        env.fix_code()
        env.commit("fix")
        self.ok(env, "done", "diagnose", "--loop", env.run("loop", *BUG), "--no-seam", "two processes race", "--check",
                env.run("check", *PASS), "--cause", "none: a stale cache")
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "regression", "--loop", env.run("loop2", *BUG))
        self.have(env, "retro", "writing-for-agents")
        return self.retro(env), {("done", "no_seam"): "two processes race", ("done", "cause"): "a stale cache",
                                 ("start", "ddd"): "our own code"}

    def diagnosis(self):
        env = self.env()
        self.diagnosed(env, "--ux", "n/a: a library")
        self.ok(env, "done", "diagnose", "--diagnosis-only", "the owner fixes it", "--cause", "1")
        return self.ok(env, "done", "report", "--met", "sum: seen"), {
            ("done", "diagnosis_only"): "the owner fixes it", ("start", "ux"): "a library"}

    def issue(self):
        env = self.env()
        self.start(env, "triage")
        self.have(env, "triage")
        self.ok(env, "done", "scope", "--tracker", ISSUE)
        self.ok(env, "done", "context", "--tracker", ISSUE, "--note", "none rejected before")
        self.ok(env, "done", "recommend", "--tracker", ISSUE, "--note", "a bug", "--away", "the maintainer sleeps",
                "--state", "needs-triage")
        self.ok(env, "done", "verify-claim", "--claim", "failed", "--source", "calc.py:1")
        self.ok(env, "done", "grill", "--no-grill", "the steps say it all")
        self.ok(env, "done", "outcome", "--tracker", ISSUE, "--category", "bug", "--state", "needs-triage")
        return self.ok(env, "done", "report", "--met", "sum: waiting"), {
            ("done", "away"): "the maintainer sleeps", ("done", "no_grill"): "the steps say it all"}

    def document(self):
        env = self.env()
        self.start(env, "research", "--ddd", "n/a: the sources are the work")
        self.ok(env, "done", "source", "--file", self.note(env, "sources.md", "- the language reference\n"))
        self.have(env, "research")
        self.ok(env, "done", "investigate", "--file", self.note(env, "notes.md", "- plus adds\n"))
        found = env.write("found.md", "Plus adds.\n")
        self.ok(env, "done", "synthesize", "--file", str(found))
        self.ok(env, "findings", self.findings(env, "- F1 | found.md:1 | x | y", reviewed=f"sha256:{digest(found)}"))
        found.write_text("Plus adds, always.\n")
        self.ok(env, "rule", "F1", "upheld", "seen", "--fix", str(found))
        self.ok(env, "done", "review", "--no-rereview", "one more word")
        self.ok(env, "done", "verify", "--source", "https://example.invalid/reference")
        return self.ok(env, "done", "report", "--met", "sum: read"), {
            ("done", "no_rereview"): "one more word", ("start", "ddd"): "the sources are the work"}

    def tickets(self):
        build = Tickets(self, "implement-spec")
        build.brief(7, "01")
        build.work(7, 1)
        build.files[0].write_text(build.files[0].read_text().replace("returns its number", "returns a number"))
        build.ok("ticket", str(build.files[0]), "--reason", "clearer", "--source", "chat")
        build.ok("accept", "7", "--still", "only the wording changed")
        build.env.write("one.py", "def t1():\n    return 1\n")
        build.env.commit("t1 under another name")
        build.brief(8, "02")
        repo = build.worktree(8)
        (repo / "notes.md").write_text("t2\n")
        build.git("add", "-A", repo=repo)
        build.git("commit", "-qm", "docs", repo=repo)
        build.fill(8, {"No behaviour": "a page of docs", "Check run": build.check(8, repo)})
        build.ok("accept", "8")
        build.merge(8)
        build.ok("ticket", "03", "--dropped", "--reason", "we can live without it", "--source", "chat")
        build.ok("done", "implement", "--check", build.integration_check(), "--delivered", "renamed to one.py")
        build.have("code-review")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        build.have("retro", "writing-for-agents")
        report = build.ok("done", "retro", "--smooth", "tasks/7.md and tasks/8.md", "--met",
                          f"all: {build.integration_check()}")
        return report, {("accept", "still"): "only the wording changed", ("done", "delivered"): "renamed to one.py",
                        ("return", "No behaviour"): "a page of docs", ("ticket", "reason"): "we can live without it",
                        ("ticket", "dropped"): "03 was dropped"}

    def test_the_report_tells_the_words_of_each_flag_that_leaves_something_out(self):
        held = set()
        for kind in (self.small, self.alone, self.fix, self.diagnosis, self.issue, self.document, self.tickets):
            report, said = kind()
            for flag, words in said.items():
                with self.subTest(kind=kind.__name__, flag=flag):
                    self.assertIn(words, report)
            held |= set(said)
        # `brief --request` is held by the one parser the three commands share.
        self.assertEqual(asking() - set(KEEPS) - held - {("brief", "request")}, set(), "no report was read for these flags")

    def test_a_default_is_not_told_as_the_agents_words(self):
        env = self.env()
        self.diagnosed(env)
        self.ok(env, "done", "diagnose", "--diagnosis-only", "the owner fixes it", "--cause", "1")
        self.assertNotIn("not selected", self.ok(env, "done", "report", "--met", "sum: seen"))


WALKS = {f"{module.__name__}:{name}": path for module in (flow_walks.build, flow_walks.code, flow_walks.documents,
                                                         flow_walks.trackers) for name, path in module.PATHS.items()}


class Offers(Routes):
    """The map's Offers column against what flow prints, row by row."""

    def rows(self):
        table, errors = validate_contracts.read_steps(
            (SCRIPTS.parents[1] / "engineering-workflow/references/workflow-map.md").read_text(encoding="utf-8"))
        self.assertEqual(errors, [])
        return {(route, branch, row.step): row.offers for (route, branch), rows in table.items() for row in rows}

    def printed(self, text):
        return {tuple(o.removeprefix("if ").rsplit(": ", 1)) for line in text.splitlines()
                for m in [re.match(r"Offers(?: of scope| for the screen)?: (.*)", line)] if m for o in m[1].split("; ")}

    def test_start_prints_the_offers_of_the_scope_it_closes(self):
        rows = self.rows()
        for tracker in (False, True):
            for route in ("build", "plan", "debug", "review", "research"):
                with self.subTest(route=route, tracker=tracker):
                    env = self.env(tracker=tracker)
                    extra = ()
                    if route == "review":
                        env.git("tag", "base")
                        env.fix_code()
                        env.commit("work")
                        extra = ("--base", "base")
                    wanted = {o for (r, _, step), offers in rows.items() if (r, step) == (route, "scope") for o in offers
                              if not (tracker and o[1] == "setup-matt-pocock-skills")}
                    out = self.start(env, route, *extra)
                    self.assertLessEqual(wanted, self.printed(out), out)
                    self.assertEqual("setup-matt-pocock-skills" in out, not tracker and route not in ("review", "research"))
                    self.assertNotIn("wait-what", self.ok(env))

    def offered_at_diagnose(self, view):
        self.assertEqual(self.printed(view), set(self.rows()["debug", None, "diagnose"]), view)

    def test_a_long_folder_for_flow_itself_costs_no_offer(self):
        far = Path(tempfile.mkdtemp(prefix="flow-far-")).resolve()
        self.addCleanup(shutil.rmtree, far)
        copy = far / ("a-checkout-with-a-long-name-" * 6)
        shutil.copytree(SCRIPTS.parents[1], copy / "skills", ignore=shutil.ignore_patterns("__pycache__"))
        (copy / "tools").mkdir()
        shutil.copy(SCRIPTS.parents[2] / "tools" / "review-snapshot.py", copy / "tools")
        env = self.env(scripts=copy / "skills" / "team-lead" / "scripts")
        self.diagnosed(env)
        self.have(env, "tdd")
        self.offered_at_diagnose(self.ok(env))

    def test_a_long_named_record_costs_no_offer(self):
        env = self.env()
        self.diagnosed(env)
        self.have(env, "tdd")
        named = env.repo / ("a-team-folder-with-a-long-name-" * 6)
        shutil.copytree(env.repo / ".mifal", named)
        self.offered_at_diagnose(self.ok(env, "--record", str(named / "flow.md")))

    def test_each_step_prints_the_offers_of_its_row(self):
        rows, seen = self.rows(), set()
        for name, (start, _, stages) in WALKS.items():
            env = self.env()
            env.write("docs/agents/issue-tracker.md", "# Issue tracker: Local Markdown\n")
            env.commit("tracker")
            self.ok(env, *start(env))
            for stage in stages:
                record = flow_record.Record(flow_record.Context(validate_contracts, "flow", None, env.repo), env.record,
                                            env.text())
                row, before = record.current()[1], self.ok(env)
                for body in (*stage.have, *stage.read):
                    self.ok(env, "load", body, "--have")
                if row:
                    branch = record.branch() if record.route() == "build" else record.value("Mode") or None
                    seen.add((record.route(), branch, stage.step))
                    # Design is offered only where the record says a screen changes.
                    wanted = {(c, s) for c, s in row.offers
                              if record.applies("UX") or (s != "frontend-design" and "direction round" not in c)}
                    for when, view in (("unread", before), ("read", self.ok(env))):
                        with self.subTest(walk=name, step=stage.step, when=when):
                            self.assertEqual(wanted, self.printed(view), view)
                if stage.good:
                    self.ok(env, *stage.good(env))
        lacking = {key for key, offers in rows.items() if offers} - seen
        self.assertEqual({key for key in lacking if key[2] != "scope" and key[2] != "grilling"}, set())


if __name__ == "__main__":
    unittest.main()
