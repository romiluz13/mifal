"""`done`: check the step's evidence and reads, tick the step and open the next."""
from __future__ import annotations

import flow_kinds
import flow_place
import flow_record as records
import flow_report
from flow_commands import show
from flow_kinds import implement, review

NAME = "done"
ORDER = 2
HELP = "close the current step on its evidence"
FIVE = ("Ask Matt's five, first yes wins: the next step needs this session, or room for it is left in the window: "
        "continue; its context is disposable: clear; the work travels, or a side task forks off: handoff; it can run "
        "unattended: subagent; else: compact")
OPTIONS = FIVE + ". To record another: --boundary OPTION --reason \"WHY\" with `done`"
BOUNDARIES = ("continue", "clear", "handoff", "subagent", "compact")


def add_arguments(parser):
    parser.add_argument("step", nargs="?", help="the step you mean to close; refused when it is not the current one")
    parser.add_argument("--boundary", help="override the step's default: " + ", ".join(BOUNDARIES))
    parser.add_argument("--reason", help="why --boundary differs; with --here alone, where the work is")
    parser.add_argument("--here", action="store_true",
                        help="judge the checkout you stand in from now on; alone, only that")
    for kind in flow_kinds.load().values():
        kind.add_arguments(parser)


def ends_phase(record, step):
    """Whether one of Ask Matt's phases ends with `step`: the interview with its spec and tickets, the change, the
    review. The interview of a build whose branch is still open ends with `branch no`."""
    return step in ("to-tickets", "implement", "diagnose", "review") or (record.route(), step) == ("plan", "plan") \
        or step == "grilling" and record.branch() == "no"


def run(ctx, args):
    record = ctx.open_record()
    moved = flow_place.settle(ctx, record)
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    kinds = flow_kinds.load()
    if args.here:
        rules = records.Rules()
        moved = flow_place.here(ctx, record, rules, None if args.boundary else args.reason) or moved
        alone = args.step is None and all(getattr(args, flag) is None for kind in kinds.values() for flag in kind.FLAGS)
        if alone:
            record.write()
            print(moved + "\n" * bool(moved) + show.view(ctx, record))
            return 0
    step, row = record.current()
    rules = records.Rules()
    look = ctx.command()
    rules.check("step-order", args.step in (None, step), f"the current step is {step}, not {args.step}", look)
    rules.check("branch-first", step != "branch", "record Ask Matt's branch before the next step",
                ctx.command('branch no --reason "WHY"'))
    rules.stop()
    if step == "report":
        row = ctx.vc.Step(step, (), step, "accept", "continue", (), "")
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
    rules.check("tracker", step not in records.TRACKER_STEPS or not ctx.tracker_missing(),
                f"{step} publishes to the issue tracker and {records.TRACKER} does not say which", ctx.tracker_fix())
    when = records.now()
    for name in record.missing_reads(row):
        rules.check("step-reads", False, f"step {step} needs the read of {name}", ctx.command(f"load {name}"))
    rules.stop()
    if record.past_review(step):
        review.hold(ctx, record, rules)
    if hasattr(kind, "take") and kind.take(ctx, record, args, rules) and moved:
        print(moved)
        moved = ""
    record.start_step(step, when, "flow closed the step")
    entry = kind.collect(ctx, record, args, rules)
    rules.stop()
    record.close(step, entry)
    boundary = args.boundary or row.boundary
    record.log(step=step, event="boundary", value=boundary, reason=args.reason or "default")
    if step in ("retro", "report"):
        return finish(ctx, record, step, entry, when)
    record.advance()
    errors = record.gate()
    if errors:
        flags = kind.hint(ctx, record)[1]
        raise records.Refused(record.refusals(errors, "correct the evidence, then " + ctx.command(f"done {step} {flags}")))
    record.write()
    if moved:
        print(moved)
    choice = "." if args.boundary else ", the default." + f" {OPTIONS}." * ends_phase(record, step)
    print(f"Closed {step}. Boundary: {boundary}{choice}")
    for note in [*entry.get("notes", []), *entry.get("tell", [])]:
        print(note)
    for quote in entry.get("quotes", []):
        print(f"{quote}. {implement.IF_NOTHING_RAN}")
    print(show.view(ctx, record))
    if ends_phase(record, step):
        show.compact_now()
    return 0


def finish(ctx, record, step, entry, when):
    """The last step closed: hold the record to the accept gate, write the report into it and close it."""
    record.set("Phase", "report")
    record.set("Next gate", "report")
    if record.work() and record.is_cut("review"):
        repo = flow_place.place(ctx, record)
        review.pin(ctx, record, repo, ctx.head(repo))
    lines = []

    def write_report():
        lines[:] = flow_report.report(ctx, record)
        record._replace_section("Report", [f"- {line.lstrip('- ')}" for line in lines])

    write_report()
    errors = record.gate("accept")
    if errors:
        flags = flow_kinds.load()[entry["kind"]].hint(ctx, record)[1]
        raise records.Refused(record.refusals(errors, "correct the evidence, then " + ctx.command(f"done {step} {flags}")))
    in_linked = flow_place.linked(ctx, record)
    where = flow_report.close(ctx, record, "finished", when, write_report)
    if in_linked:
        print("This is a linked worktree: removing it removes this record.")
    print(f"Closed {step}. Finished; the record is {records.tilde(where)}")
    print("\n".join(lines))
    return 0
