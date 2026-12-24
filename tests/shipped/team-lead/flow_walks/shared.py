"""What the walks off the build route share: honest evidence of a file, a run, the tracker and the human."""
import sys

from flow_env import READ_ENTRY, review_text, sha
from flow_walks import Case, Stage

GOAL = ["--goal", "add returns the sum", "--done", "sum: python3 test_calc.py"]
SAID = "take the plus operator, and yes, close it"
ISSUE = "https://example.invalid/issues/7"
BUG = [sys.executable, "-B", "test_calc.py"]
PASS = [sys.executable, "-B", "-c", "pass"]
PATHS = {}


def start(route, *extra):
    return lambda env, *more: ["start", route, *GOAL, *extra, *more, *READ_ENTRY]


def d(*args):
    return lambda env: ["done", *args]


def put(env, name, text):
    path = env.out / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def human(env, words=SAID):
    return ["--quote", words, "--source", str(env.repo / "chat.md")]


def with_human(*args, words=SAID):
    return lambda env: [*args, *human(env, words)]


def unread(name):
    """A record that forgot the read of `name`."""
    def edit(env):
        lines = env.text().splitlines(keepends=True)
        env.record.write_text("".join(li for li in lines if f"/{name}/SKILL.md" not in li), encoding="utf-8")
    return edit


def source(step, at):
    """A step closed on one line of a file that exists."""
    return Stage(step, (), d(step, "--source", at))


def findings(env, *lines, reviewed=None, name="findings.md"):
    reviewed = reviewed or env.git("rev-parse", "HEAD")
    return put(env, name, review_text(reviewed, *lines))


def report(*cases):
    return Stage("report", (), d("report", "--met", "sum: seen by the agent"), (
        Case("met-missing-claim", "no evidence for a claim", "claim 'sum' has no evidence", d("report")),
        Case("met-form", "the printed placeholder", "'CLAIM: EVIDENCE'", d("report", "--met", "sum: EVIDENCE")),
        *cases))


def met(env, argv, early=False):
    run = env.run("claim", *argv)
    if early:
        import json
        from pathlib import Path
        data = json.loads(Path(run).read_text())
        data["startedAt"] = "2020-01-01T00:00:00Z"
        Path(run).write_text(json.dumps(data))
    return ["done", "report", "--met", f"sum: {run}"]


def digest_of(env, name):
    return "sha256:" + sha(env.repo / name)
