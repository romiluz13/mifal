"""The bare view: the step, what it needs and the next command, in at most LIMIT bytes besides the paths."""
from __future__ import annotations

import re

import flow_kinds
import flow_place
import flow_record as records
import flow_request
from flow_kinds import grilling, review

NAME = "show"
ORDER = 0
HELP = "show the current step (also `flow` alone)"
LIMIT = 1500
# A path is as long as the user's folders are: counted, a long one would push lines out of the view.
PATHS = re.compile(r"(?<!\S)'[^'\n]*/[^'\n]*'|[^\s'\"(]*/[^\s'\")]+")


def add_arguments(parser):
    pass


# What a record nobody checked can raise: another program, or a person, may have written it.
UNREADABLE = (records.Refused, OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, RecursionError)


def team_record(ctx):
    """An open flow record at this worktree's .team/state.md, where a team lead keeps one, or None."""
    root = ctx.worktree()
    path = root / ".team" / "state.md" if root else None
    try:
        if path and path.is_file():
            found = records.Record(ctx, path, records.expanded(ctx.vc.regular_text(path), path))
            if found.is_flow() and not found.closed():
                return path
    except UNREADABLE:
        pass
    return None


def run(ctx, args):
    path = ctx.path()
    record = ctx.record() if path else None
    if not ctx.named and (record is None or not record.is_flow() or record.closed()):
        team = team_record(ctx)
        if team:
            print(f"An open flow record stands at {records.tilde(team)}. Open it: {ctx.prog} --record {ctx.typed(team)}")
            return 0
    if record is None or not record.is_flow():
        print("No open flow record. Start: " + ctx.command(records.START_EXAMPLE)
              + ("" if path else " --record PATH (outside Git the record is named)")
              + "\nNAMES: the skill bodies you read, at least " + " and ".join(records.REQUIRED_AT_START)
              + ". To print one: " + ctx.command("load NAME"))
        return 0
    if record.closed():
        print(f"This record is {record.closed()}: {records.tilde(record.path)}. No open flow record.")
        return 0
    moved = flow_place.settle(ctx, record)
    print(view(ctx, record, moved))
    return 0


def in_paths(text):
    return sum(len(p.encode("utf-8")) for p in PATHS.findall(text))


def clip(text, size):
    data = text.encode("utf-8")
    return text if len(data) <= size else data[:size - 3].decode("utf-8", "ignore") + "..."


def lessons(ctx, record):
    """Up to three retro candidates of the newest closed records of this record's worktree, each with its record. An
    old record that cannot be read is skipped."""
    root, found = ctx.worktree(record.path.parent), []
    folder = root / ".mifal" if root else record.path.parent
    for path in sorted((folder / "done").glob("*.md"), reverse=True):
        try:
            old = records.Record(ctx, path, records.expanded(ctx.vc.regular_text(path), path))
            found += [f"- {clip(ctx.vc.shown(f'{kind}: {what}'), 110)} ({ctx.vc.shown(records.tilde(path))})"
                      for _, kind, what, _ in old.evidence().get("retro", {}).get("candidates", [])]
        except UNREADABLE:
            continue
        if len(found) >= 3:
            break
    if found:
        found[0] = "If one of these earlier lessons came back, say so and rank it higher:\n" + found[0]
    return found[:3]


def next_commands(ctx, record, step, row):
    """What the step owes and the exact next commands: a load per unread body, before anything that closes it."""
    if step == "branch":
        return ("Ask Matt's branch: one session, or a spec and tickets",
                ["Next: " + ctx.command('branch no --reason "WHY"'),
                 "or: " + ctx.command("branch yes --spec FILE --tickets FILE --builder implement"
                                     + " --request FILE" * flow_request.owed(record))])
    if step in records.TRACKER_STEPS and ctx.tracker_missing():
        known = "setup-matt-pocock-skills" in record.read_names()
        return (f"first {records.TRACKER}, which setup-matt-pocock-skills writes (with the human away, its local "
                "Markdown tracker)", ["Next: " + ctx.command("" if known else "load setup-matt-pocock-skills")])
    kind = flow_kinds.load().get(row.evidence if row else step)
    if step not in ("retro", "report") and record.past_review(step):
        owed = review.unfinished(ctx, record)
        if owed:
            return owed
    loads = ["Next: " + ctx.command(f"load {name}") for name in record.missing_reads(row)]
    if hasattr(kind, "commands"):
        owed, commands = kind.commands(ctx, record)
        # Whoever reads the bodies works on without asking flow again, so where the first run goes is said with them.
        runs = ["then: " + line.split(": ", 1)[1] for line in commands if " run --out " in line]
        return owed, loads + runs[:1] if loads else commands
    if kind is None:
        return f"{row.evidence}: this version of flow cannot close this step", loads or ["Next: " + ctx.command()]
    owed, flags = kind.hint(ctx, record)
    return owed, loads or ["Next: " + ctx.command(f"done {step} {flags}".rstrip())]


def place_lines(ctx, record, step, moved):
    """Where a build is judged, shown from review on."""
    lines = []
    if flow_place.linked(ctx, record):
        lines.append("This is a linked worktree: removing it removes this record.")
    if not (step == "review" or record.past_review(step)) or not record.work():
        return lines
    where = flow_place.judged(ctx, record)
    if moved:
        lines.append(clip(moved, 200) + " It is logged if you record from here.")
    lines.append("Judged: " + where)
    other = flow_place.elsewhere(ctx, record)
    if other and flow_place.lacks_work(ctx, record, other):
        lines.append(f"You stand in {records.tilde(other)}, which holds other content and not the work. Review in "
                     f"{records.tilde(flow_place.place(ctx, record))}.")
    elif other:
        lines.append(f"You stand in {records.tilde(other)}, which holds other content. To judge it: "
                     + ctx.command("done --here"))
    return lines


def view(ctx, record, moved=""):
    step, row = record.current()
    steps = [r.step for r in record.steps()]
    where = f" ({steps.index(step) + 1} of {len(steps)})" if step in steps else ""
    head = [f"Flow {record.route()} | step: {step}{where}", "Goal: " + clip(record.goal(), 100),
            *place_lines(ctx, record, step, moved)]
    owed, tail = next_commands(ctx, record, step, row)
    needed = record.needed_reads(row)
    optional = [n for n, _, _ in row.skills if n in records.GRILLING_SKILLS] if row else []
    if optional and grilling.in_repository(record):
        optional = ["grill-with-docs"]
    missing = record.missing_reads(row) if row else []
    offers = row.offers if row else ()
    design = [o for o in offers if o[1] == "frontend-design" or "direction round" in o[0]]
    offers = [o for o in offers if o not in design]
    design = design if record.applies("UX") else []  # offered only where a screen changes
    if needed:
        how = ". `load NAME` prints one; add --have if your skill tool already returned it" if missing else ""
        head.append("Load: " + ", ".join(f"{n} ({'to read' if n in missing else 'read'})" for n in needed) + how)
    if optional:
        head.append("Skills if you interview: " + ", ".join(optional))
    head.append("Evidence: " + owed)
    rest = []
    if offers:
        rest.append("Offers: " + "; ".join(f"if {c}: {s}" for c, s in offers))
    later = [s for s in steps[steps.index(step) + 1:] if not record.is_cut(s)] + ["report"] if step in steps else []
    if later:
        rest.append("Then: " + ", ".join(later))
    if row:
        # Only where a clear is due does a reader need to know that nothing does it for them.
        rest.append(f"Boundary: {row.boundary}" + " (flow never clears your context)" * (row.boundary != "continue"))
    holds = record.gate() + [line.strip()[5:].strip() for line in record.text.splitlines()
                             if re.match(r"^\s*(?:- )?Hold:", line)]
    waiting = [line.strip() for line in record.section("Waiting on you") if line.strip()]
    more = [f"Hold: {clip(h, 160)}" for h in holds] + [f"Waiting on you: {clip(w, 140)}" for w in waiting]
    # With a screen declared, design is offered where the view never cuts: after it, the screen is built.
    commands = "\n".join([*tail, *["Offers for the screen: " + "; ".join(f"if {c}: {s}" for c, s in design)] * bool(design)])
    # The next command is never cut: what is above it gives way first.
    limit = LIMIT + in_paths("\n".join([*head, commands]))
    above = clip("\n".join(head), limit - len(commands.encode("utf-8")) - 2)
    essential = above + "\n" + commands
    room = limit - len(essential.encode("utf-8")) - 1
    note = f"(more in {records.tilde(record.path)})"
    words = len(note.encode("utf-8")) - in_paths(note)
    extra, dropped = [], False
    earlier = lessons(ctx, record) if step == "retro" else []
    for line in more + earlier + rest:
        # A lesson's record path is the user's folders too: it costs no lesson its place.
        size = len(line.encode("utf-8")) + 1 - (in_paths(line) if line in earlier else 0)
        if line in earlier[1:] and earlier[0] not in extra:
            continue
        if size <= room - words - 1:
            extra.append(line)
            room -= size
        else:
            dropped = dropped or line in more
    # The record holds the holds and what waits, and nothing else that could be left out here.
    if dropped and words < room:
        extra.append(note)
    return "\n".join([essential, *extra])
