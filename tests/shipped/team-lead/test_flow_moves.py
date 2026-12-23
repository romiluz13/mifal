"""The repository moves between steps: people commit, edit, merge, squash, amend, reset and rename. After each,
typing only what flow prints, with the caller's own words filled in, reaches a finished record whose report is true.
"""
import json
import re
import shlex
import subprocess
import sys
import unittest

from flow_env import Env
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
    "squash": BOUNDARIES[1:],
    "amend": BOUNDARIES[1:],
    "reset the fix away": ("ruled", "review"),
    "rename the folder": BOUNDARIES,
}
F1 = "- F1 | calc.py:2 | a float | the sum is off"


class Build:
    """One build with one finding, solo in a repository or as a team over a worktree."""

    def __init__(self, test, team):
        self.test, self.team, self.n = test, team, 0
        self.env = env = Env()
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
        target.write_text("\n".join([f"Reviewed: {self.git('rev-parse', 'HEAD')}", f"Reviewer: {reviewer}",
                                     *(lines or ["none: the diff"])]) + "\n", encoding="utf-8")
        return str(target)

    def implement(self):
        self.code("0")
        red = self.run(self.path("red"))
        self.code("a + b")
        green = self.run(self.path("green"))
        self.commit("fix")
        return ["--red", red, "--green", green, "--check", self.run(self.path("check"))]

    def fix(self):
        self.code("b + a")
        self.commit("fix F1")
        return self.git("rev-parse", "HEAD")

    def move(self, how):
        if how == "commit a file":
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
            moved = self.env.tmp / "renamed"
            self.main.rename(moved)
            if self.team:
                self.git("worktree", "repair", str(self.work), repo=moved)
            else:
                self.work = moved
            self.main = self.env.repo = moved

    def follow(self):
        """Do what flow prints until it says the record is finished."""
        for _ in range(30):
            view = self.flow(*self.named()).stdout
            if "No open flow record" in view or " is finished" in view:
                return
            line = next((x[6:] for x in view.splitlines() if x.startswith("Next: ")), None)
            self.test.assertIsNotNone(line, self.story())
            if "commit or ignore" in view:
                self.commit("leftover")
                continue
            result = self.type(line)
            if result.returncode and re.search(r"commit (it|them)", result.stderr):
                self.commit("leftover")
            if "Finished; the record is" in result.stdout:
                return
        self.test.fail("no way on:\n" + self.story())

    def type(self, line):
        """One printed command, its placeholders filled with what an honest agent would put there."""
        words = shlex.split(line.split("  (")[0])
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
            elif word == "WHY":
                argv[i] = "seen in the diff"
            elif word == "COMMIT":
                argv[i] = self.fix_again()
            elif word == "SCOPE":
                argv[i] = "the diff and the run records"
            elif word == "sum: EVIDENCE":
                argv[i] = f"sum: {self.run(self.path('claim'))}"
            elif argv[i - 1] == "--check":
                self.run(str((self.work / word).resolve()))
        return self.flow(*argv)

    def retro(self):
        path = self.folder / "retro.md"
        path.write_text("## Sources\n- the run records\n## Findings\n- none\n", encoding="utf-8")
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
        test.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "", self.story())
        reviewed = [json.loads(line[2:])["head"] for line in text.splitlines() if '"rulings"' in line]
        test.assertEqual(self.tree(reviewed[-1]), self.tree(head), "delivered content was not the reviewed one")
        for commit in re.findall(r"run record sha256:\w+ at (\w+)", report):
            test.assertEqual(self.tree(commit), self.tree(head), f"claim run at {commit} is not the delivered content")
        for line in report.splitlines():
            found = re.search(r"fix commit (\w+)", line)
            if found:
                held = subprocess.run(["git", "-C", str(self.work), "merge-base", "--is-ancestor", found.group(1),
                                       head], env=self.env.environment).returncode == 0
                test.assertEqual("not in the delivered history" not in line, held, line)

    def tree(self, commit):
        return self.git("rev-parse", f"{commit}^{{tree}}")


class Moves(unittest.TestCase):
    def moves(self, team):
        for how, places in MOVES.items():
            if "moved integration" in how and not team:
                continue
            for where in places:
                with self.subTest(f"{how} after {where}"):
                    Build(self, team).walk(how, where)

    def test_solo(self):
        self.moves(False)

    def test_team(self):
        self.moves(True)


if __name__ == "__main__":
    unittest.main()
