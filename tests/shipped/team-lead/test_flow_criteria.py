"""A ticket's checkboxes stand in the worker's return, and `accept` refuses one that is left out or not shown."""
import json
import re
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
                          ("stated:", "has no answer"), ("not done: WHY", "has no answer")):
            with self.subTest(said[:40]):
                answer(build.brief_path(8), {4: said})
                self.assertIn("criterion C4 'the help names it'", build.refused(why, "accept", "8"))


class AnswerTests(unittest.TestCase):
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
                (9, "- [ ] one\n\n## Steps\n* [ ] two\n\n## Comments\n- [ ] said later\n", ["one", "two"])):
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

    def report(self, build):
        """(the criteria lines under 'Look here first', the whole report)."""
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review", "retro", "writing-for-agents")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        text = build.ok("done", "retro", "--smooth", "tasks/8.md, tasks/9.md and tasks/10.md", "--met",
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
