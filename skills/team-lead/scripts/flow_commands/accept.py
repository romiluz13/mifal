"""`accept`: check the return in a brief this record wrote."""
from __future__ import annotations

import re
from pathlib import Path

import flow_briefs as briefs
import flow_criteria
import flow_lowered
import flow_proof
import flow_record as records
import flow_screen
import flow_tickets
from flow_commands import brief, show
from flow_kinds import implement

NAME = "accept"
ORDER = 6
HELP = "check a worker's return"


def add_arguments(parser):
    parser.add_argument("number", metavar="ID", help="the ID the brief was written with")
    parser.add_argument("--findings", help="the findings file of the reviewer you sent, for a ticket or the "
                                             "whole branch, each finding ruled")
    parser.add_argument("--still", help="a ticket changed since its brief: why this return covers it as it is now")


# What may follow the brief's last line: a heading of a return, or a return written straight below the brief.
RETURN_STARTS = re.compile(r"## Return\b|### |Closes:")


def as_agreed(vc, text, lines, digest):
    """Whether the brief reads as flow wrote it and only a return follows it."""
    rows = text.splitlines()
    after = next((row for row in rows[lines:] if row.strip()), None)
    return vc.lines_digest(rows[:lines]) == digest and (after is None or bool(RETURN_STARTS.match(after)))


def run(ctx, args):
    record = ctx.open_record()
    vc = ctx.vc
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    written = [e for e in record.events() if e.get("event") == "brief" and e["id"] == args.number]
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
    rules.check("accept-agreed", as_agreed(vc, text, *said["agreed"]),
                "the brief above the receipt form changed since flow wrote it",
                "restore it, or brief the changed task as a new attempt with its own ID")
    label, portion = vc.split_returns(text)[-1]
    latest = vc.visible(portion)
    # The receipt check looks for blanks under the form's own heading only.
    for blank in briefs.unfilled(latest) if f"## {label}" != briefs.FORM else ():
        rules.check("accept-blank", False, f"the receipt still holds {blank}", fix)
    secs = vc.sections(latest, 3)
    rules.check("accept-result", (vc.find_section(secs, "Result") or "").strip(),
                "the receipt's Result is empty", fix)
    checks = [v.split("|") for v in re.findall(r"(?mi)^\s*(?:- )?Check:\s*(start\b.+)$", latest)]
    rules.check("accept-start", checks and all(len(c) > 2 and c[1].strip() == "passed" for c in checks),
                "the receipt holds no passed start Check", fix)
    if said["plan"]:
        design = vc.design_digest(vc.regular_text(Path(said["plan"])))
        rules.check("accept-design", design, "the plan has no design digest, so nothing binds the grilling to it",
                    f"restore {records.tilde(Path(said['plan']))} as it was grilled, then "
                    + ctx.command(f"accept {args.number}"))
        for error in (vc.griller_frontier_errors(path, latest)
                      + vc.griller_binding_errors(path, latest, Path(said["plan"]), design)):
            rules.check("accept-grilled", False, error, fix)
    names = [name for name, _, _ in vc.parse_record(text, path).done_means.claims]
    for line in (vc.find_section(secs, "Claims") or "").splitlines():
        found = vc.claim_line(line.strip(), names)
        if found:
            rules.check("accept-passed", found[1] == "passed", f"claim '{found[0]}' is {found[1]}", fix)
    ticket = said.get("ticket")
    whole = flow_tickets.is_whole(said)
    rules.check("accept-ticket-flags", ticket or args.still is None and (whole or args.findings is None),
                "--findings and --still belong to a ticket's brief, --findings also to that of a whole-branch review",
                ctx.command(f"accept {args.number}"))
    answers = flow_criteria.check_answered(ctx, latest, said.get("criteria", []), rules, fix)
    rules.stop()
    read_notes = list(vc.READ_NOTES)
    judge, pictures = flow_screen.judge(ctx, record, said, path, latest, rules)
    rules.stop()
    proof = accept_ticket(ctx, record, args, said, path, latest, answers, rules) if ticket else \
        flow_proof.collect_whole(ctx, record, said, path, latest, args.findings, rules) if whole else {
            "files": [[str(path), records.sha256_file(path)]]}
    proof["files"] += pictures
    if answers:
        proof["criteria"] = answers = flow_criteria.recorded(answers)
    record.log(event="accept", id=args.number, **proof, **judge, at=records.log_stamp(records.now()))
    record.write()
    print(f"Accepted {args.number}: the receipt checks out and {len(names)} claim(s) are reported passed.")
    for note in read_notes:
        print(f"note: {note}")
    for quote in proof.get("quotes", []):
        print(f"{quote}. {implement.IF_NOTHING_RAN}")
    heard = judge.get("judge")
    if said.get("screen") and (not heard or heard.get("owed")):
        print(flow_screen.unanswered(ctx, record, args.number, said["screen"], path, heard))
    if ticket:
        lowered = flow_lowered.lines(ctx, record, ctx.worktree(), said["start"], proof["commit"], own=proof["commits"])
        for line in flow_lowered.told(record, lowered):
            print(line)
        rows = flow_criteria.unproven(answers)
        if rows:
            print("Not shown by this return. If that will not do, send the work back now:")
        for number, text, kind, why in rows:
            print(ctx.vc.shown(f"- {kind}, C{number} {text}: {why}"))
        print_ticket(ctx, record, args.number, ticket)
    show.compact_now()
    return 0


def accept_ticket(ctx, record, args, said, path, latest, answers, rules):
    """Tie the return to implement: its runs, its commit and its review, for the ticket as the brief named it."""
    name, number = said["ticket"], args.number
    step = record.current()[0]
    rules.check("accept-step", step == "implement", f"the current step is {step}; tickets are accepted at implement",
                flow_tickets.to_implement(ctx, record))
    here = name in flow_tickets.tickets(record)
    rules.check("accept-dropped", here and said in flow_tickets.briefs(record, name),
                f"the ticket {name} that {number} built was dropped" if here else f"ticket {name} was dropped", ctx.command())
    base = number.partition(".")[0]
    later = [e["id"] for e in flow_tickets.accepts(record, name) if e["id"].partition(".")[0] == base
             and int(e["id"].partition(".")[2] or 1) > int(number.partition(".")[2] or 1)]
    rules.check("accept-corrected", not later, f"{later[-1] if later else ''} corrected it and is accepted", ctx.command())
    still = (args.still or "").strip()
    rules.check("accept-still", args.still is None or (records.filled(still) and "\n" not in still),
                "--still needs one line of why this return covers the changed ticket",
                ctx.command(f'accept {number} --still "WHY"'))
    rules.stop()
    proof = flow_proof.collect(ctx, record, said, path, latest, args.findings, answers, rules)
    now = flow_tickets.tickets(record)[name]["digest"]
    return {"ticket": name, "digest": said["digest"], **({"still": now, "covered": still} if still else {}), **proof}


def print_ticket(ctx, record, number, name):
    stands = flow_tickets.standing(record)
    print(f"{len(flow_tickets.accepted(record))} of {len(stands)} tickets are accepted.")
    if stands[name][0] == "changed":
        print(f"ticket {name} changed after this brief was written, so it stays open: brief the change, or, when this "
              f"return covers it, " + ctx.command(f'accept {number} --still "WHY"'))
    print(show.view(ctx, record))
