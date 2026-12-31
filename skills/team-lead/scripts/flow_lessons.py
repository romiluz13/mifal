"""What this project's finished records and its own lessons file can tell the next build."""
from __future__ import annotations

import re
from pathlib import Path

import flow_record as records

# What a record nobody checked can raise: another program, or a person, may have written it.
UNREADABLE = (records.Refused, OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, RecursionError)
MOST = 3


def clip(text, size):
    data = text.encode("utf-8")
    return text if len(data) <= size else data[:size - 3].decode("utf-8", "ignore") + "..."


def roots(ctx, record):
    """The record's worktree and the main checkout it is linked to; outside Git, none."""
    root = ctx.worktree(record.path.parent)
    if not root:
        return []
    common = Path(ctx.common_dir(root) or root)
    return list(dict.fromkeys([root, common.parent if common.name == ".git" else root]))


def read(ctx, path):
    """The finished flow record at `path`, or None."""
    try:
        old = records.Record(ctx, path, records.expanded(ctx.vc.regular_text(path), path))
        return old if old.is_flow() and old.closed() else None
    except UNREADABLE:
        return None


def finished(ctx, record):
    """The finished records of this project, newest first. A record kept under its own name stays where a team lead put
    it, so its time comes from its log and not from its name."""
    folders = roots(ctx, record)
    stamped = [(path.name, path) for folder in [root / ".mifal" for root in folders] or [record.path.parent]
               for path in (folder / "done").glob("*.md")]
    for path in (p for root in folders for place in ("state.md", "*/state.md") for p in (root / ".team").glob(place)):
        old = read(ctx, path) if path.resolve() != record.path.resolve() else None
        when = next((e.get("at") for e in old.logged("closed")), None) if old else None
        if isinstance(when, str):
            stamped.append((re.sub(r"[-:]|\.\d+", "", when), path))
    for _, path in sorted(stamped, key=lambda pair: (pair[0], str(pair[1])), reverse=True):
        old = read(ctx, path)
        if old:
            yield path, old


def candidates(ctx, record):
    """[(category, what went wrong, what to change, record)] of the newest finished records, MOST at the most."""
    found = []
    for path, old in finished(ctx, record):
        try:
            found += [(kind, what, change, path)
                      for _, kind, what, change in old.evidence().get("retro", {}).get("candidates", [])
                      if all(isinstance(part, str) for part in (kind, what, change))]
        except UNREADABLE:
            continue
        if len(found) >= MOST:
            break
    return found[:MOST]


def at_retro(ctx, record):
    found = [f"- {clip(ctx.vc.shown(f'{kind}: {what}'), 110)} ({ctx.vc.shown(records.tilde(path))})"
             for kind, what, _, path in candidates(ctx, record)]
    if found:
        found[0] = "If one of these earlier lessons came back, say so and rank it higher:\n" + found[0]
    return found


def lines(ctx, record):
    """The candidates as they stand at a start and in a brief. The words are an old record's: none may look like a line
    of the record or a blank to fill in."""
    return [clip(ctx.vc.shown(f"- Lesson ({kind}): {what.rstrip('.')}. Change: {change}"), 300)
            .replace("<", "(").replace(">", ")") for kind, what, change, _ in candidates(ctx, record)]


def at_start(ctx, record):
    found = lines(ctx, record)
    own = next((p for p in [record.path.parent / "lessons.md", *(r / ".team" / "lessons.md" for r in roots(ctx, record))]
                if p.is_file()), None)
    if own:
        found.append(f"- The project's own lessons: {records.tilde(own)}. Read them before you plan.")
    return ["Earlier lessons here. Before you plan, say which ones apply; put what a worker needs into its brief (--how):",
            *found] if found else []


def in_brief(ctx, record):
    found = lines(ctx, record)
    return ["Earlier lessons here, from finished work; use one only where it fits this task:", *found] if found else []
