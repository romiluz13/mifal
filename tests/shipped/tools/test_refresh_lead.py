"""The lead's refresh as a program, with a stand-in `hc` that writes down what it is asked."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "tools" / "refresh-lead.sh"
# `run` starts its command at once, as hc does. `wait` exits 0 even when its time ran out, so only `get` tells how the
# session stands: working at the first look, then as the test says. A session that ended a turn is "done", not "idle".
# What a helper started with --rm prints is lost: its exit note never reaches the lead.
HC = """#!/bin/sh
printf '%s\\n' "$*" >> "$LOG"
case "$1" in
get) n=$(grep -c '^get' "$LOG"); [ "$n" = 1 ] && { AGENT=claude-code$FIRST; STATE=working; }
    [ "$n" = 2 ] && [ -n "$LOST" ] && exit 3
    grep -q "/compact" "$LOG" && STATE=${THEN:-$STATE}
    printf '{"address":"t7","agent":null,"status":{"app":"%s","msg":"use {x} \\\\"state\\\\": \\\\"done\\\\"","state":"%s"},"records":{"a":{"app":"claude-code","state":"%s"}}}\\n' "$AGENT" "$STATE" "$OWN" ;;
send) case "$*" in *" /compact "*) exit "$REFUSED" ;; *) exit "$UNSAID" ;; esac ;;
run) case " $* " in *" --rm "*) exec >/dev/null ;; esac
    while [ "$1" != -- ]; do shift; done; shift; "$@" ;;
esac
"""


class RefreshLeadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.log = self.tmp / "log"
        for name, text in (("hc", HC), ("sleep", "#!/bin/sh\n")):
            (self.tmp / name).write_text(text, encoding="utf-8")
            (self.tmp / name).chmod(0o755)

    def refresh(self, *args, first="", agent="claude-code", state="done", terminal="t7", **more):
        env = {"PATH": f"{self.tmp}:/usr/bin:/bin", "LOG": str(self.log), "AGENT": agent, "STATE": state, "FIRST": first,
               "REFUSED": "0", "UNSAID": "0", "OWN": "done", "LOST": "", "THEN": "", **more, **({"HC_TERMINAL_ID": terminal} if terminal else {})}
        done = subprocess.run(["sh", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=300)
        calls = self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []
        return done, [c for c in calls if c.startswith(("wait ", "send "))]

    def test_it_waits_for_the_turn_then_compacts_then_goes_on(self):
        done, calls = self.refresh("brief ticket 3; it's next")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([c.split()[:2] for c in calls], [["wait", "t7"], ["send", "t7"], ["wait", "t7"], ["send", "t7"]])
        self.assertIn("send t7 /compact ", calls[1])
        for call in calls[1::2]:
            self.assertIn("brief ticket 3; it's next", call)
        self.assertIn("not from the human", calls[3])

    def test_a_session_that_does_not_come_to_rest_gets_nothing_and_the_helper_says_why(self):
        for state in ("working", "blocked"):
            with self.subTest(state):
                done, calls = self.refresh("go on", state=state)
                self.assertEqual({c.split()[0] for c in calls}, {"wait"})
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("not refreshed", done.stdout)

    def test_a_refused_compaction_is_not_followed_by_a_note_that_says_it_ran(self):
        done, calls = self.refresh("go on", REFUSED="1")
        self.assertEqual([c.split()[0] for c in calls], ["wait", "send"])
        self.assertIn("not refreshed", done.stdout)

    def test_a_command_of_its_own_that_still_runs_keeps_it_from_rest(self):
        done, calls = self.refresh("go on", OWN="working")
        self.assertEqual({c.split()[0] for c in calls}, {"wait"})
        self.assertIn("not refreshed", done.stdout)

    def test_one_unanswered_question_to_herdr_does_not_end_the_wait(self):
        done, calls = self.refresh("go on", LOST="1")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(calls[-1].split()[0], "send")

    def test_a_refused_note_is_told_as_one(self):
        done, _ = self.refresh("go on", UNSAID="4")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("/compact was sent, but not the note", done.stdout)

    def test_when_it_stops_after_the_compaction_it_does_not_say_to_run_it_again(self):
        done, calls = self.refresh("go on", THEN="working")
        self.assertEqual(len([c for c in calls if c.startswith("send")]), 1)
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn("not refreshed", done.stdout)
        self.assertNotIn("run it again", done.stdout)
        self.assertIn("/compact was sent", done.stdout)

    def test_nothing_is_typed_into_the_shell_that_is_left_when_claude_ends(self):
        done, calls = self.refresh("it's time; touch RAN", agent="", state="")
        self.assertEqual({c.split()[0] for c in calls}, {"wait"})
        self.assertIn("not refreshed", done.stdout)

    def test_it_refuses_outside_herdr_desktop_on_another_agent_and_without_a_next_step(self):
        for args, more in ((["go on"], {"terminal": None}), (["go on"], {"first": "-not"}), ([], {}), ([""], {}), (["--help"], {})):
            with self.subTest(args=args, **more):
                done, calls = self.refresh(*args, **more)
                self.assertNotEqual(done.returncode, 0)
                self.assertTrue(done.stderr.strip())
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
