"""The lead's refresh as a program, with a stand-in `hc` that writes down what it is asked."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "tools" / "refresh-lead.sh"
# `run` starts its command at once, as hc does; `wait` exits 0 even when time ran out, so only its status tells.
HC = """#!/bin/sh
printf '%s\\n' "$*" >> "$LOG"
case "$1" in
get) printf '{"address":"t7","agent":null,"status":{"app":"%s","state":"working"}}\\n' "$AGENT" ;;
wait) printf '{"ended":false,"reason":"timeout","status":"%s"}\\n' "$WAITED" ;;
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

    def refresh(self, *args, agent="claude-code", waited="done", terminal="t7"):
        env = {"PATH": f"{self.tmp}:/usr/bin:/bin", "LOG": str(self.log), "AGENT": agent, "WAITED": waited,
               **({"HC_TERMINAL_ID": terminal} if terminal else {})}
        done = subprocess.run(["sh", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=30)
        calls = self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []
        return done, [c for c in calls if c.startswith(("wait ", "send "))]

    def test_it_waits_for_the_turn_then_compacts_then_goes_on(self):
        done, calls = self.refresh("brief ticket 3; it's next")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([c.split()[:2] for c in calls], [["wait", "t7"], ["send", "t7"], ["send", "t7"]])
        self.assertIn("send t7 /compact ", calls[1])
        for call in calls[1:]:
            self.assertIn("brief ticket 3; it's next", call)
        self.assertIn("not from the human", calls[2])

    def test_a_turn_that_does_not_end_is_left_alone(self):
        _, calls = self.refresh("go on", waited="working")
        self.assertEqual({c.split()[0] for c in calls}, {"wait"})

    def test_it_refuses_outside_herdr_desktop_on_another_agent_and_without_a_next_step(self):
        for args, more in ((["go on"], {"terminal": None}), (["go on"], {"agent": "codex"}), ([], {}), ([""], {})):
            with self.subTest(args=args, **more):
                done, calls = self.refresh(*args, **more)
                self.assertNotEqual(done.returncode, 0)
                self.assertTrue(done.stderr.strip())
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
