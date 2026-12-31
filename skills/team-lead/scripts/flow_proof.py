"""What the return of a ticket's brief must prove: runs of its own, a commit of its own and, where each ticket is
reviewed, findings by fresh agents with a ruling on each, which the review of the whole branch owes too."""
from __future__ import annotations

import os
import re
import shlex
from pathlib import Path
from typing import NamedTuple

import flow_briefs
import flow_criteria
import flow_place
import flow_record as records
import flow_tickets
from flow_kinds import implement, retro, review

RUNS = {"check": "Check run", "red": "Red run", "green": "Green run"}


# A ticket's reviewer is never its worker, and the ticket is its spec, so the form it is given offers neither way out.
FORM = review.FORMAT.replace("'Reviewer: self' or their name", "'Reviewer: ' and who they were") \
    .replace("'Spec: PATH' or 'Spec: none: WHY'", "'Spec: PATH' of the ticket")


class Reviews(NamedTuple):
    """What the findings files of one ticket, or of the whole branch, came to."""
    files: list
    rounds: list
    rulings: list
    notes: list


def said(latest, label):
    return re.findall(rf"(?mi)^\s*(?:- )?{label}:[ \t]*(\S.*?)[ \t]*$", latest)


def named(ctx, value, brief):
    """The file a line of the return names, words after it allowed."""
    value = value.replace("`", "")
    for text in (value, value.split(" | ")[0], value.split(" (")[0], value.split()[0]):
        target = ctx.vc.workflow_path(text.strip(), brief)
        if target.is_file():
            return target.resolve()
    return ctx.vc.workflow_path(value, brief)


def keep(record, brief, path, copy=False):
    """`path`, or a copy beside the brief when it lies outside the record's folder, where a worktree may go.
    `copy` copies it from inside too, for a picture in a folder that may be cleared."""
    if not copy and record.path.parent in path.parents:
        return path
    folder, data, n = brief.with_suffix(""), path.read_bytes(), 1
    folder.mkdir(parents=True, exist_ok=True)
    kept = folder / path.name
    while kept.exists() and kept.read_bytes() != data:
        n += 1
        kept = folder / f"{path.stem}-{n}{path.suffix}"
    kept.touch(0o600)
    kept.chmod(0o600)
    kept.write_bytes(data)
    return kept


def listed(ctx, repo, *args):
    return ctx.tool.git(repo, "rev-list", *args).decode().split()


# A reflog entry that made a commit, not one that moved to it: "commit (amend): ...", "rebase (pick): ...".
MADE = re.compile(r"(commit|cherry-pick|revert|am)\b|[^:]*\((pick|squash|fixup|reword|edit|continue)\)")


def made_elsewhere(ctx, repo, workers):
    """(the commits that another checkout of this repository made and the worker's own did not, those its own made).

    Each checkout keeps its own log, so a commit a worker only fast-forwarded to is known by who made it.
    """
    try:
        listing = os.fsdecode(ctx.tool.git(repo, "worktree", "list", "--porcelain", "-z"))
    except (OSError, ValueError):
        return set(), set()
    theirs, own = set(), set()
    for field in listing.split("\0"):
        path = Path(field[len("worktree "):])
        if not field.startswith("worktree ") or not path.is_dir():
            continue
        try:
            rows = ctx.tool.git(path, "log", "-g", "--no-show-signature", "--format=%H %gs", "HEAD").decode("utf-8", "replace")
        except (OSError, ValueError):
            continue
        made = {row[:40].strip() for row in rows.splitlines() if MADE.match(row.partition(" ")[2])}
        (own if path.resolve() in workers else theirs).update(made)
    return theirs - own, own


def accepted(record):
    """Every accepted return of a ticket, the dropped ones' included."""
    return [e for e in record.logged("accept") if e.get("ticket")]


def own_commits(ctx, record, repo, name, start, commit, elsewhere):
    """The commits this ticket made: not a merge, nor what a merge, another ticket or another checkout brought."""
    mine = flow_tickets.accepts(record, name)
    others = elsewhere | {c for e in accepted(record) if e not in mine for c in e["commits"]}
    return [c for c in listed(ctx, repo, "--first-parent", "--no-merges", f"{start}..{commit}") if c not in others]


def touched(ctx, repo, commits):
    names = set()
    for commit in commits:
        out = ctx.tool.git(repo, "diff-tree", "-r", "-z", "--root", "--no-commit-id", "--name-only", "--no-renames", commit)
        names |= {os.fsdecode(n) for n in out.split(b"\0") if n}
    return names


def rulings_of(lines, rules, fix):
    """{finding id: ruling} of the `Ruling: ID | VERDICT | WHY[ | COMMIT]` lines."""
    found = {}
    for line in lines:
        parts = [p.strip() for p in line.split("|")]
        name, verdict, why = (parts + ["", "", ""])[:3]
        rules.check("ruling-verdict", verdict in review.VERDICTS, f"{name}: the verdict is {', '.join(review.VERDICTS)}", fix)
        rules.check("ruling-form", len(parts) in (3, 4) and name not in found and records.filled(why)
                    and (len(parts) == 3 or verdict == "upheld"),
                    f"'{line[:40]}' needs 'Ruling: ID | VERDICT | WHY', one per finding, with '| COMMIT' when upheld", fix)
        found[name] = {"id": name, "verdict": verdict, "why": why, "fix": parts[3] if len(parts) == 4 else None}
    return found


def reviews(ctx, record, brief, said_before, repo, start, commit, own, values, rules, fix):
    """Judge the findings files of a ticket, or of the whole branch, against the commits from `start` to `commit`."""
    whole = flow_tickets.is_whole(said_before)
    takers = flow_tickets.takers(record, said_before) if whole else ()
    files, rounds, ruled, notes, ids = [], [], [], [], {}
    last = None
    for value in values:
        target = named(ctx, value, brief)
        lines = target.read_text(encoding="utf-8").splitlines()
        mine = [m.group(1) for m in (re.match(r"\s*(?:- )?Ruling:\s*(.+)$", line) for line in lines) if m]
        rest = [line for line in lines if not re.match(r"\s*(?:- )?Ruling:", line)]
        told = review.parse("\n".join(rest))
        reviewed, reviewer, found = told["reviewed"], told["reviewer"], told["findings"]
        rules.check("ticket-spec", review.no_spec(told["spec"]) is None, f"{target.name}: "
                    + ("the build has a spec, so '## Spec' is owed; write 'Spec: ' and its path" if whole else
                       "the ticket is the spec, so '## Spec' is owed; write 'Spec: ' and the ticket's path"), fix)
        lacks = review.fault(told)
        rules.check("ticket-findings", not lacks, f"{target.name}: {lacks}; it needs {review.FORMAT if whole else FORM}", fix)
        rules.check("ticket-reviewer", records.filled(reviewer) and not (
            review.is_self(record, reviewer) if whole else
            reviewer.strip().casefold() in ("self", said_before["owner"].casefold())),
                    f"{target.name}: {'the whole branch' if whole else 'a ticket'} is reviewed by fresh agents, not by who "
                    "built it", fix)
        rules.check("ticket-review-fresh", target.stat().st_mtime > records.log_time(said_before["at"]).timestamp() - 1,
                    f"{target.name} is older than the brief", fix)
        seen = ctx.commit(repo, reviewed)
        rules.check("ticket-reviewed", seen in listed(ctx, repo, f"{start}..{commit}"),
                    f"{target.name} says it reviewed {reviewed[:12] or 'no commit'}, which is no commit "
                    + (f"of {start[:12]}..{commit[:12]}" if whole else "of this ticket"), fix)
        if rules.lines:
            return Reviews(files, rounds, ruled, notes)
        rulings = rulings_of(mine, rules, fix)
        after = listed(ctx, repo, f"{seen}..{commit}")
        for item in found:
            rules.check("ticket-finding-id", item["id"] not in ids, f"two findings are named {item['id']}", fix)
            ids[item["id"]] = item
            ruling = rulings.pop(item["id"], None)
            if not rules.check("ticket-ruled", ruling is not None, f"{item['id']} has no ruling", fix):
                continue
            if ruling["verdict"] == "upheld":
                rules.check("ticket-fix", ruling["fix"], f"{item['id']} is upheld and names no fix commit"
                            + " and no ticket that takes it" * whole, fix)
                if ruling["fix"] in takers:
                    ruled.append({**ruling, "fix": None, "taker": ruling["fix"], "trigger": item["trigger"]})
                    continue
                full = ctx.commit(repo, ruling["fix"] or "")
                rules.check("ticket-fix-later", not ruling["fix"] or full in after, f"{item['id']}: "
                            f"'{(ruling['fix'] or '')[:12]}' is no commit made after the reviewed one"
                            + (f", and no ticket that can still take it ({', '.join(takers) or 'none is open'})" if whole
                               else ""), fix)
                ruling["fix"] = full
            ruled.append({**ruling, "trigger": item["trigger"]})
        rules.check("ticket-ruling-known", not rulings, f"a ruling names no finding: {', '.join(rulings)}", fix)
        files.append(target)
        rounds.append({"reviewer": reviewer, "reviewed": seen, "spec": told["spec"], "findings": found,
                       "scopes": told["scopes"]})
        last = seen
    if last and not whole and not rules.lines \
            and flow_place.content(ctx, record, repo, last) != flow_place.content(ctx, record, repo, commit):
        fixes = {r["fix"] for r in ruled}
        unseen = [c for c in listed(ctx, repo, f"{last}..{commit}") if c in own and c not in fixes]
        rules.check("ticket-unseen", not unseen, f"commit {unseen[0][:12] if unseen else ''} came after the review and no "
                    "ruling names it as a fix", "have it looked at, add a second 'Findings:' line, then " + fix)
        merges = listed(ctx, repo, "--merges", "--first-parent", f"{last}..{commit}")
        if merges:
            notes.append(f"merged after its review: {', '.join(c[:12] for c in merges)}")
    return Reviews(files, rounds, ruled, notes)


def claimed(ctx, record, repo, before):
    """What the return of a ticket's brief says it built, unproven, in the form of an accept event, or None."""
    brief = record.path.parent / "tasks" / f"{before['id']}.md"
    try:
        latest = "\n".join(brief.read_text(encoding="utf-8").splitlines()[before["agreed"][0]:])
        run = ctx.vc.complete_run_record(named(ctx, said(latest, RUNS["check"])[0], brief))
        commit = run["after"]["head"]
        was, now = (flow_place.blobs(ctx, record, repo, c) for c in (before["start"], commit))
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, IndexError):
        return None
    changed = {n: was.get(n, "") for n in sorted({*was, *now}) if was.get(n) != now.get(n)}
    return {"id": before["id"], "commit": commit, "changed": changed} if changed else None


def claimed_commits(ctx, record, repo, before, start, commit):
    """The ticket's own commits as `accept` counts them, told from the runs its return names."""
    brief = record.path.parent / "tasks" / f"{before['id']}.md"
    try:
        latest = "\n".join(brief.read_text(encoding="utf-8").splitlines()[before["agreed"][0]:])
        runs = [ctx.vc.complete_run_record(named(ctx, value, brief)) for key in RUNS.values() for value in said(latest, key)]
        workers = {Path(run["repo"]).resolve() for run in runs}
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, IndexError):
        workers = set()
    # With no run to say where the worker stood, no checkout can be told to be another's.
    elsewhere = made_elsewhere(ctx, repo, workers)[0] if workers else set()
    return own_commits(ctx, record, repo, before["ticket"], start, commit, elsewhere)


def collect(ctx, record, before, brief, latest, handed, answers, rules):
    """The accept event's proof for the ticket brief `before`, read from its return; `handed` is the lead's own file."""
    name, number = before["ticket"], before["id"]
    accept = ctx.command(f"accept {number}")
    fix = f"the worker corrects the return in {records.tilde(brief)}, then {accept}"
    out = record.runs(number) / "NEW-NAME.json"
    again = f"the worker runs it again ({ctx.validator_command(f'run --out {shlex.quote(str(out))} -- COMMAND')}), then {accept}"
    repo = ctx.worktree()
    rules.check("needs-git", repo is not None, "a ticket is accepted from a checkout of its repository", accept)
    rules.stop()
    implement.same_repository(ctx, record, repo, rules, "stand in the repository of the record, then " + accept)
    rules.stop()

    why = said(latest, "No behaviour")
    wanted = ("check",) if why else ("check", "red", "green")
    rules.check("ticket-both", not why or not (said(latest, "Red run") or said(latest, "Green run")),
                "'No behaviour:' cannot go with a Red run or a Green run", fix)
    rules.check("ticket-why", not why or records.filled(why[0]), "'No behaviour:' needs its reason", fix)
    lines = {key: said(latest, RUNS[key]) for key in wanted}
    for key, values in lines.items():
        rules.check("ticket-run", len(values) == 1, f"the return names {'no' if not values else 'more than one'} "
                    f"{RUNS[key]}", fix)
    rules.stop()
    loaded = {key: implement.load(ctx, named(ctx, values[0], brief), RUNS[key], rules, again) for key, values in lines.items()}
    old = [value for value in said(latest, "Failed before") if value != flow_briefs.BEFORE]
    rules.check("ticket-run", len(old) < 2, "the return names more than one 'Failed before'", fix)
    old = implement.load(ctx, named(ctx, old[0], brief), "Failed before", rules, again) if old else None
    rules.stop()
    served = {run: e["id"] for e in accepted(record) if e["id"] != number for run in e["runs"]}
    served.update({run: "" for e in record.logged("evidence") for run in e.get("runs", [])})
    digests = {key: records.sha256_file(target) for key, (target, _) in loaded.items()}
    for key, digest in digests.items():
        rules.check("ticket-run-used", digest not in served, f"the {RUNS[key]} already served "
                    + (f"return {served.get(digest)}" if served.get(digest) else "another step"), again)
    rules.check("run-distinct", len(set(digests.values())) == len(digests), "one run record is named twice", again)

    check = loaded["check"][1]
    commit, start = check["before"]["head"], before["start"]
    rules.check("ticket-held", ctx.holds(repo, commit) and ctx.holds(repo, start), f"{records.tilde(repo)} does not hold "
                f"the ticket's commit {commit[:12]}", f"git fetch {check['repo']} {commit}, then {accept}")
    rules.stop()
    elsewhere, seen_made = made_elsewhere(ctx, repo, {Path(run["repo"]).resolve() for _, run in loaded.values()})
    own = own_commits(ctx, record, repo, name, start, commit, elsewhere)
    borrowed = [c[:12] for c in listed(ctx, repo, "--first-parent", f"{start}..{commit}") if c in elsewhere]
    names = touched(ctx, repo, own)
    was, now = (flow_place.blobs(ctx, record, repo, c) for c in (start, commit))
    changed = {n: was.get(n, "") for n in sorted(names) if was.get(n) != now.get(n)}
    rules.check("ticket-work", changed, f"nothing is committed for ticket {name} since {start[:12]}, where its brief "
                "started" + (f" ({flow_tickets.some(borrowed)} made elsewhere)" if borrowed else ""),
                ("commit the work" + (", or make the Check run in the checkout that made it" if borrowed else "")
                 + ", then " + again))
    flow_criteria.check_shown(ctx, answers, brief, repo, str(Path(check["repo"]).resolve()), now, rules, accept)
    implement.judge(ctx, record, loaded, Path(check["repo"]).resolve(), rules, [start, commit],
                    since=records.log_time(before["at"]), again=again)
    ran = Path(check["repo"]).resolve()
    rules.check("check-current", check["after"]["head"] == commit
                and flow_place.seen(ctx, record, ran, check["before"]) == flow_place.seen(ctx, record, ran, check["after"]),
                "the content changed during the Check run", again)
    loose = sorted(retro.loose_in_run(ctx, record, check))
    rules.check("ticket-loose", not loose, f"the Check run saw {', '.join(loose[:3])} in no commit",
                "commit or ignore it, then " + again)
    base = ctx.tool.git(repo, "rev-parse", "--verify", f"{start}^{{tree}}").decode().strip()
    earlier = implement.failed_before(ctx, record, ran, old, base, records.log_time(before["at"]), rules, again)
    rules.stop()

    seen = Reviews([], [], [], [])
    if flow_tickets.builder(record) == "implement":
        values = [str((ctx.cwd / handed).resolve())] if handed else said(latest, "Findings")
        lacking = next((v for v in values if not named(ctx, v, brief).is_file()), None)
        rules.check("ticket-review", bool(values) and lacking is None, f"ticket {name} has no review of its own"
                    + (f": '{lacking[:60]}' is no findings file" if lacking else ": its return names no Findings"),
                    "the worker runs code-review's two fresh sub-agents, or a reviewer does: "
                    + ctx.command(f'brief {flow_tickets.next_id(record)} --role reviewer --of {number} --end {commit[:12]} '
                                  '--goal GOAL --done "CLAIM: CHECK" --stop RULE')
                    + f", then, with your ruling on each finding in it, {ctx.command(f'accept {number} --findings FILE')}")
        rules.stop()
        seen = reviews(ctx, record, brief, before, repo, start, commit, own, values, rules, fix)
        rules.stop()
    unseen = [c[:12] for c in own if c not in seen_made]
    unseen = [f"{flow_tickets.some(unseen)} not seen being made in this ticket's checkout"] if unseen else []
    kept = [keep(record, brief, p) for p in (*(target for target, _ in loaded.values()), *seen.files)]
    return {"quotes": implement.quotes(ctx, loaded),
            "commit": commit, "commits": own, "changed": changed, "runs": list(digests.values()),
            "why": why[0] if why else "", "reviews": seen.rounds, "rulings": seen.rulings,
            "notes": seen.notes + unseen + implement.red_notes(ctx, loaded) + earlier,
            "files": [[str(p), records.sha256_file(p)] for p in (brief, *kept)]}


def collect_whole(ctx, record, before, brief, latest, handed, rules):
    """The accept event's proof for the whole-branch review `before`: its findings, each with the lead's ruling."""
    accept = ctx.command(f"accept {before['id']}")
    fix = (f"the reviewer's return in {records.tilde(brief)} names the findings file, and under its findings you write a line "
           f"on each, {flow_tickets.RULING}; then {accept}")
    repo = ctx.worktree()
    rules.check("needs-git", repo is not None, "a review of the branch is accepted from a checkout of its repository", accept)
    rules.stop()
    implement.same_repository(ctx, record, repo, rules, "stand in the repository of the record, then " + accept)
    rules.stop()
    values = [str((ctx.cwd / handed).resolve())] if handed else said(latest, "Findings")
    lacking = next((v for v in values if not named(ctx, v, brief).is_file()), None)
    rules.check("ticket-review", bool(values) and lacking is None, f"'{lacking[:60]}' is no findings file" if lacking else
                "the return names no Findings", fix)
    rules.stop()
    seen = reviews(ctx, record, brief, before, repo, before["start"], ctx.head(repo), (), values, rules, fix)
    rules.stop()
    kept = [keep(record, brief, p) for p in seen.files]
    return {"reviews": seen.rounds, "rulings": seen.rulings,
            "files": [[str(p), records.sha256_file(p)] for p in (brief, *kept)]}
