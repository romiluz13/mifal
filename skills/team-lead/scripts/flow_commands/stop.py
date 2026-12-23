"""`stop`: close a record as unfinished, never as done."""
from __future__ import annotations

import flow_record as records
import flow_report

NAME = "stop"
ORDER = 7
HELP = "close the open record as unfinished"


def add_arguments(parser):
    parser.add_argument("--reason", help="why the work stops unfinished")


def run(ctx, args):
    record = ctx.open_record()
    again = ctx.command("stop --reason \"WHY\"")
    rules = records.Rules()
    rules.check("stop-reason", records.filled(args.reason) and "\n" not in args.reason, "stop needs your reason", again)
    rules.stop()
    reason = args.reason.strip()
    left = flow_report.open_steps(record)
    record.set("Next gate", f"stopped: {reason}")
    where = flow_report.close(ctx, record, "stopped", records.now())
    print(f"Stopped unfinished: {reason}. Not done: {', '.join(left) or 'report'}.\nRecord: {records.tilde(where)}")
    return 0
