"""Steps closed on the issue tracker: where the thing is, and what it says. Flow cannot see most trackers, so the
record and the report say who said it."""
from __future__ import annotations

import re

import flow_record as records
import flow_words
from flow_kinds import file, grilling

NAME = "tracker"
FLAGS = ("tracker", "note", "state", "category", "type", "quote", "source", "away")
STATES = ("ready-for-agent", "ready-for-human", "needs-info", "needs-triage", "wontfix")
CATEGORIES = ("bug", "enhancement")
TYPES = ("research", "prototype", "grilling", "task")
# The tickets the wayfinder skill resolves with the human in the session.
HUMAN_TYPES = ("prototype", "grilling")
ASKS = {
    ("triage", "scope"): ("the issue to triage", False),
    ("triage", "context"): ("the issue, and what its thread, the code and earlier rejections say", True),
    ("triage", "recommend"): ("your category and state recommendation, told to the human, and their direction", True),
    ("triage", "outcome"): ("the comment or brief you posted, and the state it now has", False),
    ("wayfinder", "map"): ("the map issue", False),
    ("wayfinder", "tickets"): ("each ticket made, one --tracker each", False),
    ("wayfinder", "research"): ("the research tickets, and what came back or that there are none", True),
    ("wayfinder", "claim"): ("the ticket, now assigned", False),
    ("wayfinder", "resolve"): ("the ticket, and its answer", True),
    ("wayfinder", "record"): ("the closed ticket and the map, and what was added", True),
}


def add_arguments(parser):
    parser.add_argument("--tracker", action="append", help="triage, wayfinder: the issue as a web address, #N or a "
                                                           "file that exists; again for each one")
    parser.add_argument("--note", help="triage, wayfinder: what it says, in one line")
    parser.add_argument("--state", help="triage outcome: " + ", ".join(STATES))
    parser.add_argument("--category", help="triage outcome: " + " or ".join(CATEGORIES))
    parser.add_argument("--type", help="wayfinder resolve: the ticket's type, " + ", ".join(TYPES))


def asks(record):
    step = record.current()[0]
    if step == "scope" and record.route() == "wayfinder":
        return ("the map issue" if record.value("Mode") == "work"
                else f"what the effort came from, or {records.TRACKER_FILE} when nothing is on the tracker yet"), False
    return ASKS.get((record.route(), step), ("where it is on the tracker", True))


def flags(record):
    """The flags this step takes, as they are typed."""
    step = record.current()[0]
    return "--tracker ISSUE" + ' --note "WHAT"' * asks(record)[1] + " --state STATE --category CATEGORY" * (step == "outcome") \
        + " --type TYPE" * (step == "resolve") + ' --quote "WORDS" --source WHERE' * (step == "recommend")


def waiting(record):
    """Why nobody gave this triage its direction, or None: the issue then stays needs-triage."""
    return record.evidence().get("recommend", {}).get("away")


def hint(ctx, record):
    step = record.current()[0]
    owed = asks(record)[0]
    if step == "recommend":
        owed += (". The request itself may hold it. With nobody to ask, in place of the words: --away \"WHY\" --state "
                 "needs-triage")
    if step == "outcome" and waiting(record):
        return "the issue, left at needs-triage: nobody gave direction. ISSUE is a web address, #N or a file", \
            "--tracker ISSUE --state needs-triage --category CATEGORY"
    if step == "outcome":
        owed += (f" (--state {', '.join(STATES)}; wontfix also needs the human's --quote \"WORDS\" --source "
                 f"WHERE; --category {' or '.join(CATEGORIES)}). A rejected enhancement is first written to .out-of-scope/ "
                 "and linked from the comment")
    if step == "resolve":
        owed += (f" (--type {', '.join(TYPES)}; {' and '.join(HUMAN_TYPES)} also need the human's --quote \"WORDS\" "
                 "--source WHERE)")
    return owed + ". ISSUE is a web address, #N or a file", flags(record)


def pointer(ctx, value):
    """The issue as recorded, or None when `value` names none."""
    value = value.strip()
    if re.fullmatch(r"[\w./-]*[#!]\d+|[A-Z][A-Z0-9]*-\d+", value):
        return value
    return file.exists(ctx, value)


def collect(ctx, record, args, rules):
    step = record.current()[0]
    fix = ctx.command(f"done {step} {flags(record)}")
    note = (args.note or "").strip()
    rules.check("tracker-needed", bool(args.tracker), f"step {step} needs --tracker: {asks(record)[0]}", fix)
    rules.check("tracker-note", records.filled(note) and "\n" not in note if args.note is not None
                else not asks(record)[1], f"step {step} needs --note, one line: {asks(record)[0]}", fix)
    away = args.away if step == "recommend" else None
    held = ctx.command(f"done {step} --tracker ISSUE --note \"WHAT\" --away \"WHY\" --state needs-triage")
    rules.check("tracker-away", args.away is None or step == "recommend" and records.filled(away) and "\n" not in away
                and args.quote is args.source is None, "--away stands alone for the human's words at recommend, and "
                "says why nobody could give them", held)
    rules.check("tracker-away-state", away is None or args.state == "needs-triage",
                "with nobody to give direction the issue stays needs-triage", held)
    rules.check("tracker-state", args.state in STATES if step == "outcome" else away is not None or args.state is None,
                f"--state is one of {', '.join(STATES)}, at outcome", fix)
    rules.check("tracker-undirected", step != "outcome" or not waiting(record) or args.state == "needs-triage",
                f"nobody gave this issue its direction ({waiting(record)}), so it stays needs-triage",
                ctx.command("done outcome --tracker ISSUE --state needs-triage --category CATEGORY")
                + "; or, once the human directs: " + ctx.command("back recommend --reason \"WHY\""))
    rules.check("tracker-category", args.category in CATEGORIES if step == "outcome" else args.category is None,
                f"--category is {' or '.join(CATEGORIES)}, at outcome", fix)
    rules.check("tracker-type", args.type in TYPES if step == "resolve" else args.type is None,
                f"--type is one of {', '.join(TYPES)}, at resolve", fix)
    rules.stop()
    found = []
    for value in args.tracker:
        at = pointer(ctx, value)
        rules.check("tracker-there", at, f"--tracker '{value[:60]}' is no web address, no #N and no file here", fix)
        rules.check("tracker-itself", at != str(ctx.tracker()) or step == "scope" and record.value("Mode") == "chart",
                    f"{records.TRACKER_FILE} says which tracker is used; name the issue on it", fix)
        found.append(at)
    rules.stop()
    if args.type in ("research", "prototype"):
        rules.check("tracker-read", args.type in record.read_names(), f"a {args.type} ticket needs the read of "
                    f"{args.type}", ctx.command(f"load {args.type}"))
    elif args.type == "grilling":
        grilling.owe_reads(ctx, record, rules)
    asked = "the direction on your recommendation" if step == "recommend" and away is None else \
        "closing someone's request" if args.state == "wontfix" else \
        f"a {args.type} ticket" if args.type in HUMAN_TYPES else None
    rules.check("tracker-quote", asked or args.quote is args.source is None,
                f"--quote and --source are not evidence of step {step} here", fix)
    words = flow_words.heard(ctx, record, args.quote, args.source, rules,
                             fix.replace("STATE", "wontfix").replace("TYPE", args.type or "")
                             + ' --quote "WORDS" --source WHERE' * (step != "recommend"), asked) if asked else None
    said = " | ".join(filter(None, [", ".join(records.tilde(p) for p in found), args.state or args.type, args.category,
                                    note]))
    served = file.used(record).get(said)
    rules.check("tracker-used", served is None, f"the same words already closed step {served}, so they do not show "
                f"what step {step} did", f"say what is there now: {ctx.command(f'done {step} {flags(record)}')}"
                + ' --note "WHAT"' * (not asks(record)[1]))
    rules.stop()
    return {"kind": NAME, "files": [], "proof": said, "words": words, "type": args.type, "away": away, "covers": said,
            "notes": [f"{step}: nobody gave direction, because {away.strip()}; the issue stays needs-triage"]
            if away else []}


def verify(ctx, record, entry, rules):
    rules.check("tracker-shape", bool(entry["proof"]), f"the {entry['step']} evidence lost its issue",
                "restore the record")
    flow_words.verify(ctx, entry["words"], rules)
