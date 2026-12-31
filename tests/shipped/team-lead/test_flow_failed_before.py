"""Tests that failed before the work: recorded when the agent gives that run, never required, and named in the report."""
import subprocess
import sys
import unittest
from pathlib import Path

from flow_env import Env
from flow_routes import BUG, Routes
from flow_ticket_env import WORK, Tickets

OLD = ("import unittest\n\n\nclass Old(unittest.TestCase):\n    def test_old_rounding(self):\n"
       "        self.assertEqual(round(2.5), 3)\n")
SUITE = [sys.executable, "-B", "-m", "unittest", "test_old"]
SAID = "Failed before the work began: `"


ASK = "Run the repository's own check now, before the first edit"


class BeforeTheFirstEdit(Routes):
    def test_start_says_it_for_a_build_and_a_bug_fix(self):
        for route in ("build", "debug"):
            with self.subTest(route=route):
                [line] = [x for x in self.start(self.env(), route).splitlines() if ASK in x]
                self.assertIn("--failed-before", line)

    def test_start_says_nothing_where_nothing_is_edited(self):
        for route, extra in (("review", ("--base", "HEAD~1")), ("plan", ()), ("research", ())):
            with self.subTest(route=route):
                env = self.env()
                env.write("calc.py", "def add(a, b):\n    return a - b\n")
                env.commit("something to review")
                self.assertNotIn(ASK, self.start(env, route, *extra))

    def test_a_ticket_worker_is_asked_and_may_leave_the_line_as_it_is(self):
        build = Tickets(self, count=1)
        brief = build.brief(7, "01").read_text(encoding="utf-8")
        self.assertIn("before your first edit", brief)
        self.assertIn("\n- Failed before: <", brief)
        self.assertIn("--failed-before", brief)
        proof = build.build(7, 1)
        proof["Findings"] = build.findings(7, build.env.tmp / "wt-7")
        build.fill(7, proof)
        self.assertIn("- Failed before: <", build.brief_path(7).read_text(encoding="utf-8"))
        build.ok("accept", "7")
        [event] = build.events("accept")
        self.assertFalse(any(note.startswith("failed before") for note in event["notes"]), event["notes"])


class FailedBefore(Routes):
    def building(self, *extra):
        env = self.env()
        env.write("test_old.py", OLD)
        env.commit("a test that already fails")
        self.start(env, "build", "--single", "one function", "--stated", "make add return the sum", "--source",
                   str(env.repo / "request.md"), *extra)
        self.have(env, "implement", "tdd")
        return env

    def closed(self, env):
        self.have(env, "code-review", "retro", "writing-for-agents")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        return self.ok(env, "done", "retro", "--smooth", "the diff", "--met", f"sum: {env.repo / '.mifal' / 'check.json'}")

    def test_the_report_names_the_tests_that_failed_before_the_work(self):
        env = self.building()
        old = env.run("before", *SUITE)
        self.ok(env, "done", "implement", *env.implemented(), "--failed-before", old)
        report = self.closed(env)
        [line] = [line for line in report.splitlines() if line.startswith(SAID)]
        self.assertIn("-m unittest test_old` at ", line)
        self.assertIn("test_old_rounding (test_old.Old", line)

    def test_it_is_never_required(self):
        env = self.building()
        self.ok(env, "done", "implement", *env.implemented())
        self.assertNotIn("Failed before the work", self.closed(env))

    def test_a_run_that_is_not_of_the_start_is_refused(self):
        env = self.building()
        passed = env.run("passed", sys.executable, "-B", "-c", "pass")
        env.write("calc.py", "def add(a, b):\n    return None\n")
        changed = env.run("changed", *SUITE)
        env.git("checkout", "-q", "calc.py")
        runs = env.implemented()
        self.no(env, "--failed-before passed", "done", "implement", *runs, "--failed-before", passed)
        self.no(env, "--failed-before did not run on the content the work started from", "done", "implement", *runs,
                "--failed-before", changed)
        after = env.run("after", *SUITE)
        self.no(env, "--failed-before did not run on the content the work started from", "done", "implement", *runs,
                "--failed-before", after)

    def test_a_bug_fix_records_them_too(self):
        env = self.env()
        env.write("test_old.py", OLD)
        env.commit("a test that already fails")
        self.start(env, "debug")
        self.have(env, "diagnosing-bugs")
        old = env.run("before", *SUITE)
        self.ok(env, "done", "reproduce", "--red", env.run("bug", *BUG))
        self.ok(env, *self.guessed(env), "--hard-to-reverse", "no")
        self.have(env, "tdd")
        out = self.ok(env, "done", "diagnose", *self.fixing(env), "--failed-before", old)
        self.assertNotIn("refused", out)
        self.assertIn("test_old_rounding", env.text())

    def test_a_ticket_return_records_them_in_the_tickets_line(self):
        build = Tickets(self, count=1)
        build.brief(7, "01")
        repo = build.worktree(7)
        old = build.run(7, "before", [sys.executable, "-B", "-c",
                                      "print('--- FAIL: TestOld (0.00s)'); raise SystemExit(1)"], repo)
        proof = build.build(7, 1, repo)
        proof["Findings"] = build.findings(7, repo)
        proof["Failed before"] = old
        build.fill(7, proof)
        build.ok("accept", "7")
        [event] = build.events("accept")
        self.assertTrue(any("TestOld" in note and note.startswith("failed before the work began") for note in event["notes"]),
                        event["notes"])

    def test_a_return_that_names_two_runs_is_refused(self):
        build = Tickets(self, count=1)
        build.brief(7, "01")
        repo = build.worktree(7)
        old = build.run(7, "before", SUITE[:2] + ["-c", "raise SystemExit(1)"], repo)
        proof = build.build(7, 1, repo)
        proof["Findings"] = build.findings(7, repo)
        proof["Failed before"] = old
        path = build.fill(7, proof)
        path.write_text(path.read_text() + f"- Failed before: {old}\n")
        build.refused("the return names more than one 'Failed before'", "accept", "7")


class AgreedCheck(Routes):
    building, closed = FailedBefore.building, FailedBefore.closed
    OFF = "Implement closed on `"

    def test_the_report_says_when_implement_closed_on_another_command(self):
        env = self.building("--check", "make check")
        self.ok(env, "done", "implement", *env.implemented())
        report = self.closed(env)
        first = report.split("Look here first:")[1].split("\n\n")[0]
        [line] = [line for line in first.splitlines() if self.OFF in line]
        self.assertIn("test_calc.py`, another command than the agreed check `make check`", line)

    def test_the_agreed_check_itself_is_not_reported(self):
        env = self.building("--check", f"{Path(sys.executable).name} -B test_calc.py")
        self.ok(env, "done", "implement", *env.implemented())
        self.assertNotIn(self.OFF, self.closed(env))

    def test_it_is_named_before_the_first_edit(self):
        [line] = [x for x in self.start(self.env(), "build", "--check", "make check").splitlines() if ASK in x]
        self.assertIn("`make check`", line)
        build = Tickets(self, count=1)
        path = build.record
        path.write_text(path.read_text().replace('"event": "start", ', '"event": "start", "check": "make check", ', 1))
        self.assertIn("(`make check`) before your first edit", build.brief(7, "01").read_text(encoding="utf-8"))

    def test_the_lead_may_name_a_smaller_check_for_before_the_first_edit(self):
        build = Tickets(self, count=2)
        hint = "--start-check CMD names a smaller one: remove "
        self.assertNotIn(hint, build.ok("brief", "7", "--role", "implementer", *WORK, "--ticket", "01",
                                               "--start-check", "make quick"))
        text = build.brief_path(7).read_text(encoding="utf-8")
        self.assertIn(hint, build.ok("brief", "9", "--role", "implementer", *WORK, "--ticket", "02"))
        self.assertIn("Run `make quick` before your first edit", text)
        self.assertNotIn("Run the repository's own check", text)
        self.assertIn("the repository's own check at your final commit", text)
        for role, value, why in (("implementer", " ", "--start-check needs one non-empty line"),
                                 ("researcher", "make quick", "--start-check is the implementer's")):
            with self.subTest(role=role):
                refused = build.flow("brief", "8", "--role", role, "--goal", "g", "--done", "a: b", "--stop", "s",
                                     "--start-check", value)
                self.assertEqual(refused.returncode, 1, refused.stdout)
                self.assertIn(why, refused.stderr)

    def test_a_blank_is_no_check(self):
        for check in ("", "CHECK", "a\nb"):
            with self.subTest(check=check):
                env = self.env()
                self.no(env, "--check", "start", "build", "--goal", "add returns the sum", "--done",
                        "sum: python3 test_calc.py", "--check", check, "--read", "engineering-workflow,ask-matt")


class SameFailureAfterTwoTries(unittest.TestCase):
    SAY = ("Same failure after two tries: change the approach or the brief, unless these tests failed before your "
           "work.")

    def setUp(self):
        self.env = Env()
        self.addCleanup(self.env.close)
        self.env.write("test_old.py", OLD)
        self.env.commit("a test that fails")
        self.number = 0

    def said(self, out=None, argv=SUITE):
        self.number += 1
        path = (out or self.env.out) / f"run-{self.number}.json"
        done = subprocess.run([sys.executable, "-B", str(self.env.scripts / "validate_contracts.py"), "run", "--out",
                               str(path), "--", *argv], cwd=self.env.repo, capture_output=True, text=True,
                              env=self.env.environment)
        self.assertIn("ok: run record", done.stdout, done.stderr)
        return self.SAY in done.stdout

    def edit(self, n):
        self.env.write("calc.py", f"def add(a, b):\n    return {n}\n")

    def test_it_is_said_once_on_the_third_content_the_start_and_two_tries(self):
        self.assertEqual([self.said(), self.said()], [False, False])
        self.edit(1)
        self.assertEqual([self.said(), self.said()], [False, False])
        self.edit(2)
        self.assertTrue(self.said())
        self.assertFalse(self.said())
        self.edit(3)
        self.assertFalse(self.said())

    def test_content_seen_before_counts_once(self):
        self.edit(1)
        self.assertFalse(self.said())
        self.env.commit("the same bytes")
        self.assertFalse(self.said())
        self.edit(2)
        self.assertFalse(self.said())
        self.edit(1)
        self.assertFalse(self.said())
        self.edit(3)
        self.assertTrue(self.said())

    def test_a_pass_or_another_failing_name_starts_again(self):
        for name, broken in (("another name", OLD.replace("test_old_rounding", "test_other")),
                             ("a pass", OLD.replace("3)", "2)"))):
            with self.subTest(name):
                self.env.write("test_old.py", OLD)
                self.edit(1)
                self.said()
                self.edit(2)
                self.said()
                self.env.write("test_old.py", broken)
                self.assertFalse(self.said())
                self.env.write("test_old.py", OLD)
                self.edit(3)
                self.assertFalse(self.said())
                self.edit(4)
                self.assertFalse(self.said())

    def test_the_records_own_folder_is_not_content(self):
        runs = self.env.repo / ".team" / "runs"
        runs.mkdir(parents=True)
        (runs / ".gitignore").write_text("*\n", encoding="utf-8")
        self.env.write(".team/state.md", "one\n")
        self.assertFalse(self.said(runs))
        self.env.write(".team/state.md", "two\n")
        self.assertFalse(self.said(runs))
        self.env.write(".team/state.md", "three\n")
        self.assertFalse(self.said(runs))


if __name__ == "__main__":
    unittest.main()
