"""What a route needs before its first step, for `start` and `route` alike."""
from __future__ import annotations

import os
import shlex

import flow_kinds
import flow_place
import flow_record as records
from flow_kinds import implement

HUMAN_ROUTES = ("triage", "wayfinder")
# A commit of everything Git does not ignore, made through an index of its own.
CARRY = ('"$(export GIT_INDEX_FILE="$(mktemp -u)"; git read-tree HEAD && '
         "git add -A -- :/ ':(top,exclude,glob)**/.env*' && "
         'git commit-tree -p HEAD -m \'for review\' "$(git write-tree)"; rm -f "$GIT_INDEX_FILE")"')


def add_arguments(parser):
    parser.add_argument("--mode", help="wayfinder: chart a new map, or work one ticket of it")
    parser.add_argument("--base", help="review: the commit, branch or tag the change is measured against")


def flags(route):
    """What the printed command of `route` still asks for."""
    return {"wayfinder": " --mode chart", "review": " --base COMMIT"}.get(route, "")


def check(ctx, args, rules, fix):
    """Refuse a route that cannot begin here; `fix(route)` is the command to print."""
    routes = tuple(ctx.vc.ROUTE_BRANCHES)
    rules.check("route", args.route in routes, f"the route is one of {', '.join(routes)}, not '{args.route}'",
                fix("build"))
    rules.stop()
    again = fix(args.route)
    modes = ctx.vc.ROUTE_BRANCHES["wayfinder"]
    rules.check("route-mode", args.mode in (modes if args.route == "wayfinder" else (None,)),
                f"--mode is {' or '.join(modes)}, and only a wayfinder route has one", again)
    rules.check("route-base", (args.base is not None) == (args.route == "review"),
                "a review names what it is measured against with --base, and no other route does", again)
    if args.route in HUMAN_ROUTES:
        tracker = ctx.tracker()
        there = tracker is not None and tracker.read_bytes().strip() != b""
        rules.check("tracker-file", there, f"{args.route} writes to the issue tracker, and "
                    f"{records.TRACKER} does not say which one this repository uses",
                    f"follow setup-matt-pocock-skills ({ctx.command('load setup-matt-pocock-skills')}; with nobody "
                    f"to ask, local Markdown), then {again}")
    if args.route == "review" and args.base is not None:
        root, head = ctx.worktree(), ctx.head()
        base = ctx.commit(root, args.base) if root else None
        if rules.check("base-commit", base and head, f"--base '{args.base[:40]}' is no commit in this repository", again):
            changed, new = uncommitted(ctx, root), sorted(ctx.untracked(root))
            hidden = [n for n in sorted({*changed, *new}) if secret(n)]
            new, dirty = [n for n in new if n not in hidden], [n for n in changed if n not in hidden]
            # Either commit holds the person's changes and leaves their files, index and branch alone.
            made = CARRY if new or hidden else "$(git stash create)"
            copy = f"git worktree add --detach {shlex.quote(str(root) + '-review')} {made}, and start there"
            named = ", ".join(new[:5]) + (f" and {len(new) - 5} more" if len(new) > 5 else "")
            kept = f"; it leaves out {', '.join(hidden)}, which may hold secrets" if hidden else ""
            rules.check("base-differs", ctx.tree(root, base) != ctx.tree(root, head),
                        f"nothing is committed between {args.base[:40]} and {head[:12]}, so there is nothing to review"
                        + (f" ({', '.join(hidden)} may hold secrets, so no copy takes them)"
                           if hidden and not new and not dirty else ""),
                        f"the untracked {named}: a copy made with git stash leaves such files out; this one carries "
                        f"them: {copy}{kept}" if new else f"the uncommitted changes: {copy}{kept}" if dirty else again)
    rules.stop()


def apart(ctx, record, root, rules):
    """A build or a fix begins where no tracked file is edited: at its close nobody could tell whose edits those are, and
    a check that ran on them says nothing about the commit."""
    if record.route() not in ("build", "debug") or root is None or not ctx.head(root):
        return
    folder = flow_place.record_folder(ctx, record, root)
    # Not the snapshot of `uncommitted`: it reads every file, and refuses an unfinished merge and an unreadable new file.
    rows = ctx.tool.git(root, "status", "--porcelain", "-z", "--untracked-files=no", "--no-renames", "--ignore-submodules=dirty")
    dirty = [n for n in (os.fsdecode(row[3:]) for row in rows.split(b"\0") if row) if flow_place.outside(n, folder)]
    copy = flow_place.copy(ctx, root)
    there = f" with --record {shlex.quote(str(record.path))}" if ctx.named else ""
    rules.check("start-clean", not dirty, f"tracked files hold uncommitted changes from before this task: {flow_place.few(dirty)}",
                f"leave them as they are and work beside them: git worktree add -b {copy.name} {shlex.quote(str(copy))} HEAD, "
                f"then start there{there}; or, only for edits this task is about or you made for it: commit those files "
                "alone on the task's branch, git commit -m WHY -- FILES, then start again")
    rules.stop()


def secret(name):
    """Whether a file's name says it holds secrets, as CARRY leaves out."""
    return any(part.startswith(".env") for part in name.split("/"))


def uncommitted(ctx, root):
    """The tracked files that differ from the commit checked out."""
    seen = ctx.tool.snapshot(root, ctx.head(root), ["."])
    return sorted({*seen["workingTreePaths"], *seen["indexPaths"]})


def left_out(ctx, root):
    """{"folder", "files"} of the untracked files a stash copy at `root` was made without, or None."""
    def git(*args):
        return ctx.tool.git(root, *args).decode("utf-8", "replace").strip()

    _, *parents = git("rev-list", "--parents", "--max-count=1", "HEAD").split()
    carried = len(parents) == 1 and git("show", "-s", "--format=%s", "HEAD") == "for review"
    if not carried and (len(parents) != 2 or not git("show", "-s", "--format=%s", parents[1]).startswith("index on ")):
        return None
    for folder, head in flow_place.worktrees(ctx, root):
        if head == parents[0] and folder != root and folder.is_dir():
            files = sorted(n for n in ctx.untracked(folder) if secret(n) or not carried)
            return {"folder": str(folder), "files": files} if files else None
    return None


def begin(ctx, record, args, lying=()):
    """Write the lines the route owes, and for a review what it looks at. `lying` as flow_place.standing takes it."""
    if args.mode:
        record.set("Mode", args.mode)
    else:
        record.unset("Mode")
    if args.route == "review":
        root = ctx.worktree()
        base = ctx.commit(root, args.base)
        record.set("Start", base)
        folder = flow_place.record_folder(ctx, record, root)
        flow_place.standing(ctx, record, root, [ctx.tree(root, base), ctx.tree(root, ctx.head(root))],
                            [n for n in lying if flow_place.outside(n, folder)], left_out(ctx, root),
                            "" if base.startswith(args.base.lower()) else args.base)


def stand_in(ctx, record):
    """The human cut the step that makes the code: judge what the caller's checkout holds."""
    root = ctx.worktree()
    head = ctx.head(root) if root else None
    if head is None:
        raise records.Refused(["refused: without that step the later ones judge a commit, and there is none here"
                               f" | fix: git commit the work, then {ctx.command()}"])
    trees = implement.trees_of(ctx, record, root, head) or [ctx.tree(root, head)] * 2
    flow_place.standing(ctx, record, root, trees, [])


def drop(ctx, record, steps, chosen=False):
    """Reopen `steps`: their evidence becomes history and what they pinned in the record is undone. Returns the
    files to write once the record is. `chosen`: the branch or the route itself is chosen again."""
    kinds, closed, late = flow_kinds.load(), record.evidence(), []
    # The step that was open starts again too: its start would stand before the choice made anew.
    record.unstart(record.current()[0])
    for step in reversed(steps):
        record.log(event="reopened", step=step, at=records.log_stamp(records.now()), history=True)
        record.unstart(step)
    for step in reversed(steps):
        undo = getattr(kinds.get(closed[step]["kind"]), "undo", None)
        late.append(undo(ctx, record, closed[step]) if undo else None)
    producers = ("to-spec", "to-tickets") if chosen or {"grilling", "resolve"} & set(steps) else \
        ("to-tickets",) if "to-spec" in steps else ()
    for name in producers:
        record.unread(name)
    return [write for write in late if write]
