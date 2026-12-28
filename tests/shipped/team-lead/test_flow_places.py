"""Where `flow` runs and what it leaves: Git layouts, no Git, the `mifal flow` front, and what each command records."""
import json
import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

from flow_env import READ_ENTRY, Env
from paths import SCRIPTS

LIB = SCRIPTS.parents[2] / "lib"
START = ["start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py"]


class FlowCase(unittest.TestCase):
    def env(self, **options):
        env = Env(**options)
        self.addCleanup(env.close)
        return env

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def have(self, env, *names, record=()):
        for name in names:
            self.ok(env.flow("load", name, "--have", *record))

    def stated(self, env, *extra):
        return env.flow(*START, "--single", "one function", "--stated", "make add return the sum", "--source",
                        str(env.repo / "request.md"), *READ_ENTRY, *extra)

    def passes(self, env, record=None):
        gate = env.gate(record)
        self.assertEqual(gate.returncode, 0, gate.stderr)
        return gate


class PlaceTests(FlowCase):
    def test_a_read_only_git_folder(self):
        env = self.env()
        self.ok(self.stated(env))
        flags = env.implemented()
        for path in [env.repo / ".git", *(env.repo / ".git").rglob("*")]:
            path.chmod(path.stat().st_mode & ~0o222)
        self.ok(env.flow())
        self.have(env, "implement", "tdd")
        self.ok(env.flow("done", "implement", *flags))
        self.passes(env)

    def test_nothing_new_in_git_status(self):
        env = self.env()
        self.ok(self.stated(env))
        self.assertEqual(env.git("status", "--porcelain", "--untracked-files=all"), "")

    def test_outside_git_the_record_is_named(self):
        env = self.env(git=False)
        refused = self.stated(env)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("outside Git the record must be named | fix: ", refused.stderr)
        self.assertIn("--record PATH", self.ok(env.flow()))
        record = env.out / "flow.md"
        self.ok(self.stated(env, "--record", str(record)))
        self.assertIn("step: implement", self.ok(env.flow("--record", str(record))))
        self.passes(env, record)
        self.have(env, "implement", "tdd", record=("--record", str(record)))
        done = env.flow("done", "implement", "--no-behaviour", "docs", "--check", "x.json", "--record", str(record))
        self.assertIn("need a Git repository", done.stderr)

    def test_a_linked_worktree_keeps_its_own_record(self):
        env = self.env()
        other = env.tmp / "linked"
        env.git("worktree", "add", "-q", "-b", "second", str(other))
        self.ok(env.flow(*START, *READ_ENTRY, cwd=other))
        self.assertTrue((other / ".mifal" / "flow.md").is_file())
        self.assertFalse(env.record.exists())
        self.ok(self.stated(env))
        self.assertEqual(env.git("-C", str(other), "status", "--porcelain", "--untracked-files=all"), "")

    def test_a_path_with_a_space(self):
        env = self.env(name="my repo")
        named = env.out / "a team" / "state.md"
        shown = self.ok(env.flow(*START, *READ_ENTRY, "--record", str(named)))
        command = next(line for line in shown.splitlines() if line.startswith("Next: "))[6:]
        self.assertIn(f"--record {shlex.quote(str(named))}", command)

        other = self.env(name="my repo")
        self.ok(self.stated(other))
        self.have(other, "implement", "tdd")
        self.ok(other.flow("done", "implement", *other.implemented()))
        self.passes(other)

    def test_a_printed_command_runs_as_printed(self):
        env = self.env(name="my repo")
        self.ok(env.flow(*START, *READ_ENTRY))
        shown = self.ok(env.flow())
        command = next(line for line in shown.splitlines() if line.startswith("Next: "))[6:]
        plan = env.plan()
        words = shlex.split(command.replace("FILE", shlex.quote(str(plan))))
        self.assertEqual(words[0], "python3")
        result = subprocess.run([sys.executable, *words[1:]], cwd=env.repo, capture_output=True, text=True,
                                env=env.environment)
        self.ok(result)


class FixLineTests(FlowCase):
    """A refusal's fix, run as printed, repairs the fault."""

    def fix(self, env, result):
        self.assertEqual(result.returncode, 1, result.stdout)
        line = next(line for line in result.stderr.splitlines() if " | fix: " in line)
        return line.split(" | fix: ", 1)[1]

    def shell(self, env, command):
        return subprocess.run(["/bin/bash", "-c", command.replace("python3 ", shlex.quote(sys.executable) + " ")],
                              cwd=env.repo, capture_output=True, text=True, env=env.environment)

    def test_a_missing_read(self):
        env = self.env(name="my repo")
        self.ok(self.stated(env))
        flags = env.implemented()
        refused = env.flow("done", "implement", *flags)
        for line in refused.stderr.splitlines():
            self.ok(self.shell(env, line.split(" | fix: ", 1)[1]))
        self.ok(env.flow("done", "implement", *flags))
        self.assertIn("- [x] Implement", env.text())

    def test_missing_router_reads(self):
        env = self.env()
        command = self.fix(env, env.flow(*START)).split("to print it: ", 1)[1]
        self.assertIn("-- end of body ", self.ok(self.shell(env, command)))
        self.assertFalse(env.record.exists())

    def test_an_index_somebody_else_wrote(self):
        env = self.env(name="my repo")
        self.ok(env.flow(*START, *READ_ENTRY))
        self.ok(env.flow("done", "grilling", "--plan", str(env.plan())))
        spec, ticket = env.out / "spec.md", env.out / "ticket.md"
        spec.write_text("spec\n")
        ticket.write_text("ticket\n")
        index = env.out / "notes.txt"
        index.write_text("mine\n")
        self.ok(env.flow("branch", "yes", "--spec", str(spec), "--tickets", str(index), "--builder", "implement",
                         "--request", "none: a fixture"))
        self.have(env, "to-spec")
        self.ok(env.flow("done", "to-spec"))
        self.have(env, "to-tickets")
        command = self.fix(env, env.flow("done", "to-tickets", "--ticket", str(ticket)))
        self.ok(self.shell(env, command.replace("--ticket FILE --ticket FILE", f"--ticket {ticket}")))
        self.assertEqual(index.with_name("notes.txt.bak").read_text(), "mine\n")

    def test_the_run_command_from_a_folder_below_the_root(self):
        env = self.env()
        self.ok(self.stated(env))
        self.have(env, "implement", "tdd")
        below = env.repo / "below"
        below.mkdir()
        shown = self.ok(env.flow(cwd=below))
        out = shown.split("run --out ")[1].split()[0]
        self.assertEqual(out, str(env.repo / ".mifal" / "red.json"))

    def test_a_skill_that_changed_since_its_read(self):
        env = self.env()
        self.ok(self.stated(env))
        self.ok(env.flow("load", "tdd"))
        env.record.write_text(re.sub(r"(tdd/SKILL.md \| agent: sha256:)\w{64}", r"\g<1>" + "0" * 64, env.text()))
        command = self.fix(env, env.flow("done", "implement"))
        self.assertTrue(command.endswith("flow.py load tdd"), command)
        self.ok(self.shell(env, command))
        self.passes(env)

    def test_a_refusal_found_by_the_gate_uses_the_callers_form(self):
        env = self.env()
        self.ok(env.flow(*START, *READ_ENTRY, "--read", "grilling"))
        decisions = env.out / "decisions.md"
        decisions.write_text("- a | source: x | cost: y | reversible: yes\n")
        self.ok(env.flow("done", "grilling", "--self-settled", str(decisions), "--away", "nobody is here"))
        decisions.write_text("changed\n")
        refused = env.flow()
        self.assertNotIn("mifal flow", refused.stdout + refused.stderr)

    def test_a_record_that_lost_its_mark_is_refused(self):
        env = self.env()
        self.ok(self.stated(env))
        env.edit("Flow: 1\n", "")
        self.assertIn("but no 'Flow: 1' line", env.gate().stderr)


class ViewTests(FlowCase):
    def test_long_paths_never_cut_the_next_command(self):
        env = self.env(name=("a repository with a long name " * 4).strip())
        self.ok(self.stated(env))
        self.have(env, "implement", "tdd")
        below = env.repo / "below"
        below.mkdir()
        shown = self.ok(env.flow(cwd=below))
        self.assertLessEqual(env.words(shown), 1500)
        self.assertRegex(shown, r"(?m)^Next: .* -- COMMAND$")
        command = next(line for line in shown.splitlines() if line.startswith("then: "))
        self.assertIn(str(env.repo / ".mifal" / "check.json"), command)


class FrontTests(FlowCase):
    def mifal(self, env, *args):
        code = ("import sys; sys.path.insert(0, sys.argv.pop(1)); from mifal.cli import main; "
                "sys.exit(main(sys.argv[1:]))")
        return subprocess.run([sys.executable, "-B", "-I", "-c", code, str(LIB), *args], cwd=env.repo,
                              capture_output=True, text=True, env=env.environment)

    @unittest.skipUnless(LIB.is_dir(), "the engine is not beside these scripts")
    def test_mifal_flow_is_the_same_program_and_prints_its_own_form(self):
        env = self.env()
        out = self.ok(self.mifal(env, "flow", *START, *READ_ENTRY))
        self.assertIn("Next: mifal flow load grilling", out)
        self.assertIn("Next: mifal flow load grilling", self.ok(self.mifal(env, "flow")))
        refused = self.mifal(env, "flow", "done", "implement")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("| fix: mifal flow", refused.stderr)
        self.assertIn("usage: mifal flow", self.ok(self.mifal(env, "flow", "--help")))
        self.assertIn("flow", self.ok(self.mifal(env, "--help")))
        self.assertFalse((Path.home() / ".agents" / "mifal" / "install-manifest.json").exists())


class RecordTests(FlowCase):
    def events(self, env):
        return [json.loads(line[2:]) for line in env.text().splitlines() if line.startswith("- {")]

    def test_done_records_the_default_boundary_and_an_override(self):
        env = self.env()
        self.ok(self.stated(env))
        flags = env.implemented()
        self.have(env, "implement", "tdd")
        self.ok(env.flow("done", "implement", "--boundary", "clear", "--reason", "the window is full", *flags))
        boundary = [e for e in self.events(env) if e["event"] == "boundary"]
        self.assertEqual([(e["step"], e["value"], e["reason"]) for e in boundary],
                         [("implement", "clear", "the window is full")])

    def test_load_prints_the_whole_body_and_records_the_read(self):
        env = self.env()
        self.ok(self.stated(env))
        out = self.ok(env.flow("load", "implement"))
        body = (self.pool() / "implement" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(body, out)
        self.assertIn("-- end of body ", out)
        self.assertRegex(env.text(), r"Loaded: \S*implement/SKILL.md \| agent: sha256:\w{64} printed by flow load")
        self.assertNotIn("Check: start implement", env.text())
        self.ok(env.flow("load", "tdd"))
        self.assertIn("Check: start implement | passed", env.text())
        self.passes(env)
        self.ok(env.flow("done", "implement", *env.implemented()))

    def test_load_without_a_record_says_how_to_record(self):
        env = self.env()
        self.assertIn("Pass --read tdd to start", self.ok(env.flow("load", "tdd")))

    def test_no_behaviour_needs_only_the_check(self):
        env = self.env()
        self.ok(self.stated(env))
        env.write("notes.md", "add\n")
        env.commit("docs")
        check = env.run("check", sys.executable, "-B", "-c", "pass")
        self.have(env, "implement", "tdd")
        self.ok(env.flow("done", "implement", "--no-behaviour", "docs only", "--check", check))
        self.passes(env)

    def test_an_unchanged_accepted_plan_is_reused_by_a_later_record(self):
        env = self.env()
        plan = env.plan()
        for folder in ("one", "two"):
            record = env.out / folder / "flow.md"
            self.ok(env.flow(*START, *READ_ENTRY, "--record", str(record)))
            self.ok(env.flow("done", "grilling", "--plan", str(plan), "--record", str(record)))

    def test_a_hand_kept_record_passes_with_its_note(self):
        env = self.env()
        self.ok(self.stated(env))
        hand = env.text().split("## Flow log")[0].replace("Flow: 1\n", "")
        env.record.write_text(hand, encoding="utf-8")
        self.assertIn("note: hand-kept record: ticks are not proven", self.passes(env).stderr)

    def test_a_record_with_the_mark_needs_its_log(self):
        env = self.env()
        self.ok(self.stated(env))
        env.record.write_text(env.text().split("## Flow log")[0], encoding="utf-8")
        gate = env.gate()
        self.assertEqual(gate.returncode, 1)
        self.assertIn("'Scope' is ticked but flow holds no evidence", gate.stderr)

    def test_the_bare_view_without_a_record(self):
        env = self.env()
        self.assertIn("No open flow record. Start: ", self.ok(env.flow()))

    def test_the_bare_view_names_the_teams_open_record_instead_of_a_new_start(self):
        env = self.env()
        team = ("--record", ".team/state.md")
        self.ok(self.stated(env, *team))
        said = self.ok(env.flow())
        self.assertIn(str(env.repo / ".team" / "state.md"), said)
        self.assertIn(f"flow.py --record .team/state.md", said)
        self.assertNotIn("Start:", said)
        below = env.repo / "docs"
        self.assertIn(f"--record {env.repo / '.team' / 'state.md'}", self.ok(env.flow(cwd=below)))
        self.assertIn("step: implement", self.ok(env.flow(*team)))
        self.assertFalse(env.record.exists(), "the view writes nothing")
        self.ok(self.stated(env))
        self.assertIn("step: implement", self.ok(env.flow()))
        self.assertNotIn("state.md", self.ok(env.flow()))
        self.ok(env.flow("stop", "--reason", "the fixture moves"))
        self.assertIn("--record .team/state.md", self.ok(env.flow()))

    def test_a_closed_or_foreign_team_state_changes_nothing_in_the_bare_view(self):
        env = self.env()
        plain = self.ok(env.flow())
        self.assertIn("No open flow record. Start: ", plain)
        state = env.write(".team/state.md", "# Team state\n\n## Mission\nhello\n")
        self.assertEqual(self.ok(env.flow()), plain)
        state.write_bytes(b"\xff\xfe")
        self.assertEqual(self.ok(env.flow()), plain)
        for entry in ("{not json", "[1]", "[" * 100_000 + "]" * 100_000):
            with self.subTest(entry=entry[:9]):
                state.write_text(f"## Workflow\nFlow: 1\n\n## Flow log\n- {entry}\n", encoding="utf-8")
                self.assertEqual(self.ok(env.flow()), plain)
        state.unlink()
        self.ok(self.stated(env, "--record", ".team/state.md"))
        self.ok(env.flow("stop", "--reason", "the fixture ends", "--record", ".team/state.md"))
        self.assertTrue(state.is_file())
        self.assertEqual(self.ok(env.flow()), plain)

    @staticmethod
    def pool():
        return Path.home() / ".agents" / "skills"


if __name__ == "__main__":
    unittest.main()
