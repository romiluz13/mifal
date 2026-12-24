"""Hypothesis: the ranked hypotheses, and one question: is the fix hard to reverse? A yes is not the agent's alone."""
from __future__ import annotations

import re
from pathlib import Path

import flow_record as records
from flow_kinds import file, grilling, implement, reproduce

NAME = "hypothesis"
FLAGS = ("file", "minimised", "hard_to_reverse", "plan", "quote", "source")


def ranked(path):
    """The numbered lines of the file, in its order."""
    return [line.strip() for line in Path(path).read_text(encoding="utf-8").splitlines()
            if re.match(r"\s{0,3}\d+[.)]\s+\S", line)]


def smallest(ctx, record, value, rules):
    """The run of the minimised case: reproduce's own when nothing could be cut from it, or a later one."""
    again = implement.run_hint(ctx, record, "small")
    loaded = implement.load(ctx, value, "minimised", rules, again)
    rules.stop()
    target, run = loaded
    digest = records.sha256_file(target)
    bug = record.evidence().get("reproduce") or {}
    implement.same_repository(ctx, record, Path(run["repo"]).resolve(), rules, again)
    rules.check("minimised-fails", run["outcome"] != "passed", "--minimised passed; it must still fail on this bug",
                again)
    rules.check("minimised-used", digest in bug.get("runs", []) or digest not in record.used_runs(),
                "--minimised already served another step", again)
    since = record.opened("reproduce")
    rules.check("minimised-fresh", since is None or records.log_time(run["startedAt"]) > since,
                "--minimised ran before the reproduce step opened", again)
    rules.stop()
    return str(target), digest, " ".join(run["argv"])


def add_arguments(parser):
    parser.add_argument("--minimised", help="hypothesis: the failing run record of the smallest case; reproduce's own "
                                            "when nothing could be cut from it")
    parser.add_argument("--hard-to-reverse", help="hypothesis: is the fix you expect hard to reverse, yes or no; a yes "
                                                  "needs --plan, or the human's --quote and --source")


def hint(ctx, record):
    bug = record.evidence().get("reproduce")
    same = f"{ctx.typed(Path(bug['files'][0][0]))} if nothing can be cut from it, or " if bug else ""
    return ("a file with 3 to 5 ranked hypotheses, numbered, each with what it predicts; the run of the smallest case "
            f"that still fails (--minimised: {same}{implement.run_hint(ctx, record, 'small')}); and is the fix you expect hard to "
            "reverse? A yes also needs a grilled plan (--plan FILE) or the human's words (--quote \"WORDS\" --source "
            "WHERE)", "--file FILE --minimised FILE --hard-to-reverse YES-OR-NO")


def collect(ctx, record, args, rules):
    fix = ctx.command("done hypothesis --file FILE --minimised FILE --hard-to-reverse YES-OR-NO")
    settle = ctx.command("done hypothesis --file FILE --minimised FILE --hard-to-reverse yes --plan FILE") + \
        " (or --quote \"WORDS\" --source WHERE)"
    rules.check("hypothesis-file", args.file is not None, "hypothesis needs --file, the ranked hypotheses", fix)
    rules.check("hypothesis-minimised", args.minimised is not None, "hypothesis needs --minimised, the run of the "
                "smallest case that still fails", fix)
    rules.check("hypothesis-asked", args.hard_to_reverse in ("yes", "no"),
                "is the fix you expect hard to reverse? Answer --hard-to-reverse yes or no", fix)
    rules.stop()
    hard = args.hard_to_reverse == "yes"
    chosen = [n for n in ("plan", "quote") if getattr(args, n) is not None]
    rules.check("hypothesis-hard", not hard or len(chosen) == 1,
                "a fix that is hard to reverse is decided by a griller or the human", settle)
    rules.check("hypothesis-easy", hard or not chosen and args.source is None,
                "--plan and --quote settle a fix that is hard to reverse; this one is said to be easy", fix)
    if chosen == ["quote"]:
        grilling.owe_reads(ctx, record, rules)
    rules.stop()
    small, digest, command = smallest(ctx, record, args.minimised, rules)
    entry = file.close(ctx, record, "file", args.file, rules, fix)
    guesses = ranked(entry["files"][0][0])
    rules.check("hypothesis-ranked", 3 <= len(guesses) <= 5, f"the file ranks {len(guesses)} hypotheses in numbered "
                "lines ('1. If X is the cause, then ...'); it takes 3 to 5", fix)
    rules.stop()
    entry["files"].append([small, digest])
    grilled = None
    if hard:
        grilled = grilling.close(ctx, record, chosen[0], getattr(args, chosen[0]), args.source, rules, settle)
        entry["files"] += grilled["files"]
    said = f"hard to reverse, settled by {'a grilled plan' if chosen == ['plan'] else 'the human'}" if hard else \
        "easy to reverse, as the agent judged"
    return {**entry, "kind": NAME, "minimised": command, "ranked": guesses,
            "tell": ["Show the human the ranked list now; they may rank it again at once. Go on if nobody answers."],
            "hard": hard, "grilled": grilled, "covers": f"{entry['covers']}; the fix is {said}"}


def verify(ctx, record, entry, rules):
    if entry["hard"]:
        grilling.verify(ctx, record, entry["grilled"], rules)


def undo(ctx, record, entry):
    grilling.settle_line(record)
