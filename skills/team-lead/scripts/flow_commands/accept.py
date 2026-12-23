"""`accept`: check the return in a brief this record wrote."""
from __future__ import annotations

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
    latest = vc.split_returns(text)[-1][1]
    secs = vc.sections(vc.visible(latest), 3)
    result = (vc.find_section(secs, "Result") or "").strip()
    rules.check("accept-result", result and briefs.RESULT not in result, "the receipt's Result is not filled in", fix)
    names = [name for name, _, _ in vc.parse_record(text, path).done_means.claims]
    for name in written[-1]["claims"]:
        rules.check("accept-claim-kept", name in names, f"the brief no longer holds the claim '{name}'", fix)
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
