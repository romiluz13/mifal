"""Debug and review: code is judged, so the place and content rules of the build route hold here too."""
import shutil
import sys

from flow_env import READ_ENTRY, sha
from flow_walks import Case, Stage
from flow_walks.shared import BUG, GOAL, PASS, d, findings, human, put, report, source, start, unread

RIGHT = ["--cause", "1"]
TEST = [sys.executable, "-B", "test_add.py"]

# ------------------------------------------------------------ debug


def guesses(env):
    return put(env, "guesses.md", "1. add returns a constant\n2. another calc is imported\n3. swapped arguments\n")


def hypothesis(*flags, small=lambda env: ".mifal/bug.json"):
    return lambda env: ["done", "hypothesis", "--file", guesses(env), "--minimised", small(env), *flags]


def fixed(env, *leave_out):
    env.write("test_add.py", "from calc import add\nassert add(2, 3) == 5\n")
    red = env.run("red", *TEST)
    env.fix_code()
    green = env.run("green", *TEST)
    env.commit("fix")
    flags = {"--loop": env.run("loop", *BUG), "--red": red, "--green": green,
             "--check": env.run("check", *PASS), "--cause": "1"}
    return [word for flag, value in flags.items() if flag not in leave_out for word in (flag, value)]


def diagnose(build):
    return lambda env: ["done", "diagnose", *build(env)]


def probed(env):
    env.write("probe.py", "print('[DEBUG-a4f2] here')\n")
    return fixed(env)


def not_the_bug(env):
    flags = fixed(env)
    flags[1] = env.run("other", *PASS)
    return flags


def still_there(env):
    loop = env.run("still", *BUG)
    return ["--loop", loop, *fixed(env, "--loop")]


def unchanged(env):
    """The bug's command passes on the very content it failed on: only a file Git ignores differs."""
    (env.repo / ".git" / "info" / "exclude").write_text("calc/\n")
    env.write("calc/__init__.py", "def add(a, b):\n    return a + b\n")
    loop = env.run("same", *BUG)
    shutil.rmtree(env.repo / "calc")
    return ["--loop", loop, *fixed(env, "--loop")]


DEBUG = (
    Stage("reproduce", ("diagnosing-bugs",), lambda env: ["done", "reproduce", "--red", env.run("bug", *BUG)], (
        Case("reproduce-red", "empty evidence", "reproduce needs --red", d("reproduce")),
        Case("red-fails", "a run that passes", "it must fail on this bug",
             lambda env: ["done", "reproduce", "--red", env.run("ok", *PASS)]),
        Case("run-fresh", "a run older than the step", "ran before the reproduce step opened",
             lambda env: ["done", "reproduce", "--red", env.run("bug", *BUG)],
             lambda env: env.log_opened("reproduce", "2999-01-01T00:00:00.000000Z")),
        Case("wrong-evidence", "words", "takes reproduce evidence", d("reproduce", "--quote", "I saw it")),
    )),
    Stage("hypothesis", (), hypothesis("--hard-to-reverse", "no"), (
        Case("hypothesis-file", "no hypotheses", "needs --file", d("hypothesis", "--hard-to-reverse", "no")),
        Case("hypothesis-asked", "the question left out", "is the fix you expect hard to reverse", hypothesis()),
        Case("hypothesis-asked", "the printed answer", "is the fix you expect hard to reverse",
             hypothesis("--hard-to-reverse", "YES-OR-NO")),
        Case("hypothesis-hard", "yes, on the agent's own word", "decided by a griller or the human",
             hypothesis("--hard-to-reverse", "yes")),
        Case("wrong-evidence", "yes, self-settled", "--self-settled is grilling evidence",
             hypothesis("--hard-to-reverse", "yes", "--self-settled", "x.md")),
        Case("human-source", "yes, on words nobody said", "does not contain the quote",
             lambda env: [*hypothesis("--hard-to-reverse", "yes")(env), *human(env, "never said")]),
        Case("grilling-read", "yes, on the human's words, with grilling unread", "needs the read of grilling",
             lambda env: [*hypothesis("--hard-to-reverse", "yes")(env), *human(env)], unread("grilling")),
        Case("hypothesis-easy", "no, with words", "settle a fix that is hard to reverse",
             lambda env: [*hypothesis("--hard-to-reverse", "no")(env), *human(env)]),
        Case("hypothesis-minimised", "no minimal case", "needs --minimised",
             lambda env: ["done", "hypothesis", "--file", guesses(env), "--hard-to-reverse", "no"]),
        Case("minimised-fails", "a minimal case that passes", "it must still fail",
             hypothesis("--hard-to-reverse", "no", small=lambda env: env.run("small", *PASS))),
        Case("hypothesis-ranked", "one guess", "it takes 3 to 5",
             lambda env: ["done", "hypothesis", "--file", put(env, "one.md", "1. it is the constant\n"), "--minimised",
                          ".mifal/bug.json", "--hard-to-reverse", "no"]),
        Case("run-shape", "the log lost the failing run", "reproduce evidence lost its run", d("hypothesis"),
             lambda env: env.log_edit("reproduce", files=[], runs=[])),
    ), ("grilling",)),
    Stage("diagnose", (), diagnose(fixed), (
        Case("tdd-read", "tdd not read", "a regression test needs the read of tdd", diagnose(fixed)),
        Case("diagnose-test", "no regression test and no reason", "or --no-seam with your reason",
             diagnose(lambda env: fixed(env, "--red", "--green"))),
        Case("diagnose-test", "the printed reason", "or --no-seam with your reason",
             diagnose(lambda env: [*fixed(env, "--red", "--green"), "--no-seam", "WHY"])),
        Case("diagnose-check", "no repository check", "needs --check", diagnose(lambda env: fixed(env, "--check"))),
        Case("loop-same", "the bug's command not run again", "no run shows the command that reproduced",
             diagnose(lambda env: fixed(env, "--loop"))),
        Case("loop-same", "another command as the loop", "no run shows the command that reproduced",
             diagnose(not_the_bug)),
        Case("loop-passes", "the bug still there", "the bug is still there", diagnose(still_there)),
        Case("loop-other-content", "a loop on the content the bug was seen on", "so no change made it pass",
             diagnose(unchanged)),
        Case("only-why", "the printed reason", "--diagnosis-only needs your reason",
             d("diagnose", "--diagnosis-only", "WHY", *RIGHT)),
        Case("diagnose-cause", "a fix with no cause named", "names what turned out right",
             diagnose(lambda env: fixed(env, "--cause"))),
        Case("diagnose-cause", "the printed number", "names what turned out right",
             d("diagnose", "--diagnosis-only", "x", "--cause", "NUMBER")),
        Case("diagnose-cause", "a cause nobody ranked", "names what turned out right",
             d("diagnose", "--diagnosis-only", "x", "--cause", "4")),
        Case("only-alone", "nothing fixed, with a fix", "cannot go with evidence of a fix",
             diagnose(lambda env: [*fixed(env), "--diagnosis-only", "x"])),
        Case("only-unchanged", "nothing fixed, with a changed file", "this is more than a diagnosis",
             d("diagnose", "--diagnosis-only", "x", *RIGHT), lambda env: env.fix_code()),
        Case("only-unchanged", "nothing fixed, with a committed fix", "this is more than a diagnosis",
             d("diagnose", "--diagnosis-only", "x", *RIGHT), lambda env: fixed(env)),
    )),
)


def regression(env, *leave_out):
    flags = {"--loop": env.run("loop2", *BUG), "--green": env.run("green2", *TEST)}
    return [word for flag, value in flags.items() if flag not in leave_out for word in (flag, value)]


def commit_after(env):
    env.write("LESSONS.md", "x\n")
    env.commit("lesson")


AFTER = (
    Stage("review", ("code-review",), lambda env: ["done", "review", "--findings", findings(env)], (
        Case("review-findings", "empty evidence", "needs findings first", d("review")),
        Case("findings-clean", "uncommitted work", "did not see the uncommitted",
             lambda env: ["done", "review", "--findings", findings(env)], lambda env: env.write("new.py", "x = 1\n")),
        Case("route-code", "the fix taken out by another route", "while nobody reviewed calc.py",
             lambda env: ["route", "research", "--reason", "only a question"]),
        Case("file-changed", "the loop's run record changed", "diagnose evidence changed", d("review"),
             lambda env: (env.repo / ".mifal" / "loop.json").write_text("{}")),
    )),
    Stage("regression", (), lambda env: ["done", "regression", *regression(env)], (
        Case("regression-runs", "empty evidence", "regression needs", d("regression")),
        Case("regression-runs", "only the bug's command", "regression needs",
             lambda env: ["done", "regression", *regression(env, "--green")]),
        Case("run-used", "the runs diagnose closed on", "already served another step",
             d("regression", "--loop", ".mifal/loop.json", "--green", ".mifal/green.json")),
        Case("regression-same", "other commands", "is another command than", lambda env:
             ["done", "regression", "--loop", env.run("a", *PASS), "--green", env.run("b", *PASS)]),
        Case("delivered-reviewed", "a commit after the review", "the review is not finished",
             lambda env: ["done", "regression", *regression(env)], commit_after),
    )),
    Stage("retro", ("retro", "writing-for-agents"), None, (
        Case("delivered-reviewed", "a commit after regression", "the review is not finished",
             d("retro", "--smooth", "x", "--met", "sum: x"), commit_after),
        Case("run-reused", "one run in two steps", "serves both", d("retro"),
             lambda env: env.log_edit("regression", runs=[sha(env.repo / ".mifal" / "loop.json")] * 2)),
    )),
)

# The regression test needs tdd, which the table names only beside a fix, so the walker does not ask for it.
READ_TDD = Stage("diagnose", (), lambda env: ["load", "tdd", "--have"])

# ------------------------------------------------------------ review


def feature(env):
    """A commit to review, on top of `base`."""
    if not env.git("branch", "--list", "base"):
        env.git("branch", "base")
        env.fix_code()
        env.commit("a feature")


def review(env, *flags):
    feature(env)
    return ["start", "review", *GOAL, *(flags or ("--base", "base")), *READ_ENTRY]


def new_file(env):
    env.write("new.py", "x = 1\n")
    return []


REVIEW_START = (
    Case("route-base", "a review of nothing named", "with --base", lambda env: review(env)[:-4] + READ_ENTRY),
    Case("base-commit", "a base that is no commit", "is no commit", lambda env: review(env, "--base", "nowhere")),
    Case("base-differs", "a base that is the same content", "nothing to review",
         lambda env: review(env, "--base", "HEAD")),
    Case("base-differs", "new files a stash copy leaves out", "a copy made with git stash leaves such files out",
         lambda env: [*review(env, "--base", "HEAD"), *new_file(env)]),
    Case("single-build", "a small build's flag", "are a build's",
         lambda env: [*review(env), "--single", "one line"]),
)
UPHELD = "- F1 | calc.py:2 | a string | it joins"
REVIEW = (
    source("inspect", "calc.py:1"),
    Stage("review", ("code-review",), lambda env: ["done", "review", "--findings", findings(env)], (
        Case("review-findings", "empty evidence", "needs findings first", d("review")),
        Case("findings-commit", "findings on another snapshot", "and the tree is at",
             lambda env: ["done", "review", "--findings", findings(env, reviewed="0" * 40)]),
        Case("review-ruled", "an unruled finding", "F1 has no ruling",
             lambda env: ["done", "review", "--findings", findings(env, UPHELD)]),
    )),
    Stage("substantiate", (), d("substantiate", "--source", "calc.py:2"), (
        Case("delivered-reviewed", "a commit after the review", "the review is not finished",
             d("substantiate", "--source", "calc.py:2"), commit_after),
    )),
    source("verify", "test_calc.py:1"),
    report(Case("delivered-loose", "an uncommitted file", "nobody looked at the uncommitted",
                d("report", "--met", "sum: x"), lambda env: env.write("new.py", "x = 1\n"))),
)
PATHS = {
    "debug": (start("debug"), (), (*DEBUG[:2], DEBUG[2]._replace(good=None), READ_TDD, DEBUG[2]._replace(cases=(
                                       Case("diagnose-probes", "a tagged probe left in", "still hold a [DEBUG-",
                                            diagnose(probed)),)),
                                   *AFTER)),
    "review": (review, REVIEW_START, REVIEW),
}
