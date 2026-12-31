"""The lead's refresh as a program, with a stand-in `hc` that writes down what it is asked."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "tools" / "refresh-lead.sh"
# `run` starts its command at once, as hc does. `wait` exits 0 even when its time ran out, so only `get` tells how the
# session stands: working at the first look, then as the test says. A session that ended a turn is "done", not "idle".
HC = """#!/bin/sh
printf '%s\\n' "$*" >> "$LOG"
case "$1" in
get) n=$(grep -c '^get' "$LOG"); [ "$n" = 1 ] && { AGENT=claude-code$FIRST; STATE=working; }
    printf '{"address":"t7","agent":null,"status":{"app":"%s","state":"%s"}}\\n' "$AGENT" "$STATE" ;;
send) case "$*" in *" /compact "*) exit "$REFUSED" ;; esac ;;
run) while [ "$1" != -- ]; do shift; done; shift; "$@" ;;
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

    def refresh(self, *args, first="", agent="claude-code", state="done", terminal="t7", refused="0"):
        env = {"PATH": f"{self.tmp}:/usr/bin:/bin", "LOG": str(self.log), "AGENT": agent, "STATE": state, "FIRST": first, "REFUSED": refused,
               **({"HC_TERMINAL_ID": terminal} if terminal else {})}
        done = subprocess.run(["sh", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=30)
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
        done, calls = self.refresh("go on", refused="1")
        self.assertEqual([c.split()[0] for c in calls], ["wait", "send"])
        self.assertIn("not refreshed", done.stdout)

    def test_nothing_is_typed_into_the_shell_that_is_left_when_claude_ends(self):
        done, calls = self.refresh("it's time; touch RAN", agent="", state="")
        self.assertEqual({c.split()[0] for c in calls}, {"wait"})
        self.assertIn("not refreshed", done.stdout)

    def test_it_refuses_outside_herdr_desktop_on_another_agent_and_without_a_next_step(self):
        for args, more in ((["go on"], {"terminal": None}), (["go on"], {"first": "-not"}), ([], {}), ([""], {})):
            with self.subTest(args=args, **more):
                done, calls = self.refresh(*args, **more)
                self.assertNotEqual(done.returncode, 0)
                self.assertTrue(done.stderr.strip())
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
