"""The checkboxes of a ticket: its brief carries them into the return form, and the return answers each one."""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

import flow_briefs
import flow_lowered
import flow_record as records
import flow_tickets

BOX = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+\[[ xX]\]\s+(.*\S)")
ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")
UNPROVEN = re.compile(r"([`*]*)(not done|stated)([`*]*):([`*]*)\s*(.*)", re.I)


def of_ticket(ctx, path):
    """A ticket's checkboxes, ticked or not: those under an 'Acceptance criteria' heading when there is one, else all
    of them, outside code and Comments."""
    every, headed, depth, comments, last = [], False, 0, False, None
    for row in ctx.vc.scan_markdown(ctx.vc.regular_text(Path(path)))[0]:
        line = "" if row.fenced else row.shown
        head = re.match(r"(#{1,6})\s+(.*)", line)
        if head:
            level, title = len(head[1]), head[2].strip().casefold()
            comments = title == "comments" if level == 2 else comments
            depth = 0 if level <= depth else depth
            if not comments and title.startswith("acceptance criteria"):
                depth, headed = level, True
        box = None if comments else BOX.match(line)
        if box:
            last = [box[1], bool(depth)]
            every.append(last)
        elif last and line[:1].isspace() and line.strip() and not ITEM.match(line):
            last[0] += " " + line.strip()
        else:
            last = None
    return [quoted(" ".join(text.split())) for text, inside in every if inside or not headed]


def quoted(text):
    """A criterion as flow writes it: without the text of a key, and a blank of the form that it quotes without its
    brackets, since the receipt check would refuse it for good."""
    for blank in flow_briefs.BLANK.values():
        text = text.replace(blank, blank.strip("<>"))
    return flow_lowered.redacted(text)


def line(number, text):
    return f"- C{number} {text} => "


def form(folder, criteria):
    """The lines of the return form that a worker fills, or none for a ticket without checkboxes."""
    if not criteria:
        return []
    return ["", "### Criteria",
            f"One line for each checkbox of your ticket. Put after `=>` one file of your commit or of {folder}/ (`::test` "
            "or `:line` may follow it) or one run record that passed, nothing after it; else `stated: WHY` or "
            "`not done: WHY`.",
            *[line(n, text) + flow_briefs.BLANK["proof"] for n, text in enumerate(criteria, 1)]]


def reason_of(said):
    """(kind, why) of an answer that shows nothing and says why, or None; Markdown round it is not part of it."""
    found = UNPROVEN.match(said)
    if not found:
        return None
    wrapped, kind, before, after, why = found.groups()
    why = why.strip()
    return kind.lower(), why if before or after else why.removesuffix(wrapped)


def check_answered(ctx, latest, criteria, rules, fix):
    """Refuse each criterion whose line is gone, blank or gives no reason; returns [[criterion, answer]]."""
    rows = [row.strip() for row in (ctx.vc.find_section(ctx.vc.sections(latest, 3), "Criteria") or "").splitlines()]
    found = []
    for number, text in enumerate(criteria, 1):
        start = line(number, text)
        said = next((row[len(start):].strip() for row in rows if row.startswith(start)), "")
        times = sum(row.startswith(f"- C{number} ") and " => " in row for row in rows)
        rules.check("accept-criterion", times < 2, f"criterion C{number} '{text}' has {times} answers",
                    f"keep one; then {fix}")
        reason = reason_of(said)
        rules.check("accept-criterion", said and said != flow_briefs.BLANK["proof"]
                    and (not reason or records.filled(reason[1].strip("`*_~ "))),
                    f"criterion C{number} '{text}' has no answer: under '### Criteria' the return needs the line "
                    f"'{start}PROOF', `stated: WHY` and `not done: WHY` among the answers", fix)
        found.append([text, said])
    return found


def ended(ctx, path):
    """What keeps the file at `path` from being a proof as a run record, '' for a passed one; None when it is none."""
    try:
        how = ctx.vc.complete_run_record(Path(path))["outcome"]
        return "" if how == "passed" else f"names a run that {how}"
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        pass
    # A record changed since it was written does not check out, and may still be of a failed run.
    try:
        keys = json.loads(Path(path).read_text(encoding="utf-8-sig")).keys()
    except (OSError, ValueError, AttributeError, RecursionError):
        return None
    return "names a run record that no longer reads as recorded" if {"schemaVersion", "outcome"} <= keys else None


def fault(ctx, said, brief, repo, checkout, held):
    """What is wrong with `said` as the proof of a criterion, or ''. `held` is what the ticket's commit holds."""
    value = said.replace("`", "")
    folder = os.path.realpath(brief.with_suffix(""))
    for name in (value, re.sub(r"::.*$|:\d+(-\d+)?$", "", value)):
        name = os.path.expanduser(name)
        inside = os.path.relpath(os.path.realpath(name), checkout) if os.path.isabs(name) else os.path.normpath(name)
        inside = Path(inside).as_posix()
        if inside in held:
            # As committed: the worker's checkout may be gone, or changed since.
            mode, item = held[inside].split()
            if mode == "120000":
                return "is a link; name the file it points at"
            with tempfile.NamedTemporaryFile() as copy:
                if mode != "160000":
                    copy.write(ctx.tool.git(repo, "cat-file", "blob", item))
                    copy.flush()
                return ended(ctx, copy.name) or ""
        for root in (folder, brief.parent, brief.parent.parent, checkout):
            target = os.path.join(root, name)
            if not os.path.isfile(target):
                continue
            wrong = ended(ctx, target)
            if wrong is not None or os.path.realpath(target).startswith(folder + os.sep):
                return wrong or ""
    return f"is no file of the ticket's commit or of {records.tilde(Path(folder))}, and no run record"


def check_shown(ctx, answers, brief, repo, checkout, held, rules, fix):
    for number, (text, said) in enumerate(answers, 1):
        wrong = "" if reason_of(said) else fault(ctx, said, brief, repo, checkout, held)
        rules.check("accept-proof", not wrong, f"criterion C{number} '{text}': '{flow_lowered.redacted(said)[:80]}' {wrong}",
                    f"name one file or one passed run, nothing after it, or write `not done: WHY`; then {fix}")


def recorded(answers):
    """The answers as the record keeps them and the report shows them: without the text of a key."""
    return [[text, flow_lowered.redacted(said)] for text, said in answers]


def unproven(answers):
    """(number, criterion, 'not done' or 'stated', why) of each answer that shows nothing, 'not done' first."""
    found = [(number, text, *reason) for number, (text, said) in enumerate(answers, 1)
             for reason in [reason_of(said)] if reason]
    return sorted(found, key=lambda row: row[2] != "not done")


def current(record):
    """[(ticket, its latest accepted return)] of each ticket of each plan whose return answers criteria; not a return
    of a ticket since dropped. A later ticket of the same name is another ticket."""
    gone = {e["id"] for life in flow_tickets.dropped(record) for e in life["events"]}
    return [(name, events[-1]) for (_, name), events in flow_tickets.accepted_ever(record).items()
            if events[-1]["id"] not in gone and events[-1].get("criteria")]


def first_lines(record):
    """What 'Look here first' says of the criteria: at most five that show nothing, and how many more there are."""
    rows = sorted(((name, *row) for name, event in current(record) for row in unproven(event["criteria"])),
                  key=lambda row: row[3] != "not done")
    said = [f"{'Not done' if kind == 'not done' else 'Only stated'}: ticket {name} C{number} "
            f"({text if len(text) <= 60 else text[:57] + '...'}): {why if len(why) <= 120 else why[:117] + '...'}"
            for name, number, text, kind, why in rows[:5]]
    more = len(rows) - 5
    if more > 0:
        said.append(f"{more} more {'criteria' if more > 1 else 'criterion'} not done or only stated, listed below with "
                    "their ticket")
    return said


def ticket_lines(record):
    """Under each ticket, every criterion that shows nothing: what 'Look here first' counts and does not list."""
    return [f"Criteria of ticket {name}, return {event['id']}: "
            + "; ".join(f"C{number} {text} => {kind}: {why}" for number, text, kind, why in rows)
            for name, event in current(record) for rows in [unproven(event["criteria"])] if rows]
