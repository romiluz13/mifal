"""The end of a record: the report of what was proven, stated and left, and the move to the done folder."""
from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path

import flow_document
import flow_place
import flow_record as records
import flow_words
from flow_kinds import review


def decisions(record):
    """The self-settled decisions, each with what undoing it costs."""
    entry = next((e for e in record.evidence().values() if e.get("form") == "self_settled"), None)
    if entry is None:
        return []
    text = Path(entry["files"][0][0]).read_text(encoding="utf-8")
    return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]


def interview_lines(record):
    """What closed grilling, in the words the record holds, and that there was no interview when it was not one."""
    entry = record.evidence().get("grilling")
    if entry is None:
        return []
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
        line = ""
        if ruling["verdict"] == "upheld" and not ruling.get("fix"):
            line += ", reported and not fixed here"
        elif ruling["verdict"] == "upheld":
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
        return review.told_finding(found, ruling, line)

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
    words = shlex.join(ctx.vc.complete_run_record(Path(path))["argv"])
    return " ".join(words.split())


def claim_lines(ctx, closing):
    lines = []
    for name, (text, stated) in closing["met"].items():
        if stated:
            lines.append(f"Claim {name}: stated by the agent, no run record: {text}")
        else:
            proof, _, path = text.rpartition(" | ")
            beside = closing.get("lying", {}).get(name)
            lines.append(f"Claim {name}: passed, `{command_of(ctx, path)}`, {proof}"
                         + (f"; ran with {listed(beside)} in no commit" if beside else ""))
    return lines


def step_lines(record):
    """What each step that owes no code was closed on, and by whom that is known."""
    lines = []
    for step, entry in record.evidence().items():
        if entry.get("cause"):
            lines.append(entry["cause"])
        if entry["kind"] not in STATED or step == record.work_step() and not entry.get("only"):
            continue
        lines.append(f"Step {step}: {entry['covers']}" + (f" ({flow_words.NOTE})" if entry["kind"] == "tracker" else ""))
        if entry.get("ranked"):
            lines += [f"Smallest failing case: `{entry['minimised']}`", "Hypotheses, as ranked before testing:",
                      *[f"- {guess}" for guess in entry["ranked"]]]
    return lines


def unreviewed_lines(ctx, record, repo=None, head=None):
    """What differs from Start and no code review of this record saw; `repo` and `head` are the code judged, if any."""
    if repo is not None:
        if "review" in record.evidence():
            return []
        start, files = record.value("Start"), flow_place.differing(ctx, record, repo, record.work()["trees"][0], head)
        commits = [] if start.startswith("sha256:") else \
            ctx.tool.git(repo, "rev-list", f"{start}..{head}").decode().split()
        return [f"Committed and not reviewed here: {listed(files)} ({commit_names(commits or [head])})"] if files else []
    repo = flow_place.repository(ctx, record)
    if repo is None:
        return []
    document, lines, names, commits = reviewed_document(ctx, record), [], [], []
    settled = set()
    for commit, files in flow_place.made_since(ctx, record, repo):
        if document and document[0] in files and not settled:
            settled = {document[0]} if flow_document.committed(ctx, repo, commit, *document) else {""}
        left = [n for n in files if n not in settled]
        names += [n for n in left if n not in names]
        commits += [commit] if left else []
    if names:
        lines.append(f"Committed since the start and not reviewed here: {listed(names)} ({commit_names(commits)})")
    loose = [n for n in flow_place.loose_now(ctx, record, repo) if not document or n != document[0]]
    if loose:
        lines.append(f"In no commit and not reviewed here: {listed(loose)}")
    return lines


def commit_names(commits):
    return f"commit{'s' * (len(commits) > 1)} " + listed([c[:12] for c in commits])


def reviewed_document(ctx, record):
    """(the document's name in its checkout, its digest) when this record reviewed one, else None."""
    target = flow_document.path(record)
    root = ctx.worktree(target.parent) if target and target.parent.is_dir() and "review" in record.evidence() else None
    return (target.relative_to(root).as_posix(), flow_document.now(record)) if root else None


def ending(record):
    lines = interview_lines(record)
    taken = decisions(record)
    if taken and not lines:
        lines += ["Decisions taken for you (self-settled):", *[f"- {d}" for d in taken]]
    lines += flow_words.lines(record)
    for note in [n for e in record.evidence().values() for n in e.get("notes", [])]:
        lines.append(note[0].upper() + note[1:])
    return lines


# The kinds whose steps the report names one by one; the others have lines of their own.
STATED = ("file", "tracker", "verify-claim", "hypothesis", "reproduce", "diagnose", "regression")
LIMIT = "Flow proves files, digests and order, not that anyone read or thought"


def plain_report(ctx, record, closing):
    """The report of a route that delivers no code."""
    lines = [f"Report: {record.goal()}", *flow_document.report(record)]
    lines += unreviewed_lines(ctx, record) + claim_lines(ctx, closing) + step_lines(record) + ending(record)
    last = record.steps()[-1]
    lines += [f"Next, if {when}: {skill}" for when, skill in last.offers]
    if last.boundary != "continue":
        lines.append(f"Boundary: {last.boundary}")
    if closing["pr"]:
        lines.append(f"Pull request: {closing['pr']}")
    return [*lines, LIMIT + "."]


def report(ctx, record):
    evidence = record.evidence()
    retro = evidence.get("retro") or evidence["report"]
    if not record.work():
        return plain_report(ctx, record, retro)
    repo = flow_place.place(ctx, record)
    head = retro["head"]
    name = flow_place.branch(ctx, repo)
    against = record.value("Start")[:12]
    made = "Delivered" if record.work_step() else f"Reviewed against {against}" if "review" in evidence else \
        f"Looked at against {against}, review cut by the human"
    lines = [f"Report: {record.goal()}",
             f"{made}: {records.tilde(repo)} at {head[:12]}" + (f" ({name})" if name else "")]
    other = flow_place.elsewhere(ctx, record)
    if other:
        lines.append(f"The checkout flow was run from, {records.tilde(other)} at {ctx.head(other)[:12]}, holds "
                     "other content.")
    _, named = flow_place.loose(ctx, record, repo, head)
    if record.route() == "review":
        named = sorted({*named, *record.at_start().get("untracked", {})})
    if named:
        since = "there when the review began or the judging moved" if record.route() == "review" else \
            "first seen when the judging moved there"
        lines.append(f"In no commit, not looked at, {since}: {', '.join(named)}")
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
    left = record.work().get("left")
    if left:
        lines.append(f"Left out of this review, untracked in {records.tilde(left['folder'])}: {listed(left['files'])}")
    lines += unreviewed_lines(ctx, record, repo, head)
    lines += claim_lines(ctx, retro) + step_lines(record) + review_lines(ctx, record, repo, head)
    lines += ending(record)
    checked = record.work()["covers"].split()[-1]
    if not ctx.ancestor(repo, checked, head):
        step = record.work_step() or "review"
        lines.append(f"The commit {step} {'checked' if record.work_step() else 'began on'}, {checked[:12]}, is not in "
                     "the delivered history.")
    if retro["kind"] == "retro" and retro["smooth"]:
        lines.append(f"Retrospective: smooth, examined: {retro['smooth']}")
    elif retro["kind"] == "retro":
        found = retro["candidates"]
        lines.append(f"Retrospective, {records.tilde(retro['files'][0][0])}: " + (
            "what would make the next session better, most severe first as the retro orders it:" if found else
            f"no candidates ({retro['examined']})"))
        lines += ["- " + " | ".join(c) for c in found]
    if retro["pr"]:
        lines.append(f"Pull request: {retro['pr']}")
    lines.append(LIMIT + ", or that a fix mends its finding.")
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
