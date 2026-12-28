"""Reproduce: the run record of one command that fails on this bug, made before anything else."""
from __future__ import annotations

import os
from pathlib import Path

import flow_record as records
import flow_red
from flow_kinds import implement

NAME = "reproduce"
FLAGS = ("red",)


def add_arguments(parser):
    pass  # --red is implement's


def hint(ctx, record):
    return (f"one command that fails on this bug, recorded: {implement.run_hint(ctx, record, 'bug')} (with no such "
            "command: stop, say what you tried and ask the human for access, a captured artifact or leave to add "
            "instrumentation; do not go on without it)",
            f"--red {ctx.typed(record.runs() / implement.free(record, 'bug'))}")


def command(run):
    """What a run ran and where in its checkout, so that a run in another worktree compares."""
    return run["argv"], os.path.relpath(run["cwd"], run["repo"])


def seen(ctx, record, rules, fix):
    """The recorded failing run, or None when the human cut the step."""
    entry = record.evidence().get(NAME)
    loaded = implement.load(ctx, entry["files"][0][0], "red", rules, fix) if entry else None
    return loaded[1] if loaded else None


def fresh(ctx, record, name, path, rules, again):
    """A complete run of this step's own; stops at the first that is not."""
    loaded = implement.load(ctx, path, name, rules, again)
    rules.stop()
    target, run = loaded
    digest = records.sha256_file(target)
    implement.same_repository(ctx, record, Path(run["repo"]).resolve(), rules, again)
    rules.check("run-used", digest not in record.used_runs(), f"--{name} already served another step", again)
    step = record.current()[0]
    rules.check("run-fresh", records.log_time(run["startedAt"]) > record.opened(step),
                f"--{name} ran before the {step} step opened", again)
    return str(target), digest, run


def collect(ctx, record, args, rules):
    again = implement.run_hint(ctx, record, "NEW-NAME")
    rules.check("reproduce-red", bool(args.red), "reproduce needs --red, a run record of the bug failing",
                again + ", then " + ctx.command("done reproduce --red FILE"))
    rules.stop()
    target, digest, run = fresh(ctx, record, "red", args.red, rules, again)
    rules.check("red-fails", run["outcome"] != "passed", "--red passed; it must fail on this bug", again)
    why, note = flow_red.fault(ctx.vc, run)
    rules.check("red-false", not why, f"--red {why}", again)
    rules.stop()
    return {"kind": NAME, "files": [[target, digest]], "runs": [digest], "notes": [note] if note else [],
            "covers": f"`{' '.join(run['argv'])[:200]}` {run['outcome']} at {run['before']['head'][:12]}"}


def verify(ctx, record, entry, rules):
    fix = "restore the run record, or " + ctx.command()
    if not rules.check("run-shape", entry["runs"] == [d for _, d in entry["files"]] and len(entry["runs"]) == 1,
                       "the reproduce evidence lost its run", fix):
        return
    run = seen(ctx, record, rules, fix)
    if run:
        rules.check("red-fails", run["outcome"] != "passed", "--red passed; it must fail on this bug", fix)
