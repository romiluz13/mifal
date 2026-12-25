"""Verify the claim of an issue before anyone is asked about it: confirmed, failed, or too little to tell."""
from __future__ import annotations

import flow_record as records
from flow_kinds import file, implement

NAME = "verify-claim"
FLAGS = ("claim", "run", "source", "note")
VERDICTS = ("confirmed", "failed", "insufficient")


def add_arguments(parser):
    parser.add_argument("--claim", help="triage: what checking the issue's claim showed, " + ", ".join(VERDICTS))


def hint(ctx, record):
    return (f"what the issue claims, tried or traced: --claim {' or '.join(VERDICTS[:2])} with a run of this step "
            f"(--run; {implement.run_hint(ctx, record, 'NAME')}) or the code that shows it (--source PATH:LINE); "
            "--claim insufficient with --note \"WHAT\" is missing", "--claim VERDICT --source WHERE")


def collect(ctx, record, args, rules):
    step = record.current()[0]
    fix = ctx.command(f"done {step} --claim VERDICT --source WHERE")
    rules.check("claim-verdict", args.claim in VERDICTS, f"--claim is one of {', '.join(VERDICTS)}", fix)
    rules.stop()
    chosen = [n for n in ("run", "source", "note") if getattr(args, n) is not None]
    if args.claim == "insufficient":
        note = (args.note or "").strip()
        rules.check("claim-missing", chosen == ["note"] and records.filled(note) and "\n" not in note,
                    "--claim insufficient needs --note alone: what is missing",
                    ctx.command(f"done {step} --claim insufficient --note \"WHAT\""))
        rules.stop()
        return {"kind": NAME, "form": "note", "files": [], "proof": note, "covers": f"insufficient: {note}"}
    rules.check("claim-shown", len(chosen) == 1 and chosen[0] != "note",
                f"--claim {args.claim} needs a --run or a --source that shows it", fix)
    rules.stop()
    entry = file.close(ctx, record, chosen[0], getattr(args, chosen[0]), rules, fix)
    return {**entry, "kind": NAME, "covers": f"{args.claim}: {entry['covers']}"}


def verify(ctx, record, entry, rules):
    rules.check("claim-shape", bool(entry["files"]) or entry["form"] != "run",
                "the verify-claim evidence lost its run", "restore the record")
