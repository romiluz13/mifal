"""The human's request goes with a build: saved at its start or its branch, before the griller and the last reviewer,
and in the report."""
import json
import re
import unittest

import test_flow_routes as routes
from flow_env import READ_ENTRY
from flow_routes import digest
from flow_ticket_env import WORK, Tickets, typed
from test_flow_claims import START
from test_flow_close import BODIES, Closing, subprocess_gate

MESSAGE = "Make three functions.\nThe launch counts as a success at 100 calls a day.\n"


class Saved(Closing):
    def grilled(self, *flags):
        """A build at its branch, with what the human wrote and the files they gave beside the repository."""
        env = self.env()
        (env.out / "message.md").write_text(MESSAGE)
        (env.out / "research" / "deep").mkdir(parents=True)
        (env.out / "research" / "a.md").write_text("one\n")
        (env.out / "research" / "deep" / "b.md").write_text("two\n")
        self.ok(env.flow(*START, *(f.format(out=env.out) for f in flags), "--read", "engineering-workflow,ask-matt," + BODIES))
        return env

    def at_branch(self, *flags):
        env = self.grilled(*flags)
        self.ok(env.flow("done", "grilling", "--plan", str(env.plan())))
        return env

    YES = ("branch", "yes", "--spec", "spec.md", "--tickets", "t.md", "--builder", "implement")

    def test_a_build_that_goes_to_a_spec_needs_the_request_or_why_there_is_none(self):
        env = self.at_branch()
        self.assertIn("branch yes --spec FILE --tickets FILE --builder implement --request FILE", self.ok(env.flow()))
        for flags, says in (((), "no request is saved"), (("--request", "none: WHY"), "WHY stands for your reason"),
                            (("--request", "none:"), "WHY stands for your reason"),
                            (("--request", "missing.md"), "missing.md is not a file with the human's message"),
                            (("--request", str(env.out / "research")), "is not a file with the human's message"),
                            (("--request", str(env.out / "message.md"), "--request", "none: gone"), "cannot go with a file")):
            with self.subTest(flags=flags):
                before = env.text()
                refused = env.flow(*self.YES, *flags)
                self.assertEqual(refused.returncode, 1, refused.stdout)
                self.assertIn(says, refused.stderr)
                self.assertIn("--request FILE", refused.stderr)
                self.assertEqual(before, env.text())
                self.assertFalse((env.repo / ".mifal" / "request").exists())
        self.ok(env.flow(*self.YES, "--request", "none: said in a call nobody wrote down"))

    def test_a_request_given_at_start_is_not_asked_for_again(self):
        env = self.at_branch("--request", "{out}/message.md")
        self.assertNotIn("--request", self.ok(env.flow()))
        self.ok(env.flow(*self.YES))

    def test_a_record_opened_before_this_rule_is_not_asked_for_a_request(self):
        env = self.at_branch()
        env.edit('"request": null, ', "")
        self.assertNotIn("--request", self.ok(env.flow()))
        self.ok(env.flow(*self.YES))

    def test_the_message_is_copied_and_the_humans_own_files_stay_where_they_are(self):
        env = self.grilled("--request", "{out}/message.md", "--request", "{out}/research")
        self.assertEqual((env.repo / ".mifal" / "request" / "message.md").read_text(), MESSAGE)
        self.assertEqual([p.name for p in (env.repo / ".mifal" / "request").iterdir()], ["message.md"])
        (env.out / "message.md").unlink()
        self.ok(env.flow())

    def test_a_refused_start_leaves_no_copy(self):
        env = self.env()
        refused = env.flow(*START, "--request", "request.md", "--ux", "yes", *READ_ENTRY)
        self.assertEqual(refused.returncode, 1)
        self.assertFalse((env.repo / ".mifal").exists())

    def report(self, env):
        self.ok(env.flow("branch", "no", "--reason", "one function"))
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.ok(env.flow("done", "review", "--findings", self.findings(
            env, source=f"{env.repo}/.mifal/request/message.md, {env.out}/research")))
        return self.ok(self.finish(env))

    def test_a_small_build_may_give_it_and_its_report_says_what_was_saved(self):
        env = self.at_branch("--request", "{out}/message.md", "--request", "{out}/research")
        report = self.report(env)
        self.assertRegex(report, r"(?m)^Request, as the agent saved it: \S+/message\.md \(2 lines\), \S+/research \(2 files\)$")
        self.assertNotIn("changed since", report)
        gate = subprocess_gate(env, self.done_record(env))
        self.assertEqual(gate.returncode, 0, gate.stderr)

    def test_a_finding_that_names_a_file_by_its_full_path_holds_after_the_close_and_after_a_rename(self):
        env = self.at_branch("--request", "{out}/message.md")
        self.ok(env.flow("branch", "no", "--reason", "one function"))
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.ok(env.flow("findings", self.findings(
            env, f"- F1 | {env.repo}/calc.py:2 | {env.repo}/.mifal/green.json | wrong",
            source=f"{env.repo}/.mifal/request/message.md")))
        self.ok(env.flow("rule", "F1", "later", "next"))
        self.ok(env.flow("done", "review"))
        env.repo = env.repo.rename(env.repo.with_name("renamed"))
        self.ok(env.flow())
        self.ok(self.finish(env))
        gate = subprocess_gate(env, self.done_record(env))
        self.assertEqual(gate.returncode, 0, gate.stderr)
        record = self.done_record(env)
        record.write_text(record.read_text().replace("| wrong", "| fine").replace('"wrong"', '"fine"'))
        self.assertIn("the log does not say what the findings file says", subprocess_gate(env, record).stderr)

    def test_a_file_the_human_changes_meanwhile_is_reported_and_never_refused(self):
        env = self.at_branch("--request", "{out}/message.md", "--request", "{out}/research")
        (env.out / "research" / "deep" / "b.md").write_text("three\n")
        report = self.report(env)
        self.assertRegex(report, r"(?m)^A request file changed since the agent saved it: \S+/research$")

    def test_a_file_that_is_gone_is_reported_and_never_refused(self):
        env = self.at_branch("--request", "{out}/message.md", "--request", "{out}/research")
        for path in ("a.md", "deep/b.md"):
            (env.out / "research" / path).unlink()
        self.assertRegex(self.report(env), r"(?m)^A request file is gone or empty: \S+/research$")

    def test_the_review_names_every_request_file_once(self):
        env = self.at_branch("--request", "{out}/message.md", "--request", "{out}/research")
        self.ok(env.flow("branch", "no", "--reason", "one function"))
        self.ok(env.flow("done", "implement", *env.implemented()))
        view = self.ok(env.flow())
        line = re.search(r"'(Spec: [^']+)'", view).group(1)
        self.assertEqual(line, f"Spec: .mifal/request/message.md, {env.out}/research")
        for source, says in (("none: the talk", "the record holds a request"), ("the request", "message.md"),
                             (".mifal/request/message.md", "research")):
            with self.subTest(source=source):
                refused = env.flow("findings", self.findings(env, source=source))
                self.assertEqual(refused.returncode, 1, refused.stdout)
                self.assertIn(says, refused.stderr)
                self.assertIn(f"write '{line}'", refused.stderr)
        self.ok(env.flow("findings", self.findings(env, "- F1 | calc.py:2 | negatives | wrong", source=line[6:])))
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("F1")
        self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", "HEAD"))
        self.ok(env.flow("findings", self.findings(env, name="again.md", source="the diff since")))

    def test_a_review_taken_back_names_the_request_again_and_the_branch_does_not_ask_for_it_again(self):
        env = self.at_branch("--request", "{out}/message.md")
        self.ok(env.flow("branch", "no", "--reason", "one function"))
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.ok(env.flow("done", "review", "--findings", self.findings(env, source=".mifal/request/message.md")))
        self.ok(env.flow("back", "review", "--reason", "it read half of it"))
        refused = env.flow("findings", self.findings(env, name="again.md", source="the plan"))
        self.assertIn("the review does not say it read message.md of the human's request", refused.stderr)
        self.assertNotIn("--request", self.ok(env.flow("back", "branch", "--reason", "it is more than one session")))
        self.ok(env.flow(*self.YES))


class OtherRoutes(unittest.TestCase):
    """The other routes may be given a request; none is asked for."""

    def walk(self, base, start):
        class Asked(base):
            def start(self, env, route, *extra, **kw):
                (env.out / "message.md").write_text(MESSAGE)
                return start(super().start, self, env, route, *extra, "--request", str(env.out / "message.md"))

        walk = Asked()
        self.addCleanup(walk.doCleanups)
        return walk, walk.env()

    def test_a_document_is_held_to_the_request_a_build_was_started_with(self):
        def turned(start, walk, env, route, *extra):
            start(env, "build", *extra)
            return walk.ok(env, "route", route, "--reason", "nobody knows how plus works")

        walk, env = self.walk(routes.Documents, turned)
        result = walk.researched(env)
        line = "Spec: .mifal/request/message.md"
        self.assertIn(f"'{line}'", walk.ok(env))
        found = walk.findings(env, reviewed=digest(result))
        walk.no(env, f"write '{line}'", "done", "review", "--findings", found)
        with open(found, encoding="utf-8") as file:
            text = file.read()
        with open(found, "w", encoding="utf-8") as file:
            file.write(re.sub("(?m)^Spec: .*$", line, text))
        walk.ok(env, "done", "review", "--findings", found)
        walk.ok(env, "done", "verify", "--source", "https://example.invalid/reference")
        report = walk.ok(env, "done", "report", "--met", routes.WORDS)
        self.assertRegex(report, r"(?m)^Request, as the agent saved it: \S+/message\.md \(2 lines\)$")
        walk.finished(env, report)

    def test_the_last_reviewer_of_a_fix_gets_the_request(self):
        walk, env = self.walk(routes.Debug, lambda start, walk, *args: start(*args))
        walk.diagnosed(env)
        walk.have(env, "tdd")
        flags = walk.fixing(env)
        walk.have(env, "code-review")
        walk.ok(env, "brief", "7", "--role", "reviewer", *WORK)
        brief = (env.repo / ".mifal" / "tasks" / "7.md").read_text()
        self.assertIn(f"`Spec: {env.repo}/.mifal/request/message.md`", brief)
        self.assertIn("'Spec: .mifal/request/message.md'", walk.ok(env, "done", "diagnose", *flags))


class Walk(unittest.TestCase):
    def test_a_build_of_tickets_carries_the_request_from_start_to_report(self):
        build = Tickets(self, upto="files", team=True)
        out = build.env.out
        (out / "message.md").write_text(MESSAGE)
        (out / "notes.txt").write_text("the human's own notes\n")
        files = [str(build.record.parent / "request" / "message.md"), str(out / "notes.txt")]
        build.ok("start", "build", "--goal", "three functions", "--done", "all: run every test", *READ_ENTRY,
                 "--ddd", "applies: an operator nobody here has used", "--read", "ddd,ddd-scope",
                 "--request", str(out / "message.md"), "--request", str(out / "notes.txt"))
        build.plan = build.env.plan()

        build.ok("brief", "1", "--role", "griller", "--plan", str(build.plan), *WORK)
        griller = build.brief_path("1").read_text()
        for path in files:
            self.assertIn(path, griller)
        self.assertIn("Which of these asks is not in the plan, and who decided that?", griller)
        self.assertIn("success", griller)

        build.ok("done", "grilling", "--plan", str(build.plan))
        build.ok("branch", "yes", "--spec", str(build.spec), "--tickets", str(build.index), "--builder", "implement")
        self.assertRegex(build.ok(), r"Evidence: .*what only the human can set up")
        self.assertIn("ddd-ground (to read)", build.ok())
        build.have("to-spec", "ddd-ground")
        build.ok("done", "to-spec")
        build.have("to-tickets")
        build.ok(*build.closes_tickets())
        build.commit_index()
        build.have("implement", "tdd")
        build.ticket(11, 1)
        for path in files:
            self.assertNotIn(path, build.brief_path(11).read_text())
        build.ticket(12, 2)
        build.ok("brief", "20", "--role", "reviewer", *WORK)
        self.assertNotIn(files[0], build.brief_path(20).read_text(), "a review of a part cannot tell what is missing")
        build.ticket(13, 3)
        build.ok("done", "implement", "--check", build.integration_check())

        build.have("code-review", "ddd-verify")
        build.ok("brief", "30", "--role", "reviewer", *WORK)
        reviewer = build.brief_path(30).read_text()
        for path in files:
            self.assertIn(path, reviewer)
        line = re.search(r"`(Spec: [^`]+)`", reviewer).group(1)
        self.assertEqual(line, f"Spec: {build.spec}, {files[0]}, {files[1]}")
        self.assertIn("in the human's words", reviewer)

        ask = "The launch counts as a success at 100 calls a day"
        found = out / "whole.md"
        found.write_text(f"Reviewed: {build.git('rev-parse', 'HEAD')}\nReviewer: another agent\n{line}\n"
                         f"## Standards\nnone: the diff\n## Spec\n- F1 | missing | \"{ask}\" | nobody will know\n")
        build.ok("findings", str(found))
        build.refused("F1 has no ruling", "done", "review")
        build.ok("rule", "F1", "later", "the human moved it to the next build")
        build.ok("done", "review")
        (out / "notes.txt").write_text("changed by the human\n")
        build.have("retro", "writing-for-agents")
        retro = out / "retro.md"
        retro.write_text("## Sources\n- ticket 01, ticket 02, ticket 03\n## Findings\nnone: the session logs\n")
        report = build.ok("done", "retro", "--retro", str(retro), "--met", "all: " + build.integration_check())
        self.assertIn("Request, as the agent saved it: ", report)
        self.assertIn("message.md (2 lines)", report)
        self.assertIn("notes.txt (1 line)", report)
        self.assertRegex(report, r"A request file changed since the agent saved it: \S+notes\.txt")
        self.assertRegex(report, rf'F1 later, not fixed: missing \| "{ask}" \| nobody will know')
        self.assertEqual(build.validator("workflow", build.record, "--gate", "accept").returncode, 0)

    def test_a_build_that_says_there_is_no_request_says_so_in_its_report(self):
        build = Tickets(self, upto="done", count=1)
        self.assertEqual([e["none"] for e in build.events("request")], ["the ticket tests need none"])

    def test_a_ticket_blocked_by_the_human_prints_the_wizard_line_to_the_worker_and_the_lead(self):
        build = Tickets(self, count=3, after=((1, "the human's API key"), (2, "the user model, human-readable")))
        for name, number, wanted in (("01", "1", True), ("02", "2", False), ("03", "3", False)):
            said = build.ok("brief", number, "--role", "implementer", "--ticket", name, *WORK)
            for text in (said, build.brief_path(number).read_text()):
                self.assertEqual("one `wizard`" in text, wanted, text)


if __name__ == "__main__":
    unittest.main()
