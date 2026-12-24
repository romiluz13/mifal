"""Hypothesis: the ranked hypotheses, and one question: is the fix hard to reverse? A yes is not the agent's alone."""
from __future__ import annotations

import flow_record as records
from flow_kinds import file, grilling

NAME = "hypothesis"
FLAGS = ("file", "hard_to_reverse", "plan", "quote", "source")


def add_arguments(parser):
    parser.add_argument("--hard-to-reverse", help="hypothesis: is the fix you expect hard to reverse, yes or no; a yes "
                                                  "needs --plan, or the human's --quote and --source")


def hint(ctx, record):
    return ("a file with 3 to 5 ranked hypotheses, each with what it predicts; and is the fix you expect hard to "
            "reverse? A yes also needs a grilled plan (--plan FILE) or the human's words (--quote \"WORDS\" --source "
            "WHERE)", "--file FILE --hard-to-reverse YES-OR-NO")


def collect(ctx, record, args, rules):
    fix = ctx.command("done hypothesis --file FILE --hard-to-reverse YES-OR-NO")
    settle = ctx.command("done hypothesis --file FILE --hard-to-reverse yes --plan FILE") + \
        " (or --quote \"WORDS\" --source WHERE)"
    rules.check("hypothesis-file", args.file is not None, "hypothesis needs --file, the ranked hypotheses", fix)
    rules.check("hypothesis-asked", args.hard_to_reverse in ("yes", "no"),
                "is the fix you expect hard to reverse? Answer --hard-to-reverse yes or no", fix)
    rules.stop()
    hard = args.hard_to_reverse == "yes"
    chosen = [n for n in ("plan", "quote") if getattr(args, n) is not None]
    rules.check("hypothesis-hard", not hard or len(chosen) == 1,
                "a fix that is hard to reverse is decided by a griller or the human", settle)
    rules.check("hypothesis-easy", hard or not chosen and args.source is None,
                "--plan and --quote settle a fix that is hard to reverse; this one is said to be easy", fix)
    rules.stop()
    entry = file.close(ctx, record, "file", args.file, rules, fix)
    grilled = None
    if hard:
        grilled = grilling.close(ctx, record, chosen[0], getattr(args, chosen[0]), args.source, rules, settle)
        entry["files"] += grilled["files"]
    said = f"hard to reverse, settled by {'a grilled plan' if chosen == ['plan'] else 'the human'}" if hard else \
        "easy to reverse, as the agent judged"
    return {**entry, "kind": NAME, "hard": hard, "grilled": grilled, "covers": f"{entry['covers']}; the fix is {said}"}


def verify(ctx, record, entry, rules):
    if entry["hard"]:
        grilling.verify(ctx, record, entry["grilled"], rules)


def undo(ctx, record, entry):
    grilling.settle_line(record)
