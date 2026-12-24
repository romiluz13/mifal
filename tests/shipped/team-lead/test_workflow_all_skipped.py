"""What a run record's saved output says about a run whose tests were all skipped."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_workflow_contracts import SCRIPT

SKIPPED = "every test was skipped"
ONE_SKIP = "import unittest\nclass A(unittest.TestCase):\n    @unittest.skip('why')\n    def test_a(self): pass\n"
CLASS_SKIP = ("import unittest\nclass A(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n"
              "        raise unittest.SkipTest('why')\n    def test_a(self): pass\n")
ONE_PASS = "class B(unittest.TestCase):\n    def test_b(self): pass\n"
EXPECTED = "class C(unittest.TestCase):\n    @unittest.expectedFailure\n    def test_c(self): self.fail()\n"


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
    "beside a cached go package": "1 skipped in 0.02s\nok  \texample.invalid/pkg\t(cached)\n",
}
UNKNOWN = {
    "nothing": "",
    "go": "ok  \texample.invalid/pkg\t0.004s\n",
    "a linter": "2 warnings in 1.20s\n",
    "phpunit": "OK, but some tests were skipped!\nTests: 1, Assertions: 0, Skipped: 1.\n",
    "prose": "every test was skipped\n3 skipped\n",
}


def validator():
    spec = importlib.util.spec_from_file_location("validator_all_skipped", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class AllSkippedTests(unittest.TestCase):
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

    def test_a_unittest_run_with_every_test_skipped_says_so_and_stays_passed(self):
        for name, source in (("test", ONE_SKIP), ("class", CLASS_SKIP), ("both", ONE_SKIP + CLASS_SKIP[16:].replace("A(", "D("))):
            for flags in ((), ("-v",)):
                with self.subTest(skipped=name, flags=flags):
                    record = self.unittest_run(source, *flags)
                    self.assertEqual(record["outcome"], "passed")
                    self.assertEqual(self.vc.every_test_skipped(record), SKIPPED)

    def test_a_unittest_run_with_one_test_that_ran_says_nothing(self):
        for name, source in (("beside a skipped test", ONE_SKIP + ONE_PASS),
                             ("beside a skipped class", CLASS_SKIP + ONE_PASS),
                             ("expected failure", ONE_SKIP + EXPECTED),
                             ("no skip", "import unittest\n" + ONE_PASS)):
            for flags in ((), ("-v",), ("-q",)):
                with self.subTest(ran=name, flags=flags):
                    self.assertEqual(self.vc.every_test_skipped(self.unittest_run(source, *flags)), "")

    def test_a_known_runner_whose_tests_were_all_skipped_says_so(self):
        for name, text in NONE_RAN.items():
            with self.subTest(runner=name):
                stream = "stderr" if name.startswith("jest") else "stdout"
                self.assertEqual(self.vc.every_test_skipped(self.printed(**{stream: text})), SKIPPED)

    def test_one_test_that_ran_or_an_unknown_runner_says_nothing(self):
        for name, text in {**ONE_RAN, **{f"unknown: {name}": text for name, text in UNKNOWN.items()}}.items():
            with self.subTest(runner=name):
                self.assertEqual(self.vc.every_test_skipped(self.printed(text)), "")

    def test_a_run_that_did_not_pass_says_nothing(self):
        self.assertEqual(self.vc.every_test_skipped(self.printed(NONE_RAN["pytest"], status=5)), "")

    def test_a_saved_stream_that_is_gone_or_changed_says_nothing(self):
        for change in (Path.unlink, lambda path: path.write_text(NONE_RAN["cargo"])):
            record = self.printed(NONE_RAN["pytest"])
            change(Path(record["stdout"]["path"]))
            self.assertEqual(self.vc.every_test_skipped(record), "")


if __name__ == "__main__":
    unittest.main()
