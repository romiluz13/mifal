"""What is quoted of a passed run whose known test summaries report no test that ran. A quote, never a verdict."""
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from test_workflow_contracts import SCRIPT

ONLY = "the only test summary flow knows in it says: "
ONE_SKIP = "import unittest\nclass A(unittest.TestCase):\n    @unittest.skip('why')\n    def test_a(self): pass\n"
CLASS_SKIP = ("import unittest\nclass A(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n"
              "        raise unittest.SkipTest('why')\n    def test_a(self): pass\n")
ONE_PASS = "class B(unittest.TestCase):\n    def test_b(self): pass\n"
EXPECTED = "class C(unittest.TestCase):\n    @unittest.expectedFailure\n    def test_c(self): self.fail()\n"
SUBTESTS = ("import unittest\nclass A(unittest.TestCase):\n    def test_a(self):\n        for n in range(5):\n"
            "            with self.subTest(n=n):\n                if n == 2: self.skipTest('why')\n")


def node(tests, passed, skipped, todo=0, mark="\u2139"):
    counts = (("tests", tests), ("suites", 0), ("pass", passed), ("fail", 0), ("cancelled", 0), ("skipped", skipped),
              ("todo", todo), ("duration_ms", "206.68124"))
    return "".join(f"{mark} {name} {count}\n" for name, count in counts)


def cargo(passed, ignored, filtered=0):
    return (f"\ntest result: ok. {passed} passed; 0 failed; {ignored} ignored; 0 measured; {filtered} filtered out; "
            "finished in 0.00s\n\n")


def jest(tests):
    return f"Test Suites: 1 skipped, 0 of 1 total\nTests:       {tests}\nSnapshots:   0 total\nTime:        0.94 s\n"


def vitest(tests):
    return f" Test Files  1 skipped (1)\n      Tests  {tests}\n   Start at  15:04:31\n   Duration  662ms\n"


# The forms come from real runs of pytest 8.4, node 26, jest 30, vitest 5 and cargo 1.100, cut to their summaries.
NONE_RAN = {
    "pytest": "test_a.py s    [100%]\n\n============================== 1 skipped in 0.02s ==============================\n",
    "pytest -q": "s     [100%]\n1 skipped in 0.02s\n",
    "pytest, some deselected": "=================== 2 skipped, 1 deselected, 1 warning in 65.02s (0:01:05) ===================\n",
    "pytest in color": "\x1b[33m======= \x1b[33m\x1b[1m1 skipped\x1b[0m\x1b[33m in 0.01s\x1b[0m\x1b[33m =======\x1b[0m\n",
    "node": node(1, 0, 1),
    "node, tap": node(1, 0, 1, mark="#"),
    "node, a skipped suite": node(0, 0, 0),
    "jest": jest("1 skipped, 1 total"),
    "jest, a test still to write": jest("1 skipped, 1 todo, 2 total"),
    "jest, no file": "No tests found, exiting with code 0\n",
    "vitest": vitest("1 skipped (1)"),
    "vitest, a test still to write": vitest("1 skipped | 1 todo (2)"),
    "vitest, no file": "\nNo test files found, exiting with code 0\n",
    "cargo": cargo(0, 1) + cargo(0, 0),
    "cargo, a filter that matches nothing": cargo(0, 0, 2),
    "windows line ends": "Tests:       1 skipped, 1 total\r\n",
}
QUOTES = {
    "pytest": ONLY + "1 skipped in 0.02s",
    "pytest in color": ONLY + "1 skipped in 0.01s",
    "node": ONLY + "tests 1, suites 0, pass 0, fail 0, cancelled 0, skipped 1",
    "jest": ONLY + "Tests: 1 skipped, 1 total",
    "vitest": ONLY + "Tests 1 skipped (1)",
    "vitest, no file": ONLY + "No test files found, exiting with code 0",
    "cargo": "the test summaries flow knows in it say: "
             "test result: ok. 0 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.00s / "
             "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s",
}
ONE_RAN = {
    "pytest": "========================= 1 passed, 1 skipped in 0.01s =========================\n",
    "pytest, expected failure": "======================== 1 skipped, 1 xfailed in 0.05s =========================\n",
    "pytest, subtests": "================= 1 skipped, 2 subtests passed in 0.05s ==================\n",
    "node": node(2, 1, 1),
    "node, a todo test runs": node(1, 0, 0, todo=1),
    "jest": jest("1 skipped, 1 passed, 2 total"),
    "vitest": vitest("1 passed | 1 skipped (2)"),
    "cargo": cargo(1, 1) + cargo(0, 0),
    "two runners": "1 skipped in 0.02s\n" + cargo(3, 0),
    "beside a go package": "1 skipped in 0.02s\nok  \texample.invalid/pkg\t0.004s\n",
    "after a line redrawn in place": "1 skipped in 0.02s\nrunning\r3 passed in 0.10s\n",
    "after a cleared line": "1 skipped in 0.02s\n\x1b[K3 passed in 0.10s\n",
    "beside a cached go package": "1 skipped in 0.02s\nok  \texample.invalid/pkg\t(cached)\n",
}
UNKNOWN = {
    "nothing": "",
    "go": "ok  \texample.invalid/pkg\t0.004s\n",
    "a linter": "2 warnings in 1.20s\n",
    "phpunit": "OK, but some tests were skipped!\nTests: 1, Assertions: 0, Skipped: 1.\n",
    "prose": "every test was skipped\n3 skipped\n",
}
# Passing runs of runners flow does not know, beside a summary it does.
PASSED_ELSEWHERE = {
    "nextest, then cargo test --doc": "     Summary [   0.009s] 1 test run: 1 passed, 0 skipped\n" + cargo(0, 0),
    "a cargo test with its own harness": cargo(0, 0) + "own harness: 3 checks passed\n" + cargo(0, 0),
    "playwright": vitest("1 skipped (1)") + "Running 1 test using 1 worker\n  1 passed (900ms)\n",
    "playwright after no file": "No test files found, exiting with code 0\n  1 passed (929ms)\n",
    "mocha": vitest("1 skipped (1)") + "  1 passing (5ms)\n",
    "bun": vitest("1 skipped (1)") + " 1 pass\n 0 fail\nRan 1 test across 1 file. [28.00ms]\n",
    "go test -json": vitest("1 skipped (1)") + '{"Action":"pass","Package":"example.invalid/g","Test":"TestA"}\n',
}


def validator():
    spec = importlib.util.spec_from_file_location("validator_test_summaries", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class QuietSummaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vc = validator()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        for args in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q",
                                      "--allow-empty", "-m", "start"]):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        self.count = 0

    def record(self, *argv):
        self.count += 1
        out = self.root / f"run-{self.count}.json"
        subprocess.run([sys.executable, "-B", str(SCRIPT), "run", "--out", str(out), "--", *argv], cwd=self.repo,
                       capture_output=True, timeout=60)
        return json.loads(out.read_text())

    def unittest_run(self, source, *flags):
        (self.repo / "case.py").write_text(source)
        return self.record(sys.executable, "-B", "-m", "unittest", *flags, "case")

    def printed(self, stdout="", stderr="", status=0):
        code = "import sys; sys.stdout.write(sys.argv[1]); sys.stderr.write(sys.argv[2]); sys.exit(int(sys.argv[3]))"
        return self.record(sys.executable, "-X", "utf8", "-c", code, stdout, stderr, str(status))

    def quote(self, record):
        return self.vc.quiet_summaries(record)

    def test_a_unittest_run_with_no_test_that_ran_is_quoted_and_stays_passed(self):
        for name, source, ran in (("test", ONE_SKIP, 1), ("both", ONE_SKIP + CLASS_SKIP[16:].replace("A(", "D("), 1)):
            for flags in ((), ("-v",), ("-q",)):
                with self.subTest(skipped=name, flags=flags):
                    record = self.unittest_run(source, *flags)
                    self.assertEqual(record["outcome"], "passed")
                    self.assertRegex(self.quote(record), rf"^{ONLY}Ran {ran} tests? in [\d.]+s, OK \(skipped=\d\)$")

    def test_a_unittest_run_with_more_tests_than_skips_is_not_quoted(self):
        for name, source in (("beside a skipped test", ONE_SKIP + ONE_PASS),
                             ("expected failure", ONE_SKIP + EXPECTED),
                             ("no skip", "import unittest\n" + ONE_PASS)):
            for flags in ((), ("-v",), ("-q",)):
                with self.subTest(ran=name, flags=flags):
                    self.assertEqual(self.quote(self.unittest_run(source, *flags)), "")

    def test_where_tests_passed_that_the_summary_does_not_count_the_quote_is_still_the_summarys_own_words(self):
        for name, source in (("subtests", SUBTESTS), ("a skipped class beside a pass", CLASS_SKIP + ONE_PASS)):
            with self.subTest(name):
                record = self.unittest_run(source)
                said = self.quote(record)
                self.assertRegex(said, rf"^{ONLY}Ran 1 test in [\d.]+s, OK \(skipped=1\)$")
                self.assertIn(said.rpartition(", ")[2], Path(record["stderr"]["path"]).read_text())

    def test_a_known_runners_summary_with_no_test_that_ran_is_quoted(self):
        for name, text in NONE_RAN.items():
            with self.subTest(runner=name):
                stream = "stderr" if name.startswith("jest") else "stdout"
                said = self.quote(self.printed(**{stream: text}))
                self.assertRegex(said, "^the (only test summary|test summaries) flow knows in it says?: ")
                self.assertEqual(said, QUOTES.get(name, said))

    def test_what_an_unknown_runner_did_is_never_denied(self):
        for name, text in PASSED_ELSEWHERE.items():
            with self.subTest(name):
                said = self.quote(self.printed(text))
                self.assertIn("flow knows", said)
                self.assertNotIn("every test", said)

    def test_one_test_that_ran_or_an_unknown_runner_alone_is_not_quoted(self):
        for name, text in {**ONE_RAN, **{f"unknown: {name}": text for name, text in UNKNOWN.items()}}.items():
            with self.subTest(runner=name):
                self.assertEqual(self.quote(self.printed(text)), "")

    def test_many_summaries_are_cut_to_three(self):
        said = self.quote(self.printed("".join(cargo(0, n) for n in range(1, 6))))
        self.assertEqual(said.count("test result"), 3)
        self.assertTrue(said.endswith(" / and 2 more"), said)

    def test_a_long_output_is_not_read_and_a_long_line_costs_little(self):
        record = self.printed(NONE_RAN["pytest"])
        with open(record["stdout"]["path"], "ab") as out:
            out.write(b"x\n" * 4_000_000)
        record["stdout"]["sha256"] = hashlib.sha256(Path(record["stdout"]["path"]).read_bytes()).hexdigest()
        self.assertEqual(self.quote(record), "")
        for piece in (" ... skipped '", "1 skipped, ", "1", "= ", "ok ", "\u2139 tests 1\n", "Tests 1 skipped | "):
            with self.subTest(piece):
                started = time.process_time()
                self.vc.test_summaries(piece * (400_000 // len(piece)))
                self.assertLess(time.process_time() - started, 2)

    def test_a_run_that_did_not_pass_says_nothing(self):
        self.assertEqual(self.quote(self.printed(NONE_RAN["pytest"], status=5)), "")

    def test_a_saved_stream_that_is_gone_or_changed_says_nothing(self):
        for change in (Path.unlink, lambda path: path.write_text(NONE_RAN["cargo"])):
            record = self.printed(NONE_RAN["pytest"])
            change(Path(record["stdout"]["path"]))
            self.assertEqual(self.quote(record), "")


if __name__ == "__main__":
    unittest.main()
