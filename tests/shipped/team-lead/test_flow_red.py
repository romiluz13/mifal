"""A red run that failed for a reason other than the missing behaviour is no proof, and every doubtful one is."""
import shutil
import sys
import unittest
from pathlib import Path

from flow_routes import Routes
from flow_ticket_env import Tickets

OUTPUTS = Path(__file__).resolve().parent / "runner_outputs"
# Prints a saved output of a real runner with this repository for /repo and exits as that runner did, until the code
# is fixed.
REPLAY = '''import os, sys
if "a + b" in open("calc.py").read():
    sys.exit(0)
lines, stream = open(sys.argv[1], encoding="utf-8").read().split("\\n"), None
for line in lines[1:]:
    if line.startswith("EXIT "):
        code = int(line[5:])
    elif line in ("--- stdout", "--- stderr"):
        stream = getattr(sys, line[4:])
    else:
        stream.write(line.replace("/repo/", os.getcwd() + "/") + "\\n")
sys.exit(code)
'''
# What the saved outputs name: a note or a refusal is about a file that is there.
NAMED = ("test_calc.py", "test_broken.py", "test_other.py", "calc.js", "calc.test.js", "calc.test.ts",
         "test_calc.js", "test_calc.mjs")

SYNTAX = ("pytest_syntax_in_test", "pytest_syntax_in_test_quiet", "pytest_indent_in_test", "jest_syntax_in_test",
          "vitest_syntax_in_test", "node_syntax_in_test", "node_syntax_in_module_test", "node_runner_syntax_in_test",
          "unittest39_syntax_in_discovery", "unittest_syntax_in_discovery", "unittest_syntax_in_module",
          "python_syntax_in_script", "python_tabs_in_script")
NO_TESTS = ("pytest_no_tests", "pytest_all_deselected", "pytest_no_such_file", "pytest_no_such_test",
            "jest_no_test_files", "jest_no_tests", "vitest_no_test_files", "vitest_no_tests", "unittest_no_tests",
            "pytest_no_tests_and_a_warning")
OTHER_FILE = ("pytest_syntax_in_source", "jest_syntax_in_source", "node_syntax_in_source", "unittest_syntax_in_source",
              "unittest39_syntax_in_source")
ACCEPTED = OTHER_FILE + (
    "pytest_missing_module", "pytest_missing_name", "pytest_assertion", "pytest_syntax_of_a_string",
    "jest_missing_module", "jest_assertion", "jest_typescript_export", "vitest_missing_module", "node_missing_module",
    "node_assertion", "node_thrown_syntax_error", "unittest_syntax_beside_a_failure", "unittest_setupclass_error",
    "python_syntax_of_a_string", "python_raised_syntax_error",
    # A broken file beside an honest failure, a failure as a test file loads, a second runner that failed.
    "unittest_errors_beside_a_broken_file", "unittest_missing_beside_a_broken_file",
    "node_runner_a_failure_beside_a_broken_file", "jest_error_while_loading", "two_runners_the_first_ran_none")


# An application that does not parse: the bug.
BROKEN = "def main(:\n    pass\n"


class Red(Routes):
    def replayed(self, env, fixture, name="bug"):
        return env.run(name, sys.executable, "-B", "replay.py", str(OUTPUTS / f"{fixture}.txt"))

    def debugging(self, files=()):
        env = self.env()
        env.write("replay.py", REPLAY)
        for name, text in files:
            env.write(name, text)
        for name in NAMED:
            if not (env.repo / name).exists():
                env.write(name, "\n")
        env.commit("what the outputs name")
        self.start(env, "debug")
        self.have(env, "diagnosing-bugs")
        return env

    def reproduce(self, env, run):
        """`done reproduce` of `run`, with the record put back as it was."""
        before = env.record.read_bytes()
        result = env.flow("done", "reproduce", "--red", run)
        env.record.write_bytes(before)
        return result

    def building(self):
        """A build up to implement: what takes a test written first."""
        env = self.env()
        env.write("replay.py", REPLAY)
        for name in NAMED:
            if not (env.repo / name).exists():
                env.write(name, "\n")
        env.commit("what the outputs name")
        self.start(env, "build", "--single", "one function", "--stated", "make add return the sum", "--source",
                   str(env.repo / "request.md"))
        self.have(env, "implement", "tdd")
        return env

    def fix(self, env):
        env.fix_code()
        env.commit("fix")
        return env.check_run()

    def implement(self, env, red, green, check):
        """`done implement` of these runs, with the record put back as it was."""
        before = env.record.read_bytes()
        result = env.flow("done", "implement", "--red", red, "--green", green, "--check", check)
        env.record.write_bytes(before)
        return result

    def judged(self, fixtures):
        """(fixture, what `done implement` said) with the output `fixture` as the red run of an honest fix."""
        env = self.building()
        reds = {name: self.replayed(env, name, f"red_{name}") for name in fixtures}
        check = self.fix(env)
        for name, red in reds.items():
            yield name, self.implement(env, red, self.replayed(env, name, f"green_{name}"), check)


class FalseReds(Red):
    """A test written first: it has to fail on the missing behaviour."""

    def test_a_syntax_error_in_the_test_file_is_no_red(self):
        for fixture, result in self.judged(SYNTAX):
            with self.subTest(fixture):
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("--red failed on a syntax error in the test file", result.stderr)

    def test_a_run_of_no_tests_that_names_no_missing_module_is_no_red(self):
        for fixture, result in self.judged(NO_TESTS):
            with self.subTest(fixture):
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("--red ran no tests and names no missing module", result.stderr)

    def test_every_real_or_doubtful_failure_is_accepted(self):
        for fixture, result in self.judged(ACCEPTED):
            with self.subTest(fixture):
                self.assertEqual(result.returncode, 0, result.stderr)

    def refused_as_the_test_file(self, name, text):
        env = self.building()
        env.write(name, text)
        red = env.run("red", sys.executable, "-B", name)
        env.write(name, "from calc import add\nassert add(1, 2) == 3\n")
        check = self.fix(env)
        result = self.implement(env, red, env.run("green", sys.executable, "-B", name), check)
        self.assertIn(f"--red failed on a syntax error in the test file {name}", result.stderr)

    def test_a_test_script_that_does_not_parse_is_no_red_when_it_really_runs(self):
        self.refused_as_the_test_file("test_calc.py", "from calc import add\nassert add(1, 2 == 3\n")

    def test_the_command_that_names_a_file_makes_it_the_test_file(self):
        self.refused_as_the_test_file("checks.py", "assert add(1, 2 == 3\n")

    def test_a_path_that_cannot_be_looked_up_is_a_doubt(self):
        env = self.building()
        (env.repo / "loop_a").symlink_to("loop_b")
        (env.repo / "loop_b").symlink_to("loop_a")
        for name, shown in (("a name too long", "'x' * 300 + '.py'"), ("a loop of links", "'loop_a'")):
            with self.subTest(name):
                env.write("calc.py", "def add(a, b):\n    return 0\n")
                env.write("printed.py", "import sys\nif 'a + b' not in open('calc.py').read():\n"
                          f"    sys.stderr.write('  File \"' + {shown} + '\", line 1\\nSyntaxError: bad\\n')\n"
                          "    sys.exit(1)\n")
                env.commit(f"print {name}")
                red = env.run("red", sys.executable, "-B", "printed.py", "loop_a")
                check = self.fix(env)
                result = self.implement(env, red, env.run("green", sys.executable, "-B", "printed.py", "loop_a"), check)
                self.assertEqual(result.returncode, 0, result.stderr)


class Reproduced(Red):
    """A reproduction: its failing command is the bug itself, so nothing about it is refused; the report says what was
    seen."""

    def report(self, env, run):
        """The report of a diagnosis alone, after `run` reproduced the bug."""
        self.ok(env, "done", "reproduce", "--red", run)
        self.ok(env, *self.guessed(env), "--hard-to-reverse", "no")
        self.ok(env, "done", "diagnose", "--diagnosis-only", "the owner fixes it", "--cause", "1")
        return self.ok(env, "done", "report", "--met", "sum: I read it")

    def test_every_output_that_is_no_red_for_a_test_reproduces_a_bug(self):
        env = self.debugging()
        for fixture in SYNTAX + NO_TESTS:
            with self.subTest(fixture):
                result = self.reproduce(env, self.replayed(env, fixture))
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_script_that_does_not_parse_is_reproduced_the_plain_way(self):
        for how in (("app.py",), ("-m", "py_compile", "app.py")):
            with self.subTest(how):
                env = self.debugging([("app.py", BROKEN)])
                report = self.report(env, env.run("bug", sys.executable, "-B", *how))
                self.assertIn("The run that reproduced the bug failed on a syntax error in app.py; it was accepted, so "
                              "check that this error is the bug", report)
                self.assertNotIn("test file", report)

    def test_a_runner_that_finds_no_test_is_reproduced_and_noted(self):
        env = self.debugging()
        report = self.report(env, self.replayed(env, "unittest_no_tests"))
        self.assertIn("The run that reproduced the bug ran no tests and names no missing module; it was accepted, so "
                      "check that this is the bug", report)

    def reproduced(self):
        """A debug record at diagnose, after `python3 app.py` reproduced that app.py does not parse; and that command."""
        env = self.debugging([("app.py", BROKEN), ("pkg/app.py", BROKEN)])
        bug = [sys.executable, "-B", "app.py"]
        self.ok(env, "done", "reproduce", "--red", env.run("bug", *bug))
        self.ok(env, *self.guessed(env), "--hard-to-reverse", "no")
        self.have(env, "tdd")
        return env, bug

    def test_the_bugs_own_command_is_the_red_run_of_its_fix(self):
        env, bug = self.reproduced()
        red = env.run("red", *bug)
        env.write("app.py", "def main():\n    pass\n")
        green = env.run("green", *bug)
        env.commit("fix")
        said = self.ok(env, "done", "diagnose", "--red", red, "--green", green, "--check", env.run("check", *bug),
                       "--cause", "1")
        # The reproduction said it, so this step does not say it again.
        self.assertNotIn("syntax error", said)

    def test_what_the_reproduction_said_of_another_file_is_not_said_again(self):
        env = self.debugging([("app.py", BROKEN), ("test_app.py", "import app\n")])
        test = [sys.executable, "-B", "test_app.py"]
        self.ok(env, "done", "reproduce", "--red", env.run("bug", *test))
        self.ok(env, *self.guessed(env), "--hard-to-reverse", "no")
        self.have(env, "tdd")
        red = env.run("red", *test)
        env.write("app.py", "\n")
        green = env.run("green", *test)
        env.commit("fix")
        said = self.ok(env, "done", "diagnose", "--red", red, "--green", green, "--check", env.run("check", *test),
                       "--cause", "1")
        self.assertNotIn("syntax error", said)

    def test_the_bugs_command_failing_on_what_the_reproduction_did_not_show_is_refused(self):
        raises = "def main():\n    raise ValueError\n"
        for name, files in (("another kind", [("app.py", raises), ("test_app.py", "import app\napp.main()\n")]),
                            ("another file", [("test_helper.py", BROKEN), ("test_app.py", "import test_helper\n")])):
            with self.subTest(name):
                env = self.debugging(files)
                test = [sys.executable, "-B", "test_app.py"]
                self.ok(env, "done", "reproduce", "--red", env.run("bug", *test))
                self.ok(env, *self.guessed(env), "--hard-to-reverse", "no")
                self.have(env, "tdd")
                env.write("test_app.py", "assert (\n")
                red = env.run("red", *test)
                env.write("test_app.py", "\n")
                env.write(files[0][0], "\n")
                green = env.run("green", *test)
                env.commit("fix")
                self.no(env, "--red failed on a syntax error in the test file test_app.py", "done", "diagnose", "--red",
                        red, "--green", green, "--check", env.run("check", *test), "--cause", "1")

    def test_another_command_on_a_broken_test_file_is_still_refused_at_diagnose(self):
        for name, file, folder in (("another command", "test_app.py", ""), ("another folder", "app.py", "pkg")):
            with self.subTest(name):
                env, bug = self.reproduced()
                if not folder:
                    env.write(file, "assert (\n")
                test, where = [sys.executable, "-B", file], env.repo / folder
                red = env.run("red", *test, repo=where)
                env.write("app.py", "def main():\n    pass\n")
                env.write(str(Path(folder) / file), "def main():\n    pass\n")
                green = env.run("green", *test, repo=where)
                env.commit("fix")
                self.no(env, f"--red failed on a syntax error in the test file {Path(folder) / file}", "done",
                        "diagnose", "--red", red, "--green", green, "--check", env.run("check", *bug), "--loop",
                        env.run("loop", *bug), "--cause", "1")

    def test_the_test_that_imports_the_broken_file_holds_its_fix(self):
        env = self.debugging([("app.py", BROKEN)])
        self.ok(env, "done", "reproduce", "--red", env.run("bug", sys.executable, "-B", "app.py"))
        self.ok(env, *self.guessed(env), "--hard-to-reverse", "no")
        self.have(env, "tdd")
        env.write("test_app.py", "import app\napp.main()\n")
        test = [sys.executable, "-B", "test_app.py"]
        red = env.run("red", *test)
        env.write("app.py", "def main():\n    pass\n")
        green = env.run("green", *test)
        env.commit("fix")
        self.ok(env, "done", "diagnose", "--red", red, "--green", green, "--check", env.run("check", *test), "--loop",
                env.run("loop", sys.executable, "-B", "app.py"), "--cause", "1")


class EveryPlace(Red):
    def test_implement_refuses_a_false_red(self):
        env = self.env()
        env.write("replay.py", REPLAY)
        env.commit("replay")
        self.start(env, "build", "--single", "one function", "--stated", "make add return the sum", "--source",
                   str(env.repo / "request.md"))
        self.have(env, "implement", "tdd")
        red = self.replayed(env, "unittest_no_tests", "red")
        env.fix_code()
        green = self.replayed(env, "unittest_no_tests", "green")
        env.commit("fix")
        self.no(env, "--red ran no tests", "done", "implement", "--red", red, "--green", green,
                "--check", env.check_run())

    def test_a_test_first_red_names_the_files_it_did_before(self):
        # Only a `cd` that opens the text moves the folder a test file is named from, so this run stays accepted.
        env = self.building()
        env.write("pkg/app.py", "def main(:\n    pass\n")
        test = ["bash", "-c", f"set -e; cd pkg; {sys.executable} -B app.py"]
        red = env.run("red", *test)
        env.write("pkg/app.py", "def main():\n    pass\n")
        check = self.fix(env)
        result = self.implement(env, red, env.run("green", *test), check)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_report_says_a_syntax_error_in_another_file_was_accepted(self):
        env = self.building()
        env.write("calc.py", "def add(a, b)\n    return 0\n")
        red = env.check_run("red")
        env.fix_code()
        green = env.check_run("green")
        env.commit("fix")
        self.ok(env, "done", "implement", "--red", red, "--green", green, "--check", env.check_run())
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.have(env, "retro", "writing-for-agents")
        report = self.ok(env, "done", "retro", "--smooth", "the diff", "--met",
                         f"sum: {env.run('claim', sys.executable, '-B', 'test_calc.py')}")
        self.assertIn("The red run failed on a syntax error in calc.py, which is no test file, and was accepted",
                      report)

    def test_diagnose_refuses_a_false_red(self):
        env = self.debugging()
        self.ok(env, "done", "reproduce", "--red", env.run("bug", sys.executable, "-B", "test_calc.py"))
        self.ok(env, *self.guessed(env), "--hard-to-reverse", "no")
        self.have(env, "tdd")
        red = self.replayed(env, "jest_no_tests", "red")
        env.fix_code()
        green = self.replayed(env, "jest_no_tests", "green")
        env.commit("fix")
        self.no(env, "--red ran no tests", "done", "diagnose", "--red", red, "--green", green,
                "--loop", env.check_run("loop"), "--check", env.check_run(), "--cause", "1")

    def test_a_ticket_return_with_a_false_red_is_refused(self):
        build = Tickets(self)
        build.brief(7, "01")
        repo = build.worktree(7)
        (repo / "test_t1.py").write_text("from t1 import t1\nassert t1( == 1\n")
        test = [sys.executable, "-B", "test_t1.py"]
        red = build.run(7, "red", test, repo)
        (repo / "test_t1.py").write_text("from t1 import t1\nassert t1() == 1\n")
        (repo / "t1.py").write_text("def t1():\n    return 1\n")
        green = build.run(7, "green", test, repo)
        build.git("add", "-A", repo=repo)
        build.git("commit", "-qm", "t1", repo=repo)
        build.fill(7, {"Red run": red, "Green run": green, "Check run": build.check(7, repo),
                       "Findings": build.findings(7, repo)})
        build.refused("--red failed on a syntax error in the test file test_t1.py", "accept", "7")

    def test_a_run_an_older_flow_accepted_still_passes_its_later_gates(self):
        env = self.env()
        env.write("replay.py", REPLAY)
        env.commit("replay")
        older = env.tmp / "older"
        shutil.copytree(env.scripts, older)
        (older / "flow_red.py").write_text("def fault(vc, run, bug=False):\n    return '', ''\n", encoding="utf-8")
        new, env.scripts = env.scripts, older
        self.start(env, "build", "--single", "one function", "--stated", "make add return the sum", "--source",
                   str(env.repo / "request.md"))
        self.have(env, "implement", "tdd")
        red = self.replayed(env, "unittest_no_tests", "red")
        env.fix_code()
        green = self.replayed(env, "unittest_no_tests", "green")
        env.commit("fix")
        self.ok(env, "done", "implement", "--red", red, "--green", green, "--check", env.check_run())
        env.scripts = new
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))

if __name__ == "__main__":
    unittest.main()
