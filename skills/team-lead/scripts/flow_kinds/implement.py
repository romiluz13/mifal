"""Implement: a failing then passing run of one command, or why there is no behaviour, and the repository's own
check passing on the committed content."""
from __future__ import annotations

import hashlib
import os
import re
import shlex
from pathlib import Path

import flow_record as records
import flow_red

NAME = "implement"
FLAGS = ("red", "green", "check", "no_behaviour", "delivered", "failed_before")
IF_NOTHING_RAN = "If nothing ran there, run it so that something does."


def add_arguments(parser):
    parser.add_argument("--red", help="implement, debug: the run record of a test failing before the change")
    parser.add_argument("--green", help="implement, debug: the run record of the same command passing after it")
    parser.add_argument("--check", help="implement, diagnose: the run record of the repository's check after the commit")
    parser.add_argument("--no-behaviour", help="implement: why there is no behaviour (docs, config, renames)")
    parser.add_argument("--failed-before", help="implement, diagnose, never required: the run record of tests that failed "
                                                "before the work began, on the content it started from")
    parser.add_argument("--delivered", help="implement, several tickets: where the work of a ticket is that this branch "
                                            "holds under other names")


def free(record, name):
    """`name` for one of the record's runs, numbered when a step was already closed on the file of that name."""
    held, n = {digest for entry in record.logged("evidence") for _, digest in entry.get("files", [])}, 1
    folder = record.runs()
    while records.digest_or_none(folder / f"{name}{n if n > 1 else ''}.json") in held:
        n += 1
    return f"{name}{n if n > 1 else ''}.json"


def unused(record, name):
    """`name` for a run still to be made, numbered past every file that stands there or that a step was closed on."""
    n = 1
    while (record.runs() / f"{name}{n if n > 1 else ''}.json").exists():
        n += 1
    return f"{name}{n if n > 1 else ''}"


def next_runs(ctx, record, judges):
    """({name: the file its flag takes}, the command that records the first one lacking or ''). A file is the newest of
    the record's runs called `name`, `name2` and so on that no step was closed on and that `judges[name](path, rules,
    those found before it)` finds nothing against; without one, a new file."""
    held = {digest for entry in record.logged("evidence") for _, digest in entry.get("files", [])} | record.used_runs()
    found, files, lacking = {}, {}, ""
    for name, judge_run in judges.items():
        fitting = []
        for path in record.runs().glob(f"{name}*.json"):
            if not re.fullmatch(r"\d*", path.stem[len(name):]) or records.digest_or_none(path) in held:
                continue
            rules = records.Rules()
            loaded = load(ctx, path, name, rules, "")
            try:
                if loaded and not rules.lines:
                    judge_run(loaded, rules, found)
            except records.Refused:
                continue
            if not rules.lines:
                fitting.append((records.log_time(loaded[1]["startedAt"]), path.name, loaded))
        if fitting:
            found[name] = max(fitting)[2]
            files[name] = ctx.typed(record.runs() / max(fitting)[1])
        else:
            files[name] = ctx.typed(record.runs() / f"{unused(record, name)}.json")
            lacking = lacking or run_hint(ctx, record, unused(record, name))
    return files, lacking


def in_turn(lacking, use, word="Next: "):
    """The lines for a command that uses runs: what records the one lacking stands before it."""
    return [word + lacking, "then: " + use] if lacking else [word + use]


def run_hint(ctx, record, name):
    """The command that makes a run record of this record's, short when typed at the worktree's root."""
    out = record.runs() / free(record, name)
    return ctx.validator_command(f"run --out {ctx.typed(out)} -- COMMAND")


def due(ctx, record):
    """The runs implement takes now, as next_runs gives them."""
    repo = ctx.worktree()

    def one(name):
        def judge_run(loaded, rules, found):
            runs = {**{n: found[n] for n in ("red",) if name == "green" and n in found}, name: loaded}
            trees = None
            if name == "check":
                trees = trees_of(ctx, record, repo, loaded[1]["before"]["head"])
            judge(ctx, record, runs, repo, rules, trees)
            rules.stop()
            if name == "check":
                whole(ctx, record, repo, ctx.head(repo), loaded[1], rules, "")
        return judge_run
    return next_runs(ctx, record, {n: one(n) for n in
                                   (("check",) if record.branch() == "yes" else ("red", "green", "check"))})


def hint(ctx, record):
    return owes(record), flags_of(due(ctx, record)[0])


def flags_of(files):
    return " ".join(f"--{name} {path}" for name, path in files.items())


def owes(record):
    return "the repository's check on the merged tickets" if record.branch() == "yes" else \
        ("a failing then a passing run of one command, each recorded in a new file (red, green), then the "
         "repository's check after the commit (check)")


def commands(ctx, record):
    if record.branch() == "yes":
        import flow_tickets
        return flow_tickets.commands(ctx, record)
    files, lacking = due(ctx, record)
    return owes(record), in_turn(lacking, ctx.command(f"done implement {flags_of(files)}"))


def load(ctx, path, label, rules, fix):
    target = (ctx.cwd / path).resolve()
    try:
        found = ctx.vc.complete_run_record(target)
    except (OSError, UnicodeError, ValueError, TypeError, KeyError) as e:
        rules.check("run-readable", False, f"--{label} {records.tilde(target)} is not a complete run record ({e})", fix)
        return None
    return target, found


def red_notes(ctx, loaded):
    """What was accepted in the red run of `loaded` and the report still says."""
    note = flow_red.fault(ctx.vc, loaded["red"][1])[1] if "red" in loaded else ""
    return [note] if note else []


def failed_before(ctx, record, repo, loaded, tree, since, rules, again):
    """What the report says of the run `loaded`, tests that failed before the work: made after `since`, on `tree`, the
    content the work started from."""
    from flow_kinds import retro
    if not loaded:
        return []
    run = loaded[1]
    rules.check("before-failed", run["outcome"] != "passed", "--failed-before passed; it names a run that failed", again)
    try:
        ran_on = ctx.tool.git(repo, "rev-parse", "--verify", f"{run['before']['head']}^{{tree}}").decode().strip()
    except (OSError, ValueError):
        ran_on = None
    rules.check("before-start", Path(run["repo"]).resolve() == repo and records.log_time(run["startedAt"]) > since
                and ran_on == tree and not retro.loose_in_run(ctx, record, run),
                "--failed-before did not run on the content the work started from", again)
    command = " ".join(ctx.vc.shown(command_line(run)).split())[:200]
    names = flow_red.failed_tests(ctx.vc, run)
    more = f", and {len(names) - 5} more" * (len(names) > 5)
    return [f"failed before the work began: `{command}` at {run['before']['head'][:12]}"
            + (f": {', '.join(names[:5])}{more}" if names else "")]


def quotes(ctx, loaded):
    """What the passing runs among `loaded` printed when every test summary known in it reports no test that ran."""
    said = {name: ctx.vc.quiet_summaries(run) for name, (_, run) in loaded.items()}
    return [f"The {name} run, `{ctx.vc.shown(command_line(loaded[name][1]))}`: {quote}"
            for name, quote in said.items() if quote]


def command_line(run):
    return " ".join(shlex.join(run["argv"]).split())


def judge(ctx, record, loaded, repo, rules, trees, since=None, again=None, taking=True, bug=False):
    """What holds at `done` of the runs `loaded`, and still holds at every later gate; a ticket's runs are newer than
    `since`, its brief. What a red run printed is judged when it is taken, not at a later gate; `bug` says it ran the
    command that reproduced the bug and failed as that run did."""
    import flow_place
    again = again or run_hint(ctx, record, "NEW-NAME")
    step = record.work_step()
    opened = since or record.opened(step)
    for name, (_, run) in loaded.items():
        rules.check("run-here", Path(run["repo"]).resolve() == repo,
                    f"--{name} ran in another repository ({run['repo']})", again)
        rules.check("run-fresh", opened is not None and records.log_time(run["startedAt"]) > opened,
                    f"--{name} ran before " + ("this brief was written" if since else f"the {step} step opened"), again)
    red, green, check = (loaded[n][1] if n in loaded else None for n in ("red", "green", "check"))
    if red:
        rules.check("red-fails", red["outcome"] == "failed", f"--red {red['outcome']}; it must fail", again)
        why = flow_red.fault(ctx.vc, red, bug)[0] if taking else ""
        rules.check("red-false", not why, f"--red {why}", again)
    if green:
        rules.check("green-passes", green["outcome"] == "passed", f"--green {green['outcome']}; it must pass", again)
    if red and green:
        rules.check("same-command", red["argv"] == green["argv"] and red["cwd"] == green["cwd"],
                    "--red and --green are different commands", again)
        rules.check("red-first", records.log_time(red["endedAt"]) <= records.log_time(green["startedAt"]),
                    "--green ran before --red ended", again)
        rules.check("red-other-content", flow_place.seen(ctx, record, repo, red["before"])
                    != flow_place.seen(ctx, record, repo, green["before"]),
                    "--red and --green ran on the same content, so the change did not make it pass", again)
    if check:
        rules.check("check-passes", check["outcome"] == "passed", f"--check {check['outcome']}; it must pass", again)
        rules.check("check-committed", bool(trees) and trees[0] != trees[1],
                    "nothing is committed since the record started", "commit the work, then " + again)


def committed_sha256(ctx, repo, commit):
    """{path: digest of the committed bytes} of every file `commit` holds."""
    listed = ctx.tool.git(repo, "ls-tree", "-r", "-z", "--full-tree", commit)
    rows = [row.split(b"\t", 1) for row in listed.split(b"\0") if row]
    return {os.fsdecode(name): hashlib.sha256(ctx.tool.git(repo, "cat-file", "blob", meta.split()[2].decode())
                                             ).hexdigest() for meta, name in rows if meta.split()[1] == b"blob"}


def trees_of(ctx, record, repo, commit):
    """[tree before the work, tree of `commit`], or None when `repo` cannot say; equal trees mean nothing was done.

    A Start that is a commit is the tree before. With no commit at start, the head seen when implement opened is;
    with none then either, the work is what differs from the files logged at start, or, started outside Git, what
    was committed after the start.
    """
    start, began = record.value("Start"), record.at_start()
    head = record.opened_from(record.work_step()).get("head")
    base = start if not start.startswith("sha256:") else head
    try:
        empty = ctx.tool.git(repo, "hash-object", "-t", "tree", os.devnull).decode().strip()
        after = ctx.tool.git(repo, "rev-parse", "--verify", f"{commit}^{{tree}}").decode().strip()
        if base:
            return [ctx.tool.git(repo, "rev-parse", "--verify", f"{base}^{{tree}}").decode().strip(), after]
        if began.get("common"):
            listed = began.get("files", {})
            done = any(listed.get(n) != d for n, d in committed_sha256(ctx, repo, commit).items())
        else:
            committed = int(ctx.tool.git(repo, "show", "-s", "--format=%ct", commit).decode().strip())
            done = committed >= int(records.log_time(began["at"]).timestamp())
    except (OSError, ValueError, KeyError):
        return None
    return [empty if done else after, after]


def same_repository(ctx, record, repo, rules, fix, later=False):
    """A worktree may move or go and a folder may be renamed, but code from another repository is not this task's."""
    seen = record.opened_from(record.work_step())
    expected = record.at_start().get("common") or seen.get("common")
    if not expected or (later and ctx.worktree(repo) != repo):
        return
    if Path(expected).exists():
        ok = ctx.common_dir(repo) == expected
    else:
        start = record.value("Start")
        base = start if not start.startswith("sha256:") else seen.get("head")
        ok = not base or ctx.holds(repo, base)
    rules.check("same-repository", ok, f"{repo} shares no Git folder with the repository at start", fix)


def loose_files(ctx, record, repo):
    """Tracked changes, and new files in no commit since start."""
    new = set(ctx.untracked(repo)) - set(record.at_start().get("untracked", {}))
    return sorted({*ctx.vc.uncommitted(ctx.tool, repo), *new})


def collect(ctx, record, args, rules):
    fix = ctx.command("done implement --red RED --green GREEN --check CHECK")
    again = run_hint(ctx, record, "NEW-NAME")
    rules.check("needs-git", ctx.worktree() is not None and ctx.head() is not None,
                "implement is proven by run records and a commit, which need a Git repository with a commit",
                "git init && git commit --allow-empty -m start, then " + ctx.command())
    rules.stop()
    if record.branch() == "yes":
        return collect_tickets(ctx, record, args, rules)
    rules.check("delivered-tickets", args.delivered is None, "--delivered is for a build of several tickets", fix)
    behaviour = args.red is not None or args.green is not None
    why = (args.no_behaviour or "").strip()
    rules.check("impl-behaviour", (args.red and args.green) if args.no_behaviour is None else bool(why),
                "implement needs --red and --green, or --no-behaviour with its reason", fix)
    rules.check("impl-both", not (behaviour and args.no_behaviour is not None),
                "--no-behaviour cannot go with --red or --green", fix)
    rules.check("impl-check", bool(args.check), "implement needs --check, the repository's own check after the commit",
                fix)
    rules.stop()
    wanted = [("check", args.check)] + ([("red", args.red), ("green", args.green)] if args.no_behaviour is None else [])
    return close(ctx, record, wanted, why, rules, again, before=args.failed_before)


def collect_tickets(ctx, record, args, rules):
    """Every ticket brought its own proof with its return; what is left is the merged whole."""
    import flow_tickets
    again = run_hint(ctx, record, "NEW-NAME")
    fix = ctx.command("done implement --check CHECK")
    rules.check("impl-tickets-own", args.red is args.green is args.no_behaviour is None,
                "each ticket brings its own runs with its return; this step takes --check alone", fix)
    rules.check("delivered-words", args.delivered is None or (records.filled(args.delivered) and "\n" not in args.delivered),
                "--delivered says in one line where the work is", fix)
    flow_tickets.ready(ctx, record, rules)
    rules.stop()
    rules.check("impl-check", bool(args.check), "implement needs --check, the repository's own check on the merged "
                "tickets", again + ", then " + fix)
    rules.stop()
    return close(ctx, record, [("check", args.check)], "", rules, again, args.delivered, args.failed_before)


def close(ctx, record, wanted, why, rules, again, delivered=None, before=None):
    """Judge the runs and the checkout they speak of; returns the log entry."""
    import flow_place
    loaded = {name: load(ctx, path, name, rules, again) for name, path in wanted}
    old = load(ctx, before, "failed-before", rules, again) if before else None
    rules.stop()
    return prove(ctx, record, loaded, why, rules, again, delivered, old)


def prove(ctx, record, loaded, why, rules, again, delivered=None, old=None, bug=False):
    """The evidence of a step that commits code, from its loaded runs; `why` says there is no red and green."""
    import flow_lowered
    import flow_place
    repo = Path(loaded["check"][1]["repo"]).resolve()
    same_repository(ctx, record, repo, rules, "work in the repository the record started in or a worktree of it, "
                                             "then " + again)
    rules.stop()
    head = ctx.head(repo)
    used = record.used_runs()
    digests = {name: records.sha256_file(target) for name, (target, _) in loaded.items()}
    for name, digest in digests.items():
        rules.check("run-used", digest not in used, f"--{name} already served another step", again)
    rules.check("run-distinct", len(set(digests.values())) == len(digests),
                "one run record is named twice; red, green and check are separate runs", again)
    trees = trees_of(ctx, record, repo, loaded["check"][1]["before"]["head"])
    judge(ctx, record, loaded, repo, rules, trees, bug=bug)
    left = whole(ctx, record, repo, head, loaded["check"][1], rules, again)
    started = records.log_time(record.at_start()["at"])
    earlier = failed_before(ctx, record, repo, old, trees and trees[0], started, rules, again)
    rules.stop()
    notes = [f"untracked since start and in no commit: {', '.join(left)}"] if left else []
    notes += red_notes(ctx, loaded) + earlier
    built = {}
    if record.branch() == "yes":
        import flow_tickets
        built["tickets"], said = flow_tickets.delivered(ctx, record, repo, head, delivered, rules)
        rules.stop()
        notes += said
    if "red" in loaded:
        began = records.log_time(loaded["red"][1]["startedAt"])
        for name in record.needed_reads(record.current()[1]):
            read = record.first_read(name)
            if read is not None and read > began:
                notes.append(f"read order unproven: {name}")
    lowered = flow_lowered.lines(ctx, record, repo, flow_lowered.start_commit(record), head)
    return {"tell": flow_lowered.told(record, lowered),
            "kind": NAME, "branch": flow_place.branch(ctx, repo), "own": ctx.worktree(record.path.parent) == repo,
            "checkout": flow_place.checkout(ctx, repo),
            "content": flow_place.content(ctx, record, repo, head),
            "changed": flow_place.changes(ctx, record, repo, trees[0], head), "trees": trees, "notes": notes,
            "quotes": quotes(ctx, loaded), "files": [[str(t), digests[n]] for n, (t, _) in loaded.items()],
            "names": list(loaded), "runs": list(digests.values()), "why": why, "repo": str(repo),
            "covers": f"commit {head}", **built}


def whole(ctx, record, repo, head, check, rules, again):
    """The check saw all of what `repo` holds now, and nothing of it is uncommitted; returns the untracked files that
    were there at start."""
    import flow_place
    folder = flow_place.record_folder(ctx, record, repo)
    dirty = [n for n in ctx.vc.uncommitted(ctx.tool, repo) if flow_place.outside(n, folder)]
    before, now = record.at_start().get("untracked", {}), ctx.untracked(repo)
    new = sorted(n for n in set(now) - set(before) if flow_place.outside(n, folder))
    left = sorted(set(now) & set(before))
    changed = [n for n in left if before[n] is not None and now[n] != before[n]]
    rules.check("check-clean", not dirty, f"tracked files hold uncommitted changes: {flow_place.few(sorted(dirty))}",
                f"commit what this task changed, by path, then {again}{flow_place.THEIRS}")
    rules.check("check-untracked", not new, f"new files are in no commit: {', '.join(new[:3])}",
                f"commit or ignore what this task made, then {again}{flow_place.THEIRS}")
    rules.check("untracked-changed", not changed,
                f"changed since start and in no commit: {', '.join(changed[:3])}",
                f"commit or ignore what this task changed, then {again}{flow_place.THEIRS}")
    rules.check("check-head", check["before"]["head"] == head and check["after"]["head"] == head,
                "--check ran on an older commit", again)
    current = ctx.vc.run_identity(ctx.tool, repo, [Path(p) for p in check["scope"]["paths"]])
    held, after, began = (flow_place.seen(ctx, record, repo, state) for state in (current, check["after"], check["before"]))
    rules.check("check-current", held == after == began, "the content changed during or after --check", again)
    return left


def verify(ctx, record, entry, rules):
    tickets = record.branch() == "yes"
    if tickets:
        import flow_tickets
        flow_tickets.verify(ctx, record, entry, rules)
    verify_runs(ctx, record, entry, rules, ["check"] if entry.get("why") or tickets else ["check", "green", "red"])


def verify_runs(ctx, record, entry, rules, expected):
    fix = "restore the run records, or " + ctx.command()
    paths = dict(zip(entry.get("names", []), (p for p, _ in entry.get("files", []))))
    if not rules.check("impl-shape", sorted(paths) == expected and len(entry.get("runs", [])) == len(expected),
                       f"the {entry['kind']} evidence lacks its run records", fix):
        return
    rules.check("impl-runs", entry["runs"] == [digest for _, digest in entry["files"]]
                and len(set(entry["runs"])) == len(expected),
                f"the {entry['kind']} evidence does not list its run records' digests", fix)
    loaded = {name: load(ctx, target, name, rules, fix) for name, target in paths.items()}
    if all(loaded.values()):
        repo = Path(entry["repo"]).resolve()
        # After a move to a clone the old folder is a foreign repository that still holds the work, so the judged
        # place answers for it; a folder that never held the work is a rewritten log.
        import flow_place
        held = ctx.holds(repo, entry["covers"].split()[-1])
        same_repository(ctx, record, flow_place.recorded(record)[0] if held else repo, rules, fix, later=True)
        commit = loaded["check"][1]["before"]["head"]
        judge(ctx, record, loaded, repo, rules, trees_of(ctx, record, repo, commit) or entry.get("trees"), taking=False)
