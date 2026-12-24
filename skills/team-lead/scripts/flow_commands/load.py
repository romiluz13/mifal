"""`load`: print a skill's whole body and record the read."""
from __future__ import annotations

import flow_record as records

NAME = "load"
ORDER = 3
HELP = "print a skill body and record the read (for agents with no skill tool)"


def add_arguments(parser):
    parser.add_argument("skill")
    parser.add_argument("--have", action="store_true",
                        help="your skill tool already returned this body: record the read, print nothing")


def run(ctx, args):
    body = ctx.skill_path(args.skill)
    rules = records.Rules()
    rules.check("skill-known", "/" not in args.skill and body.is_file(), f"no skill '{args.skill}' in ~/.agents/skills",
                "ls ~/.agents/skills")
    rules.stop()
    path = ctx.path()
    record = ctx.record() if path else None
    open_record = record is not None and record.is_flow() and not record.closed()
    rules.check("tracker", not open_record or args.skill not in records.TRACKER_STEPS or not ctx.tracker_missing(),
                f"{args.skill} publishes to the issue tracker and {records.TRACKER} does not say which",
                ctx.tracker_fix())
    rules.stop()
    if not args.have:
        data = body.read_bytes()
        data.decode("utf-8")
        ctx.vc.write_body(body.resolve(), data)
    if record is None or not record.is_flow():
        print(f"Not recorded: no open record. Pass --read {args.skill} to start.")
        return 0
    held = set(record.gate())
    when = records.now()
    how = "read by the harness skill tool, reported to flow" if args.have else "printed by flow load"
    record.record_read(args.skill, how, when)
    record.settle(when)
    new = [e for e in record.gate() if e not in held]
    if new:
        raise records.Refused(record.refusals(new))
    record.write()
    print(f"Recorded the read of {args.skill}. Next: {ctx.command()}")
    return 0
