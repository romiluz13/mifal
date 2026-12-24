"""What a route needs before its first step, for `start` and `route` alike."""
from __future__ import annotations

import shlex

import flow_kinds
import flow_place
import flow_record as records
from flow_kinds import implement

HUMAN_ROUTES = ("triage", "wayfinder")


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
        there = tracker.is_file() and tracker.read_bytes().strip() != b""
        rules.check("tracker-file", there, f"{args.route} writes to the issue tracker, and "
                    f"{records.tilde(tracker)} does not say which one this repository uses",
                    f"follow setup-matt-pocock-skills ({ctx.command('load setup-matt-pocock-skills')}; with nobody "
                    f"to ask, local Markdown), then {again}")
    if args.route == "review" and args.base is not None:
        root, head = ctx.worktree(), ctx.head()
        base = ctx.commit(root, args.base) if root else None
        if rules.check("base-commit", base and head, f"--base '{args.base[:40]}' is no commit in this repository", again):
            dirty = bool(uncommitted(ctx, root))
            # A stash commit holds the person's changes and leaves their files alone.
            copy = f"git worktree add --detach {shlex.quote(str(root) + '-review')} $(git stash create), and start there"
            rules.check("base-differs", ctx.tree(root, base) != ctx.tree(root, head),
                        f"nothing is committed between {args.base[:40]} and {head[:12]}, so there is nothing to review",
                        f"the uncommitted changes: {copy}" if dirty else again)
    rules.stop()


def uncommitted(ctx, root):
    """The tracked files that differ from the commit checked out."""
    seen = ctx.tool.snapshot(root, ctx.head(root), ["."])
    return sorted({*seen["workingTreePaths"], *seen["indexPaths"]})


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
        folder = flow_place.record_folder(ctx, record)
        flow_place.standing(ctx, record, root, [ctx.tree(root, base), ctx.tree(root, ctx.head(root))],
                            [n for n in lying if flow_place.outside(n, folder)])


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
