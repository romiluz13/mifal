"""`ticket`: a ticket added, changed or dropped after building began, with its reason and source."""
from __future__ import annotations

import shlex
from pathlib import Path

import flow_record as records
import flow_tickets
from flow_commands import show
from flow_kinds import spec

NAME = "ticket"
ORDER = 5
HELP = "record a ticket added, changed or dropped after building began"


def add_arguments(parser):
    parser.add_argument("file", help="the ticket's file, or the name of a ticket of this build")
    parser.add_argument("--dropped", action="store_true", help="the human took it out of the build: --reason in their words")
    parser.add_argument("--reason", help="why the plan changed")
    parser.add_argument("--source", help="where that was decided")
    parser.add_argument("--published", help="a new ticket: where it was published in the issue tracker")


def drop(ctx, record, args, known, name, rules):
    """Scope is the human's, so their reason and its source go into the record and the report."""
    rules.check("ticket-dropped", name, f"no ticket '{args.file}' (there are {', '.join(known)})", ctx.command())
    rules.check("ticket-last", not name or len(known) > 1, f"{name} is the last ticket, and a build needs one",
                "end the build instead: " + ctx.command("stop --help"))
    rules.stop()
    state, number = flow_tickets.standing(record)[name]
    record.log(event="ticket", ticket=name, how="dropped", path=known[name]["path"], reason=args.reason.strip(),
               source=args.source.strip(), published=known[name].get("published"), at=records.log_stamp(records.now()))
    record.write()
    print(f"Ticket {name} dropped." + (f" Its brief {number} is still out: tell its worker to stop."
                                       if state in ("briefed", "returned") else ""))
    print(show.view(ctx, record))
    return 0


def run(ctx, args):
    record = ctx.open_record()
    held = set(record.gate())
    step = record.current()[0]
    known = flow_tickets.tickets(record)
    target = Path(known[args.file]["path"]) if args.file in known else (ctx.cwd / args.file).resolve()
    again = ctx.command(f'ticket {shlex.quote(args.file)} {"--dropped " * args.dropped}--reason "WHY" --source WHERE')
    rules = records.Rules()
    rules.check("ticket-step", step == "implement" and known, f"the current step is {step}: a ticket is recorded this "
                "way while a build of several tickets is at implement",
                flow_tickets.to_implement(ctx, record) if known else ctx.command())
    rules.stop()
    said = (args.reason, args.source)
    rules.check("ticket-why", all(s and s.strip() and "\n" not in s for s in said), ("a dropped" if args.dropped else "a later")
                + " ticket needs --reason and --source, one line each", again)
    rules.check("placeholder", not {"WHY", "WHERE"} & {(s or "").strip() for s in said},
                "WHY and WHERE stand for why the plan changed and where that was decided", again)
    name = next((n for n, t in known.items() if t["path"] == str(target)), None)
    if args.dropped:
        rules.stop()
        return drop(ctx, record, args, known, name, rules)
    rules.check("ticket-file", target.is_file() and target.read_bytes().strip() != b"" and "\n" not in str(target),
                f"{records.tilde(target)} is not a non-empty file", again)
    rules.stop()
    digest = flow_tickets.digest(ctx, target)
    how = "changed" if name else "added"
    rules.check("ticket-same", not name or known[name]["digest"] != digest,
                f"ticket {name} asks for what it did, so there is nothing to record", ctx.command())
    if not name:
        paths = [str(target), *(t["path"] for t in known.values())]
        name = flow_tickets.names(paths)[str(target)]
        rules.check("ticket-names", name not in known, f"another ticket is named {name}", "rename the file, then " + again)
    published = (known.get(name) or {}).get("published") if args.published is None else args.published
    rules.check("ticket-published", (published is None and ctx.tracker_is_local()) or spec.addresses([published or ""]),
                f"the issue tracker is not local files, so say where ticket {name} was published", again + " --published URL")
    rules.stop()
    record.log(event="ticket", ticket=name, path=str(target), digest=digest, how=how, reason=args.reason.strip(),
               source=args.source.strip(), published=published, at=records.log_stamp(records.now()))
    new = [e for e in record.gate() if e not in held]
    if new:
        raise records.Refused(record.refusals(new))
    record.write()
    print(f"Ticket {name} {how}; running briefs stay valid.")
    print(show.view(ctx, record))
    return 0
