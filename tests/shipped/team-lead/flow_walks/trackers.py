"""Triage and wayfinder: closed on the issue tracker and on the human's words, never on the agent's own."""
from flow_env import READ_ENTRY
from flow_walks import Case, Stage
from flow_walks.shared import BUG, GOAL, ISSUE, d, human, put, report, start, unread, with_human

PROCEDURES = ("grilling", "domain-modeling")
NOTE = ["--note", "nothing like it yet"]


def no_tracker(env):
    (env.repo / "docs" / "agents" / "issue-tracker.md").unlink()


def settled(step):
    return lambda env: ["done", step, "--self-settled",
                        put(env, "decisions.md", "- a | source: x | cost: y | reversible: yes\n")]


def human_side(step):
    """The human's side of an interview stays the human's."""
    return (
        Case("human-side", "empty evidence", "are the human's", d(step)),
        Case("human-side", "self-settled", "are the human's", settled(step)),
        Case("human-side", "a griller's plan", "are the human's",
             lambda env: ["done", step, "--plan", str(env.plan())]),
        Case("grilling-source", "words with no source", "--quote needs --source", d(step, "--quote", "yes")),
        Case("human-source", "words nobody said", "does not contain the quote",
             with_human("done", step, words="never said")),
        Case("grilling-read", "an interview without its procedure", "needs the read of domain-modeling",
             with_human("done", step), unread("domain-modeling")),
    )


def tracked(step, *flags, says="needs --tracker"):
    return Case("tracker-needed", f"{step} on words", says, d(step, *flags))


OUTCOME = ["done", "outcome", "--tracker", ISSUE + "#c2", "--category", "bug", "--state"]
VERIFY = ["done", "verify-claim", "--claim"]
RECOMMEND = ["done", "recommend", "--tracker", ISSUE, "--note", "a bug, ready-for-agent"]


def undirected(env):
    """The outcome of an issue nobody gave direction on."""
    for argv in (["back", "recommend", "--reason", "nobody was there"],
                 [*RECOMMEND[:-1], "a bug", "--away", "asleep", "--state", "needs-triage"],
                 [*VERIFY, "failed", "--source", "calc.py:9"], ["done", "grill", "--no-grill", "nobody to ask"]):
        result = env.flow(*argv)
        assert result.returncode == 0, result.stderr


TRIAGE = (
    Stage("scope", ("triage",), d("scope", "--tracker", ISSUE), (
        tracked("scope", "--note", "x"),
        Case("tracker-there", "the printed placeholder", "is no web address", d("scope", "--tracker", "ISSUE")),
        Case("tracker-itself", "the tracker file for the issue", "name the issue on it",
             d("scope", "--tracker", "docs/agents/issue-tracker.md")),
    )),
    Stage("context", (), d("context", "--tracker", ISSUE, *NOTE), (
        Case("tracker-note", "an issue and nothing said", "needs --note", d("context", "--tracker", ISSUE)),
        Case("tracker-note", "the printed placeholder", "needs --note",
             d("context", "--tracker", ISSUE, "--note", "WHAT")),
        Case("tracker-state", "a state before the outcome", "at outcome",
             d("context", "--tracker", ISSUE, *NOTE, "--state", "wontfix")),
        Case("tracker-quote", "words where none are owed", "are not evidence of step context",
             with_human("done", "context", "--tracker", ISSUE, *NOTE)),
    )),
    Stage("recommend", (), with_human(*RECOMMEND), (
        Case("words-needed", "a recommendation nobody answered", "needs the human's own words", d(*RECOMMEND[1:])),
        Case("words-source", "direction nobody gave", "does not hold the words",
             with_human(*RECOMMEND, words="never said")),
        Case("tracker-away-state", "nobody there, and ready for an agent", "stays needs-triage",
             d(*RECOMMEND[1:], "--away", "asleep", "--state", "ready-for-agent")),
        Case("tracker-away", "nobody there, for the printed reason", "stands alone for the human's words",
             d(*RECOMMEND[1:], "--away", "WHY", "--state", "needs-triage")),
        Case("tracker-used", "the words of the step before", "already closed step context",
             with_human("done", "recommend", "--tracker", ISSUE, *NOTE)),
    )),
    Stage("verify-claim", (), lambda env: [*VERIFY, "confirmed", "--run", env.run("bug", *BUG)], (
        Case("claim-verdict", "empty evidence", "--claim is one of", d("verify-claim")),
        Case("claim-verdict", "the printed verdict", "--claim is one of", lambda env: [*VERIFY, "VERDICT"]),
        Case("claim-shown", "confirmed on the agent's word", "needs a --run or a --source",
             lambda env: [*VERIFY, "confirmed", "--note", "it is so"]),
        Case("claim-missing", "too little, and not what", "what is missing", lambda env: [*VERIFY, "insufficient"]),
        Case("source-there", "a source in words", "is no web address and no file",
             lambda env: [*VERIFY, "failed", "--source", "the code"]),
    )),
    Stage("grill", (), d("grill", "--no-grill", "the steps say it all"), (
        *human_side("grill"),
        Case("no-grill-why", "the printed reason", "needs your reason", d("grill", "--no-grill", "WHY")),
    ), PROCEDURES),
    Stage("outcome", (), lambda env: [*OUTCOME, "ready-for-agent"], (
        Case("tracker-state", "the printed state", "--state is one of", lambda env: [*OUTCOME, "STATE"]),
        Case("tracker-category", "an outcome with no category", "--category is bug or enhancement",
             lambda env: [*OUTCOME[:4], "--state", "ready-for-agent"]),
        Case("tracker-undirected", "ready with no direction", "so it stays needs-triage",
             lambda env: [*OUTCOME, "ready-for-agent"], undirected),
        Case("words-needed", "a request closed with no words", "needs the human's own words",
             lambda env: [*OUTCOME, "wontfix"]),
        Case("words-source", "a request closed on words nobody said", "does not hold the words",
             lambda env: [*OUTCOME, "wontfix", *human(env, "never said")]),
        Case("tracker", "the tracker file gone since the start", "publishes to the issue tracker",
             lambda env: [*OUTCOME, "ready-for-agent"], no_tracker),
    )),
    report(),
)


def triage(env):
    return ["start", "triage", *GOAL, *READ_ENTRY]


START = (
    Case("tracker-file", "no tracker file", "does not say which one", triage, no_tracker),
    Case("route-mode", "a triage with a mode", "only a wayfinder route has one",
         lambda env: [*triage(env), "--mode", "chart"]),
    Case("route", "a route Ask Matt has not", "the route is one of",
         lambda env: ["start", "ship", *GOAL, *READ_ENTRY]),
)
WAYFINDER_START = (
    Case("tracker-file", "no tracker file", "does not say which one", start("wayfinder", "--mode", "chart"),
         no_tracker),
    Case("route-mode", "a wayfinder with no mode", "--mode is chart or work", start("wayfinder")),
)
CHART = (
    Stage("scope", ("wayfinder",), d("scope", "--tracker", "docs/agents/issue-tracker.md")),
    Stage("destination", (), with_human("done", "destination", words="take the plus operator"), (
        *human_side("destination"),
        Case("human-side", "a reason in place of the human", "are the human's",
             d("destination", "--no-grill", "it is clear"))), PROCEDURES),
    Stage("frontier", (), with_human("done", "frontier", words="yes, close it"), human_side("frontier")[:2]),
    Stage("map", (), d("map", "--tracker", ISSUE), (tracked("map"),)),
    Stage("tickets", (), d("tickets", "--tracker", "#8", "--tracker", "#9"), (tracked("tickets"),)),
    Stage("research", ("research",), d("research", "--tracker", ISSUE, "--note", "no research tickets"),
          (tracked("research"),)),
    report(),
)
RESOLVE = ["done", "resolve", "--tracker", "#8", "--note", "plus", "--type"]
WORK = (
    Stage("scope", ("wayfinder",), d("scope", "--tracker", ISSUE)),
    Stage("claim", (), d("claim", "--tracker", "#8"), (tracked("claim"),)),
    Stage("resolve", (), lambda env: [*RESOLVE, "grilling", *human(env)], (
        Case("tracker-type", "the printed type", "--type is one of", lambda env: [*RESOLVE, "TYPE"]),
        Case("tracker-read", "a research ticket with research unread", "needs the read of research",
             lambda env: [*RESOLVE, "research"]),
        Case("words-needed", "a grilling ticket with no words", "needs the human's own words",
             lambda env: [*RESOLVE, "grilling"]),
        Case("wrong-evidence", "self-settled", "takes tracker evidence", settled("resolve")),
        Case("grilling-read", "a grilling ticket with grilling unread", "needs the read of grilling",
             lambda env: [*RESOLVE, "grilling", *human(env)], unread("grilling")),
    ), PROCEDURES),
    Stage("record", (), d("record", "--tracker", "#8", "--tracker", ISSUE, "--note", "closed, and on the map"), (
        tracked("record"),
        Case("tracker", "the tracker file gone since the start", "publishes to the issue tracker",
             d("record", "--tracker", "#8", "--tracker", ISSUE, "--note", "closed, and on the map"), no_tracker),
    )),
    report(),
)
PATHS = {
    "triage": (triage, START, TRIAGE),
    "chart": (start("wayfinder", "--mode", "chart"), WAYFINDER_START, CHART),
    "work": (start("wayfinder", "--mode", "work"), (), WORK),
}
