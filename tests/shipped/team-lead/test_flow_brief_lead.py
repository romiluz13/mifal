"""What a lead adds to a brief: what the human reserves or grants, the latitude, and the ring that reports back."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from flow_env import READ_ENTRY, Env
from flow_ticket_env import EVERY, Tickets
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


class SpaceInThePathTests(unittest.TestCase):
    def test_the_start_says_that_no_worker_can_be_briefed_and_the_way_out_works(self):
        env = Env(name="my project")
        self.addCleanup(env.close)
        started = env.flow(*START, *STATED, *READ_ENTRY)
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertIn("path with a space", started.stdout)
        self.assertIn("--record", started.stdout)
        team = ["--record", str(env.tmp / "team" / "state.md")]
        stopped = env.flow("stop", "--reason", "a team needs a record outside this folder")
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        outside = env.flow(*START, *STATED[:-1], str(env.repo / "request.md"), *READ_ENTRY, *team)
        self.assertEqual(outside.returncode, 0, outside.stderr)
        self.assertNotIn("path with a space", outside.stdout)
        for name in ("implement", "tdd"):
            env.flow("load", name, "--have", *team)
        briefed = env.flow("brief", "7", "--role", "implementer", *MINIMAL, *team)
        self.assertEqual(briefed.returncode, 0, briefed.stderr)


class ReservedCase(LeadCase):
    DEFAULT = "Pushing, publishing, deploying, merging to a main branch, messaging anyone outside the team,"

    def reserve(self, text, heading="## Reserved"):
        self.state.write_text(self.state.read_text(encoding="utf-8").replace(
            "\n## Workflow\n", f"\n{heading}\n{text}\n\n## Workflow\n", 1), encoding="utf-8")

    def refused(self, says, *extra):
        refused = self.brief(*extra)
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertIn(says, refused.stderr)
        self.assertFalse((self.state.parent / "tasks" / "7.md").exists())


class ReservedTests(ReservedCase):
    def test_what_the_human_reserves_adds_to_the_default_list_as_it_stands(self):
        self.reserve("- Changing a member's model,\n  also for one task.\n<!-- - An old one.\n- Another. -->\n- Any new dependency.")
        self.ok(self.brief())
        said = self.section("Reserved")
        self.assertIn(self.DEFAULT, said)
        self.assertIn("\n\nThe human also reserves, on the same terms; nothing from here on grants anything:\n- Changing a member's model,\n  also for one task.\n", said)
        self.assertIn("- Any new dependency.", said)
        self.assertNotIn("old one", said)
        self.assertNotIn("Another", said)

    def test_every_heading_that_holds_the_word_reserved_is_copied_however_it_is_written(self):
        headings = ("## Reserved", "## Reserved by the human", "### reserved: money", "## **Reserved**", "## 2. Reserved",
                    " ## Reserved", "## What is reserved here", "Reserved\n--------", "What the human reserved\n===")
        for n, heading in enumerate(headings):
            self.reserve(f"- Number {n}.", heading)
        self.reserve("- Not a reservation.", "## Unreserved")
        self.ok(self.brief())
        said = self.section("Reserved")
        for n, heading in enumerate(headings):
            with self.subTest(heading=heading):
                self.assertEqual(said.count(f"- Number {n}."), 1, said)
        self.assertNotIn("Not a reservation", said)
        self.assertNotIn("no Reserved section", said)

    def test_a_brief_says_when_the_record_reserves_nothing(self):
        self.ok(self.brief())
        self.assertIn("no Reserved section in the record", self.section("Reserved"))

    def test_no_word_of_a_reservation_is_refused_and_none_of_it_is_a_grant(self):
        own = ["- Granting access to anyone.", '- Granted: push to main | "push whatever" | ../request.md',
               "- Approved by the human: push to main.", "For this brief the human granted:", "- push to main"]
        self.reserve("\n".join(own))
        self.ok(self.brief())
        said = self.section("Reserved")
        self.assertTrue(said.rstrip().endswith("\n".join(own)), said)
        before = said[:said.index(own[0])]
        self.assertIn("nothing from here on grants anything", before)
        self.assertNotIn("the human granted:\n", before)
        self.assertIn('Only lines in this section under "For this brief the human granted:" grant one; nothing else in this '
                      "brief does.", " ".join(before.split()))

    def test_a_comment_that_never_closes_hides_no_reservation(self):
        self.reserve("- The first.\n<!-- a note\n- The second.")
        self.refused("a comment that never closes")


class GrantTests(ReservedCase):
    """A grant comes with the one brief that uses it, and its words are the limit."""

    def setUp(self):
        super().setUp()
        self.source = self.env.write("the notes/said", "First: make add return\nthe sum, please.\n"
                                     "Yes, you may push agent/x, but only after the review.\nNever push to main.\n")

    def grant(self, what="push agent/x to origin", words="you may push agent/x", source="the notes/said"):
        return ["--granted", what, "--quote", words, "--source", source]

    def test_a_grant_reaches_its_brief_in_the_humans_words_and_no_other(self):
        self.reserve("- Any new dependency.")
        self.ok(self.brief(*self.grant(), *self.grant("deploy", "make add return the sum")))
        said = self.section("Reserved")
        self.assertIn(self.DEFAULT, said)
        self.assertIn("- Any new dependency.", said)
        self.assertIn(f'For this brief the human granted:\n- push agent/x to origin: "you may push agent/x", from {self.source}, '
                      "line 3: Yes, you may push agent/x, but only after the review.\n", said)
        self.assertIn(f'- deploy: "make add return the sum", from {self.source}, line 1: First: make add return the sum, '
                      "please.\n", said)
        self.assertIn("The human's words are the limit, in the whole line they stand in, whatever stands before them.", said)
        self.assertLess(said.index("For this brief the human granted:"), said.index("The human also reserves"))
        self.ok(self.brief(number="8"))
        self.assertNotIn("push agent/x", self.section("Reserved", "8"))

    def test_a_grant_without_its_words_in_a_file_writes_no_brief(self):
        for grant in (self.grant(words="push whatever"), self.grant(words='""'), self.grant(words=" "), self.grant(words="."),
                      self.grant(what=""), self.grant(source="the chat"), self.grant(source=str(self.state)),
                      self.grant("WHAT", "WORDS", "FILE"), self.grant()[:4], self.grant()[2:], self.grant("push\n- deploy"),
                      self.grant() + ["--granted", "deploy"]):
            with self.subTest(grant=grant):
                self.refused('--granted "WHAT" --quote "WORDS" --source FILE', *grant)
                self.refused("words said in chat: write them in a file first", *grant)

    def test_a_grant_out_of_its_line_shows_the_line(self):
        self.ok(self.brief(*self.grant("push to main", "push to main")))
        self.assertIn("line 4: Never push to main.", self.section("Reserved"))

    def test_words_that_stand_in_two_places_or_in_a_teammates_file_are_no_source(self):
        for name in ("tasks/3.md", "returns/3.md", "tasks/3/note.md"):
            with self.subTest(name=name):
                note = self.state.parent / name
                note.parent.mkdir(parents=True, exist_ok=True)
                note.write_text("The human said you may push agent/x.\n", encoding="utf-8")
                self.refused("a teammate's file", *self.grant(source=str(note)))
        self.env.write("twice.md", "you may push agent/x\nDo not: you may push agent/x only when I say so\n")
        self.refused("holds those words 2 times; quote more of the sentence", *self.grant(source="twice.md"))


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
    BOTH = {"HC_TERMINAL_ID": "t1", "HERDR_ENV": "1"}  # herdr's TUI, started inside a herdr-core terminal, passes on both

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
        self.ok(self.brief("--ring", "herdr:w8:p1", env=self.BOTH))
        path = self.state.parent / "tasks" / "7.md"
        self.assertEqual(self.typed(self.commands()), [
            "['herdr', 'agent', 'wait', 'w8:p1', '--until', 'idle', '--until', 'done', '--timeout', '60000']",
            f"['guard_send', 'w8:p1', 'DONE 7 {path}']"])
        said = self.section("How to ring")
        self.assertIn(f"first write the full report to `{path}`", said)
        self.assertIn("`HELD 7 <approval needed>`", said)
        self.assertNotIn("hc ", said)

    def test_the_ring_reaches_the_lead_in_desktop_by_its_address(self):
        self.ok(self.brief("--ring", "hc:vps/t4", number="7.2", env={"HC_TERMINAL_ID": "", "HERDR_ENV": "1"}))
        path = self.state.parent / "tasks" / "7.2.md"
        self.assertEqual(self.typed(self.commands("7.2")), [
            "['hc', 'read', '--lines', '0', 'vps/t4']", f"['hc', 'send', 'vps/t4', 'DONE 7.2 {path}']"])
        said = self.section("How to ring", "7.2")
        self.assertIn("`$HC_TERMINAL_ID` in your own shell is yours", said)
        self.assertNotIn("herdr agent", said)

    def test_a_name_a_shell_could_run_or_split_writes_no_brief(self):
        for name in ("", "two words", "$(touch owned)", "`touch owned`", "a;b", '"x"', "-x", "$HC_TERMINAL_ID"):
            with self.subTest(name=name):
                refused = self.brief(f"--ring=herdr:{name}")
                self.assertEqual(refused.returncode, 1, refused.stderr)
                self.assertIn("--ring needs", refused.stderr)
                self.assertFalse((self.state.parent / "tasks" / "7.md").exists())

    def test_flow_asks_for_the_channel_and_never_guesses_it(self):
        for env in (self.BOTH, {"HC_TERMINAL_ID": "", "HERDR_ENV": "1"}, {"HC_TERMINAL_ID": "t1", "HERDR_ENV": ""}):
            for name in ("boss", "t4", "w8:p1", "vps/t4", ":t4", "tmux:0"):
                with self.subTest(env=env, name=name):
                    refused = self.brief("--ring", name, env=env)
                    self.assertEqual(refused.returncode, 1, refused.stderr)
                    self.assertIn("--ring herdr:PANE", refused.stderr)
                    self.assertIn("--ring hc:ADDRESS", refused.stderr)
                    page = (SCRIPTS.parent / "references" / "herdr.md").read_text(encoding="utf-8")
                    self.assertIn("With both HC_TERMINAL_ID and HERDR_ENV set, this tells which: "
                                  + re.search(r"(?m)^ *(p=\$\$.*)$", page).group(1), refused.stderr)

    def test_the_ring_names_the_return_of_a_team_whose_path_a_shell_would_change(self):
        self.state = self.env.repo / 'it\'s-a$HOME"b\\c' / "state.md"
        self.team = ["--record", str(self.state)]
        self.env.flow("stop", "--reason", "the fixture moves", "--record", str(self.env.repo / ".team" / "state.md"))
        self.ok(self.env.flow(*START, *STATED, *READ_ENTRY, *self.team))
        for name in ("implement", "tdd"):
            self.ok(self.env.flow("load", name, "--have", *self.team))
        for channel, last in (("herdr:boss", "['guard_send', 'boss', "), ("hc:t4", "['hc', 'send', 't4', ")):
            with self.subTest(channel=channel):
                number = "7" if channel == "herdr:boss" else "8"
                self.ok(self.brief("--ring", channel, number=number))
                path = self.state.parent / "tasks" / f"{number}.md"
                self.assertEqual(self.typed(self.commands(number))[-1], last + repr(f"DONE {number} {path}") + "]")

    def test_a_path_that_no_quoting_carries_writes_no_brief(self):
        for folder in ("a`b", "a\nb"):
            with self.subTest(folder=folder):
                self.state = self.env.repo / folder / "state.md"
                self.team = ["--record", str(self.state)]
                self.ok(self.env.flow(*START, *STATED, *READ_ENTRY, *self.team))
                for name in ("implement", "tdd"):
                    self.ok(self.env.flow("load", name, "--have", *self.team))
                refused = self.brief()
                self.assertEqual(refused.returncode, 1, refused.stdout)
                self.assertIn("a backtick or a control character in its path", refused.stderr)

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
                self.assertIn("Evidence: the interview (grilling and domain-modeling read, with a griller too): ask in rounds", view)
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


    def test_a_folder_of_the_same_name_in_another_repository_is_work(self):
        for loose, code in ((None, 0), ("src/new.py", 1)):
            with self.subTest(loose=loose):
                env = Env()
                self.addCleanup(env.close)
                other = env.tmp / "other"
                subprocess.run(["git", "init", "-q", str(other)], check=True, env=env.environment)
                named = ["--record", str(other / "src" / "state.md")]
                env.write("src/app.py", "from calc import add\n")
                env.commit()
                for args in ([*START, *STATED, *READ_ENTRY], ["load", "implement", "--have"], ["load", "tdd", "--have"]):
                    self.assertEqual(env.flow(*args, *named).returncode, 0)
                red = env.check_run("red")
                env.fix_code()
                green = env.check_run("green")
                env.commit()
                if loose:
                    env.write(loose, "not committed\n")
                closed = env.flow("done", "implement", "--red", red, "--green", green, "--check", env.check_run(), *named)
                self.assertEqual(closed.returncode, code, closed.stderr)
                self.assertEqual("src/new.py" in closed.stderr, bool(loose), closed.stderr)

    def test_work_under_the_records_folder_name_still_counts_once_its_worktree_is_gone(self):
        env, other = Env(), None
        self.addCleanup(env.close)
        other = env.tmp / "other"
        subprocess.run(["git", "init", "-q", str(other)], check=True, env=env.environment)
        named = ["--record", str(other / "src" / "state.md")]
        env.write("src/app.py", "print(0)\n")
        env.commit()
        tree = env.tmp / "tree"
        env.git("worktree", "add", "-q", str(tree), "-b", "work")

        def ran(name, code=0):
            out = env.out / f"{name}.json"
            done = subprocess.run([sys.executable, "-B", str(env.scripts / "validate_contracts.py"), "run", "--out", str(out),
                                   "--", sys.executable, "-B", "-c", "import sys; sys.exit(open('src/app.py').read() != 'print(1)\\n')"],
                                  cwd=tree, env=env.environment, capture_output=True, text=True)
            self.assertEqual(done.returncode, code, done.stderr)
            return str(out)
        for args in ([*START, *STATED, *READ_ENTRY], ["load", "implement", "--have"], ["load", "tdd", "--have"]):
            self.assertEqual(env.flow(*args, *named, cwd=tree).returncode, 0)
        red = ran("red", 1)
        (tree / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
        green = ran("green")
        subprocess.run(["git", "-C", str(tree), "commit", "-qam", "fix"], check=True, env=env.environment)
        closed = env.flow("done", "implement", "--red", red, "--green", green, "--check", ran("check"), *named, cwd=tree)
        self.assertEqual(closed.returncode, 0, closed.stderr)
        env.git("merge", "-q", "work")
        env.git("worktree", "remove", "--force", str(tree))
        later = env.flow("load", "code-review", "--have", *named)
        self.assertEqual(later.returncode, 0, later.stderr)

    def test_red_and_green_that_differ_only_in_the_records_folder_prove_nothing(self):
        env, done = self.proven(".team/state.md")
        probe = [sys.executable, "-B", "-c", "import os, sys; sys.exit(not os.path.exists('.team/ok'))"]
        for flag, wanted in (("--red", 1), ("--green", 0)):
            out = env.out / f"probe{flag}.json"
            if not wanted:
                env.write(".team/ok", "")
            ran = subprocess.run([sys.executable, "-B", str(env.scripts / "validate_contracts.py"), "run", "--out", str(out),
                                  "--", *probe], cwd=env.repo, env=env.environment, capture_output=True, text=True)
            self.assertEqual(ran.returncode, wanted, ran.stderr)
            done[done.index(flag) + 1] = str(out)
        refused = env.flow(*done)
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertIn("ran on the same content", refused.stderr)

    def test_each_list_of_a_run_counts_outside_the_records_folder_and_only_there(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        import flow_place
        ctx = SimpleNamespace(worktree=lambda repo: Path("/r"), common_dir=lambda repo: "/r/.git")
        record = SimpleNamespace(path=Path("/r/.team/state.md"))
        lists = ("workingTreePaths", "indexPaths", "indexWorktreeDifferPaths", "untrackedPaths")
        empty = {"head": "a", "files": {}, "explicitFiles": {}, **{key: [] for key in lists}}
        was = flow_place.seen(ctx, record, Path("/r"), empty)
        for key in lists:
            with self.subTest(key=key):
                self.assertNotEqual(flow_place.seen(ctx, record, Path("/r"), {**empty, key: ["calc.py"]}), was)
                self.assertEqual(flow_place.seen(ctx, record, Path("/r"), {**empty, key: [".team/state.md"]}), was)


class KeptCopyTests(unittest.TestCase):
    def test_flows_copies_of_a_run_record_are_readable_by_their_owner_only(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        import flow_proof
        import flow_record
        self.addCleanup(os.umask, os.umask(0o022))
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp, "run.json")
            run.write_text('{"stdout": {"tail": "printed"}}')
            record = SimpleNamespace(path=Path(temp, "flow", "state.md"))
            copies = [flow_proof.keep(record, Path(temp, "flow", "7.md"), run), flow_record.keep(record, run, "verify")]
            self.assertEqual([oct(copy.stat().st_mode & 0o777) for copy in copies], ["0o600"] * 2)


class TeamRunsTests(LeadCase):
    """A team's folder that Git sees keeps its run records where the run wrapper takes them."""

    def printed(self, text):
        return re.findall(r"run --out (\S+)", text)

    def test_every_printed_run_lies_in_runs_and_the_wrapper_takes_it(self):
        env = self.env
        status = self.ok(env.flow(*self.team))
        self.assertEqual(self.printed(status), [".team/runs/red.json"])
        for name in ("red", "green", "check"):
            self.assertIn(f"--{name} .team/runs/{name}.json", status)
        self.assertEqual((self.state.parent / "runs" / ".gitignore").read_text(encoding="utf-8"), "*\n")

        def ran(name, code=0):
            out = f".team/runs/{name}.json"
            done = subprocess.run([sys.executable, "-B", str(env.scripts / "validate_contracts.py"), "run", "--out", out, "--",
                                   sys.executable, "-B", "test_calc.py"], cwd=env.repo, env=env.environment,
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, code, done.stderr)
            return out
        red = ran("red", 1)
        env.fix_code()
        green = ran("green")
        env.git("add", "calc.py")
        env.git("commit", "-qm", "fix")
        refused = env.flow("done", "implement", "--red", red, "--green", red, "--check", green, *self.team)
        self.assertEqual({p for p in self.printed(refused.stderr)}, {".team/runs/NEW-NAME.json"}, refused.stderr)
        said = self.ok(env.flow("done", "implement", "--red", red, "--green", green, "--check", ran("check"), *self.team))
        self.assertNotIn("runs", env.git("status", "--porcelain", "-uall"))
        for path in self.printed(said):
            self.assertTrue(path.startswith(".team/runs/"), said)

    def test_a_ticket_worker_in_the_leads_checkout_records_its_runs_there_while_the_lead_writes(self):
        build = Tickets(self, "implement-spec", count=1, team=True)
        env = build.env
        env.write(".gitignore", "__pycache__/\n")
        env.git("add", ".gitignore")
        env.git("commit", "-qm", "git sees the team's folder")
        text = build.brief(7, "01").read_text(encoding="utf-8")
        runs = build.record.parent / "runs" / "7"
        self.assertEqual(set(self.printed(text)), {str(runs / "NAME.json")})
        build.run = lambda number, name, argv, repo: self.recorded(env, runs / f"{name}.json", argv)
        proof = build.build(7, 1, env.repo)
        busy = [sys.executable, "-B", "-c", EVERY[0] + "; open('.team/note.md', 'w')"]
        proof["Check run"] = self.recorded(env, runs / "busy.json", busy)
        build.fill(7, proof)
        build.ok("accept", "7")

    def recorded(self, env, path, argv):
        done = subprocess.run([sys.executable, "-B", str(env.scripts / "validate_contracts.py"), "run", "--out", str(path),
                               "--", *argv], cwd=env.repo, env=env.environment, capture_output=True, text=True)
        self.assertTrue(path.is_file() and path.stat().st_size, done.stderr)
        return path

    def test_a_teams_bug_is_not_fixed_by_what_lies_in_its_own_folder(self):
        env, runs = Env(), ".team/runs/"
        self.addCleanup(env.close)
        named = ["--record", ".team/state.md"]
        probe = [sys.executable, "-B", "-c", "import os, sys; sys.exit(not os.path.exists('.team/ok'))"]
        said = self.ok(env.flow("start", "debug", "--goal", "g", "--done", "sum: a test", *READ_ENTRY, *named))
        self.ok(env.flow("load", "diagnosing-bugs", "--have", *named))
        said += self.ok(env.flow(*named))
        self.assertIn(f"--red {runs}bug.json", said)
        bug = self.recorded(env, env.repo / runs / "bug.json", probe)
        said += self.ok(env.flow("done", "reproduce", "--red", str(bug), *named))
        (env.out / "list.md").write_text("Ranked:\n1. a\n2. b\n3. c\n", encoding="utf-8")
        said += self.ok(env.flow("done", "hypothesis", "--file", str(env.out / "list.md"), "--minimised", str(bug),
                                 "--hard-to-reverse", "no", *named)) + self.ok(env.flow(*named))
        for path in self.printed(said):
            self.assertTrue(path.startswith(runs), path)
        for flag in ("loop", "check"):
            self.assertIn(f"--{flag} {runs}{flag}.json", said)
        env.write(".team/ok", "")
        loop = self.recorded(env, env.repo / runs / "loop.json", probe)
        env.fix_code()
        env.git("commit", "-qam", "fix")
        check = self.recorded(env, env.repo / runs / "check.json", [sys.executable, "-B", "test_calc.py"])
        refused = env.flow("done", "diagnose", "--loop", str(loop), "--check", str(check), "--no-seam", "none here",
                           "--cause", "1", *named)
        self.assertEqual(refused.returncode, 1, refused.stdout)
        self.assertIn("so no change made it pass", refused.stderr)

    def test_a_folder_git_ignores_and_a_solo_record_stay_as_they_are(self):
        for folder, record in ((".team", ["--record", ".team/state.md"]), (".mifal", [])):
            with self.subTest(folder=folder):
                env = Env()
                self.addCleanup(env.close)
                env.write(".git/info/exclude", ".team/\n")
                view = self.ok(env.flow(*START, *STATED, *READ_ENTRY, *record))
                self.assertEqual(self.printed(view), [f"{folder}/red.json"])
                self.assertRegex(view, r"(?m)^Next: .* load tdd.*\nthen: .* run --out \S+ -- COMMAND$")
                self.assertFalse((env.repo / folder / "runs").exists())

    def test_a_runs_folder_of_someone_else_gets_no_ignore_rule(self):
        env = Env()
        self.addCleanup(env.close)
        kept = env.write(".team/runs/theirs.md", "kept\n")
        env.commit()
        self.ok(env.flow(*START, *STATED, *READ_ENTRY, "--record", ".team/state.md"))
        self.assertEqual([p.name for p in kept.parent.iterdir()], ["theirs.md"])

    def test_runs_gets_its_rule_back_and_a_rule_on_json_alone_is_not_enough(self):
        self.env.write(".gitignore", "__pycache__/\n*.json\n")
        rule = self.state.parent / "runs" / ".gitignore"
        for before in (rule.unlink, lambda: rule.write_text("")):
            before()
            self.assertEqual(self.printed(self.ok(self.env.flow(*self.team))), [".team/runs/red.json"])
            self.assertEqual(rule.read_text(encoding="utf-8"), "*\n")
        self.recorded(self.env, self.state.parent / "runs" / "a.json", [sys.executable, "-c", ""])


class StartInAFullFolderTests(unittest.TestCase):
    def test_start_says_once_that_a_folder_with_tracked_files_is_no_longer_work(self):
        env = Env()
        self.addCleanup(env.close)
        note = "all of docs/ now counts as the record's and not as work"
        started = env.flow(*START, *STATED, *READ_ENTRY, "--record", "docs/state.md")
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertIn(note, started.stdout)
        self.assertIn("--record docs/record/state.md", started.stdout)
        self.assertNotIn(note, env.flow("--record", "docs/state.md").stdout)
        own = Env()
        self.addCleanup(own.close)
        for record in ("docs/record/state.md", "state.md"):
            with self.subTest(record=record):
                said = own.flow(*START, *STATED, *READ_ENTRY, "--record", record)
                self.assertEqual(said.returncode, 0, said.stderr)
                self.assertNotIn("counts as the record's", said.stdout)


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
        self.assertEqual(env.flow(*START, *READ_ENTRY, "--read", "grilling,domain-modeling", *record).returncode, 0)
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
