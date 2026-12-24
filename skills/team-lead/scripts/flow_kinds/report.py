"""The report step of a route that ends without a retro: the evidence for each Done means claim."""
from __future__ import annotations

from pathlib import Path

import flow_document
import flow_place
import flow_record as records
from flow_kinds import implement, retro, review

NAME = "report"
FLAGS = ("met", "pr")


def add_arguments(parser):
    pass


def hint(ctx, record):
    return ("for each claim a passing run record or your words (--met)",
            " ".join(f"--met \"{name}: EVIDENCE\"" for name in retro.claims(record)))


def commands(ctx, record):
    owed, flags = hint(ctx, record)
    return review.unfinished(ctx, record) or (owed, ["Next: " + ctx.command(f"done report {flags}")])


def met(ctx, record, values, rules, fix):
    """retro.met without a delivered commit to hold a run to: a passing run made since the record began."""
    owed, found = retro.claims(record), {}
    again = "run it again: " + implement.run_hint(ctx, record, implement.unused(record, "claim"))
    document = flow_document.path(record)
    holder = ctx.worktree(document.parent) if document else None
    for value in values or []:
        name, evidence, target = retro.met_value(ctx, value, owed, found, rules, fix)
        if target is None:
            continue
        loaded = implement.load(ctx, target, "met", rules, fix)
        if loaded:
            run = loaded[1]
            rules.check("met-passed", run["outcome"] == "passed", f"{evidence} did not pass", fix)
            rules.check("met-fresh", records.log_time(run["startedAt"]) > records.log_time(record.at_start()["at"]),
                        f"{evidence} ran before this record began", fix)
            rules.check("met-checkout", holder in (None, Path(run["repo"]).resolve()), f"{evidence} did not run in the "
                        "checkout that holds the document delivered, so it says nothing of that one",
                        f"in {records.tilde(holder)}, {again}" if holder else again)
            rules.check("met-document", not flow_document.changed_since(record, records.log_time(run["startedAt"])),
                        f"the document changed after {evidence} ran, so it says nothing of the one delivered", again)
            found[name] = (f"run record sha256:{records.sha256_file(target)} at {run['before']['head'][:12]} | {target}",
                           False)
    for name in owed:
        rules.check("met-missing-claim", name in found, f"claim '{name}' has no evidence", fix)
    return found, {}


def collect(ctx, record, args, rules):
    review.hold(ctx, record, rules)
    fix = ctx.command("done report " + hint(ctx, record)[1])
    retro.check_pr(ctx, record, args, rules, fix)
    repo, head = None, None
    if record.work():
        repo = flow_place.place(ctx, record)
        head = ctx.head(repo)
        found, lying = retro.met(ctx, record, repo, head, args.met, rules, fix)
    else:
        found, lying = met(ctx, record, args.met, rules, fix)
    rules.stop()
    retro.add_checks(record, found, records.stamp(records.now()))
    return {"kind": NAME, "files": [], "met": {n: list(v) for n, v in found.items()}, "lying": lying, "pr": args.pr,
            "quotes": retro.quoted(ctx, found),
            "smooth": None, "head": head, "repo": str(repo) if repo else None,
            "covers": f"commit {head}" if head else "the claims"}


def verify(ctx, record, entry, rules):
    retro.verify_met(ctx, record, entry, rules, "restore it, or " + ctx.command())
