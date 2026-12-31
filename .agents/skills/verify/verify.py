#!/usr/bin/env python3
"""Install this tree into a throwaway home, run `mifal doctor` there, and take one build from start to report in a
tiny repository. Exit 0 only when all of it works. Everything it writes is in one temporary folder, which it removes."""
from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TREE = Path(__file__).resolve().parents[3]
GOAL = "add returns the sum"
CHECK = ["python3", "test_calc.py"]


class Failed(Exception):
    pass


class Product:
    """The throwaway computer in `folder` that Mifal is installed on. It gets none of the caller's environment variables
    and no Git config but what is set here."""

    def __init__(self, folder):
        self.folder, self.home, self.repo = folder, folder / "home", folder / "repo"
        bin_folder = folder / "bin"
        for path in (self.home, self.repo, bin_folder, folder / "tmp"):
            path.mkdir()
        os.symlink(sys.executable, bin_folder / "python3")
        # The caller's Git: the one in /usr/bin can be older than the 2.45 the review snapshot needs.
        if git := shutil.which("git"):
            os.symlink(git, bin_folder / "git")
        # Stand-ins: the install wires the agents it finds, and needs a Herdr that says its version.
        for name, body in (("herdr", 'echo "herdr 999.0.0"'), ("claude", "exit 0"), ("codex", "exit 0")):
            (bin_folder / name).write_text(f"#!/bin/sh\n{body}\n")
            (bin_folder / name).chmod(0o755)
        self.environment = {
            "HOME": str(self.home), "PATH": f"{bin_folder}:/usr/bin:/bin", "TMPDIR": str(folder / "tmp"),
            "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            # Git's detached maintenance would still be writing while the folder is removed.
            "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "maintenance.auto", "GIT_CONFIG_VALUE_0": "false",
            "GIT_CONFIG_KEY_1": "gc.auto", "GIT_CONFIG_VALUE_1": "0",
            "GIT_AUTHOR_NAME": "verify", "GIT_AUTHOR_EMAIL": "verify@example.invalid",
            "GIT_COMMITTER_NAME": "verify", "GIT_COMMITTER_EMAIL": "verify@example.invalid"}

    def run(self, stage, *command, expect=0):
        """One command, started as its file or name, in the tiny repository; returns what it printed."""
        command = [str(word) for word in command]
        line = " ".join(shlex.quote(word) for word in command)
        try:
            result = subprocess.run(command, cwd=self.repo, env=self.environment, stdin=subprocess.DEVNULL,
                                    capture_output=True, encoding="utf-8", errors="replace", timeout=45)
        except subprocess.TimeoutExpired:
            raise Failed(f"{stage}: no end after 45 s: {line}")
        except OSError as error:
            raise Failed(f"{stage}: cannot be started: {line}\n{error}")
        if result.returncode != expect:
            raise Failed(f"{stage}: exit {result.returncode}, expected {expect}: {line}\n"
                         f"{result.stdout}{result.stderr}".rstrip())
        return result.stdout

    def mifal(self, stage, *args):
        return self.run(stage, self.home / ".local/bin/mifal", *args)


def expect(stage, printed, starts, ends=""):
    """Fail unless one printed line starts with `starts` and ends with `ends`."""
    if not any(line.startswith(starts) and line.endswith(ends) for line in printed.splitlines()):
        raise Failed(f"{stage}: no line starts with `{starts}`" + f" and ends with `{ends}`" * bool(ends)
                     + f"\n{printed.rstrip()}")


def install(product):
    product.run("install", TREE / "install.sh")


def doctor(product):
    said = product.mifal("doctor", "doctor")
    for wired in ("claude", "codex"):
        expect("doctor", said, f"PASS guide {wired}")
    expect("doctor", said, "doctor: ", "0 failed")


def build(product):
    """One build of a stated request, from `flow start` to the report, with the evidence each step asks for."""
    repo = product.repo

    def flow(*args):
        return product.mifal("flow", "flow", *args)

    def recorded(name, expect=0):
        product.run("flow", "python3", product.home / ".agents/skills/team-lead/scripts/validate_contracts.py", "run",
                    "--out", f".mifal/{name}.json", "--", *CHECK, expect=expect)
        return f".mifal/{name}.json"

    def git(*args):
        return product.run("flow", "git", *args).strip()

    (repo / "calc.py").write_text("def add(a, b):\n    return 0\n")
    (repo / "test_calc.py").write_text("from calc import add\nassert add(1, 2) == 3\n")
    (repo / "request.md").write_text("request: make add return the sum\n")
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-qm", "start")

    flow("start", "build", "--goal", GOAL, "--done", "sum: " + " ".join(CHECK), "--single", "one function",
         "--stated", "make add return the sum", "--source", "request.md", "--read", "engineering-workflow,ask-matt")
    flow("load", "implement")
    flow("load", "tdd")
    red = recorded("red", expect=1)
    (repo / "calc.py").write_text("def add(a, b):\n    return a + b\n")
    (repo / "test_more.py").write_text("import unittest\n\n\n@unittest.skip('later')\nclass More(unittest.TestCase):\n    pass\n")
    green = recorded("green")
    git("add", "calc.py", "test_more.py")
    git("commit", "-qm", "fix")
    flow("done", "implement", "--red", red, "--green", green, "--check", recorded("check"))
    flow("load", "code-review")
    findings = product.folder / "findings.md"
    findings.write_text(f"Reviewed: {git('rev-parse', 'HEAD')}\nReviewer: self\nSpec: request.md\n"
                        "## Standards\nnone: the diff of calc.py\n## Spec\nnone: the request against the diff\n")
    flow("done", "review", "--findings", findings)
    flow("load", "retro")
    flow("load", "writing-for-agents")
    report = flow("done", "retro", "--smooth", "the diff of calc.py", "--met", "sum: " + recorded("claim"))
    expect("flow", report, f"Report: {GOAL}")
    expect("flow", report, f"Claim sum: passed, `{' '.join(CHECK)}`")
    # The list of lowered bars turns a fault of its own into a line and refuses nothing, so only this shows that it works.
    expect("flow", report, "- New skip or only mark: test_more.py, line 4")
    return report


def stopped(number, frame):
    raise SystemExit(128 + number)


def main():
    # A plain kill would end Python without the `with` below removing its folder.
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, stopped)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="mifal-verify-") as folder:
        product = Product(Path(folder).resolve())
        try:
            install(product)
            print("ok install")
            doctor(product)
            print("ok doctor")
            report = build(product)
            print("ok flow, from start to report")
            print(report.rstrip())
        except Failed as failure:
            print(f"verify: FAIL at {failure}")
            return 1
    print(f"verify: passed in {time.monotonic() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
