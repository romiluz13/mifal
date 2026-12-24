"""`flow` never claims what did not happen, and refuses no properly done build."""
import json
import re
import shlex
import subprocess
import sys
import unittest

from flow_env import READ_ENTRY, Env

START = ["start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py"]


class Case(unittest.TestCase):
    def env(self, **options):
        env = Env(**options)
        self.addCleanup(env.close)
        return env

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def stated(self, env, *extra, **kw):
        return env.flow(*START, "--single", "one function", "--stated", "make add return the sum", "--source",
                        str(env.repo / "request.md"), *READ_ENTRY, *extra, **kw)

    def have(self, env, *names, record=(), **kw):
        for name in names:
            self.ok(env.flow("load", name, "--have", *record, **kw))

    def lines(self, text, start):
        return [line[len(start):] for line in text.splitlines() if line.startswith(start)]


class PrintedWords(Case):
    def test_an_unread_body_is_shown_as_a_load_and_never_as_a_claim(self):
        env = self.env()
        shown = self.ok(self.stated(env))
        nexts = self.lines(shown, "Next: ")
        self.assertEqual([n.split("flow.py ")[1] for n in nexts], ["load implement", "load tdd"])
        self.assertIn("--have", shown)
        refused = env.flow("done", "implement", "--check", "x.json")
        fixes = [line.split(" | fix: ")[1] for line in refused.stderr.splitlines()]
        self.assertEqual([f.split("flow.py ")[1] for f in fixes], ["load implement", "load tdd"])

    def test_have_records_the_read_and_prints_no_body(self):
        env = self.env()
        self.ok(self.stated(env))
        out = self.ok(env.flow("load", "tdd", "--have"))
        self.assertNotIn("-- end of body", out)
        self.assertRegex(env.text(), r"Loaded: \S*tdd/SKILL.md .* reported to flow")

    def test_done_takes_no_read_flag(self):
        env = self.env()
        self.ok(self.stated(env))
        self.assertIn("unrecognized arguments: --read", env.flow("done", "implement", "--read", "tdd").stderr)

    def test_a_placeholder_is_not_evidence(self):
        env = self.env()
        self.ok(env.flow(*START, *READ_ENTRY, "--read", "grilling,domain-modeling"))
        refused = env.flow("done", "grilling", "--quote", "WORDS", "--source", "WHERE")
        self.assertIn("stand for", refused.stderr)
        self.ok(env.flow("done", "grilling", "--plan", str(env.plan())))
        self.assertIn("stands for", env.flow("branch", "no", "--reason", "WHY").stderr)

    def test_no_printed_start_fills_the_read_flag_in(self):
        env = self.env()
        printed = [env.flow().stdout, env.flow(*START).stderr, env.flow("done").stderr,
                   env.flow("start", "debug", "--goal", "g", "--done", "a: b").stderr]
        for text in printed:
            self.assertNotRegex(text, r"--read (engineering|ask-matt)")
        self.assertIn("read ask-matt", env.flow(*START).stderr)


class NoCommitAtStart(Case):
    def build(self, env, *record):
        flags = env.implemented()
        self.have(env, "implement", "tdd", record=record)
        return env.flow("done", "implement", *flags, *record)

    def test_a_project_without_a_commit_at_start_can_close(self):
        env = self.env()
        env.git("update-ref", "-d", "HEAD")
        self.ok(self.stated(env))
        env.commit("first")
        self.ok(self.build(env))
        self.ok(env.gate())

    def test_a_record_started_outside_git_can_close_after_git_init(self):
        env = self.env(git=False)
        record = env.out / "flow.md"
        self.ok(self.stated(env, "--record", str(record)))
        env.git("init", "-q")
        env.git("config", "user.email", "test@example.invalid")
        env.git("config", "user.name", "test")
        env.write("calc.py", "def add(a, b):\n    return 0\n")
        env.write("test_calc.py", "from calc import add\nassert add(1, 2) == 3\n")
        env.write(".gitignore", "__pycache__/\n")
        env.commit("first")
        self.ok(self.build(env, "--record", str(record)))
        self.ok(env.gate(record))


class OtherWorktree(Case):
    def setUp(self):
        self.a = a = self.env()
        a.write(".gitignore", "__pycache__/\n.team/\n")
        a.commit("ignore")
        self.b = a.tmp / "linked"
        a.git("worktree", "add", "-q", "-b", "work", str(self.b))
        (a.repo / ".team").mkdir()
        self.record = a.repo / ".team" / "state.md"
        self.named = ("--record", str(self.record))
        self.ok(self.stated(a, *self.named, cwd=self.b))
        self.have(a, "implement", "tdd", record=self.named, cwd=self.b)

    def runs(self, repo):
        a, team = self.a, self.a.repo / ".team"

        def run(name):
            path = team / f"{name}.json"
            subprocess.run([sys.executable, "-B", str(a.scripts / "validate_contracts.py"), "run", "--out", str(path),
                            "--", sys.executable, "-B", "test_calc.py"], cwd=repo, capture_output=True,
                           env=a.environment)
            return str(path)

        red = run("red")
        (repo / "calc.py").write_text("def add(a, b):\n    return a + b\n")
        green = run("green")
        a.git("-C", str(repo), "commit", "-qam", "fix")
        return ["--red", red, "--green", green, "--check", run("check")]

    def test_code_in_a_linked_worktree_closes_and_outlives_it(self):
        a = self.a
        self.ok(a.flow("done", "implement", *self.runs(self.b), *self.named, cwd=a.repo))
        self.ok(a.gate(self.record))
        a.git("-C", str(self.b), "commit", "-qm", "more", "--allow-empty")
        self.ok(a.gate(self.record))
        a.git("worktree", "remove", "--force", str(self.b))
        a.git("branch", "-D", "work")
        self.ok(a.gate(self.record))

    def test_runs_in_a_clone_are_refused(self):
        a = self.a
        clone = a.tmp / "clone"
        subprocess.run(["git", "clone", "-q", str(self.b), str(clone)], check=True, env=a.environment)
        for key, value in (("user.email", "t@example.invalid"), ("user.name", "t")):
            a.git("-C", str(clone), "config", key, value)
        refused = a.flow("done", "implement", *self.runs(clone), *self.named, cwd=clone)
        self.assertIn("shares no Git folder", refused.stderr)


class Small(Case):
    def test_a_relative_record_path_is_printed_once(self):
        env = self.env()
        self.ok(self.stated(env))
        env.edit("- [ ] Review", "- [x] Review")
        gate = subprocess.run([sys.executable, "-B", str(env.scripts / "validate_contracts.py"), "workflow",
                               ".mifal/flow.md", "--gate", "entry"], cwd=env.repo, capture_output=True, text=True,
                              env=env.environment)
        self.assertIn(f"--record {env.record}", gate.stderr)
        self.assertNotIn(".mifal/.mifal", gate.stderr)

    def test_a_file_untracked_since_start_is_named_or_refused(self):
        env = self.env()
        env.write("notes.txt", "mine\n")
        env.write("sub.py", "one\n")
        self.ok(self.stated(env))
        self.have(env, "implement", "tdd")
        flags = env.implemented()
        env.git("rm", "-q", "--cached", "notes.txt", "sub.py")
        env.git("commit", "-qm", "leave them out")
        env.write("sub.py", "two\n")
        flags[5] = env.check_run("again")
        refused = env.flow("done", "implement", *flags)
        self.assertIn("sub.py", refused.stderr)
        self.assertIn("changed since start", refused.stderr)
        self.assertNotIn("notes.txt", refused.stderr)
        env.write("sub.py", "one\n")
        flags[5] = env.check_run("restored")
        out = self.ok(env.flow("done", "implement", *flags))
        self.assertIn("untracked since start and in no commit: notes.txt, sub.py", out)

    def test_only_grilling_offers_the_interview_skills(self):
        env = self.env()
        self.assertIn("if you interview", self.ok(env.flow(*START, *READ_ENTRY)))
        self.ok(env.flow("done", "grilling", "--plan", str(env.plan())))
        self.ok(env.flow("branch", "yes", "--spec", "s.md", "--tickets", "t.md", "--builder", "implement",
                         "--request", "none: a fixture"))
        (env.repo / "s.md").write_text("spec\n")
        (env.repo / "t.md.in").write_text("ticket\n")
        self.have(env, "to-spec")
        self.ok(env.flow("done", "to-spec"))
        self.have(env, "to-tickets")
        (env.repo / "t.md").unlink(missing_ok=True)
        self.ok(env.flow("done", "to-tickets", "--ticket", "t.md.in"))
        shown = self.ok(env.flow())
        self.assertIn("step: implement", shown)
        self.assertNotIn("if you interview", shown)


class ReadOrder(Case):
    def test_a_body_read_after_the_red_run_is_noted_not_refused(self):
        env = self.env()
        self.ok(self.stated(env))
        self.have(env, "implement")
        flags = env.implemented()
        self.have(env, "tdd")
        out = self.ok(env.flow("done", "implement", *flags))
        self.assertIn("read order unproven: tdd", out)
        self.assertNotIn("unproven: implement", out)
        self.assertIn("read order unproven: tdd", env.text())
        self.ok(env.gate())

    def test_bodies_read_first_leave_no_note(self):
        env = self.env()
        self.ok(self.stated(env))
        self.have(env, "implement", "tdd")
        out = self.ok(env.flow("done", "implement", *env.implemented()))
        self.assertNotIn("unproven", out + env.text())


if __name__ == "__main__":
    unittest.main()
