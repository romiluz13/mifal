"""The tickets of a multi-session build: what each one said when it was accepted, and what has been built of it.

The index is pinned once and never rewritten while the build runs, because every running brief carries its digest.
A ticket added or changed later is an event of the Flow log.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import flow_record as records

STATUS = re.compile(r"(?:\*\*)?Status:(?:\*\*)?[ \t]*\S*[ \t]*$", re.I)
ENTRY = re.compile(r"- (plan|spec|ticket (\S+)) (.+) sha256:([0-9a-f]{64})$")


def digest(ctx, path):
    """The digest of what a ticket asks for, or None when it cannot be read.

    A tracker writes into the same file: ticked boxes, the one-word Status line and the Comments section say how the
    work stands, not what it is.
    """
    try:
        rows, _, _ = ctx.vc.scan_markdown(ctx.vc.regular_text(Path(path)))
    except (OSError, UnicodeError):
        return None
    kept, comments, status = [], False, False
    for row in rows:
        if not row.fenced and re.match(r"##\s", row.line):
            comments = row.line[2:].strip().lower() == "comments"
        if comments:
            continue
        if not status and not row.fenced and STATUS.match(row.line):
            status = True
            continue
        kept.append(row.line)
    return ctx.vc.lines_digest(kept)


def names(paths):
    """{path: its short name}: the number a file name starts with, or the whole name where two share a number."""
    number = {p: re.match(r"([0-9]+[A-Za-z]?)(?=[-_. ]|$)", Path(p).stem) for p in paths}
    short = [m.group(1) if m else None for m in number.values()]
    return {p: m.group(1) if m and short.count(m.group(1)) == 1 else re.sub(r"\s+", "-", Path(p).stem)
            for p, m in number.items()}


def tickets(record):
    """{name: its latest accepted form}, in the order the plan lists them."""
    found = {}
    for event in record.events():
        if event.get("event") == "evidence" and event.get("step") == "to-tickets":
            found = {t["ticket"]: t for t in event.get("tickets", [])}
        elif event.get("event") == "ticket":
            found[event["ticket"]] = event
    return found


def written_index(index):
    """What an index flow wrote lists: (kind or ticket name, path, digest) rows."""
    rows = [ENTRY.match(line) for line in index.read_text(encoding="utf-8").splitlines()]
    return [(m.group(2) or m.group(1), (index.parent / m.group(3)).resolve(), m.group(4)) for m in rows if m]


def index_line(index, name, path, said):
    return f"- {name} {Path(os.path.relpath(path, index.parent)).as_posix()} sha256:{said}\n"
