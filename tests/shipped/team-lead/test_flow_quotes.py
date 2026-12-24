"""A run whose known summaries show no test that ran is quoted when implement or a ticket closes and in the report,
beside the run, and nothing refuses it. One line at the review of a fix asks where else its cause lies."""
import sys
import unittest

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


class SameShape(Closing):
    LINE = "Look for the same cause elsewhere in this repository, and say in the findings file where you looked"

    def test_the_review_of_a_fix_asks_where_else_the_cause_lies(self):
        env = self.built()
        self.assertNotIn(self.LINE, self.ok(env.flow()))
        self.ok(env.flow("findings", self.findings(env, "- F1 | calc.py:2 | negatives | wrong")))
        self.assertNotIn(self.LINE, self.ok(env.flow()))
        env.write("calc.py", "def add(a, b):\n    return b + a\n")
        env.commit("F1")
        self.assertIn(self.LINE, self.ok(env.flow("rule", "F1", "upheld", "real", "--fix", "HEAD")))
        self.assertIn(self.LINE, self.ok(env.flow()))


if __name__ == "__main__":
    unittest.main()
