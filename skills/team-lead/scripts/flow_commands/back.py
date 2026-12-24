"""`back`: reopen a step and every later one. What closed them stays in the log as history and never counts again."""
from __future__ import annotations

import flow_place
import flow_record as records
import flow_route
from flow_commands import show

NAME = "back"
ORDER = 8
HELP = "reopen a step and the later ones; their old evidence is history"


def add_arguments(parser):
    parser.add_argument("step", help="a closed or cut step, or `branch`")
    parser.add_argument("--reason", help="why it has to be done again")


def run(ctx, args):
    record = ctx.open_record()
    # Not stopped by a refusal the record already holds: going back is the way out of evidence that is gone.
    held = set(record.gate())
    rules, look = records.Rules(), ctx.command()
    names = [row.step for row in record.steps()]
    build = record.route() == "build"
    rules.check("back-known", args.step in names or args.step == "branch" and build,
                f"this route has no step '{args.step}' now; its steps are {', '.join(names)}", look)
    rules.check("back-reason", records.filled(args.reason) and "\n" not in args.reason, "back needs --reason, one line",
                ctx.command(f'back {args.step} --reason "WHY"'))
    rules.stop()
    closed = record.evidence()
    cut = record.is_cut(args.step)
    open_ = args.step not in closed and not cut if args.step != "branch" else record.branch() is None
    rules.check("back-open", not open_, f"{args.step} is not closed, so there is nothing to go back to", look)
    rules.check("back-scope", args.step != "scope" or not record.goal_is_scope(),
                "scope is the goal and the claims, which a record keeps",
                ctx.command('stop --reason "WHY"') + ", then start again")
    rules.stop()
    if cut:
        record.uncut(args.step)
    if args.step == "branch":
        # A request that states the behaviour settles a small build only, so it goes with that choice.
        stated = closed.get("grilling", {}).get("form") == "stated"
        later = [n for n in names if n != "scope" and (stated or n != "grilling")]
        unbranch = True
    else:
        later = names[names.index(args.step):]
        unbranch = build and args.step == "grilling" and bool(record.logged("branch"))
    late = flow_route.drop(ctx, record, [n for n in later if n in closed], unbranch)
    if unbranch:
        record.unset("Route decision")
    record.log(event="back", to=args.step, reason=args.reason.strip(), undone=[n for n in later if n in closed],
               at=records.log_stamp(records.now()))
    record.set_checklist(record.step_names(), set(record.evidence()))
    record.advance()
    errors = [e for e in record.gate() if e not in held]
    if errors:
        raise records.Refused(record.refusals(errors))
    record.write()
    for write in late:
        write()
    flow_place.settle(ctx, record)
    print(show.view(ctx, record))
    return 0
