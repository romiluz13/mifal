"""What a lead adds to a brief: what the human reserves or grants, the latitude, and the ring that reports back."""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from flow_env import READ_ENTRY, Env
from paths import SCRIPTS

START = ["start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py"]
MINIMAL = ["--goal", "make add return the sum", "--done", "sum is right: python3 test_calc.py", "--stop",
           "Stop after two failed attempts."]
STATED = ["--single", "one function", "--stated", "make add return the sum", "--source", "request.md"]


class LeadCase(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.addCleanup(self.env.close)
        self.team = ["--record", str(self.env.repo / ".team" / "state.md")]
        self.state = self.env.repo / ".team" / "state.md"
        self.ok(self.env.flow(*START, *STATED, *READ_ENTRY, *self.team))
        for name in ("implement", "tdd"):
            self.ok(self.env.flow("load", name, "--have", *self.team))

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def brief(self, *extra, number="7", role="implementer", env=None):
        return self.env.flow("brief", number, "--role", role, *MINIMAL, *extra, *self.team, env=env)

    def section(self, name, number="7"):
        text = (self.state.parent / "tasks" / f"{number}.md").read_text(encoding="utf-8")
        return text.split(f"\n## {name}\n", 1)[1].split("\n## ", 1)[0]


class ReservedTests(LeadCase):
    DEFAULT = "Pushing, publishing, deploying, merging to a main branch, messaging anyone outside the team,"

    def reserve(self, *lines):
        self.state.write_text(self.state.read_text(encoding="utf-8").replace(
            "\n## Workflow\n", "\n## Reserved\n" + "\n".join(lines) + "\n\n## Workflow\n", 1), encoding="utf-8")

    def test_what_the_human_reserves_adds_to_the_default_list(self):
        self.reserve("- Changing a member's model.", "- Any new dependency.")
        self.ok(self.brief())
        said = self.section("Reserved")
        for line in (self.DEFAULT, "- Changing a member's model.", "- Any new dependency."):
            self.assertIn(line, said)
        self.assertIn("\n\nThe human also reserves, on the same terms:\n- Changing", said)

    def test_a_grant_qualifies_the_list_in_the_humans_words(self):
        self.reserve("- Any new dependency.", '- Granted: push agent/x to origin | "you may push agent/x" | ../request.md')
        self.env.write("request.md", "make add return the sum. Yes, you may push agent/x.\n")
        self.ok(self.brief())
        said = self.section("Reserved")
        self.assertIn(self.DEFAULT, said)
        self.assertIn('The human granted this and nothing beyond it: push agent/x to origin, in the words "you may push '
                      f'agent/x" ({self.env.repo / "request.md"}).', said)
        self.assertIn("- Any new dependency.", said)
        self.assertNotIn("Granted:", said)

    def test_a_grant_without_the_humans_words_writes_no_brief(self):
        self.env.write("request.md", "make add return the sum\n")
        for line in ("Granted: push agent/x", 'Granted: push agent/x | "you may" |',
                     "Granted: push agent/x | you may | the chat",
                     'Granted: push agent/x | "you may push it" | ../request.md', 'Granted: WHAT | "QUOTE" | SOURCE',
                     f'Granted: push agent/x | "you may push it" | {self.state}'):
            with self.subTest(line=line):
                before = self.state.read_text(encoding="utf-8")
                self.reserve(line)
                refused = self.brief()
                self.assertEqual(refused.returncode, 1, refused.stdout)
                self.assertIn('Granted: WHAT | "QUOTE" | SOURCE', refused.stderr)
                self.assertFalse((self.state.parent / "tasks" / "7.md").exists())
                self.state.write_text(before, encoding="utf-8")


class LatitudeTests(LeadCase):
    def latitude(self, number):
        text = (self.state.parent / "tasks" / f"{number}.md").read_text(encoding="utf-8")
        return re.search(r"(?m)^latitude: (.*)$", text).group(1)

    def test_a_brief_carries_the_latitude_the_lead_gives_and_else_the_roles_own_default(self):
        self.env.commit("work to review")
        for number, (role, default, needs) in enumerate((
                ("implementer", "do-tell", []), ("reviewer", "look", []), ("researcher", "look", []),
                ("griller", "look", ["--plan", str(self.env.plan())])), 1):
            with self.subTest(role=role):
                described = json.loads((SCRIPTS.parent / "roles" / role / "role.json").read_text(encoding="utf-8"))
                self.assertEqual(described["defaultLatitude"], default)
                self.ok(self.brief(*needs, number=str(number), role=role))
                self.assertEqual(self.latitude(number), default)
                self.ok(self.brief(*needs, "--latitude", "propose", number=f"{number}0", role=role))
                self.assertEqual(self.latitude(f"{number}0"), "propose")

    def test_an_unknown_latitude_writes_no_brief(self):
        refused = self.brief("--latitude", "free")
        self.assertEqual(refused.returncode, 1, refused.stderr)
        self.assertIn("--latitude is one of look, propose, do-tell, own", refused.stderr)
        self.assertFalse((self.state.parent / "tasks" / "7.md").exists())


class RingTests(LeadCase):
    """The ring is run as a worker gets it: copied out of the written brief and typed into bash."""
    TUI = {"HC_TERMINAL_ID": ""}
    DESKTOP = {"HC_TERMINAL_ID": "t4"}

    def typed(self, commands):
        """Each program `commands` reach through bash, with its arguments, one call a line."""
        home, log = self.env.tmp / "home", self.env.tmp / "calls"
        guard = home / ".agents/mifal/tools/herdr_adapter/guard_send.py"
        guard.parent.mkdir(parents=True, exist_ok=True)
        guard.write_text("import os, sys\nopen(os.environ['CALLS'], 'a').write("
                         "repr(['guard_send', *sys.argv[1:]]) + '\\n')\n", encoding="utf-8")
        stubs = self.env.tmp / "stubs"
        stubs.mkdir(exist_ok=True)
        for name in ("herdr", "hc"):
            stub = stubs / name
            stub.write_text("#!/usr/bin/env python3\nimport os, sys\nopen(os.environ['CALLS'], 'a').write("
                            f"repr(['{name}', *sys.argv[1:]]) + '\\n')\n", encoding="utf-8")
            stub.chmod(0o755)
        log.write_text("", encoding="utf-8")
        for command in commands:
            done = subprocess.run(["bash", "-c", command], capture_output=True, text=True, cwd=self.env.tmp, env=dict(
                self.env.environment, HOME=str(home), CALLS=str(log), HC_TERMINAL_ID="t77",
                PATH=f"{stubs}{os.pathsep}{os.environ['PATH']}"))
            self.assertEqual((done.returncode, done.stderr), (0, ""), command)
        return log.read_text(encoding="utf-8").splitlines()

    def commands(self, number="7"):
        """The commands the brief tells the worker to type, in its order."""
        return re.findall(r"`((?:herdr|hc|python3) [^`]+)`", self.section("How to ring", number))

    def test_the_ring_reaches_the_lead_on_the_tui(self):
        self.ok(self.brief("--ring", "boss", env=self.TUI))
        path = self.state.parent / "tasks" / "7.md"
        self.assertEqual(self.typed(self.commands()), [
            "['herdr', 'agent', 'wait', 'boss', '--until', 'idle', '--until', 'done', '--timeout', '60000']",
            f"['guard_send', 'boss', 'DONE 7 {path}']"])
        said = self.section("How to ring")
        self.assertIn(f"first write the full report to `{path}`", said)
        self.assertIn("`HELD 7 <approval needed>`", said)
        self.assertNotIn("hc ", said)

    def test_the_ring_reaches_the_lead_in_desktop_by_its_address(self):
        self.ok(self.brief("--ring", "t4", number="7.2", env=self.DESKTOP))
        path = self.state.parent / "tasks" / "7.2.md"
        self.assertEqual(self.typed(self.commands("7.2")), [
            "['hc', 'read', '--lines', '0', 't4']", f"['hc', 'send', 't4', 'DONE 7.2 {path}']"])
        said = self.section("How to ring", "7.2")
        self.assertIn("`$HC_TERMINAL_ID` in your own shell is yours", said)
        self.assertNotIn("herdr agent", said)

    def test_a_name_a_shell_could_run_or_split_writes_no_brief(self):
        for name in ("", "two words", "$(touch owned)", "`touch owned`", "a;b", '"x"', "-x", "$HC_TERMINAL_ID"):
            with self.subTest(name=name):
                refused = self.brief(f"--ring={name}", env=self.TUI)
                self.assertEqual(refused.returncode, 1, refused.stderr)
                self.assertIn("--ring needs", refused.stderr)
                self.assertFalse((self.state.parent / "tasks" / "7.md").exists())

    def test_a_brief_without_a_lead_to_ring_says_nothing_of_it(self):
        self.ok(self.brief())
        self.assertNotIn("\n## How to ring\n", (self.state.parent / "tasks" / "7.md").read_text(encoding="utf-8"))


class TeamGrillingTests(unittest.TestCase):
    def test_a_team_is_not_offered_the_solo_form_that_flow_refuses_it(self):
        env = Env()
        self.addCleanup(env.close)
        for record, offered in ([], True), (["--record", ".team/state.md"], False):
            with self.subTest(record=record):
                view = env.flow(*START, *READ_ENTRY, *record, cwd=env.repo).stdout
                self.assertIn("Evidence: the interview: ", view)
                self.assertIn("an accepted plan (--plan FILE)", view)
                self.assertEqual("--self-settled" in view, offered)
                env.flow("stop", "--reason", "the fixture ends", *record)


class RecordFolderTests(unittest.TestCase):
    """The record's own folder is not the work: a check run outlives what flow and the lead write there."""
    CHANGED = "the content changed during or after --check"

    def proven(self, record, tracked=False):
        """A build up to its check run, whose folder git does not ignore; returns it with `done implement`."""
        env = Env()
        self.addCleanup(env.close)
        env.write(".team-notes.md", "here before the start\n")
        named = ["--record", record]
        for args in ([*START, *STATED, *READ_ENTRY], ["load", "implement", "--have"], ["load", "tdd", "--have"]):
            done = env.flow(*args, *named)
            self.assertEqual(done.returncode, 0, done.stderr)
        red = env.check_run("red")
        env.fix_code()
        green = env.check_run("green")
        env.git("add", "calc.py", *([record] if tracked else []))
        env.git("commit", "-qm", "fix")
        return env, ["done", "implement", "--red", red, "--green", green, "--check", env.check_run(), *named]

    def test_a_check_run_outlives_a_change_in_the_records_folder(self):
        for record, tracked in ((".team/state.md", False), (".team/state.md", True), (".mine/flow.md", False),
                                (".mine/flow.md", True), ("flow.md", False), ("flow.md", True)):
            for staged in (False, True):
                with self.subTest(record=record, tracked=tracked, staged=staged):
                    env, done = self.proven(record, tracked)
                    path = env.repo / record
                    path.write_text(path.read_text(encoding="utf-8") + "\n## Progress log\n- accepted 1\n", encoding="utf-8")
                    if "/" in record:
                        env.write(f"{path.parent.name}/tasks/1.md", "a return\n")
                    if staged:
                        env.git("add", record)
                    closed = env.flow(*done)
                    self.assertEqual(closed.returncode, 0, closed.stderr)

    def test_a_change_beside_the_records_folder_still_refuses(self):
        for name in (".team-notes.md", ".teams/state.md", "docs/.team/state.md", "calc.py", ".team.md"):
            with self.subTest(changed=name):
                env, done = self.proven(".team/state.md")
                env.write(name, "changed after the check\n")
                refused = env.flow(*done)
                self.assertEqual(refused.returncode, 1, refused.stdout)
                self.assertIn(self.CHANGED, refused.stderr)

    def test_an_older_loose_file_that_went_after_the_check_still_refuses(self):
        env, done = self.proven(".team/state.md")
        (env.repo / ".team-notes.md").unlink()
        refused = env.flow(*done)
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertEqual(refused.stderr.count("refused:"), 1, refused.stderr)
        self.assertIn(self.CHANGED, refused.stderr)

    def test_an_ignored_input_the_check_named_counts_unless_it_is_in_the_records_folder(self):
        for named, code in (("local.cfg", 1), ("settings", 1), (".team", 0)):
            with self.subTest(path=named):
                env, done = self.proven(".team/state.md")
                env.write(".git/info/exclude", "local.cfg\nsettings/\n")
                inside = env.write(named if named.endswith(".cfg") else f"{named}/more.cfg", "a = 1\n")
                out = env.out / "named.json"
                ran = subprocess.run([sys.executable, "-B", str(env.scripts / "validate_contracts.py"), "run", "--out", str(out),
                                      "--path", named, "--", sys.executable, "-B", "test_calc.py"], cwd=env.repo,
                                     env=env.environment, capture_output=True, text=True)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                inside.write_text("a = 2\n", encoding="utf-8")
                done[done.index("--check") + 1] = str(out)
                closed = env.flow(*done)
                self.assertEqual(closed.returncode, code, closed.stderr)
                self.assertEqual(self.CHANGED in closed.stderr, bool(code))


class PathTests(LeadCase):
    def test_the_brief_is_named_by_the_full_path_that_a_prompt_needs(self):
        (self.env.tmp / ".agents").symlink_to(Path.home() / ".agents")
        said = self.ok(self.brief(env={"HOME": str(self.env.tmp)}))
        self.assertIn(f"Wrote {self.state.parent / 'tasks' / '7.md'}. ", said)


class LateStatedTests(unittest.TestCase):
    """The request stated the behaviour, but `start` was not told: the refusal names each way on, typed as shown."""

    SAID = {"GOAL": "'add returns the sum'", "CLAIM: CHECK": "sum: python3 test_calc.py",
            "NAMES": "engineering-workflow,ask-matt", "WHY": "'it is one function'", '"WHY"': "'it is one function'",
            '"WORDS"': "'make add return the sum'", "WHERE": "request.md", "NEW-PATH": ".team/second.md"}

    def ways(self, *record):
        env = Env()
        self.addCleanup(env.close)
        self.assertEqual(env.flow(*START, *READ_ENTRY, "--read", "grilling", *record).returncode, 0)
        refused = env.flow("done", "grilling", "--stated", "make add return the sum", "--source", "request.md", *record)
        self.assertEqual(refused.returncode, 1, refused.stdout)
        small, human = refused.stderr.strip().split(" | fix: ", 1)[1].split("; or, to interview the human: ")
        return env, small.split(", then "), human

    def type(self, env, command):
        for name in sorted(self.SAID, key=len, reverse=True):
            command = re.sub(rf"(?<![\w-]){re.escape(name)}(?![\w-])", lambda _: self.SAID[name], command)
        done = subprocess.run(["bash", "-c", command], cwd=env.repo, env=env.environment, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, command + done.stderr)
        return done.stdout

    def test_the_refusal_leads_to_a_record_that_stands_at_implement(self):
        for record in ([], ["--record", ".team/state.md"]):
            with self.subTest(record=record):
                env, small, _ = self.ways(*record)
                self.assertIn("Stopped unfinished", self.type(env, small[0]))
                self.assertIn("step: implement", self.type(env, small[1]))

    def test_the_refusal_also_leads_back_to_the_interview(self):
        env, _, human = self.ways()
        self.assertIn("step: branch", self.type(env, human))


if __name__ == "__main__":
    unittest.main()
