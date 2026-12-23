"""`done`: check the step's evidence, record the reads, tick the step and open the next."""
from __future__ import annotations

import flow_kinds
import flow_record as records
from flow_commands import show

NAME = "done"
ORDER = 2
HELP = "close the current step on its evidence"
BOUNDARIES = ("continue", "clear", "handoff", "subagent", "compact")


def add_arguments(parser):
    parser.add_argument("step", nargs="?", help="the step you mean to close; refused when it is not the current one")
    parser.add_argument("--read", action="append", default=[], help="skills you loaded, comma separated")
    parser.add_argument("--boundary", help="override the step's default: " + ", ".join(BOUNDARIES))
    parser.add_argument("--reason", help="why --boundary differs")
    for kind in flow_kinds.load().values():
        kind.add_arguments(parser)


def run(ctx, args):
    record = ctx.open_record()
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    kinds = flow_kinds.load()
    step, row = record.current()
    rules = records.Rules()
    look = ctx.command()
    rules.check("step-order", args.step in (None, step), f"the current step is {step}, not {args.step}", look)
    rules.check("branch-first", step != "branch", "record Ask Matt's branch before the next step",
                ctx.command('branch no --reason "WHY"'))
    rules.stop()
    kind = kinds.get(row.evidence) if row else None
    rules.check("kind-known", kind is not None, f"this version of flow cannot close step {step}", look)
    rules.stop()
    for other in kinds.values():
        for flag in other.FLAGS:
            if flag not in kind.FLAGS:
                rules.check("wrong-evidence", getattr(args, flag) is None,
                            f"--{flag.replace('_', '-')} is {other.NAME} evidence; step {step} takes {kind.NAME} "
                            "evidence", look)
    rules.check("boundary-option", args.boundary is None or args.boundary in (*BOUNDARIES, row.boundary),
                f"--boundary is one of {', '.join(BOUNDARIES)}", look)
    rules.check("boundary-reason", args.boundary is None or (args.reason or "").strip(),
                "--boundary needs --reason", look)
    when = records.now()
    read = [n.strip() for v in args.read for n in v.split(",") if n.strip()]
    for name in read:
        rules.check("read-known", ctx.skill_path(name).is_file(), f"no skill '{name}' in ~/.agents/skills",
                    ctx.command("load NAME"))
    rules.stop()
    for name in read:
        record.record_read(name, "read by the harness skill tool, reported to flow", when)
    missing = record.missing_reads(row)
    rules.check("step-reads", not missing, f"step {step} needs the read of {', '.join(missing)}",
                f"load ({'; '.join(ctx.command('load ' + n) for n in missing)}) or add --read {','.join(missing)}")
    rules.stop()
    record.start_step(step, when, "flow closed the step")
    entry = kind.collect(ctx, record, args, rules)
    rules.stop()
    record.log(step=step, event="evidence", by=record.value("Executor"), at=records.log_stamp(records.now()), **entry)
    boundary = args.boundary or row.boundary
    record.log(step=step, event="boundary", value=boundary, reason=args.reason or "default")
    record.tick(step)
    opened = records.now()
    record.log(event="opened", step=record.current()[0], at=records.log_stamp(opened))
    record.settle(opened)
    errors = record.gate()
    if errors:
        flags = kind.hint(ctx, record)[1]
        raise records.Refused(record.refusals(errors, "correct the evidence, then " + ctx.command(f"done {step} {flags}")))
    record.write()
    print(f"Closed {step}. Boundary: {boundary}.")
    print(show.view(ctx, record))
    return 0
