"""`ticket`: a ticket added or changed after building began, with its reason and source."""
from __future__ import annotations

import shlex

import flow_record as records
import flow_tickets
from flow_commands import show
from flow_kinds import spec

NAME = "ticket"
ORDER = 5
HELP = "record a ticket added or changed after building began"


def add_arguments(parser):
    parser.add_argument("file")
    parser.add_argument("--reason", help="why the plan changed")
    parser.add_argument("--source", help="where that was decided")
    parser.add_argument("--published", help="a new ticket: where it was published in the issue tracker")


def run(ctx, args):
    record = ctx.open_record()
    held = set(record.gate())
    step = record.current()[0]
    target = (ctx.cwd / args.file).resolve()
    again = ctx.command(f'ticket {shlex.quote(args.file)} --reason "WHY" --source WHERE')
    known = flow_tickets.tickets(record)
    rules = records.Rules()
    rules.check("ticket-step", step == "implement" and known, f"the current step is {step}: a ticket is recorded this "
                "way while a build of several tickets is at implement", ctx.command())
    rules.stop()
    said = (args.reason, args.source)
    rules.check("ticket-why", all(s and s.strip() and "\n" not in s for s in said), "a later ticket needs --reason and "
                "--source, one line each", again)
    rules.check("placeholder", not {"WHY", "WHERE"} & {(s or "").strip() for s in said},
                "WHY and WHERE stand for why the plan changed and where that was decided", again)
    rules.check("ticket-file", target.is_file() and target.read_bytes().strip() != b"" and "\n" not in str(target),
                f"{records.tilde(target)} is not a non-empty file", again)
    rules.stop()
    digest = flow_tickets.digest(ctx, target)
    name = next((n for n, t in known.items() if t["path"] == str(target)), None)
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
