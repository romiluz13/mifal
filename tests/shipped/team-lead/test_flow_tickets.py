"""A build of several tickets: the plan they come from, their briefs and returns, and what `done implement` asks."""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import unittest

from flow_ticket_env import WORK, Tickets, findings_text, typed


class TrackerTests(unittest.TestCase):
    def test_to_spec_and_to_tickets_wait_for_the_tracker_file(self):
        for upto, argv in (("to-spec", ["done", "to-spec"]), ("to-tickets", None)):
            with self.subTest(upto):
                build = Tickets(self, upto=upto)
                tracker = build.env.repo / "docs" / "agents" / "issue-tracker.md"
                kept = tracker.read_text()
                tracker.unlink()
                said = build.refused("docs/agents/issue-tracker.md", *(argv or build.closes_tickets()))
                self.assertIn("setup-matt-pocock-skills", said)
                if upto == "to-spec":
                    build.refused("docs/agents/issue-tracker.md", "load", "to-spec", "--have")
                view = build.ok()
                self.assertIn("docs/agents/issue-tracker.md", view)
                line = next(l for l in view.splitlines() if l.startswith("Next: "))
                self.assertTrue(line.endswith("load setup-matt-pocock-skills"), line)
                build.ok(*typed(line))
                self.assertNotIn("load setup-matt-pocock-skills", build.ok())
                tracker.write_text(kept)
                build.have(upto)
                build.ok(*(argv or build.closes_tickets()))


class PlanTests(unittest.TestCase):
    def test_the_index_pins_the_plan_the_spec_and_every_ticket(self):
        build = Tickets(self, upto="done")
        index = build.index.read_text()
        for line in ("- spec spec.md sha256:", "- ticket 01 issues/01-t1.md sha256:", "- ticket 03 issues/03-t3.md sha256:"):
            self.assertIn(line, index)
        self.assertRegex(index, r"(?m)^- plan \S+plan\.md sha256:[0-9a-f]{64}$")

    def test_a_ticked_box_a_status_and_a_comment_are_no_change_and_a_criterion_is(self):
        build = Tickets(self, upto="done")
        path = build.files[0]
        whole = path.read_text()
        path.write_text(whole.replace("- [ ]", "- [x]").replace("ready-for-agent", "resolved")
                        + "\n## Comments\n\nDone, see the return.\n")
        build.ok()
        self.assertEqual(build.validator("workflow", build.record, "--gate", "entry").returncode, 0)
        for old, new in (("returns its number", "returns a word"), ("returns 1.", "returns 7."),
                         ("**Blocked by:** None", "**Blocked by:** 02"), ("- [ ] it is tested\n", "")):
            with self.subTest(new=new or "a criterion dropped"):
                path.write_text(whole.replace(old, new))
                gate = build.validator("workflow", build.record, "--gate", "entry")
                self.assertIn("ticket 01 changed", gate.stderr)
        path.unlink()
        self.assertIn("ticket 01", build.validator("workflow", build.record, "--gate", "entry").stderr)

    def later(self, build):
        """A second record on the plan `build` accepted, up to its to-tickets step."""
        build.ok("stop", "--reason", "another day")
        build.env.commit("the plan as it is now")
        build.ok("start", "build", "--goal", "again", "--done", "all: run it", "--read", "engineering-workflow,ask-matt")
        build.ok("done", "grilling", "--plan", str(build.plan))
        build.ok("branch", "yes", "--spec", str(build.spec), "--tickets", str(build.index), "--builder", "implement",
                 "--request", "none: the plan is reused")
        build.have("to-spec")
        build.ok("done", "to-spec", *(["--published", "https://example.invalid/issues/100"] if build.published else []))
        build.have("to-tickets")

    def test_a_later_record_reuses_an_unchanged_accepted_plan(self):
        build = Tickets(self, upto="done")
        before = build.index.read_bytes()
        build.files[0].write_text(build.files[0].read_text().replace("- [ ]", "- [x]"))
        self.later(build)
        self.assertIn("done to-tickets", build.ok())
        out = build.ok("done", "to-tickets")
        self.assertIn("step: implement", out)
        self.assertEqual(before, build.index.read_bytes())

    def test_a_later_record_refuses_a_changed_accepted_plan(self):
        def ticket(build):
            build.files[1].write_text(build.files[1].read_text().replace("returns its number", "returns a word"))

        def spec(build):
            build.spec.write_text("# Spec\nFour functions.\n")

        def plan(build):
            build.plan = build.env.plan(design="Use the minus operator.")

        for change, says in ((ticket, "ticket 02 changed"), (spec, "the spec changed"), (plan, "the plan changed")):
            with self.subTest(says):
                build = Tickets(self, upto="done")
                change(build)
                self.later(build)
                build.refused(says, "done", "to-tickets")
                build.ok(*build.closes_tickets())

    def test_two_tickets_need_two_names(self):
        build = Tickets(self, upto="to-tickets")
        other = build.env.write("other/01-t1.md", "# another\n")
        build.refused("two tickets are named", *build.closes_tickets(), "--ticket", str(other))
        twin = build.env.write("other/01-more.md", "# another\n")
        build.ok(*build.closes_tickets(), "--ticket", str(twin))
        self.assertIn("- ticket 01-more ", build.index.read_text())


class PublishedTests(unittest.TestCase):
    """With a tracker that is not local files, the spec and each ticket close with where they were published."""

    def test_an_online_tracker_needs_the_address_of_the_spec(self):
        build = Tickets(self, upto="to-spec", tracker="GitHub")
        build.have("to-spec")
        self.assertIn("--published", build.ok())
        build.refused("where the spec was published", "done", "to-spec")
        build.refused("where the spec was published", "done", "to-spec", "--published", "URL")
        build.ok("done", "to-spec", "--published", "https://example.invalid/issues/100")
        self.assertEqual(build.events("evidence")[-1]["published"], ["https://example.invalid/issues/100"])

    def test_an_online_tracker_needs_one_address_per_ticket(self):
        build = Tickets(self, upto="to-tickets", tracker="GitHub")
        whole = build.closes_tickets()
        self.assertIn("--published", build.ok())
        build.refused("one --published for each --ticket", *whole[:-2])
        build.refused("one --published for each --ticket", *whole[:-1], whole[-3])
        build.ok(*whole)
        self.assertRegex(build.index.read_text(), r"(?m)^- ticket 02 \S+ sha256:[0-9a-f]{64} at https://example.invalid/issues/2$")
        build.env.commit("index")
        build.have("implement", "tdd")
        self.assertIn("https://example.invalid/issues/2", build.brief(8, "02").read_text())
        late = str(build.ticket_file(4))
        said = ["--reason", "found late", "--source", "return 8"]
        build.refused("where ticket 04 was published", "ticket", late, *said)
        build.ok("ticket", late, *said, "--published", "https://example.invalid/issues/4")
        build.files[0].write_text(build.files[0].read_text().replace("returns its number", "returns a word"))
        build.ok("ticket", str(build.files[0]), *said)
        self.assertEqual(build.events("ticket")[-1]["published"], "https://example.invalid/issues/1")

    def test_a_reused_plan_keeps_its_addresses(self):
        build = Tickets(self, upto="done", tracker="GitHub")
        PlanTests.later(self, build)
        build.ok("done", "to-tickets")
        self.assertEqual([t["published"] for t in build.events("evidence")[-1]["tickets"]], build.published)

    def test_local_files_need_no_address(self):
        build = Tickets(self, upto="done")
        self.assertNotIn(" at http", build.index.read_text())


class SeamsTests(unittest.TestCase):
    """An implement brief says which seams are settled, and that any other is confirmed first."""

    def line(self, path):
        return next(l for l in path.read_text().splitlines() if l.startswith("Seams: "))

    def test_the_line_comes_from_the_lead_the_plan_or_the_spec(self):
        build = Tickets(self)
        self.assertRegex(self.line(build.brief(7, "01")), "none settled.*confirm.*before the first test")
        self.assertIn("Seams: the t1 module. ", self.line(build.brief(8, "02", "--seams", "the t1 module")))
        build = Tickets(self, upto="to-spec")
        build.spec.write_text("# Spec\n\n## Testing Decisions\n\nTest each function through its module.\n")
        build.have("to-spec")
        build.ok("done", "to-spec")
        build.have("to-tickets")
        build.ok(*build.closes_tickets())
        build.have("implement", "tdd")
        self.assertIn(f"Testing Decisions of {build.spec}", self.line(build.brief(7, "01")))

    def test_a_seams_line_in_the_accepted_plan_reaches_the_brief(self):
        build = Tickets(self, plan="Use the plus operator.\nSeams: the command line, on a real folder")
        self.assertIn("Seams: the command line, on a real folder", self.line(build.brief(7, "01")))

    def test_only_an_implement_brief_has_the_line(self):
        build = Tickets(self)
        build.ok("brief", "9", "--role", "researcher", *WORK)
        self.assertNotIn("Seams: ", build.brief_path(9).read_text())
        build.refused("--seams is the implementer's", "brief", "10", "--role", "researcher", *WORK, "--seams", "x")


class LaterTicketTests(unittest.TestCase):
    """A ticket added or changed after building began."""

    def setUp(self):
        self.build = Tickets(self, count=2)
        self.running = self.build.brief(7, "01")

    def still_valid(self):
        self.assertEqual(self.build.validator("workflow", self.build.record, "--gate", "entry").returncode, 0)
        self.assertEqual(self.build.validator("brief", self.running, "--matt").returncode, 0)

    def test_an_added_ticket_is_recorded_and_running_briefs_stay_valid(self):
        build = self.build
        pinned = build.index.read_bytes()
        path = build.ticket_file(3)
        said = ["--reason", "found while testing", "--source", "return 7"]
        out = build.ok("ticket", str(path), *said)
        self.assertIn("03", out)
        event = build.events("ticket")[0]
        self.assertEqual((event["ticket"], event["reason"], event["source"], event["how"]),
                         ("03", "found while testing", "return 7", "added"))
        self.assertEqual(pinned, build.index.read_bytes())
        self.still_valid()
        build.fill(7, build.build(7, 1))
        self.assertEqual(build.validator("receipt", self.running, "--matt").returncode, 0)
        self.assertIn("nothing to record", build.refused("ticket 03", "ticket", str(path), *said))

    def test_a_changed_ticket_is_recorded_and_running_briefs_stay_valid(self):
        build = self.build
        for path in build.files:
            path.write_text(path.read_text().replace("returns its number", "returns a word"))
        said = build.refused("ticket 02 changed", "brief", "8", "--role", "researcher", "--goal", "g", "--done", "a: b",
                             "--stop", "s")
        for line in said.splitlines():
            command = typed(line)
            self.assertEqual(command[0], "ticket")
            build.refused("stand for", *command)
            build.ok(*[{"WHY": "the wording was wrong", "WHERE": "the human, in chat"}.get(w, w) for w in command])
        self.assertEqual([e["how"] for e in build.events("ticket")], ["changed", "changed"])
        self.still_valid()

    def test_a_later_ticket_needs_a_file_a_reason_and_the_implement_step(self):
        build = self.build
        path = str(build.ticket_file(3))
        build.refused("needs --reason", "ticket", path)
        build.refused("needs --reason", "ticket", path, "--reason", "x")
        build.refused("is not a non-empty file", "ticket", "none.md", "--reason", "x", "--source", "y")
        early = Tickets(self, upto="to-tickets")
        early.refused("current step is to-tickets", "ticket", path, "--reason", "x", "--source", "y")


F1 = "- F1 | t1.py:1 | a caller with an argument | it fails"
F2 = "- F2 | t1.py:2 | nothing | the name is short"


class AcceptTests(unittest.TestCase):
    """A ticket's return is tied to implement: runs, a commit and, with `implement`, a review of its own."""

    def briefed(self, builder="implement"):
        build = Tickets(self, builder)
        build.brief(7, "01")
        repo = build.worktree(7)
        return build, repo, build.build(7, 1, repo)

    def test_the_brief_names_the_ticket_its_start_and_the_proof_it_owes(self):
        build = Tickets(self)
        head = build.git("rev-parse", "HEAD")
        text = build.brief(7, "01").read_text()
        for words in (str(build.files[0]), str(build.spec), f"Start: {head}", "- Red run: <", "- Green run: <",
                      "- Check run: <", "- Findings: <", "tasks/7/NAME.json", "Ruling: F1 | "):
            self.assertIn(words, text)
        self.assertEqual(build.validator("brief", build.brief_path(7), "--matt").returncode, 0)
        build.refused("no ticket '09'", "brief", "8", "--role", "implementer", *WORK, "--ticket", "09")
        build.refused("only an implementer", "brief", "8", "--role", "researcher", *WORK, "--ticket", "01")
        spec = Tickets(self, "implement-spec")
        text = spec.brief(7, "01").read_text()
        self.assertNotIn("- Findings: <", text)
        self.assertNotIn("code-review", text)
        self.assertIn("merge the integration branch", text)

    def test_a_finished_ticket_is_accepted_and_counted(self):
        build, repo, proof = self.briefed()
        proof["Findings"] = build.findings(7, repo)
        build.fill(7, proof)
        self.assertEqual(build.validator("receipt", build.brief_path(7), "--matt").returncode, 0)
        out = build.ok("accept", "7")
        self.assertIn("1 of 3 tickets", out)
        event = build.events("accept")[0]
        self.assertEqual((event["id"], event["ticket"], event["commit"]),
                         ("7", "01", build.git("rev-parse", "HEAD", repo=repo)))
        self.assertEqual(sorted(event["changed"]), ["t1.py", "test_t1.py"])

    def test_with_implement_a_ticket_with_no_review_of_its_own_is_refused(self):
        build, repo, proof = self.briefed()
        for said in (None, "I cannot start sub-agents"):
            with self.subTest(said=said):
                build.fill(7, {**proof, **({"Findings": said} if said else {})})
                refused = build.refused("ticket 01 has no review of its own", "accept", "7")
                self.assertIn("--role reviewer", refused)
                self.assertIn("accept 7 --findings FILE", refused)
        sent = build.findings(7, repo, name="from-the-lead.md")
        build.ok("accept", "7", "--findings", str(sent))

    def test_with_implement_spec_no_ticket_owes_a_review(self):
        build, repo, proof = self.briefed("implement-spec")
        build.fill(7, proof)
        build.ok("accept", "7")

    def test_each_finding_is_ruled_and_nothing_after_the_review_is_unseen(self):
        build, repo, proof = self.briefed()
        reviewed = build.git("rev-parse", "HEAD", repo=repo)
        (repo / "t1.py").write_text("def t1(*args):\n    return 1\n")
        build.git("commit", "-qam", "fix F1", repo=repo)
        fix = build.git("rev-parse", "HEAD", repo=repo)
        proof["Check run"] = build.check(7, repo, "check-2")

        def judged(*lines, says=None, **file):
            build.fill(7, {**proof, "Findings": build.findings(7, repo, *lines, **{"commit": reviewed, **file})})
            return build.refused(says, "accept", "7") if says else build.ok("accept", "7")

        upheld, later = f"Ruling: F1 | upheld | it fails | {fix}", "Ruling: F2 | later | a rename is its own ticket"
        judged(F1, F2, upheld, says="F2 has no ruling")
        judged(F1, "Ruling: F1 | upheld | it fails", says="names no fix commit")
        judged(F1, f"Ruling: F1 | upheld | it fails | {reviewed}", says="no commit made after the reviewed one")
        judged(F1, "Ruling: F1 | maybe | it fails", says="the verdict is")
        judged(F1, "Ruling: F1 | rejected | it is by design", says="came after the review")
        judged(F1, upheld, "also bad", says="unjudged line")
        judged(F1, upheld, spec=["also bad"], says="'## Spec' holds the unjudged line")
        judged(F1, upheld, source="", says="no 'Spec:' line")
        judged(F1, upheld, source="none: nobody wrote one", says="the ticket is the spec")
        judged(F1, upheld, reviewer="self", says="fresh agents")
        judged(F1, upheld, reviewer="implementer-7", says="fresh agents")
        judged(F1, upheld, commit="0" * 40, says="reviewed")
        judged(F1, upheld, later, spec=[F2])
        accepted = build.events("accept")[0]
        self.assertEqual([r["verdict"] for r in accepted["rulings"]], ["upheld", "later"])
        self.assertEqual([(f["id"], f["axis"]) for f in accepted["reviews"][0]["findings"]],
                         [("F1", "Standards"), ("F2", "Spec")])

    def test_a_findings_file_with_no_axis_is_no_review(self):
        build, repo, proof = self.briefed()
        path = build.findings(7, repo, F1, "Ruling: F1 | later | its own ticket")
        path.write_text("".join(line for line in path.read_text().splitlines(True) if line[:3] != "## " and line[:5] != "none:"))
        build.fill(7, {**proof, "Findings": path})
        self.assertIn("under neither '## Standards' nor '## Spec'", build.refused("findings.md", "accept", "7"))

    def test_a_second_look_is_a_second_findings_line(self):
        build, repo, proof = self.briefed()
        first = build.findings(7, repo)
        (repo / "t1.py").write_text("def t1(*args):\n    return 1\n")
        build.git("commit", "-qam", "more", repo=repo)
        proof["Check run"] = build.check(7, repo, "check-2")
        build.fill(7, {**proof, "Findings": first})
        build.refused("came after the review", "accept", "7")
        second = build.findings(7, repo, name="findings-2.md")
        path = build.fill(7, {**proof, "Findings": first})
        path.write_text(path.read_text() + f"- Findings: {second}\n")
        build.ok("accept", "7")

    def test_the_runs_are_the_tickets_own(self):
        build, repo, proof = self.briefed("implement-spec")

        def judged(says, **changed):
            lines = {k: v for k, v in {**proof, **{k.replace("_", " "): v for k, v in changed.items()}}.items() if v}
            build.fill(7, lines)
            build.refused(says, "accept", "7")

        judged("names no Check run", Check_run=None)
        judged("names no Red run", Red_run=None)
        judged("not a complete run record", Check_run="nowhere.json")
        judged("it must fail", Red_run=build.check(7, repo, "passing"))
        judged("cannot go with", No_behaviour="docs")
        (repo / "loose.py").write_text("x = 1\n")
        judged("in no commit", Check_run=build.check(7, repo, "check-2"))
        (repo / "loose.py").unlink()
        build.fill(7, proof)
        build.ok("accept", "7")
        build.merge(7)
        build.brief(8, "02")
        build.fill(8, proof)
        build.refused("already served return 7", "accept", "8")

    def test_a_ticket_with_no_commit_of_its_own_is_refused(self):
        build, repo, proof = self.briefed("implement-spec")
        build.fill(7, proof)
        build.ok("accept", "7")
        build.brief(8, "02")
        other = build.worktree(8)
        build.git("merge", "-q", "--no-ff", "--no-edit", "task-7", repo=other)
        build.fill(8, {"No behaviour": "docs only", "Check run": build.check(8, other)})
        build.refused("nothing is committed for ticket 02", "accept", "8")
        (other / "notes.md").write_text("t2\n")
        build.git("add", "-A", repo=other)
        build.git("commit", "-qm", "docs", repo=other)
        build.fill(8, {"No behaviour": "docs only", "Check run": build.check(8, other, "check-2")})
        build.ok("accept", "8")
        self.assertEqual(sorted(build.events("accept")[1]["changed"]), ["notes.md"])

    def test_evidence_in_a_worktree_outlives_it(self):
        build, repo, proof = self.briefed()
        away = repo.parent / "away"
        away.mkdir()
        proof["Findings"] = build.findings(7, repo)
        for name, path in proof.items():
            shutil.copy(path, away / path.name)
            proof[name] = away / path.name
        build.fill(7, proof)
        build.ok("accept", "7")
        shutil.rmtree(away)
        build.merge(7)
        build.git("worktree", "remove", "--force", str(repo))
        self.assertIn("01 accepted (7)", build.ok())

    def test_a_ticket_built_in_a_clone_is_fetched_before_it_is_accepted(self):
        build = Tickets(self, "implement-spec")
        build.brief(7, "01")
        clone = build.env.tmp / "clone"
        build.git("clone", "-q", str(build.env.repo), str(clone))
        for key, value in (("user.name", "t"), ("user.email", "t@example.invalid")):
            build.git("config", key, value, repo=clone)
        build.work(7, 1, repo=clone)
        said = build.refused("does not hold the ticket's commit", "accept", "7")
        fetch = said.split(" | fix: ")[1].split(", then ")[0]
        self.assertTrue(fetch.startswith("git fetch "), fetch)
        build.git(*fetch.split()[1:])
        build.ok("accept", "7")

    def test_a_correction_after_the_return_takes_its_place(self):
        build = Tickets(self)
        repo, _ = build.ticket(7, 1)
        self.assertIn("01 accepted (7)", build.ok())
        text = build.brief("7.2").read_text()
        self.assertIn(str(build.files[0]), text)
        self.assertIn("01 briefed (7.2, since ", build.ok())
        proof = build.build("7.2", 1, build.worktree("7.2"), value=11)
        repo = build.env.tmp / "wt-7.2"
        build.fill("7.2", {**proof, "Findings": build.findings("7.2", repo)})
        build.ok("accept", "7.2")
        self.assertIn("01 accepted (7.2)", build.ok())
        build.refused("7.2 corrected it", "accept", "7")

    def test_a_changed_ticket_stays_open_until_its_change_is_built_or_said_to_be_covered(self):
        build = Tickets(self)
        build.brief(7, "01")
        build.work(7, 1)
        build.files[0].write_text(build.files[0].read_text().replace("returns its number", "returns a number"))
        build.ok("ticket", str(build.files[0]), "--reason", "wording", "--source", "chat")
        out = build.ok("accept", "7")
        self.assertIn("ticket 01 changed after this brief was written", out)
        self.assertIn("01 changed since 7", build.ok())
        build.refused("needs one line", "accept", "7", "--still", "WHY")
        build.ok("accept", "7", "--still", "only the wording changed")
        self.assertIn("01 accepted (7)", build.ok())

    def test_returns_accepted_at_the_same_moment_are_all_recorded(self):
        build = Tickets(self, "implement-spec")
        for number in (7, 8, 9):
            build.brief(number, f"{number - 6:02d}")
        for number in (7, 8, 9):
            build.work(number, number - 6)
        script = str(build.env.scripts / "flow.py")
        running = [subprocess.Popen([sys.executable, "-B", script, "accept", str(n)], cwd=build.env.repo,
                                    env=build.env.environment, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                   for n in (7, 8, 9)]
        for process in running:
            for line in process.communicate()[1].decode().splitlines():
                self.assertRegex(line, "^waiting up to 30 s: (`flow accept [789]`|another flow command) ")
            self.assertEqual(process.returncode, 0)
        self.assertEqual(sorted(e["id"] for e in build.events("accept")), ["7", "8", "9"])

    def test_the_whole_branch_review_is_announced_at_two_thirds(self):
        due = "whole-branch review is due"
        for count, at in ((3, 2), (4, 3)):
            with self.subTest(count=count):
                build = Tickets(self, count=count)
                said = [due in build.ticket(6 + n, n)[1] for n in range(1, at + 1)]
                self.assertEqual(said, [False] * (at - 1) + [True])
                self.assertIn(due, build.ok())
                build.ok("brief", "20", "--role", "reviewer", *WORK)
                self.assertNotIn(due, build.ok())
        spec = Tickets(self, "implement-spec")
        self.assertFalse([1 for n in (1, 2) if due in spec.ticket(6 + n, n)[1]])


class WholeReviewTests(unittest.TestCase):
    """The review of the whole branch that falls due while tickets are built is ruled as a ticket's own is."""

    F1 = "- F1 | t1.py:1 | no docstring | a reader guesses"
    F2 = "- F2 | t2.py:2 | a bare number | nobody knows it"
    F3 = "- F3 | missing | t3 is not built | the spec asks for it"
    REJECTED = "Ruling: F2 | rejected | the ticket names the number"
    TAKEN = "Ruling: F3 | upheld | it is the last ticket | 03"

    def briefed(self):
        build = Tickets(self)
        build.ticket(7, 1)
        build.ticket(8, 2)
        build.ok("brief", "20", "--role", "reviewer", *WORK)
        self.reviewed = build.git("rev-parse", "HEAD")
        return build

    def returned(self, build, *rulings, **said):
        """The reviewer's return, its findings file with the lead's rulings under it."""
        path = build.brief_path(20).with_suffix("") / "findings.md"
        path.parent.mkdir(exist_ok=True)
        path.write_text(findings_text(self.reviewed, self.F1, self.F2, *rulings, spec=[self.F3],
                                      **{"reviewer": "reviewer-20", "source": str(build.spec), **said}))
        build.fill(20, {"Findings": path})

    def test_its_return_is_accepted_only_with_a_ruling_on_every_finding(self):
        build = self.briefed()
        self.assertIn("- Findings: <", build.brief_path(20).read_text())
        self.returned(build)
        said = build.refused("F1 has no ruling", "accept", "20")
        self.assertIn("F3 has no ruling", said)
        self.assertIn("Ruling: ID | VERDICT | WHY", said)

    def ended(self, build):
        """The final report, with the third ticket built and the last review done."""
        build.ticket(9, 3)
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        build.have("retro", "writing-for-agents")
        return build.ok("done", "retro", "--smooth", " and ".join(f"tasks/{n}.md" for n in (7, 8, 9)), "--met",
                        "all: " + build.integration_check())

    def test_the_report_holds_it_with_its_range_and_every_ruling(self):
        build = self.briefed()
        start = re.search(r"(?m)^Start: (\w+)", build.record.read_text()).group(1)
        build.env.write("t1.py", '"""One."""\ndef t1():\n    return 1\n')
        build.env.commit("a docstring")
        fix = build.git("rev-parse", "HEAD")
        self.returned(build, f"Ruling: F1 | upheld | true | {fix[:12]}", self.REJECTED, self.TAKEN)
        self.assertNotIn("Whole-branch review", build.ok("accept", "20"))
        report = self.ended(build)
        spans = f"{start[:12]}..{self.reviewed[:12]}"
        self.assertRegex(report, f"\nWhole-branch review 20: Review: review by reviewer-20, .* of {spans}; Standards: 2 findings; ")
        for said in (f"F1 upheld (fix commit {fix[:12]}): t1.py:1 | no docstring | a reader guesses; ruling: true",
                     "F2 rejected: t2.py:2 | a bare number | nobody knows it; ruling: the ticket names the number",
                     "F3 upheld (given to ticket 03): missing | t3 is not built | the spec asks for it; ruling: it is the last"):
            self.assertIn(said, report)
        self.assertRegex(report, f"{self.reviewed[:12]} in [^;]* and whole-branch review 20's range")

    def test_a_ticket_that_was_given_a_finding_and_then_dropped_is_told_as_dropped(self):
        build = self.briefed()
        self.returned(build, "Ruling: F1 | later | the human moved it", self.REJECTED, self.TAKEN)
        build.ok("accept", "20")
        build.ok("ticket", "03", "--dropped", "--reason", "not wanted", "--source", "the human")
        other = build.env.write(".scratch/three/issues/03-other.md", "# 03: Another t3\n\n**Blocked by:** None\n\n- [ ] t3 returns 3\n")
        build.env.commit("another ticket 03")
        build.ok("ticket", str(other), "--reason", "asked for later", "--source", "the human")
        self.assertIn("F3 upheld (given to ticket 03, which was dropped): missing", self.ended(build))

    def test_a_review_accepted_before_the_plan_was_taken_back_is_told_beside_the_one_now_due(self):
        build = self.briefed()
        self.returned(build, "Ruling: F1 | later | the human moved it", self.REJECTED, self.TAKEN)
        build.ok("accept", "20")
        build.ok("back", "to-tickets", "--reason", "one ticket is enough")
        build.have("to-tickets")
        build.ok("done", "to-tickets", "--ticket", str(build.files[2]))
        build.commit_index()
        report = self.ended(build)
        self.assertRegex(report, rf"\nWhole-branch review 20: .*\.\.{self.reviewed[:12]}; .*F2 rejected: ")
        self.assertIn("F3 upheld (given to ticket 03, whose plan was taken back): missing", report)
        self.assertRegex(report, f"{self.reviewed[:12]} in [^;]*whole-branch review 20's range")
        self.assertIn("he whole-branch review due at two thirds of the tickets of the plan in force was not briefed", report)

    def test_an_upheld_finding_names_a_later_commit_or_a_ticket_that_can_still_take_it(self):
        build = self.briefed()
        for end, says in (("", "F1 is upheld and names no fix commit and no ticket that takes it"),
                          (" | " + self.reviewed, "no commit made after the reviewed one, and no ticket that can still take it (03)"),
                          (" | 01", "'01' is no commit made after the reviewed one")):
            self.returned(build, "Ruling: F1 | upheld | true" + end, self.REJECTED, self.TAKEN)
            self.assertIn("| TICKET` that takes it", build.refused(says, "accept", "20"))
        rulings = ("Ruling: F1 | later | the human moved it", self.REJECTED, self.TAKEN)
        for said, says in (({"source": "none: no spec"}, "the build has a spec"),
                           ({"reviewer": "self"}, "the whole branch is reviewed by fresh agents")):
            self.returned(build, *rulings, **said)
            build.refused(says, "accept", "20")
        build.fill(20, {})
        build.refused("the return names no Findings", "accept", "20")
        build.refused("--findings and --still belong to a ticket's brief", "accept", "20", "--still", "x")
        self.returned(build, *rulings)
        path = build.brief_path(20).with_suffix("") / "findings.md"
        build.fill(20, {})
        build.ok("accept", "20", "--findings", str(path))
        build.env.write("later.txt", "later\n")
        build.env.commit("later")
        said = build.ok("route", "review", "--base", self.reviewed, "--reason", "only look")
        self.assertRegex(said, rf"in closed reviews that stand: .*\.\.{self.reviewed[:12]}, whole-branch review 20")

    def test_until_its_return_is_accepted_the_view_says_what_it_owes_and_the_report_that_it_is_missing(self):
        build = self.briefed()
        self.assertRegex(build.ok(), r"\nWhole-branch review 20: .*`Ruling: ID \| VERDICT \| WHY`.*flow\.py accept 20\n")
        self.assertIn("\nWhole-branch review 20 was briefed, and no return of it was accepted\n", self.ended(build))

    def test_one_accepted_before_its_findings_were_asked_for_still_shows_and_closes(self):
        build = self.briefed()
        self.returned(build, "Ruling: F1 | later | the human moved it", self.REJECTED, self.TAKEN)
        build.ok("accept", "20")
        rows = []
        for line in build.record.read_text().splitlines():
            event = json.loads(line[2:]) if line.startswith("- {") else {}
            if event.get("id") == "20":
                line = "- " + json.dumps({k: v for k, v in event.items() if k not in ("start", "reviews", "rulings")})
            rows.append(line)
        build.record.write_text("\n".join(rows) + "\n")
        self.assertNotIn("Whole-branch review", build.ok())
        build.ok("accept", "20")
        self.assertNotIn("hole-branch review", self.ended(build))


class CloseTests(unittest.TestCase):
    """`done implement` closes a build of tickets on the merged branch."""

    def test_a_lead_in_claude_code_in_herdr_desktop_is_told_at_each_phase_end_how_to_compact(self):
        build = Tickets(self)
        desktop = {"CLAUDE_CODE_ENTRYPOINT": "cli", "HC_TERMINAL_ID": "t7"}
        headless = {**desktop, "CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}  # what `claude -p` says; its end of turn is its end
        for number, name in ((7, 1), (8, 2), (9, 3)):
            build.brief(number, f"{name:02}")
            build.work(number, name)
            if name < 3:
                build.ok("accept", str(number))
                build.merge(number)
        for env, told in (({"HC_TERMINAL_ID": "t7"}, 0), ({**desktop, "HC_TERMINAL_ID": ""}, 0), (headless, 0), (desktop, 1)):
            with self.subTest(**env):
                before = build.record.read_text()
                out = build.env.flow("accept", "9", *build.named, env=env)
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertEqual(out.stdout.count('refresh-lead.sh "THE NEXT STEP"'), told)
                if not told:
                    build.record.write_text(before)
        build.merge(9)
        out = build.env.flow(*self.done(build), *build.named, env=desktop)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.count('refresh-lead.sh "THE NEXT STEP"'), 1)

    def done(self, build, *extra):
        return ["done", "implement", "--check", build.integration_check(), *extra]

    def test_a_three_ticket_build_closes_on_the_integration_branch(self):
        build = Tickets(self)
        build.ticket(7, 1)
        build.ticket(8, 2)
        said = build.refused("ticket 03 is open", *self.done(build))
        self.assertIn("--role implementer --ticket 03", said)
        build.brief(9, "03")
        self.assertIn("accept 9", build.refused("ticket 03 is with 9", *self.done(build)))
        repo = build.work(9, 3, F1.replace("t1", "t3"), "Ruling: F1 | later | its own ticket")
        build.ok("accept", "9")
        view = build.ok()
        self.assertIn("Next: ", view)
        self.assertIn("done implement --check", view)
        build.refused("ticket 03 is not in", *self.done(build))
        build.merge(9)
        build.git("worktree", "remove", "--force", str(repo))
        build.refused("each ticket brings its own", *self.done(build), "--no-behaviour", "x")
        out = build.ok(*self.done(build))
        self.assertIn("Ticket 03: return 9 at ", out)
        self.assertIn("review by fresh sub-agents", out)
        self.assertIn("Standards: 1 finding; F1 later: t3.py:1 | a caller with an argument | it fails; ruling: its own ticket; "
                      "Spec (the ticket): no findings (", out)
        self.assertIn("step: review", out)
        self.assertIn("told to start no agents", out)
        entry = [e for e in build.events("evidence") if e["step"] == "implement"][0]
        self.assertEqual(entry["repo"].replace("././../", f"{build.env.repo}/").rstrip("/"), str(build.env.repo))
        self.assertEqual(sorted(entry["changed"])[-6:], ["t1.py", "t2.py", "t3.py", "test_t1.py", "test_t2.py",
                                                         "test_t3.py"])
        self.assertEqual(build.validator("workflow", build.record, "--gate", "entry").returncode, 0)

    def test_a_reverted_ticket_that_shares_no_file_closes_and_its_files_are_named(self):
        build = Tickets(self, count=2)
        build.ticket(7, 1)
        build.ticket(8, 2)
        build.git("revert", "--no-edit", "-m", "1", "HEAD")
        out = build.ok(*self.done(build))
        self.assertIn("Ticket 02: these files read here as before it: t2.py, test_t2.py", out)

    def test_an_accepted_return_that_changed_is_accepted_again_or_refused_later(self):
        build = Tickets(self, count=1)
        build.ticket(7, 1)
        path = build.brief_path(7)
        whole = path.read_text()
        path.write_text(whole + "\nmore\n")
        self.assertIn("accept 7", build.refused("the evidence of 7 changed", *self.done(build)))
        build.ok("accept", "7")
        build.ok(*self.done(build))
        path.write_text(whole)
        self.assertIn("accepted return 7", build.validator("workflow", build.record, "--gate", "entry").stderr)

    def test_a_squashed_ticket_is_named_and_one_under_other_names_needs_words(self):
        build = Tickets(self, "implement-spec", count=2)
        build.ticket(7, 1, merge=False)
        build.ticket(8, 2)
        build.git("merge", "-q", "--squash", "task-7")
        build.git("commit", "-qm", "squash t1")
        out = build.ok(*self.done(build))
        self.assertRegex(out, "Ticket 01: .*its commit is not in this history; [0-9a-f]{12} brought its work")
        other = Tickets(self, "implement-spec", count=1)
        other.ticket(7, 1, merge=False)
        other.env.write("one.py", "def t1():\n    return 1\n")
        other.env.commit("t1 under another name")
        refused = other.refused("ticket 01 is not in", *self.done(other))
        self.assertIn("git merge", refused)
        other.refused("where the work is", *self.done(other, "--delivered", "WHERE THE WORK IS"))
        out = other.ok(*self.done(other, "--delivered", "renamed to one.py"))
        self.assertIn("as said with --delivered: renamed to one.py", out)

    def test_a_ticket_added_late_holds_the_step_open_and_is_named(self):
        build = Tickets(self, "implement-spec", count=1)
        build.ticket(7, 1)
        path = build.ticket_file(2)
        build.git("add", "-A")
        build.git("commit", "-qm", "ticket 2")
        build.ok("ticket", str(path), "--reason", "found while testing", "--source", "return 7")
        build.refused("ticket 02 is open", *self.done(build))
        build.ticket(8, 2)
        self.assertIn("Ticket 02 was added after building began: found while testing (return 7)",
                      build.ok(*self.done(build)))

    def test_the_team_record_beside_the_repository_is_judged_the_same(self):
        build = Tickets(self, count=1, team=True)
        build.ticket(7, 1)
        self.assertIn("step: review", build.ok(*self.done(build)))

    def test_the_retro_names_each_tickets_return_or_log(self):
        build = Tickets(self, "implement-spec")
        for n in (1, 2, 3):
            build.ticket(6 + n, n)
        build.ok(*self.done(build))
        build.have("code-review", "retro", "writing-for-agents")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        met = ["--met", f"all: {build.integration_check()}"]
        report = build.env.out / "retro.md"

        def retro(*sources):
            report.write_text("## Sources\n" + "\n".join(sources) + "\n## Findings\nnone: the session logs\n")
            return ["done", "retro", "--retro", str(report), *met]

        self.assertIn("ticket", next(l for l in build.ok().splitlines() if l.startswith("Evidence: ")))
        said = build.refused("names no source for ticket 02", *retro(f"- {build.brief_path(7)}", "- ticket 03: its log"))
        self.assertNotIn("ticket 01", said)
        self.assertIn(str(build.brief_path(8)), said)
        build.refused("names no source for ticket 01", *retro("- the runs", "- ticket 02: a", "- ticket 03: b"))
        build.refused("names no source for ticket 01", "done", "retro", "--smooth", "the session", *met)
        build.ok(*retro("- tasks/7.md", "- ticket 02: the log of its session", "- ticket 03, return 9"))

    def test_each_builder_reaches_a_finished_record_whose_report_names_every_ticket(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                build = Tickets(self, builder)
                for n in (1, 2, 3):
                    build.ticket(6 + n, n)
                build.ok(*self.done(build))
                build.have("code-review", "retro", "writing-for-agents")
                build.ok("done", "review", "--findings", str(build.whole_review()))
                out = build.ok("done", "retro", "--smooth", "tasks/7.md, tasks/8.md and tasks/9.md", "--met",
                               f"all: {build.integration_check()}")
                for n in (1, 2, 3):
                    self.assertIn(f"Ticket 0{n}: return {6 + n} at ", out)
                self.assertIn(f"Delivered: {build.env.repo} at {build.git('rev-parse', 'HEAD')[:12]}", out)
                self.assertEqual("no review of its own" in out, builder == "implement-spec")
                self.assertEqual("was not briefed through flow" in out, builder == "implement")


class SharedWorkTests(unittest.TestCase):
    """What a ticket made is its own, and all of it is on the branch, whoever else touched the same files."""

    done = CloseTests.done

    def three_on_one_file(self, builder):
        """Three tickets that each fill their own line of app.py and add a file of their own."""
        build = Tickets(self, builder)
        build.env.write("app.py", "".join(f"T{n} = 0\n\n\n\n\n" for n in (1, 2, 3)))
        build.env.commit("app")
        for n in (1, 2, 3):
            build.brief(6 + n, f"0{n}")
        for n in (1, 2, 3):
            build.work(6 + n, n, shared="app.py")
            build.ok("accept", str(6 + n))
        return build

    def test_an_unmerged_ticket_is_refused_when_another_touched_its_file(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                build = self.three_on_one_file(builder)
                build.merge(8)
                build.merge(9)
                self.assertFalse((build.env.repo / "t1.py").exists())
                said = build.refused("ticket 01 is not in", *self.done(build))
                self.assertIn("these files read as before it: t1.py, test_t1.py |", said)
                self.assertIn(f"git merge {build.git('rev-parse', 'task-7')[:12]}", said)
                self.assertNotIn("ticket 02", said)
                out = build.ok(*self.done(build, "--delivered", "its line is in app.py"))
                self.assertIn("Ticket 01: these files read here as before it: t1.py, test_t1.py; as said with --delivered: its line "
                              "is in app.py; return 7 at ", out)

    def all_shared(self, builder="implement-spec", count=2, after=()):
        """Tickets 01 and 02, accepted, that changed the same two files and added none."""
        build = Tickets(self, builder, count, after=after)
        build.env.write("app.py", "".join(f"T{n} = 0\n\n\n\n\n" for n in (1, 2)))
        build.env.write("test_app.py", "import app\n" + "".join(f"\n\n\n\n\n# {n}\n" for n in (1, 2)))
        build.env.commit("app")
        for n in (1, 2):
            build.brief(6 + n, f"0{n}")
        for n in (1, 2):
            build.share(6 + n, n)
            build.ok("accept", str(6 + n))
        return build

    def test_an_unmerged_ticket_is_not_merged_when_others_touched_all_its_files(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                build = self.all_shared(builder, count=3, after=((3, "01"),))
                build.merge(8)
                said, steps = build.standing()
                first = build.git("rev-parse", "task-7")[:12]
                self.assertIn("01 accepted (7), flow did not find its work whole in the branch; ", said)
                self.assertIn("02 accepted (8), merged", said)
                self.assertTrue(steps[0].startswith(f"Next: git merge {first}  (ticket 01"), steps)
                build.ok("ticket", "03", "--dropped", "--reason", "x", "--source", "y")
                said = build.refused("flow did not find ticket 01 whole in", *self.done(build))
                self.assertIn(f"git merge {first}", said)
                self.assertIn("--delivered", said)
                out = build.ok(*self.done(build, "--delivered", "by hand in app.py"))
                self.assertIn("Ticket 01: as said with --delivered: by hand in app.py", out)

    def test_a_squash_solved_by_hand_is_not_called_unmerged_and_hides_no_ticket(self):
        build = self.all_shared(count=3, after=((3, "01"),))
        build.merge(8)
        text = (build.env.repo / "app.py").read_text()
        build.env.write("app.py", text.replace("T1 = 0", "T1 = int(1)"))
        build.env.commit("squash of task-7, solved by hand")
        said, steps = build.standing()
        lost = "flow did not find its work whole in the branch"
        self.assertIn(f"01 accepted (7), {lost}", said)
        self.assertIn(f"03 open, blocked by 01: {lost}", said)
        self.assertNotIn("not merged", said)
        self.assertRegex(steps[0], "^Next: git merge [0-9a-f]{12}  \\(ticket 01, unless its work is here already\\)$")
        self.assertRegex(steps[1], "^or: brief 9 .*--ticket 03 .*  \\(if the work of 01 is in the branch\\)$")
        self.assertIn("When this brief was written, flow did not find the work of 01 whole in the branch: look for it in your "
                      "start.", build.brief(9, "03").read_text())
        build.ok("ticket", "03", "--dropped", "--reason", "x", "--source", "y")
        said = build.refused("flow did not find ticket 01 whole in", *self.done(build))
        self.assertIn("--delivered", said)
        build.ok(*self.done(build, "--delivered", "app.py, by hand"))

    def test_a_squash_that_was_edited_later_is_merged(self):
        build = self.all_shared()
        build.merge(8)
        build.git("merge", "-q", "--squash", "task-7")
        build.git("commit", "-qm", "squash")
        squash = build.git("rev-parse", "HEAD")
        for value in range(3, 6):
            build.env.write("app.py", re.sub("T1 = .*", f"T1 = {value}", (build.env.repo / "app.py").read_text()))
            build.env.write("test_app.py", re.sub("app.T1 == .*", f"app.T1 == {value}",
                                                  (build.env.repo / "test_app.py").read_text()))
            build.env.commit("edited")
        self.assertIn("01 accepted (7), merged", build.standing()[0])
        self.assertRegex(build.ok(*self.done(build)), f"Ticket 01: .*its commit is not in this history; {squash[:12]} brought its work")

    def test_squashed_work_that_a_later_ticket_adds_to_is_not_called_changed(self):
        build = Tickets(self, "implement-spec", count=2)
        build.env.write("app.py", "import sys\n")
        build.env.commit("app")
        squashed = []
        for n in (1, 2):
            build.brief(6 + n, f"0{n}")
            repo = build.worktree(6 + n)
            with (repo / "app.py").open("a") as app:
                app.write(f"\n\ndef f{n}():\n    return {n}\n")
            build.work(6 + n, n, repo=repo)
            build.ok("accept", str(6 + n))
            build.git("merge", "-q", "--squash", f"task-{6 + n}")
            build.git("commit", "-qm", f"squash {n}")
            squashed.append(build.git("rev-parse", "HEAD")[:12])
        out = build.ok(*self.done(build))
        for n, commit in enumerate(squashed, 1):
            line = next(x for x in out.splitlines() if x.startswith(f"Ticket 0{n}: "))
            self.assertTrue(line.endswith(f"; its commit is not in this history; {commit} brought its work"), line)

    def test_a_correction_squashed_with_the_return_it_corrects_is_merged(self):
        build = Tickets(self, "implement-spec", count=1)
        build.brief(7, "01")
        repo = build.work(7, 1)
        build.ok("accept", "7")
        build.brief("7.2")
        build.git("checkout", "-q", "-b", "task-7.2", repo=repo)
        build.work("7.2", 1, repo=repo, value=5)
        build.ok("accept", "7.2")
        build.git("merge", "-q", "--squash", "task-7.2")
        build.git("commit", "-qm", "squash")
        self.assertIn("01 accepted (7.2), merged", build.standing()[0])
        build.ok(*self.done(build))

    def test_flow_says_so_when_git_cannot_tell(self):
        build = self.all_shared()
        build.merge(8)
        tip = build.git("rev-parse", "task-7")
        build.git("worktree", "remove", "--force", str(build.env.tmp / "wt-7"))
        build.git("branch", "-q", "-D", "task-7")
        build.git("reflog", "expire", "--expire=now", "--all")
        build.git("gc", "-q", "--prune=now")
        said, steps = build.standing()
        self.assertIn("01 accepted (7), flow could not tell whether it is merged", said)
        self.assertNotIn(tip[:12], " ".join(steps))
        said = build.refused("flow could not tell whether ticket 01 is in", *self.done(build))
        self.assertNotIn("git merge", said)
        build.ok(*self.done(build, "--delivered", "app.py"))

    def test_a_long_branch_costs_no_more_git_calls(self):
        build = self.all_shared()
        build.merge(8)
        bin_, log = build.env.tmp / "bin", build.env.tmp / "calls"
        bin_.mkdir()
        (bin_ / "git").write_text(f"#!/bin/sh\necho x >> {log}\nexec {shutil.which('git')} \"$@\"\n")
        (bin_ / "git").chmod(0o755)
        build.env.environment["PATH"] = f"{bin_}:{build.env.environment['PATH']}"

        def calls():
            log.write_text("")
            self.assertIn("01 accepted (7), flow did not find", build.standing()[0])
            return len(log.read_text().splitlines())
        few = calls()
        for n in range(20):
            build.env.write("app.py", (build.env.repo / "app.py").read_text() + f"# {n}\n")
            build.env.commit("more")
        self.assertEqual(calls(), few)

    def test_a_correction_starts_from_the_return_it_corrects(self):
        build = Tickets(self, "implement-spec", count=1)
        build.brief(7, "01")
        build.work(7, 1)
        build.ok("accept", "7")
        first = build.git("rev-parse", "task-7")
        text = build.brief("7.2").read_text()
        self.assertIn(f"Start: {first}", text)
        self.assertIn(f"This corrects return 7 ({build.brief_path(7)}), accepted at {first}", text)
        self.assertIn("not in the branch", text)
        self.assertNotIn(f"{first} (", text)
        build.merge(7)
        build.env.write("NOTES.md", "a note\n")
        build.env.commit("note")
        text = build.brief("7.3").read_text()
        self.assertIn(f"Start: {build.git('rev-parse', 'HEAD')}", text)
        self.assertIn(f"This corrects return 7 ({build.brief_path(7)}), accepted at {first}", text)

    def test_a_correction_names_every_earlier_return(self):
        build = Tickets(self, "implement-spec", count=1)
        build.brief(7, "01")
        build.work(7, 1)
        build.ok("accept", "7")
        build.brief("7.2")
        path = build.brief_path("7.2")
        build.work("7.2", 2, repo=build.worktree("7.2", "task-7"))
        path.write_text(path.read_text().replace(": passed at the commit", ": failed at the commit"))
        build.refused("is failed", "accept", "7.2")
        text = build.brief("7.3").read_text()
        self.assertIn("This corrects return 7 (", text)
        self.assertIn(f"Return 7.2 ({path}) was never accepted: read it too.", text)
        self.assertIn(f"No return of 7.3 ({build.brief_path('7.3')}) was written.", build.brief("7.4").read_text())

    def test_a_correction_built_without_the_first_return_does_not_close_the_ticket(self):
        build = Tickets(self, "implement-spec", count=1)
        build.brief(7, "01")
        build.work(7, 1)
        build.ok("accept", "7")
        build.brief("7.2")
        build.work("7.2", 2)
        build.ok("accept", "7.2")
        build.merge("7.2")
        self.assertIn(f"Next: git merge {build.git('rev-parse', 'task-7')[:12]}  (ticket 01)", build.standing()[1])
        said = build.refused("ticket 01 is not in", *self.done(build))
        self.assertIn("return 7 ", said)
        self.assertIn("t1.py, test_t1.py", said)
        build.merge(7)
        build.ok(*self.done(build))

    def test_a_check_made_in_a_scratch_checkout_says_where_to_make_it(self):
        build = Tickets(self, "implement-spec", count=1)
        build.brief(7, "01")
        repo = build.worktree(7)
        (repo / "GUIDE.md").write_text("a guide\n")
        build.git("add", "-A", repo=repo)
        build.git("commit", "-qm", "guide", repo=repo)
        scratch = build.env.tmp / "scratch"
        build.git("worktree", "add", "-q", "--detach", str(scratch), "task-7")
        build.fill(7, {"No behaviour": "a guide", "Check run": build.check(7, scratch, "scratch")})
        self.assertIn("make the Check run in the checkout that made it", build.refused("made elsewhere", "accept", "7"))
        build.fill(7, {"No behaviour": "a guide", "Check run": build.check(7, repo)})
        build.ok("accept", "7")

    def test_a_commit_made_in_another_checkout_is_not_the_tickets(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                build = Tickets(self, builder, count=2)
                build.brief(7, "01")
                build.brief(8, "02")
                idle = build.worktree(8)
                build.work(7, 1)
                build.ok("accept", "7")
                build.merge(7)
                build.env.write("NOTES.md", "a note\n")
                build.env.commit("note")
                build.git("merge", "-q", "--ff-only", build.git("rev-parse", "HEAD"), repo=idle)
                proof = {"No behaviour": "configuration only", "Check run": build.check(8, idle, "early")}
                if builder == "implement":
                    proof["Findings"] = build.findings(8, idle)
                build.fill(8, proof)
                said = build.refused("nothing is committed for ticket 02", "accept", "8")
                self.assertIn("made elsewhere", said)
                proof.update(build.build(8, 2, idle))
                del proof["No behaviour"]
                if builder == "implement":
                    proof["Findings"] = build.findings(8, idle)
                build.fill(8, proof)
                build.merge(8)
                build.ok("accept", "8")
                self.assertEqual(sorted(build.events("accept")[-1]["changed"]), ["t2.py", "test_t2.py"])
                own = build.git("rev-parse", "task-8")
                self.assertEqual(build.events("accept")[-1]["commits"], [own])
                self.assertIn(f"commits {own[:12]}, files t2.py, test_t2.py", build.ok(*self.done(build)))


    def test_a_commit_nobody_saw_being_made_is_said_so(self):
        for kept in (True, False):
            with self.subTest(kept=kept):
                build = Tickets(self, "implement-spec", count=1)
                build.brief(7, "01")
                repo = build.work(7, 1)
                build.merge(7)
                if not kept:
                    build.git("worktree", "remove", "--force", str(repo))
                build.ok("accept", "7")
                own = build.git("rev-parse", "task-7")[:12]
                self.assertEqual(f"{own} not seen being made in this ticket's checkout" in build.ok(*self.done(build)),
                                 not kept)


class StandingTests(unittest.TestCase):
    """The view says where each ticket stands and offers only what can be done now."""

    def test_a_ticket_goes_from_open_to_merged_and_accept_waits_for_a_written_return(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                build = Tickets(self, builder, count=2)
                self.assertEqual(build.standing()[0], "01 open; 02 open")
                build.brief(7, "01")
                said, steps = build.standing()
                self.assertRegex(said, r"^01 briefed \(7, since 20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ\); 02 open$")
                self.assertEqual(len(steps), 1)
                self.assertRegex(steps[0], "^Next: brief 8 .*--ticket 02 ")
                build.brief(8, "02")
                self.assertEqual(build.standing()[1], ["Next: wait for the return of 7 and 8; `accept` checks one once it is "
                                                       "written"])
                build.work(8, 2)
                said, steps = build.standing()
                self.assertRegex(said, "^02 returned \\(8\\); 01 briefed ")
                self.assertEqual(steps, ["Next: accept 8"])
                build.ok("accept", "8")
                said, steps = build.standing()
                self.assertRegex(said, "^02 accepted \\(8\\), not merged; 01 briefed ")
                self.assertEqual(steps, [f"Next: git merge {build.git('rev-parse', 'task-8')[:12]}  (ticket 02)"])
                build.merge(8)
                self.assertRegex(build.standing()[0], "^01 briefed .*; 02 accepted \\(8\\), merged$")
                build.work(7, 1)
                build.ok("accept", "7")
                self.assertIn("Next: git merge ", build.standing()[1][0])
                build.merge(7)
                self.assertRegex(build.ok(), r"(?m)^Next: .* run --out .mifal/check.json -- COMMAND\nthen: .* done implement "
                                             r"--check .mifal/check.json$")
                build.integration_run(build.record.parent / "check.json")
                self.assertEqual(build.standing()[1][0], "Next: done implement --check .mifal/check.json")

    def test_only_tickets_whose_blockers_are_merged_are_offered(self):
        for builder in ("implement", "implement-spec"):
            with self.subTest(builder):
                build = Tickets(self, builder, after=((2, "01"), (3, "01, 02 (its number)")))
                said, steps = build.standing()
                self.assertEqual(said, "01 open; 02 open, blocked by 01: not accepted; 03 open, blocked by 01: not accepted, "
                                       "02: not accepted")
                self.assertRegex(steps[0], "^Next: brief 1 .*--ticket 01 ")
                self.assertEqual(len(steps), 1)
                build.brief(7, "01")
                self.assertRegex(build.standing()[1][0], "^Next: wait for the return of 7; .* 02 and 03 are blocked until then$")
                text = build.brief(8, "02").read_text()
                self.assertIn("Blocked by: 01. When this brief was written, 01 was not accepted, so its work is not in your "
                              "start.", text)
                build.work(7, 1)
                build.ok("accept", "7")
                self.assertIn("03 open, blocked by 01: not merged, 02: not accepted", build.standing()[0])
                build.merge(7)
                self.assertIn("03 open, blocked by 02: not accepted", build.standing()[0])
                text = build.brief("8.2").read_text()
                self.assertIn("Blocked by: 01. When this brief was written, its work was in the branch.", text)

    def test_the_wait_line_stays_short_in_a_long_chain(self):
        build = Tickets(self, "implement-spec", count=9, after=tuple((n, f"0{n - 1}") for n in range(2, 10)))
        build.brief(20, "01")
        self.assertRegex(build.standing()[1][0], "; 02, 03, 04, 05, 06 and 3 more are blocked until then$")

    def test_blockers_are_read_as_matt_writes_them(self):
        build = Tickets(self, "implement-spec")
        issue = "# Title\n\n## What to build\n\nx\n\n## Blocked by\n\n- {}\n\n## Notes\n\n- 01\n"
        path = build.env.repo / ".scratch/three/issues/04-t4.md"
        said = ["--reason", "x", "--source", "y"]
        for line, blocked in (("01", "01"), ("#2", "02"), ("Ticket 1: Function t1, and 02", "01 02"),
                              ("Function t2", "02"), ("01-t1", "01"), ("None (can start immediately)", ""),
                              ("**01**", "01"), ("`01-t1.md`", "01"), ("[01](01-t1.md)", "01"), ("tickets 1, 2", "01 02"),
                              ("ticket 01: Function t1 (must merge first)", "01"), ("01. Function t1", "01"),
                              ("**None**", ""), ("n/a", ""), ("Nothing", "")):
            with self.subTest(line=line):
                path.write_text(issue.format(line))
                build.ok("ticket", str(path), *said)
                text = next(t for t in build.standing()[0].split("; ") if t.startswith("04 "))
                self.assertEqual(re.findall(r"(\d\d): not accepted", text), blocked.split())
                self.assertNotIn("could not read", text)
        self.assertNotIn("Blocked by", build.brief(9, "04").read_text())

    def test_a_blocker_line_flow_cannot_read_is_printed_as_it_stands(self):
        build = Tickets(self, "implement-spec")
        path = build.env.repo / ".scratch/three/issues/04-t4.md"
        said = ["--reason", "x", "--source", "y"]
        for line, blocked in (("None until 01 is merged", ""), ("nothing but 01", ""), ("01-03", ""), ("T1", ""), ("all of the above", ""), ("the API key, see 3 pages", ""),
                              ("01/02", "01"), ("02 (and 03)", "02"), ("01 to 03", "01")):
            with self.subTest(line=line):
                path.write_text(f"# 04: Function t4\n\n**What to build:** t4\n\n**Blocked by:** {line}\n\n- [ ] x\n")
                build.ok("ticket", str(path), *said)
                text = next(t for t in build.standing()[0].split("; ") if t.startswith("04 "))
                self.assertEqual(re.findall(r"(\d\d): not accepted", text), blocked.split())
                self.assertIn(f"says blocked by '{line}', which flow could not read", text)
        text = build.brief(9, "04").read_text()
        self.assertIn("Blocked by: 01 to 03. When this brief was written, 01 was not accepted, so its work is not in your "
                      "start. flow could not read all of that line: check it before you start.", text)

    def test_a_bold_label_over_a_list_is_read(self):
        build = Tickets(self, "implement-spec")
        path = build.env.repo / ".scratch/three/issues/04-t4.md"
        path.write_text("# 04: Function t4\n\n**Blocked by:**\n\n- 01\n- **02**\n\n- [ ] 03 is tested\n\n**Notes:** 03\n")
        build.ok("ticket", str(path), "--reason", "x", "--source", "y")
        self.assertIn("04 open, blocked by 01: not accepted, 02: not accepted", build.standing()[0])
        self.assertIn("Blocked by: 01, 02. When", build.brief(9, "04").read_text())

    def test_an_online_blocker_is_the_issue_it_was_published_as(self):
        build = Tickets(self, "implement-spec", tracker="GitHub", after=((3, "#1"), (2, "https://example.invalid/issues/1")))
        self.assertIn("02 open, blocked by 01: not accepted; 03 open, blocked by 01: not accepted", build.standing()[0])


class BriefWordsTests(unittest.TestCase):
    """What a ticket's brief tells its worker is what accept then takes."""

    def test_the_findings_form_offers_no_self(self):
        build = Tickets(self)
        text = build.brief(7, "01").read_text()
        self.assertIn("Reviewed: <commit>", text)
        self.assertNotIn("Reviewer: self", text)
        self.assertNotIn("Spec: none", text)
        self.assertIn("'## Standards' and '## Spec'", text)
        build.work(7, 1)
        build.findings(7, build.env.tmp / "wt-7", "no finding line at all")
        self.assertNotIn("Reviewer: self", build.refused("findings.md: ", "accept", "7"))

    def test_a_whole_spec_worker_learns_who_does_the_last_step_of_implement(self):
        said = "The last step of `implement`, its code review, is done once for the whole spec, not by you"
        self.assertIn(said, Tickets(self, "implement-spec").brief(7, "01").read_text())
        self.assertNotIn(said, Tickets(self).brief(7, "01").read_text())

    def test_a_seams_heading_over_a_list_counts(self):
        for heading in ("### Seams", "### Seams under test"):
            with self.subTest(heading):
                build = Tickets(self, plan=f"Use the plus operator.\n\n{heading}\n\n- the command line\n\n### Other")
                line = SeamsTests.line(self, build.brief(7, "01"))
                self.assertIn(f"Seams: those under '{heading.lstrip('# ')}' in {build.plan}", line)
        build = Tickets(self, plan="Use the plus operator.\n\n### Seams\n\n### Other\n\nx")
        self.assertIn("none settled", SeamsTests.line(self, build.brief(7, "01")))

    def test_the_lead_is_told_where_the_rulings_go(self):
        build = Tickets(self)
        build.brief(7, "01")
        repo = build.worktree(7)
        build.fill(7, build.build(7, 1, repo))
        self.assertIn("with your ruling on each finding in it", build.refused("no review of its own", "accept", "7"))


class LockTests(unittest.TestCase):
    """One command at a time on a record, and the one that waits says for whom."""

    def test_a_held_record_names_its_holder_and_the_wait_ends(self):
        build = Tickets(self, "implement-spec", count=1)
        build.brief(7, "01")
        build.work(7, 1)
        slow = build.env.tmp / "slow"
        slow.mkdir()
        (slow / "git").write_text(f'#!/bin/sh\ncase "$*" in *"worktree list"*) echo in > "{slow}/in"; sleep 60;; esac\n'
                                  f'exec "{shutil.which("git")}" "$@"\n')
        (slow / "git").chmod(0o755)
        script = str(build.env.scripts / "flow.py")
        holder = subprocess.Popen([sys.executable, "-B", script, "accept", "7"], cwd=build.env.repo, start_new_session=True,
                                  env=dict(build.env.environment, PATH=f"{slow}:{build.env.environment['PATH']}"),
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def end():
            if holder.poll() is None:
                os.killpg(holder.pid, signal.SIGKILL)
                holder.wait()

        self.addCleanup(end)
        for _ in range(200):
            if (slow / "in").exists():
                break
            time.sleep(0.05)
        impatient = (f"import sys; sys.path.insert(0, {str(build.env.scripts)!r}); sys.argv = [{script!r}]; import flow; "
                     "flow.LOCK_SECONDS = 1; sys.exit(flow.main(['show']))")
        done = subprocess.run([sys.executable, "-B", "-c", impatient], cwd=build.env.repo, env=build.env.environment,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 1, done.stdout)
        waiting, refused = done.stderr.splitlines()
        for line in (waiting, refused):
            self.assertRegex(line, rf"`flow accept 7` \(process {holder.pid}, since 20\S+Z\)")
        self.assertIn("waiting up to 1 s", waiting)
        self.assertRegex(refused, r"^refused: .* still holds this record \| fix: let it finish, or end it, then .*flow\.py show$")
        end()
        self.assertEqual(build.flow("show").stderr, "")

    def test_a_folder_flow_cannot_write_gets_a_fix_that_helps(self):
        build = Tickets(self, count=1)
        folder = build.record.parent
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        said = build.flow("brief", "7", "--role", "implementer", *WORK, "--ticket", "01").stderr
        self.assertRegex(said, r"refused: .*(not writable|Permission denied).* \| fix: make \S+ writable .*, then python3 .* brief 7 ")


class DroppedTests(unittest.TestCase):
    """The human may take a ticket out of a build that runs."""

    done = CloseTests.done
    WHY = ("--dropped", "--reason", "we no longer want t2", "--source", "the human, in chat")

    def test_a_dropped_ticket_is_owed_no_more_and_named_in_the_report(self):
        build = Tickets(self, "implement-spec", after=((3, "02"),))
        build.brief(8, "02")
        build.work(8, 2)
        build.files[1].unlink()
        self.assertIn("--dropped", build.refused("ticket 02 changed", "brief", "7", "--role", "implementer", *WORK,
                                                 "--ticket", "01"))
        build.refused("needs --reason and --source", "ticket", "02", "--dropped")
        build.refused("stand for", "ticket", "02", "--dropped", "--reason", "WHY", "--source", "WHERE")
        build.refused("no ticket '09'", "ticket", "09", *self.WHY)
        build.ok("ticket", "02", *self.WHY)
        self.assertRegex(build.standing()[0], "^01 open; 03 open, its blocker 02 was dropped, return 8 at [0-9a-f]{12} was "
                                              "never accepted, its work is not in the branch$")
        build.refused("ticket 02 was dropped", "accept", "8")
        build.refused("no ticket '02'", "brief", "9", "--role", "implementer", *WORK, "--ticket", "02")
        build.env.commit("the file is gone")
        build.ticket(7, 1)
        build.ticket(9, 3)
        out = build.ok(*self.done(build))
        self.assertIn("Ticket 02 was dropped after building began: we no longer want t2 (the human, in chat)", out)
        self.assertEqual([row[0] for row in build.events("evidence")[-1]["tickets"]], ["01", "03"])

    def test_the_accepted_work_of_a_dropped_ticket_is_named(self):
        build = Tickets(self, "implement-spec", count=2)
        build.ticket(7, 1)
        build.ticket(8, 2)
        build.ok("ticket", str(build.files[1]), *self.WHY)
        out = build.ok(*self.done(build))
        self.assertRegex(out, "Ticket 02 was dropped .*; accepted return 8 at [0-9a-f]{12}, its work is in the branch")

    def test_a_dropped_blocker_is_called_dropped(self):
        never, out, merged = ("no brief built it", "accepted return 8 at COMMIT, its work is not in the branch",
                              "accepted return 8 at COMMIT, its work is in the branch")
        for how in (never, out, merged):
            with self.subTest(how):
                build = Tickets(self, "implement-spec", after=((3, "02"),))
                if how != never:
                    build.ticket(8, 2, merge=how == merged)
                    how = how.replace("COMMIT", build.git("rev-parse", "task-8")[:12])
                build.ok("ticket", "02", *self.WHY)
                self.assertIn(f"03 open, its blocker 02 was dropped, {how}", build.standing()[0])
                text = build.brief(9, "03").read_text()
                self.assertIn(f"Blocked by: 02. When this brief was written, 02 was dropped, {how}.", text)

    def test_a_number_taken_again_starts_open(self):
        build = Tickets(self, "implement-spec", count=2)
        build.ticket(7, 1)
        build.ticket(8, 2)
        build.ok("ticket", "02", *self.WHY)
        other = build.env.write(".scratch/three/issues/02-other.md", "# 02: Another\n\n**What to build:** t3.\n\n- [ ] x\n")
        build.env.commit("another ticket")
        build.ok("ticket", str(other), "--reason", "instead", "--source", "chat")
        self.assertEqual(build.standing()[0], "02 open; 01 accepted (7), merged")
        build.refused("the ticket 02 that 8 built was dropped", "accept", "8")
        self.assertNotIn("This corrects", build.brief("8.2", "02").read_text())
        build.work("8.2", 3, repo=build.worktree("8.2"))
        build.ok("accept", "8.2")
        build.merge("8.2")
        out = build.ok(*self.done(build))
        self.assertIn("Ticket 02 was dropped after building began", out)
        self.assertIn("Ticket 02 was added after building began: instead", out)

    def test_the_work_of_a_dropped_ticket_nobody_accepted_is_named(self):
        build = Tickets(self, "implement-spec", count=2)
        build.ticket(7, 1)
        build.brief(8, "02")
        build.work(8, 2)
        build.merge(8)
        build.ok("ticket", "02", *self.WHY)
        self.assertIn(f"return 8 at {build.git('rev-parse', 'task-8')[:12]} was never accepted, its work is in the branch",
                      build.ok(*self.done(build)))

    def test_a_dropped_ticket_can_come_back_and_the_last_cannot_go(self):
        build = Tickets(self, "implement-spec", count=2)
        build.ok("ticket", "02", *self.WHY)
        self.assertIn("stop", build.refused("01 is the last ticket", "ticket", "01", *self.WHY))
        build.ok("ticket", str(build.files[1]), "--reason", "wanted after all", "--source", "the human, in chat")
        self.assertEqual(build.standing()[0], "01 open; 02 open")


class BackTests(unittest.TestCase):
    """What going back does to the tickets, and the way on once implement has closed."""

    WHY = ("--reason", "one more look")

    def test_back_to_the_tickets_opens_them_all(self):
        build = Tickets(self, "implement-spec", count=2)
        build.ticket(7, 1)
        self.assertIn("01 accepted", build.standing()[0])
        build.ok("back", "to-tickets", *self.WHY)
        build.ok(*build.closes_tickets())
        self.assertEqual(build.standing()[0], "01 open; 02 open")

    def test_back_to_implement_keeps_the_accepted_returns(self):
        build = Tickets(self, "implement-spec", count=2)
        build.ticket(7, 1)
        build.ticket(8, 2)
        build.ok("done", "implement", "--check", build.integration_check())
        build.ok("back", "implement", *self.WHY)
        self.assertEqual(build.standing()[0].count("accepted"), 2)
        build.ok("done", "implement", "--check", build.integration_check())
        self.assertIn("step: review", build.ok())

    def test_a_branch_taken_back_takes_its_tickets_along(self):
        build = Tickets(self, count=2)
        build.ticket(7, 1)
        build.ticket(8, 2)
        build.ok("back", "branch", *self.WHY)
        build.ok("branch", "no", "--reason", "small after all")
        self.assertNotIn("whole-branch review is due", build.ok())
        build.refused("the current step is implement", "ticket", "01", "--dropped", "--reason", "x", "--source", "y")

    def test_the_due_review_counts_the_accepts_of_the_plan_in_force(self):
        build = Tickets(self)
        build.ticket(7, 1)
        build.ticket(8, 2)
        self.assertIn("whole-branch review is due", build.ok())
        build.ok("back", "to-tickets", *self.WHY)
        build.ok(*build.closes_tickets())
        self.assertNotIn("whole-branch review is due", build.ok())
        build.commit_index()
        for number, n in ((9, 1), (10, 2)):
            self.assertNotIn("whole-branch review is due", build.ok())
            build.brief(number, f"0{n}")
            build.work(number, n, value=n * 10)
            build.ok("accept", str(number))
            build.merge(number)
        self.assertIn("2 of 3 tickets are accepted", build.ok())

    def test_what_belongs_to_implement_sends_back_to_it_once_it_closed(self):
        build = Tickets(self, "implement-spec", count=2)
        build.ticket(7, 1)
        build.ticket(8, 2)
        build.ok("done", "implement", "--check", build.integration_check())
        way = 'back implement --reason "WHY"'
        for argv in (["ticket", "02", "--dropped", "--reason", "not wanted", "--source", "the human"],
                     ["brief", "9", "--role", "implementer", *WORK, "--ticket", "02"], ["accept", "8"]):
            with self.subTest(argv[0]):
                self.assertIn(way, build.refused("the current step is review", *argv))


if __name__ == "__main__":
    unittest.main()
