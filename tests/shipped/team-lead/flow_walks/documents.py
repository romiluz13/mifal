"""Research and plan: a document is written, reviewed by its digest and never merged. The research walk also holds the
rules of a file step, of a document's review, and of cut, back and route."""
from flow_walks import Case, Stage
from flow_walks.shared import (BUG, PASS, SAID, d, digest_of, findings, human, met, put, report, source, start,
                               unread, with_human)

DOC = "docs/found.md"


def older_run(env):
    run = env.run("older", *PASS)
    env.commit("later")
    return ["done", "investigate", "--run", run]


def early_run(env):
    run = env.run("early", *PASS)
    env.log_opened("investigate", "2999-01-01T00:00:00.000000Z")
    return ["done", "investigate", "--run", run]


def run_before_back(env):
    run = env.run("seen", *PASS)
    for words in (["load", "research", "--have"], ["done", "investigate", "--run", run],
                  ["back", "investigate", "--reason", "again"]):
        result = env.flow(*words)
        assert result.returncode == 0, result.stderr


FILE = (
    Case("file-one", "empty evidence", "exactly one of --file", d("investigate")),
    Case("file-one", "two at once", "exactly one of --file", d("investigate", "--source", "calc.py:1", "--file", "x")),
    Case("file-there", "an empty file", "is not a non-empty file",
         lambda env: ["done", "investigate", "--file", put(env, "empty.md", "\n")]),
    Case("source-there", "a source in words", "is no web address and no file here",
         d("investigate", "--source", "I read the docs")),
    Case("source-there", "the printed placeholder", "is no web address", d("investigate", "--source", "WHERE")),
    Case("file-used", "the source that closed the step before", "already closed step source",
         d("investigate", "--source", "calc.py:1")),
    Case("run-fresh", "a run older than the step", "ran before the step opened", early_run),
    Case("run-current", "a run on an older commit", "ran on an older commit", older_run),
    Case("run-readable", "no run record", "not a complete run record",
         lambda env: ["done", "investigate", "--run", put(env, "none.json", "{}")]),
    Case("wrong-evidence", "evidence of another step", "takes file evidence", d("investigate", "--tracker", "#1")),
    Case("words-needed", "a cut with no words", "needs the human's own words", lambda env: ["cut", "investigate"]),
    Case("words-needed", "a cut with no source", "needs the human's own words",
         lambda env: ["cut", "investigate", "--quote", "skip it"]),
    Case("words-printed", "the printed placeholders", "stand for what was said",
         lambda env: ["cut", "investigate", "--quote", "WORDS", "--source", "WHERE"]),
    Case("words-source", "words the source does not hold", "does not hold the words",
         with_human("cut", "investigate", words="never said")),
    Case("words-record", "the record cites itself", "names the record itself",
         lambda env: ["cut", "investigate", "--quote", "Flow record", "--source", str(env.record)]),
    Case("cut-fixed", "a cut of the report", "report cannot be cut", with_human("cut", "report")),
    Case("cut-known", "a cut of no step", "has no step 'retro'", with_human("cut", "retro")),
    Case("cut-closed", "a cut of a closed step", "source is already closed", with_human("cut", "source")),
    Case("cut-twice", "a second cut", "review is already cut", with_human("cut", "review"),
         lambda env: env.flow("cut", "review", *human(env))),
    Case("back-reason", "back without a reason", "back needs --reason", lambda env: ["back", "source"]),
    Case("back-reason", "back for the printed reason", "back needs --reason",
         lambda env: ["back", "source", "--reason", "WHY"]),
    Case("back-known", "back to no step", "has no step 'retro'", lambda env: ["back", "retro", "--reason", "x"]),
    Case("back-open", "back to an open step", "is not closed", lambda env: ["back", "review", "--reason", "x"]),
    Case("back-scope", "back to the goal", "which a record keeps", lambda env: ["back", "scope", "--reason", "x"]),
    Case("route-reason", "a route with no reason", "route needs --reason", lambda env: ["route", "plan"]),
    Case("route-same", "the same route", "already research", lambda env: ["route", "research", "--reason", "x"]),
    Case("file-used", "history of another route", "already closed step source",
         lambda env: ["done", "inspect", "--source", "calc.py:1"],
         lambda env: env.flow("route", "plan", "--reason", "x")),
    Case("run-used", "a run given again after back", "already served another step",
         lambda env: ["done", "investigate", "--run", ".mifal/seen.json"], run_before_back),
)

DOCUMENT = (
    Case("file-one", "a document as a source", "needs its document", d("synthesize", "--source", "calc.py:3")),
    Case("file-changed", "flow's copy of the notes changed", "investigate evidence changed",
         lambda env: ["done", "synthesize"],
         lambda env: next((env.repo / ".mifal").glob("investigate-1*")).write_text("other")),
)


def look(env, *lines, reviewed=None, name="findings.md"):
    return findings(env, *lines, reviewed=reviewed or digest_of(env, DOC), name=name)


def ruled(env):
    """A finding, upheld and fixed in the document, that nobody looked at again."""
    env.flow("findings", look(env, "- F1 | found.md:1 | a reader | is misled"))
    env.write(DOC, "add returns the sum of two numbers\n")
    result = env.flow("rule", "F1", "upheld", "seen", "--fix", DOC)
    assert result.returncode == 0, result.stderr


def undone(env):
    ruled(env)
    env.write(DOC, "add returns the sum\n")


def edited(env):
    ruled(env)
    env.write(DOC, "and more\n")


REVIEW = (
    Case("review-findings", "empty evidence", "needs findings first", d("review")),
    Case("findings-document", "findings on another content", "the document is sha256:",
         lambda env: ["done", "review", "--findings", look(env, reviewed="0" * 64)]),
    Case("document-there", "a document that is gone", "there is no document to review",
         lambda env: ["done", "review", "--findings", findings(env, reviewed="0" * 64)],
         lambda env: (env.repo / DOC).unlink()),
    Case("review-check-none", "a check of a document", "a document has no --check",
         lambda env: ["done", "review", "--findings", look(env), "--check", "x.json"]),
    Case("review-ruled", "an unruled finding", "F1 has no ruling",
         lambda env: ["done", "review", "--findings", look(env, "- F1 | a | b | c")]),
    Case("fix-document", "a fix that is another file", "is not the document under review",
         lambda env: ["rule", "F1", "upheld", "x", "--fix", "calc.py"],
         lambda env: env.flow("findings", look(env, "- F1 | a | b | c"))),
    Case("fix-changed", "a fix that changed nothing", "reads the same as when",
         lambda env: ["rule", "F1", "upheld", "x", "--fix", DOC],
         lambda env: env.flow("findings", look(env, "- F1 | a | b | c"))),
    Case("review-current", "a fix nobody looked at", "nobody looked at the document since", d("review"), ruled),
    Case("review-why", "the printed reason", "--no-rereview needs your reason",
         d("review", "--no-rereview", "WHY"), ruled),
    Case("review-unnamed", "an edit after the ruled fix", "changed after the last ruled fix",
         d("review", "--no-rereview", "small"), edited),
    Case("review-fix-held", "a fix that was undone", "its fix is undone", d("review"), undone),
)
AFTER = (
    Case("delivered-reviewed", "an edit after the review", "the review is not finished",
         d("verify", "--source", "calc.py:2"), lambda env: env.write(DOC, "changed\n")),
    Case("review-looked", "a look from before the review was taken back", "so it is history", d("review"),
         lambda env: env.flow("back", "review", "--reason", "again")),
)


def older_document(env):
    """A passing run, then a second look at the document as it was changed."""
    argv = met(env, PASS)
    env.write(DOC, "add returns the sum of two\n")
    for words in (["findings", look(env, name="again.md")], ["done", "review"],
                  ["done", "verify", "--source", "calc.py:2"]):
        result = env.flow(*words)
        assert result.returncode == 0, result.stderr
    return argv


def elsewhere(env):
    """A passing run in another checkout, which holds another copy of the document or none."""
    there = env.tmp / "there"
    env.git("worktree", "add", "-q", "--detach", str(there))
    return ["done", "report", "--met", f"sum: {env.run('claim', *PASS, repo=there)}"]


CLOSE = report(
    Case("met-checkout", "a run beside another copy", "did not run in the checkout that holds the document", elsewhere),
    Case("met-passed", "a failing run for a claim", "did not pass", lambda env: met(env, BUG)),
    Case("met-fresh", "a run from before the record", "ran before this record began",
         lambda env: met(env, PASS, early=True)),
    Case("met-document", "a run on an older document", "the document changed after", older_document),
    Case("met-missing", "a run record that is not there", "there is no run record",
         d("report", "--met", "sum: none.json")),
    Case("pr-read", "a pull request with pr unread", "needs the read of pr",
         d("report", "--met", "sum: x", "--pr", "https://example.invalid/pull/1")),
    Case("delivered-reviewed", "an edit just before the report", "the review is not finished",
         d("report", "--met", "sum: x"), lambda env: env.write(DOC, "changed\n")),
)


def write(step):
    def good(env):
        env.write(DOC, "add returns the sum\n")
        return ["done", step, "--file", DOC]
    return good


RESEARCH = (
    source("source", "calc.py:1"),
    Stage("investigate", ("research",), lambda env: ["done", "investigate", "--file", put(env, "notes.md", "x\n")],
          FILE),
    Stage("synthesize", (), write("synthesize"), DOCUMENT),
    Stage("review", (), lambda env: ["done", "review", "--findings", look(env)], REVIEW),
    Stage("verify", (), d("verify", "--source", "https://example.invalid/reference"), AFTER),
    CLOSE,
)
PLAN = (
    source("inspect", "calc.py:1"),
    Stage("resolve", (), with_human("done", "resolve", words=SAID), (
        Case("grilling-one", "empty evidence", "exactly one of --plan", d("resolve")),
        Case("grilling-read", "an interview without its procedure", "needs the read of grilling",
             with_human("done", "resolve", words=SAID), unread("grilling")),
        Case("no-grill-triage", "a reason in place of the interview", "--no-grill is a triage's",
             d("resolve", "--no-grill", "it is clear")),
        Case("human-source", "a quote the source does not hold", "does not contain the quote",
             with_human("done", "resolve", words="never said")),
        Case("branch-build", "a build's branch", "only a build has this branch",
             lambda env: ["branch", "no", "--reason", "x"]),
    ), ("grilling", "domain-modeling")),
    Stage("plan", (), write("plan")),
    Stage("review", (), lambda env: ["done", "review", "--findings", look(env)]),
    source("verify", "calc.py:2"),
    report(),
)
PATHS = {"research": (start("research"), (), RESEARCH), "plan": (start("plan"), (), PLAN)}
