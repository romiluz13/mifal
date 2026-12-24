"""The tickets of a multi-session build: what each one said when it was accepted, and what has been built of it.

The index is pinned once and never rewritten while the build runs, because every running brief carries its digest.
A ticket added or changed later is an event of the Flow log.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import flow_record as records

STATUS = re.compile(r"(?:\*\*)?Status:(?:\*\*)?[ \t]*\S*[ \t]*$", re.I)
ENTRY = re.compile(r"- (plan|spec|ticket (\S+)) (.+) sha256:([0-9a-f]{64})(?: at (.+))?$")


def digest(ctx, path):
    """The digest of what a ticket asks for, or None when it cannot be read.

    A tracker writes into the same file: ticked boxes, the one-word Status line and the Comments section say how the
    work stands, not what it is.
    """
    try:
        rows, _, _ = ctx.vc.scan_markdown(ctx.vc.regular_text(Path(path)))
    except (OSError, UnicodeError):
        return None
    kept, comments, status = [], False, False
    for row in rows:
        if not row.fenced and re.match(r"##\s", row.line):
            comments = row.line[2:].strip().lower() == "comments"
        if comments:
            continue
        if not status and not row.fenced and STATUS.match(row.line):
            status = True
            continue
        kept.append(row.line)
    return ctx.vc.lines_digest(kept)


def names(paths):
    """{path: its short name}: the number a file name starts with, or the whole name where two share a number."""
    number = {p: re.match(r"([0-9]+[A-Za-z]?)(?=[-_. ]|$)", Path(p).stem) for p in paths}
    short = [m.group(1) if m else None for m in number.values()]
    return {p: m.group(1) if m and short.count(m.group(1)) == 1 else re.sub(r"\s+", "-", Path(p).stem)
            for p, m in number.items()}


def tickets(record):
    """{name: its latest accepted form}, in the order the plan lists them."""
    found = {}
    for event in record.events():
        if event.get("event") == "evidence" and event.get("step") == "to-tickets":
            found = {t["ticket"]: t for t in event.get("tickets", [])}
        elif event.get("event") == "ticket":
            found[event["ticket"]] = event
    return found


def written_index(index):
    """What an index flow wrote lists: (kind or ticket name, path, digest, address or None) rows."""
    rows = [ENTRY.match(line) for line in index.read_text(encoding="utf-8").splitlines()]
    return [(m.group(2) or m.group(1), (index.parent / m.group(3)).resolve(), m.group(4), m.group(5)) for m in rows if m]


def index_line(index, name, path, said, published=None):
    return (f"- {name} {Path(os.path.relpath(path, index.parent)).as_posix()} sha256:{said}"
            + (f" at {published}" if published else "") + "\n")


# ------------------------------------------------------------ where each ticket stands

def builder(record):
    """`implement`, `implement-spec`, or None for a build with no tickets."""
    return next((e["builder"] for e in reversed(record.logged("branch"))), None)


def briefs(record, name=None):
    return [e for e in record.logged("brief") if e.get("ticket") and name in (None, e["ticket"])]


def accepts(record, name=None):
    return [e for e in record.logged("accept") if e.get("ticket") and name in (None, e["ticket"])]


def lost(accept):
    """The first file of an accepted return that is no longer as it was accepted, or None."""
    return next((path for path, said in accept["files"] if records.digest_or_none(Path(path)) != said), None)


def covers(accept, ticket):
    return ticket["digest"] in (accept["digest"], accept.get("still"))


def standing(record):
    """{ticket name: (state, brief id)}: open, waits, accepted, changed (since that return) or lost."""
    known, found = tickets(record), {}
    found = {name: ("open", None) for name in known}
    for event in record.events():
        name = event.get("ticket")
        if name not in known or event.get("event") not in ("brief", "accept"):
            continue
        if event["event"] == "brief":
            found[name] = ("waits", event["id"])
        else:
            state = "changed" if not covers(event, known[name]) else "lost" if lost(event) else "accepted"
            found[name] = (state, event["id"])
    return found


def accepted(record):
    return [name for name, (state, _) in standing(record).items() if state == "accepted"]


def milestone(record):
    """(accepted, all) once two thirds are accepted and no whole-branch review was briefed since, else None.

    `implement-spec` has one review, at its end.
    """
    known, done, due = tickets(record), set(), False
    if not known or builder(record) != "implement":
        return None
    need = -(-2 * len(known) // 3)
    for event in record.events():
        name = event.get("ticket")
        if event.get("event") == "accept" and name in known and covers(event, known[name]):
            done.add(name)
            due = due or len(done) >= need
        elif event.get("event") == "brief" and event["role"] == "reviewer" and not event.get("of"):
            if len(done) >= need:
                return None
    return (len(done), len(known)) if due else None


def milestone_lines(ctx, record):
    """(what is due, the command that briefs it), or None."""
    reached = milestone(record)
    if not reached:
        return None
    repo = ctx.worktree()
    out = [n for n in accepted(record) if repo and not ctx.ancestor(repo, accepts(record, n)[-1]["commit"], "HEAD")]
    return (f"The whole-branch review is due, {reached[0]} of {reached[1]} tickets are accepted"
            + (f"; merge {', '.join(out)} here first" if out else "") + ". ",
            "Whole-branch review: "
            + ctx.command(f'brief {next_id(record)} --role reviewer --goal GOAL --done "CLAIM: CHECK" --stop RULE'))


def next_id(record):
    """The next free task number."""
    used = [p.stem.partition(".")[0] for p in (record.path.parent / "tasks").glob("*.md")]
    return max([int(n) for n in used if n.isdigit()], default=0) + 1


def brief_command(ctx, record, name, number=None):
    return ctx.command(f'brief {number or next_id(record)} --role implementer --ticket {name} --goal GOAL '
                       '--done "CLAIM: CHECK" --stop RULE')


SAYS = {"open": "{} open", "waits": "{} waits for {}", "accepted": "{} accepted ({})", "changed": "{} changed since {}",
        "lost": "{}: the evidence of {} changed"}


def corrected(ctx, record, number, name):
    """(the brief or accepted return that brief `number` corrects, or {}; whether HEAD holds its commit)."""
    base = number.partition(".")[0]
    if number == base:
        return {}, False
    same = lambda e: e["id"].partition(".")[0] == base and e["id"] != number
    found = next(filter(same, reversed(accepts(record, name))), None) or next(filter(same, reversed(briefs(record, name))), {})
    commit = found.get("commit")
    return found, bool(commit) and ctx.ancestor(ctx.worktree(), commit, "HEAD")


def way_on(ctx, record, name, state, number):
    """The command that moves a ticket that is not accepted."""
    if state == "changed":
        base, n = number.partition(".")[0], 2
        while (record.path.parent / "tasks" / f"{base}.{n}.md").exists():
            n += 1
        return brief_command(ctx, record, name, f"{base}.{n}")
    return brief_command(ctx, record, name) if state == "open" else ctx.command(f"accept {number}")


def commands(ctx, record):
    """What implement owes in a build of tickets, and the commands that move it."""
    stands = standing(record)
    said = ", ".join(SAYS[state].format(name, number) for name, (state, number) in stands.items())
    left = [(name, *stands[name]) for name in stands if stands[name][0] != "accepted"]
    due, review = milestone_lines(ctx, record) or ("", None)
    extra = [review] if review else []
    if not left:
        from flow_kinds import implement
        owed, flags = implement.hint(ctx, record)
        return f"{due}{owed[0].upper()}{owed[1:]}. Tickets: {said}", ["Next: " + ctx.command(f"done implement {flags}"), *extra]
    waiting = [t for t in left if t[1] == "waits"]
    ready = [t for t in left if t[1] != "waits"]
    # With `implement` one ticket is built at a time; `implement-spec` builds every ready one.
    first = [*waiting[:1], *ready[:1]] if builder(record) == "implement" else [*ready[:1], *waiting[:1]]
    lines = [way_on(ctx, record, *t) for t in first]
    if first[0][1] == "changed":
        lines.insert(1, ctx.command(f'accept {first[0][2]} --still "WHY"') + "  (when that return covers it as it is now)")
    return (f"{due}Every ticket built by its brief and accepted. Tickets: {said}",
            ["Next: " + lines[0], *("or: " + line for line in lines[1:2]), *extra])


# ------------------------------------------------------------ closing implement on the merged tickets

OWES = {"open": "ticket {} is open: no brief builds it", "waits": "ticket {} waits for {}",
        "changed": "ticket {} changed since {} was briefed", "lost": "ticket {}: the evidence of {} changed since it "
        "was accepted"}


def ready(ctx, record, rules):
    """Refuse each ticket that no accepted return covers as it now reads."""
    for name, (state, number) in standing(record).items():
        rules.check("ticket-open", state == "accepted", OWES.get(state, "").format(name, number),
                    way_on(ctx, record, name, state, number))


def some(names):
    """A few of `names`, and how many more there are."""
    names = list(names)
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


def in_branch(ctx, record, repo, head, now, name):
    """[(accepted return, whether `head` holds its commit, its files that read at `head` as before it)] of a ticket.

    A file that a later return of the ticket changed as well is judged by that one. `now` is what `head` holds.
    """
    latest = {e["id"]: e for e in accepts(record, name)}
    rows, later = [], set()
    for event in reversed(list(latest.values())):
        same = [n for n, was in event["changed"].items() if n not in later and now.get(n, "") == was]
        later |= set(event["changed"])
        rows.insert(0, (event, ctx.ancestor(repo, event["commit"], head), same))
    return rows


def missing(rows):
    """The first return of `in_branch` whose work is not all there, or None. A squash leaves no file as it was."""
    return next(((event, same) for event, inside, same in rows if same and not inside), None)


def delivered(ctx, record, repo, head, where, rules):
    """([ticket, return, commit] rows, notes): each accepted ticket's work is in `head`, or why flow cannot see it."""
    import flow_place
    now, rows, notes = flow_place.blobs(ctx, record, repo, head), [], []
    for name, ticket in tickets(record).items():
        found = in_branch(ctx, record, repo, head, now, name)
        absent = missing(found)
        event, same = absent or (None, [])
        rules.check("ticket-delivered", not absent or where, f"ticket {name} is not in {records.tilde(repo)} at "
                    f"{head[:12]}: the commit of return {event and event['id']} is not in this history and {some(same)} "
                    "read as before it", f"git merge {event and event['commit'][:12]}, then the check again (only if its "
                    "work is here under other names: "
                    + ctx.command('done implement --check CHECK --delivered "WHERE THE WORK IS"') + ")")
        latest = accepts(record, name)[-1]
        rows.append([name, latest["id"], latest["commit"]])
        notes.append(ticket_note(ticket, latest, found, where if absent else None))
    if builder(record) == "implement" and milestone(record):
        notes.append("the whole-branch review due at two thirds of the tickets was not briefed through flow")
    return rows, notes


def ticket_note(ticket, latest, found, where):
    """One line on a ticket for the report: what flow saw of it, and what it only was told."""
    before = [n for _, _, same in found for n in same]
    said = [f"{some(before)} read here as before it"] if before else []
    if where:
        said.append(f"as said with --delivered: {where}")
    said += [f"return {latest['id']} at {latest['commit'][:12]}",
             f"made {some(c[:12] for c in latest['commits'])}, files {some(latest['changed'])}"]
    for seen in latest["reviews"]:
        said.append(f"reviewed by {seen['reviewer']} at {seen['reviewed'][:12]}, as the findings file says, "
                    + (f"{seen['found']} finding(s)" if seen["found"] else f"no findings ({seen['scope']})"))
    if not latest["reviews"]:
        said.append("no review of its own")
    for ruling in latest["rulings"]:
        said.append(f"{ruling['id']} {ruling['verdict']}" + (f" (fix commit {ruling['fix'][:12]})" if ruling["fix"] else "")
                    + f": {ruling['why']}")
    if latest["why"]:
        said.append(f"no behaviour: {latest['why']}")
    if latest.get("still"):
        said.append(f"changed after its brief and taken as covered: {latest['covered']}")
    for event, inside, same in found:
        if not inside and not same:
            said.append(("its commit" if event["id"] == latest["id"] else f"the commit of return {event['id']}")
                        + " is not in this history; its files are changed here")
        elif not inside and event["id"] != latest["id"]:
            said.append(f"the commit of return {event['id']} is not in this history")
    name = ticket["ticket"]
    if ticket.get("how"):
        name += f" was {ticket['how']} after building began: {ticket['reason']} ({ticket['source']})"
        return f"Ticket {name}. Its work: " + "; ".join(said + latest["notes"])
    return f"Ticket {name}: " + "; ".join(said + latest["notes"])


def verify(ctx, record, entry, rules):
    """Every ticket of the plan is in the evidence, on a return that still reads as it was accepted."""
    rows = entry.get("tickets", [])
    rules.check("impl-tickets", [r[0] for r in rows] == list(tickets(record)) and bool(rows),
                "the implement evidence does not cover every ticket of the plan", "restore the record, or " + ctx.command())
    for name, number, commit in rows:
        taken = next((e for e in reversed(accepts(record, name)) if e["id"] == number and e["commit"] == commit), None)
        if rules.check("impl-accept", taken is not None, f"the log holds no accepted return {number} for ticket {name}",
                       "restore the record, or " + ctx.command()):
            gone = lost(taken)
            rules.check("accept-changed", not gone, f"the accepted return {number} of ticket {name} changed or is gone"
                        + (f" ({records.tilde(gone)})" if gone else ""),
                        f"restore the file as it was accepted, then {ctx.command()}")


def unsourced(record, sources):
    """[(ticket name, its return)] of each ticket the retro's sources name neither by return nor by name."""
    left = []
    for name in tickets(record):
        returns = {e["id"] for e in accepts(record, name)}
        seen = any(re.search(rf"(?<![\w-])tasks/{re.escape(n)}\.md\b", sources) for n in returns) \
            or re.search(rf"\bticket {re.escape(name)}(?![\w-])", sources, re.I)
        if not seen:
            left.append((name, record.path.parent / "tasks" / f"{accepts(record, name)[-1]['id']}.md"))
    return left
