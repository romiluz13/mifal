"""The end of a record: the report of what was proven, stated and left, and the move to the done folder."""
from __future__ import annotations

import os
import re
from pathlib import Path

import flow_record as records
from flow_kinds import review


def decisions(record):
    """The self-settled decisions, each with what undoing it costs."""
    entry = record.evidence().get("grilling", {})
    if entry.get("form") != "self_settled":
        return []
    text = Path(entry["files"][0][0]).read_text(encoding="utf-8")
    return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]


def review_lines(ctx, record, entry):
    lines = []
    for seen in review.rounds(record):
        who = "self-review" if review.is_self(record, seen["reviewer"]) else \
            f"review by {seen['reviewer']}, as its findings file says"
        lines.append(f"Review: {who} of {seen['reviewed'][:12]}"
                     + (f", no findings ({seen['scope']})" if seen["scope"] else f", {len(seen['findings'])} finding(s)"))
    rulings = record.rulings()
    for found in (f for e in review.rounds(record) for f in e["findings"]):
        ruling = rulings[found["id"]]
        head = f"- {found['id']} {ruling['verdict']}"
        if ruling["verdict"] == "upheld":
            head += f" (fix commit {ruling['fix'][:12]}"
            path = found["where"].split(":")[0]
            head += {True: ")", False: f"; it does not change {path})",
                     None: f"; flow cannot tell whether it touches '{found['where']}')"}[ruling["touches"]]
        elif ruling["verdict"] == "later":
            head += ", not fixed"
        lines.append(f"{head}: {found['trigger']}; {ruling['why']}")
    if entry.get("skipped"):
        lines.append(f"No re-review of the fixes: {entry['skipped']}")
    return lines


def report(ctx, record):
    evidence = record.evidence()
    retro = evidence["retro"]
    lines = [f"Report: {record.goal()}"]
    for name, (text, stated) in retro["met"].items():
        lines.append(f"Claim {name}: " + (f"stated by the agent, no run record: {text}" if stated else
                                          f"passed, {text.rpartition(' | ')[0]}"))
    lines += review_lines(ctx, record, evidence["review"])
    taken = decisions(record)
    if taken:
        lines += ["Decisions taken for you (self-settled):", *[f"- {d}" for d in taken]]
    for note in [n for e in evidence.values() for n in e.get("notes", [])]:
        lines.append(note[0].upper() + note[1:])
    reviewed = evidence["review"]["head"]
    after = ctx.tool.git(review.code_repo(record), "rev-list", "--count", f"{reviewed}..HEAD").decode().strip()
    if after != "0":
        lines.append(f"{after} commit(s) made after the review closed were not reviewed.")
    lines.append(f"Retrospective: smooth, examined: {retro['smooth']}" if retro["smooth"] else
                 f"Retrospective: {records.tilde(retro['files'][0][0])}")
    if retro["pr"]:
        lines.append(f"Pull request: {retro['pr']}")
    lines.append("Flow proves files, digests and order, not that anyone read or thought, or that a fix mends its finding.")
    return lines


def open_steps(record):
    return [label for done, label in record.checklist() if not done and label != "Report"]


def slug(record, when):
    words = re.sub(r"[^a-z0-9]+", "-", record.goal().lower()).strip("-")[:40].rstrip("-") or "task"
    return f"{when:%Y%m%dT%H%M%S}Z-{words}"


def close(ctx, record, how, when):
    """Mark the record closed and write it: a named record stays, the default one moves to done/ with its evidence.

    Returns where it is."""
    record.log(event="closed", how=how, at=records.log_stamp(when))
    if ctx.named is not None:
        record.write()
        return record.path
    folder = record.path.parent
    done = folder / "done"
    name, n = slug(record, when), 1
    while (done / f"{name}.md").exists() or (done / name).exists():
        n += 1
        name = f"{slug(record, when)}-{n}"
    kept = done / name
    kept.mkdir(parents=True)
    moving = [p for p in folder.iterdir() if p.name not in (".gitignore", "done", record.path.name)]
    for path in moving:
        os.replace(path, kept / path.name)
        record.text = record.text.replace(str(path), str(kept / path.name))
    old, record.path = record.path, done / f"{name}.md"
    record.write()
    old.unlink()
    return record.path
