"""Diagnose: the bug's own command passing, a regression test red then green or why no seam holds one, and the
repository's check after the commit. Or a diagnosis alone, which leaves the repository as it was."""
from __future__ import annotations

import re

import flow_place
import flow_record as records
from flow_kinds import implement, reproduce

NAME = "diagnose"
FLAGS = ("loop", "red", "green", "no_seam", "check", "diagnosis_only")
ONLY = "n/a: diagnosis-only: "


def add_arguments(parser):
    parser.add_argument("--loop", help="debug: a run record of the command that reproduced the bug, now passing")
    parser.add_argument("--no-seam", help="diagnose: why no test at a good seam can hold the fix")
    parser.add_argument("--diagnosis-only", help="diagnose: why nothing is fixed here")


def names(ctx, record, *wanted):
    return " ".join(f"--{n} {ctx.typed(record.path.parent / (n + '.json'))}" for n in wanted)


def commands(ctx, record):
    owed = (f"runs, each a new file ({implement.run_hint(ctx, record, 'NAME')}): the bug's command passing (loop), a "
            "regression test failing then passing (red, green), and the repository's check after the commit. If the "
            "test is the bug's command, leave --loop out")
    read = "tdd" in record.read_names()
    lines = ["Next: " + ctx.command("done diagnose " + names(ctx, record, "loop", "red", "green", "check"))] if read \
        else ["Next: " + ctx.command("load tdd") + " (before the regression test)"]
    lines.append("or, with no test possible: " + ctx.command(
        "done diagnose " + names(ctx, record, "loop", "check") + " --no-seam \"WHY\""))
    lines.append("or, fixing nothing: " + ctx.command("done diagnose --diagnosis-only \"WHY\""))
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
        if any(re.search(rb"\[DEBUG-\w+\]", line) for line in added):
            found.append(name)
    return found


def only(ctx, record, why, rules):
    """A diagnosis delivers no code, so the checkout must read as it did at the start."""
    repo = ctx.worktree()
    rules.check("only-why", records.filled(why) and "\n" not in why, "--diagnosis-only needs your reason",
                ctx.command("done diagnose --diagnosis-only \"WHY\""))
    rules.check("only-git", repo is not None and ctx.head(repo) is not None, "a diagnosis is closed in its repository",
                ctx.command())
    rules.stop()
    implement.same_repository(ctx, record, repo, rules, "stand in the repository the record started in, then "
                              + ctx.command())
    rules.stop()
    head, start, folder = ctx.head(repo), record.value("Start"), flow_place.record_folder(ctx, record)
    changed = [n for n in implement.loose_files(ctx, record, repo, head) if flow_place.outside(n, folder)]
    if not start.startswith("sha256:"):
        changed += flow_place.differing(ctx, record, repo, start, head)
    else:
        trees = implement.trees_of(ctx, record, repo, head)
        changed += ["what was committed since the start"] if not trees or trees[0] != trees[1] else []
    away = "" if start.startswith("sha256:") else \
        f"; or, if that is not yours, stand in a checkout of the start: git worktree add --detach FOLDER {start[:12]}"
    rules.check("only-unchanged", not changed, f"the repository changed since the start ({', '.join(changed[:5])}), so "
                "this is more than a diagnosis", "take your probes out, or close it as a fix: "
                + ctx.command("done diagnose --loop FILE --red FILE --green FILE --check FILE") + away)
    rules.stop()
    record.set("Retro", ONLY + why.strip())
    record.set_checklist(record.step_names(), set(record.evidence()))
    return {"kind": NAME, "only": why.strip(), "files": [], "repo": str(repo),
            "covers": f"No code was changed: {why.strip()}"}


def collect(ctx, record, args, rules):
    fixes = [n for n in FLAGS[:-1] if getattr(args, n) is not None]
    again = implement.run_hint(ctx, record, "NEW-NAME")
    fix = ctx.command("done diagnose --loop FILE --red FILE --green FILE --check FILE")
    if args.diagnosis_only is not None:
        rules.check("only-alone", not fixes, "--diagnosis-only cannot go with evidence of a fix", fix)
        rules.stop()
        return only(ctx, record, args.diagnosis_only, rules)
    why = (args.no_seam or "").strip()
    rules.check("diagnose-test", bool(args.red and args.green) if args.no_seam is None else
                records.filled(why) and args.red is args.green is None,
                "the fix needs a regression test, --red then --green, or --no-seam with your reason", fix)
    rules.check("diagnose-check", bool(args.check), "the fix needs --check, the repository's own check after the commit",
                fix)
    rules.stop()
    loaded = {n: implement.load(ctx, getattr(args, n), n, rules, again)
              for n in ("check", "loop", "red", "green") if getattr(args, n) is not None}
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
            rules.check("loop-other-content", run["before"]["snapshotSha256"] != bug["before"]["snapshotSha256"],
                        f"--{name} ran on the content the bug was seen on, so no change made it pass", again)
    if "red" in loaded:
        rules.check("tdd-read", "tdd" in record.read_names(), "a regression test needs the read of tdd",
                    ctx.command("load tdd"))
    rules.stop()
    entry = implement.prove(ctx, record, loaded, why, rules, again)
    left = probes(ctx, record, entry["repo"], entry["trees"])
    rules.check("diagnose-probes", not left, f"lines this fix added still hold a [DEBUG-...] tag, in "
                f"{', '.join(left[:5])}", "take them out, commit, then " + again + ", then --check with it")
    rules.stop()
    if why:
        entry["notes"].append(f"no regression test holds the fix: {why}; improve-codebase-architecture looks for the "
                              "missing seam")
    return {**entry, "kind": NAME, "covers": entry["covers"]}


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
