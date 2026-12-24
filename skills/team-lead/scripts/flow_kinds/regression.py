"""Regression, after the review: the bug's command and the regression test, passing at the content delivered."""
from __future__ import annotations

import flow_place
import flow_record as records
from flow_kinds import implement, reproduce, retro

NAME = "regression"
FLAGS = ("loop", "green")


def add_arguments(parser):
    pass  # --loop is diagnose's, --green implement's


def owed(ctx, record, rules):
    """{flag: the run whose command must pass again}; {'loop': None} when the human cut every step that ran one."""
    fix, found = ctx.command(), {}
    entry = record.evidence().get("diagnose") or {}
    paths = dict(zip(entry.get("names", []), (p for p, _ in entry.get("files", []))))
    if "green" in paths:
        loaded = implement.load(ctx, paths["green"], "green", rules, fix)
        if loaded:
            found["green"] = loaded[1]
    bug = reproduce.seen(ctx, record, rules, fix)
    if bug and ("green" not in found or reproduce.command(bug) != reproduce.command(found["green"])):
        found["loop"] = bug
    return found or {"loop": None}


def hint(ctx, record):
    return owes(record, due(ctx, record)[0])


def owes(record, files):
    what = " and ".join({"loop": "the bug's command (loop)", "green": "the regression test (green)"}[k] for k in files)
    at = "the reviewed content" if "review" in record.evidence() else "the content as committed, its review cut"
    return f"{what} passing at {at}, each run again", implement.flags_of(files)


def commands(ctx, record):
    files, lacking = due(ctx, record)
    said, flags = owes(record, files)
    return said, implement.in_turn(lacking, ctx.command(f"done regression {flags}"))


def due(ctx, record):
    """The runs regression takes now, as implement.next_runs gives them."""
    repo = flow_place.place(ctx, record)

    def one(name, before):
        return lambda loaded, rules, found: passing(ctx, record, name, str(loaded[0]), before, repo, rules, "")
    return implement.next_runs(ctx, record, {n: one(n, run) for n, run in owed(ctx, record, records.Rules()).items()})


def passing(ctx, record, name, path, before, repo, rules, again):
    """The run at `path`, judged: `before` is the run whose command it repeats."""
    held, head = "reviewed" if "review" in record.evidence() else "delivered", ctx.head(repo)
    target, digest, run = reproduce.fresh(ctx, record, name, path, rules, again)
    rules.check("regression-same", before is None or reproduce.command(run) == reproduce.command(before),
                f"--{name} is another command than `{' '.join((before or run)['argv'])[:120]}`", again)
    rules.check("regression-passes", run["outcome"] == "passed", f"--{name} {run['outcome']}; it must pass", again)
    rules.check("regression-content", run["before"]["head"] == run["after"]["head"]
                and flow_place.content(ctx, record, repo, run["before"]["head"])
                == flow_place.content(ctx, record, repo, head), f"--{name} did not run on the {held} content", again)
    loose = retro.loose_in_run(ctx, record, run) - flow_place.exempt(record, repo)
    rules.check("regression-loose", not loose, f"--{name} ran with {', '.join(sorted(loose)[:3])} in no commit",
                "commit or ignore it, if this task changed it, then " + again + flow_place.THEIRS)
    return target, digest, run


def collect(ctx, record, args, rules):
    again = implement.run_hint(ctx, record, "NEW-NAME")
    wanted = owed(ctx, record, rules)
    flags = " ".join(f"--{n} FILE" for n in wanted)
    rules.check("regression-runs", all(getattr(args, n) for n in wanted), f"regression needs {flags}",
                again + ", then " + ctx.command(f"done regression {flags}"))
    rules.check("regression-extra", not [n for n in FLAGS if n not in wanted and getattr(args, n)],
                f"this fix is held by {flags} alone", ctx.command(f"done regression {flags}"))
    rules.stop()
    repo = flow_place.place(ctx, record)
    head, files, quotes = ctx.head(repo), [], []
    for name, before in wanted.items():
        target, digest, run = passing(ctx, record, name, getattr(args, name), before, repo, rules, again)
        files.append([target, digest])
        quotes += implement.quotes(ctx, {f"regression {name}": (target, run)})
    rules.stop()
    return {"kind": NAME, "names": list(wanted), "files": files, "runs": [d for _, d in files], "head": head,
            "quotes": quotes,
            "covers": f"{' and '.join(wanted)} passed at {head[:12]}"}


def verify(ctx, record, entry, rules):
    fix = "restore the run records, or " + ctx.command()
    rules.check("run-shape", bool(entry["files"]) and entry["runs"] == [d for _, d in entry["files"]],
                "the regression evidence lost its runs", fix)
    for name, (path, _) in zip(entry["names"], entry["files"]):
        loaded = implement.load(ctx, path, name, rules, fix)
        if loaded:
            rules.check("regression-passes", loaded[1]["outcome"] == "passed", f"--{name} did not pass", fix)
