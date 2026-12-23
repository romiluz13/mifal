"""The bare view: the step, what it needs and the next command, in at most LIMIT bytes."""
from __future__ import annotations

import re

import flow_kinds
import flow_record as records

NAME = "show"
ORDER = 0
HELP = "show the current step (also `flow` alone)"
LIMIT = 1500


def add_arguments(parser):
    pass


def run(ctx, args):
    path = ctx.path()
    record = ctx.record() if path else None
    if record is None or not record.is_flow():
        print("No open flow record. Start: " + ctx.command(
            "start build --goal GOAL --done \"CLAIM: CHECK\" --read engineering-workflow,ask-matt")
              + ("" if path else " --record PATH (outside Git the record is named)"))
        return 0
    print(view(ctx, record))
    return 0


def clip(text, size):
    data = text.encode("utf-8")
    return text if len(data) <= size else data[:size - 3].decode("utf-8", "ignore") + "..."


def next_command(ctx, record, step, row):
    """The exact next command, and what the step owes."""
    if step == "branch":
        return ("Ask Matt's branch: one session, or a spec and tickets",
                ctx.command('branch no --reason "WHY"'),
                "or: " + ctx.command("branch yes --spec FILE --tickets FILE --builder implement"))
    if step == "report":
        return "report the result", ctx.command(), ""
    kind = flow_kinds.load().get(row.evidence)
    if kind is None:
        first = record.needed_reads(row)
        command = ctx.command(f"load {first[0]}") if first else ctx.command()
        return f"{row.evidence}: this version of flow cannot close this step", command, ""
    owed, flags = kind.hint(ctx, record)
    missing = record.missing_reads(row)
    read = f" --read {','.join(missing)}" if missing else ""
    return owed, ctx.command(f"done {step}{read} {flags}"), ""


def view(ctx, record):
    step, row = record.current()
    steps = [r.step for r in record.steps()]
    where = f" ({steps.index(step) + 1} of {len(steps)})" if step in steps else ""
    head = [f"Flow {record.route()} | step: {step}{where}", "Goal: " + clip(record.goal(), 100)]
    owed, command, other = next_command(ctx, record, step, row)
    needed = record.needed_reads(row)
    optional = [n for n, _, only in row.skills if only is None and n not in needed] if row else []
    missing = record.missing_reads(row) if row else []
    if needed:
        head.append("Load: " + ", ".join(f"{n} ({'to read' if n in missing else 'read'})" for n in needed)
                    + "  in ~/.agents/skills/NAME/SKILL.md, or: " + ctx.command("load NAME"))
    if optional:
        head.append("Skills if you interview: " + ", ".join(optional))
    head.append("Evidence: " + owed)
    tail = ["Next: " + command] + ([other] if other else [])
    rest = []
    later = steps[steps.index(step) + 1:] + ["report"] if step in steps else []
    if later:
        rest.append("Then: " + ", ".join(later))
    if row and row.offers:
        rest.append("Offers: " + "; ".join(f"if {c}: {s}" for c, s in row.offers))
    if row:
        rest.append(f"Boundary: {row.boundary} (flow never clears your context)")
    holds = record.gate() + [line.strip()[5:].strip() for line in record.text.splitlines()
                             if re.match(r"^\s*(?:- )?Hold:", line)]
    waiting = [line.strip() for line in record.section("Waiting on you") if line.strip()]
    more = [f"Hold: {clip(h, 160)}" for h in holds] + [f"Waiting on you: {clip(w, 140)}" for w in waiting]
    commands = "\n".join(tail)
    # The next command is never cut: what is above it gives way first.
    above = clip("\n".join(head), LIMIT - len(commands.encode("utf-8")) - 2)
    essential = above + "\n" + commands
    room = LIMIT - len(essential.encode("utf-8")) - 1
    note = f"(more in {records.tilde(record.path)})"
    extra, dropped = [], False
    for line in more + rest:
        size = len(line.encode("utf-8")) + 1
        if size <= room - len(note.encode("utf-8")) - 1:
            extra.append(line)
            room -= size
        else:
            dropped = True
    if dropped and len(note.encode("utf-8")) < room:
        extra.append(note)
    return "\n".join([essential, *extra])
