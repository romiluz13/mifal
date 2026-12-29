"""`findings`: take in a review's findings while the tree is the commit they reviewed."""
from __future__ import annotations

import flow_place
import flow_record as records
import flow_screen
from flow_commands import show
from flow_kinds import review

NAME = "findings"
ORDER = 5
HELP = "receive a review's findings file, to be ruled finding by finding"


def add_arguments(parser):
    parser.add_argument("file")
    parser.add_argument("--here", action="store_true", help="judge the checkout you stand in from now on")


def run(ctx, args):
    record = ctx.open_record()
    moved = flow_place.settle(ctx, record)
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    rules = records.Rules()
    step, row = record.current()
    after = record.past_review(step)
    rules.check("findings-step", step == "review" or after, f"the current step is {step}, not review",
                ctx.command())
    rules.stop()
    if args.here:
        moved = flow_place.here(ctx, record, rules) or moved
    if after:
        # A verdict on a screen may arrive after the review closed on the same content.
        rules.check("findings-reopen", review.stale(ctx, record) is not None or flow_screen.verdict_in(ctx, args.file),
                    "the delivered content is the reviewed one, so there is nothing to look at", ctx.command())
        rules.stop()
        names = [r.step for r in record.steps()]
        for later in names[names.index("review"):]:
            if later in record.evidence():
                record.reopen(later)
        step, row = record.current()
    for name in record.missing_reads(row):
        rules.check("step-reads", False, f"step review needs the read of {name}", ctx.command(f"load {name}"))
    rules.stop()
    review.keep(ctx, record, args.file, rules)
    if moved:
        print(moved)
    print(show.view(ctx, record))
    return 0
