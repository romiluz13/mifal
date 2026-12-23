"""The spec of a multi-session build: one file, pinned by digest."""
from __future__ import annotations

import re

import flow_record as records

NAME = "spec"
FLAGS = ("spec",)


def add_arguments(parser):
    parser.add_argument("--spec", help="to-spec: the spec file (default: the one `branch` named)")


def decided(record, key):
    """The path `Route decision` names for `key`, pinned or not."""
    m = re.search(rf"(?:^|;)\s*{key}:\s*(?:sha256:[0-9a-f]{{64}}\s*\|\s*)?([^;]+?)\s*(?=;| at:|$)",
                  record.value("Route decision"))
    return m.group(1) if m else ""


def pin(record, key, target, digest):
    value = record.value("Route decision")
    new = re.sub(rf"((?:^|;)\s*){key}:\s*(?:sha256:[0-9a-f]{{64}}\s*\|\s*)?[^;]+?(?=;| at:|$)",
                 lambda m: f"{m.group(1)}{key}: sha256:{digest} | {target}", value, count=1)
    record.set("Route decision", new)


def hint(ctx, record):
    return "the spec file, pinned", f"--spec {decided(record, 'spec') or 'FILE'}"


def collect(ctx, record, args, rules):
    named = args.spec or decided(record, "spec")
    target = (ctx.cwd / named).resolve()
    rules.check("spec-file", bool(named) and target.is_file() and target.read_bytes().strip() != b""
                and not set("|;") & set(str(target)),
                f"the spec {records.tilde(target)} is not a non-empty file", ctx.command("done to-spec --spec FILE"))
    rules.stop()
    digest = records.sha256_file(target)
    pin(record, "spec", target, digest)
    return {"kind": NAME, "files": [[str(target), digest]], "covers": str(target)}


def verify(ctx, record, entry, rules):
    rules.check("spec-pin", bool(entry["files"]) and entry["files"][0][1] in record.value("Route decision"),
                "the Route decision no longer pins the accepted spec", "restore the pinned Route decision line")
