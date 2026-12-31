"""A build of several tickets: the spec, the ticket files, and the workers that build them in their own worktrees."""
import atexit
import copy
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from flow_env import READ_ENTRY, Env, review_text, sha

GOAL = ["start", "build", "--goal", "three functions", "--done", "all: run every test"]
WORK = ["--goal", "build the ticket", "--done", "it works: its test", "--stop", "Stop after two failed attempts."]
EVERY = ("import glob, runpy; [runpy.run_path(p) for p in sorted(glob.glob('test_t*.py'))]",)
CLEAN = "none: the whole diff"
FORM = "\n## Return — your receipt\n"


def findings_text(commit, *lines, spec=(), **said):
    """A ticket's findings file: `lines` under Standards, `spec` under Spec, then the worker's rulings."""
    rulings = [line for line in lines if line.startswith("Ruling:")]
    return review_text(commit, *(line for line in lines if line not in rulings), spec=spec,
                       **{"reviewer": "fresh sub-agents", "source": "the ticket", **said}) + "".join(f"{r}\n" for r in rulings)


class Workers:
    """The people around the record: they write tickets, build them in worktrees and fill in their returns."""

    def __init__(self, env, builder="implement"):
        self.env, self.builder, self.named = env, builder, []

    @property
    def record(self):
        return self.env.repo / ".team" / "state.md" if self.named else self.env.record

    def ticket_file(self, n, criterion="returns its number", after="None (can start immediately)"):
        return self.env.write(f".scratch/three/issues/{n:02d}-t{n}.md",
                              f"# {n:02d}: Function t{n}\n\n**What to build:** t{n} returns {n}.\n\n**Blocked by:** {after}\n\n"
                              f"**Status:** ready-for-agent\n\n- [ ] t{n} {criterion}\n- [ ] it is tested\n")

    def brief_path(self, number):
        return self.record.parent / "tasks" / f"{number}.md"

    def git(self, *args, repo=None):
        return subprocess.run(["git", "-C", str(repo or self.env.repo), *args], check=True, capture_output=True,
                              text=True, env=self.env.environment).stdout.strip()

    def run(self, number, name, argv, repo):
        path = self.brief_path(number).with_suffix("") / f"{name}.json"
        done = subprocess.run([sys.executable, "-B", str(self.env.scripts / "validate_contracts.py"), "run", "--out",
                               str(path), "--", *argv], cwd=repo, capture_output=True, text=True, env=self.env.environment)
        assert path.is_file() and path.stat().st_size, done.stderr
        return path

    def worktree(self, number, start="HEAD"):
        path = self.env.tmp / f"wt-{number}"
        self.git("worktree", "add", "-q", str(path), "-b", f"task-{number}", start)
        return path

    def build(self, number, n, repo=None, value=None, shared=None):
        """Red, the code, green, the commit and the check for ticket `n`, in the worker's worktree; `shared` is a file
        with a line `T<n> = 0` for each ticket."""
        repo = repo or self.worktree(number)
        (repo / f"test_t{n}.py").write_text(f"from t{n} import t{n}\nassert t{n}() == {value or n}\n")
        red = self.run(number, "red", [sys.executable, "-B", f"test_t{n}.py"], repo)
        (repo / f"t{n}.py").write_text(f"def t{n}():\n    return {value or n}\n")
        if shared:
            path = repo / shared
            path.write_text(path.read_text().replace(f"T{n} = 0", f"T{n} = {n}"))
        green = self.run(number, "green", [sys.executable, "-B", f"test_t{n}.py"], repo)
        self.git("add", "-A", repo=repo)
        self.git("commit", "-qm", f"t{n}", repo=repo)
        return {"Red run": red, "Green run": green, "Check run": self.check(number, repo)}

    def share(self, number, n):
        """A worker's round for ticket `n` whose files, app.py and test_app.py, all tickets share."""
        repo, test = self.worktree(number), [sys.executable, "-B", "test_app.py"]
        for path, was, now, name in ((repo / "test_app.py", f"# {n}\n", f"assert app.T{n} == {n}\n", "red"),
                                     (repo / "app.py", f"T{n} = 0", f"T{n} = {n}", "green")):
            path.write_text(path.read_text().replace(was, now))
            self.run(number, name, test, repo)
        self.git("commit", "-qam", f"t{n}", repo=repo)
        runs = self.brief_path(number).with_suffix("")
        proof = {"Red run": runs / "red.json", "Green run": runs / "green.json", "Check run": self.check(number, repo)}
        if self.builder == "implement":
            proof["Findings"] = self.findings(number, repo)
        self.fill(number, proof)

    def check(self, number, repo, name="check"):
        return self.run(number, name, [sys.executable, "-B", "-c", *EVERY], repo)

    def findings(self, number, repo, *lines, commit=None, name="findings.md", **said):
        path = self.brief_path(number).with_suffix("") / name
        path.write_text(findings_text(commit or self.git("rev-parse", "HEAD", repo=repo), *lines, **said))
        return path

    def fill(self, number, proof, status="passed"):
        """What the worker writes: the form filled in, with the proof lines given."""
        path = self.brief_path(number)
        head, form = path.read_text(encoding="utf-8").split(FORM)
        form = re.sub(r"(?m)^Closes: .*$", f"Closes: {number}", form)
        form = form.replace("<what changed, with commit, path or digest>", "Built.")
        form = form.replace("<what you inspected or produced, as paths>", "the diff")
        form = re.sub(r"(?m)^(- [^:\n]+): untested$", rf"\1: {status} at the commit", form)
        form = re.sub(r"(?m)^(- Loaded: (\S+) \| \S+: )sha256:.*$",
                      lambda m: f"{m[1]}sha256:{sha(m[2])} read in full at:2026-01-01T00:00:00Z", form)
        form = re.sub(r"(?m)^- Check: start (\S+) \|.*$",
                      r"- Check: start \1 | passed | the brief check at:2026-01-01T00:01:00Z", form)
        form = form.replace("<the proof of this criterion>", "calc.py")
        form = re.sub(r"(?m)^- (Red run|Green run|Check run|Findings|No behaviour|Judge): .*\n", "", form)
        form = form.rstrip("\n") + "\n" + "".join(f"- {k}: {v}\n" for k, v in proof.items())
        path.write_text(head + FORM + form, encoding="utf-8")
        return path

    def work(self, number, n, *findings, repo=None, **code):
        """A worker's whole round for ticket `n`; returns its worktree."""
        repo = repo or self.worktree(number)
        proof = self.build(number, n, repo, **code)
        if self.builder == "implement":
            proof["Findings"] = self.findings(number, repo, *findings)
        self.fill(number, proof)
        return repo

    def merge(self, number):
        self.git("merge", "-q", "--no-edit", f"task-{number}")

    def whole_review(self):
        path = self.env.out / "whole.md"
        path.write_text(findings_text(self.git("rev-parse", "HEAD"), reviewer="another agent", source="spec.md"))
        return path

    def integration_run(self, path):
        done = subprocess.run([sys.executable, "-B", str(self.env.scripts / "validate_contracts.py"), "run", "--out",
                               str(path), "--", sys.executable, "-B", "-c", *EVERY], cwd=self.env.repo,
                              capture_output=True, text=True, env=self.env.environment)
        assert path.is_file(), done.stderr
        return str(path)


# Each starting state is built once and put back at its own path: its record and index hold absolute paths.
READY = {}


class Tickets(Workers):
    def __init__(self, test, builder="implement", count=3, upto="implement", team=False, name="repo",
                 tracker=None, plan="Use the plus operator.", after=(), request=("--request", "none: the ticket tests need none")):
        key = (builder, count, upto, team, name, tracker, plan, after, request)
        ready = READY.get(key)
        if ready and not ready[0]["env"].tmp.exists():
            self.__dict__.update(copy.deepcopy(ready[0]), test=test)
            shutil.copytree(ready[1], self.env.tmp, symlinks=True)
            test.addCleanup(self.env.close)
            return
        super().__init__(Env(name=name), builder)
        self.test, self.count = test, count
        test.addCleanup(self.env.close)
        self.prepare(upto, team, tracker, plan, dict(after), request)
        if key not in READY:
            kept = Path(tempfile.mkdtemp(prefix="flow-ready-"))
            atexit.register(shutil.rmtree, kept, True)
            shutil.copytree(self.env.tmp, kept / "tree", symlinks=True)
            READY[key] = (copy.deepcopy({k: v for k, v in self.__dict__.items() if k != "test"}), kept / "tree")

    def prepare(self, upto, team, tracker, plan, after, request):
        env, builder, count = self.env, self.builder, self.count
        if team:
            env.write(".gitignore", "__pycache__/\n.team/\n")
            env.commit("ignore")
            self.named = ["--record", ".team/state.md"]
        self.runs = 0
        self.published = []
        if tracker:
            env.write("docs/agents/issue-tracker.md", f"# Issue tracker: {tracker}\n")
            self.published = [f"https://example.invalid/issues/{n}" for n in range(1, count + 1)]
        self.spec = env.write(".scratch/three/spec.md", "# Spec\nThree functions.\n")
        self.files = [self.ticket_file(n, **({"after": after[n]} if n in after else {})) for n in range(1, count + 1)]
        self.index = env.repo / ".scratch" / "three" / "index.md"
        env.commit("plan")
        if upto == "files":
            return
        self.ok(*GOAL, *READ_ENTRY)
        self.plan = env.plan(design=plan)
        self.ok("done", "grilling", "--plan", str(self.plan))
        self.ok("branch", "yes", "--spec", str(self.spec), "--tickets", str(self.index), "--builder", builder,
                *request)
        if upto == "to-spec":
            return
        self.have("to-spec")
        self.ok("done", "to-spec", *(["--published", "https://example.invalid/issues/100"] if tracker else []))
        self.have("to-tickets")
        if upto == "to-tickets":
            return
        self.ok(*self.closes_tickets())
        self.commit_index()
        if upto == "implement":
            self.have("implement", "tdd", *(["implement-spec"] if builder == "implement-spec" else []))

    def commit_index(self):
        self.env.commit("tickets index")

    def closes_tickets(self):
        return ["done", "to-tickets", *(w for f in self.files for w in ("--ticket", str(f))),
                *(w for address in self.published for w in ("--published", address))]

    # ------------------------------------------------------------ flow

    def flow(self, *args, cwd=None):
        return self.env.flow(*args, *self.named, cwd=cwd)

    def standing(self):
        """(what the view says of the tickets, its commands without the program's path)."""
        lines = self.ok().splitlines()
        said = next(line for line in lines if line.startswith("Evidence: ")).split("Tickets: ")[1]
        return said, [re.sub(r"python3 \S+/flow\.py ", "", line) for line in lines if line.startswith(("Next: ", "or: "))]

    def ok(self, *args, cwd=None):
        result = self.flow(*args, cwd=cwd)
        self.test.assertEqual(result.returncode, 0, f"{args}: {result.stderr}")
        return result.stdout

    def refused(self, says, *args, cwd=None):
        before = self.record.read_bytes()
        result = self.flow(*args, cwd=cwd)
        self.test.assertNotEqual(result.returncode, 0, f"accepted: {args}\n{result.stdout}")
        self.test.assertIn(says, result.stderr)
        self.test.assertEqual(before, self.record.read_bytes(), "a refusal changed the record")
        for line in result.stderr.splitlines():
            self.test.assertIn(" | fix: ", line)
        return result.stderr

    def have(self, *names):
        for name in names:
            self.ok("load", name, "--have")

    def events(self, kind=None):
        found = [json.loads(line[2:]) for line in self.record.read_text().splitlines() if line.startswith("- {")]
        return [e for e in found if kind in (None, e.get("event"))]

    def validator(self, *args):
        return subprocess.run([sys.executable, "-B", str(self.env.scripts / "validate_contracts.py"), *map(str, args)],
                              capture_output=True, text=True, env=self.env.environment)

    def brief(self, number, ticket=None, *extra):
        self.ok("brief", str(number), "--role", "implementer", *WORK, *(["--ticket", ticket] if ticket else []), *extra)
        return self.brief_path(number)

    def ticket(self, number, n, merge=True):
        self.brief(number, f"{n:02d}")
        repo = self.work(number, n)
        out = self.ok("accept", str(number))
        if merge:
            self.merge(number)
        return repo, out

    def integration_check(self, name="whole"):
        self.runs += 1
        return self.integration_run(self.record.parent / f"{name}-{self.runs}.json")


def typed(line):
    """The flow arguments of a printed command."""
    words = shlex.split(line[line.index("python3 "):])
    return words[2:]
