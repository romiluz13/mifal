"""Diagnose: the bug's own command passing, a regression test red then green or why no seam holds one, and the
repository's check after the commit. Or a diagnosis alone, which leaves the repository as it was."""
from __future__ import annotations

import re
from pathlib import Path

import flow_place
import flow_record as records
import flow_red
from flow_kinds import implement, reproduce

NAME = "diagnose"
FLAGS = ("loop", "red", "green", "no_seam", "check", "failed_before", "diagnosis_only", "cause")
ONLY = "n/a: diagnosis-only: "
CAUSE = " --cause NUMBER"


def add_arguments(parser):
    parser.add_argument("--loop", help="debug: a run record of the command that reproduced the bug, now passing")
    parser.add_argument("--no-seam", help="diagnose: why no test at a good seam can hold the fix")
    parser.add_argument("--diagnosis-only", help="diagnose: why nothing is fixed here")
    parser.add_argument("--cause", help="diagnose: the number of the ranked hypothesis that was right, or 'none: WHAT' "
                                        "it was instead")


def names(ctx, record, *wanted):
    return " ".join(f"--{n} {ctx.typed(record.runs() / implement.free(record, n))}" for n in wanted) + CAUSE


def cause(record, value, rules, fix):
    """The hypothesis that turned out right, in the words of the ranked list or, when it was none of them, new ones."""
    ranked = (record.evidence().get("hypothesis") or {}).get("ranked") or []
    value = (value or "").strip()
    word, _, what = value.partition(":")
    if re.fullmatch(r"[1-9][0-9]?", value) and int(value) <= len(ranked):
        return "Cause found: " + ranked[int(value) - 1]
    rules.check("diagnose-cause", word.strip().casefold() == "none" and records.filled(what) and "\n" not in what,
                f"--cause names what turned out right: a number from 1 to {len(ranked)} in your ranked list, or "
                "'none: WHAT' when it was none of them" if ranked else "--cause names what turned out right: 'none: WHAT', "
                "since nothing was ranked", fix)
    return f"Cause found{', none of the ranked' * bool(ranked)}: {what.strip()}"


def commands(ctx, record):
    owed = (f"runs, each a new file ({implement.run_hint(ctx, record, 'NAME')}): the bug's command passing (loop), a "
            "regression test failing then passing (red, green), and the repository's check after the commit. If the "
            "test is the bug's command, leave --loop out. --cause is the number of the ranked hypothesis that was right, "
            "or 'none: WHAT'; the commit message says it too")
    read = "tdd" in record.read_names()
    lines = ["Next: " + ctx.command("done diagnose " + names(ctx, record, "loop", "red", "green", "check"))] if read \
        else ["Next: " + ctx.command("load tdd") + " (before the regression test)"]
    lines.append("or, with no test possible: " + ctx.command(
        "done diagnose " + names(ctx, record, "loop", "check") + " --no-seam \"WHY\""))
    lines.append("or, fixing nothing: " + ctx.command("done diagnose --diagnosis-only \"WHY\"" + CAUSE))
    return owed, lines


def hint(ctx, record):
    return "", names(ctx, record, "loop", "red", "green", "check")


def probes(ctx, record, repo, trees):
    """The files where a line this work added still holds a tagged debug log, as diagnosing-bugs tags them."""
    found = []
    for name in flow_place.differing(ctx, record, repo, *trees):
        shown = ctx.tool.git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "-U0",
                             *trees, "--", f":(top,literal){name}")
        added = (line for line in shown.split(b"\n") if line.startswith(b"+") and not line.startswith(b"+++ "))
        if any(re.search(rb"\[DEBUG-(?!\.\.\.\])", line) for line in added):
            found.append(name)
    return found


def only(ctx, record, why, found, rules):
    """A diagnosis delivers no code: this checkout reads as it did at the start. What was committed elsewhere since
    then the report names."""
    repo = ctx.worktree()
    rules.check("only-why", records.filled(why) and "\n" not in why, "--diagnosis-only needs your reason",
                ctx.command("done diagnose --diagnosis-only \"WHY\"" + CAUSE))
    rules.check("only-git", repo is not None and ctx.head(repo) is not None, "a diagnosis is closed in its repository",
                ctx.command())
    rules.stop()
    implement.same_repository(ctx, record, repo, rules, "stand in the repository the record started in, then "
                              + ctx.command())
    rules.stop()
    head, start, folder = ctx.head(repo), record.value("Start"), flow_place.record_folder(ctx, record, repo)
    changed = [n for n in implement.loose_files(ctx, record, repo) if flow_place.outside(n, folder)]
    if not start.startswith("sha256:"):
        changed += flow_place.differing(ctx, record, repo, start, head)
    else:
        trees = implement.trees_of(ctx, record, repo, head)
        changed += ["what was committed since the start"] if not trees or trees[0] != trees[1] else []
    look = "" if start.startswith("sha256:") else \
        "; or, if that is committed and not yours to fix: " \
        + ctx.command(f"route review --base {start[:12]} --reason \"WHY\"")
    rules.check("only-unchanged", not changed, f"the repository changed since the start ({', '.join(changed[:5])}), so "
                "this is more than a diagnosis", "take your probes out, or close it as a fix: "
                + ctx.command("done diagnose --loop FILE --red FILE --green FILE --check FILE" + CAUSE) + look)
    rules.stop()
    record.set("Retro", ONLY + why.strip())
    record.set_checklist(record.step_names(), set(record.evidence()))
    return {"kind": NAME, "only": why.strip(), "cause": found, "files": [], "repo": str(repo),
            "covers": f"diagnosis only: {records.tilde(repo)} at {head[:12]} reads as at the start; {why.strip()}"}


def collect(ctx, record, args, rules):
    fixes = [n for n in FLAGS[:-2] if getattr(args, n) is not None]
    again = implement.run_hint(ctx, record, "NEW-NAME")
    fix = ctx.command("done diagnose --loop FILE --red FILE --green FILE --check FILE" + CAUSE)
    if args.diagnosis_only is not None:
        rules.check("only-alone", not fixes, "--diagnosis-only cannot go with evidence of a fix", fix)
        found = cause(record, args.cause, rules, ctx.command("done diagnose --diagnosis-only \"WHY\"" + CAUSE))
        rules.stop()
        return only(ctx, record, args.diagnosis_only, found, rules)
    why = (args.no_seam or "").strip()
    rules.check("diagnose-test", bool(args.red and args.green) if args.no_seam is None else
                records.filled(why) and args.red is args.green is None,
                "the fix needs a regression test, --red then --green, or --no-seam with your reason", fix)
    rules.check("diagnose-check", bool(args.check), "the fix needs --check, the repository's own check after the commit",
                fix)
    found = cause(record, args.cause, rules, fix)
    rules.stop()
    loaded = {n: implement.load(ctx, getattr(args, n), n, rules, again)
              for n in ("check", "loop", "red", "green") if getattr(args, n) is not None}
    old = implement.load(ctx, args.failed_before, "failed-before", rules, again) if args.failed_before else None
    rules.stop()
    bug = reproduce.seen(ctx, record, rules, ctx.command())
    if bug:
        name = "loop" if "loop" in loaded else "green"
        same = name in loaded and reproduce.command(loaded[name][1]) == reproduce.command(bug)
        rules.check("loop-same", same, "no run shows the command that reproduced the bug passing: "
                    f"`{' '.join(bug['argv'])[:120]}`", again + ", then --loop with it")
        if same:
            run = loaded[name][1]
            rules.check("loop-passes", run["outcome"] == "passed", f"--{name} {run['outcome']}; the bug is still there",
                        again)
            repo = Path(run["repo"]).resolve()
            rules.check("loop-other-content", flow_place.seen(ctx, record, repo, run["before"])
                        != flow_place.seen(ctx, record, repo, bug["before"]),
                        f"--{name} ran on the content the bug was seen on, so no change made it pass", again)
    if "red" in loaded:
        rules.check("tdd-read", "tdd" in record.read_names(), "a regression test needs the read of tdd",
                    ctx.command("load tdd"))
    rules.stop()
    # The bug's own command is no test written first, as long as it fails on what it failed on when it showed the bug.
    own = bool(bug) and "red" in loaded and reproduce.command(loaded["red"][1]) == reproduce.command(bug) \
        and flow_red.fault(ctx.vc, loaded["red"][1], bug=True)[1] == flow_red.fault(ctx.vc, bug, bug=True)[1]
    entry = implement.prove(ctx, record, loaded, why, rules, again, old=old, bug=own)
    said = (record.evidence().get(reproduce.NAME) or {}).get("notes", [])
    entry["notes"] = [n for n in entry["notes"] if n not in said]
    left = probes(ctx, record, entry["repo"], entry["trees"])
    rules.check("diagnose-probes", not left, f"lines this fix added still hold a [DEBUG-...] tag, in "
                f"{', '.join(left[:5])}", "take them out, commit, then " + again + ", then --check with it")
    rules.stop()
    if why:
        entry["notes"].append(f"no regression test holds the fix: {why}; improve-codebase-architecture looks for the "
                              "missing seam")
    return {**entry, "kind": NAME, "cause": found, "covers": entry["covers"],
            "tell": [f"Say it in the commit or pull request message too. {found}", *entry["tell"]]}


def verify(ctx, record, entry, rules):
    if entry.get("only"):
        rules.check("only-line", record.value("Retro") == ONLY + entry["only"],
                    "the Retro line no longer says why nothing was fixed", f"restore 'Retro: {ONLY}{entry['only']}'")
        return
    paths = entry.get("names", [])
    implement.verify_runs(ctx, record, entry, rules, sorted({"check"} | ({"loop"} & set(paths))
                                                            | (set() if entry.get("why") else {"green", "red"})))


def undo(ctx, record, entry):
    if entry.get("only"):
        record.unset("Retro")
