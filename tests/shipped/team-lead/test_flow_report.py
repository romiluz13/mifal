"""What the report shows of the proof: the commands, the files changed between red and green, the running product and
the part to look at first."""
import os
import sys
import unittest

from flow_env import READ_ENTRY
from flow_routes import Routes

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
    def test_the_twelve_cases_of_the_agreed_check(self):
        env = self.project([("x.py", "print('ok')\n"), ("other/x.py", "\n"), ("my_test.py", "\n"), ("f", "a b\n"),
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


if __name__ == "__main__":
    unittest.main()
