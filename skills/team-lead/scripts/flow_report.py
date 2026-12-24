"""The end of a record: the report of what was proven, stated and left, and the move to the done folder."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import flow_place
import flow_record as records
import flow_request
import flow_screen
from flow_kinds import implement, review


def decisions(record):
    """The self-settled decisions, each with what undoing it costs."""
    entry = record.evidence().get("grilling", {})
    if entry.get("form") != "self_settled":
        return []
    text = Path(entry["files"][0][0]).read_text(encoding="utf-8")
    return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]


def interview_lines(record):
    """What closed grilling, in the words the record holds, and that there was no interview when it was not one."""
    entry = record.evidence()["grilling"]
    form = entry["form"]
    if form == "self_settled":
        why = f", because {entry['away'].strip()}" if entry.get("away") else "; the record does not say why"
        return [f"No interview: the agent settled its own decisions{why}", "Decisions taken for you (self-settled):",
                *[f"- {d}" for d in decisions(record)]]
    if form == "plan":
        path = Path(entry["files"][0][0])
        rows, _, _ = record.ctx.vc.scan_markdown(path.read_text(encoding="utf-8"))
        by = [row.shown.strip() for row in rows if re.match(r"(Human-grilled|Griller):", row.shown, re.I)]
        opening = "Interview held before this record, as the accepted plan says" \
            if any(line.lower().startswith("human-grilled") for line in by) else \
            "No interview: an accepted plan stood for it"
        return [f"{opening}: {records.tilde(path)} ({'; '.join(by)})"]
    said, _, where = re.sub(r"^(human|n/a: stated):", "", entry["covers"]).strip().rpartition(" | ")
    opening = "Interview closed on these words of the human, as the agent recorded them" if form == "quote" else \
        "No interview: the request stated the behaviour"
    return [f"{opening}: \"{said}\" ({records.tilde(where)})"
            + ("" if entry.get("said") else "; flow could not check the source")]


def review_lines(ctx, record, repo, head):
    rulings = record.rulings()
    delivered = flow_place.blobs(ctx, record, repo, head)
    closed_at = {}
    for entry in review.closes(record):
        for name, took in entry.get("rulings", {}).items():
            closed_at.setdefault((name, *took), entry["head"])

    def ruled(found):
        ruling = rulings[found["id"]]
        line = f"- {found['id']} {ruling['verdict']}"
        if ruling["verdict"] == "upheld":
            line += f" (fix commit {ruling['fix'][:12]}"
            path = found["where"].split(":")[0]
            if path.casefold() != "missing":
                line += {True: f"; {path} changed between the reviewed commit and the fix",
                         False: f"; nothing between the reviewed commit and the fix changes {path}",
                         None: f"; flow cannot tell whether it touches '{found['where']}'"}[ruling["touches"]]
            line += f"; reviewed at {closed_at[(found['id'], *review.taken(ruling))][:12]}"
            if not ctx.ancestor(repo, ruling["fix"], head):
                line += "; that commit is not in the delivered history"
            if undone_here(ctx, record, repo, found, ruling, delivered):
                line += "; undone: what it changed reads as it did when the finding was made"
            line += ")"
        elif ruling["verdict"] == "later":
            line += ", not fixed"
        return f"{line}: {found['where']} | {found['trigger']} | {found['consequence']}; ruling: {ruling['why']}"

    lines = [line for seen in review.rounds(record)
             for line in review.told(record, seen, seen["reviewed"][:12], ruled)]
    for entry in review.closes(record):
        if entry.get("skipped"):
            lines.append(f"No re-review of the fixes at {entry['head'][:12]}: {entry['skipped']} "
                         f"(changed and not looked at again: {', '.join(entry['unseen'])})")
    return lines


def undone_here(ctx, record, repo, finding, ruling, delivered):
    """Whether every file the fix commit changed is delivered as the finding's review saw it."""
    seen = next(e for e in review.rounds(record) for f in e["findings"] if f["id"] == finding["id"])
    if not (ctx.holds(repo, ruling["fix"]) and ctx.holds(repo, seen["reviewed"])):
        return False
    listed = ctx.tool.git(repo, "diff-tree", "-r", "-z", "--no-commit-id", "--name-only", "--no-renames",
                          ruling["fix"]).split(b"\0")
    changed = [os.fsdecode(n) for n in listed if n]
    was = flow_place.blobs(ctx, record, repo, seen["reviewed"])
    return bool(changed) and all(delivered.get(n) == was.get(n) for n in changed)


def listed(names):
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


def command_of(ctx, path):
    return implement.command_line(ctx.vc.complete_run_record(Path(path)))


def report(ctx, record):
    evidence = record.evidence()
    retro = evidence["retro"]
    repo = flow_place.place(ctx, record)
    head = retro["head"]
    name = flow_place.branch(ctx, repo)
    lines = [f"Report: {record.goal()}",
             f"Delivered: {records.tilde(repo)} at {head[:12]}" + (f" ({name})" if name else "")]
    lines += flow_request.report_lines(record)
    other = flow_place.elsewhere(ctx, record)
    if other:
        lines.append(f"The checkout flow was run from, {records.tilde(other)} at {ctx.head(other)[:12]}, holds "
                     "other content.")
    _, named = flow_place.loose(ctx, record, repo, head)
    if named:
        lines.append(f"In no commit, not looked at, first seen when the judging moved there: {', '.join(named)}")
    reason, same = flow_place.accepted(record, repo), flow_place.as_before(ctx, record, repo, head)
    if reason:
        missing = flow_place.work_missing(ctx, record, repo, head)
        lines.append(f"The checkout was accepted with --here --reason {reason}"
                     + ("; every file the work changed reads there as before the work" if missing else ""))
    if same:
        lines.append(f"These files of the work read as before the work: {listed(same)}")
    skipped = flow_place.left_out(ctx, record, repo, head)
    if skipped:
        lines.append(f"In the record's folder, delivered and not compared with the review: {listed(skipped)}")
    quoted = retro.get("quotes", {})
    for name, (text, stated) in retro["met"].items():
        if stated:
            lines.append(f"Claim {name}: stated by the agent, no run record: {text}")
        else:
            proof, _, path = text.rpartition(" | ")
            beside = retro.get("lying", {}).get(name)
            lines.append(f"Claim {name}: passed, `{command_of(ctx, path)}`, {proof}"
                         + (f"; ran with {listed(beside)} in no commit" if beside else "")
                         + (f"; {quoted[name]}" if name in quoted else ""))
    lines += review_lines(ctx, record, repo, head)
    lines += interview_lines(record)
    for note in [n for e in evidence.values() for n in e.get("notes", [])]:
        lines.append(note[0].upper() + note[1:])
    lines += [quote for e in (evidence["implement"], evidence["review"]) for quote in e.get("quotes", [])]
    lines += flow_screen.report_lines(record)
    checked = evidence["implement"]["covers"].split()[-1]
    if not ctx.ancestor(repo, checked, head):
        lines.append(f"The commit implement checked, {checked[:12]}, is not in the delivered history.")
    if retro["smooth"]:
        lines.append(f"Retrospective: smooth, examined: {retro['smooth']}")
    else:
        found = retro["candidates"]
        lines.append(f"Retrospective, {records.tilde(retro['files'][0][0])}: " + (
            "what would make the next session better, most severe first as the retro orders it:" if found else
            f"no candidates ({retro['examined']})"))
        lines += ["- " + " | ".join(c) for c in found]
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
        old, new = str(path), str(kept / path.name)
        # Log lines hold JSON strings, where a name outside ASCII is escaped.
        record.text = record.text.replace(old, new).replace(json.dumps(old)[1:-1], json.dumps(new)[1:-1])
    old, record.path = record.path, done / f"{name}.md"
    if settle:
        settle()
    record.write()
    old.unlink()
    return record.path
