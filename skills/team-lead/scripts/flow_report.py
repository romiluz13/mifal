"""The end of a record: the report of what was proven, stated and left, and the move to the done folder."""
from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

import flow_record as records
from flow_kinds import implement, review


def decisions(record):
    """The self-settled decisions, each with what undoing it costs."""
    entry = record.evidence().get("grilling", {})
    if entry.get("form") != "self_settled":
        return []
    text = Path(entry["files"][0][0]).read_text(encoding="utf-8")
    return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]


def review_lines(ctx, record, repo, head):
    lines = []
    for seen in review.rounds(record):
        who = "self-review" if review.is_self(record, seen["reviewer"]) else \
            f"review by {seen['reviewer']}, as its findings file says"
        lines.append(f"Review: {who} of {seen['reviewed'][:12]}"
                     + (f", no findings ({seen['scope']})" if seen["scope"] else f", {len(seen['findings'])} finding(s)"))
    rulings = record.rulings()
    closed_at = {}
    for entry in review.closes(record):
        for name, took in entry.get("rulings", {}).items():
            closed_at.setdefault((name, *took), entry["head"])
    for found in (f for e in review.rounds(record) for f in e["findings"]):
        ruling = rulings[found["id"]]
        line = f"- {found['id']} {ruling['verdict']}"
        if ruling["verdict"] == "upheld":
            line += f" (fix commit {ruling['fix'][:12]}"
            path = found["where"].split(":")[0]
            line += {True: "", False: f"; it does not change {path}",
                     None: f"; flow cannot tell whether it touches '{found['where']}'"}[ruling["touches"]]
            line += f"; reviewed at {closed_at[(found['id'], *review.taken(ruling))][:12]}"
            if not ctx.ancestor(repo, ruling["fix"], head):
                line += "; that commit is not in the delivered history"
            line += ")"
        elif ruling["verdict"] == "later":
            line += ", not fixed"
        lines.append(f"{line}: {found['trigger']}; {ruling['why']}")
    for entry in review.closes(record):
        if entry.get("skipped"):
            lines.append(f"No re-review of the fixes at {entry['head'][:12]}: {entry['skipped']} "
                         f"(changed and not looked at again: {', '.join(entry['unseen'])})")
    return lines


def command_of(ctx, path):
    words = shlex.join(ctx.vc.complete_run_record(Path(path))["argv"])
    return " ".join(words.split())


def report(ctx, record):
    evidence = record.evidence()
    retro = evidence["retro"]
    repo = implement.place(ctx, record)
    head = retro["head"]
    lines = [f"Report: {record.goal()}"]
    for name, (text, stated) in retro["met"].items():
        if stated:
            lines.append(f"Claim {name}: stated by the agent, no run record: {text}")
        else:
            proof, _, path = text.rpartition(" | ")
            lines.append(f"Claim {name}: passed, `{command_of(ctx, path)}`, {proof}")
    lines += review_lines(ctx, record, repo, head)
    taken = decisions(record)
    if taken:
        lines += ["Decisions taken for you (self-settled):", *[f"- {d}" for d in taken]]
    for note in [n for e in evidence.values() for n in e.get("notes", [])]:
        lines.append(note[0].upper() + note[1:])
    checked = evidence["implement"]["covers"].split()[-1]
    if not ctx.ancestor(repo, checked, head):
        lines.append(f"The commit implement checked, {checked[:12]}, is not in the delivered history.")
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


def close(ctx, record, how, when, settle=None):
    """Mark the record closed and write it: a named record stays, the default one moves to done/ with its evidence.

    `settle` rewrites what names a path, once the paths are the final ones. Returns where the record is."""
    record.log(event="closed", how=how, at=records.log_stamp(when))
    if ctx.named is not None:
        if settle:
            settle()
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
    if settle:
        settle()
    record.write()
    old.unlink()
    return record.path
