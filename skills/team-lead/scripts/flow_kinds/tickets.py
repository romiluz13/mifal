"""The tickets of a multi-session build: flow writes the local index and pins it."""
from __future__ import annotations

import shlex
from pathlib import Path

import flow_record as records
from flow_kinds import spec

NAME = "tickets"
FLAGS = ("ticket",)
MARK = "# Tickets index (written by mifal flow)"


def add_arguments(parser):
    parser.add_argument("--ticket", action="append", help="to-tickets: one ticket file (repeat)")


def hint(ctx, record):
    return "the ticket files; flow writes their index", "--ticket FILE --ticket FILE"


def collect(ctx, record, args, rules):
    fix = ctx.command("done to-tickets --ticket FILE --ticket FILE")
    index = (ctx.cwd / spec.decided(record, "tickets")).resolve()
    rules.check("tickets-some", bool(args.ticket), "to-tickets needs at least one --ticket", fix)
    tickets = [(ctx.cwd / t).resolve() for t in args.ticket or []]
    for target in tickets:
        rules.check("ticket-file", target.is_file() and target.read_bytes().strip() != b"" and target != index,
                    f"the ticket {records.tilde(target)} is not a non-empty file of its own", fix)
    rules.check("tickets-index", not index.exists() or index.read_text(encoding="utf-8").startswith(MARK),
                f"{records.tilde(index)} exists and flow did not write it",
                f"mv {shlex.quote(str(index))} {shlex.quote(str(index) + '.bak')} && {fix}")
    rules.stop()
    pins = [[str(t), records.sha256_file(t)] for t in tickets]
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(MARK + "\n\n" + "".join(f"- {p} sha256:{d}\n" for p, d in pins), encoding="utf-8")
    digest = records.sha256_file(index)
    spec.pin(record, "tickets", index, digest)
    return {"kind": NAME, "files": [[str(index), digest], *pins], "covers": f"{len(pins)} ticket(s)"}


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
