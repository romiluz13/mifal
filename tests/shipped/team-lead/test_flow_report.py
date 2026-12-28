"""What the report shows of the proof: the commands, the files changed between red and green, the running product and
the part to look at first."""
import os
import shlex
import shutil
import sys
import unittest

from flow_routes import BUG, GUESSES, Routes
from flow_ticket_env import Tickets

PY = sys.executable
BODIES = "implement,tdd,code-review,retro,writing-for-agents"
# (agreed check, what ran, whether the run is the agreed check). Design decision 6.
SAME_COMMAND = [
    ("python3 x.py", ["bash", "-c", "python3 x.py"], True),
    ("python3 x.py | grep -c ok", ["bash", "-c", "python3 x.py | grep -c ok"], True),
    ("cd sub && make test", ["bash", "-lc", "cd sub && make test"], True),
    ('grep -c "a b" f', ["grep", "-c", "a b", "f"], True),
    ("pytest tests/*.py", ["bash", "-c", "pytest tests/*.py"], True),
    ("test.py", ["python3", "my_test.py"], False),
    ("x.py", ["python3", "other/x.py"], False),
    ("python3 x.py", ["echo", "python3", "x.py"], True),
    ("python3 x.py", ["nice", "-n", "10", "python3", "x.py"], True),
    ("python3 x.py", ["python3", "x.py", "-k", "one"], False),
    ("python3 x.py", [PY, "x.py"] if os.path.basename(PY) == "python3" else ["/usr/bin/python3", "x.py"], True),
    ("Git's log is clean", ["git", "log", "-1"], False),
    # A file with a folder in front is another file, and the shell's marks are words of their own.
    ("x.py ok", ["python3", "other/x.py", "ok"], False),
    ("python3 x.py; echo done", ["bash", "-c", "python3 x.py ; echo done"], True),
    # `!` and `||` before the check turn its result round.
    ("python3 no.py", ["bash", "-c", "! python3 no.py"], False),
    ("python3 no.py", ["bash", "-c", "true || python3 no.py"], False),
    ("python3 no.py", ["bash", "-c", "set -e\n! python3 no.py"], False),
    ("python3 x.py", ["bash", "-c", "false ||\npython3 x.py"], False),
    ("python3 x.py", ["bash", "-c", "[ ! -e gone ] && python3 x.py"], True),
    ("! grep -q gone f", ["bash", "-c", "! grep -q gone f"], True),
    ("false || python3 x.py", ["bash", "-c", "false || python3 x.py"], True),
    # A comment and a quoted word are no operator.
    ("python3 x.py", ["bash", "-c", "# a || b\npython3 x.py"], True),
    ("python3 x.py", ["bash", "-c", "grep -c '||' f; python3 x.py"], True),
    # Only what stands in the check's own command turns it round: since the last `;` or line end.
    ("python3 x.py", ["bash", "-c", "cd other || exit 1; python3 x.py"], True),
    ("python3 x.py", ["bash", "-c", "true || true\npython3 x.py"], True),
    ("python3 x.py", ["bash", "-c", "! false; python3 x.py"], True),
    ("python3 no.py", ["bash", "-c", "time ! python3 no.py"], False),
    # Leaving with success skips the check, whatever stands between.
    ("python3 x.py", ["bash", "-c", "[ -f gone ] || exit 0; python3 x.py"], False),
]


class Reported(Routes):
    """A small build, closed; `report` is what the last command printed."""

    def project(self, files=()):
        env = self.env()
        for name, text in files:
            env.write(name, text)
        env.commit("project files")
        return env

    def built(self, env, *claims):
        done = [word for name, check in claims for word in ("--done", f"{name}: {check}")]
        self.ok(env, "start", "build", "--goal", "add returns the sum", *done, "--single", "one function", "--stated",
                "make add return the sum", "--source", str(env.repo / "request.md"), "--read",
                "engineering-workflow,ask-matt," + BODIES)
        self.ok(env, "done", "implement", *env.implemented())
        self.ok(env, "done", "review", "--findings", self.findings(env))

    def report(self, env, met, *extra):
        words = [word for name, evidence in met for word in ("--met", f"{name}: {evidence}")]
        return self.ok(env, "done", "retro", "--smooth", "the diff", *words, *extra)

    def claim(self, report, name):
        [line] = [line for line in report.splitlines() if line.startswith(f"Claim {name}: ")]
        return line


class AnotherCommand(Reported):
    def test_the_cases_of_the_agreed_check(self):
        env = self.project([("x.py", "print('ok')\n"), ("other/x.py", "\n"), ("my_test.py", "\n"), ("f", "a b\n"),
                            ("no.py", "raise SystemExit(1)\n"),
                            ("sub/Makefile", "test:\n\t@true\n"), ("tests/one.py", "\n"),
                            ("bin/pytest", "#!/bin/sh\nexit 0\n")])
        (env.repo / "bin/pytest").chmod(0o755)
        env.commit("mode")
        env.environment["PATH"] = f"{env.repo / 'bin'}:{env.environment['PATH']}"
        claims = [(f"c{n}", agreed) for n, (agreed, _, _) in enumerate(SAME_COMMAND, 1)]
        self.built(env, *claims)
        report = self.report(env, [(f"c{n}", env.run(f"c{n}", *argv))
                                   for n, (_, argv, _) in enumerate(SAME_COMMAND, 1)])
        for n, (agreed, argv, same) in enumerate(SAME_COMMAND, 1):
            with self.subTest(n=n, agreed=agreed, ran=argv):
                line = self.claim(report, f"c{n}")
                said = f"another command than the agreed check `{agreed}`"
                self.assertEqual(said not in line, same, line)
                self.assertIn(": passed, `", line)


CHECKED = "Running product: checked by `"
UNCHECKED = "Running product: no claim was closed by a `verify` run"
SKILL = ("---\nname: verify\ndescription: Run the product.\n---\n")


class RunningProduct(Reported):
    def skill(self, env, folder=".agents/skills/verify", link=".claude/skills/verify"):
        env.write(f"{folder}/SKILL.md", SKILL)
        env.write(f"{folder}/run.py", "print('the product answered')\n")
        env.write(f"{folder}/fails.py", "raise SystemExit(1)\n")
        if link:
            (env.repo / link).parent.mkdir(parents=True, exist_ok=True)
            (env.repo / link).symlink_to(os.path.relpath(env.repo / folder, (env.repo / link).parent))
        env.commit("verify skill")

    def closed(self, env, *argv, name="sum", agreed="python3 test_calc.py", work=None):
        self.built(env, (name, agreed)) if work is None else work()
        return self.report(env, [(name, env.run("product", *argv))])

    def line(self, report):
        [line] = [line for line in report.splitlines() if line.startswith("Running product:")]
        return line

    def test_a_run_of_a_file_in_the_verify_skill_is_named(self):
        env = self.project()
        self.skill(env)
        report = self.closed(env, "python3", ".claude/skills/verify/run.py")
        self.assertEqual(self.line(report), CHECKED + "python3 .claude/skills/verify/run.py`")
        self.assertNotIn("works", self.line(report))

    def test_a_nested_skill_run_through_a_shell_counts(self):
        env = self.project()
        self.skill(env, "packages/api/.claude/skills/verify", link="")
        report = self.closed(env, "bash", "-c", "cd packages/api && python3 .claude/skills/verify/run.py")
        # The file is named from the folder the shell moved to first.
        self.assertTrue(self.line(report).startswith(CHECKED), report)
        env = self.project()
        self.skill(env, "packages/api/.claude/skills/verify", link="")
        report = self.closed(env, "bash", "-c", "python3 packages/api/.claude/skills/verify/run.py")
        self.assertTrue(self.line(report).startswith(CHECKED), report)

    def test_with_no_skill_the_line_says_that_no_claim_was_closed_by_one(self):
        env = self.project()
        report = self.closed(env, "python3", "test_calc.py")
        self.assertEqual(self.line(report), UNCHECKED)

    def test_a_skill_changed_in_this_work_is_said(self):
        env = self.project()
        self.skill(env)

        def work():
            done = ["--done", "sum: python3 test_calc.py"]
            self.ok(env, "start", "build", "--goal", "add returns the sum", *done, "--single", "one function", "--stated",
                    "make add return the sum", "--source", str(env.repo / "request.md"), "--read",
                    "engineering-workflow,ask-matt," + BODIES)
            env.write(".agents/skills/verify/run.py", "print('the product answered again')\n")
            self.ok(env, "done", "implement", *env.implemented())
            self.ok(env, "done", "review", "--findings", self.findings(env))

        report = self.closed(env, "python3", ".agents/skills/verify/run.py", work=work)
        self.assertEqual(self.line(report), CHECKED + "python3 .agents/skills/verify/run.py`; files of that skill changed "
                         "in this work")

    def test_a_skill_run_beside_the_shells_marks_counts(self):
        env = self.project([("docs/adding.md", "Plus adds.\n")])
        self.skill(env)
        report = self.closed(env, "bash", "-c", "cd docs; (python3 ../.claude/skills/verify/run.py)>/dev/null")
        self.assertTrue(self.line(report).startswith(CHECKED), report)

    def moved(self, folder, *texts):
        """The line on the running product of one build with a claim closed by each shell text of `texts`, which the line
        then names by its mark."""
        # Files outside the skill with the name of its file, so that a folder read wrong still runs.
        env = self.project([("packages/api/.keep", ""), ("packages/other/.keep", ""), ("run.py", "\n"),
                            (".agents/skills/run.py", "\n")])
        self.skill(env, folder, link="")
        self.built(env, *[(f"c{n}", "python3 test_calc.py") for n in range(len(texts))])
        met = [(f"c{n}", env.run(f"c{n}", "bash", "-c", f": case{n}; {text}")) for n, text in enumerate(texts)]
        return self.line(self.report(env, met))

    def named(self, line, texts):
        for n, text in enumerate(texts):
            with self.subTest(text):
                self.assertIn(f": case{n};", line)

    def test_the_folder_follows_cd_as_the_shell_does(self):
        run = "python3 .claude/skills/verify/run.py"
        api = "packages/api"
        texts = (f"(cd {api} && {run})",
                 f"set -e; cd {api}; {run}",
                 f"cd packages; cd api && {run}",
                 f"cd packages/other\ncd ../api\n{run}",
                 f"# from the package (the api one)\ncd {api} >/dev/null && {run}",
                 f"cd {api} || exit 1; {run}",
                 f"set -e; (cd packages/other); cd {api}; {run}",
                 f"cd packages/other | cat; cd {api}; {run}",
                 f"CDPATH= cd {api} && {run}",
                 f"pushd {api} >/dev/null && {run}",
                 # A quoted mark is a word: it starts no comment and ends no brackets.
                 f"echo \"### go\"; cd {api} && {run}",
                 f"(cd {api}; echo \")\"; {run})")
        line = self.moved(f"{api}/.claude/skills/verify", *texts)
        self.assertTrue(line.startswith(CHECKED), line)
        self.named(line, texts)

    def test_a_cd_in_brackets_ends_with_them(self):
        run = "python3 .claude/skills/verify/run.py"
        texts = (f"(cd packages/other && true); {run}", f"echo \"$(cd packages/other && pwd)\"; {run}",
                 f"cd packages/other | true; {run}", f"true | cd packages/other; {run}")
        line = self.moved(".claude/skills/verify", *texts)
        self.assertTrue(line.startswith(CHECKED), line)
        self.named(line, texts)

    def test_what_flow_cannot_follow_is_said_and_never_that_no_run_used_the_skill(self):
        run = "python3 .claude/skills/verify/run.py"
        texts = (f"P=packages/api; cd \"$P\" && {run}",
                 "cd \"$PWD/packages/api/.claude/skills\" && python3 verify/run.py",
                 "cd \"$PWD/packages/api/.claude/skills/verify\" && python3 run.py",
                 f"cat <<END\ndon't\nEND\ncd packages/api && {run}",
                 "eval 'cd packages/api && python3 .claude/skills/verify/run.py'",
                 "python3 -c \"import runpy; runpy.run_path('packages/api/.claude/skills/verify/run.py')\"",
                 f"cd packages/$(echo api) && {run}")
        line = self.moved("packages/api/.claude/skills/verify", *texts)
        self.assertTrue(line.startswith("Running product: flow cannot tell whether `bash -c "), line)
        self.assertTrue(line.endswith(" ran and passed a file of the `verify` skill"), line)
        self.named(line, texts)

    def untold(self, *texts):
        line = self.moved(".agents/skills/verify", *texts)
        self.assertTrue(line.startswith("Running product: flow cannot tell whether `bash -c "), line)
        self.named(line, texts)

    def checked(self, *texts):
        line = self.moved(".agents/skills/verify", *texts)
        self.assertTrue(line.startswith(CHECKED), line)
        self.named(line, texts)

    def test_after_a_cd_that_may_not_have_run_flow_cannot_tell(self):
        go = "cd .agents/skills/verify"
        run = "python3 run.py"
        self.untold(f"[ -d nope ] && {go}; {run}", f"true || {go}; {run}", f"false &&\n{go}\n{run}",
                    f"if false; then {go}; fi; {run}", f"case x in y) {go};; esac; {run}", f"f() {{ {go}; }}; {run}",
                    f"{{ {go}; }} | cat; {run}", f"for d in; do {go}; done; {run}",
                    f"while false; do {go}; done; {run}", f"until true; do {go}; done; {run}",
                    f"select d in a; do {go}; done </dev/null; {run}",
                    f"true && {go} && true & {run}", f"function f {{ {go}; }}; {run}")

    def test_a_cd_behind_and_holds_for_what_follows_in_its_chain(self):
        go = "cd .agents/skills/verify"
        self.checked(f"true && {go} && python3 run.py", f"true &&\n{go} &&\npython3 run.py",
                     f"(true && {go}); python3 .agents/skills/verify/run.py")

    def test_the_shell_words_flow_reads_before_a_cd(self):
        go = "cd .agents/skills/verify"
        self.checked(f"! {go}; python3 run.py", f"time {go} && python3 run.py", f"command {go} && python3 run.py",
                     f"builtin {go} && python3 run.py")

    def test_a_folder_flow_cannot_read_is_one_it_cannot_tell(self):
        go = "cd .agents/skills/verify"
        moves = ["cd $PWD/..", "cd `pwd`/..", "cd ~+/..", "cd ../v*/..", "cd ../verif?/..", "cd ../[v]erify/.."]
        self.untold("pushd .agents/skills/verify >/dev/null; popd >/dev/null; python3 run.py",
                    *[f"{go}; {move}; python3 run.py" for move in moves])

    def test_a_cd_sent_to_the_background_moves_nothing(self):
        line = self.moved(".agents/skills/verify", "cd .agents/skills/verify & python3 run.py")
        self.assertEqual(line, UNCHECKED)

    def test_a_run_that_turns_or_drops_the_skills_result_is_no_check(self):
        bad, good = "python3 .agents/skills/verify/fails.py", "python3 .agents/skills/verify/run.py"
        self.untold(f"! {bad}", f"{bad} || true", f"{bad}; true", f"{bad}\ntrue", f"{bad} 2>&1 | tail -1",
                    f"({good})|tee /dev/null", f"{bad} & wait", f"true || (:; {good})", f"if false; then {good}; fi",
                    f"echo $({bad})", f"export X=$({bad})", f"cat <({bad})", f"echo `{bad}`", f"f() ({good})",
                    f"[ -f nope ] || exit 0\n{good}", f"(! {bad}) && true")

    def test_a_run_whose_result_is_the_skills_checks_the_product(self):
        good = "python3 .agents/skills/verify/run.py"
        self.checked(f"{good} && echo ok", f"{good} &&\necho ok", f"{good} >/dev/null 2>&1", f"true | {good}",
                     f"({good})", f"{good};", f"set -e; {good}", f"false; {good}", f"set -o pipefail; {good} 2>&1 | tail -1",
                     f"set -euo pipefail\n{good} | cat", "(cd .agents || exit 1; python3 skills/verify/run.py)",
                     "cd .agents && python3 skills/verify/run.py select")

    def test_a_cd_written_in_a_here_document_moves_nothing(self):
        env = self.project([("run.py", "print('not the skill')\n")])
        self.skill(env)
        report = self.closed(env, "bash", "-c", "cat <<END >/dev/null\ncd .claude/skills/verify\nEND\npython3 run.py")
        self.assertNotIn("checked by", self.line(report))

    def test_flow_that_cannot_tell_says_so_first_and_not_that_the_skill_was_unused(self):
        env = self.project([("packages/api/.keep", "")])
        self.skill(env, "packages/api/.claude/skills/verify", link="")
        report = self.closed(env, "bash", "-c", "cd \"$PWD/packages/api\" && python3 .claude/skills/verify/run.py")
        self.assertIn("- flow cannot tell whether a claim's run checked the product with the repository's `verify` skill", report)
        self.assertNotIn("no claim was closed by a", report)

    def test_a_run_that_names_only_the_skills_page_checks_nothing(self):
        env = self.project()
        self.skill(env)
        texts = ("cat .agents/skills/verify/SKILL.md", "cat .claude/skills/verify/SKILL.md",
                 "cd .claude/skills/verify && head -1 SKILL.md", "test -f \"$PWD/.agents/skills/verify/SKILL.md\"")
        self.built(env, *[(f"c{n}", "python3 test_calc.py") for n in range(len(texts))])
        report = self.report(env, [(f"c{n}", env.run(f"c{n}", "bash", "-c", text)) for n, text in enumerate(texts)])
        self.assertEqual(self.line(report), UNCHECKED)

    def test_the_skills_page_named_beside_another_file_of_it_still_counts(self):
        env = self.project()
        self.skill(env)
        report = self.closed(env, "bash", "-c", "head -1 .agents/skills/verify/SKILL.md; python3 .agents/skills/verify/run.py")
        self.assertTrue(self.line(report).startswith(CHECKED), report)

    def test_a_review_has_no_such_line(self):
        env = self.project()
        env.git("checkout", "-qb", "feature")
        env.fix_code()
        env.commit("a feature")
        env.git("branch", "-f", "base", "HEAD~1")
        self.start(env, "review", "--base", "base")
        self.ok(env, "done", "inspect", "--file", self.note(env, "inspect.md", "one file, no spec\n"))
        self.have(env, "code-review")
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "substantiate", "--source", "calc.py:2")
        self.ok(env, "done", "verify", "--run", env.run("again", "python3", "test_calc.py"))
        report = self.ok(env, "done", "report", "--met", f"sum: {env.run('claim', 'python3', 'test_calc.py')}")
        self.assertNotIn("Running product", report)


NOTHING = "Look here first: nothing flow knows of"


class LookHereFirst(Reported):
    def part(self, report):
        """The lines of the part, which stands right under the report's first line."""
        lines = report.splitlines()
        at = next(n for n, line in enumerate(lines) if line.startswith("Report: "))
        self.assertTrue(lines[at + 1].startswith("Look here first"), report)
        rest = lines[at + 2:]
        end = next((n for n, line in enumerate(rest) if not line.startswith("- ")), len(rest))
        return [lines[at + 1], *rest[:end]]

    def test_with_nothing_to_say_it_says_so_in_one_line(self):
        env = self.project()
        self.built(env, ("sum", "python3 test_calc.py"))
        report = self.report(env, [("sum", env.run("claim", "python3", "test_calc.py"))])
        self.assertEqual(self.part(report), [NOTHING])

    def test_it_names_what_a_person_should_check_first(self):
        env = self.project()
        env.write(".agents/skills/verify/SKILL.md", SKILL)
        env.commit("verify skill")
        self.ok(env, "start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py", "--done",
                "seen: by hand", "--read", "engineering-workflow,ask-matt,grilling," + BODIES)
        decisions = self.note(env, "decisions.md",
                              "- use the plus operator | source: request | cost: one line | reversible: yes\n")
        self.ok(env, "done", "grilling", "--self-settled", decisions, "--away", "nobody is here")
        self.ok(env, "branch", "no", "--reason", "one function")
        self.ok(env, "done", "implement", *env.implemented())
        found = self.findings(env, "- F1 | calc.py:2 | two names | it may confuse")
        self.ok(env, "findings", found)
        self.ok(env, "rule", "F1", "rejected", "the names are the request's")
        self.ok(env, "done", "review")
        env.git("commit", "-q", "--allow-empty", "-m", "an empty commit after the review")
        late = env.git("rev-parse", "--short=12", "HEAD")
        report = self.report(env, [("sum", env.run("claim", "python3", "-B", "test_calc.py")),
                                   ("seen", "I tried it")])
        said = "\n".join(self.part(report))
        for line in ("- Claim seen was only stated by the agent",
                     "- Claim sum was closed by another command than its agreed check",
                     "- The repository has a `verify` skill and no claim was closed by a run of it",
                     f'- Commits put before no reviewer: {late} "an empty commit after the review"',
                     "- Rejected finding F1: the names are the request's",
                     "- Decisions the agent took alone: 1, listed below under 'Decisions taken for you (self-settled)'"):
            self.assertIn(line, said)
        # Said once: the first part points at the list and does not repeat it.
        self.assertEqual(report.count("use the plus operator | source: request"), 1, report)

    def test_rejected_findings_are_five_at_most_each_with_its_ticket(self):
        build = Tickets(self, count=2)
        for number, n, rejected in ((7, 1, 3), (8, 2, 4)):
            build.brief(number, f"0{n}")
            ids = range(1, rejected + 1)
            build.work(number, n, *[f"- F{i} | t{n}.py:1 | trigger {i} | none" for i in ids],
                       *[f"Ruling: F{i} | rejected | reason {n}.{i}" for i in ids])
            build.ok("accept", str(number))
            build.merge(number)
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review", "retro", "writing-for-agents")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        report = build.ok("done", "retro", "--smooth", "tasks/7.md and tasks/8.md", "--met",
                          f"all: {build.integration_check()}")
        said = [line for line in self.part(report) if "rejected finding" in line.lower()]
        self.assertEqual(said, ["- Rejected finding F1 of ticket 01: reason 1.1",
                                "- Rejected finding F2 of ticket 01: reason 1.2",
                                "- Rejected finding F3 of ticket 01: reason 1.3",
                                "- Rejected finding F1 of ticket 02: reason 2.1",
                                "- Rejected finding F2 of ticket 02: reason 2.2",
                                "- 2 more rejected findings, in the reviews listed below and in the record"])

    def test_text_from_others_writes_no_line_of_its_own(self):
        env = self.project()
        self.ok(env, "start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py",
                "--single", "one function", "--stated", "make add return the sum", "--source",
                str(env.repo / "request.md"), "--read", "engineering-workflow,ask-matt," + BODIES)
        self.ok(env, "done", "implement", *env.implemented())
        self.ok(env, "findings", self.findings(env, "- F1 | calc.py:2 | two names | it may confuse"))
        self.ok(env, "rule", "F1", "rejected", "no\x1b[2K change")
        self.ok(env, "done", "review")
        report = self.report(env, [("sum", env.run("claim", "python3", "test_calc.py"))])
        self.assertEqual(self.part(report)[1:], ["- Rejected finding F1: no\\x1b[2K change"])

class Cleaned(Reported):
    def test_a_claims_command_writes_no_control_character(self):
        env = self.project()
        self.built(env, ("sum", "python3 test_calc.py"))
        report = self.report(env, [("sum", env.run("claim", "python3", "-c", "pass", "\x1b[2K"))])
        self.assertNotIn("\x1b", report)
        self.assertIn("\\x1b[2K", self.claim(report, "sum"))

    def test_a_quoted_runs_command_writes_no_control_character(self):
        env = self.project()
        self.ok(env, "start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py", "--single",
                "one function", "--stated", "make add return the sum", "--source", str(env.repo / "request.md"),
                "--read", "engineering-workflow,ask-matt," + BODIES)
        red = env.check_run("red")
        env.fix_code()
        env.commit("fix")
        quiet = env.run("check", sys.executable, "-B", "-c", "print('Ran 0 tests in 0.000s\\n\\nOK')", "\x1b[2K")
        self.ok(env, "done", "implement", "--red", red, "--green", env.check_run("green"), "--check", quiet)
        self.ok(env, "done", "review", "--findings", self.findings(env))
        report = self.report(env, [("sum", env.run("claim", "python3", "test_calc.py"))])
        self.assertNotIn("\x1b", report)
        self.assertIn("The check run, `", report)

    def test_a_diagnosis_alone_kept_outside_git_still_closes(self):
        env = self.project()
        named = ["--record", str(env.out / "record.md")]
        self.start(env, "debug", *named)
        self.ok(env, "load", "diagnosing-bugs", "--have", *named)
        bug = env.run("bug", *BUG)
        self.ok(env, "done", "reproduce", "--red", bug, *named)
        self.ok(env, "done", "hypothesis", "--file", self.note(env, "guesses.md", GUESSES), "--minimised", bug,
                "--hard-to-reverse", "no", *named)
        self.ok(env, "done", "diagnose", "--diagnosis-only", "the owner fixes it", "--cause", "1", *named)
        report = self.ok(env, "done", "report", "--met", "sum: I read it", *named, cwd=env.out)
        self.assertIn(UNCHECKED, report)


class Commands(Reported):
    def proofs(self, report):
        return [line for line in report.splitlines() if line.startswith("Proof")]

    def test_a_build_shows_its_red_green_and_check_and_what_changed_between(self):
        env = self.project()
        self.built(env, ("sum", "python3 test_calc.py"))
        report = self.report(env, [("sum", env.run("claim", "python3", "test_calc.py"))])
        test = f"`{PY} -B test_calc.py`"
        self.assertEqual(self.proofs(report), [f"Proof: red {test}, green {test}, check {test}; changed between red and "
                                               "green: calc.py"])

    def test_a_change_of_documents_shows_its_check_alone(self):
        env = self.project()
        self.ok(env, "start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py", "--single",
                "one function", "--stated", "make add return the sum", "--source", str(env.repo / "request.md"),
                "--read", "engineering-workflow,ask-matt," + BODIES)
        env.fix_code()
        env.commit("docs")
        self.ok(env, "done", "implement", "--no-behaviour", "a docstring only", "--check", env.check_run())
        self.ok(env, "done", "review", "--findings", self.findings(env))
        report = self.report(env, [("sum", env.run("claim", "python3", "test_calc.py"))])
        self.assertEqual(self.proofs(report), [f"Proof: check `{PY} -B test_calc.py`"])

    def test_a_bug_fix_shows_them_too(self):
        env = self.project()
        self.fixed(env)
        self.ok(env, "done", "review", "--findings", self.findings(env))
        self.ok(env, "done", "regression", *self.again(env))
        self.have(env, "retro", "writing-for-agents")
        report = self.ok(env, "done", "retro", "--smooth", "the diff", "--met",
                         f"sum: {env.run('claim', 'python3', 'test_calc.py')}")
        [line] = self.proofs(report)
        self.assertIn(f"red `{PY} -B test_add.py`, green `{PY} -B test_add.py`, check `{PY} -B -c ", line)
        self.assertTrue(line.endswith("; changed between red and green: calc.py"), line)

    def test_a_submodule_moved_between_red_and_green_is_listed(self):
        env = self.project([("vendor/.keep", "")])
        env.git("rm", "-qr", "--cached", "vendor")
        (env.repo / "vendor" / ".keep").unlink()
        first = env.git("rev-parse", "HEAD")
        env.git("update-index", "--add", "--cacheinfo", f"160000,{first},vendor")
        env.git("commit", "-qm", "a submodule")
        self.ok(env, "start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py", "--single",
                "one function", "--stated", "make add return the sum", "--source", str(env.repo / "request.md"),
                "--read", "engineering-workflow,ask-matt," + BODIES)
        red = env.check_run("red")
        env.fix_code()
        env.git("update-index", "--cacheinfo", f"160000,{env.git('rev-parse', 'HEAD')},vendor")
        env.git("add", "calc.py")
        env.git("commit", "-qm", "fix")
        self.ok(env, "done", "implement", "--red", red, "--green", env.check_run("green"), "--check", env.check_run())
        self.ok(env, "done", "review", "--findings", self.findings(env))
        report = self.report(env, [("sum", env.run("claim", "python3", "test_calc.py"))])
        [line] = self.proofs(report)
        self.assertTrue(line.endswith("; changed between red and green: calc.py, vendor"), line)

    def retro(self, new, committed):
        """(the Git processes `done retro` starts, the report's proof line) of a fix that adds `new` files, which the
        green run sees committed or not."""
        env = self.project()
        self.ok(env, "start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py", "--single",
                "one function", "--stated", "make add return the sum", "--source", str(env.repo / "request.md"),
                "--read", "engineering-workflow,ask-matt," + BODIES)
        red = env.check_run("red")
        env.fix_code()
        for n in range(new):
            env.write(f"new/{n:02d}.py", f"N = {n}\n")
        if committed:
            env.commit("fix")
        green = env.check_run("green")
        env.commit("fix")
        self.ok(env, "done", "implement", "--red", red, "--green", green, "--check", env.check_run())
        self.ok(env, "done", "review", "--findings", self.findings(env))
        claim = env.run("claim", "python3", "test_calc.py")
        stand_in = env.tmp / "stand-in"
        stand_in.mkdir()
        log = stand_in / "log"
        real = shutil.which("git", path=env.environment["PATH"])
        (stand_in / "git").write_text(f'#!/bin/sh\necho >>{shlex.quote(str(log))}\nexec {shlex.quote(real)} "$@"\n')
        (stand_in / "git").chmod(0o755)
        result = env.flow("done", "retro", "--smooth", "the diff", "--met", f"sum: {claim}",
                          env={"PATH": f"{stand_in}{os.pathsep}{env.environment['PATH']}"})
        self.assertEqual(result.returncode, 0, result.stderr)
        [line] = self.proofs(result.stdout)
        return len(log.read_text().splitlines()), line

    def test_what_changed_costs_the_same_git_processes_whatever_the_number_of_files(self):
        for committed in (True, False):
            with self.subTest(committed=committed):
                (without, _), (with_forty, line) = self.retro(0, committed), self.retro(40, committed)
                self.assertEqual(with_forty, without)
                self.assertTrue(line.endswith("; changed between red and green: calc.py, new/00.py, new/01.py, "
                                              "new/02.py, new/03.py and 36 more"), line)

    def test_files_a_run_saw_uncommitted_are_compared_by_what_it_saw(self):
        env = self.project([("gone.txt", "was here\n"), ("tool.sh", "true\n"), ("kept.txt", "a\n")])
        self.ok(env, "start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py", "--single",
                "one function", "--stated", "make add return the sum", "--source", str(env.repo / "request.md"),
                "--read", "engineering-workflow,ask-matt," + BODIES)
        env.write("kept.txt", "b\n")
        env.write("same new.txt", "n\n")
        red = env.check_run("red")
        env.fix_code()
        (env.repo / "gone.txt").unlink()
        (env.repo / "tool.sh").chmod(0o755)
        green = env.check_run("green")
        env.commit("fix")
        self.ok(env, "done", "implement", "--red", red, "--green", green, "--check", env.check_run())
        self.ok(env, "done", "review", "--findings", self.findings(env))
        report = self.report(env, [("sum", env.run("claim", "python3", "test_calc.py"))])
        [line] = self.proofs(report)
        self.assertTrue(line.endswith("; changed between red and green: calc.py, gone.txt, tool.sh"), line)

    def test_a_build_of_tickets_shows_one_line_for_each(self):
        build = Tickets(self, count=2)
        build.ticket(7, 1)
        build.ticket(8, 2)
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review", "retro", "writing-for-agents")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        report = build.ok("done", "retro", "--smooth", "tasks/7.md and tasks/8.md", "--met",
                          f"all: {build.integration_check()}")
        one, two, merged = self.proofs(report)
        for n, line in (("1", one), ("2", two)):
            test = f"`{PY} -B test_t{n}.py`"
            self.assertTrue(line.startswith(f"Proof of ticket 0{n}: red {test}, green {test}, check `{PY} -B -c "), line)
            self.assertTrue(line.endswith(f"; changed between red and green: t{n}.py"), line)
        self.assertTrue(merged.startswith(f"Proof of the merged tickets: check `{PY} -B -c "), merged)


if __name__ == "__main__":
    unittest.main()
