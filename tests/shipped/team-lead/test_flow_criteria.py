"""A ticket's checkboxes stand in the worker's return, and `accept` refuses one that is left out or not shown."""
import json
import re
import sys
import unittest

from flow_ticket_env import FORM, Tickets

FIVE = ("t{n} returns its number", "it is tested", "a wrong type is refused", "the help names it", "nothing else changes")
BLANK = "<the proof of this criterion>"


class Criteria(Tickets):
    """A build whose tickets hold `boxes`; `name` keeps each set of boxes its own ready state."""

    def __init__(self, test, boxes=FIVE, name="five", **said):
        self.boxes = boxes
        super().__init__(test, name=name, **said)

    def ticket_file(self, n, **said):
        path = super().ticket_file(n, **said)
        path.write_text(path.read_text().split("- [ ]")[0] + "".join(f"- [ ] {box.format(n=n)}\n" for box in self.boxes))
        return path

    def returned(self, answers=None, number=8, n=1):
        """Ticket `n` briefed and built; `answers` is {criterion number: what its line says, None to drop the line}."""
        self.brief(number, f"{n:02d}")
        repo = self.work(number, n)
        answer(self.brief_path(number), answers or {})
        return repo


def answer(path, answers):
    head, form = path.read_text().split(FORM)

    def said(line):
        value = answers.get(int(line[1]), line[0].rsplit(" => ", 1)[1].rstrip("\n"))
        return "" if value is None else f"{line[0].rsplit(' => ', 1)[0]} => {value}\n"

    path.write_text(head + FORM + re.sub(r"(?m)^- C(\d+) .*\n", said, form))


def briefed(build):
    return next(e for e in reversed(build.events("brief")))


class AsBeforeTests(unittest.TestCase):
    def test_a_ticket_without_checkboxes_gets_no_section_and_is_accepted(self):
        build = Criteria(self, boxes=(), name="none")
        build.returned()
        self.assertNotIn("### Criteria", build.brief_path(8).read_text())
        self.assertNotIn("criteria", briefed(build))
        build.ok("accept", "8")

    def test_a_brief_written_before_the_update_is_accepted(self):
        build = Criteria(self)
        build.returned()
        path = build.brief_path(8)
        path.write_text(re.sub(r"(?ms)^### Criteria\n.*?(?=^### )", "", path.read_text()))
        rows = build.record.read_text().splitlines()
        for i, row in enumerate(rows):
            if row.startswith("- {") and json.loads(row[2:]).get("event") == "brief":
                rows[i] = "- " + json.dumps({k: v for k, v in json.loads(row[2:]).items() if k != "criteria"})
        build.record.write_text("\n".join(rows) + "\n")
        self.assertNotIn("=>", path.read_text().split(FORM)[1])
        build.ok("accept", "8")


class RefusalTests(unittest.TestCase):
    def test_a_return_that_skips_one_of_five_is_refused_by_name(self):
        build = Criteria(self)
        build.returned({3: None})
        said = build.refused("a wrong type is refused", "accept", "8")
        for other in ("it is tested", "the help names it", "nothing else changes"):
            self.assertNotIn(other, said)

    def test_a_blank_is_refused_by_the_workers_own_check_and_by_accept(self):
        build = Criteria(self)
        build.returned({2: BLANK})
        path = build.brief_path(8)
        own = build.validator("receipt", path, "--matt")
        self.assertNotEqual(own.returncode, 0)
        self.assertIn(BLANK, own.stderr)
        self.assertIn("criterion C2 'it is tested'", build.refused("has no answer", "accept", "8"))

    def test_a_file_that_is_not_there_a_failed_run_and_a_bare_reason_are_refused(self):
        build = Criteria(self)
        repo = build.returned()
        (repo / "loose.log").write_text("not committed\n")
        (repo / ".gitignore").write_text("__pycache__/\n*.log\n")
        for said, why in (("tests/test_none.py::test_it", "is no file"), ("it works on my machine", "is no file"),
                          ("x" * 400, "is no file"), ("loose.log", "is no file"), ("red.json", "a run that failed"),
                          ("stated:", "has no answer"), ("not done: WHY", "has no answer"),
                          ("stated: ` `", "has no answer"), ("not done: **WHY**", "has no answer"),
                          ("stated: _WHY_", "has no answer")):
            with self.subTest(said[:40]):
                answer(build.brief_path(8), {4: said})
                self.assertIn("criterion C4 'the help names it'", build.refused(why, "accept", "8"))


    def test_two_answers_to_one_criterion_are_refused(self):
        build = Criteria(self)
        build.returned({2: "t1.py\n- C2 it is tested => not done: no time"})
        self.assertIn("criterion C2 'it is tested'", build.refused("has 2 answers", "accept", "8"))

    def test_the_form_and_the_refusal_say_one_file_or_run_and_nothing_after_it(self):
        build = Criteria(self)
        build.returned()
        self.assertIn("one file of your commit", build.brief_path(8).read_text())
        for said in ("t1.py, test_t1.py", "test_t1.py: passes"):
            with self.subTest(said):
                answer(build.brief_path(8), {4: said})
                build.refused("name one file or one passed run, nothing after it", "accept", "8")

    def test_a_failed_run_is_refused_though_the_commit_holds_it(self):
        build = Criteria(self)
        build.brief(8, "01")
        repo = build.worktree(8)
        failed = build.run(8, "fails", [sys.executable, "-B", "-c", "raise SystemExit(1)"], repo)
        (repo / "failed.json").write_text(failed.read_text())
        build.work(8, 1, repo=repo)
        answer(build.brief_path(8), {4: "failed.json"})
        build.refused("a run that failed", "accept", "8")


    def test_a_failed_run_record_that_was_edited_is_still_refused(self):
        build = Criteria(self)
        repo = build.returned()
        folder = build.brief_path(8).with_suffix("")
        record = json.loads((folder / "red.json").read_text())
        del record["producer"]
        for name, data in (("edited.json", json.dumps(record).encode()),
                           ("marked.json", b"\xef\xbb\xbf" + (folder / "red.json").read_bytes())):
            with self.subTest(name):
                (folder / name).write_bytes(data)
                answer(build.brief_path(8), {4: name})
                build.refused("no longer reads as recorded", "accept", "8")

    def test_a_committed_link_is_not_read_as_the_file_it_points_at(self):
        build = Criteria(self)
        build.brief(8, "01")
        repo = build.worktree(8)
        failed = build.run(8, "fails", [sys.executable, "-B", "-c", "raise SystemExit(1)"], repo)
        (repo / "failed.json").write_text(failed.read_text())
        (repo / "link.json").symlink_to("failed.json")
        build.work(8, 1, repo=repo)
        answer(build.brief_path(8), {4: "link.json"})
        build.refused("is a link", "accept", "8")


class AnswerTests(unittest.TestCase):
    def test_the_markdown_round_an_answer_is_not_the_answer(self):
        build = Criteria(self)
        build.returned({1: "`not done: no time`", 2: "`stated:` by eye", 3: "**not done:** no `x` yet"})
        answer(build.brief_path(8), {4: "`not done: WHY`"})
        build.refused("criterion C4", "accept", "8")
        answer(build.brief_path(8), {4: "t1.py"})
        out = build.ok("accept", "8")
        for line in ("- not done, C1 t1 returns its number: no time\n", "- not done, C3 a wrong type is refused: no `x` yet\n",
                     "- stated, C2 it is tested: by eye\n"):
            self.assertIn(line, out)

    def test_a_file_too_deep_to_read_as_a_run_is_still_a_file(self):
        build = Criteria(self)
        build.returned({1: "deep.json"})
        (build.brief_path(8).with_suffix("") / "deep.json").write_text("[" * 100000)
        build.ok("accept", "8")

    def test_a_file_a_passed_run_and_a_reason_are_accepted(self):
        build = Criteria(self)
        repo = build.returned()
        (build.brief_path(8).with_suffix("") / "shot.png").write_bytes(b"\x89PNG\xff")
        for answers in ({1: "t1.py", 2: "`test_t1.py::test_t1`", 3: "test_t1.py:2", 4: str(repo / "t1.py"), 5: "./t1.py"},
                        {1: "green.json", 2: "8/check.json", 3: "shot.png", 4: str(build.brief_path(8).parent / "8/green.json"),
                         5: ".scratch/three/spec.md:1-2"},
                        {1: "stated: read => the code", 2: "Not done: no time", 3: "t1.py:1", 4: "t1.py", 5: "t1.py"}):
            with self.subTest(answers[1]):
                before = build.record.read_bytes()
                answer(build.brief_path(8), answers)
                build.ok("accept", "8")
                said = [e for e in build.events("accept")][-1]["criteria"]
                # flow stores a path under the record's folder as a portable one.
                self.assertEqual([a.split("/")[-1] for _, a in said], [answers[n].split("/")[-1] for n in range(1, 6)])
                build.record.write_bytes(before)

    def test_the_boxes_under_acceptance_criteria_and_none_of_a_fence_or_a_comment(self):
        build = Criteria(self, boxes=(), name="headed")
        path = build.files[0]
        whole = path.read_text()
        for number, body, listed in (
                (8, "- [ ] a step\n\n## Acceptance criteria\n\n- [x] first, `--of <ID>` |\n  and its second line\n"
                    "1. [ ] second, at `<UTC time>`\n\n```\n- [ ] in a fence\n```\n<!-- - [ ] hidden -->\n### Later\n- [ ] third\n"
                    "## Notes\n- [ ] a note\n", ["first, `--of <ID>` | and its second line", "second, at `UTC time`", "third"]),
                (9, "- [ ] one\n\n## Steps\n* [ ] two\n\n## Comments\n- [ ] said later\n", ["one", "two"]),
                (10, "- [ ] mine\n\n## Comments\n### Acceptance criteria\n- [ ] quoted\n", ["mine"])):
            with self.subTest(listed[0]):
                path.write_text(whole + body)
                build.ok("ticket", str(path), "--reason", "criteria", "--source", "the plan")
                brief = build.brief(number, "01")
                self.assertEqual(briefed(build)["criteria"], listed)
                for n, box in enumerate(listed, 1):
                    self.assertIn(f"- C{n} {box} => {BLANK}", brief.read_text())
                self.assertEqual(build.validator("brief", brief, "--matt").returncode, 0)
                build.work(number, 1)
                build.ok("accept", str(number))

    def test_a_file_named_like_a_key_is_a_proof_and_a_note_is_no_second_answer(self):
        build = Criteria(self)
        build.brief(8, "01")
        repo = build.worktree(8)
        (repo / "xoxb-token-parser.py").write_text("")
        build.work(8, 1, repo=repo)
        answer(build.brief_path(8), {n: "t1.py" for n in range(1, 6)})
        answer(build.brief_path(8), {1: "xoxb-token-parser.py", 2: "t1.py\n- C2 also covers the empty case"})
        build.ok("accept", "8")

    def test_a_key_in_a_checkbox_or_a_reason_is_written_nowhere(self):
        key = "ghp_" + "a" * 36
        build = Criteria(self, boxes=(f"revoke {key}", "it is tested"), name="key")
        build.returned({1: "t1.py"})
        brief = build.brief_path(8)
        self.assertIn("- C1 revoke [key] => ", brief.read_text())
        answer(brief, {1: f"not done: {key} still works", 2: f"stated: {key}"})
        self.assertIn("- not done, C1 revoke [key]: [key] still works", said := build.ok("accept", "8"))
        self.assertNotIn(key, said + build.record.read_text())

    def test_a_correction_gets_the_whole_list_again(self):
        build = Criteria(self)
        build.returned({2: "not done: no time"})
        build.ok("accept", "8")
        build.merge(8)
        self.assertEqual(build.brief(8.2, "01").read_text().count(BLANK), 5)


class ToldTests(unittest.TestCase):
    def test_accept_prints_and_the_report_shows_five_not_done_first(self):
        build = Criteria(self)
        for number, n, answers in ((8, 1, {1: "stated: by eye", 3: "not done: no types yet", 5: "stated: reread"}),
                                   (9, 2, {2: "stated: trust me", 4: "not done: " + "long " * 60}),
                                   (10, 3, {1: "stated: by eye", 2: "stated: by eye"})):
            build.returned(answers, number, n)
            out = build.ok("accept", str(number))
            build.merge(number)
            if number == 8:
                self.assertIn("- not done, C3 a wrong type is refused: no types yet\n"
                              "- stated, C1 t1 returns its number: by eye\n- stated, C5 nothing else changes: reread", out)
                self.assertNotIn("C2", out)
        first, rest = self.report(build)
        self.assertEqual(first[:2], ["- Not done: ticket 01 C3 (a wrong type is refused): no types yet",
                                     "- Not done: ticket 02 C4 (the help names it): " + ("long " * 60)[:117] + "..."])
        self.assertEqual([x.split(":")[0] for x in first[2:5]], ["- Only stated"] * 3)
        self.assertEqual(first[5], "- 2 more criteria not done or only stated, listed below with their ticket")
        self.assertIn("\nCriteria of ticket 03, return 10: C1 t3 returns its number => stated: by eye; "
                      "C2 it is tested => stated: by eye\n", rest)
        self.assertIn("\nCriteria of ticket 02, return 9: C4 the help names it => not done: long", rest)

    def test_a_ticket_dropped_and_added_again_keeps_what_its_new_return_says(self):
        build = Criteria(self)
        build.returned({1: "not done: the old one"}, 8, 2)
        build.ok("accept", "8")
        build.ok("ticket", "02", "--dropped", "--reason", "rethought", "--source", "the human")
        build.files[1].write_text(build.files[1].read_text() + "- [ ] and one more\n")
        build.ok("ticket", str(build.files[1]), "--reason", "back", "--source", "the human")
        build.env.commit("the ticket again")
        for number, n, answers in ((9, 1, None), (11, 2, {1: "not done: the new one"}), (10, 3, None)):
            build.returned(answers, number, n)
            build.ok("accept", str(number))
            build.merge(number)
        first, _ = self.report(build)
        self.assertEqual(first, ["- Not done: ticket 02 C1 (t2 returns its number): the new one"])

    def test_a_later_plan_does_not_hide_what_an_earlier_one_left_undone(self):
        build = Criteria(self)
        build.returned({1: "not done: in the first plan"}, 8, 1)
        build.ok("accept", "8")
        build.merge(8)
        build.ok("route", "research", "--reason", "a question came up")
        build.ok("route", "build", "--reason", "back to it")
        build.ok("done", "grilling", "--plan", str(build.plan))
        build.ok("branch", "yes", "--spec", str(build.spec), "--tickets", str(build.index), "--builder", "implement",
                 "--request", "none: the plan is reused")
        build.have("to-spec")
        build.ok("done", "to-spec")
        build.have("to-tickets")
        build.ok(*build.closes_tickets())
        build.commit_index()
        build.have("implement", "tdd")
        for number, n in ((9, 1), (10, 2), (11, 3)):
            build.brief(number, f"{n:02d}")
            build.work(number, n, value=5)
            build.ok("accept", str(number))
            build.merge(number)
        first, _ = self.report(build)
        self.assertEqual(first, ["- Not done: ticket 01 C1 (t1 returns its number): in the first plan"])

    def report(self, build):
        """(the criteria lines under 'Look here first', the whole report)."""
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review", "retro", "writing-for-agents")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        text = build.ok("done", "retro", "--smooth", "ticket 01, ticket 02 and ticket 03", "--met",
                        f"all: {build.integration_check()}")
        rows = text.split("Look here first:\n")[1].splitlines()
        rows = rows[:next(i for i, row in enumerate(rows) if not row.startswith("- "))]
        return [r for r in rows if re.match(r"- (Not done|Only stated|\d+ more crit)", r)], text

    def test_the_whole_branch_reviewer_is_given_the_accepted_returns(self):
        build = Criteria(self)
        for number, n in ((8, 1), (9, 2)):
            build.returned(None, number, n)
            build.ok("accept", str(number))
            build.merge(number)
        build.ok("brief", "20", "--role", "reviewer", "--goal", "review the branch", "--done", "read: all",
                 "--stop", "Stop after two hours.", "--start", "HEAD~4")
        self.assertIn(f"Accepted returns, in {build.brief_path(8).parent}/: 8.md (ticket 01), 9.md (ticket 02).",
                      build.brief_path(20).read_text())


if __name__ == "__main__":
    unittest.main()
