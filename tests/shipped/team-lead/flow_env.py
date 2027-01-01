"""A throwaway repository that drives `flow` as a program, for the flow tests."""
import atexit
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from paths import SCRIPTS

READ_ENTRY = ["--read", "engineering-workflow,ask-matt"]


def direct_git(path):
    """`path` with Git's own folder just before /usr/bin when `git` there is Apple's launcher, which looks Git up
    again at every call. That folder also holds python3 and make, which /usr/bin would launch from it anyway, so it
    goes no further forward than this."""
    if sys.platform != "darwin" or shutil.which("git", path=path) != "/usr/bin/git":
        return path
    found = subprocess.run(["/usr/bin/xcrun", "--find", "git"], capture_output=True, text=True, check=True)
    folders = path.split(os.pathsep)
    at = next(i for i, folder in enumerate(folders) if os.path.normpath(folder) == "/usr/bin")
    return os.pathsep.join([*folders[:at], str(Path(found.stdout.strip()).parent), *folders[at:]])


PATH = direct_git(os.environ.get("PATH", os.defpath))

# Run as `flow` starts, then compile what that loaded: under a prefix even the standard library is read from there.
WARM = """
import py_compile, runpy, sys
from pathlib import Path
scripts = Path(sys.argv[1]).resolve()
sys.argv = [str(scripts / "flow.py")]
runpy.run_path(sys.argv[0], run_name="warm")["flow_commands"].load()
import flow_kinds
flow_kinds.load()
import locale  # the standard library imports it while a command runs
files = {getattr(module, "__file__", None) for module in list(sys.modules.values())}
files |= {str(path) for path in [*scripts.rglob("*.py"), scripts.parents[2] / "tools" / "review-snapshot.py"]}
for name in files:
    if name and name.endswith(".py") and Path(name).is_file():
        py_compile.compile(name, doraise=True)
"""


@functools.lru_cache(maxsize=None)
def compiled(python):
    """A folder of bytecode for `python` to start the shipped `flow` from, made once a test process and apart from the
    tree. Python still reads each source's time and size, so an edited file is compiled again."""
    folder = tempfile.mkdtemp(prefix="flow-pyc-")
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    subprocess.run([python, "-X", f"pycache_prefix={folder}", "-c", WARM, str(SCRIPTS)], check=True)
    return folder


class Env:
    def __init__(self, scripts=SCRIPTS, name="repo", git=True):
        self.tmp = Path(tempfile.mkdtemp(prefix="flow-test-")).resolve()
        self.scripts = Path(scripts)
        self.repo = self.tmp / name
        self.out = self.tmp / "out"
        self.repo.mkdir()
        self.out.mkdir()
        self.environment = dict(os.environ, PATH=PATH, PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_COUNT="1",
                                CLAUDE_CODE_ENTRYPOINT="",  # flow tells a lead in Claude Code more
                                GIT_CONFIG_KEY_0="maintenance.auto", GIT_CONFIG_VALUE_0="false",
                                # Apple's Git sets its own defaults in a system file.
                                GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.write("request.md", "request: make add return the sum\n")
        if git:
            self.git("init", "-q", "-b", "master")
            self.git("config", "user.email", "test@example.invalid")
            self.git("config", "user.name", "test")
            self.write("calc.py", "def add(a, b):\n    return 0\n")
            self.write("test_calc.py", "from calc import add\nassert add(1, 2) == 3\n")
            self.write(".gitignore", "__pycache__/\n")
            self.write("docs/agents/issue-tracker.md", "# Issue tracker: Local Markdown\n")
            self.git("add", "-A")
            self.git("commit", "-qm", "start")

    def close(self):
        for path in self.tmp.rglob("*"):
            if path.is_dir() and not path.is_symlink():
                path.chmod(0o755)
        shutil.rmtree(self.tmp)

    def words(self, view):
        """The bytes of `view` that its limit counts: a path is as long as the folders are, so none does."""
        return len(re.sub(r"\S*/\S*", "", view.replace(str(self.tmp), "/")).encode("utf-8"))

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True, text=True,
                              env=self.environment).stdout.strip()

    def commit(self, message="work"):
        self.git("add", "-A")
        self.git("commit", "-qm", message, "--allow-empty")

    def flow(self, *args, cwd=None, env=None, python=sys.executable):
        # Only the shipped scripts, which no test edits: bytecode could outlive a change made within a second.
        cache = ["-X", f"pycache_prefix={compiled(python)}"] if self.scripts == SCRIPTS else []
        return subprocess.run([python, "-B", *cache, str(self.scripts / "flow.py"), *args], cwd=cwd or self.repo,
                              capture_output=True, text=True, env=dict(self.environment, **(env or {})))

    def gate(self, record=None, level="entry"):
        return subprocess.run([sys.executable, "-B", str(self.scripts / "validate_contracts.py"), "workflow",
                               str(record or self.record), "--gate", level], capture_output=True, text=True,
                              env=self.environment)

    def run(self, name, *argv, repo=None):
        """A run record of `argv`; returns its path."""
        folder = self.repo / ".mifal"
        path = (folder if folder.is_dir() else self.out) / f"{name}.json"
        for old in (path, Path(f"{path}.stdout"), Path(f"{path}.stderr")):
            old.unlink(missing_ok=True)
        result = subprocess.run([sys.executable, "-B", str(self.scripts / "validate_contracts.py"), "run", "--out",
                                 str(path), "--", *argv], cwd=repo or self.repo, capture_output=True, text=True,
                                env=self.environment)
        if not path.is_file() or not path.stat().st_size:
            raise AssertionError(f"no run record: {result.stderr}")
        return str(path)

    def check_run(self, name="check"):
        return self.run(name, sys.executable, "-B", "test_calc.py")

    def fix_code(self):
        self.write("calc.py", "def add(a, b):\n    return a + b\n")

    def implemented(self, label=""):
        """A red run, the fix, a green run, the commit and the check: the good evidence of implement."""
        red = self.check_run("red" + label)
        self.fix_code()
        green = self.check_run("green" + label)
        self.commit("fix")
        return ["--red", red, "--green", green, "--check", self.check_run("check" + label)]

    @property
    def record(self):
        return self.repo / ".mifal" / "flow.md"

    def text(self):
        return self.record.read_text(encoding="utf-8")

    def edit(self, old, new):
        text = self.text()
        assert old in text, f"'{old}' is not in the record"
        self.record.write_text(text.replace(old, new, 1), encoding="utf-8")

    def log_edit(self, step, **changes):
        """Rewrite fields of the evidence line of `step`, as a hand editor could."""
        lines = self.text().splitlines()
        for i, line in enumerate(lines):
            if line.startswith("- {"):
                event = json.loads(line[2:])
                if event.get("event") == "evidence" and event.get("step") == step:
                    event.update(changes)
                    lines[i] = "- " + json.dumps(event)
        self.record.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def log_opened(self, step, at):
        lines = self.text().splitlines()
        for i, line in enumerate(lines):
            if line.startswith("- {"):
                event = json.loads(line[2:])
                if event.get("event") == "opened" and event.get("step") == step:
                    event["at"] = at
                    lines[i] = "- " + json.dumps(event)
        self.record.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def design_digest(self, plan):
        return subprocess.run([sys.executable, "-B", str(self.scripts / "validate_contracts.py"), "design-digest",
                               str(plan)], capture_output=True, text=True, check=True).stdout.strip()

    def plan(self, name="plan.md", design="Use the plus operator."):
        path = self.out / name
        body = ("## Accepted scope\nMake add return the sum of its two arguments.\n"
                "Accepted: \"make add return the sum\" | the request\n"
                f"## Design decisions\n{design}\n")
        path.write_text(body, encoding="utf-8")
        path.write_text(body + "Human-grilled: grill-me s1 | https://example.invalid/s1 | "
                        f"{self.design_digest(path)}\n", encoding="utf-8")
        return path


def review_text(commit, *standards, spec=(), reviewer="self", source="request.md"):
    """A findings file: the lines under each axis, or the 'none:' line of an axis that found nothing."""
    return "\n".join([f"Reviewed: {commit}", *([f"Reviewer: {reviewer}"] if reviewer else []), f"Spec: {source}",
                      "## Standards", *(standards or ["none: the diff of calc.py"]),
                      "## Spec", *(spec or ["none: the request against the diff"])]) + "\n"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
