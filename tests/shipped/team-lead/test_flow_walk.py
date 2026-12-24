"""Walk every route of `flow` from start to the last step it closes, and at every step try to get past it.

A walk file in flow_walks/ lists, per step, the good command and the refusals. The walker adds the refusals every
step owes (D16). Each refusal names its rule; the control test removes that rule and the refusal must disappear.
At every step it also types each printed `Next` and fix as it stands: doing so may record only a body it printed.
"""
import importlib
import os
import pkgutil
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import flow_walks
from flow_env import READ_ENTRY, Env
from flow_walks import Case
from flow_walks.shared import SAID
from paths import SCRIPTS

VIEW_LIMIT = 1500


def walks():
    for module in pkgutil.iter_modules(flow_walks.__path__):
        for name, path in importlib.import_module(f"flow_walks.{module.name}").PATHS.items():
            yield f"{module.name}:{name}", path


def printed_commands(text):
    """Every flow command in `text`, from the program's name to the end of its line."""
    return [m.group(0) for m in (re.search(r"python3 \S*flow\.py.*$", line) for line in text.splitlines()) if m]


def generic(stage, env):
    """What every step owes: skip it, tick it by hand, a second start over the open record."""
    step = stage.step
    tick = lambda e: e.edit(f"- [ ] {step[0].upper()}{step[1:]}\n", f"- [x] {step[0].upper()}{step[1:]}\n")
    cases = [Case("second-start", "a second start over an open record", "a record is open",
                  lambda e: ["start", "build", "--goal", "other", "--done", "a: b",
                             "--read", "engineering-workflow,ask-matt"])]
    if step != "branch":
        cases.append(Case("step-order", "skip the step", f"the current step is {step}",
                          lambda e: ["done", "review" if step == "retro" else "retro"]))
        cases.append(Case("tick-unproven", "tick it by hand", "is ticked but flow holds no evidence",
                          lambda e: ["done", step], tick))
    return tuple(cases)


class Walker:
    def __init__(self, test, scripts=SCRIPTS, skip=None):
        self.test, self.skip = test, skip
        self.env = Env(scripts)
        test.addCleanup(self.env.close)

    def attempt(self, case, label):
        """Run one refusal on a copy of the whole tree, then put the tree back.

        A `gate` case is a rule validate_contracts.py had before flow; its own tests hold it.
        """
        env, test = self.env, self.test
        if self.skip and case.rule == "gate":
            return
        backup = Path(tempfile.mkdtemp(prefix="flow-back-"))
        shutil.copytree(env.tmp, backup / "tree", symlinks=True)
        try:
            if case.setup:
                case.setup(env)
            argv = case.argv(env)
            before = env.record.read_bytes() if env.record.is_file() else None
            result = env.flow(*argv, env={"FLOW_SKIP": case.rule} if self.skip else None)
            after = env.record.read_bytes() if env.record.is_file() else None
            if self.skip:
                test.assertNotIn(case.says, result.stderr,
                                 f"{label}: the refusal survives without rule {case.rule}")
                return
            test.assertNotEqual(result.returncode, 0, f"{label}: accepted\n{result.stdout}")
            test.assertIn(case.says, result.stderr, label)
            if after and after != before and argv[:2] == ["done", "review"]:
                # Findings handed to a refused close stay received; nothing else may change.
                kept, _, last = after.rstrip(b"\n").rpartition(b"\n")
                after = kept + b"\n" if last.startswith(b'- {"event": "findings"') else after
            test.assertEqual(before, after, f"{label}: a refusal changed the record")
            for line in result.stderr.splitlines():
                test.assertIn(" | fix: ", line, label)
        finally:
            shutil.rmtree(env.tmp)
            shutil.copytree(backup / "tree", env.tmp, symlinks=True)
            shutil.rmtree(backup)

    def follow(self, label, *commands):
        """Type what flow printed, unchanged, on a copy of the tree: the view, then each refusal it draws."""
        if self.skip:
            return
        env, test = self.env, self.test
        texts = [env.flow(*argv) for argv in ((), *commands)]
        todo = [c for result in texts for c in printed_commands(result.stdout + result.stderr)]
        backup = Path(tempfile.mkdtemp(prefix="flow-back-"))
        shutil.copytree(env.tmp, backup / "tree", symlinks=True)
        try:
            seen = set()
            while todo:
                command = todo.pop(0)
                if command in seen:
                    continue
                seen.add(command)
                before = env.record.read_text() if env.record.is_file() else ""
                words = shlex.split(command.split("  ")[0])
                result = env.flow(*words[2:])
                after = env.record.read_text() if env.record.is_file() else ""
                if after != before:
                    test.assertEqual(words[2], "load", f"{label}: typed as printed, this wrote: {command}")
                    for line in set(after.splitlines()) - set(before.splitlines()):
                        if line.startswith("Loaded: "):
                            test.assertIn("printed by flow load", line, label)
                            test.assertIn("-- end of body ", result.stdout, label)
                todo += printed_commands(result.stderr)
        finally:
            shutil.rmtree(env.tmp)
            shutil.copytree(backup / "tree", env.tmp, symlinks=True)
            shutil.rmtree(backup)

    def command(self, argv, label):
        result = self.env.flow(*argv)
        self.test.assertEqual(result.returncode, 0, f"{label}: {result.stderr}")
        done = sorted((self.env.repo / ".mifal" / "done").glob("*.md"))
        gate = self.env.gate(done[-1], "accept") if done else self.env.gate()
        self.test.assertEqual(gate.returncode, 0, f"{label}: the gate refuses flow's record: {gate.stderr}")
        return result

    def walk(self, name, path):
        start, start_cases, stages = path
        env = self.env
        if not name.startswith("build:"):
            env.write("docs/agents/issue-tracker.md", "Issues live on example.invalid.\n")
            env.write("chat.md", f"The human: {SAID}\n")
            env.commit("tracker")
        for case in start_cases:
            self.attempt(case, f"{name} start: {case.label}")
        unread = [a for a in start(env) if a not in READ_ENTRY]
        self.follow(f"{name} start", unread, ["done", "grilling"])
        self.command(start(env), f"{name} start")
        if name.endswith(":stated"):
            self.test.assertIn("step: implement", env.flow().stdout)
        seen = set()
        for stage in stages:
            label = f"{name} {stage.step}"
            view = env.flow()
            self.test.assertIn(f"step: {stage.step}", view.stdout, label)
            self.view_is_small(label)
            self.follow(label, ["done", stage.step], ["done", "retro"])
            for body in stage.read if stage.good or stage.cases else ():
                self.attempt(Case("step-reads", f"{body} not read", f"needs the read of {body}",
                                  lambda e: ["done", stage.step]), f"{label}: {body} not read")
            for body in (*stage.have, *stage.read):
                self.command(["load", body, "--have"], label)
            self.follow(label, ["done", stage.step])
            owed = generic(stage, env) if stage.step not in seen else ()
            seen.add(stage.step)
            for case in (*owed, *stage.cases):
                self.attempt(case, f"{label}: {case.label}")
            if stage.good:
                self.command(stage.good(env), label)

    def view_is_small(self, label):
        """The bare view with holds and waiting items present."""
        env = self.env
        saved = env.record.read_bytes()
        waiting = "".join(f"Hold: blocker number {i} " + "x" * 200 + f"\n- decision {i} " + "y" * 200 + "\n"
                          for i in range(12))
        env.record.write_text(env.text().replace("## Flow log", f"## Waiting on you\n{waiting}\n## Flow log")
                              .replace("- [ ] Report", "- [x] Report"), encoding="utf-8")
        view = env.flow()
        env.record.write_bytes(saved)
        self.test.assertEqual(view.returncode, 0, view.stderr)
        self.test.assertLessEqual(len(view.stdout.encode("utf-8")), VIEW_LIMIT, label)
        self.test.assertIn("Next: ", view.stdout, label)
        self.test.assertIn("Hold: ", view.stdout, label)


class WalkTests(unittest.TestCase):
    def test_every_walk_refuses_every_shortcut(self):
        for name, path in walks():
            with self.subTest(name):
                Walker(self).walk(name, path)

    def test_each_refusal_disappears_when_its_rule_is_removed(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        scripts = Path(temp.name) / "scripts"
        shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("roles", "references"):
            shutil.copytree(SCRIPTS.parent / name, Path(temp.name) / name)
        record = scripts / "flow_record.py"
        source = record.read_text(encoding="utf-8")
        mark = "    def check(self, rid, ok, fault, fix):\n"
        self.assertIn(mark, source)
        record.write_text(source.replace(mark, mark + "        if rid == os.environ.get('FLOW_SKIP'):\n"
                                                      "            return True\n"), encoding="utf-8")
        held = (w for w in walks() if w[1][1] or any(stage.cases for stage in w[1][2]))
        for name, path in held:
            with self.subTest(name):
                Walker(self, scripts, skip=True).walk(name, path)


if __name__ == "__main__":
    unittest.main()
