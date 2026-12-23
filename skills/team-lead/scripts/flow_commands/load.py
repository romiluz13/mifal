"""`load`: print a skill's whole body and record the read."""
from __future__ import annotations

import hashlib
import sys

import flow_record as records

NAME = "load"
ORDER = 3
HELP = "print a skill body and record the read (for agents with no skill tool)"


def add_arguments(parser):
    parser.add_argument("skill")


def run(ctx, args):
    body = ctx.skill_path(args.skill)
    rules = records.Rules()
    rules.check("skill-known", "/" not in args.skill and body.is_file(), f"no skill '{args.skill}' in ~/.agents/skills",
                "ls ~/.agents/skills")
    rules.stop()
    data = body.read_bytes()
    data.decode("utf-8")
    footer = f"-- end of body {body.resolve()} | sha256:{hashlib.sha256(data).hexdigest()} bytes:{len(data)} --"
    sys.stdout.flush()
    sys.stdout.buffer.write(data + f"\n{ctx.vc.shown(footer)}\n".encode("utf-8"))
    sys.stdout.flush()
    path = ctx.path()
    record = ctx.record() if path else None
    if record is None or not record.is_flow():
        print(f"Not recorded: no open record. Pass --read {args.skill} to start.")
        return 0
    held = set(record.gate())
    when = records.now()
    record.record_read(args.skill, "printed by flow load", when)
    record.settle(when)
    new = [e for e in record.gate() if e not in held]
    if new:
        raise records.Refused(record.refusals(new))
    record.write()
    print(f"Recorded the read of {args.skill}. Next: {ctx.command()}")
    return 0
