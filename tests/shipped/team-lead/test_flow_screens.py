"""A ticket with a screen: its brief alone brings the screen's bodies, and the first one accepted says who judged it."""
import json
import re
import unittest

import test_flow_routes as routes
from flow_env import review_text
from flow_ticket_env import WORK, Tickets, Workers
from test_flow_applies import SMALL, UX
from test_flow_claims import START
from test_flow_close import BODIES, Closing
from flow_ticket_env import typed

SCREEN = "applies: the list of open orders"
NOBODY = "Nobody judged the look of this screen"
# With no brief that names a screen, `UX: applies` may be work behind one, so the words ask first.
IF_ANY = "If a screen changed, nobody judged its look"
ROUND = "direction round (frontend-design references/interface/interface.md): prototype"
ORDERS, PAGE = "the list of open orders", "the order page: empty"
BLANK = ("<who judged the screen, accept or fix, the pictures and what stays open; "
         "or none: and why>")
THREE = ("Judge: NAME | accept | PICTURES", "Judge: NAME | fix | PICTURES | WHAT STAYS OPEN", "Judge: none: WHY")


class Screens(unittest.TestCase):
    def build(self, count=2, **options):
        build = Tickets(self, count=count, **options)
        (build.env.out / "wide.png").write_bytes(b"\x89PNG one")
        (build.env.out / "narrow.png").write_bytes(b"\x89PNG two")
        (build.env.out / "empty.png").write_bytes(b"")
        self.pictures = f"{build.env.out}/wide.png, {build.env.out}/narrow.png"
        return build

    def screen(self, build, number, ticket, judge=None):
        build.brief(number, f"{ticket:02d}", "--screen", "the list of open orders")
        build.work(number, ticket)
        if judge:
            self.say(build, number, judge)

    def say(self, build, number, judge):
        path = build.brief_path(number)
        text = re.sub(r"(?m)^- Judge: .*\n", "", path.read_text())
        path.write_text(text.rstrip("\n") + f"\n- Judge: {judge}\n")

    def judge_line(self, build, number=8):
        text = build.brief(number, "01", "--screen", "the list of open orders").read_text()
        return next(line for line in text.splitlines() if "judges.md" in line)

    def test_the_judge_gets_the_saved_request_and_without_one_the_worker_asks_the_lead(self):
        self.assertIn("none of which is saved: ask the lead for them", self.judge_line(self.build()))
        build = self.build(request=("--request", "request.md"))
        line = self.judge_line(build)
        self.assertIn(f"saved as {build.record.parent / 'request' / 'request.md'}.", line)
        self.assertNotIn("ask the lead", line)

    def test_the_motion_reviewer_is_asked_for_too_where_motion_changed_and_the_line_stays_one(self):
        line = self.judge_line(self.build())
        for wanted in ("the visual judge's brief", "Where motion changed", "the motion reviewer's brief",
                       "one Judge line, with both names in NAME and the harsher verdict"):
            self.assertIn(wanted, line)

    def test_each_look_gets_a_folder_of_its_own_and_the_judge_the_newest(self):
        build = self.build()
        line = self.judge_line(build)
        self.assertIn("the newest look's folder", line)
        folder = build.brief_path(8).with_suffix("") / "look"
        text = build.brief_path(8).read_text()
        self.assertIn(f"look.py URL --out {folder}", text)
        self.assertIn("a new folder for each look: `look-2` beside it after a fix", text)

    def test_screen_changes_that_brief_only(self):
        build = self.build()
        before = build.brief(7, "02").read_text()
        text = build.brief(8, "01", "--screen", "the list of open orders").read_text()
        for wanted in ("frontend-design/SKILL.md", "team-lead/references/ux-acceptance.md", f"UX: {SCREEN}", "- Judge: <"):
            self.assertIn(wanted, text)
            self.assertNotIn(wanted, before)
        after = build.brief(9, "02").read_text()
        self.assertEqual(re.sub(r"\b7\b", "N", before), re.sub(r"\b9\b", "N", after))
        self.assertNotIn(SCREEN, build.record.read_text())

    def test_a_screen_brief_names_the_command_and_sends_the_judge_to_judges_md_and_the_pictures(self):
        build = self.build()
        for number, ticket in ((8, "01"), (9, "02")):
            text = build.brief(number, ticket, "--screen", "the list of open orders").read_text()
            folder = build.brief_path(number).with_suffix("") / "look"
            self.assertIn(f"look.py URL --out {folder}", text)
            self.assertIn("team-lead/references/judges.md", text)
        judge = next(line for line in text.splitlines() if "judges.md" in line)
        for wanted in (str(folder), "Never this brief", "no code"):
            self.assertIn(wanted, judge)
        self.assertNotIn("gets this brief", text)

    def reminded(self, build, number):
        """The one line `accept` prints of a screen nobody judged; `accept` exits 0."""
        out = build.ok("accept", str(number))
        [said] = [line for line in out.splitlines() if line.startswith(f"Reminder: {NOBODY}")]
        return said

    def test_a_line_that_only_says_nobody_judged_is_reminded_not_refused(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        for judge in ("none", "none:", "- none", "`none`", "nobody", "none: WHY", f"`{BLANK}`"):
            with self.subTest(judge):
                self.say(build, 7, judge)
                self.reminded(build, 7)
                self.assertEqual(build.events("accept")[-1]["judge"]["none"], "no reason given")
        self.say(build, 7, "none: no `chromium`")
        build.ok("accept", "7")
        self.assertEqual(build.events("accept")[-1]["judge"]["none"], "no `chromium`")
        self.say(build, 7, "none")
        build.ok("accept", "7")
        build.merge(7)
        out = self.reviewed(build)
        self.assertRegex(out, f"(?m)^{NOBODY}")
        report = self.report(build)
        self.assertIn(f"- {NOBODY} (the list of open orders): no reason given\n", report)
        self.assertRegex(report, r"(?m)^Screen, the list of open orders: return 7 says nobody judged it: no reason given$")

    def test_a_line_that_says_nobody_judged_is_never_refused_however_it_is_spelt(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        for judge, why in (("none - no browser here", "no browser here"), ("none (no browser here)", "no browser here"),
                           ("(none: no browser here)", "no browser here"), ("None, no browser here", "no browser here"),
                           ("`none — no browser here`", "no browser here"), ("nobody judged it", "judged it"),
                           ("not judged", "no reason given"), ("Unjudged.", "no reason given"),
                           ("no one", "no reason given"), ("N/A", "no reason given"), ("[none]", "no reason given")):
            with self.subTest(judge):
                self.say(build, 7, judge)
                build.ok("accept", "7")
                self.assertEqual(build.events("accept")[-1]["judge"]["none"], why)

    def test_one_line_that_says_nobody_judged_covers_every_screen_with_no_verdict(self):
        build, _ = self.two(None, "a sub-agent | accept | PICTURES")
        for line in ("Judge: none", "judge: Nobody - no browser here", "Judge (a third page): none"):
            with self.subTest(line):
                build.ok("findings", self.findings(build, line))
        build.ok("findings", self.findings(build, "Judge: not judged: no browser here"))
        self.assertNotIn("tools/look.py", build.ok("done", "review"))
        first = self.report(build, "ticket 01, ticket 02").split("Delivered")[0]
        self.assertIn(f"- {NOBODY} ({ORDERS}): no browser here\n", first)
        self.assertNotIn(f"({PAGE})", first)

    def test_the_builder_anywhere_in_a_name_is_no_independent_judge(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        for name in ("a friend/implementer-7", "reviewed by implementer-7", "a friend (Implementer-7)"):
            with self.subTest(name):
                self.say(build, 7, f"{name} | accept | {self.pictures}")
                build.refused("who built it", "accept", "7")
        for name in ("Self-review by implementer-7", "self review, a second pass", "(self) after lunch"):
            with self.subTest(name):
                self.say(build, 7, f"{name} | accept | {self.pictures}")
                self.reminded(build, 7)
                self.assertEqual(build.events("accept")[-1]["judge"]["none"], "self-review only")
        self.say(build, 7, f"implementer-70 | accept | {self.pictures}")
        build.ok("accept", "7")
        self.assertIn("name", build.events("accept")[-1]["judge"])

    def test_the_builder_among_several_names_is_refused(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        for name in ("implementer-7 and a friend", "a friend, implementer-7", "a friend & Implementer-7",
                     "a friend + self", "a friend and self-review"):
            with self.subTest(name):
                self.say(build, 7, f"{name} | accept | {self.pictures}")
                build.refused("who built it", "accept", "7")
        self.say(build, 7, f"a visual judge and a motion reviewer | accept | {self.pictures}")
        build.ok("accept", "7")

    def test_a_self_review_is_taken_as_no_verdict(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        for name in ("self", "self-review"):
            with self.subTest(name):
                self.say(build, 7, f"{name} | accept | {self.pictures}")
                self.reminded(build, 7)
        build.merge(7)
        self.assertRegex(self.reviewed(build), f"(?m)^{NOBODY}")
        report = self.report(build)
        self.assertIn(f"- {NOBODY} (the list of open orders): self-review only\n", report)

    def test_pictures_from_the_look_folder_stay_when_it_is_cleared(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        look = build.brief_path(7).with_suffix("") / "look"
        look.mkdir(parents=True)
        (look / "wide.png").write_bytes(b"\x89PNG one")
        self.say(build, 7, f"a fresh sub-agent | accept | {look / 'wide.png'}")
        build.ok("accept", "7")
        (look / "wide.png").unlink()
        build.merge(7)
        self.reviewed(build)
        self.assertNotIn("look/wide.png", self.report(build))

    def reviewed(self, build):
        """What closing review prints, after implement is closed with no verdict of its own."""
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review", "retro", "writing-for-agents")
        return build.ok("done", "review", "--findings", str(build.whole_review()))

    def report(self, build, tickets="ticket 01"):
        return build.ok("done", "retro", "--smooth", tickets, "--met", "all: " + build.integration_check())

    def two(self, first, second):
        """Two accepted screens, each with the verdict given, or none; returns the build and what review printed."""
        build = self.build(count=2)
        for number, ticket, screen, verdict in ((7, 1, ORDERS, first), (8, 2, PAGE, second)):
            build.brief(number, f"{ticket:02d}", "--screen", screen)
            build.work(number, ticket)
            if verdict:
                self.say(build, number, verdict.replace("PICTURES", self.pictures))
            build.ok("accept", str(number))
            build.merge(number)
        return build, self.reviewed(build)

    def findings(self, build, *lines, name="late.md"):
        path = build.whole_review()
        late = path.with_name(name)
        late.write_text(path.read_text() + "".join(f"{line}\n" for line in lines))
        return str(late)

    def written(self, said, screen):
        """The line the reminder prints for `screen`, its blanks filled and nothing else."""
        [line] = re.findall(rf"`(Judge \({re.escape(screen)}\): NAME \| accept \| PICTURES)`", said)
        return line.replace("NAME", "a fresh sub-agent").replace("PICTURES", self.pictures)

    def line(self, out):
        [said] = [line for line in out.splitlines() if "tools/look.py URL --out FOLDER" in line]
        return said

    def test_two_screens_told_fix_are_both_named_and_the_printed_lines_end_both(self):
        build, out = self.two("a sub-agent | fix | PICTURES | no empty state", "a sub-agent | fix | PICTURES | total cut off")
        said = self.line(out)
        for wanted in (ORDERS, PAGE, "no empty state", "total cut off"):
            self.assertIn(wanted, said)
        build.ok("findings", self.findings(build, self.written(said, ORDERS), self.written(said, PAGE)))
        self.assertNotIn("tools/look.py", build.ok("done", "review"))
        report = self.report(build, "ticket 01, ticket 02")
        self.assertNotIn("still open", report)
        self.assertRegex(report, rf"(?m)^Screen, {ORDERS}: return 7 says a sub-agent judged it: fix \(")
        self.assertRegex(report, rf"(?m)^Screen, {PAGE}, as review-\d\.md says: a fresh sub-agent judged it: accept ")

    def test_a_findings_verdict_on_one_screen_touches_no_other(self):
        build, out = self.two("a sub-agent | fix | PICTURES | no empty state", None)
        said = self.line(out)
        for wanted in (ORDERS, PAGE, "no empty state", "nobody judged"):
            self.assertIn(wanted, said)
        build.ok("findings", self.findings(build, self.written(said, ORDERS)))
        said = self.line(build.ok("done", "review"))
        self.assertIn(PAGE, said)
        self.assertNotIn("no empty state", said)
        first = self.report(build, "ticket 01, ticket 02").split("Delivered")[0]
        self.assertIn(f"- {NOBODY} ({PAGE})", first)
        self.assertNotIn("no empty state", first)
        self.assertNotIn(f"{NOBODY} ({ORDERS})", first)

    def test_with_two_screens_a_findings_line_says_which(self):
        build, out = self.two(None, None)
        for line, says in (("Judge: a sub-agent | accept | PICTURES", "names no screen"),
                           ("Judge (a third page): a sub-agent | accept | PICTURES", "a third page")):
            with self.subTest(says):
                refused = build.refused(says, "findings", self.findings(build, line.replace("PICTURES", self.pictures)))
                for wanted in (ORDERS, PAGE, "Judge (SCREEN): NAME | accept | PICTURES"):
                    self.assertIn(wanted, refused)
        twice = self.findings(build, *(f"Judge ({PAGE}): a sub-agent | accept | {self.pictures}",) * 2)
        build.refused(f"more than one Judge: line for '{PAGE}'", "findings", twice)

    def as_an_earlier_release_logged_it(self, record):
        """Releases before this one logged one verdict a findings file, with no screen in it."""
        lines = record.read_text().split("\n")
        for n, line in enumerate(lines):
            if line.startswith("- {") and '"event": "findings"' in line and '"judge": [' in line:
                event = json.loads(line[2:])
                [said] = event["judge"]
                del said["screen"]
                lines[n] = "- " + json.dumps({**event, "judge": said})
        record.write_text("\n".join(lines))

    def test_an_earlier_release_verdict_with_no_screen_can_still_be_ended(self):
        build, out = self.two(None, None)
        fix = f"Judge ({ORDERS}): a sub-agent | fix | {self.pictures} | total cut off"
        build.ok("findings", self.findings(build, fix))
        self.as_an_earlier_release_logged_it(build.record)
        said = self.line(build.ok("done", "review"))
        for wanted in (ORDERS, PAGE, "total cut off"):
            self.assertIn(wanted, said)
        build.ok("findings", self.findings(build, self.written(said, ORDERS), self.written(said, PAGE), name="end.md"))
        self.assertNotIn("tools/look.py", build.ok("done", "review"))

    def test_an_accepted_return_ends_a_fix_from_a_findings_file(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        build.ok("accept", "7")
        build.merge(7)
        self.reviewed(build)
        fix = f"Judge: a sub-agent | fix | {self.pictures} | total cut off"
        build.ok("findings", self.findings(build, fix))
        build.ok("brief", "8", "--role", "implementer", *WORK, "--screen", ORDERS)
        self.assertIn("said fix: total cut off", build.brief_path(8).read_text())
        build.fill(8, {})
        self.say(build, 8, f"a fresh sub-agent | accept | {self.pictures}")
        build.ok("accept", "8")
        self.assertNotIn("tools/look.py", build.ok("done", "review"))
        self.assertNotIn("still open:", self.report(build).split("Delivered")[0])

    def test_a_screen_return_with_no_judge_line_is_reminded_not_refused_and_the_printed_lines_work(self):
        for n, take in enumerate((lambda line: line.replace("NAME", "a fresh sub-agent").replace("PICTURES", self.pictures),
                                  lambda line: line.replace("WHY", "no browser here"))):
            with self.subTest(n):
                build = self.build(count=1)
                self.screen(build, 7, 1)
                if n:  # the form's blank is left in, as a worker who skipped it leaves it
                    self.say(build, 7, "<who judged the screen, accept or fix, the pictures and what stays open; "
                                       "or none: and why>")
                    checked = build.validator("receipt", build.brief_path(7), "--matt")
                    self.assertEqual(checked.returncode, 0, checked.stderr)
                said = self.reminded(build, 7)
                self.assertNotIn("judge", build.events("accept")[-1])
                printed = re.findall(r"`(- Judge: [^`]+)`", said)
                self.assertEqual(len(printed), 3, said)
                self.say(build, 7, take(printed[2 * n]).removeprefix("- Judge: "))
                self.assertNotIn(NOBODY, build.ok("accept", "7"))
                self.assertIn("judge", build.events("accept")[-1])

    def test_a_judge_line_that_says_too_little_is_refused(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        for judge, says in ((f"NAME | accept | {self.pictures}", "names nobody"),
                            (f"implementer-7 | accept | {self.pictures}", "who built it"),
                            (f"a sub-agent | fine | {self.pictures}", "accept or fix"),
                            ("a sub-agent | accept", "names no picture"),
                            ("a sub-agent | accept | gone.png", "gone.png is no picture"),
                            (f"a sub-agent | accept | {build.env.out}/empty.png", "empty.png is no picture"),
                            (f"a sub-agent | fix | {self.pictures}", "what stays open"),
                            (f"a sub-agent | fix | {self.pictures} | WHAT STAYS OPEN", "what stays open")):
            with self.subTest(judge):
                self.say(build, 7, judge)
                self.assertIn("Judge:", build.refused(says, "accept", "7"))

    def test_the_report_says_whose_word_it_is_and_a_later_screen_owes_no_judge(self):
        build = self.build(count=3)
        self.screen(build, 7, 1, f"a fresh sub-agent | fix | {self.pictures} | the empty state has no text")
        build.ok("accept", "7")
        build.merge(7)
        text = build.brief(8, "02", "--screen", "the order page").read_text()
        self.assertNotIn("- Judge:", text)
        build.work(8, 2)
        build.ok("accept", "8")
        build.merge(8)
        build.ticket(9, 3)
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review", "retro", "writing-for-agents")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        for name in ("wide.png", "narrow.png"):
            (build.env.out / name).unlink()
        report = build.ok("done", "retro", "--smooth", "ticket 01, ticket 02, ticket 03", "--met",
                          "all: " + build.integration_check())
        self.assertIn("\n- The judge of the screen 'the list of open orders' said fix, still open: the empty state has "
                      "no text\n", report)
        self.assertRegex(report, r"(?m)^Screen, the list of open orders: return 7 says a fresh sub-agent judged it: fix, "
                                 r"still open: the empty state has no text \(\S+wide\.png, \S+narrow\.png\)$")
        self.assertRegex(report, r"(?m)^Screen, the order page: return 8 names no judge: nobody judged it$")
        self.assertIn(f"- {NOBODY} (the order page)\n", report)

    def test_a_second_screen_brief_an_earlier_release_wrote_without_a_judge_line_is_still_accepted(self):
        # Releases that counted `none: WHY` on the first screen as judged asked for no Judge line in the next brief.
        build = self.build(count=2)
        self.screen(build, 7, 1, "none: no browser here")
        build.ok("accept", "7")
        build.merge(7)
        path = build.brief(8, "02", "--screen", "the order page")
        path.write_text(re.sub(r"(?m)^- Judge: .*\n", "", path.read_text()))
        build.work(8, 2)
        self.reminded(build, 8)

    def test_a_screen_nobody_could_judge_does_not_count_as_judged_for_the_next(self):
        build = self.build(count=2)
        self.screen(build, 7, 1, "none: no browser here")
        build.ok("accept", "7")
        build.merge(7)
        self.assertIn("- Judge: <", build.brief(8, "02", "--screen", "the order page").read_text())
        build.work(8, 2)
        self.reminded(build, 8)
        self.say(build, 8, f"a fresh sub-agent | accept | {self.pictures}")
        build.ok("accept", "8")

    def test_the_correction_after_a_fix_verdict_is_reminded_of_a_second_look(self):
        build = self.build(count=1)
        self.screen(build, 7, 1, f"a fresh sub-agent | fix | {self.pictures} | the empty state has no text")
        self.assertNotIn("second look", build.ok("accept", "7"))
        build.merge(7)
        text = build.brief("7.2").read_text()
        for wanted in ("return 7 said fix", "the empty state has no text", "second look"):
            self.assertIn(wanted, text)
        self.assertNotIn("- Judge: <", text)
        repo = build.worktree("7.2")
        build.work("7.2", 1, repo=repo, value=9)
        out = build.ok("accept", "7.2")
        self.assertIn("return 7 said fix and nobody has looked again", out)

    def test_a_second_look_written_on_the_correction_ends_the_reminder(self):
        build = self.build(count=1)
        self.screen(build, 7, 1, f"a fresh sub-agent | fix | {self.pictures} | the empty state has no text")
        build.ok("accept", "7")
        build.merge(7)
        build.brief("7.2")
        repo = build.worktree("7.2")
        build.work("7.2", 1, repo=repo, value=9)
        self.say(build, "7.2", f"a fresh sub-agent | accept | {self.pictures}")
        self.assertNotIn("nobody has looked again", build.ok("accept", "7.2"))

    def test_a_screen_told_fix_twice_stands_under_look_here_first(self):
        build = self.build(count=1)
        self.screen(build, 7, 1, f"a fresh sub-agent | fix | {self.pictures} | the empty state has no text")
        build.ok("accept", "7")
        build.merge(7)
        build.brief("7.2")
        repo = build.worktree("7.2")
        build.work("7.2", 1, repo=repo, value=9)
        self.say(build, "7.2", f"a fresh sub-agent | fix | {self.pictures} | the total is cut off")
        self.assertNotIn("nobody has looked again", build.ok("accept", "7.2"))
        build.merge("7.2")
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review", "retro", "writing-for-agents")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        report = build.ok("done", "retro", "--smooth", "ticket 01", "--met", "all: " + build.integration_check())
        first = report.split("Look here first:\n")[1].split("\nDelivered")[0]
        self.assertIn("- The judge of the screen 'the list of open orders' said fix, still open: the total is cut off", first)
        self.assertNotIn("no text", first)

    def test_review_names_the_judge_line_while_a_briefed_screen_is_unjudged(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        build.ok("accept", "7")
        build.merge(7)
        build.ok("done", "implement", "--check", build.integration_check())
        view = build.ok()
        self.assertIn("step: review", view)
        for wanted in THREE:
            self.assertIn(wanted, view)
        self.assertNotIn("If a screen changed", view)

    def test_a_screen_nobody_judged_is_in_the_report_with_the_reason(self):
        build = self.build(count=1)
        self.screen(build, 7, 1, "none: no browser here")
        build.ok("accept", "7")
        [said] = [e["judge"] for e in build.events("accept")]
        self.assertEqual(said, {"screen": "the list of open orders", "none": "no browser here"})

    def test_a_correction_keeps_the_screen_and_an_implementer_without_a_ticket_may_have_one(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        self.assertIn(f"UX: {SCREEN}", build.brief("7.2").read_text())
        build.ok("brief", "9", "--role", "implementer", *WORK, "--screen", "a page")
        for flags, says in ((("--role", "reviewer", "--screen", "a page"), "--screen is the implementer's"),
                            (("--role", "implementer", "--screen", "WHAT"), "stand for your own words"),
                            (("--role", "implementer", "--screen", " "), "--screen needs one non-empty line")):
            build.refused(says, "brief", "10", *flags, *WORK)

    def test_a_ticket_keeps_its_screen_under_a_new_number_and_the_report_says_which_return_is_later(self):
        build = self.build(count=1)
        self.screen(build, 7, 1)
        self.assertIn(f"UX: {SCREEN}", build.brief(8, "01").read_text())
        build.work(8, 1)
        self.reminded(build, 8)
        self.say(build, 8, f"a fresh sub-agent | fix | {self.pictures} | the empty state has no text")
        build.ok("accept", "8")
        build.merge(8)
        build.brief("8.2")
        repo = build.worktree("8.2")
        build.work("8.2", 1, repo=repo, value=9)
        build.ok("accept", "8.2")
        build.merge("8.2")
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review", "retro", "writing-for-agents")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        report = build.ok("done", "retro", "--smooth", "ticket 01", "--met", "all: " + build.integration_check())
        self.assertRegex(report, r"(?m)^Screen, the list of open orders: return 8 says a fresh sub-agent judged it: fix, ")
        self.assertRegex(report, r"(?m)^Screen, the list of open orders: return 8\.2, made after 8 for the same work, names no "
                                 r"judge; return 8 said fix and nobody has looked again$")

    def test_a_ticket_keeps_its_screen_when_the_tickets_are_agreed_again(self):
        build = self.build(count=2)
        self.screen(build, 7, 1)
        build.ok("back", "to-tickets", "--reason", "one more criterion")
        build.ok(*build.closes_tickets())
        build.commit_index()
        self.assertIn(f"UX: {SCREEN}", build.brief(8, "01").read_text())
        self.assertNotIn(SCREEN, build.brief(9, "02").read_text())

    def test_a_fix_with_a_screen_is_judged_and_reported_as_a_build_is(self):
        walk = type("Walk", (routes.Debug,), {})()
        self.addCleanup(walk.doCleanups)
        env = walk.env()
        walk.start(env, "debug")
        walk.have(env, "diagnosing-bugs", "implement", "tdd")
        walk.ok(env, "done", "reproduce", "--red", env.run("bug", *routes.BUG))
        walk.ok(env, *walk.guessed(env), "--hard-to-reverse", "yes", "--plan", str(env.plan()))
        flags = walk.fixing(env)
        walk.ok(env, "brief", "7", "--role", "implementer", *WORK, "--screen", "a page")
        worker = Workers(env)
        worker.fill(7, {})
        self.assertIn(f"Reminder: {NOBODY}", walk.ok(env, "accept", "7"))
        worker.brief_path(7).write_text(worker.brief_path(7).read_text() + "- Judge: none: no browser here\n")
        walk.ok(env, "accept", "7")
        walk.ok(env, "done", "diagnose", *flags)
        walk.have(env, "code-review")
        walk.ok(env, "done", "review", "--findings", walk.findings(env))
        walk.ok(env, "done", "regression", *walk.again(env))
        walk.have(env, "retro", "writing-for-agents")
        report = walk.ok(env, "done", "retro", "--smooth", "the diff", "--met", "sum: compared")
        self.assertRegex(report, "(?m)^Screen, a page: return 7 says nobody judged it: no browser here$")
        walk.finished(env, report)


class Solo(Closing):
    """A screen built without a brief: nobody is asked for a Judge line, so closing review and the report say so."""

    def built(self, *ux):
        env = self.env()
        self.ok(env.flow(*START, *SMALL, *(ux or UX), "--read", "engineering-workflow,ask-matt,ux-acceptance," + BODIES))
        self.ok(env.flow("done", "implement", *env.implemented()))
        (env.out / "wide.png").write_bytes(b"\x89PNG one")
        return env

    def judged(self, env, *lines, name="findings.md"):
        path = env.out / name
        path.write_text(review_text(env.git("rev-parse", "HEAD")) + "".join(f"{line}\n" for line in lines))
        return str(path)

    def reminders(self, out):
        return [line for line in out.splitlines()
                if line.startswith((NOBODY, IF_ANY, "The judge of this screen said fix"))]

    def first(self, report):
        lines = report.splitlines()
        at = next(n for n, line in enumerate(lines) if line.startswith("Look here first"))
        end = next(n for n in range(at + 1, len(lines)) if not lines[n].startswith("- "))
        return lines[at:end]

    def test_a_screen_nobody_judged_is_reminded_once_at_review_and_named_first_in_the_report(self):
        env = self.built()
        out = self.ok(env.flow("done", "review", "--findings", self.judged(env)))
        [said] = self.reminders(out)
        self.assertTrue(said.startswith(IF_ANY), said)
        for wanted in ("tools/look.py URL --out FOLDER", "team-lead/references/judges.md", "findings FILE",
                       "`Judge: none: no screen changed`", "the motion reviewer's", *[f"`{form}`" for form in THREE]):
            self.assertIn(wanted, said)
        self.assertIn(f"- {IF_ANY}", self.first(self.ok(self.finish(env))))

    def test_review_names_the_judge_line_before_it_closes(self):
        env = self.built()
        view = self.ok(env.flow())
        self.assertIn("step: review", view)
        self.assertIn("If a screen changed", view)
        for wanted in (*THREE, "Judge: none: no screen changed"):
            self.assertIn(wanted, view)
        self.ok(env.flow("findings", self.judged(env)))
        self.assertIn("Judge: NAME | accept | PICTURES", self.ok(env.flow()))
        self.assertNotIn("Judge:", self.ok(self.built("--ux", "n/a: no screen here").flow()))

    def test_work_that_changed_no_screen_says_so_and_nothing_is_left_to_look_at_first(self):
        env = self.built()
        self.ok(env.flow("done", "review", "--findings", self.judged(env)))
        self.ok(env.flow("findings", self.judged(env, "Judge: none: no screen changed", name="late.md")))
        self.assertEqual(self.reminders(self.ok(env.flow("done", "review"))), [])
        first = "\n".join(self.first(self.ok(self.finish(env))))
        self.assertNotRegex(first, "(?i)screen|judge")

    def followed(self, env, said):
        """A findings file written from the reminder's printed words alone, and its printed command run."""
        values = {"<commit>": env.git("rev-parse", "HEAD"), "<what was examined>": "the diff",
                  "WHY": "there is no browser here"}

        def filled(words):
            for blank, value in values.items():
                words = words.replace(blank, value)
            return words

        heads = [re.search(rf"'({name}: [^']+)'", said)[1] for name in ("Reviewed", "Reviewer")]
        spec = re.findall(r"'(Spec: [^']+)'", said)[-1]
        nothing = re.search(r"'(none: <[^']+)'", said)[1]
        axes = [f"{axis}\n{nothing}" for axis in (re.search(rf"'(## {name})'", said)[1] for name in ("Standards", "Spec"))]
        judge = re.search(r"`(Judge: none: WHY)`", said)[1]
        path = env.out / "followed.md"
        path.write_text(filled("\n".join([*heads, spec, *axes, judge])) + "\n")
        command = typed(next(part for part in re.findall(r"python3 \S+flow\.py [^,.;]*?findings FILE", said)))
        self.ok(env.flow(*[str(path) if word == "FILE" else word for word in command]))

    def test_following_the_reminder_word_for_word_works_the_first_time(self):
        for request in ((), ("--request", "request.md")):
            with self.subTest(request=request):
                env = self.env()
                self.ok(env.flow(*START, *SMALL, *UX, *request, "--read",
                                 "engineering-workflow,ask-matt,ux-acceptance," + BODIES))
                self.ok(env.flow("done", "implement", *env.implemented()))
                [said] = self.reminders(self.ok(env.flow("done", "review", "--findings", self.review_of(env))))
                self.followed(env, said)
                self.ok(env.flow("done", "review"))

    def review_of(self, env):
        return self.judged(env)

    def test_a_judge_line_in_the_findings_file_is_kept_and_reported(self):
        for line in ("Judge: a fresh sub-agent | accept | wide.png", "- Judge: a fresh sub-agent | accept | wide.png"):
            with self.subTest(line):
                env = self.built()
                out = self.ok(env.flow("done", "review", "--findings", self.judged(env, line)))
                self.assertEqual(self.reminders(out), [])
                (env.out / "wide.png").unlink()
                report = self.ok(self.finish(env))
                self.assertRegex(report, r"(?m)^Screen, as review-1\.md says: a fresh sub-agent judged it: accept "
                                         r"\(\S+/review-1/wide\.png\)$")
                self.assertNotIn(NOBODY, report)

    def test_a_judge_line_that_says_nobody_could_is_taken_and_named_first_with_the_reason(self):
        env = self.built()
        out = self.ok(env.flow("done", "review", "--findings", self.judged(env, "Judge: none: no browser here")))
        self.assertEqual(self.reminders(out), [])
        self.assertIn(f"- {NOBODY}: no browser here", self.first(self.ok(self.finish(env))))

    def test_a_judge_line_that_says_too_little_is_refused_as_in_a_return(self):
        env = self.built()
        for line, says in (("Judge: agent | accept | wide.png", "who built it"),
                           ("Judge: a sub-agent | accept", "names no picture")):
            with self.subTest(line):
                refused = env.flow("done", "review", "--findings", self.judged(env, line))
                self.assertEqual(refused.returncode, 1, refused.stdout)
                self.assertIn(says, refused.stderr)
                self.assertIn("take the Judge: line out", refused.stderr)
                for form in THREE:
                    self.assertIn(f"`{form}`", refused.stderr)

    def test_the_word_agent_in_a_name_is_not_the_builder_nobody_named(self):
        env = self.built()
        self.ok(env.flow("done", "review", "--findings", self.judged(env, "Judge: a fresh agent | accept | wide.png")))
        self.assertIn("a fresh agent judged it: accept", self.ok(self.finish(env)))

    def test_a_bare_none_and_a_self_review_are_taken_and_reminded(self):
        for line, why in (("Judge: none", "no reason given"), ("Judge: `nobody`", "no reason given"),
                          ("Judge: self | accept | wide.png", "self-review only")):
            with self.subTest(line):
                env = self.built()
                [said] = self.reminders(self.ok(env.flow("done", "review", "--findings", self.judged(env, line))))
                self.assertTrue(said.startswith((NOBODY, IF_ANY)), said)
                self.assertIn(why, "\n".join(self.first(self.ok(self.finish(env)))))

    def test_a_verdict_got_after_the_review_closed_is_still_taken(self):
        env = self.built()
        self.ok(env.flow("done", "review", "--findings", self.judged(env)))
        self.ok(env.flow("findings", self.judged(env, "Judge: a sub-agent | accept | wide.png", name="late.md")))
        self.assertEqual(self.reminders(self.ok(env.flow("done", "review"))), [])
        self.assertNotIn(NOBODY, self.ok(self.finish(env)))

    def test_a_fix_verdict_is_reminded_of_a_second_look_until_one_is_written(self):
        env = self.built()
        fix = "Judge: a sub-agent | fix | wide.png | the total is cut off"
        [said] = self.reminders(self.ok(env.flow("done", "review", "--findings", self.judged(env, fix))))
        self.assertIn("the total is cut off", said)
        for form in THREE:
            self.assertIn(f"`{form}`", said)
        self.ok(env.flow("findings", self.judged(env, "Judge: a sub-agent | accept | wide.png", name="again.md")))
        self.assertEqual(self.reminders(self.ok(env.flow("done", "review"))), [])

    def test_a_solo_fix_verdict_stands_under_look_here_first_after_a_second_one_too(self):
        env = self.built()
        fix = "Judge: a sub-agent | fix | wide.png | the total is cut off"
        self.ok(env.flow("done", "review", "--findings", self.judged(env, fix)))
        again = fix.replace("cut off", "too small")
        self.ok(env.flow("findings", self.judged(env, again, name="again.md")))
        self.assertEqual(self.reminders(self.ok(env.flow("done", "review"))), [])
        first = self.first(self.ok(self.finish(env)))
        self.assertIn("- The judge of the screen said fix, still open: the total is too small", first)

    def test_a_build_with_no_screen_says_nothing(self):
        env = self.built("--ux", "n/a: no screen here")
        out = self.ok(env.flow("done", "review", "--findings", self.judged(env)))
        self.assertEqual(self.reminders(out), [])
        self.assertNotIn(NOBODY, self.ok(self.finish(env)))


class Offers(Closing):
    """Design is offered while it can still change the screen, however full the view is."""

    def started(self, *flags):
        env = self.env()
        self.ok(env.flow(*START, *flags, "--read", "engineering-workflow,ask-matt,ux-acceptance," + BODIES))
        return env

    def full(self, env):
        env.record.write_text(env.record.read_text() + "\n## Waiting on you\n" + ("w" * 120 + "\n") * 30)
        view = self.ok(env.flow())
        self.assertLessEqual(env.words(view), 1500, view)
        return view

    def test_grilling_offers_the_design_skill_and_the_direction_round_however_full_the_view_is(self):
        env = self.started(*UX)
        view = self.full(env)
        self.assertIn("step: grilling", view)
        for wanted in ("frontend-design", ROUND, "Next: "):
            self.assertIn(wanted, view)
        self.assertEqual(view.count("a screen changes: frontend-design"), 1, view)

    def test_implement_offers_the_design_skill_however_full_the_view_is(self):
        env = self.started(*SMALL, *UX)
        view = self.full(env)
        self.assertIn("step: implement", view)
        # A build with `--single` never passes grilling, so the round is offered here too.
        self.assertIn("a screen changes: frontend-design", view)
        self.assertIn(ROUND, view)

    def test_where_no_screen_was_declared_no_design_is_offered(self):
        for flags in ((), ("--ux", "n/a: a script's exit code")):
            with self.subTest(flags=flags):
                view = self.ok(self.started(*flags).flow())
                self.assertRegex(view, r"(?m)^Offers: if a question needs a runnable answer: prototype")
                self.assertNotIn("frontend-design", view)
                self.assertNotIn("direction round", view)

    def test_an_implementer_brief_without_a_screen_asks_one_question_when_a_journey_changes(self):
        work = ("--goal", "make add return the sum", "--done", "sum: python3 test_calc.py", "--stop", "Stop.")
        env = self.started(*SMALL, *UX)
        asked = [line for line in self.ok(env.flow("brief", "7", "--role", "implementer", *work)).splitlines()
                 if line.endswith("?") or "--screen" in line]
        self.assertEqual(len(asked), 1, asked)
        self.assertIn("Does this work finish a screen?", asked[0])
        for number, extra in (("8", ("--screen", "the sum")), ("8.2", ())):
            self.assertNotIn("finish a screen?", self.ok(env.flow("brief", number, "--role", "implementer", *work, *extra)))
        self.assertNotIn("finish a screen?", self.ok(env.flow("brief", "9", "--role", "researcher", *work)))
        plain = self.started(*SMALL)
        self.assertNotIn("finish a screen?", self.ok(plain.flow("brief", "7", "--role", "implementer", *work)))


if __name__ == "__main__":
    unittest.main()
