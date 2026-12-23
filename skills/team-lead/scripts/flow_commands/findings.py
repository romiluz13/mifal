"""`findings`: take in a review's findings while the tree is the commit they reviewed."""
from __future__ import annotations

import flow_record as records
from flow_commands import show
from flow_kinds import review

NAME = "findings"
ORDER = 5
HELP = "receive a review's findings file, to be ruled finding by finding"


def add_arguments(parser):
    parser.add_argument("file")


def run(ctx, args):
    record = ctx.open_record()
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    rules = records.Rules()
    step, row = record.current()
    rules.check("findings-step", step in ("review", "retro"), f"the current step is {step}, not review",
                ctx.command())
    rules.stop()
    if step == "retro":
        rules.check("findings-reopen", review.stale(ctx, record) is not None,
                    "the delivered content is the reviewed one, so there is nothing to look at", ctx.command())
        rules.stop()
        record.reopen("review")
        step, row = record.current()
    for name in record.missing_reads(row):
        rules.check("step-reads", False, f"step review needs the read of {name}", ctx.command(f"load {name}"))
    rules.stop()
    review.receive(ctx, record, args.file, rules)
    rules.stop()
    errors = record.gate()
    if errors:
        raise records.Refused(record.refusals(errors))
    record.write()
    print(show.view(ctx, record))
    return 0
