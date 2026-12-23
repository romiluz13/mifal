"""Implement: a failing then passing run of one command, or why there is no behaviour, and the repository's own
check passing on the committed content."""
from __future__ import annotations

from pathlib import Path

import flow_record as records

NAME = "implement"
FLAGS = ("red", "green", "check", "no_behaviour")


def add_arguments(parser):
    parser.add_argument("--red", help="implement: the run record of a test failing before the change")
    parser.add_argument("--green", help="implement: the run record of the same command passing after it")
    parser.add_argument("--check", help="implement: the run record of the repository's check after the commit")
    parser.add_argument("--no-behaviour", help="implement: why there is no behaviour (docs, config, renames)")


def run_hint(ctx, name):
    return ctx.validator_command(f"run --out .mifal/{name}.json -- COMMAND")


def hint(ctx, record):
    return (f"a failing then a passing run of one command (record each, a new file every time: "
            f"{run_hint(ctx, 'NAME')}), then the repository's check after the commit", "--red .mifal/red.json --green .mifal/green.json "
            "--check .mifal/check.json")


def load(ctx, path, label, rules, fix):
    target = (ctx.cwd / path).resolve()
    try:
        found = ctx.vc.complete_run_record(target)
    except (OSError, UnicodeError, ValueError, TypeError, KeyError) as e:
        rules.check("run-readable", False, f"--{label} {records.tilde(target)} is not a complete run record ({e})", fix)
        return None
    return target, found


def collect(ctx, record, args, rules):
    fix = ctx.command("done implement --red RED --green GREEN --check CHECK")
    again = run_hint(ctx, "NEW-NAME")
    repo, head = ctx.worktree(), ctx.head()
    rules.check("needs-git", repo is not None and head is not None,
                "implement is proven by run records and a commit, which need a Git repository with a commit",
                "git init && git commit --allow-empty -m start, then " + ctx.command())
    rules.stop()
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
    loaded = {name: load(ctx, path, name, rules, again) for name, path in wanted}
    rules.stop()
    opened = record.opened("implement")
    used = {d for e in record.evidence().values() for d in e.get("runs", [])}
    digests = {}
    for name, (target, run) in loaded.items():
        digests[name] = records.sha256_file(target)
        rules.check("run-here", Path(run["repo"]).resolve() == repo,
                    f"--{name} ran in another repository ({run['repo']})", again)
        rules.check("run-fresh", opened is not None and records.log_time(run["startedAt"]) > opened,
                    f"--{name} ran before the implement step opened", again)
        rules.check("run-used", digests[name] not in used, f"--{name} already served another step", again)
    rules.check("run-distinct", len(set(digests.values())) == len(digests),
                "one run record is named twice; red, green and check are separate runs", again)
    if args.no_behaviour is None:
        red, green = loaded["red"][1], loaded["green"][1]
        rules.check("red-fails", red["outcome"] == "failed", f"--red {red['outcome']}; it must fail", again)
        rules.check("green-passes", green["outcome"] == "passed", f"--green {green['outcome']}; it must pass", again)
        rules.check("same-command", red["argv"] == green["argv"] and red["cwd"] == green["cwd"],
                    "--red and --green are different commands", again)
        rules.check("red-first", records.log_time(red["endedAt"]) <= records.log_time(green["startedAt"]),
                    "--green ran before --red ended", again)
        rules.check("red-other-content", red["before"]["snapshotSha256"] != green["before"]["snapshotSha256"],
                    "--red and --green ran on the same content, so the change did not make it pass", again)
    check = loaded["check"][1]
    rules.check("check-passes", check["outcome"] == "passed", f"--check {check['outcome']}; it must pass", again)
    rules.check("check-committed", head != record.value("Start"), "nothing is committed since the record started",
                "commit the work, then " + again)
    clean = ctx.tool.snapshot(repo, head, ["."])
    rules.check("check-clean", not clean["workingTreePaths"] and not clean["indexPaths"],
                "tracked files hold uncommitted changes", "commit them, then " + again)
    rules.check("check-head", check["before"]["head"] == head and check["after"]["head"] == head,
                "--check ran on an older commit", again)
    current = ctx.vc.run_identity(ctx.tool, repo, [Path(p) for p in check["scope"]["paths"]])
    rules.check("check-current", current["snapshotSha256"] == check["after"]["snapshotSha256"]
                == check["before"]["snapshotSha256"], "the content changed during or after --check", again)
    rules.stop()
    return {"kind": NAME, "files": [[str(t), digests[n]] for n, (t, _) in loaded.items()],
            "names": list(loaded), "runs": list(digests.values()), "why": why,
            "covers": f"commit {head}"}


def verify(ctx, record, entry, rules):
    fix = "restore the run records, or " + ctx.command()
    expected = ["check"] if entry.get("why") else ["check", "green", "red"]
    paths = dict(zip(entry.get("names", []), (p for p, _ in entry.get("files", []))))
    if not rules.check("impl-shape", sorted(paths) == expected and len(entry.get("runs", [])) == len(expected),
                       "the implement evidence lacks its run records", fix):
        return
    for name, target in paths.items():
        found = load(ctx, target, name, rules, fix)
        if found:
            rules.check("impl-outcome", found[1]["outcome"] == ("failed" if name == "red" else "passed"),
                        f"the {name} run record has the wrong outcome", fix)
