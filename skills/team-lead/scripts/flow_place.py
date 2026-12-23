"""Which checkout a build is judged in, and what of it is the work.

The place is recorded, shown and moved only by a logged event: it starts as implement's worktree, follows the
caller to a checkout that holds the checked commit or when it is gone, and otherwise moves by `--here`.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import flow_record as records
from flow_kinds import implement


def branch(ctx, repo):
    """The branch checked out in `repo`, '' when detached."""
    try:
        return ctx.tool.git(repo, "symbolic-ref", "-q", "--short", "HEAD").decode().strip()
    except (OSError, ValueError):
        return ""


def record_folder(ctx, record):
    """The record's own folder (or file) as its worktree names it, which is never the work; None outside Git."""
    root = ctx.worktree(record.path.parent)
    if root is None:
        return None
    inside = record.path.parent.relative_to(root)
    return (record.path.relative_to(root) if str(inside) == "." else inside).as_posix()


def outside(name, folder):
    return folder is None or (name != folder and not name.startswith(folder + "/"))


def blobs(ctx, record, repo, commit):
    """{path: object id} of what `commit` holds, the record's folder left out."""
    listed = ctx.tool.git(repo, "ls-tree", "-r", "-z", "--full-tree", commit)
    folder, found = record_folder(ctx, record), {}
    for row in listed.split(b"\0"):
        if row:
            meta, name = row.split(b"\t", 1)
            if outside(os.fsdecode(name), folder):
                found[os.fsdecode(name)] = meta.decode().split()[2]
    return found


def content(ctx, record, repo, commit):
    """One digest of what `commit` delivers, or None when `repo` does not hold it."""
    if not commit:
        return None
    try:
        found = blobs(ctx, record, repo, commit)
    except (OSError, ValueError):
        return None
    return hashlib.sha256("".join(f"{n}\0{o}\0" for n, o in sorted(found.items())).encode("utf-8", "surrogateescape")
                          ).hexdigest()


def differing(ctx, record, repo, old, new):
    """The paths, the record's folder aside, that differ between two commits or trees."""
    listed = ctx.tool.git(repo, "diff-tree", "-r", "-z", "--name-only", "--no-renames", old, new).split(b"\0")
    folder = record_folder(ctx, record)
    return [os.fsdecode(n) for n in listed if n and outside(os.fsdecode(n), folder)]


def changes(ctx, record, repo, before, commit):
    """{path: its object before the work, '' when it was not there} of every path the work changed."""
    was = blobs(ctx, record, repo, before)
    return {name: was.get(name, "") for name in differing(ctx, record, repo, before, commit)}


def work_missing(ctx, record, repo, head):
    """Whether every file implement changed reads at `head` as it did before the work."""
    changed = record.evidence()["implement"].get("changed")
    if not changed:
        return False
    now = blobs(ctx, record, repo, head)
    return all(now.get(name, "") == was for name, was in changed.items())


def same(ctx, record, repo):
    """Whether `repo` is a checkout of the record's repository."""
    if repo is None or ctx.worktree(repo) != repo:
        return False
    rules = records.Rules()
    implement.same_repository(ctx, record, repo, rules, "")
    entry = record.evidence()["implement"]
    known = record.at_start().get("common") or record.opened_from("implement").get("common")
    return not rules.lines and (bool(known) or ctx.holds(repo, entry["covers"].split()[-1]))


def recorded(record):
    """(folder, branch or None) of the recorded place."""
    moved = record.logged("place")
    if moved:
        return Path(moved[-1]["repo"]), moved[-1].get("branch")
    entry = record.evidence()["implement"]
    return Path(entry["repo"]), entry.get("branch")


def held(ctx, record):
    """Whether the recorded place is still the checkout it was: there, this repository, the same branch."""
    repo, name = recorded(record)
    return same(ctx, record, repo) and (name is None or branch(ctx, repo) == name)


def move(ctx, record, repo, why):
    record.log(event="place", repo=str(repo), branch=branch(ctx, repo), why=why, at=records.log_stamp(records.now()))


def settle(ctx, record):
    """Move the place by itself when the rule says so; returns the line to print, or ''.

    Commands that record call it before they judge, and the move is kept only if they write.
    """
    if "implement" not in record.evidence() or record.closed():
        return ""
    old, _ = recorded(record)
    here = ctx.worktree()
    if not same(ctx, record, here):
        return ""
    if not held(ctx, record):
        why = "the one judged is gone"
    elif here != old and ctx.ancestor(here, record.evidence()["implement"]["covers"].split()[-1], "HEAD") \
            and str(here) not in {record.evidence()["implement"]["repo"], *(e["repo"] for e in record.logged("place"))}:
        why = "this checkout holds the checked commit"
    else:
        return ""
    move(ctx, record, here, why)
    return f"Judged checkout moved from {records.tilde(old)} to {records.tilde(here)}: {why}."


def here(ctx, record, rules):
    """`--here`: judge the caller's checkout from now on."""
    target = ctx.worktree()
    rules.check("here-repo", "implement" in record.evidence() and same(ctx, record, target),
                "--here needs a checkout of the repository implement worked in", ctx.command())
    rules.stop()
    head = ctx.head(target)
    rules.check("here-work", not work_missing(ctx, record, target, head),
                f"none of what implement changed is in {records.tilde(target)} at {head[:12]}",
                "bring the work here first, then " + ctx.command("done --here"))
    rules.stop()
    old, name = recorded(record)
    if (target, branch(ctx, target)) == (old, name):
        return ""
    move(ctx, record, target, "--here")
    return f"Judged checkout moved from {records.tilde(old)} to {records.tilde(target)}: --here."


def place(ctx, record):
    """The folder later steps are judged in."""
    repo, _ = recorded(record)
    if same(ctx, record, repo):
        return repo
    raise records.Refused([f"refused: the judged checkout {records.tilde(repo)} is gone | fix: run it from another "
                           f"checkout of that repository: {ctx.command()}"])


def judged(ctx, record):
    """'folder at commit (branch)' of the place."""
    repo = place(ctx, record)
    name = branch(ctx, repo)
    return f"{records.tilde(repo)} at {(ctx.head(repo) or '')[:12]}" + (f" ({name})" if name else "")


def elsewhere(ctx, record):
    """The caller's checkout when it is another one of this repository holding other content, else None."""
    repo, mine = place(ctx, record), ctx.worktree()
    if mine is None or mine == repo or not same(ctx, record, mine):
        return None
    return mine if content(ctx, record, mine, ctx.head(mine)) != content(ctx, record, repo, ctx.head(repo)) else None


def work_files(ctx, record, repo):
    """What the work touched: what implement changed and what the ruled fixes change."""
    names = set(record.evidence()["implement"].get("changed") or {})
    for ruling in record.rulings().values():
        if ruling.get("fix") and ctx.holds(repo, ruling["fix"]):
            listed = ctx.tool.git(repo, "diff-tree", "-r", "-z", "--root", "--no-commit-id", "--name-only",
                                  "--no-renames", ruling["fix"]).split(b"\0")
            names |= {os.fsdecode(n) for n in listed if n}
    return names


def loose(ctx, record, repo, head):
    """(loose files that hold the review open, loose files only to be named).

    Elsewhere than implement's worktree, a loose file the work never touched is the person's own.
    """
    folder = record_folder(ctx, record)
    found = [n for n in implement.loose_files(ctx, record, repo, head) if outside(n, folder)]
    if str(repo) == record.evidence()["implement"]["repo"]:
        return found, []
    work = work_files(ctx, record, repo)
    return [n for n in found if n in work], [n for n in found if n not in work]


def linked(ctx, record):
    """Whether removing the worktree would remove this record."""
    root = ctx.worktree(record.path.parent)
    if ctx.named is not None or root is None:
        return False
    try:
        own = os.fsdecode(ctx.tool.git(root, "rev-parse", "--git-dir")).strip()
    except (OSError, ValueError):
        return False
    return str((root / own).resolve()) != ctx.common_dir(root)
