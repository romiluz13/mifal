"""What this project's closed records and its own lessons file can tell the next build."""
from __future__ import annotations

import os
import re
from pathlib import Path

import flow_record as records

MOST = 3


def roots(ctx, record):
    """The record's worktree and the main checkout it is linked to; outside Git, none."""
    root = ctx.worktree(record.path.parent)
    if not root:
        return []
    common = Path(ctx.common_dir(root) or root)
    return list(dict.fromkeys([root, common.parent if common.name == ".git" else root]))


def read(ctx, path):
    """The closed flow record at `path`, or None."""
    try:
        old = records.Record(ctx, path, records.expanded(ctx.vc.regular_text(path), path))
        return old if old.is_flow() and old.closed() else None
    except records.UNREADABLE:
        return None


def closed(ctx, record):
    """The closed records of this project, newest first. A record kept under its own name stays where a team lead put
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
    """[(category, what went wrong, what to change, record)] of the newest closed records, MOST at the most."""
    found = []
    for path, old in closed(ctx, record):
        try:
            said = [(kind, what, change) for _, kind, what, change in old.evidence().get("retro", {}).get("candidates", [])]
        except records.UNREADABLE:
            continue
        # A record that Git tracks lies in every checkout.
        known = {candidate[:3] for candidate in found}
        found += [(*one, path) for one in said if all(isinstance(part, str) for part in one) and one not in known]
        if len(found) >= MOST:
            break
    return found[:MOST]


def at_retro(ctx, record):
    found = [f"- {records.clip(ctx.vc.shown(f'{kind}: {what}'), 110)} ({ctx.vc.shown(records.tilde(path))})"
             for kind, what, _, path in candidates(ctx, record)]
    if found:
        found[0] = "If one of these earlier lessons came back, say so and rank it higher:\n" + found[0]
    return found


def lines(ctx, record):
    """The candidates as they stand at a start and in a brief. The words are an old record's: none may look like a line
    of the record or a blank to fill in."""
    return [records.clip(ctx.vc.shown(f"- Lesson ({kind}): {what.rstrip('.')}. Change: {change}"), 300)
            .replace("<", "(").replace(">", ")") for kind, what, change, _ in candidates(ctx, record)]


def at_start(ctx, record):
    found = lines(ctx, record)
    # os.path.isfile says no where Path.is_file raises: in a folder this user may not read.
    own = next((p for p in [record.path.parent / "lessons.md", *(r / ".team" / "lessons.md" for r in roots(ctx, record))]
                if os.path.isfile(p)), None)
    if own:
        found.append(f"- The project's own lessons: {records.tilde(own)}. Read them before you plan, and put what a worker needs into its "
                     "brief (--how).")
    return ["Earlier lessons here. Before you plan, say which ones apply; `brief` gives them to builders and reviewers:",
            *found] if found else []


def in_brief(ctx, record):
    found = lines(ctx, record)
    return ["Earlier lessons here, from closed work; use one only where it fits this task:", *found] if found else []
