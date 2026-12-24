"""The review of a route that delivers a document and no code: what is reviewed is the file's digest.

The document is what the step before the review closed on. It is judged where it lies, so an edit after the review
reopens it, as a commit does on a route that delivers code.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import flow_record as records
from flow_kinds import review


def step(record):
    """The step whose file is the document, or None on a route with no review or with code under review."""
    names = [row.step for row in record.steps()]
    if record.work_step() or record.route() == "review" or "review" not in names:
        return None
    return names[names.index("review") - 1]


def path(record):
    entry = record.evidence().get(step(record)) or {}
    return Path(entry["original"]) if entry.get("original") else None


def typed(ctx, record):
    target = path(record)
    return ctx.typed(target) if target else "FILE"


def now(record):
    """The digest of the document as it lies there, or None."""
    target = path(record)
    return records.digest_or_none(target) if target else None


def stale(record):
    """Why the document is not the reviewed one, as review.stale says it, or None."""
    entry = record.evidence().get("review")
    if entry is None or not entry.get("content") or now(record) == entry["content"]:
        return None
    return "differs", f"{records.tilde(path(record))}, which " + ("changed" if now(record) else "is gone") \
        + f" since the review closed on sha256:{entry['content'][:12]}"


def committed(ctx, repo, commit, name, digest):
    """Whether `commit` holds the document `name` with this digest."""
    try:
        return hashlib.sha256(ctx.tool.git(repo, "cat-file", "blob", f"{commit}:{name}")).hexdigest() == digest
    except (OSError, ValueError):
        return False


def changed_since(record, when):
    """Whether the document was written, or flow saw it hold something else, after `when`."""
    target, held = path(record), now(record)
    if held is None:
        return False
    if target.stat().st_mtime > when.timestamp():
        return True
    seen = [(e.get("at"), e.get("proof") if e.get("step") == step(record) else e.get("fix") or
             (e.get("reviewed") if e.get("event") == "findings" else None)) for e in record.events()]
    return any(at and digest and digest != held and records.log_time(at) >= when for at, digest in seen)


def seen_by(record, reviewed, rules, fix):
    """The digest a findings file says it reviewed, held to the document as it is."""
    said, held = reviewed.replace("sha256:", "", 1).strip().lower(), now(record)
    rules.check("document-there", held is not None, f"there is no document to review: step {step(record)} closed on "
                "none, or it is gone",
                "put it back, or " + record.ctx.command(f"back {step(record)} --reason \"WHY\""))
    rules.check("findings-document", held is None or said == held,
                f"the file says it reviewed {said[:12] or 'nothing'}, and the document is sha256:{held}", fix)
    return held


def fixed(ctx, record, finding, seen, value, rules):
    """The digest of the corrected document `rule --fix` names."""
    again = ctx.command(f"rule {finding['id']} upheld \"WHY\" --fix {typed(ctx, record)}")
    target = path(record)
    rules.check("fix-document", target is not None and (ctx.cwd / value).resolve() == target.resolve(),
                f"'{value[:40]}' is not the document under review", again)
    rules.check("fix-changed", now(record) not in (None, seen["reviewed"]),
                f"{finding['id']} has no fix yet: the document reads the same as when it was found",
                "correct the document, then " + again)
    rules.stop()
    return now(record)


def undone(record):
    """The findings whose ruled fix is gone: the document is again the one they were found in."""
    closed, rulings, held = review.history(record), record.rulings(), now(record)
    return [f["id"] for e in review.rounds(record) for f in e["findings"]
            if f["id"] in rulings and rulings[f["id"]].get("fix") and e["reviewed"] == held
            and closed.get(f["id"]) != review.taken(rulings[f["id"]])]


def commands(ctx, record):
    held, seen = now(record), review.rounds(record)
    if held is None:
        return "the document, which is not there", ["Next: " + ctx.command(f"back {step(record)} --reason \"WHY\"")]
    form = review.FORMAT.replace("<commit>", f"sha256:{held}")
    if not review.looked(record):
        return f"a findings file on {typed(ctx, record)}: {form}", \
            ["Next: " + ctx.command("done review --findings FILE"),
             "or, to rule findings: " + ctx.command("findings FILE")]
    unruled = review.finding_commands(ctx, record, seen)
    if unruled:
        return unruled
    for name in undone(record):
        return f"the document that fixes {name}, which is undone", \
            ["Next: " + ctx.command(f"rule {name} upheld \"WHY\" --fix {typed(ctx, record)}")]
    if seen[-1]["reviewed"] == held:
        return "nothing more: close the review", ["Next: " + ctx.command("done review")]
    lines = ["Next: " + ctx.command("findings FILE")]
    if review.path_is_solo(record):
        lines.append("or, without a second look: " + ctx.command("done review --no-rereview \"WHY\""))
    return f"a look at the changed document: {form}", lines


def collect(ctx, record, args, rules):
    if args.findings:
        review.receive(ctx, record, args.findings, rules)
        rules.stop()
    why, held = args.no_rereview, now(record)
    look = ctx.command("findings FILE")
    rules.check("review-why", why is None or records.filled(why), "--no-rereview needs your reason",
                ctx.command("done review --no-rereview \"WHY\""))
    rules.check("review-check-none", args.check is None, "a document has no --check; the next step says how it was "
                "checked", ctx.command())
    review.judge_rulings(ctx, record, rules)
    rules.stop()
    review.reopened_look(ctx, record, rules)
    rules.stop()
    for name in undone(record):
        rules.check("review-fix-held", False, f"{name}: its fix is undone",
                    ctx.command(f"rule {name} upheld \"WHY\" --fix {typed(ctx, record)}"))
    rules.stop()
    last = review.rounds(record)[-1]["reviewed"]
    if last != held:
        ruled = [r["fix"] for r in record.rulings().values() if r.get("fix")]
        rules.check("review-current", why is not None, "nobody looked at the document since it changed", look)
        rules.check("review-solo", why is None or review.path_is_solo(record),
                    "only a solo record may skip the re-review", look)
        rules.check("review-unnamed", why is None or held in ruled,
                    "the document changed after the last ruled fix, so nobody reviewed it", look)
        rules.stop()
    return {"kind": review.NAME, "content": held, "files": [[e["file"], e["sha256"]] for e in review.rounds(record)],
            "runs": [], "head": held, "skipped": why if last != held else None, "unseen": [str(path(record))],
            "rulings": {name: review.taken(r) for name, r in record.rulings().items()}, "check": "",
            "covers": f"{path(record)} sha256:{held}"}


def report(record):
    """The lines a finished document earns."""
    lines = []
    target = path(record)
    if target is not None:
        lines.append(f"Delivered: {records.tilde(target)} sha256:{now(record)}")
    for seen in review.rounds(record):
        who = "self-review" if review.is_self(record, seen["reviewer"]) else \
            f"review by {seen['reviewer']}, as its findings file says"
        lines.append(f"Review: {who} of sha256:{seen['reviewed'][:12]}"
                     + (f", no findings ({seen['scope']})" if seen["scope"] else f", {len(seen['findings'])} finding(s)"))
    rulings = record.rulings()
    for found in (f for e in review.rounds(record) for f in e["findings"]):
        ruling = rulings.get(found["id"])
        if ruling:
            how = {"upheld": f" (fixed in the document as sha256:{(ruling.get('fix') or '')[:12]})",
                   "later": ", not fixed"}.get(ruling["verdict"], "")
            lines.append(f"- {found['id']} {ruling['verdict']}{how}: {found['trigger']}; {ruling['why']}")
    for entry in review.closes(record):
        if entry.get("skipped"):
            lines.append(f"No re-review of the document as fixed: {entry['skipped']}")
    return lines

