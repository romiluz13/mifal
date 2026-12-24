"""`route`: go on as another Ask Matt route. The steps both routes begin with stay closed; the rest is history."""
from __future__ import annotations

import flow_kinds.grilling as grilling
import flow_looked
import flow_record as records
import flow_route
import flow_tickets
from flow_commands import show

NAME = "route"
ORDER = 9
HELP = "change the route, keeping the steps both begin with"


def add_arguments(parser):
    parser.add_argument("route")
    parser.add_argument("--reason", help="why the work is of another kind")
    flow_route.add_arguments(parser)


def shared(record, rows, before):
    """{step of the new route: its evidence} as far as both routes begin alike. An interview is the same interview
    under either route's name for it."""
    closed, kept = record.evidence(), {}
    grilled = next((s for s, row in before.items() if row.evidence == grilling.NAME and s in closed), None)
    for row in rows:
        old = row.step if row.step in before else grilled if row.evidence == grilling.NAME else None
        if old not in closed or before[old].evidence != row.evidence or row.step == "review":
            break
        kept[row.step] = closed[old]
    return kept


def run(ctx, args):
    record = ctx.open_record()
    held = set(record.gate())
    rules, look = records.Rules(), ctx.command()
    was, mode = record.route(), record.value("Mode") or None

    def fix(route):
        return ctx.command(f'route {route} --reason "WHY"{flow_route.flags(route)}')

    rules.check("route-same", (args.route, args.mode) != (was, mode) or args.route == "review",
                f"the route is already {was}", look)
    rules.stop()
    flow_route.check(ctx, args, rules, fix)
    rules.check("route-reason", records.filled(args.reason) and "\n" not in args.reason, "route needs --reason, one line",
                fix(args.route))
    rules.stop()
    made = record.evidence().get(record.work_step()) or {}
    first = flow_looked.first_start(record)
    base = "COMMIT" if first.startswith("sha256:") else first[:12]
    here = "go on with this build: " + look if was == "build" else fix("build")
    if args.route not in (*records.WORK_STEPS, "review") and made.get("trees"):
        found = flow_looked.unlooked(ctx, record) or {"delivered": [], "tickets": []}
        left = [f"{what} {flow_tickets.some(dict.fromkeys(n for _, files in found[key] for n in files))}{how}"
                for key, what, how in (("delivered", "nobody reviewed", ""),
                                       ("tickets", "review saw", " ticket by ticket, not as a whole")) if found[key]]
        review = "; or, only to look at it: " + ctx.command(f'route review --base {base} --reason "WHY"')
        rules.check("route-code", False, f"{record.work_step()} closed on committed code, and a record of route "
                    f"{args.route} " + ("would end with it while " + ", and ".join(left) if left else
                                        "ends on something else; its review has closed, so finish it first"),
                    here + review * bool(left) + "; or " + ctx.command('stop --reason "WHY"'))
    rules.stop()
    before, closed = {row.step: row for row in record.steps()}, record.evidence()
    probe = records.Record(ctx, record.path, record.text)
    probe.unset("Route decision")
    probe.set("Route", args.route)
    probe.set("Mode", args.mode) if args.mode else probe.unset("Mode")
    rows = probe.steps()
    kept = shared(record, rows, before)
    if args.route == was:
        kept = {name: entry for name, entry in kept.items() if name == "scope" and entry["kind"] == "start"}
    moved = [name for name in kept if name not in closed]
    late = flow_route.drop(ctx, record, [s for s in closed if s not in kept], True)
    # The human's words were about other work.
    uncut = [row.step for row in before.values() if record.is_cut(row.step)]
    record.unset("Cut")
    record.unset("Route decision")
    record.set("Route", args.route)
    record.set("Start", record.at_start().get("first") or record.value("Start"))
    record.log(event="route", **{"from": was}, to=args.route, reason=args.reason.strip(), mode=args.mode,
               uncut=uncut, at=records.log_stamp(records.now()))
    flow_route.begin(ctx, record, args)
    for name in moved:
        record.log(**{**kept[name], "step": name, "event": "evidence"})
    if record.goal_is_scope() and "scope" not in record.evidence():
        record.close("scope", records.GOAL_EVIDENCE)
    grilling.settle_line(record)
    record.set_checklist(record.step_names(), set(record.evidence()))
    record.advance()
    errors = [e for e in record.gate() if e not in held]
    if errors:
        raise records.Refused(record.refusals(errors))
    record.write()
    for write in late:
        write()
    if uncut:
        here = record.step_names()
        again = [ctx.command(f'cut {step} --quote "WORDS" --source WHERE') for step in uncut if step in here]
        gone = [step for step in uncut if step not in here]
        print(f"The cut of {', '.join(uncut)} was said on the {was} route, so it is dropped."
              + (" If the human means it here too: " + "; ".join(again) + "." if again else "")
              + (f" This route has no step {', '.join(gone)}." if gone else ""))
    print(show.view(ctx, record))
    return 0
