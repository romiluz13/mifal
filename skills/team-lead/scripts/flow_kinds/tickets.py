"""The tickets of a multi-session build: flow writes the local index and pins it, or reuses the one it wrote."""
from __future__ import annotations

import shlex
from pathlib import Path

import flow_record as records
import flow_tickets
from flow_kinds import spec

NAME = "tickets"
FLAGS = ("ticket", "published")
MARK = "# Tickets index (written by mifal flow)"
ABOUT = ("Boxes, a one-word Status line and '## Comments' may change; any other change to a ticket is a changed plan.\n"
         "Tickets added or changed after building began are in the record's Flow log.\n")


def add_arguments(parser):
    parser.add_argument("--ticket", action="append", help="to-tickets: one ticket file (repeat)")


def index_of(ctx, record):
    return (ctx.cwd / spec.decided(record, "tickets")).resolve()


def ours(index):
    try:
        return index.read_text(encoding="utf-8").startswith(MARK)
    except (OSError, UnicodeError):
        return False


def hint(ctx, record):
    online = "" if ctx.tracker_is_local() else " --published URL"
    owed = ("the ticket files, one file per ticket (with an online tracker, save each issue's body to a file); flow "
            "writes their index" + (", and where each was published, one --published per --ticket in the same order"
                                  if online else ""))
    index = index_of(ctx, record)
    if index.is_file() and ours(index) and flow_tickets.written_index(index):
        return owed + ". An index is there: with no --ticket its unchanged plan is reused", ""
    return owed, " ".join([f"--ticket FILE{online}"] * 2)


def accepted_before(record):
    """[(what, path, digest)] of the plan and spec this record accepted, for the index to hold the tickets to."""
    evidence = record.evidence()
    return [(what, *evidence[step]["files"][0]) for what, step in (("plan", "grilling"), ("spec", "to-spec"))
            if evidence.get(step, {}).get("files")]


def reuse(ctx, record, index, rules, fix):
    """The tickets of an index flow wrote earlier, when nothing they rest on changed since."""
    rows = flow_tickets.written_index(index)
    now = {what: digest for what, _, digest in accepted_before(record)}
    found = []
    for name, path, digest, published in rows:
        if name in ("plan", "spec"):
            rules.check("reuse-basis", now.get(name) == digest, f"the {name} changed since these tickets were "
                        "accepted, so they may no longer fit it", f"settle the tickets anew, then {fix}")
            continue
        rules.check("reuse-ticket", flow_tickets.digest(ctx, path) == digest,
                    f"ticket {name} changed since it was accepted ({records.tilde(path)})",
                    f"restore it, or settle the tickets anew, then {fix}")
        found.append({"ticket": name, "path": str(path), "digest": digest, "published": published})
    rules.check("tickets-some", found, "to-tickets needs at least one --ticket", fix)
    return found


def collect(ctx, record, args, rules):
    fix = ctx.command("done to-tickets --ticket FILE --ticket FILE")
    index = index_of(ctx, record)
    written = index.exists()
    rules.check("tickets-index", not written or ours(index), f"{records.tilde(index)} exists and flow did not write it",
                f"mv {shlex.quote(str(index))} {shlex.quote(str(index) + '.bak')} && {fix}")
    rules.stop()
    if not args.ticket and written:
        found = reuse(ctx, record, index, rules, fix)
        rules.check("tickets-published", args.published is None, "a reused plan keeps the addresses in its index", fix)
        rules.stop()
    else:
        rules.check("tickets-some", bool(args.ticket), "to-tickets needs at least one --ticket", fix)
        paths = list(dict.fromkeys(str((ctx.cwd / t).resolve()) for t in args.ticket or []))
        for target in map(Path, paths):
            rules.check("ticket-file", target.is_file() and target.read_bytes().strip() != b"" and target != index
                        and "\n" not in str(target),
                        f"the ticket {records.tilde(target)} is not a non-empty file of its own", fix)
        rules.stop()
        named = flow_tickets.names(paths)
        twice = sorted({n for n in named.values() if list(named.values()).count(n) > 1})
        rules.check("ticket-names", not twice, f"two tickets are named {', '.join(twice)}", f"rename one file, then {fix}")
        rules.stop()
        published = spec.addresses(args.published or [])
        rules.check("tickets-published", published is not None and len(set(published)) == len(published)
                    and len(published) in ((0, len(paths)) if ctx.tracker_is_local() else (len(paths),)),
                    "to-tickets needs one --published for each --ticket, in the same order: where it was published",
                    ctx.command("done to-tickets --ticket FILE --published URL --ticket FILE --published URL"))
        rules.stop()
        found = [{"ticket": named[p], "path": p, "digest": flow_tickets.digest(ctx, p), "published": address}
                 for p, address in zip(paths, published or [None] * len(paths))]
        index.parent.mkdir(parents=True, exist_ok=True)
        index.write_text("".join([MARK, "\n\n", ABOUT, "\n",
                                  *(flow_tickets.index_line(index, *row) for row in accepted_before(record)),
                                  *(flow_tickets.index_line(index, "ticket " + t["ticket"], t["path"], t["digest"],
                                                            t["published"])
                                    for t in found)]), encoding="utf-8")
    digest = records.sha256_file(index)
    spec.pin(record, "tickets", index, digest)
    return {"kind": NAME, "files": [[str(index), digest]], "tickets": found, "covers": f"{len(found)} ticket(s)"}


def undo(ctx, record, entry):
    """The index says it is no longer accepted; the list as it was stays beside the record."""
    spec.unpin(record, "tickets")
    index = Path(entry["files"][0][0])

    def write():
        if index.is_file() and index.read_text(encoding="utf-8").startswith(MARK):
            kept = records.keep(record, index, "tickets")
            index.write_text(f"{MARK}\n\nThese tickets are no longer accepted: flow went back. The list as it was: "
                             f"{kept}\n", encoding="utf-8")

    return write


def verify(ctx, record, entry, rules):
    spec.verify_pin(record, entry, rules, "tickets-pin", "tickets")
    for name, ticket in flow_tickets.tickets(record).items():
        path = Path(ticket["path"])
        rules.check("ticket-changed", flow_tickets.digest(ctx, path) == ticket["digest"],
                    f"ticket {name} changed since it was accepted ({records.tilde(path)}); only its boxes, Status and "
                    "Comments may", "restore it, or record the change (add --dropped when the human took it out): "
                    + ctx.command(f'ticket {shlex.quote(str(path))} --reason "WHY" --source WHERE'))
