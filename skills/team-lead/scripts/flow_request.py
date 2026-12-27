"""What the human asked for, saved with the record: their message as a copy, their own files by path and digest.

Every later check of a build compares the work with the plan, so an ask the plan dropped is seen by nobody unless
the griller and the last reviewer read the request itself.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import flow_record as records


def add_arguments(parser):
    parser.add_argument("--request", action="append",
                        help="first the human's message, saved word for word in a file, then each file or folder they gave "
                             "(repeat); or 'none: WHY'. The message is copied, their files are not")


def digest(path):
    """(digest, files) of a file or of every file in a folder, or (None, 0) when there is nothing to read."""
    if not path.is_dir():
        found = records.digest_or_none(path)
        return found, int(found is not None)
    rows = sorted((Path(folder, name).relative_to(path).as_posix(), records.digest_or_none(Path(folder, name)))
                  for folder, _, names in os.walk(path) for name in names)
    return (hashlib.sha256(repr(rows).encode("utf-8", "surrogateescape")).hexdigest() if rows else None), len(rows)


def size(path, count):
    """How much was saved, in words."""
    if path.is_dir():
        return f"{count} file{'s' * (count != 1)}"
    data = path.read_bytes()
    try:
        lines = len(data.decode("utf-8").splitlines())
    except UnicodeDecodeError:
        return f"{len(data)} bytes"
    return f"{lines} line{'s' * (lines != 1)}"


def files(record):
    """Every saved file or folder: {path, sha256, size}, the message first."""
    return [f for e in record.logged("request") for f in e["files"]]


def owed(record):
    """Whether a build that goes to a spec still has to say what was asked; a record from before this rule has not."""
    return "request" in record.at_start() and not record.logged("request")


def take(ctx, record, values, rules, fix):
    """Judge `--request` and log it. Returns the copy to make once the record holds: (from, to), or None."""
    none = [v for v in values if re.match(r"none\b", v.strip(), re.I)]
    if none:
        why = re.sub(r"^none\s*:?", "", none[0].strip(), flags=re.I).strip()
        rules.check("request-none", len(values) == 1, "--request 'none: WHY' cannot go with a file", fix)
        rules.check("placeholder", records.filled(why) and "\n" not in why,
                    "WHY stands for your reason why there is no request to save", fix)
        rules.stop()
        record.log(event="request", files=[], none=why, at=records.log_stamp(records.now()))
        return None
    rules.check("placeholder", "FILE" not in values, "FILE stands for a path", fix)
    rules.stop()
    saved, copy, first = [], None, not files(record)
    for value in values:
        source = Path(os.path.abspath(ctx.cwd / os.path.expanduser(value)))
        found, count = digest(source)
        if first and not saved:
            rules.check("request-message", found and source.is_file() and source.stat().st_size and "\n" not in str(source),
                        f"{records.tilde(source)} is not a file with the human's message; that goes first, their own "
                        "files after it", fix)
            path = free(record.path.parent / "request" / source.name, source)
            copy = (source, path)
        else:
            rules.check("request-file", found and "\n" not in str(source), f"{records.tilde(source)} is no file or folder "
                        "with anything in it", fix)
            path = source
        rules.stop()
        if str(path) not in [f["path"] for f in files(record) + saved]:
            saved.append({"path": str(path), "sha256": found, "size": size(source, count)})
    record.log(event="request", files=saved, none=None, at=records.log_stamp(records.now()))
    return copy


def free(path, source):
    """`path`, or a numbered name when another build in this folder saved a message of its own there."""
    n, found = 1, path
    while found.exists() and found.read_bytes() != source.read_bytes():
        n += 1
        found = path.with_name(f"{path.stem}-{n}{path.suffix}")
    return found


def keep(copy):
    if copy:
        copy[1].parent.mkdir(parents=True, exist_ok=True)
        copy[1].touch(0o600)
        copy[1].chmod(0o600)
        copy[1].write_bytes(copy[0].read_bytes())


# ------------------------------------------------------------ who reads it

def griller_how(record):
    paths = [f["path"] for f in files(record)]
    return [f"The human's request: {', '.join(paths)}. Read it whole, beside the plan. Which of these asks is not in the "
            "plan, and who decided that? List every one, however many, in the human's words. Look by name for what "
            "decides success, for limits and for dates: those are the easiest to lose."] if paths else []


def griller_alone(record):
    """The griller's brief that was written before anything of the request was saved, when no later one has it. Only
    briefs with an accepted return count, where there is one."""
    briefed = {e["id"] for e in record.logged("brief") if e["role"] == "griller"}
    counted = briefed & {e["id"] for e in record.logged("accept")} or briefed
    alone, saved = None, False
    for event in record.events():
        if event.get("event") == "request" and event["files"]:
            saved = True
        elif event.get("event") == "brief" and event["id"] in counted:
            if saved:
                return None
            alone = event["id"]
    return alone if saved else None


def last_review(ctx, record, of):
    """Whether a reviewer briefed now, of the return `of` or of the whole, is given the finished work."""
    import flow_tickets
    step = record.current()[0]
    if step == "review" or of or step != record.work_step():
        return step == "review"
    return len(flow_tickets.accepted(record)) == len(flow_tickets.tickets(record)) \
        and not any(flow_tickets.unmerged(ctx, record).values())


def told(ctx, record, repo, commit, rounds):
    """What the earlier `rounds` said they read, of those whose own commit holds every ticket `commit` holds."""
    import flow_tickets
    if not flow_tickets.tickets(record):
        return [e.get("spec", "") for e in rounds]
    held = {name for name, row in flow_tickets.unmerged(ctx, record, repo, commit).items() if row is None}
    return [e.get("spec", "") for e in rounds if ctx.holds(repo, e["reviewed"]) and held <= {
        name for name, row in flow_tickets.unmerged(ctx, record, repo, e["reviewed"]).items() if row is None}]


def spec_line(record, pinned, shown=str):
    """The `Spec:` line of the last review: the spec the record pins, then each request file; '' without a request."""
    paths = [f["path"] for f in files(record)]
    return "Spec: " + ", ".join(shown(Path(p)) for p in [*filter(None, [pinned]), *paths]) if paths else ""


def reviewer_how(record, pinned):
    line = spec_line(record, pinned)
    return [f"This is the last review, so hold the work to the human's request too. The findings file's line is `{line}`: "
            "read each of them whole. An ask that is missing or changed is a finding under '## Spec', in the human's "
            "words, also when the plan left it out."] if line else []


def unnamed(record, said):
    """The first request file none of the texts `said` names, by its name or as much of its path as tells it apart."""
    paths = [Path(f["path"]) for f in files(record)]
    for path in paths:
        name = path.name
        for parent in path.parents:
            if sum(str(p).endswith("/" + name) for p in paths) < 2 or not parent.name:
                break
            name = f"{parent.name}/{name}"
        if not any(re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w-])", text) for text in said):
            return name
    return None


def report_lines(record):
    """What was saved, in the agent's hands, and what reads differently now."""
    lines, saved = [], files(record)
    if saved:
        lines.append("Request, as the agent saved it: "
                     + ", ".join(f"{records.tilde(Path(f['path']))} ({f['size']})" for f in saved))
    else:
        lines += [f"No request was saved, as the agent says: {e['none']}" for e in record.logged("request")]
    late = griller_alone(record)
    if late:
        lines.append(f"The request was saved after griller's brief {late} was written, so that griller had the plan alone")
    for f in saved:
        now, _ = digest(Path(f["path"]))
        if now != f["sha256"]:
            lines.append(("A request file changed since the agent saved it: " if now else "A request file is gone or empty: ")
                         + records.tilde(Path(f["path"])))
    return lines
