"""The build route: one session (stated request), and multi-session with a spec and tickets."""
import json
import os
import subprocess
import sys
from pathlib import Path

from flow_env import READ_ENTRY, review_text, sha
from flow_ticket_env import CLEAN, WORK, Workers
from flow_walks import Case, Stage

GOAL = ["--goal", "add returns the sum", "--done", "sum: python3 test_calc.py"]
ONE = ["--single", "one function"]


def said(env):
    return ["--stated", "make add return the sum", "--source", str(env.repo / "request.md")]


def spaced(env):
    path = env.tmp / "my notes" / "request.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text("nothing here\n", encoding="utf-8")
    return str(path)


def start(env, *extra, read=READ_ENTRY):
    return ["start", "build", *GOAL, *extra, *read]


def decisions(env, line="- use plus | source: the request | cost: none | reversible: yes"):
    path = env.out / "decisions.md"
    path.write_text(f"## Decisions\n{line}\n", encoding="utf-8")
    return str(path)


def d(*args):
    return lambda env: ["done", *args]


# ------------------------------------------------------------ start

START = (
    Case("needs-record", "outside Git without --record", "must be named",
         lambda env: start(env), lambda env: __import__("shutil").rmtree(env.repo / ".git")),
    Case("foreign-file", "a record file flow did not write", "flow did not write it",
         lambda env: start(env), lambda env: env.write(".mifal/flow.md", "# mine\n")),
    Case("route", "a route Ask Matt has not", "the route is one of",
         lambda env: ["start", "ship", *GOAL, *READ_ENTRY]),
    Case("start-clean", "a tracked file edited before the start", "from before this task: calc.py",
         lambda env: start(env), lambda env: env.write("calc.py", "# half a thought\n")),
    Case("goal", "empty goal", "--goal needs one non-empty line",
         lambda env: ["start", "build", "--goal", " ", "--done", "a: b", *READ_ENTRY]),
    Case("done-means", "a claim with no check", "needs 'CLAIM: CHECK'",
         lambda env: ["start", "build", "--goal", "g", "--done", "only a claim", *READ_ENTRY]),
    Case("done-unique", "two claims of one name", "must be unique",
         lambda env: ["start", "build", "--goal", "g", "--done", "a: b", "--done", "a: c", *READ_ENTRY]),
    Case("executor", "an executor with a bar", "--executor needs a plain name",
         lambda env: start(env, "--executor", "a|b")),
    Case("start-reads", "router bodies not read", "needs the read of engineering-workflow",
         lambda env: start(env, read=[])),
    Case("read-known", "a read of no skill", "no skill 'nope'",
         lambda env: start(env, read=["--read", "engineering-workflow,ask-matt,nope"])),
    Case("single", "empty --single", "--single needs one line of why", lambda env: start(env, "--single", " ")),
    Case("stated-single", "--stated without --single", "--stated is for a small build",
         lambda env: start(env, *said(env))),
    Case("single-stated", "--single without --stated", "after grilling", lambda env: start(env, *ONE)),
    Case("grilling-source", "--stated without --source", "--stated needs --source",
         lambda env: start(env, *ONE, "--stated", "words")),
    Case("gate", "stated words the source does not hold", "does not contain the quote",
         lambda env: start(env, *ONE, "--stated", "words nobody said", "--source", str(env.repo / "request.md"))),
    Case("record-folder", "a linked .mifal folder", ".mifal is a link", lambda env: start(env),
         lambda env: (env.repo / ".mifal").symlink_to(env.out)),
    Case("human-source", "a source in a folder with a space", "does not contain the quote",
         lambda env: start(env, *ONE, "--stated", "delete every table", "--source", spaced(env))),
    Case("second-record", "a second record in one worktree", "has an open record",
         lambda env: start(env, "--record", str(env.out / "second.md")),
         lambda env: env.flow(*start(env))),
    Case("skill-known", "load of no skill", "no skill 'nope'", lambda env: ["load", "nope"]),
)

# ------------------------------------------------------------ grilling

def put(env, name, text):
    path = env.out / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def team(env):
    return put(env, "state.md", env.text())


def settled(line):
    return lambda env: ["done", "grilling", "--self-settled", decisions(env, line), "--away", "nobody is here"]


GRILLING = (
    Case("grilling-one", "empty evidence", "exactly one of", d("grilling")),
    Case("grilling-one", "two kinds of grilling", "exactly one of",
         lambda env: ["done", "grilling", "--quote", "x", "--source", "chat", "--plan", str(env.plan())]),
    Case("grilling-empty", "empty quote", "--quote is empty", d("grilling", "--quote", " ", "--source", "chat")),
    Case("placeholder", "the printed placeholders", "stand for what was said",
         d("grilling", "--quote", "WORDS", "--source", "WHERE")),
    Case("grilling-source", "a quote with no source", "--quote needs --source", d("grilling", "--quote", "yes")),
    Case("grilling-file", "an empty plan", "is not a non-empty file",
         lambda env: ["done", "grilling", "--plan", put(env, "empty.md", "")]),
    Case("wrong-evidence", "evidence of another step", "takes grilling evidence",
         lambda env: ["done", "grilling", "--red", "x.json"]),
    Case("human-form", "a placeholder for the words", "needs the human's words and where",
         d("grilling", "--quote", "<words>", "--source", "chat")),
    Case("settled-team", "self-settled on a team record", "a solo record's",
         lambda env: ["done", "grilling", "--self-settled", decisions(env), "--away", "nobody is here", "--record",
                      team(env)]),
    Case("settled-away", "no reason for skipping the interview", "why nobody can answer",
         lambda env: ["done", "grilling", "--self-settled", decisions(env)]),
    Case("settled-away", "a printed reason", "why nobody can answer",
         lambda env: ["done", "grilling", "--self-settled", decisions(env), "--away", "WHY"]),
    Case("grilling-away", "a reason beside an accepted plan", "--away goes with --self-settled",
         lambda env: ["done", "grilling", "--plan", str(env.plan()), "--away", "nobody is here"]),
    Case("stated-single", "a stated request on a build not declared small", "which start declares",
         lambda env: ["done", "grilling", "--stated", "make add return the sum", "--source",
                      str(env.repo / "request.md")]),
    Case("settled-stray", "an irreversible decision in another list mark", "is no '- decision",
         settled("- a | source: x | cost: y | reversible: yes\n* drop it | source: x | cost: y | reversible: no")),
    Case("settled-stray", "an irreversible decision indented", "is no '- decision",
         settled("- a | source: x | cost: y | reversible: yes\n  - delete | source: x | cost: y | reversible: no")),
    Case("settled-empty", "no decision listed", "holds no '- decision", settled("prose only")),
    Case("settled-field", "a decision with no cost", "has no cost", settled("- a | source: x | reversible: yes")),
    Case("settled-word", "reversible is not yes or no", "needs 'reversible: yes'",
         settled("- a | source: x | cost: y | reversible: maybe")),
    Case("settled-hard", "a decision hard to reverse", "is hard to reverse",
         settled("- a | source: x | cost: y | reversible: no")),
    Case("human-record", "the record cites itself", "names the record itself",
         lambda env: ["done", "grilling", "--quote", "Flow record", "--source", str(env.record)]),
    Case("human-source", "a quote the source does not hold", "does not contain the quote",
         lambda env: ["done", "grilling", "--quote", "never said", "--source", str(env.repo / "request.md")]),
    Case("branch-grilled", "branch before grilling closes", "after grilling closes",
         lambda env: ["branch", "no", "--reason", "x"]),
    Case("step-order", "a review of another snapshot is not closable yet", "current step is grilling",
         d("review")),
)

# ------------------------------------------------------------ branch



def yes(*flags):
    return lambda env: ["branch", "yes", "--spec", "s.md", "--tickets", "t.md", "--builder", "implement", *flags]


BRANCH = (
    Case("branch-first", "done before the branch is recorded", "record Ask Matt's branch", d()),
    Case("branch-answer", "neither yes nor no", "the answer is yes or no", lambda env: ["branch", "maybe"]),
    Case("branch-reason", "no without a reason", "no needs --reason alone", lambda env: ["branch", "no"]),
    Case("placeholder", "the printed reason", "WHY stands for your reason",
         lambda env: ["branch", "no", "--reason", "WHY"]),
    Case("placeholder", "the printed paths", "FILE stands for a path",
         lambda env: ["branch", "yes", "--spec", "FILE", "--tickets", "FILE", "--builder", "implement"]),
    Case("settled-read", "the self-settled file removed", "self-settled file is unavailable",
         lambda env: ["branch", "no", "--reason", "x"], lambda env: (env.out / "decisions.md").unlink()),
    Case("branch-outputs", "yes without its outputs", "yes needs --spec and --tickets",
         lambda env: ["branch", "yes"]),
    Case("branch-builder", "yes without a builder", "yes needs --builder",
         lambda env: ["branch", "yes", "--spec", "s.md", "--tickets", "t.md"]),
    Case("branch-request", "yes without the human's request", "no request is saved", yes()),
    Case("placeholder", "the printed reason for no request", "WHY stands for your reason", yes("--request", "none: WHY")),
    Case("request-none", "no request beside a file", "cannot go with a file",
         yes("--request", "none: a call", "--request", "request.md")),
    Case("request-message", "a request that is not there", "is not a file with the human's message",
         yes("--request", "gone.md")),
    Case("request-file", "a second file that is not there", "is no file or folder",
         yes("--request", "request.md", "--request", "gone.md")),
)


def unpin(env, key):
    import re
    env.record.write_text(re.sub(rf"{key}: sha256:[0-9a-f]{{64}}", f"{key}: sha256:{'0' * 64}", env.text()),
                          encoding="utf-8")


def spec_file(env):
    return put(env, "spec.md", "The spec: add returns the sum.\n")


def plain_ticket(env):
    return put(env, "ticket-1.md", "Ticket 1: make add return the sum.\n")


def three(env):
    """The plan of three tickets, as the good commands take it."""
    crew = Workers(env)
    return [w for n in (1, 2, 3) for w in ("--ticket", str(crew.ticket_file(n)))]


def planned(env):
    argv = ["done", "to-tickets", *three(env)]
    env.commit("the tickets")
    return argv


def online(env):
    env.write("docs/agents/issue-tracker.md", "# Issue tracker: GitHub\n")


def no_tracker(env):
    (env.repo / "docs" / "agents" / "issue-tracker.md").unlink()


SPEC = (
    Case("tracker", "no issue tracker file", "docs/agents/issue-tracker.md does not say", d("to-spec"), no_tracker),
    Case("spec-published", "an online tracker and no address", "where the spec was published",
         lambda env: ["done", "to-spec", "--spec", spec_file(env)], online),
    Case("tracker", "the body of a step whose tracker is unknown", "docs/agents/issue-tracker.md does not say",
         lambda env: ["load", "to-spec"], no_tracker),
    Case("spec-file", "no spec file", "is not a non-empty file", d("to-spec")),
    Case("wrong-evidence", "evidence of another step", "takes spec evidence",
         lambda env: ["done", "to-spec", "--plan", str(env.plan())]),
    Case("branch-once", "a second branch", "already recorded", lambda env: ["branch", "no", "--reason", "x"]),
)

TICKETS = (
    Case("tracker", "no issue tracker file", "docs/agents/issue-tracker.md does not say",
         lambda env: ["done", "to-tickets", *three(env)], no_tracker),
    Case("tickets-published", "an online tracker and no addresses", "one --published for each --ticket",
         lambda env: ["done", "to-tickets", *three(env)], online),
    Case("brief-ticket-step", "a ticket's brief before there are tickets", "tickets are built at implement",
         lambda env: brief(1, "--ticket", "01")),
    Case("ticket-names", "two files of one name", "two tickets are named 01-t1",
         lambda env: ["done", "to-tickets", *three(env), "--ticket", str(env.write("other/01-t1.md", "x\n"))]),
    Case("ticket-step", "a later ticket before building began", "the current step is to-tickets",
         lambda env: ["ticket", plain_ticket(env), "--reason", "x", "--source", "y"]),
    Case("tickets-some", "empty evidence", "at least one --ticket", d("to-tickets")),
    Case("ticket-file", "an empty ticket", "non-empty file of its own",
         lambda env: ["done", "to-tickets", "--ticket", put(env, "t.md", "")]),
    Case("tickets-index", "an index somebody else wrote", "flow did not write it",
         lambda env: ["done", "to-tickets", "--ticket", plain_ticket(env)],
         lambda env: put(env, "tickets.md", "my notes\n")),
    Case("file-changed", "the accepted spec changed", "to-spec evidence changed",
         lambda env: ["done", "to-tickets", "--ticket", plain_ticket(env)],
         lambda env: put(env, "spec.md", "A different spec.\n")),
    Case("spec-pin", "the pin edited out of the Route decision", "no longer pins the accepted spec",
         lambda env: ["done", "to-tickets", "--ticket", plain_ticket(env)],
         lambda env: unpin(env, "spec")),
)

# ------------------------------------------------------------ implement

IMPL = ["done", "implement"]


def implement(build):
    """A case argv: `build(env)` prepares the runs and returns the flags."""
    return lambda env: [*IMPL, *build(env)]


def runs(env, red="red", green="green", check="check"):
    flags = env.implemented()
    by = dict(zip(("--red", "--green", "--check"), flags[1::2]))
    return ["--red", by[f"--{red}"], "--green", by[f"--{green}"], "--check", by[f"--{check}"]]


def early_red(env):
    """A run made before the implement step opened is older than the step."""
    flags = env.implemented()
    env.log_opened("implement", "2999-01-01T00:00:00.000000Z")
    return flags


def green_first(env):
    env.fix_code()
    green = env.check_run("green")
    env.write("calc.py", "def add(a, b):\n    return 0\n")
    red = env.check_run("red")
    env.fix_code()
    env.commit("fix")
    return ["--red", red, "--green", green, "--check", env.check_run()]


def flaky(env):
    """Red and green on one content: only a file Git ignores differs."""
    probe = [sys.executable, "-B", "-c", "import os,sys; sys.exit(not os.path.exists('.mifal/flag'))"]
    red = env.run("red", *probe)
    env.write(".mifal/flag", "")
    green = env.run("green", *probe)
    env.fix_code()
    env.commit("fix")
    return ["--red", red, "--green", green, "--check", env.check_run()]


def two_commands(env):
    flags = env.implemented()
    flags[1] = env.run("other", sys.executable, "-B", "-c", "raise SystemExit(1)")
    return flags


def failing_check(env):
    flags = env.implemented()
    flags[5] = env.run("bad", sys.executable, "-B", "-c", "raise SystemExit(1)")
    return flags


def uncommitted(env):
    red = env.check_run("red")
    env.fix_code()
    green = env.check_run("green")
    return ["--red", red, "--green", green, "--check", env.check_run()]


def no_commit(env):
    return ["--no-behaviour", "docs", "--check", env.run("check", sys.executable, "-B", "-c", "pass")]


def dirty(env):
    flags = env.implemented()
    env.write("calc.py", "def add(a, b):\n    return a + b  # edited\n")
    return flags


def older_head(env):
    flags = env.implemented()
    env.commit("another")
    return flags


def changed_after(env):
    flags = env.implemented()
    env.write("new.py", "x = 1\n")
    return flags


def away(env):
    """A passing run record made in another repository."""
    other = env.tmp / "other"
    other.mkdir()
    for args in (["init", "-q"], ["config", "user.email", "o@example.invalid"], ["config", "user.name", "o"],
                 ["commit", "-qm", "o", "--allow-empty"]):
        subprocess.run(["git", "-C", str(other), *args], check=True, capture_output=True)
    return env.run("away", sys.executable, "-B", "-c", "pass", repo=other)


def elsewhere(env):
    flags = env.implemented()
    flags[1] = away(env)
    return flags


def empty_commit(env):
    env.commit("empty")
    return ["--no-behaviour", "docs", "--check", env.run("check", sys.executable, "-B", "-c", "pass")]


def untracked(env):
    red = env.check_run("red")
    env.fix_code()
    env.write("newmod.py", "x = 1\n")
    green = env.check_run("green")
    env.git("add", "calc.py")
    env.git("commit", "-qm", "fix without the new module")
    return ["--red", red, "--green", green, "--check", env.check_run()]


def used_already(env):
    flags = env.implemented()
    env.log_edit("scope", runs=[sha(flags[1])])
    return flags


IMPLEMENT = (
    Case("delivered-tickets", "a ticket's flag on one build", "is for a build of several tickets",
         implement(lambda env: ["--delivered", "x"])),
    Case("impl-behaviour", "empty evidence", "needs --red and --green", implement(lambda env: [])),
    Case("impl-behaviour", "an empty reason", "needs --red and --green",
         implement(lambda env: ["--no-behaviour", " "])),
    Case("needs-git", "no Git", "need a Git repository",
         lambda env: [*IMPL, "--no-behaviour", "docs", "--check", "x.json", "--record", str(env.record)],
         lambda env: __import__("shutil").rmtree(env.repo / ".git")),
    Case("impl-both", "a reason and a red run", "cannot go with --red",
         implement(lambda env: [*env.implemented(), "--no-behaviour", "docs"])),
    Case("impl-check", "no repository check", "needs --check", implement(lambda env: env.implemented()[:4])),
    Case("wrong-evidence", "evidence of another step", "takes implement evidence",
         lambda env: [*IMPL, "--quote", "x"]),
    Case("run-readable", "an empty run record", "not a complete run record",
         implement(lambda env: [*env.implemented()[:5], put(env, "none.json", "")])),
    Case("run-here", "a run in another repository", "ran in another repository", implement(elsewhere)),
    Case("same-repository", "a check in another repository", "shares no Git folder",
         implement(lambda env: [*env.implemented()[:5], away(env)])),
    Case("run-fresh", "a run older than the step", "ran before the implement step opened", implement(early_red)),
    Case("run-used", "a run that served another step", "already served another step", implement(used_already)),
    Case("run-distinct", "one record twice", "is named twice", implement(lambda env: runs(env, check="green"))),
    Case("red-fails", "a red run that passed", "it must fail", implement(lambda env: runs(env, red="check"))),
    Case("green-passes", "a green run that failed", "--green failed", implement(lambda env: runs(env, green="red"))),
    Case("same-command", "two different commands", "are different commands", implement(two_commands)),
    Case("red-first", "green recorded before red", "ran before --red ended", implement(green_first)),
    Case("red-other-content", "one content for both", "ran on the same content", implement(flaky)),
    Case("check-passes", "a failing check", "--check failed", implement(failing_check)),
    Case("check-committed", "no commit since the start", "nothing is committed", implement(no_commit)),
    Case("check-committed", "only an empty commit", "nothing is committed", implement(empty_commit)),
    Case("check-untracked", "a new file left out of the commit", "are in no commit", implement(untracked)),
    Case("check-clean", "uncommitted changes", "uncommitted changes", implement(uncommitted)),
    Case("check-head", "a check on an older commit", "ran on an older commit", implement(older_head)),
    Case("check-current", "content changed after the check", "content changed during or after",
         implement(changed_after)),
    Case("boundary-option", "an unknown boundary", "--boundary is one of",
         lambda env: [*IMPL, "--boundary", "teleport", "--reason", "x", *env.implemented()]),
    Case("boundary-reason", "a boundary without a reason", "--boundary needs --reason",
         lambda env: [*IMPL, "--boundary", "clear", *env.implemented()]),
    Case("branch-once", "branch after implement opened", "already recorded",
         lambda env: ["branch", "no", "--reason", "x"]),
    Case("findings-step", "findings before the review step", "not review",
         lambda env: ["findings", str(env.out / "findings.md")]),
    Case("rule-step", "a ruling before the review step", "not review", lambda env: ["rule", "F1", "later", "x"]),
    Case("stop-reason", "the printed reason", "stop needs your reason", lambda env: ["stop", "--reason", "WHY"]),
)

# ------------------------------------------------------------ review

def forge(env, name, run):
    """Put another run record in `name`'s place and rewrite the log's digests to match, as a forger would."""
    (env.repo / ".mifal" / f"{name}.json").write_text(Path(run).read_text(encoding="utf-8"), encoding="utf-8")
    events = [json.loads(line[2:]) for line in env.text().splitlines() if line.startswith("- {")]
    entry = next(e for e in events if e.get("step") == "implement" and e.get("event") == "evidence")
    paths = (p.replace("././", f"{env.repo / '.mifal'}/") for p, _ in entry["files"])
    files = [[p, sha(p)] for p in paths]
    env.log_edit("implement", files=files, runs=[digest for _, digest in files])


def forged(name, *argv):
    return lambda env: forge(env, name, env.run("forged", sys.executable, "-B", "-c", *argv))


REVIEW = (
    Case("file-changed", "an implement run record changed", "implement evidence changed",
         d("review"), lambda env: (env.repo / ".mifal" / "green.json").write_text("{}", encoding="utf-8")),
    Case("impl-shape", "the log lost its runs", "lacks its run records", d("review"),
         lambda env: env.log_edit("implement", names=[], files=[], runs=[])),
    Case("red-fails", "a forged passing run where red was", "--red passed", d("review"), forged("red", "pass")),
    Case("same-command", "a forged green of another command", "are different commands", d("review"),
         forged("green", "pass")),
    Case("check-passes", "a forged failing check", "--check failed", d("review"),
         forged("check", "raise SystemExit(1)")),
    Case("run-here", "a forged run from another repository", "ran in another repository", d("review"),
         lambda env: forge(env, "check", away(env))),
    Case("same-repository", "a forged entry in another repository", "shares no Git folder", d("review"),
         lambda env: (away(env), env.log_edit("implement", repo=str(env.tmp / "other")))),
    Case("impl-runs", "digests that are not the files'", "does not list its run records' digests", d("review"),
         lambda env: env.log_edit("implement", runs=["1", "2", "3"])),
    Case("log-forged", "evidence of a kind that is not the step's", "the log holds 'spec' evidence", d("review"),
         lambda env: env.log_edit("implement", kind="spec")),
    Case("run-reused", "one run record in two steps", "serves both", d("review"),
         lambda env: env.log_edit("scope", runs=[sha(env.repo / ".mifal" / "red.json")])),
)


def findings(env, *lines, name="findings.md", commit=None, age=0, **said):
    path = env.out / name
    path.write_text(review_text(commit or env.git("rev-parse", "HEAD"), *lines, **said), encoding="utf-8")
    if age:
        import os
        os.utime(path, (path.stat().st_mtime - age,) * 2)
    return str(path)


F1 = "- F1 | calc.py:2 | negative numbers | wrong sum"


def review(*flags, **file):
    return lambda env: ["done", "review", "--findings", findings(env, **file), *flags]


def received(env, *lines):
    path = findings(env, *(lines or [F1]))
    assert env.flow("findings", path).returncode == 0


def fixed(env, rule=True, after=""):
    """F1 received, fixed in a commit, and ruled upheld with it; `after` is one more commit nobody ruled."""
    received(env)
    env.write("calc.py", "def add(a, b):\n    return b + a\n")
    env.commit("fix F1")
    if rule:
        assert env.flow("rule", "F1", "upheld", "it is wrong", "--fix", env.git("rev-parse", "HEAD")).returncode == 0
    if after:
        env.write(after, "x\n")
        env.commit(after)


def done(*flags, setup_runs=None):
    return lambda env: ["done", "review", *flags, *(setup_runs(env) if setup_runs else [])]


def checked(env, name="after"):
    return ["--check", env.check_run(name)]


def skip(env):
    return ["--no-rereview", "small", *checked(env)]


def unworked(env):
    """The work taken back out of the checkout, in a commit."""
    env.git("checkout", "-q", "HEAD~1", "--", "calc.py")
    env.commit("back")


REVIEW_CLOSE = (
    Case("work-missing", "the work is not in the judged checkout", "none of what implement changed",
         lambda env: ["findings", findings(env)], unworked),
    Case("here-work", "move to a checkout without the work", "none of what implement changed",
         lambda env: ["done", "--here"], unworked),
    Case("here-reason", "a printed reason for work flow cannot see", "says in one line where the work is",
         lambda env: ["done", "--here", "--reason", "WHERE THE WORK IS"]),
    Case("review-findings", "empty evidence", "needs findings first", d("review")),
    Case("findings-file", "no findings file", "is not a findings file", d("review", "--findings", "none.md")),
    Case("findings-format", "a line that is no finding", "unjudged line",
         lambda env: ["done", "review", "--findings", findings(env, F1, "also bad")]),
    Case("findings-format", "one list, with no axis", "no 'Spec:' line", lambda env: ["findings", put(
        env, "flat.md", f"Reviewed: {env.git('rev-parse', 'HEAD')}\nReviewer: self\nnone: the diff\n")]),
    Case("findings-reviewer", "no reviewer named", "needs a 'Reviewer:' line", review(reviewer="")),
    Case("findings-commit", "a review of another snapshot", "says it reviewed",
         review(commit="0" * 40)),
    Case("findings-clean", "uncommitted work", "the findings did not see",
         lambda env: ["done", "review", "--findings", findings(env)],
         lambda env: env.write("calc.py", "def add(a, b):\n    return 1\n")),
    Case("findings-id", "an id used twice", "needs an id no other round used",
         lambda env: ["done", "review", "--findings", findings(env, F1, F1)]),
    Case("findings-fresh", "a findings file from before the step", "older than the review step", review(age=3600)),
    Case("review-ruled", "a finding with no verdict", "F1 has no ruling", d("review"), received),
    Case("review-fix", "upheld with no fix", "upheld with no fix commit", d("review"),
         lambda env: (received(env), env.flow("rule", "F1", "upheld", "yes"))),
    Case("review-fix-held", "a ruled fix reset away", "the commit being closed", d("review"),
         lambda env: (fixed(env), env.git("reset", "-q", "--hard", "HEAD~1"))),
    Case("review-current", "fixes nobody looked at", "ones nobody reviewed", d("review"), fixed),
    Case("review-why", "a printed reason", "--no-rereview needs your reason",
         lambda env: ["done", "review", "--no-rereview", "WHY", *checked(env)], fixed),
    Case("review-unnamed", "a commit no ruling names", "is no ruled fix", done(setup_runs=skip),
         lambda env: fixed(env, after="notes.md")),
    Case("review-check", "no check after the fix", "needs --check", d("review", "--no-rereview", "small"), fixed),
    Case("review-check-passes", "a failing check", "--check failed",
         lambda env: ["done", "review", "--no-rereview", "small", "--check",
                      env.run("after", sys.executable, "-B", "-c", "raise SystemExit(1)")], fixed),
    Case("review-check-head", "a check on another commit", "another commit than the one",
         lambda env: ["done", "review", "--no-rereview", "small", "--check", str(env.repo / ".mifal" / "early.json")],
         lambda env: (env.check_run("early"), fixed(env))),
    Case("review-check-here", "a check in another repository", "--check ran in another repository",
         lambda env: ["done", "review", "--no-rereview", "small", "--check", away(env)], fixed),
    Case("review-check-fresh", "a check from before the step", "before the review step opened",
         lambda env: ["done", "review", "--no-rereview", "small", *checked(env)],
         lambda env: (fixed(env), env.log_opened("review", "2099-01-01T00:00:00.000000Z"))),
    Case("review-check-used", "implement's check again", "already served another step",
         lambda env: ["done", "review", "--check", str(env.repo / ".mifal" / "check.json"), "--findings",
                      findings(env)]),
    Case("review-clean", "uncommitted work at the close", "uncommitted work was not reviewed",
         done(setup_runs=lambda env: []),
         lambda env: (received(env, "none: calc.py"), env.write("calc.py", "def add(a, b):\n    return 2\n"))),
    Case("rule-id", "an id nobody found", "no finding 'F9'", lambda env: ["rule", "F9", "later", "x"], received),
    Case("rule-verdict", "no such verdict", "the verdict is upheld", lambda env: ["rule", "F1", "maybe", "x"], received),
    Case("rule-why", "a printed reason", "needs your reason", lambda env: ["rule", "F1", "later", "WHY"], received),
    Case("rule-fix", "a fix on a rejected finding", "only an upheld finding",
         lambda env: ["rule", "F1", "rejected", "x", "--fix", "HEAD"], received),
    Case("rule-commit", "the reviewed commit as its own fix", "no commit made after",
         lambda env: ["rule", "F1", "upheld", "x", "--fix", "HEAD"], received),
)


def reports(env, *flags, met=True, age=3600):
    path = env.out / "retro.md"
    path.write_text("## Sources\n- the run records\n## Findings\nnone: the run records\n", encoding="utf-8")
    import os
    os.utime(path, (path.stat().st_mtime - age,) * 2)
    claim = ["--met", "sum: it passed"] if met else []
    return ["done", "retro", "--retro", str(path), *claim, *flags]


def smooth(env, *flags):
    return ["done", "retro", "--smooth", "the diff", *flags]


def met(evidence):
    return lambda env: smooth(env, "--met", f"sum: {evidence(env)}")


def dirty_run(env):
    """A claim's run made while a new file lay loose, which is then dropped."""
    env.write("stray.py", "x = 1\n")
    env.run("dirty", sys.executable, "-B", "test_calc.py")
    (env.repo / "stray.py").unlink()


RETRO = (
    Case("retro-one", "empty evidence", "exactly one of", d("retro", "--met", "sum: x")),
    Case("retro-scope", "a printed scope", "what was examined", lambda env: ["done", "retro", "--smooth", "SCOPE",
                                                                             "--met", "sum: x"]),
    Case("pr-url", "a printed pull request", "--pr needs the pull request",
         lambda env: smooth(env, "--met", "sum: x", "--pr", "URL")),
    Case("pr-read", "a pull request without the pr body", "needs the read of pr",
         lambda env: smooth(env, "--met", "sum: x", "--pr", "https://example.invalid/1")),
    Case("met-form", "a printed claim", "--met takes one", lambda env: smooth(env, "--met", "CLAIM: EVIDENCE")),
    Case("met-missing", "a run record that is not there", "there is no run record",
         lambda env: smooth(env, "--met", "sum: .mifal/gone.json")),
    Case("met-passed", "a failed run", "did not pass",
         met(lambda env: env.run("bad", sys.executable, "-B", "-c", "raise SystemExit(1)"))),
    Case("met-content", "a run of an older commit", "did not run on the final commit",
         lambda env: smooth(env, "--met", f"sum: {env.repo / '.mifal' / 'green.json'}")),
    Case("met-loose", "a run over a file that is in no commit", "in no commit",
         lambda env: smooth(env, "--met", f"sum: {env.repo / '.mifal' / 'dirty.json'}"), dirty_run),
    Case("met-missing-claim", "a claim with no evidence", "has no evidence", lambda env: smooth(env)),
    Case("retro-file", "no retro file", "is not a file", d("retro", "--retro", "none.md", "--met", "sum: x")),
    Case("retro-fresh", "a retro from before the step", "older than the retro step",
         lambda env: reports(env), None),
    Case("gate", "a report with no findings section", "Retro evidence needs", lambda env: ["done", "retro", "--retro",
         put(env, "retro.md", "## Sources\n- x\n"), "--met", "sum: x"]),
    Case("retro-candidates", "a finding in prose", "the unjudged line 'it was slow'", lambda env: ["done", "retro",
         "--retro", put(env, "retro.md", "## Sources\n- x\n## Findings\nit was slow\n"), "--met", "sum: x"]),
    Case("delivered-loose", "a lesson left uncommitted", "nobody looked at the uncommitted",
         lambda env: smooth(env, "--met", "sum: x"), lambda env: env.write("LESSONS.md", "x\n")),
    Case("delivered-reviewed", "a commit after the review", "the review is not finished",
         lambda env: smooth(env, "--met", "sum: x"), lambda env: (env.write("LESSONS.md", "x\n"), env.commit("l"))),
    Case("findings-reopen", "a second look at the same content", "nothing to look at",
         lambda env: ["findings", findings(env, name="again.md")]),
    Case("review-ruling-log", "the rulings the review closed on, rewritten", "not the ones review closed on",
         d("retro"), lambda env: env.log_edit("review", rulings={"F9": ["later", None]})),
    Case("retro-exists", "a smooth retro over a file", "is in the way", lambda env: smooth(env, "--met", "sum: x"),
         lambda env: (env.repo / ".mifal" / "retro-smooth.md").write_text("mine\n")),
)


# ------------------------------------------------------------ several tickets

def tickets(builder, *before):
    """The stage's good command for the walk of `builder`: `before` acts on the crew, the last item is the argv."""
    *acts, argv = before

    def good(env):
        crew = Workers(env, builder)
        for act in acts:
            act(crew)
        return argv(crew) if callable(argv) else argv
    return good


def brief(number, *extra):
    return ["brief", str(number), "--role", "implementer", *WORK, *extra]


def built(number, n):
    """The worker's code and runs; the return is not written yet."""
    return lambda crew: crew.build(number, n, crew.worktree(number))


def returned(number, *findings, drop=(), commit=None, swap=None, **options):
    """The worker's return over the runs `built` made, with one fault."""
    def act(crew):
        folder = crew.brief_path(number).with_suffix("")
        repo = crew.env.tmp / f"wt-{number}"
        proof = {"Red run": folder / "red.json", "Green run": folder / "green.json", "Check run": folder / "check.json"}
        if crew.builder == "implement":
            proof["Findings"] = crew.findings(number, repo, *findings, commit=commit(crew, repo) if commit else None, **options)
        proof.update(swap(crew, repo) if swap else {})
        crew.fill(number, {k: v for k, v in proof.items() if k not in drop})
    return act


def case(rule, label, says, act, argv=("accept", "1")):
    return Case(rule, label, says, lambda env: list(argv), lambda env: act(Workers(env)))


def base(crew, repo):
    return crew.git("rev-parse", "HEAD~1", repo=repo)


def later_commit(crew, repo):
    """One more commit and a check at it."""
    (repo / "t1.py").write_text("def t1(*args):\n    return 1\n")
    crew.git("commit", "-qam", "more", repo=repo)
    return {"Check run": crew.check(1, repo, "check-2")}


def loose(crew, repo):
    (repo / "loose.py").write_text("x = 1\n")
    return {"Check run": crew.check(1, repo, "check-2")}


def nothing_done(crew, repo):
    crew.git("reset", "-q", "--hard", "HEAD~1", repo=repo)
    return {"No behaviour": "docs", "Check run": crew.check(1, repo, "check-2")}


def older(crew):
    returned(1)(crew)
    os.utime(crew.brief_path(1).with_suffix("") / "findings.md", (1, 1))


def later_ticket(*said, n=4):
    return lambda env: ["ticket", str(Workers(env).ticket_file(n) if n > 3 else env.repo / f".scratch/three/issues/0{n}-t{n}.md"),
                        *said]


def reword(env):
    path = env.repo / ".scratch/three/issues/02-t2.md"
    path.write_text(path.read_text().replace("returns its number", "returns a word"))


BRIEFING = (
    Case("tickets-pin", "the tickets pin edited out", "no longer pins the accepted tickets",
         lambda env: ["done", "implement", "--quote", "x"], lambda env: unpin(env, "tickets")),
    Case("file-changed", "the accepted plan changed", "grilling evidence changed", lambda env: ["done", "implement"],
         lambda env: put(env, "plan.md", (env.out / "plan.md").read_text() + "\nAnother decision.\n")),
    Case("grilling-line", "the Grilling line replaced", "no longer matches", lambda env: ["done", "implement"],
         lambda env: env.edit("Grilling: accepted:", "Grilling: interview: again, was")),
    Case("ticket-changed", "a criterion rewritten", "ticket 02 changed since it was accepted", lambda env: brief(1), reword),
    Case("ticket-why", "a later ticket with no reason", "needs --reason and --source", later_ticket()),
    Case("ticket-published", "a later ticket published nowhere", "say where ticket 04 was published",
         later_ticket("--reason", "x", "--source", "y"), online),
    Case("brief-seams", "seams for a researcher", "--seams is the implementer's",
         lambda env: ["brief", "1", "--role", "researcher", *WORK, "--seams", "x"]),
    Case("brief-request", "the request for a researcher", "--request is the griller's",
         lambda env: ["brief", "1", "--role", "researcher", *WORK, "--request", "message.md"]),
    Case("placeholder", "a later ticket with the printed words", "WHY and WHERE stand for",
         later_ticket("--reason", "WHY", "--source", "WHERE")),
    Case("ticket-same", "a later ticket that is none", "there is nothing to record",
         later_ticket("--reason", "x", "--source", "y", n=2)),
    Case("ticket-dropped", "no such ticket dropped", "no ticket '09'",
         lambda env: ["ticket", "09", "--dropped", "--reason", "x", "--source", "y"]),
    Case("brief-ticket", "a brief on no ticket", "no ticket '09'", lambda env: brief(1, "--ticket", "09")),
    Case("brief-ticket-role", "a ticket for a researcher", "only an implementer brief builds a ticket",
         lambda env: ["brief", "1", "--role", "researcher", *WORK, "--ticket", "01"]),
    Case("impl-tickets-own", "one pair of runs for all tickets", "each ticket brings its own runs",
         lambda env: ["done", "implement", "--no-behaviour", "docs", "--check", "x.json"]),
    Case("ticket-open", "tickets nobody built", "ticket 03 is open", lambda env: ["done", "implement"]),
)

RETURN = (
    case("accept-dropped", "the return of a dropped ticket", "ticket 01 was dropped", lambda crew: (
         returned(1)(crew), crew.env.flow("ticket", "01", "--dropped", "--reason", "x", "--source", "y"))),
    case("ticket-run", "a return with no check", "names no Check run", returned(1, drop=("Check run",))),
    case("ticket-both", "a reason and a red run", "cannot go with a Red run",
         returned(1, swap=lambda crew, repo: {"No behaviour": "docs"})),
    case("ticket-why", "a printed reason", "'No behaviour:' needs its reason",
         returned(1, drop=("Red run", "Green run"), swap=lambda crew, repo: {"No behaviour": "WHY"})),
    case("ticket-work", "a ticket with no commit", "nothing is committed for ticket 01",
         returned(1, drop=("Red run", "Green run"), swap=nothing_done)),
    case("ticket-loose", "a check over a loose file", "saw loose.py in no commit", returned(1, swap=loose)),
    case("ticket-review", "no review of its own", "ticket 01 has no review of its own", returned(1, drop=("Findings",))),
    case("ticket-findings", "a line that is no finding", "unjudged line", returned(1, F1, "also bad")),
    case("ticket-spec", "a ticket reviewed against no spec", "the ticket is the spec",
         returned(1, source="none: nobody wrote one")),
    case("ticket-reviewer", "reviewed by who built it", "by fresh agents", returned(1, reviewer="implementer-1")),
    case("ticket-reviewed", "a review of the commit before the work", "which is no commit of this ticket",
         returned(1, commit=base)),
    case("ticket-finding-id", "two findings of one name", "two findings are named F1",
         returned(1, F1, F1, "Ruling: F1 | later | x")),
    case("ticket-review-fresh", "a review from before the brief", "is older than the brief", older),
    case("ticket-ruled", "a finding with no ruling", "F1 has no ruling", returned(1, F1)),
    case("ruling-verdict", "no such verdict", "F1: the verdict is", returned(1, F1, "Ruling: F1 | maybe | x")),
    case("ruling-form", "a printed reason", "needs 'Ruling: ID", returned(1, F1, "Ruling: F1 | later | WHY")),
    case("ticket-ruling-known", "a ruling on nothing", "names no finding: F9", returned(1, "Ruling: F9 | later | x", CLEAN)),
    case("ticket-fix", "upheld with no fix", "names no fix commit", returned(1, F1, "Ruling: F1 | upheld | x")),
    case("ticket-fix-later", "the reviewed commit as its own fix", "is no commit made after the reviewed one",
         returned(1, F1, "Ruling: F1 | upheld | x | HEAD")),
    case("ticket-unseen", "a commit after the review", "came after the review",
         returned(1, commit=lambda crew, repo: crew.git("rev-parse", "HEAD", repo=repo), swap=later_commit)),
    Case("accept-ticket-flags", "a ticket's flag on another brief", "belong to a ticket's brief",
         lambda env: ["accept", "5", "--still", "x"],
         lambda env: (env.flow("brief", "5", "--role", "researcher", *WORK), Workers(env, "implement-spec").fill(5, {}))),
    case("accept-still", "a printed reason", "--still needs one line", returned(1), ("accept", "1", "--still", "WHY")),
)

MERGED = (
    case("impl-check", "no check of the whole", "needs --check", lambda crew: None, ("done", "implement")),
    case("ticket-delivered", "a ticket left out of the branch", "ticket 03 is not in", lambda crew: (
         crew.git("reset", "-q", "--hard", "HEAD~1"), crew.integration_run(crew.record.parent / "early.json")),
         ("done", "implement", "--check", ".mifal/early.json")),
    case("delivered-words", "a printed place", "says in one line where the work is", lambda crew: None,
         ("done", "implement", "--check", ".mifal/check.json", "--delivered", "WHERE THE WORK IS")),
)

AFTER = (
    Case("findings-spec", "no spec named beside a pinned one", "the record pins a spec",
         lambda env: ["findings", findings(env, source="none: nobody wrote one", name="none.md")]),
    Case("impl-tickets", "a ticket edited out of the evidence", "does not cover every ticket", d("review"),
         lambda env: env.log_edit("implement", tickets=[])),
    Case("impl-accept", "a return the log does not hold", "holds no accepted return 9", d("review"),
         lambda env: env.log_edit("implement", tickets=[["01", "9", "x"], ["02", "9", "x"], ["03", "9", "x"]])),
    Case("accept-changed", "an accepted return changed", "the accepted return 1 of ticket 01 changed", d("review"),
         lambda env: put(env, "../repo/.mifal/tasks/1.md", "rewritten\n")),
)


CLOSING = (
    Case("retro-ticket", "a retro over the lead's session alone", "names no source for ticket 02",
         lambda env: ["done", "retro", "--smooth", "my session, tasks/1.md and ticket 03's log", "--met", "sum: x"]),
)


def ticket_stages(builder, *cases):
    """Three tickets: one after another with `implement`, side by side with `implement-spec`."""
    briefing, returning, merging, after, closing = cases or ((),) * 5
    bodies = ("implement", "implement-spec", "tdd") if builder == "implement-spec" else ("implement", "tdd")
    go = lambda *acts: Stage("implement", (), tickets(builder, *acts))
    merge = lambda n: lambda crew: crew.merge(n)
    if builder == "implement":
        rounds = [Stage("implement", (), tickets(builder, returned(1), ["accept", "1"]), returning)]
        for n in (2, 3):
            rounds += [go(merge(n - 1), brief(n, "--ticket", f"0{n}")), go(built(n, n), returned(n), ["accept", str(n)])]
    else:
        rounds = [go(returned(1), ["accept", "1"])]
        rounds[:0] = [go(brief(n, "--ticket", f"0{n}")) for n in (2, 3)]
        rounds += [go(built(n, n), returned(n), ["accept", str(n)]) for n in (2, 3)]
    last = [merge(3)] if builder == "implement" else [merge(n) for n in (1, 2, 3)]
    return (Stage("implement", bodies, lambda env: brief(1, "--ticket", "01"), briefing),
            go(built(1, 1), ["show"]), *rounds, go(*last, ["show"]),
            Stage("implement", (), tickets(builder, lambda crew: crew.integration_run(crew.record.parent / "check.json"),
                                           ["done", "implement", "--check", ".mifal/check.json"]), merging),
            Stage("review", ("code-review",), tickets(builder, lambda crew: [
                "done", "review", "--findings", str(crew.whole_review())]), after),
            Stage("retro", ("retro", "writing-for-agents"), None, closing))


def to_implement(env):
    return ["done", "implement", *env.implemented()]


SINGLE = (
    Stage("grilling", (), settled("- use plus | source: the request | cost: none | reversible: yes"), GRILLING,
          ("grilling", "domain-modeling")),
    Stage("branch", (), lambda env: ["branch", "no", "--reason", "one function"], BRANCH),
    Stage("implement", ("implement", "tdd"), to_implement, IMPLEMENT),
    Stage("review", ("code-review",), lambda env: ["done", "review", "--findings", findings(env)],
          (*REVIEW, *REVIEW_CLOSE)),
    Stage("retro", ("retro", "writing-for-agents"), None, RETRO),
)

UNREAD = (
    Case("grilling-read", "an interview without its procedure", "needs the read of grilling",
         lambda env: ["done", "grilling", "--quote", "make add return the sum", "--source", str(env.repo / "request.md")]),
    Case("grilling-read", "no interview, its procedure unread", "needs the read of grilling",
         settled("- use plus | source: the request | cost: none | reversible: yes")),
)


def multi(builder, grilled=(), spec=(), listed=(), *cases):
    return (
        Stage("grilling", (), lambda env: ["done", "grilling", "--plan", str(env.plan())], grilled),
        Stage("branch", (), lambda env: ["branch", "yes", "--spec", str(env.out / "spec.md"), "--tickets",
                                         str(env.out / "tickets.md"), "--builder", builder,
                                         "--request", "none: a fixture"]),
        Stage("to-spec", ("to-spec",), lambda env: ["done", "to-spec", "--spec", spec_file(env)], spec),
        Stage("to-tickets", ("to-tickets",), planned, listed),
        *ticket_stages(builder, *cases))


PATHS = {
    "single": (lambda env: start(env), START, SINGLE),
    "tickets": (lambda env: start(env), (), multi("implement", UNREAD, SPEC, TICKETS, BRIEFING, RETURN, MERGED, AFTER, CLOSING)),
    "whole spec": (lambda env: start(env), (), multi("implement-spec")),
    "stated": (lambda env: start(env, *ONE, *said(env)), (), SINGLE[2:]),
}
