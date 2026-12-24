"""What the route tests share: a repository with a tracker, and the honest evidence of each step off the build route."""
import hashlib
import re
import sys
import unittest

from flow_env import READ_ENTRY, Env

BUG = [sys.executable, "-B", "test_calc.py"]
SAID = "take the plus operator, and yes, close it"


GUESSES = "Ranked:\n1. add returns a constant\n2. the test imports another calc\n3. the arguments are swapped\n"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Routes(unittest.TestCase):
    """`flow` typed as an agent types it; every call is kept in `log`."""

    def env(self, tracker=True, **options):
        env = Env(**options)
        self.addCleanup(env.close)
        if tracker:
            env.write("docs/agents/issue-tracker.md", "Issues live in .scratch/ as Markdown.\n")
            env.write("chat.md", f"The human: {SAID}\n")
            if options.get("git", True):
                env.commit("tracker")
        self.log = []
        return env

    def flow(self, env, *args, **kw):
        result = env.flow(*args, **kw)
        self.log.append(f"$ flow {' '.join(args)}\n{result.stdout}{result.stderr}")
        return result

    def ok(self, env, *args, **kw):
        result = self.flow(env, *args, **kw)
        self.assertEqual(result.returncode, 0, "\n".join(self.log[-4:]))
        return result.stdout

    def no(self, env, says, *args, **kw):
        """Refused, with a fix, and the record as it was."""
        before = env.record.read_bytes() if env.record.is_file() else None
        result = self.flow(env, *args, **kw)
        self.assertEqual(result.returncode, 1, "\n".join(self.log[-4:]))
        self.assertIn(says, result.stderr)
        for line in result.stderr.splitlines():
            self.assertIn(" | fix: ", line)
        self.assertEqual(before, env.record.read_bytes() if env.record.is_file() else None)
        return result.stderr

    def start(self, env, route, *extra, claim="sum: python3 test_calc.py"):
        return self.ok(env, "start", route, "--goal", "add returns the sum", "--done", claim, *extra, *READ_ENTRY)

    def have(self, env, *names):
        for name in names:
            self.ok(env, "load", name, "--have")

    def note(self, env, name, text):
        path = env.out / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def step(self, env):
        return re.search(r"step: (\S+)", self.ok(env)).group(1)

    def findings(self, env, *lines, reviewed=None, reviewer="self", name="findings.md"):
        reviewed = reviewed or env.git("rev-parse", "HEAD")
        return self.note(env, name, "\n".join([f"Reviewed: {reviewed}", f"Reviewer: {reviewer}",
                                               *(lines or ["none: every line"])]) + "\n")

    def human(self, env, words=SAID):
        return ["--quote", words, "--source", str(env.repo / "chat.md")]

    def finished(self, env, report):
        """The closed record holds at the accept gate and its report is what was printed."""
        self.assertFalse(env.record.exists(), report)
        [record] = sorted((env.repo / ".mifal" / "done").glob("*.md"))
        gate = env.gate(record, "accept")
        self.assertEqual(gate.returncode, 0, gate.stderr)
        text = record.read_text(encoding="utf-8")
        self.assertIn("## Report", text)
        self.assertNotIn("- [ ]", text.split("## Workflow")[0].replace("- [ ] Report", ""))
        return text

    def diagnosed(self, env, *start):
        """A debug record up to its diagnosis."""
        self.start(env, "debug", *start)
        self.have(env, "diagnosing-bugs")
        self.ok(env, "done", "reproduce", "--red", env.run("bug", *BUG))
        self.ok(env, *self.guessed(env), "--hard-to-reverse", "no")

    def guessed(self, env, text=GUESSES):
        """The ranked list and the smallest command that still fails, here the one of reproduce."""
        return ["done", "hypothesis", "--file", self.note(env, "hypotheses.md", text), "--minimised",
                str(env.repo / ".mifal" / "bug.json")]

    def fixing(self, env, label=""):
        """Red, the fix with a regression test, green, the commit, then the loop and the check."""
        env.write("test_add.py", "from calc import add\nassert add(2, 3) == 5\n")
        test = [sys.executable, "-B", "test_add.py"]
        red = env.run("red" + label, *test)
        env.fix_code()
        green = env.run("green" + label, *test)
        env.commit("fix")
        return ["--loop", env.run("loop" + label, *BUG), "--red", red, "--green", green,
                "--check", env.run("check" + label, sys.executable, "-B", "-c", "import test_calc, test_add"),
                "--cause", "1"]

    def fixed(self, env):
        self.diagnosed(env)
        self.have(env, "tdd")
        self.ok(env, "done", "diagnose", *self.fixing(env))
        self.have(env, "code-review")

    def again(self, env, label="2"):
        """The original failure and the regression test, passing at the final content."""
        return ["--loop", env.run("loop" + label, *BUG),
                "--green", env.run("green" + label, sys.executable, "-B", "test_add.py")]
