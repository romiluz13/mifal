"""The repository moves between steps: people commit, edit, merge, squash, amend, reset and rename. After each,
typing only what flow prints, with the caller's own words filled in, reaches a finished record whose report is true.
"""
import json
import os
import random
import re
import shlex
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

from flow_env import Env, review_text
from test_flow_close import BODIES, subprocess_gate

GOAL = ["start", "build", "--goal", "add returns the sum", "--done", "sum: python3 test_calc.py",
        "--single", "one function", "--stated", "make add return the sum", "--source"]
# where the move happens, named after what has just been done
BOUNDARIES = ("start", "implement", "findings", "ruled", "review")
MOVES = {
    "commit a file": BOUNDARIES,
    "edit a file": BOUNDARIES,
    "merge and remove the worktree": BOUNDARIES,
    "merge into a moved integration branch": BOUNDARIES,
    "squash merge and keep the worktree": BOUNDARIES[1:],
    "squash": BOUNDARIES[1:],
    "amend": BOUNDARIES[1:],
    "reset the fix away": ("ruled", "review"),
    "rename the folder": BOUNDARIES,
    "rename a file of the work": BOUNDARIES[2:],
    "make a file executable": BOUNDARIES,
    "leave a new file loose": BOUNDARIES[1:],
}
# moves only the random orders make
MORE = {
    "merge and keep the worktree": BOUNDARIES,
    "squash merge and remove the worktree": BOUNDARIES[1:],
    "revert the fix": ("ruled", "review"),
    "squash merge, rename a file of the work and remove the worktree": BOUNDARIES[1:],
}
F1 = "- F1 | calc.py:2 | a float | the sum is off"


class Build:
    """One build with one finding, solo in a repository or as a team over a worktree."""

    def __init__(self, test, team, name="repo"):
        self.test, self.team, self.n = test, team, 0
        self.env = env = Env(name=name)
        test.addCleanup(env.close)
        self.main = self.work = env.repo
        self.log = []
        if team:
            env.write(".gitignore", "__pycache__/\n.team/\n")
            env.commit("ignore")
            (env.repo / ".team").mkdir()
            self.work = env.tmp / "wt"
            env.git("worktree", "add", "-q", str(self.work), "-b", "task")
        self.start = self.git("rev-parse", "HEAD")

    @property
    def folder(self):
        return self.main / (".team" if self.team else ".mifal")

    @property
    def record(self):
        return self.folder / ("state.md" if self.team else "flow.md")

    def git(self, *args, repo=None):
        return subprocess.run(["git", "-C", str(repo or self.work), *args], check=True, capture_output=True,
                              text=True, env=self.env.environment).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message, "--allow-empty")

    def flow(self, *args, ok=None):
        result = self.env.flow(*args, cwd=self.work)
        self.log.append(f"$ flow {shlex.join(args)}\n{result.stdout}{result.stderr}")
        if ok:
            self.test.assertEqual(result.returncode, 0, self.story())
        return result

    def story(self):
        return "\n".join(self.log[-8:])

    def named(self):
        return ["--record", str(self.record)] if self.team else []

    def path(self, name):
        self.n += 1
        return str(self.folder / f"{name}-{self.n}.json")

    def run(self, out):
        subprocess.run([sys.executable, "-B", str(self.env.scripts / "validate_contracts.py"), "run", "--out", out,
                        "--", sys.executable, "-B", "test_calc.py"], cwd=self.work, capture_output=True,
                       env=self.env.environment)
        return out

    def code(self, body):
        (self.work / "calc.py").write_text(f"def add(a, b):\n    return {body}\n", encoding="utf-8")

    def findings_file(self, path, *lines):
        self.n += 1
        target = self.folder / "findings.md" if path is None else path
        reviewer = "reviewer-1" if self.team else "self"
        target.write_text(review_text(self.git("rev-parse", "HEAD"), *lines, reviewer=reviewer), encoding="utf-8")
        return str(target)

    def implement(self):
        self.code("0")
        red = self.run(self.path("red"))
        self.code("a + b")
        green = self.run(self.path("green"))
        (self.work / "sub.py").write_text("def sub(a, b):\n    return a - b\n", encoding="utf-8")
        self.commit("fix")
        return ["--red", red, "--green", green, "--check", self.run(self.path("check"))]

    def fix(self):
        self.code("b + a")
        self.commit("fix F1")
        return self.git("rev-parse", "HEAD")

    def move(self, how):
        if "keep" in how or how in MORE and how != "revert the fix":
            self.git("add", "-A")
            if self.git("status", "--porcelain"):
                self.commit("leftover")
            if how.startswith("squash"):
                self.git("merge", "-q", "--squash", "task", repo=self.main)
                self.git("commit", "-qm", "squash merge", "--allow-empty", repo=self.main)
                if "rename" in how and (self.main / "sub.py").is_file():
                    self.git("mv", "sub.py", "minus.py", repo=self.main)
                    self.git("commit", "-qm", "renamed by someone", repo=self.main)
                if "remove" in how:
                    self.git("worktree", "remove", "--force", str(self.work), repo=self.main)
            else:
                self.git("merge", "-q", "--no-edit", "task", repo=self.main)
            self.work = self.main
        elif how == "revert the fix":
            self.git("add", "-A")
            if self.git("status", "--porcelain"):
                self.commit("leftover")
            found = self.git("log", "--format=%H", "--grep", "fix F1", "-1")
            if found and subprocess.run(["git", "-C", str(self.work), "revert", "--no-edit", found],
                                        capture_output=True, env=self.env.environment).returncode:
                self.git("revert", "--abort")
        elif how == "rename a file of the work":
            if (self.work / "sub.py").is_file():
                self.git("mv", "sub.py", "minus.py")
                self.git("commit", "-qm", "moved", "--", "sub.py", "minus.py")
        elif how == "make a file executable":
            (self.work / "calc.py").chmod(0o755)
            self.git("add", "calc.py")
            self.git("commit", "-qm", "mode", "--allow-empty")
        elif how == "leave a new file loose":
            self.n += 1
            (self.work / f"stray-{self.n}.txt").write_text("x\n", encoding="utf-8")
        elif how == "commit a file":
            (self.work / "LESSONS.md").write_text("check the input\n", encoding="utf-8")
            self.commit("lesson")
        elif how == "edit a file":
            with open(self.work / "test_calc.py", "a", encoding="utf-8") as f:
                f.write("assert add(2, 2) == 4\n")
        elif how.startswith("merge"):
            self.git("add", "-A")
            if self.git("status", "--porcelain"):
                self.commit("leftover")
            if not self.team:
                self.work = self.env.tmp / "side"
                self.git("worktree", "add", "-q", str(self.work), "-b", "side", repo=self.main)
                self.work, side = self.main, self.work
                self.git("worktree", "remove", "--force", str(side))
                return
            if "moved" in how:
                (self.main / "other-ticket.txt").write_text("another ticket\n", encoding="utf-8")
                self.git("add", "-A", repo=self.main)
                self.git("commit", "-qm", "another ticket", repo=self.main)
            self.git("merge", "-q", "--no-edit", "task", repo=self.main)
            self.git("worktree", "remove", "--force", str(self.work), repo=self.main)
            self.work = self.main
        elif how == "squash":
            self.git("reset", "-q", "--soft", self.start)
            self.commit("squashed")
        elif how == "amend":
            with open(self.work / "calc.py", "a", encoding="utf-8") as f:
                f.write("\nZERO = 0\n")
            self.git("commit", "-qam", "reworded", "--amend")
        elif how == "reset the fix away":
            self.git("reset", "-q", "--hard", "HEAD~1")
        elif how == "rename the folder":
            self.n += 1
            moved, separate = self.env.tmp / f"renamed-{self.n}", self.work != self.main
            self.main.rename(moved)
            if separate:
                self.git("worktree", "repair", str(self.work), repo=moved)
            else:
                self.work = moved
            self.main = self.env.repo = moved

    def follow(self, until=None):
        """Do what flow prints until it says the record is finished, or names the step `until`."""
        refused = None
        for _ in range(30):
            view = self.flow(*self.named()).stdout
            if "No open flow record" in view or " is finished" in view:
                return True
            if until and until in view:
                return False
            line = next((x[6:] for x in view.splitlines() if x.startswith("Next: ")), None)
            self.test.assertIsNotNone(line, self.story())
            other = next((x for x in view.splitlines() if "To judge it: " in x), None)
            if other:
                self.type(other.split("To judge it: ")[1])
                continue
            if "commit or ignore" in view:
                self.commit("leftover")
                continue
            if " run --out " in line:
                self.record_run(line, view)
                continue
            result = self.type(line)
            if "Finished; the record is" in result.stdout:
                return True
            refused = self.answer(result, refused)
        self.test.fail("no way on:\n" + self.story())

    def record_run(self, line, view):
        """The run a view asks for before the command that uses it; at implement, the whole round of the work."""
        if "| step: implement" in view:
            self.flow("done", "implement", *self.implement(), *self.named(), ok=True)
        else:
            words = shlex.split(line)
            self.run(str((self.work / words[words.index("--out") + 1]).resolve()))

    def answer(self, result, before):
        """Do what a refusal printed; the walk fails when that refuses again for the same reason."""
        if not result.returncode:
            return None
        said, _, fix = result.stderr.splitlines()[0].partition(" | fix: ")
        reason = re.sub(r"\(judged: .*|[0-9a-f]{7,40}|\S*/\S+", "", said)
        self.test.assertNotEqual(reason, before, "refused again for the same reason:\n" + self.story())
        if fix.startswith("bring the work here first"):
            subprocess.run(["git", "-C", str(self.work), "merge", "-q", "--no-edit", "task"], capture_output=True,
                           env=self.env.environment)
            if self.type(fix).returncode:
                self.type(fix[fix.index("names: ") + 7:].rstrip(")"))
        elif re.search(r"commit (it|them)", fix):
            self.commit("leftover")
        elif "flow.py" in fix:
            return self.answer(self.type(fix), reason)
        return reason

    def type(self, line):
        """One printed command, its placeholders filled with what an honest agent would put there."""
        words = shlex.split(line.split(" (")[0].removeprefix("judge a checkout that holds it: "))
        argv = words[words.index(next(w for w in words if w.endswith("flow.py"))) + 1:]
        command = argv[0]
        if command == "load":
            return self.flow(*argv, "--have")
        if argv[:2] == ["done", "implement"]:
            return self.flow("done", "implement", *self.implement(), *self.named())
        first = command == "findings" and '"event": "findings"' not in self.record.read_text()
        for i, word in enumerate(argv):
            if word == "FILE":
                new = self.findings_file(None, *([F1] if first else []))
                argv[i] = new if argv[i - 1] != "--retro" else self.retro()
            elif word == "VERDICT":
                argv[i] = "upheld"
            elif word == "WHERE THE WORK IS":
                argv[i] = "under other names"
            elif word == "WHY":
                argv[i] = "seen in the diff"
            elif word == "COMMIT":
                argv[i] = self.fix_again()
            elif word == "SCOPE":
                argv[i] = "the diff and the run records"
            elif word == "sum: EVIDENCE":
                argv[i] = f"sum: {self.run(self.path('claim'))}"
        return self.flow(*argv)

    def retro(self):
        path = self.folder / "retro.md"
        path.write_text("## Sources\n- the run records\n## Findings\nnone: the run records\n", encoding="utf-8")
        return str(path)

    def fix_again(self):
        """The commit that fixes F1 in this branch, made again when history lost it."""
        reviewed = re.findall(r'"reviewed": "(\w+)"', self.record.read_text())[0]
        head = self.git("rev-parse", "HEAD")
        if head != reviewed and "b + a" in (self.work / "calc.py").read_text():
            return head
        self.code("b + a")
        self.commit("fix F1 again")
        return self.git("rev-parse", "HEAD")

    def walk(self, how, where):
        source = str(self.main / "request.md")
        read = ["--read", "engineering-workflow,ask-matt," + BODIES]
        self.flow(*GOAL, source, *read, *self.named(), ok=True)
        if where == "start":
            self.move(how)
            self.flow("done", "implement", *self.implement(), *self.named(), ok=True)
        else:
            self.flow("done", "implement", *self.implement(), *self.named(), ok=True)
            if where == "implement":
                self.move(how)
            else:
                self.flow("findings", self.findings_file(None, F1), *self.named(), ok=True)
                if where == "findings":
                    self.move(how)
                else:
                    self.flow("rule", "F1", "upheld", "real", "--fix", self.fix(), *self.named(), ok=True)
                    if where == "ruled":
                        self.move(how)
                    else:
                        self.flow("findings", self.findings_file(None), *self.named(), ok=True)
                        self.flow("done", "review", "--check", self.run(self.path("after")), *self.named(), ok=True)
                        self.move(how)
        self.follow()
        self.judge()

    def shuffle(self, rnd):
        """Moves in a random order, between whichever calls come."""
        moves = {**MOVES, **MORE}

        def some(boundary):
            for how in rnd.sample(sorted(moves), len(moves)):
                if boundary in moves[how] and rnd.random() < .2 and self.possible(how):
                    self.log.append(f"## {how} after {boundary}")
                    self.move(how)
        source = str(self.main / "request.md")
        self.flow(*GOAL, source, "--read", "engineering-workflow,ask-matt," + BODIES, *self.named(), ok=True)
        some("start")
        for boundary, step in (("implement", "step: review"), ("review", "step: retro")):
            if self.follow(until=step):
                break
            some(boundary)
        else:
            self.follow()
        self.judge()

    def possible(self, how):
        if how == "revert the fix":
            return "fix F1" in self.git("log", "--format=%s")
        if "worktree" in how or "integration" in how:
            return self.team and self.work != self.main
        if how in ("squash", "amend", "reset the fix away"):
            last = self.git("log", "-1", "--format=%s")
            return self.git("rev-parse", "HEAD") != self.start and (how != "reset the fix away" or "fix F1" in last)
        return True

    def judge(self):
        """Finished, accepted by the gate, and nothing in the report is untrue."""
        records = [self.record] if self.team else sorted((self.folder / "done").glob("*.md"))
        test = self.test
        test.assertEqual(len(records), 1, self.story())
        [record] = records
        gate = subprocess_gate(self.env, record)
        test.assertEqual(gate.returncode, 0, gate.stderr + self.story())
        text = record.read_text(encoding="utf-8")
        report = text.split("## Report")[1].split("\n## ")[0]
        head = self.git("rev-parse", "HEAD")
        loose = self.git("status", "--porcelain", "--untracked-files=no")
        test.assertTrue(not loose or "In no commit, first seen when the judging moved there" in report,
                        loose + self.story())
        reviewed = [json.loads(line[2:])["head"] for line in text.splitlines() if '"rulings"' in line]
        test.assertEqual(self.tree(reviewed[-1]), self.tree(head), "delivered content was not the reviewed one")
        # A kept worktree with the same content may still be the judged checkout; the report names which one it is.
        delivered = re.search(r"(?:Delivered|Judged against \w+): .+ at (\w+)", report).group(1)
        test.assertEqual(self.tree(delivered), self.tree(head), "what the report calls delivered is not here")
        for commit in re.findall(r"run record sha256:\w+ at (\w+)", report):
            test.assertEqual(self.tree(commit), self.tree(head), f"claim run at {commit} is not the delivered content")
        for line in report.splitlines():
            found = re.search(r"fix commit (\w+)", line)
            if found:
                held = subprocess.run(["git", "-C", str(self.work), "merge-base", "--is-ancestor", found.group(1),
                                       delivered], env=self.env.environment).returncode == 0
                test.assertEqual("not in the delivered history" not in line, held, line)

    def tree(self, commit):
        return self.git("rev-parse", f"{commit}^{{tree}}")


class Moves(unittest.TestCase):
    def each(self, cases):
        """Run {label: walk} side by side; every walk is its own repository and its own `flow` processes."""
        def run(walk):
            try:
                walk()
            except Exception as error:
                return error

        with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as pool:
            for label, error in zip(cases, pool.map(run, cases.values())):
                with self.subTest(label):
                    if error:
                        raise error

    def moves(self, team):
        self.each({f"{how} after {where}": lambda how=how, where=where: Build(self, team).walk(how, where)
                   for how, places in MOVES.items()
                   if team or "moved integration" not in how and "keep" not in how for where in places})

    def test_random_orders_in_an_awkward_folder(self):
        self.each({f"{'team' if team else 'solo'} seed {seed}":
                   lambda team=team, seed=seed: Build(self, team, "a b's projé").shuffle(random.Random(seed))
                   for team in (False, True) for seed in range(8)})

    def test_solo(self):
        self.moves(False)

    def test_team(self):
        self.moves(True)


if __name__ == "__main__":
    unittest.main()
