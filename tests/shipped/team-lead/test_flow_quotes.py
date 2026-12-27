"""A run whose known summaries show no test that ran is quoted when implement or a ticket closes and in the report,
beside the run, and nothing refuses it. One line at the review of a fix asks where else its cause lies."""
import sys
import unittest

import test_flow_routes as routes
from flow_routes import digest
from flow_ticket_env import Tickets
from test_flow_close import Closing, subprocess_gate

SKIPPING = ("import os, unittest\nfrom calc import add\nclass A(unittest.TestCase):\n    def test_a(self):\n"
            "        if add(2, 3) == 5:\n            self.skipTest('why')\n        self.fail()\nunittest.main()\n")
SAID = r"the only test summary flow knows in it says: Ran 1 test in [\d.]+s, OK \(skipped=1\)"
ADVICE = "If nothing ran there, run it so that something does."


class Quotes(Closing):
    def test_a_build_whose_runs_skipped_everything_is_quoted_and_never_refused(self):
        env = self.env()
        env.write("test_calc.py", SKIPPING)
        env.commit("a test that skips once the code is right")
        self.opened(env)
        said = self.ok(env.flow("done", "implement", *env.implemented()))
        for name in ("green", "check"):
            self.assertRegex(said, rf"(?m)^The {name} run, `\S+ -B test_calc\.py`: {SAID}\. {ADVICE}$")
        self.assertNotIn("The red run", said)
        self.ok(env.flow("done", "review", "--findings", self.findings(env)))
        report = self.ok(self.finish(env))
        self.assertRegex(report, rf"(?m)^The green run, `\S+ -B test_calc\.py`: {SAID}$")
        self.assertRegex(report, rf"(?m)^Claim sum: passed, .*; {SAID}$")
        self.assertNotIn(ADVICE, report)
        self.assertNotIn("every test", report)
        self.assertEqual(subprocess_gate(env, self.done_record(env)).returncode, 0)

    def test_a_review_check_that_skipped_everything_is_quoted(self):
        env = self.built()
        self.ok(env.flow("findings", self.findings(env, "- F1 | calc.py:2 | negatives | wrong")))
        env.write("test_calc.py", SKIPPING)
        env.commit("F1")
        self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", "HEAD"))
        check = env.check_run("after")
        said = self.ok(env.flow("done", "review", "--no-rereview", "one line", "--check", check))
        self.assertRegex(said, rf"(?m)^The check run, .*: {SAID}\. {ADVICE}$")

    def test_a_tickets_runs_are_quoted_when_it_is_accepted_and_in_the_report(self):
        build = Tickets(self, count=1)
        build.brief(7, "01")
        repo = build.worktree(7)
        proof = build.build(7, 1, repo)
        proof["Check run"] = build.run(7, "skipped", [sys.executable, "-c", "print('1 skipped in 0.02s')"], repo)
        proof["Findings"] = build.findings(7, repo)
        build.fill(7, proof)
        quote = "the only test summary flow knows in it says: 1 skipped in 0.02s"
        said = build.ok("accept", "7")
        self.assertRegex(said, rf"(?m)^The check run, .*: {quote}\. {ADVICE}$")
        self.assertIn(quote, build.events("accept")[-1]["quotes"][0])


class OtherRoutes(unittest.TestCase):
    PRINTS = [sys.executable, "-c", "print('1 skipped in 0.02s')"]
    QUOTE = "the only test summary flow knows in it says: 1 skipped in 0.02s"

    def walk(self, base):
        walk = type("Walk", (base,), {})()
        self.addCleanup(walk.doCleanups)
        return walk, walk.env()

    PROVES = "Flow proves files, digests and order, not that anyone read or thought"

    def test_a_documents_check_and_claim_are_quoted(self):
        walk, env = self.walk(routes.Documents)
        result = walk.researched(env)
        walk.ok(env, "done", "review", "--findings", walk.findings(env, reviewed=digest(result)))
        said = walk.ok(env, "done", "verify", "--run", env.run("same", *self.PRINTS))
        self.assertRegex(said, rf"(?m)^The verify run, .*: {self.QUOTE}\. {ADVICE}$")
        report = walk.ok(env, "done", "report", "--met", "sum: " + env.run("claim", *self.PRINTS))
        self.assertRegex(report, rf"(?m)^The verify run, .*: {self.QUOTE}$")
        self.assertRegex(report, rf"(?m)^Claim sum: passed, .*; {self.QUOTE}$")
        self.assertIn(self.PROVES, report)
        walk.finished(env, report)

    def test_a_fixs_check_and_its_regression_are_quoted(self):
        walk, env = self.walk(routes.Debug)
        walk.diagnosed(env)
        walk.have(env, "tdd")
        env.write("test_add.py", "from calc import add\nassert add(2, 3) == 5\nprint('1 skipped in 0.02s')\n")
        test = [sys.executable, "-B", "test_add.py"]
        red = env.run("red", *test)
        env.fix_code()
        green = env.run("green", *test)
        env.commit("fix")
        said = walk.ok(env, "done", "diagnose", "--loop", env.run("loop", *routes.BUG), "--red", red, "--green", green,
                       "--check", env.run("check", *self.PRINTS), "--cause", "1")
        for name in ("green", "check"):
            self.assertRegex(said, rf"(?m)^The {name} run, .*: {self.QUOTE}\. {ADVICE}$")
        walk.have(env, "code-review")
        walk.ok(env, "done", "review", "--findings", walk.findings(env))
        said = walk.ok(env, "done", "regression", *walk.again(env))
        self.assertRegex(said, rf"(?m)^The regression green run, .*: {self.QUOTE}\. {ADVICE}$")
        walk.have(env, "retro", "writing-for-agents")
        report = walk.ok(env, "done", "retro", "--smooth", "the diff", "--met", "sum: compared")
        self.assertEqual(report.count(self.QUOTE), 3)
        self.assertIn(self.PROVES, report)
        walk.finished(env, report)


class SameShape(Closing):
    LINE = "Look for the same cause elsewhere in this repository, and say in the findings file where you looked"

    def test_the_review_of_a_fix_asks_where_else_the_cause_lies(self):
        env = self.built()
        self.assertNotIn(self.LINE, self.ok(env.flow()))
        self.ok(env.flow("findings", self.findings(env, "- F1 | calc.py:2 | negatives | wrong")))
        self.assertNotIn(self.LINE, self.ok(env.flow()))
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("F1")
        either = self.LINE.replace("file where", "file or the --no-rereview reason where")
        self.assertIn(either, self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", "HEAD")))
        self.assertIn(either, self.ok(env.flow()))

    def test_a_debug_is_the_review_of_a_fix_from_its_first_look(self):
        walk, env = OtherRoutes.walk(self, routes.Debug)
        walk.fixed(env)
        self.assertIn(self.LINE, walk.ok(env))
        walk.ok(env, "findings", walk.findings(env))
        self.assertNotIn(self.LINE, walk.ok(env))


if __name__ == "__main__":
    unittest.main()
