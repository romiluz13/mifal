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
    """{name: its latest accepted form}, in the order the plan lists them, without the dropped ones."""
    return _plan(record)[0]


def dropped(record):
    """{name: the event that took it out of the build}."""
    return _plan(record)[1]


def _plan(record):
    found, out = {}, {}
    for event in record.events():
        if event.get("event") == "evidence" and event.get("step") == "to-tickets":
            found, out = {t["ticket"]: t for t in event.get("tickets", [])}, {}
        elif event.get("event") == "ticket" and event["how"] == "dropped":
            found.pop(event["ticket"], None)
            out[event["ticket"]] = event
        elif event.get("event") == "ticket":
            out.pop(event["ticket"], None)
            found[event["ticket"]] = event
    return found, out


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
    return next((e["builder"] for e in reversed(record.logged("branch")) if e.get("builder")), None)


def briefs(record, name=None):
    return [e for e in record.logged("brief") if e.get("ticket") and name in (None, e["ticket"])]


def accepts(record, name=None):
    return [e for e in record.logged("accept") if e.get("ticket") and name in (None, e["ticket"])]


def lost(accept):
    """The first file of an accepted return that is no longer as it was accepted, or None."""
    return next((path for path, said in accept["files"] if records.digest_or_none(Path(path)) != said), None)


def covers(accept, ticket):
    return ticket["digest"] in (accept["digest"], accept.get("still"))


def written(record, number):
    """Whether the worker has filled in the return of brief `number`: its form starts with the line `Closes: ID`."""
    said = next(e for e in reversed(record.logged("brief")) if e["id"] == number)
    try:
        lines = (record.path.parent / "tasks" / f"{number}.md").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return False
    return any(re.match(r"Closes:\s*[^<\s]", line) for line in lines[said["agreed"][0]:])


def standing(record):
    """{ticket name: (state, brief id)}: open, briefed, returned, accepted, changed (since that return) or lost."""
    known = tickets(record)
    found = {name: ("open", None) for name in known}
    for event in record.events():
        name = event.get("ticket")
        if name not in known or event.get("event") not in ("brief", "accept"):
            continue
        if event["event"] == "brief":
            found[name] = ("briefed", event["id"])
        else:
            state = "changed" if not covers(event, known[name]) else "lost" if lost(event) else "accepted"
            found[name] = (state, event["id"])
    return {name: ("returned", number) if state == "briefed" and written(record, number) else (state, number)
            for name, (state, number) in found.items()}


def accepted(record):
    return [name for name, (state, _) in standing(record).items() if state == "accepted"]


def unmerged(ctx, record):
    """{ticket with an accepted return: its first commit whose work is not at the caller's HEAD, or None}; empty
    outside Git."""
    import flow_place
    repo, head = ctx.worktree(), ctx.head()
    names = [name for name in tickets(record) if accepts(record, name)]
    if not (repo and head and names):
        return {}
    now = flow_place.blobs(ctx, record, repo, head)
    found = {name: missing(in_branch(ctx, record, repo, head, now, name)) for name in names}
    return {name: gone[0]["commit"] if gone else None for name, gone in found.items()}


BLOCKED = re.compile(r"\s*(?:[-*]\s+)?(?:\*\*)?Blocked by:?(?:\*\*)?:?[ \t]*(.*)$", re.I)


def blocked_line(ctx, path):
    """What a ticket says it is blocked by, in one line: Matt writes `**Blocked by:** 01`, or a heading over a list."""
    try:
        rows = [r for r in ctx.vc.scan_markdown(ctx.vc.regular_text(Path(path)))[0] if not r.fenced]
    except (OSError, UnicodeError):
        return ""
    for i, row in enumerate(rows):
        if re.match(r"#{2,6}\s+Blocked by:?\s*$", row.line, re.I):
            below = (r.line.strip().lstrip("-*").strip() for r in rows[i + 1:next(
                (j for j in range(i + 1, len(rows)) if re.match(r"#{1,6}\s", rows[j].line)), len(rows))])
            said = ", ".join(line for line in below if line)
        elif BLOCKED.match(row.line):
            said = BLOCKED.match(row.line).group(1).strip()
        else:
            continue
        return "" if re.match(r"none\b|-*$", said, re.I) else said
    return ""


def blockers(ctx, record, name, lacking):
    """[(the ticket that blocks `name`, why its work is not there yet or '')], as far as the line names tickets."""
    here, out = tickets(record), dropped(record)
    known = {**here, **out}
    titles = {}
    for other, ticket in known.items():
        try:
            first = next((x for x in Path(ticket["path"]).read_text(encoding="utf-8").splitlines() if x.startswith("# ")), "")
        except (OSError, UnicodeError):
            first = ""
        titles[other] = re.sub(r"^#\s+(?:[0-9]+[A-Za-z]?\s*[:.-]\s*)?", "", first).strip().casefold()

    def names_it(item, other):
        address = known[other].get("published")
        if address and address in item:
            return True
        found = re.match(r"\[?(?:tickets?\s+|issues?\s+)?(#?)([\w-]+)", item, re.I)
        plain = item.strip(" .").casefold()
        if not found:
            return False
        if address and found.group(1):
            return bool(re.search(rf"\b{re.escape(found.group(2))}/?$", address))
        word = found.group(2).casefold()
        return word in (other.casefold(), Path(known[other]["path"]).stem.casefold()) or plain == titles[other] != "" \
            or (word.lstrip("0") == other.casefold().lstrip("0") != "")

    line = re.sub(r"(?<!\])\([^)]*\)", "", blocked_line(ctx, here[name]["path"]))
    items = [re.sub(r"^and\s+", "", x.strip()) for x in re.split(r"[,;]|\s+and\s+|\s+&\s+", line)]
    stands, rows = standing(record), []
    for other in known:
        if other != name and any(item and names_it(item, other) for item in items):
            why = "" if other in out or stands[other][0] == "accepted" and not lacking.get(other) else \
                "not merged" if stands[other][0] == "accepted" else "not accepted"
            rows.append((other, why))
    return rows


def milestone(record):
    """(accepted, all) once two thirds are accepted and no whole-branch review was briefed since, else None.

    `implement-spec` has one review, at its end.
    """
    known, done = tickets(record), set()
    if not known or builder(record) != "implement":
        return None
    need = -(-2 * len(known) // 3)
    for event in record.events():
        name = event.get("ticket")
        if event.get("event") == "accept" and name in known and covers(event, known[name]):
            done.add(name)
        elif event.get("event") == "brief" and event["role"] == "reviewer" and not event.get("of") and len(done) >= need:
            return None
    return (len(done), len(known)) if len(done) >= need else None


def milestone_lines(ctx, record, lacking):
    """(what is due, the command that briefs it), or None."""
    reached = milestone(record)
    if not reached:
        return None
    out = [n for n in accepted(record) if lacking.get(n)]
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
    if state == "open":
        return brief_command(ctx, record, name)
    return ("once its worker returned: " if state == "briefed" else "") + ctx.command(f"accept {number}")


def stands(ctx, record, lacking):
    """[(rank, name, state, brief id, how it stands in words)], what needs the lead first."""
    rows = []
    for name, (state, number) in standing(record).items():
        said, rank = f"{name} {state}" + (f" ({number})" if number else ""), 4
        if state == "returned":
            rank = 0
        elif state == "lost":
            said, rank = f"{name}: the evidence of {number} changed", 1
        elif state == "changed":
            said, rank = f"{name} changed since {number}", 2
        elif state == "accepted":
            rank = 3 if lacking.get(name) else 7
            said += ", not merged" if rank == 3 else ", merged" if name in lacking else ""
        elif state == "briefed":
            since = next(e["at"][:19] + "Z" for e in reversed(briefs(record, name)) if e["id"] == number)
            said = f"{name} briefed ({number}, since {since})"
        else:
            held = [f"{other}: {why}" for other, why in blockers(ctx, record, name, lacking) if why]
            rank = 6 if held else 5
            said += ", blocked by " + ", ".join(held) if held else ""
        rows.append((rank, name, state, number, said))
    return sorted(rows, key=lambda row: row[0])


def commands(ctx, record):
    """What implement owes in a build of tickets, and the commands that move it: only what can be done now."""
    lacking = unmerged(ctx, record)
    rows = stands(ctx, record, lacking)
    said = "; ".join(row[4] for row in rows)
    due, review = milestone_lines(ctx, record, lacking) or ("", None)
    lines, waiting, held = [], [], []
    for rank, name, state, number, _ in rows:
        if rank == 3:
            lines.append(f"git merge {lacking[name][:12]}  (ticket {name})")
        elif state == "briefed":
            waiting.append(number)
        elif rank == 6:
            held.append(name)
        elif state != "accepted":
            lines.append(way_on(ctx, record, name, state, number))
            if state == "changed":
                lines.append(ctx.command(f'accept {number} --still "WHY"') + "  (when that return covers it as it is now)")
    owed = "Every ticket built by its brief and accepted"
    if all(row[2] == "accepted" for row in rows):
        from flow_kinds import implement
        owed, flags = implement.hint(ctx, record)
        owed = owed[0].upper() + owed[1:]
        lines.append(ctx.command(f"done implement {flags}"))
    elif not lines and waiting:
        lines.append(f"wait for the return of {both(waiting)}; `accept` checks one once it is written"
                     + (f"; {both(held)} {'are' if len(held) > 1 else 'is'} blocked until then" if held else ""))
    elif not lines:
        lines.append(brief_command(ctx, record, held[0]) + "  (every open ticket is blocked)")
    return (f"{due}{owed}. Tickets: {said}",
            ["Next: " + lines[0], *("or: " + line for line in lines[1:2]), *([review] if review else [])])


# ------------------------------------------------------------ closing implement on the merged tickets

OWES = {"open": "ticket {} is open: no brief builds it", "briefed": "ticket {} is with {}, which has not returned",
        "returned": "ticket {} has a return, {}, that is not accepted",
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


def both(names):
    return " and ".join(names) if len(names) < 3 else some(names)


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
                    f"{head[:12]}: the commit of return {event and event['id']} is not in this history and these "
                    f"files read as before it: {some(same)}", f"git merge {event and event['commit'][:12]}, then the check again (only if its "
                    "work is here under other names: "
                    + ctx.command('done implement --check CHECK --delivered "WHERE THE WORK IS"') + ")")
        latest = accepts(record, name)[-1]
        rows.append([name, latest["id"], latest["commit"]])
        notes.append(ticket_note(record, ticket, latest, found, where if absent else None))
    for name, event in dropped(record).items():
        left = {e["id"]: e for e in accepts(record, name)}.values()
        notes.append(f"Ticket {name} was dropped after building began: {event['reason']} ({event['source']})"
                     + "".join(f"; its accepted return {e['id']} at {e['commit'][:12]} is "
                               + ("still" if ctx.ancestor(repo, e["commit"], head) else "not") + " in this history" for e in left))
    if builder(record) == "implement" and milestone(record):
        notes.append("the whole-branch review due at two thirds of the tickets was not briefed through flow")
    return rows, notes


def ticket_note(record, ticket, latest, found, where):
    """One line on a ticket for the report: what flow saw of it, and what it only was told."""
    from flow_kinds import review
    rulings = {ruling["id"]: ruling for ruling in latest["rulings"]}

    def ruled(finding):
        ruling = rulings[finding["id"]]
        return (f"{ruling['id']} {ruling['verdict']}" + (f" (fix commit {ruling['fix'][:12]})" if ruling["fix"] else "")
                + f": {ruling['why']}")

    before = [n for _, _, same in found for n in same]
    said = [f"these files read here as before it: {some(before)}"] if before else []
    if where:
        said.append(f"as said with --delivered: {where}")
    said += [f"return {latest['id']} at {latest['commit'][:12]}",
             f"made {some(c[:12] for c in latest['commits'])}, files {some(latest['changed'])}"]
    for seen in latest["reviews"]:
        said += review.told(record, seen, seen["reviewed"][:12], ruled)
    if not latest["reviews"]:
        said.append("no review of its own")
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
        return f"Ticket {name}. Its work: " + "; ".join(said + latest["notes"] + latest.get("quotes", []))
    return f"Ticket {name}: " + "; ".join(said + latest["notes"] + latest.get("quotes", []))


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
