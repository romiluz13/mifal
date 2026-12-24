"""The spec of a multi-session build: one file, pinned by digest."""
from __future__ import annotations

import re

import flow_record as records

NAME = "spec"
FLAGS = ("spec", "published")


def add_arguments(parser):
    parser.add_argument("--spec", help="to-spec: the spec file (default: the one `branch` named)")
    parser.add_argument("--published", action="append", help="to-spec, to-tickets: where the spec, or each ticket in "
                                                             "the order of --ticket, was published in the issue tracker")


def clause(key):
    """`Route decision`'s `key: [sha256:DIGEST | ]PATH`: what precedes the value, then the path."""
    return rf"((?:^|;)\s*){key}:\s*(?:sha256:[0-9a-f]{{64}}\s*\|\s*)?([^;]+?)(?=;| at:|$)"


def decided(record, key):
    """The path `Route decision` names for `key`, pinned or not."""
    m = re.search(clause(key), record.value("Route decision"))
    return m.group(2).strip() if m else ""


def pin(record, key, target, digest):
    record.set("Route decision", re.sub(clause(key), lambda m: f"{m.group(1)}{key}: sha256:{digest} | {target}",
                                        record.value("Route decision"), count=1))


def unpin(record, key):
    """Leave `Route decision` naming the file, with nothing accepted of it."""
    if record.value("Route decision"):
        record.set("Route decision", re.sub(clause(key), lambda m: f"{m.group(1)}{key}: {m.group(2).strip()}",
                                            record.value("Route decision"), count=1))


def undo(ctx, record, entry):
    unpin(record, "spec")


def verify_pin(record, entry, rules, rid, what):
    rules.check(rid, bool(entry["files"]) and entry["files"][0][1] in record.value("Route decision"),
                f"the Route decision no longer pins the accepted {what}", "restore the pinned Route decision line")


def addresses(values):
    """Each address as given, or None when one is blank, a printed placeholder or more than a line."""
    return values if all(records.filled(v) and "\n" not in v for v in values) else None


def hint(ctx, record):
    flags = f"--spec {decided(record, 'spec') or 'FILE'}"
    human = ". Say in it what only the human can set up (accounts, keys, dashboards), or that there is nothing"
    if ctx.tracker_is_local():
        return "the spec file, pinned" + human, flags
    return "the spec file, pinned, and where it was published in the issue tracker" + human, flags + " --published URL"


def collect(ctx, record, args, rules):
    named = args.spec or decided(record, "spec")
    target = (ctx.cwd / named).resolve()
    rules.check("spec-file", bool(named) and target.is_file() and target.read_bytes().strip() != b""
                and not set("|;") & set(str(target)),
                f"the spec {records.tilde(target)} is not a non-empty file", ctx.command("done to-spec --spec FILE"))
    published = addresses(args.published or [])
    rules.check("spec-published", published is not None and len(published) in ((0, 1) if ctx.tracker_is_local() else (1,)),
                f"the issue tracker is not local files, so to-spec closes with where the spec was published ({records.TRACKER})",
                ctx.command(f"done to-spec {hint(ctx, record)[1]}"))
    rules.stop()
    digest = records.sha256_file(target)
    pin(record, "spec", target, digest)
    return {"kind": NAME, "files": [[str(target), digest]], "published": published, "covers": str(target)}


def verify(ctx, record, entry, rules):
    verify_pin(record, entry, rules, "spec-pin", "spec")
