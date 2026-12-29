"""`branch`: Ask Matt's multi-session branch, recorded before implementing."""
from __future__ import annotations

import flow_record as records
import flow_request
from flow_commands import show
from flow_commands.done import FIVE

NAME = "branch"
ORDER = 4
HELP = "record the multi-session branch"
BUILDERS = ("implement", "implement-spec")


def add_arguments(parser):
    parser.add_argument("answer", help="yes or no")
    parser.add_argument("--reason", help="no: why no spec and tickets are needed")
    parser.add_argument("--spec", help="yes: where the spec will be")
    parser.add_argument("--tickets", help="yes: where flow writes the tickets index")
    parser.add_argument("--builder", help="yes: implement or implement-spec")
    flow_request.add_arguments(parser)


def run(ctx, args):
    record = ctx.open_record()
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    rules = records.Rules()
    look = ctx.command()
    rules.check("branch-build", record.route() == "build", "only a build has this branch", look)
    rules.check("branch-once", record.branch() is None, "the branch is already recorded", look)
    rules.check("branch-grilled", record.current()[0] == "branch", "the branch is chosen after grilling closes", look)
    rules.stop()
    owed = flow_request.owed(record)
    yes = ctx.command("branch yes --spec FILE --tickets FILE --builder implement" + " --request FILE" * owed)
    no = ctx.command('branch no --reason "WHY"')
    rules.check("branch-answer", args.answer in ("yes", "no"), "the answer is yes or no", no)
    rules.stop()
    when = records.now()
    builder = None
    if args.answer == "no":
        reason = (args.reason or "").strip()
        rules.check("branch-reason", bool(reason) and not set(";\n") & set(reason)
                    and args.spec is args.tickets is args.builder is None, "no needs --reason alone, on one line and without a semicolon", no)
        rules.check("placeholder", reason != "WHY", "WHY stands for your reason", no)
        rules.stop()
        value = f"multi-session: no; reason: {reason}"
    else:
        rules.check("branch-outputs", bool(args.spec and args.tickets) and args.reason is None
                    and not set("|;\n") & set(args.spec + args.tickets), "yes needs --spec and --tickets", yes)
        rules.check("branch-builder", args.builder in BUILDERS, "yes needs --builder implement or implement-spec", yes)
        rules.check("placeholder", "FILE" not in (args.spec, args.tickets), "FILE stands for a path", yes)
        rules.check("branch-request", args.request or not owed, "no request is saved, and a build with a spec needs the "
                    "human's own words to compare it with, or --request \"none: WHY\"", yes)
        rules.stop()
        builder = args.builder
        value = f"multi-session: yes; spec: {(ctx.cwd / args.spec).resolve()}; tickets: {(ctx.cwd / args.tickets).resolve()}"
    copy = flow_request.take(ctx, record, args.request, rules, yes if owed else yes + " --request FILE") \
        if args.request else None
    record.set("Route decision", f"{value} at:{records.stamp(when)}")
    record.log(event="branch", answer=args.answer, builder=builder, at=records.log_stamp(when))
    record.set_checklist(record.step_names(), set(record.evidence()))
    record.advance()
    errors = record.gate()
    if errors:
        raise records.Refused(record.refusals(errors))
    flow_request.keep(copy)
    record.write()
    if args.answer == "no":
        print(f"The interview ends here. {FIVE}.")
    print(show.view(ctx, record))
    return 0
