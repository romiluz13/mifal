"""`accept`: check the return in a brief this record wrote."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import flow_briefs as briefs
import flow_record as records
from flow_commands import brief

NAME = "accept"
ORDER = 6
HELP = "check a worker's return"


def add_arguments(parser):
    parser.add_argument("number", metavar="ID", help="the ID the brief was written with")


def run(ctx, args):
    record = ctx.open_record()
    vc = ctx.vc
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    written = [e for e in record.events() if e.get("event") == "brief" and e.get("ticket") == args.number]
    rules = records.Rules()
    path = brief.brief_path(record, args.number)
    rules.check("accept-known", written and path.is_file(), f"flow wrote no brief {args.number} that is still there",
                ctx.command(f'brief {args.number} --role ROLE --goal GOAL --done "CLAIM: CHECK" --stop RULE'))
    rules.stop()
    fix = f"the worker completes the receipt in {records.tilde(path)}, then " + ctx.command(f"accept {args.number}")
    text = vc.regular_text(path)
    vc.READ_NOTES.clear()
    errors = vc.validate_receipt(text, str(path)) + vc.validate_brief(text, str(path))
    errors += vc.validate_workflow(text, path, "entry", require_loads=True, receipt=True)
    for error in errors:
        rules.check("accept-receipt", False, error.replace(f"{path}: ", "", 1), fix)
    said = written[-1]
    size, digest = said["agreed"]
    rules.check("accept-agreed", hashlib.sha256(text[:size].encode("utf-8")).hexdigest() == digest,
                "the brief above the receipt form changed since flow wrote it",
                "restore it, or brief the changed task as a new attempt with its own ID")
    label, portion = vc.split_returns(text)[-1]
    latest = vc.visible(portion)
    secs = vc.sections(latest, 3)
    rules.check("accept-result", (vc.find_section(secs, "Result") or "").strip(),
                "the receipt's Result is empty", fix)
    checks = [v.split("|") for v in re.findall(r"(?mi)^\s*(?:- )?Check:\s*(start\b.+)$", latest)]
    # A return appended below the form may hold no start Check; the form's own must be there.
    rules.check("accept-start", all(len(c) > 2 and c[1].strip() == "passed" for c in checks)
                and (checks or label != briefs.FORM[3:]), "the receipt's start Check is not passed", fix)
    if said["plan"]:
        design = vc.design_digest(vc.regular_text(Path(said["plan"])))
        for error in (vc.griller_frontier_errors(path, latest)
                      + vc.griller_binding_errors(path, latest, Path(said["plan"]), design)):
            rules.check("accept-grilled", False, error, fix)
    names = [name for name, _, _ in vc.parse_record(text, path).done_means.claims]
    for line in (vc.find_section(secs, "Claims") or "").splitlines():
        found = vc.claim_line(line.strip(), names)
        if found:
            rules.check("accept-passed", found[1] == "passed", f"claim '{found[0]}' is {found[1]}", fix)
    rules.stop()
    record.log(event="accept", ticket=args.number, files=[[str(path), records.sha256_file(path)]])
    record.write()
    print(f"Accepted {args.number}: the receipt checks out and {len(names)} claim(s) are reported passed.")
    for note in vc.READ_NOTES:
        print(f"note: {note}")
    return 0
