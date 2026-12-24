"""`cut`: take a step out in the human's own words. No agent cuts a step."""
from __future__ import annotations

import flow_kinds.grilling as grilling
import flow_place
import flow_record as records
import flow_route
import flow_words
from flow_commands import show

NAME = "cut"
ORDER = 7
HELP = "take a step out, in the human's own words"


def add_arguments(parser):
    parser.add_argument("step")
    parser.add_argument("--quote", help="the human's own words that cut it")
    parser.add_argument("--source", help="where they said it: a file, or the place in words")


def run(ctx, args):
    record = ctx.open_record()
    moved = flow_place.settle(ctx, record)
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    rules, look = records.Rules(), ctx.command()
    names = [row.step for row in record.steps()]
    rules.check("cut-fixed", args.step not in ("scope", "report", "branch"), f"{args.step} cannot be cut", look)
    rules.stop()
    rules.check("cut-known", args.step in names, f"this route has no step '{args.step}' now; its steps are "
                f"{', '.join(names)}", look)
    rules.check("cut-closed", args.step not in record.evidence(), f"{args.step} is already closed", look)
    rules.check("cut-twice", not record.is_cut(args.step), f"{args.step} is already cut", look)
    rules.stop()
    fix = ctx.command(f'cut {args.step} --quote "WORDS" --source WHERE')
    said = flow_words.heard(ctx, record, args.quote, args.source, rules, fix, f"cutting {args.step}")
    before = record.current()[0]
    record.add("Cut", f"{args.step} | {said['quote']} | {said['source']}")
    why = ctx.vc.cut_source_problem(said["quote"], said["source"], record.path, ctx.vc.regular_text)
    rules.check("cut-form", record.is_cut(args.step), why or "the words and the source must each say something", fix)
    rules.stop()
    record.log(event="cut", step=args.step, said=said, at=records.log_stamp(records.now()))
    if args.step == record.work_step():
        flow_route.stand_in(ctx, record)
    grilling.settle_line(record)
    record.set_checklist(record.step_names(), set(record.evidence()))
    if record.current()[0] != before:
        record.advance()
    else:
        record.settle(records.now())
    errors = record.gate()
    if errors:
        raise records.Refused(record.refusals(errors, fix))
    record.write()
    if moved:
        print(moved)
    print(f"Cut {args.step}, on the human's words {flow_words.NOTE}.")
    print(show.view(ctx, record))
    return 0
