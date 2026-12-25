"""Which checkout a build is judged in, and what of it is the work.

The place is recorded, shown and moved only by a logged event: it starts as implement's worktree, follows the
caller to a checkout that holds the checked commit or when it is gone, and otherwise moves by `--here`.
"""
from __future__ import annotations

import hashlib
import itertools
import os
import re
from pathlib import Path

import flow_record as records
from flow_kinds import implement


def branch(ctx, repo):
    """The branch checked out in `repo`, '' when detached."""
    try:
        return ctx.tool.git(repo, "symbolic-ref", "-q", "--short", "HEAD").decode().strip()
    except (OSError, ValueError):
        return ""


def holder(ctx, record):
    """The worktree the record lies in, or will lie in once `start` has made its folder."""
    return ctx.worktree(next(p for p in record.path.resolve().parents if p.is_dir()))


def record_folder(ctx, record, repo):
    """The record's own folder (or file) as its worktree names it, which is never the work; None when the repository
    judged, `repo`, is another one. A checkout that is gone is of the repository the record was started in."""
    path, root = record.path.resolve(), holder(ctx, record)
    judged = ctx.common_dir(repo) or record.at_start().get("common") or record.opened_from("implement").get("common")
    if root is None or judged not in (None, ctx.common_dir(root)):
        return None
    inside = path.parent.relative_to(root)
    return (path.relative_to(root) if str(inside) == "." else inside).as_posix()


THEIRS = "; an edit that is a person's stays theirs, in no commit of yours: ask them to finish it or move it, and wait"


def few(names):
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


def copy(ctx, repo):
    """A free path beside `repo` for a worktree of this task, whose name is a free branch name too."""
    name = re.sub(r"[^\w-]+", "-", repo.name).strip("-") or "work"
    for n in itertools.count(1):
        path = repo.parent / (f"{name}-task" + (f"-{n}" if n > 1 else ""))
        if not path.exists() and ctx.commit(repo, f"refs/heads/{path.name}") is None:
            return path


def outside(name, folder):
    return folder is None or (name != folder and not name.startswith(folder + "/"))


def edited(ctx, repo, state):
    """The tracked files that differ from the commit in `state`, a snapshot or a run's `before`, as Git counts it. The
    snapshot compares raw bytes, so it also lists a file that a checkout changes: line endings, LFS and other filters,
    a mode Git was told not to trust. Such a file is left out while it still holds the bytes `state` saw."""
    staged = set(state["indexPaths"])
    raw = [n for n in state["workingTreePaths"] if n not in staged]
    if not raw:
        return staged
    held = ctx.tool.entries(repo, "ls-tree", "-r", "-z", "--full-tree", state["head"])
    modes = ctx.tool.git(repo, "config", "--type=bool", "--default=true", "--get", "core.fileMode").strip() == b"true"

    def clean(name):
        was, (mode, item) = state["files"][name], held.get(name, ("", ""))
        if was["kind"] != "file" or mode not in ("100644", "100755") or modes and was["executable"] != (mode == "100755"):
            return False
        try:
            return ctx.tool.file_identity(repo, name) == was \
                and ctx.tool.git(repo, "hash-object", "--", name).decode().strip() == item
        except (OSError, ValueError):
            return False

    return staged | {n for n in raw if not clean(n)}


def seen(ctx, record, repo, state):
    """What a run's `before` or `after` saw of the work. The whole-index digest is left out, because it covers the
    record's folder too; every staged path outside it is still listed."""
    folder = record_folder(ctx, record, repo)
    named = {}
    for path, found in state["explicitFiles"].items():
        for name, identity in found["files"].items() if found["kind"] == "directory" else [("", found)]:
            named[os.path.relpath(os.path.join(path, name), repo)] = identity
    return [state["head"], *({n: held[n] for n in held if outside(n, folder)} for held in (state["files"], named)),
            *([n for n in state[key] if outside(n, folder)]
              for key in ("workingTreePaths", "indexPaths", "indexWorktreeDifferPaths", "untrackedPaths"))]


def blobs(ctx, record, repo, commit):
    """{path: mode and object id} of what `commit` holds, the record's folder left out."""
    listed = ctx.tool.git(repo, "ls-tree", "-r", "-z", "--full-tree", commit)
    folder, found = record_folder(ctx, record, repo), {}
    for row in listed.split(b"\0"):
        if row:
            meta, name = row.split(b"\t", 1)
            if outside(os.fsdecode(name), folder):
                mode, _, item = meta.decode().split()
                found[os.fsdecode(name)] = f"{mode} {item}"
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
    folder = record_folder(ctx, record, repo)
    return [os.fsdecode(n) for n in listed if n and outside(os.fsdecode(n), folder)]


def changes(ctx, record, repo, before, commit):
    """{path: how it read before the work, '' when it was not there} of every path `commit` changes."""
    was = blobs(ctx, record, repo, before)
    return {name: was.get(name, "") for name in differing(ctx, record, repo, before, commit)}


def moves(record):
    """The logged moves of the place since the work now under judgement was recorded; earlier ones are history."""
    found, step = [], record.work_step()
    for event in record.events():
        if event.get("event") == "work" or (event.get("event") == "evidence" and event.get("step") == step):
            found = []
        elif event.get("event") == "place":
            found.append(event)
    return found


def worktrees(ctx, repo):
    """[(folder, commit)] of every worktree of the repository; an unborn one has no commit and is left out."""
    found, folder = [], None
    for line in ctx.tool.git(repo, "worktree", "list", "--porcelain").split(b"\n"):
        word, _, value = line.partition(b" ")
        if word == b"worktree":
            folder = Path(os.fsdecode(value))
        elif word == b"HEAD" and value.strip(b"0"):
            found.append((folder, value.decode()))
    return found


def repository(ctx, record):
    """A checkout of the record's repository: the caller's, or the one that holds the record; None when neither is."""
    if not (record.at_start().get("common") or record.opened_from(record.work_step()).get("common")):
        return None
    for repo in (ctx.worktree(), holder(ctx, record)):
        rules = records.Rules()
        if repo is not None:
            implement.same_repository(ctx, record, repo, rules, "")
            if not rules.lines:
                return repo
    return None


def tips(ctx, repo):
    """The commit of every local branch and worktree."""
    branches = ctx.tool.git(repo, "for-each-ref", "--format=%(objectname)", "refs/heads").decode().split()
    return list(dict.fromkeys([*branches, *(head for _, head in worktrees(ctx, repo))]))


def standing(ctx, record, repo, trees, lying, left=None, named=""):
    """The entry that stands for the work when no step of this record made it: what `repo` holds now, against
    `trees[0]`. `lying` are the loose files that are the person's, not this task's; `left` as flow_route.left_out,
    `named` the base in the person's words."""
    head = ctx.head(repo)
    record.log(event="work", at=records.log_stamp(records.now()), repo=str(repo), checkout=checkout(ctx, repo),
               branch=branch(ctx, repo), own=holder(ctx, record) == repo, trees=trees, content=content(ctx, record, repo, head),
               changed=changes(ctx, record, repo, trees[0], head), loose=lying, left=left, named=named, covers=f"commit {head}")


def work_changes(record):
    """{path: how it read before the work} of what implement and the ruled fixes changed."""
    changed = {}
    for ruling in record.rulings().values():
        changed.update(ruling.get("changed") or {})
    return {**changed, **(record.work().get("changed") or {})}


def branch_files(ctx, record, repo, reviewed, fix):
    """The paths `differing` finds that the branch's own commits touch between the two, not what a merge brought in.
    A merge counts for what it resolved itself, and its side is followed when it holds the work."""
    def commits(*args):
        return ctx.tool.git(repo, "rev-list", *args).decode().split("\n")[:-1]

    checked = record.work()["covers"].split()[-1]
    if not ctx.ancestor(repo, checked, fix):  # Squashed, amended or rebased: Git cannot tell whose commit is whose.
        return differing(ctx, record, repo, reviewed, fix)
    starts = [c for c in dict.fromkeys((checked, reviewed)) if ctx.holds(repo, c)]
    after = {c for start in starts for c in commits("--ancestry-path", f"{start}..{fix}")}

    own, tips, seen = set(), [fix], set()
    while tips:
        for row in commits("--first-parent", "--parents", f"{reviewed}..{tips.pop()}"):
            commit, *parents = row.split()
            if commit in seen or after and commit not in after:
                continue
            seen.add(commit)
            listed = ctx.tool.git(repo, "diff-tree", "-r", "-c", "-z", "--root", "--no-commit-id", "--name-only",
                                  "--no-renames", commit)
            own |= {os.fsdecode(n) for n in listed.split(b"\0") if n}
            # Another ticket that started from a main holding the work looks the same to Git, so its files are counted
            # too: a file too many in the report is better than one of the fix's own missing from it.
            tips += [p for p in parents[1:] if p in after]
    return [n for n in differing(ctx, record, repo, reviewed, fix) if n in own]


def as_before(ctx, record, repo, head):
    """The files of the work that read at `head` as they did before it."""
    now = blobs(ctx, record, repo, head)
    return sorted(name for name, was in work_changes(record).items() if now.get(name, "") == was)


def work_missing(ctx, record, repo, head):
    """Whether every file of the work reads at `head` as before it, with no sign that the work moved elsewhere."""
    changed = work_changes(record)
    if not changed or len(as_before(ctx, record, repo, head)) < len(changed):
        return False
    entry = record.work()
    # A later commit may have moved the work: implement's commit is in this history and Start is not the content.
    return not (ctx.ancestor(repo, entry["covers"].split()[-1], head)
                and content(ctx, record, repo, entry["trees"][0]) != content(ctx, record, repo, head))


def left_out(ctx, record, repo, head):
    """Tracked files in the record's own folder that differ from Start: delivered, and outside every comparison."""
    folder = record_folder(ctx, record, repo)
    try:
        listed = ctx.tool.git(repo, "diff-tree", "-r", "-z", "--name-only", "--no-renames",
                              record.work()["trees"][0], head)
    except (OSError, ValueError):
        return []
    return [n for n in map(os.fsdecode, listed.split(b"\0")) if n and not outside(n, folder)]


def same(ctx, record, repo):
    """Whether `repo` is a checkout of the record's repository."""
    if repo is None or ctx.worktree(repo) != repo:
        return False
    rules = records.Rules()
    implement.same_repository(ctx, record, repo, rules, "")
    entry = record.work()
    known = record.at_start().get("common") or record.opened_from(record.work_step()).get("common")
    return not rules.lines and (bool(known) or ctx.holds(repo, entry["covers"].split()[-1]))


def recorded(record):
    """(folder, branch or None) of the recorded place."""
    moved = moves(record)
    if moved:
        return Path(moved[-1]["repo"]), moved[-1].get("branch")
    entry = record.work()
    return Path(entry["repo"]), entry.get("branch")


def held(ctx, record):
    """Whether the recorded place is still the checkout it was: there, this repository, the same branch."""
    repo, name = recorded(record)
    return same(ctx, record, repo) and (name is None or branch(ctx, repo) == name)


def checkout(ctx, repo):
    """Which checkout `repo` is, whatever its path: the name Git gives a linked worktree, or 'main'; None unknown."""
    try:
        own = os.fsdecode(ctx.tool.git(repo, "rev-parse", "--git-dir")).strip()
    except (OSError, ValueError):
        return None
    own = (repo / own).resolve()
    return "main" if str(own) == ctx.common_dir(repo) else "worktree " + own.name


def loose_now(ctx, record, repo):
    head = ctx.head(repo)
    folder = record_folder(ctx, record, repo)
    found = implement.loose_files(ctx, record, repo, head) if head else []
    return [n for n in found if outside(n, folder)]


def move(ctx, record, repo, why, reason=None):
    # What lay loose when a checkout first became the judged one is not the agent's forgotten file. A later event for
    # the same checkout, under any path, keeps that list, so nothing written since is let through.
    this = checkout(ctx, repo)

    def known(entry):
        return entry["repo"] == str(repo) or (this is not None and entry.get("checkout") == this)

    seen = next(filter(known, record.logged("place")), None)
    if known(record.work()):
        lying = []
    else:
        lying = seen.get("loose", []) if seen else loose_now(ctx, record, repo)
    record.log(event="place", repo=str(repo), checkout=this, branch=branch(ctx, repo), why=why, loose=lying,
               **({"reason": reason} if reason else {}), at=records.log_stamp(records.now()))


def settle(ctx, record):
    """Move the place by itself when the rule says so; returns the line to print, or ''.

    Commands that record call it before they judge, and the move is kept only if they write.
    """
    if not record.work() or record.closed():
        return ""
    old, _ = recorded(record)
    here = ctx.worktree()
    if not same(ctx, record, here) or not branch(ctx, here):
        return ""
    if not held(ctx, record):
        why = "its branch is no longer checked out there" if same(ctx, record, old) else "the one judged is gone"
    elif here != old and ctx.ancestor(here, record.work()["covers"].split()[-1], "HEAD") \
            and str(here) not in {record.work()["repo"], *(e["repo"] for e in moves(record))}:
        why = "this checkout holds the checked commit"
    else:
        return ""
    move(ctx, record, here, why)
    return f"Judged checkout moved from {records.tilde(old)} to {records.tilde(here)}: {why}."


def accepted(record, repo):
    """The reason `repo` was accepted with although the work reads there as before, or None."""
    return next((e["reason"] for e in reversed(moves(record))
                 if e["repo"] == str(repo) and e.get("reason")), None)


def lacks_work(ctx, record, repo):
    return not accepted(record, repo) and work_missing(ctx, record, repo, ctx.head(repo))


def ways_on(ctx):
    """The way on where the work reads as before: bringing it is the way, the reason is the exception."""
    reason = 'done --here --reason "WHERE THE WORK IS"'
    return (f"bring the work here first, or stand in the checkout that holds it, then {ctx.command('done --here')} "
            f"(only if the work is already here under other names: {ctx.command(reason)})")


def here(ctx, record, rules, reason=None):
    """`--here`: judge the caller's checkout from now on; `reason` says where the work is when flow cannot see it."""
    target = ctx.worktree()
    rules.check("here-repo", record.work() and same(ctx, record, target),
                "--here needs a checkout of the repository implement worked in", ctx.command())
    rules.check("here-reason", reason is None or (records.filled(reason) and "\n" not in reason),
                "--reason says in one line where the work is", ctx.command("done --here --reason \"WHERE THE WORK IS\""))
    rules.stop()
    head = ctx.head(target)
    rules.check("here-work", reason is not None or accepted(record, target) is not None
                or not work_missing(ctx, record, target, head),
                f"none of what implement changed is in {records.tilde(target)} at {head[:12]}", ways_on(ctx))
    rules.stop()
    old, name = recorded(record)
    if (target, branch(ctx, target)) == (old, name) and reason is None:
        return ""
    move(ctx, record, target, "--here", reason)
    return f"Judged checkout moved from {records.tilde(old)} to {records.tilde(target)}: --here."


def place(ctx, record):
    """The folder later steps are judged in."""
    repo, _ = recorded(record)
    if same(ctx, record, repo):
        return repo
    raise records.Refused([f"refused: the judged checkout {records.tilde(repo)} is gone | fix: stand in another "
                           f"checkout of that repository, then {ctx.command('done --here')}"])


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


def exempt(record, repo):
    """The loose files that hold nothing open in `repo`: those that lay there when the judging moved there.

    Only a team's record has them: there the work folder is not the one that holds the record.
    """
    entry = record.work()
    moved = moves(record)
    # The work entry of a review alone holds what the person had loose, wherever that checkout is now.
    renamed = moved and moved[-1]["repo"] == str(repo) and entry.get("checkout") \
        and moved[-1].get("checkout") == entry["checkout"]
    if entry.get("loose") and (str(repo) == entry["repo"] or renamed):
        return set(entry["loose"])
    if entry.get("own", True) or not moved or str(repo) == entry["repo"] or moved[-1]["repo"] != str(repo):
        return set()
    return set(moved[-1].get("loose") or [])


def loose(ctx, record, repo, head):
    """(loose files that hold the review open, loose files only to be named)."""
    folder = record_folder(ctx, record, repo)
    found = [n for n in implement.loose_files(ctx, record, repo, head) if outside(n, folder)]
    lay = exempt(record, repo)
    return [n for n in found if n not in lay], [n for n in found if n in lay]


def linked(ctx, record):
    """Whether removing the worktree would remove this record."""
    root = ctx.worktree(record.path.parent)
    if ctx.named is not None or root is None:
        return False
    return checkout(ctx, root) not in (None, "main")
