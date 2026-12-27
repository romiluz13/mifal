"""The human's request goes with a build: saved at its start or its branch, before the griller and the last reviewer,
and in the report."""
import json
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import test_flow_routes as routes
from flow_env import READ_ENTRY
from flow_routes import digest
from flow_ticket_env import WORK, Tickets, Workers, findings_text, typed
from test_flow_claims import START
from paths import SCRIPTS
from test_flow_close import BODIES, Closing, subprocess_gate

sys.path.insert(0, str(SCRIPTS))
import flow_proof  # noqa: E402
import flow_record  # noqa: E402
import flow_request  # noqa: E402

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

    def test_the_report_says_when_the_request_came_after_the_grillers_brief(self):
        for late in (True, False):
            with self.subTest(late=late):
                env = self.grilled()
                griller = ("--role", "griller", "--plan", str(env.plan()), *WORK)
                request = ("--request", str(env.out / "message.md"))
                self.ok(env.flow("brief", "1", *griller))
                if not late:
                    self.ok(env.flow("brief", "1.2", *griller, *request))
                self.ok(env.flow("done", "grilling", "--plan", str(env.plan())))
                self.ok(env.flow("branch", "no", "--reason", "one function", *request * late))
                self.ok(env.flow("done", "implement", *env.implemented()))
                self.ok(env.flow("done", "review", "--findings", self.findings(env, source="message.md")))
                line = "The request was saved after griller's brief 1 was written, so that griller had the plan alone"
                self.assertEqual(f"\n{line}\n" in self.ok(self.finish(env)), late)

    def test_a_griller_that_never_answered_does_not_stand_for_the_accepted_one_that_had_the_plan_alone(self):
        env = self.grilled()
        plan = env.plan()
        griller = ("--role", "griller", "--plan", str(plan), *WORK)
        self.ok(env.flow("brief", "1", *griller))
        path = Workers(env).fill(1, {})
        path.write_text(path.read_text().replace("<the plan you grilled>", str(plan))
                        .replace("<what design-digest prints>", env.design_digest(plan).replace("sha256:", ""))
                        .replace("<empty, when no question is left>", "empty"))
        self.ok(env.flow("accept", "1"))
        self.ok(env.flow("brief", "1.2", *griller, "--request", str(env.out / "message.md")))
        self.ok(env.flow("done", "grilling", "--plan", str(plan)))
        self.ok(env.flow("branch", "no", "--reason", "one function"))
        self.ok(env.flow("done", "implement", *env.implemented()))
        self.ok(env.flow("done", "review", "--findings", self.findings(env, source="message.md")))
        self.assertIn("\nThe request was saved after griller's brief 1 was written, ", self.ok(self.finish(env)))


class Private(Closing):
    def test_flows_copies_of_your_message_and_of_findings_are_private(self):
        env = self.built()
        message = env.out / "private.md"
        message.write_text(MESSAGE)
        message.chmod(0o600)
        other = self.env()
        self.ok(other.flow(*START, "--request", str(message), "--read", "engineering-workflow,ask-matt," + BODIES))
        self.ok(env.flow("findings", self.findings(env)))
        copies = [*(other.repo / ".mifal" / "request").iterdir(), *(env.repo / ".mifal").glob("review-*.md")]
        self.assertEqual(len(copies), 2, copies)
        for copy in copies:
            self.assertEqual(oct(copy.stat().st_mode & 0o777), oct(0o600), copy)


class KeptAgain(Closing):
    """0.7.0 left its copies readable by every account, and a copy of the same bytes is used again."""

    def left_open(self, path, source):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Path(source).read_bytes())
        path.chmod(0o644)
        return path

    def closed(self, path):
        self.assertEqual(oct(path.stat().st_mode & 0o777), oct(0o600), path)

    def test_the_copy_of_findings(self):
        env = self.built()
        findings = self.findings(env)
        old = self.left_open(env.repo / ".mifal" / "review-1.md", findings)
        self.ok(env.flow("findings", findings))
        self.closed(old)

    def test_the_copies_of_your_message_of_a_file_and_of_a_return(self):
        env = self.env()
        folder = env.out / "record"
        source = env.out / "source.md"
        source.write_text(MESSAGE)
        record = SimpleNamespace(path=folder / "flow.md")
        brief = folder / "tasks" / "7.md"
        for name, old, keep in (
                ("request", folder / "request" / "source.md", lambda path: flow_request.keep((source, path))),
                ("step file", folder / "plan-1.md", lambda _: flow_record.keep(record, source, "plan")),
                ("return", folder / "tasks" / "7" / "source.md", lambda _: flow_proof.keep(record, brief, source))):
            with self.subTest(name):
                self.left_open(old, source)
                keep(old)
                self.closed(old)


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


class Griller(unittest.TestCase):
    def test_a_grillers_brief_without_a_request_says_so_and_the_printed_command_adds_it(self):
        build = Tickets(self, upto="files", team=True)
        build.ok("start", "build", "--goal", "three functions", "--done", "all: run every test", *READ_ENTRY)
        message = build.env.write("../out/message.md", MESSAGE)
        plan = build.env.plan()
        said = build.ok("brief", "1", "--role", "griller", "--plan", str(plan), *WORK)
        self.assertIn("No request is saved, so this griller gets the plan alone.", said)
        self.assertNotIn("The human's request", build.brief_path("1").read_text())
        command = re.search(r"(?m)To add it: (.*--request FILE)$", said).group(1)
        words = typed(command.replace("FILE", str(message)))
        said = build.ok(*[w for w in words if w not in build.named])
        self.assertNotIn("the plan alone", said)
        self.assertIn(f"The human's request: {build.record.parent}/request/message.md.", build.brief_path("1.2").read_text())
        self.assertEqual((build.record.parent / "request" / "message.md").read_text(), MESSAGE)
        build.refused("--request is the griller's", "brief", "9", "--role", "implementer", *WORK, "--request", str(message))
        before = sorted(build.record.parent.rglob("*"))
        build.refused("gone.md is no file or folder", "brief", "9", "--role", "griller", "--plan", str(plan),
                      *WORK, "--request", "gone.md")
        self.assertEqual(sorted(build.record.parent.rglob("*")), before)

    def test_a_plan_has_a_griller_too_and_one_told_there_is_no_request_is_not_asked(self):
        walk, env = OtherRoutes.walk(self, routes.Documents, lambda start, walk, env, route, *extra: start(env, route))
        walk.start(env, "plan")
        plan = str(env.plan())
        self.assertIn("the plan alone", walk.ok(env, "brief", "1", "--role", "griller", "--plan", plan, *WORK))
        walk.ok(env, "brief", "2", "--role", "griller", "--plan", plan, *WORK, "--request", str(env.out / "message.md"))
        self.assertIn("The human's request: ", (env.repo / ".mifal" / "tasks" / "2.md").read_text())
        walk, env = OtherRoutes.walk(self, routes.Documents, lambda start, walk, env, route, *extra: start(env, route))
        walk.start(env, "plan")
        said = walk.ok(env, "brief", "1", "--role", "griller", "--plan", str(env.plan()), *WORK, "--request", "none: a call")
        self.assertNotIn("the plan alone", said)

    def test_two_builds_in_one_folder_keep_their_own_messages(self):
        build = Tickets(self, upto="files", team=True)
        start = ("start", "build", "--goal", "three functions", "--done", "all: run every test", *READ_ENTRY)
        message = build.env.write("../out/message.md", MESSAGE)
        build.ok(*start, "--request", str(message))
        first = build.events("request")[0]["files"][0]
        message.write_text("Another build, about the login page.\n")
        build.named = ["--record", ".team/second.md"]
        build.ok(*start, "--request", str(message))
        second = json.loads(re.search(r'(?m)^- (\{.*"event": "request".*)$', (build.env.repo / ".team" / "second.md").read_text())
                            .group(1))["files"][0]
        self.assertEqual((build.record.parent / first["path"]).read_text(), MESSAGE)
        self.assertEqual((build.record.parent / second["path"]).read_text(), "Another build, about the login page.\n")
        self.assertIn("message-2.md", second["path"])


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
        line = re.search(r"line is `(Spec: [^`]+)`", reviewer).group(1)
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
        blocked = (("the human's API key", True), ("the user model, human-readable", False), ("human", True),
                   ("Human: the domain's records", True), ("01, and a human who signs it", True),
                   ("the human-made list", False), ("waiting for human input", True))
        build = Tickets(self, count=len(blocked), after=tuple(enumerate((line for line, _ in blocked), 1)))
        for n, (_, wanted) in enumerate(blocked, 1):
            name, number = f"0{n}", str(n)
            said = build.ok("brief", number, "--role", "implementer", "--ticket", name, *WORK)
            for text in (said, build.brief_path(number).read_text()):
                self.assertEqual("one `wizard`" in text, wanted, text)

    def test_the_last_review_sees_every_ticket_merged_and_a_later_ticket_owes_the_request_again(self):
        build = self.asked(2)
        build.ticket(11, 1)
        early = build.git("rev-parse", "HEAD")
        build.ticket(12, 2, merge=False)
        said = "This is the last review"
        build.ok("brief", "20", "--role", "reviewer", *WORK)
        self.assertNotIn(said, build.brief_path(20).read_text())
        build.merge(12)
        build.ok("brief", "21", "--role", "reviewer", *WORK)
        self.assertIn(said, build.brief_path(21).read_text())
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review")
        line = re.search(r"'Spec: ([^']+)'", build.ok()).group(1)
        path = build.whole_review()
        path.write_text(findings_text(early, reviewer="another agent", source=line))
        build.ok("findings", str(path))
        whole = build.git("rev-parse", "HEAD")
        path.write_text(findings_text(whole, reviewer="another agent", source="the diff since"))
        build.refused("the review does not say it read message.md of the human's request", "findings", str(path))
        path.write_text(findings_text(whole, reviewer="another agent", source=line))
        build.ok("findings", str(path))
        build.env.write("t1.py", "def t1():\n    return 1  # one\n")
        build.env.commit("a remark")
        path.write_text(findings_text(build.git("rev-parse", "HEAD"), reviewer="another agent", source="the diff since"))
        build.ok("findings", str(path))

    def asked(self, count):
        """A build of `count` tickets at implement, with the human's message saved at its branch."""
        return self.opened(Tickets(self, count=count, upto="files"))

    def opened(self, build):
        build.ok("start", "build", "--goal", "functions", "--done", "all: run every test", *READ_ENTRY)
        build.ok("done", "grilling", "--plan", str(build.env.plan()))
        build.ok("branch", "yes", "--spec", str(build.spec), "--tickets", str(build.index), "--builder", "implement",
                 "--request", str(build.env.write("../out/message.md", MESSAGE)))
        build.have("to-spec")
        build.ok("done", "to-spec")
        build.have("to-tickets")
        build.ok(*build.closes_tickets())
        build.commit_index()
        build.have("implement", "tdd")
        return build

    def test_a_title_that_speaks_of_the_human_is_no_wait_for_them(self):
        build = Tickets(self, count=2, upto="files", after=((2, "01: Ask the human for a key"),))
        first = build.files[0]
        first.write_text(re.sub("(?m)^# .*", "# 01: Ask the human for a key", first.read_text()))
        build.env.commit("a title")
        self.opened(build)
        self.assertNotIn("one `wizard`", build.brief(2, "02").read_text())


if __name__ == "__main__":
    unittest.main()
