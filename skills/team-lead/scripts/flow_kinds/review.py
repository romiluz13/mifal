"""Review: findings received while the reviewed commit was the tree, one ruling each, a named fix for each upheld
one, and then either a look at the fixes with a passing check, or the solo statement that there was none."""
from __future__ import annotations

import json

from pathlib import Path

import flow_record as records
from flow_kinds import implement

NAME = "review"
FLAGS = ("findings", "no_rereview", "check")
VERDICTS = ("upheld", "rejected", "later")
FORMAT = ("'Reviewed: <commit>', 'Reviewer: self' or their name, then a '- F1 | where | trigger | consequence' line "
          "each, or one 'none: <what was examined>' line")


def add_arguments(parser):
    parser.add_argument("--findings", help="review: the findings file, when nothing in it is still to be ruled")
    parser.add_argument("--no-rereview", help="review, solo only: why nobody looked at the fixes again")


def code_repo(record):
    return Path(record.evidence()["implement"]["repo"])


def rounds(record):
    return record.logged("findings")


def is_self(record, reviewer):
    return reviewer.strip().casefold() in ("self", record.value("Executor").casefold())


def parse(text):
    """(commit, reviewer, findings, scope, stray lines) of a findings file."""
    heads, found, scope, stray = {}, [], "", []
    for line in (line.strip() for line in text.splitlines()):
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if sep and key in ("Reviewed", "Reviewer") and key not in heads:
            heads[key] = value.strip()
        elif sep and key.casefold() == "none" and records.filled(value):
            scope = value.strip()
        elif line.startswith("- "):
            parts = [p.strip() for p in line[2:].split("|")]
            if len(parts) == 4 and all(parts) and " " not in parts[0]:
                found.append(dict(zip(("id", "where", "trigger", "consequence"), parts)))
            else:
                stray.append(line)
        else:
            stray.append(line)
    return heads.get("Reviewed", ""), heads.get("Reviewer", ""), found, scope, stray


def receive(ctx, record, path, rules):
    """Judge a findings file against the tree it speaks of and log it as a round; None when refused."""
    fix = ctx.command("done review --findings FILE")
    target = (ctx.cwd / path).resolve()
    repo = code_repo(record)
    head = ctx.head(repo)
    if not rules.check("findings-file", target.is_file() and "|" not in str(target),
                       f"{records.tilde(target)} is not a findings file ({FORMAT})", fix):
        return None
    reviewed, reviewer, found, scope, stray = parse(target.read_text(encoding="utf-8"))
    rules.check("findings-format", not stray and bool(found) != bool(scope),
                f"the findings file needs {FORMAT}" + (f"; unjudged line '{stray[0][:40]}'" if stray else ""), fix)
    rules.check("findings-reviewer", records.filled(reviewer), "the findings file needs a 'Reviewer:' line", fix)
    rules.check("findings-team", path_is_solo(record) or not is_self(record, reviewer),
                "in a team the reviewer is not the Executor", fix)
    commit = ctx.commit(repo, reviewed)
    rules.check("findings-commit", commit is not None and commit == head,
                f"the file says it reviewed {reviewed[:12] or 'no commit'}, and the tree is at {(head or '')[:12]}", fix)
    loose = implement.loose_files(ctx, record, repo, head)
    rules.check("findings-clean", not loose, f"the findings did not see the uncommitted work in {', '.join(loose[:3])}",
                "commit it, review it, then " + fix)
    earlier = {f["id"] for e in rounds(record) for f in e["findings"]}
    ids = [f["id"] for f in found]
    rules.check("findings-id", len(set(ids)) == len(ids) and not earlier & set(ids),
                "each finding needs an id no other round used", fix)
    opened = record.opened("review")
    rules.check("findings-fresh", opened is not None and target.stat().st_mtime > opened.timestamp() - 1,
                "the findings file is older than the review step", "review again, then " + fix)
    if rules.lines:
        return None
    entry = {"event": "findings", "file": str(target), "sha256": records.sha256_file(target), "reviewed": commit,
             "reviewer": reviewer, "findings": found, "scope": scope}
    record.log(**entry)
    return entry


def path_is_solo(record):
    return record.path.name != "state.md"


def fixes(record):
    return {r["fix"] for r in record.rulings().values() if r["verdict"] == "upheld" and r.get("fix")}


def unreviewed(ctx, record, repo, head):
    """The commits after the last reviewed one that no upheld ruling names as its fix."""
    last = rounds(record)[-1]["reviewed"]
    listed = ctx.tool.git(repo, "rev-list", f"{last}..{head}").decode().split()
    return [c for c in listed if c not in fixes(record)]


def judge(ctx, record, repo, head, no_rereview, rules):
    """What holds at `done` and at every later gate."""
    rule = ctx.command("rule ID VERDICT \"WHY\"")
    seen = rounds(record)
    if not rules.check("review-findings", bool(seen), f"review needs findings first ({FORMAT})",
                       ctx.command("done review --findings FILE")):
        return
    rulings = record.rulings()
    for found in (f for e in seen for f in e["findings"]):
        ruling = rulings.get(found["id"])
        if rules.check("review-ruled", ruling is not None, f"{found['id']} has no ruling",
                       ctx.command(f"rule {found['id']} VERDICT \"WHY\"")):
            rules.check("review-fix", ruling["verdict"] != "upheld" or bool(ruling.get("fix")),
                        f"{found['id']} is upheld with no fix commit",
                        ctx.command(f"rule {found['id']} upheld \"WHY\" --fix COMMIT"))
    if rules.lines:
        return
    last = seen[-1]["reviewed"]
    if no_rereview:
        rules.check("review-solo", path_is_solo(record), "only a solo record may skip the re-review",
                    ctx.command("findings FILE"))
        loose = unreviewed(ctx, record, repo, head)
        rules.check("review-unnamed", not loose,
                    f"commit {loose[0][:12] if loose else ''} is no ruled fix, so nobody reviewed it",
                    ctx.command("findings FILE"))
    else:
        rules.check("review-current", last == head,
                    f"commits after {last[:12]} are ones nobody reviewed",
                    ctx.command("findings FILE") + " (a findings file on the fix diff)")


def hint(ctx, record):
    return f"a findings file: {FORMAT}", "--findings FILE"


def commands(ctx, record):
    """What the review owes now and the commands that move it."""
    owed = f"a findings file: {FORMAT}. Findings are ruled one by one; upheld ones are fixed, then looked at again"
    seen = rounds(record)
    if not seen:
        return owed, ["Next: " + ctx.command("done review --findings FILE"),
                      "or, to rule findings: " + ctx.command("findings FILE")]
    rulings = record.rulings()
    for found in (f for e in seen for f in e["findings"]):
        ruling = rulings.get(found["id"])
        if ruling is None:
            return (f"a verdict ({', '.join(VERDICTS)}) and your reason for {found['id']}: {found['trigger']}",
                    ["Next: " + ctx.command(f"rule {found['id']} VERDICT \"WHY\"")])
        if ruling["verdict"] == "upheld" and not ruling.get("fix"):
            return (f"the commit that fixes {found['id']}: {found['consequence']}",
                    ["Next: " + ctx.command(f"rule {found['id']} upheld \"WHY\" --fix COMMIT")])
    repo = code_repo(record)
    head = ctx.head(repo)
    after = ctx.typed(record.path.parent / "after.json")
    check = "" if head == record.evidence()["implement"]["covers"].split()[-1] else f" --check {after}"
    if seen[-1]["reviewed"] == head:
        return (f"the check at {head[:12]}: {implement.run_hint(ctx, record, 'after')}" if check else
                "nothing more: close the review"), ["Next: " + ctx.command("done review" + check)]
    owed = (f"a look at the fixes (a findings file on the diff since {seen[-1]['reviewed'][:12]}) and the check at "
            f"the new commit: {implement.run_hint(ctx, record, 'after')}")
    lines = ["Next: " + ctx.command("findings FILE")]
    if path_is_solo(record):
        lines.append("or, without a second look: " + ctx.command(f"done review --no-rereview \"WHY\" --check {after}"))
    return owed, lines


def check_run(ctx, record, target, repo, head, rules, fix):
    """A passing run of the repository's check on the final content."""
    loaded = implement.load(ctx, target, "check", rules, fix)
    if loaded is None:
        return None
    path, run = loaded
    rules.check("review-check-here", Path(run["repo"]).resolve() == repo,
                f"--check ran in another repository ({run['repo']})", fix)
    opened = record.opened("review")
    rules.check("review-check-fresh", opened is not None and records.log_time(run["startedAt"]) > opened,
                "--check ran before the review step opened", fix)
    rules.check("review-check-passes", run["outcome"] == "passed", f"--check {run['outcome']}; it must pass", fix)
    rules.check("review-check-head", run["before"]["head"] == head == run["after"]["head"],
                "--check ran on another commit than the one the review closes on", fix)
    return path


def collect(ctx, record, args, rules):
    repo = code_repo(record)
    head = ctx.head(repo)
    fix = ctx.command("done review --findings FILE")
    received = receive(ctx, record, args.findings, rules) if args.findings else None
    rules.stop()
    why = args.no_rereview
    rules.check("review-why", why is None or records.filled(why), "--no-rereview needs your reason",
                ctx.command("done review --no-rereview \"WHY\" --check FILE"))
    rules.stop()
    judge(ctx, record, repo, head, why, rules)
    rules.stop()
    loose = implement.loose_files(ctx, record, repo, head)
    rules.check("review-clean", not loose, f"uncommitted work was not reviewed: {', '.join(loose[:3])}",
                "commit it, then " + ctx.command("findings FILE"))
    implemented = record.evidence()["implement"]["covers"].split()[-1]
    need = head != implemented
    again = implement.run_hint(ctx, record, "NEW-NAME")
    rules.check("review-check", bool(args.check) or not need,
                "the code changed after implement's check, so review needs --check at this commit",
                again + ", then " + ctx.command("done review --check FILE"))
    rules.stop()
    files, runs = [[e["file"], e["sha256"]] for e in rounds(record)], []
    if args.check:
        target = (ctx.cwd / args.check).resolve()
        used = {d for e in record.evidence().values() for d in e.get("runs", [])}
        rules.check("review-check-used", not target.is_file() or records.sha256_file(target) not in used,
                    "--check already served another step", again)
        rules.stop()
        path = check_run(ctx, record, args.check, repo, head, rules, again)
        rules.stop()
        digest = records.sha256_file(path)
        files.append([str(path), digest])
        runs = [digest]
    snapshot(ctx, record, repo, head)
    skipped = why if rounds(record)[-1]["reviewed"] != head else None
    return {"kind": NAME, "files": files, "runs": runs, "head": head, "skipped": skipped, "repo": str(repo),
            "check": str(files[-1][0]) if runs else "", "covers": f"commit {head}"}


def snapshot(ctx, record, repo, head):
    """The `Snapshot:` the accept gate asks for: the whole diff since the start, as the review closed it."""
    start = record.value("Start")
    base = start if not start.startswith("sha256:") else \
        ctx.tool.git(repo, "rev-list", "--max-parents=0", head).decode().split()[0]
    taken = ctx.tool.snapshot(repo, base, [])
    last = rounds(record)[-1]
    if not taken["reviewable"]:
        record.set("Snapshot", f"sha256:{last['sha256']} | {last['file']}")
        return
    target = record.path.parent / "review-snapshot.json"
    target.write_text(json.dumps(taken, indent=2) + "\n", encoding="utf-8")
    record.set("Snapshot", str(target))


def verify(ctx, record, entry, rules):
    fix = "restore the findings and run records, or " + ctx.command()
    for seen in rounds(record):
        try:
            reviewed, reviewer, found, scope, stray = parse(Path(seen["file"]).read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            continue
        same = (found, reviewer, scope) == (seen["findings"], seen["reviewer"], seen["scope"])
        rules.check("review-log", same and not stray and seen["reviewed"].startswith(reviewed),
                    "the log does not say what the findings file says", fix)
    repo = Path(entry["repo"])
    alive = ctx.worktree(repo) == repo and ctx.holds(repo, entry["head"])
    if not rules.check("review-shape", entry["files"][:len(rounds(record))]
                       == [[e["file"], e["sha256"]] for e in rounds(record)],
                       "the review evidence lacks its findings files", fix):
        return
    if alive:
        judge(ctx, record, repo, entry["head"], entry["skipped"], rules)
    if entry["runs"]:
        loaded = implement.load(ctx, entry["check"], "check", rules, fix)
        if loaded:
            run = loaded[1]
            rules.check("review-check-passes", run["outcome"] == "passed" and run["before"]["head"] == entry["head"],
                        "the review's check is not a passing run of the reviewed commit", fix)
