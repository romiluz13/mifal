"""The tickets of a multi-session build: what each one said when it was accepted, and what has been built of it.

The index is pinned once and never rewritten while the build runs, because every running brief carries its digest.
A ticket added or changed later is an event of the Flow log.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import NamedTuple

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


def lives(record, until=None):
    """Each ticket the build has or had, with its own events and its drop: a name taken again is another ticket.
    `until`: as it was after that many events."""
    found = []
    for event in record.events()[:until]:
        kind, name = event.get("event"), event.get("ticket")
        if kind == "evidence" and event.get("step") == "to-tickets":
            found = [{"ticket": t, "events": [], "dropped": None} for t in event.get("tickets", [])]
            continue
        if kind == "reopened" and event.get("step") == "to-tickets":
            found = []
            continue
        life = next((x for x in reversed(found) if x["ticket"]["ticket"] == name), None) if name else None
        if kind == "ticket" and event["how"] == "dropped":
            if life:
                life["dropped"] = event
        elif kind == "ticket":
            if life and not (life["dropped"] and life["ticket"]["digest"] != event["digest"]):
                life.update(ticket=event, dropped=None)
            else:
                found.append({"ticket": event, "events": [], "dropped": None})
        elif kind in ("brief", "accept") and life:
            life["events"].append(event)
    return found


def tickets(record):
    """{name: its latest accepted form}, in the order the plan lists them, without the dropped ones."""
    return {x["ticket"]["ticket"]: x["ticket"] for x in lives(record) if not x["dropped"]}


def dropped(record):
    """The tickets taken out of the build, as `lives` tells them."""
    return [x for x in lives(record) if x["dropped"]]


def of_ticket(record, kind, name):
    """The `kind` events of the ticket that has `name` now, or had it last."""
    return next((([e for e in x["events"] if e["event"] == kind]) for x in reversed(lives(record))
                 if x["ticket"]["ticket"] == name), [])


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
    return record.builder() if tickets(record) else None


def to_implement(ctx, record):
    """The command that leads to implement, where tickets are built: back to it once it closed."""
    return ctx.command('back implement --reason "WHY"' if "implement" in record.evidence() else "")


def briefs(record, name):
    return of_ticket(record, "brief", name)


def accepts(record, name):
    return of_ticket(record, "accept", name)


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
    found = {}
    for life in lives(record):
        if life["dropped"]:
            continue
        ticket, name = life["ticket"], life["ticket"]["ticket"]
        found[name] = ("open", None)
        for event in life["events"]:
            state = "briefed" if event["event"] == "brief" else "changed" if not covers(event, ticket) \
                else "lost" if lost(event) else "accepted"
            found[name] = (state, event["id"])
    return {name: ("returned", number) if state == "briefed" and written(record, number) else (state, number)
            for name, (state, number) in found.items()}


def accepted(record):
    return [name for name, (state, _) in standing(record).items() if state == "accepted"]


def unmerged(ctx, record, repo=None, head=None):
    """{ticket with an accepted return: its first `Landed` whose work is not at `head`, or None}; by default at the
    caller's HEAD, and empty outside Git."""
    import flow_place
    repo = repo or ctx.worktree()
    head = head or ctx.head()
    known = {name: accepts(record, name) for name in tickets(record)}
    if not (repo and head and any(known.values())):
        return {}
    now = flow_place.blobs(ctx, record, repo, head)
    return {name: missing(in_branch(ctx, repo, head, now, events)) for name, events in known.items() if events}


BLOCKED = re.compile(r"\s*(?:[-*]\s+)?(?:\*\*)?Blocked by:?(?:\*\*)?:?[ \t]*(.*)$", re.I)
NOBODY = re.compile(r"(?:none|nothing|n/?a)\b|-*$", re.I)


def listed_below(lines):
    """The items of the list, or the one paragraph, that follows a label; a checklist is the ticket's own."""
    found, inside = [], False
    for line in lines:
        item = re.match(r"\s*[-*]\s+(?!\[[ xX]\])(.+)", line)
        if item:
            found.append(item.group(1).strip())
        elif line.strip() and (found and not inside or re.match(r"\s*(?:#|[-*]\s|\*\*[^*]+:)", line)):
            break
        elif line.strip():
            found.append(line.strip())
        inside = bool(line.strip()) and not item
    return found


def blocked_line(ctx, path):
    """What a ticket says it is blocked by, in one line: Matt writes `**Blocked by:** 01`, or a heading over a list."""
    try:
        rows = [r for r in ctx.vc.scan_markdown(ctx.vc.regular_text(Path(path)))[0] if not r.fenced]
    except (OSError, UnicodeError):
        return ""
    for i, row in enumerate(rows):
        label = BLOCKED.match(row.line)
        if re.match(r"#{2,6}\s+Blocked by:?\s*$", row.line, re.I) or label and not label.group(1).strip():
            said = ", ".join(listed_below(r.line for r in rows[i + 1:]))
        elif label:
            said = label.group(1).strip()
        else:
            continue
        return re.sub(r"\*\*|`", "", said)
    return ""


def title(ticket):
    """The heading of a ticket's file without its number, or ''."""
    try:
        first = next((x for x in Path(ticket["path"]).read_text(encoding="utf-8").splitlines() if x.startswith("# ")), "")
    except (OSError, UnicodeError):
        return ""
    return re.sub(r"^#\s+(?:[0-9]+[A-Za-z]?\s*[:.-]\s*)?", "", first).strip().casefold()


def blockers(ctx, record, name, lacking):
    """(what the ticket says it is blocked by, '' for nothing; [(a ticket that blocks it, how that stands, whether that
    holds it up)]; whether the line was read whole)."""
    here = tickets(record)
    known = {**{x["ticket"]["ticket"]: x["ticket"] for x in dropped(record)}, **here}
    titles = {other: title(ticket) for other, ticket in known.items()}

    def reads(item):
        """(the ticket an item names or None, whether it says nothing else)."""
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", item).strip(" .")
        found = re.match(r"(?:tickets?\s+|issues?\s+)?(?:(?:[\w.-]+/)+(?=[\w-]+\.md\b))?(#?)([\w-]+)(?:\.md\b)?(.*)", plain, re.I)
        for other, ticket in known.items():
            address, title = ticket.get("published"), titles[other]
            if address and re.search(re.escape(address) + r"(?![\w/])", item):
                return other, plain.replace(address, "").strip(" :.-").casefold() in ("", title)
            if title and plain.casefold() == title:
                return other, True
            if not found:
                continue
            word = found.group(2).casefold()
            if re.search(rf"\b{re.escape(word)}/?$", address) if address and found.group(1) else \
                    word in (other.casefold(), Path(ticket["path"]).stem.casefold()) \
                    or word.lstrip("0") == other.casefold().lstrip("0") != "":
                return other, found.group(3).strip(" :.-\u2013\u2014").casefold() in ("", title)
        return None, False

    line = blocked_line(ctx, here[name]["path"])
    if NOBODY.match(line):
        named = any(reads(word)[0] not in (None, name) for word in line.split())
        return line if named else "", [], not named
    bare, asides = re.sub(r"(?<!\])\([^)]*\)", "", line), " ".join(re.findall(r"(?<!\])\(([^)]*)\)", line))
    items = [x for x in (re.sub(r"^and\s+", "", x.strip()) for x in re.split(r"[,;]|\s+and\s+|\s+&\s+", bare)) if x]
    read = [reads(bare)] if reads(bare)[1] else [reads(x) for x in items]
    whole = all(said and other != name for other, said in read) and not any(reads(w)[0] for w in asides.split())
    named, stands, rows = {other for other, _ in read}, standing(record), []
    for other in known:
        if other == name or other not in named:
            continue
        if other not in here:
            rows.append((other, "dropped, " + "; ".join(left_of(ctx, record, other)), False))
        elif stands[other][0] != "accepted":
            rows.append((other, "not accepted", True))
        else:
            rows.append((other, unplaced(lacking.get(other)), bool(lacking.get(other))))
    return line, rows, whole


def milestone(record):
    """(accepted, all) once two thirds are accepted and no whole-branch review was briefed since, else None.

    `implement-spec` has one review, at its end.
    """
    known, done = tickets(record), set()
    mine = [e for life in lives(record) if not life["dropped"] for e in life["events"]]
    if not known or builder(record) != "implement":
        return None
    need = -(-2 * len(known) // 3)
    for event in record.events():
        name = event.get("ticket")
        if event.get("event") == "accept" and event in mine and covers(event, known[name]):
            done.add(name)
        elif event.get("event") == "brief" and event["role"] == "reviewer" and not event.get("of") and len(done) >= need:
            return None
    return (len(done), len(known)) if len(done) >= need else None


RULING = "`Ruling: ID | VERDICT | WHY`, and when upheld `| COMMIT` that fixes it or `| TICKET` that takes it"


def is_whole(brief):
    """Whether a brief event is of the review of the whole branch, briefed while tickets were built."""
    return brief["role"] == "reviewer" and not brief.get("of") and "start" in brief


def awaited(record):
    """The ID of the last whole-branch review briefed for the plan in force, while its return is not accepted, or None."""
    last = None
    for event in record.events():
        kind = event.get("event")
        if kind == "brief" and is_whole(event):
            last = event["id"]
        elif kind == "accept" and event["id"] == last or kind == "evidence" and event.get("step") == "to-tickets":
            last = None
    return last


def takers(record, before):
    """The tickets that can still take a finding of the review `before`: those accepted before it was briefed cannot."""
    rows, found = record.events(), []
    for name in tickets(record):
        last = next((e for e in reversed(rows) if e in accepts(record, name) + briefs(record, name)), None)
        if last is None or last["event"] == "brief" or rows.index(last) > rows.index(before):
            found.append(name)
    return found


def milestone_lines(ctx, record, lacking):
    """(what is due, the command that briefs it), or what the one briefed still owes, or None."""
    reached, waits = milestone(record), awaited(record)
    if not reached:
        return ("", f"Whole-branch review {waits}: under the findings in its file write a line on each, {RULING}; then "
                + ctx.command(f"accept {waits}")) if waits else None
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
    """(the brief or accepted return that brief `number` corrects, or {}; whether HEAD holds its commit; the ids of the
    other briefs before it)."""
    base = number.partition(".")[0]
    if number == base:
        return {}, False, []
    same = lambda e: e["id"].partition(".")[0] == base and e["id"] != number
    before = [e for e in briefs(record, name) if same(e)]
    found = next(filter(same, reversed(accepts(record, name))), None) or next(reversed(before), {})
    commit = found.get("commit")
    return found, bool(commit) and ctx.ancestor(ctx.worktree(), commit, "HEAD"), \
        [e["id"] for e in before if e["id"] != found["id"]]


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
    """[(rank, name, state, brief id, how it stands in words, what to know before its command)], what needs the lead
    first."""
    rows = []
    for name, (state, number) in standing(record).items():
        said, rank, note = f"{name} {state}" + (f" ({number})" if number else ""), 4, ""
        if state == "returned":
            rank = 0
        elif state == "lost":
            said, rank = f"{name}: the evidence of {number} changed", 1
        elif state == "changed":
            said, rank = f"{name} changed since {number}", 2
        elif state == "accepted":
            rank = 3 if lacking.get(name) else 7
            said += f", {unplaced(lacking[name])}" if name in lacking else ""
        elif state == "briefed":
            since = next(e["at"][:19] + "Z" for e in reversed(briefs(record, name)) if e["id"] == number)
            said = f"{name} briefed ({number}, since {since})"
        else:
            line, found, whole = blockers(ctx, record, name, lacking)
            held = [f"{other}: {how}" for other, how, holds in found if holds]
            unsure = [other for other, how, holds in found if holds and how.startswith("flow")]
            rank = 6 if len(unsure) < len(held) else 5.8 if held else 5 if whole else 5.5
            note = {5.5: "  (read its 'Blocked by' line first)",
                    5.8: f"  (if the work of {both(unsure)} is in the branch)"}.get(rank, "")
            said += (", blocked by " + ", ".join(held) if held else "") \
                + "".join(f", its blocker {other} was {how}" for other, how, _ in found if how.startswith("dropped")) \
                + ("" if whole else f", says blocked by '{line}', which flow could not read")
        rows.append((rank, name, state, number, said, note))
    return sorted(rows, key=lambda row: row[0])


def commands(ctx, record):
    """What implement owes in a build of tickets, and the commands that move it: only what can be done now."""
    lacking = unmerged(ctx, record)
    rows = stands(ctx, record, lacking)
    said = "; ".join(row[4] for row in rows)
    due, review = milestone_lines(ctx, record, lacking) or ("", None)
    lines, waiting, held, unsure = [], [], [], []
    for rank, name, state, number, _, note in rows:
        if rank == 3 and lacking[name].at is None:
            continue
        elif rank == 3:
            lines.append(f"git merge {lacking[name].event['commit'][:12]}  (ticket {name}"
                         + ("" if lacking[name].same else ", unless its work is here already") + ")")
        elif state == "briefed":
            waiting.append(number)
        elif rank == 6:
            held.append(name)
        elif rank == 5.8:
            unsure.append(way_on(ctx, record, name, state, number) + note)
        elif state != "accepted":
            lines.append(way_on(ctx, record, name, state, number) + note)
            if state == "changed":
                lines.append(ctx.command(f'accept {number} --still "WHY"') + "  (when that return covers it as it is now)")
    owed = "Every ticket built by its brief and accepted"
    if all(row[2] == "accepted" for row in rows):
        from flow_kinds import implement
        files, lacking = implement.due(ctx, record)
        owed = implement.owes(record)
        owed = owed[0].upper() + owed[1:]
        close = ctx.command(f"done implement {implement.flags_of(files)}")
        if not lines:
            return f"{due}{owed}. Tickets: {said}", [*implement.in_turn(lacking, close),
                                                     *([review] if review else [])]
        lines.append(close)
    elif not lines and not unsure and waiting:
        lines.append(f"wait for the return of {both(waiting)}; `accept` checks one once it is written"
                     + (f"; {both(held)} {'are' if len(held) > 1 else 'is'} blocked until then" if held else ""))
    elif not lines and not unsure:
        lines.append(brief_command(ctx, record, held[0]) + "  (every open ticket is blocked)")
    lines = lines[:2] + unsure[:1]
    return (f"{due}{owed}. Tickets: {said}",
            ["Next: " + lines[0], *("or: " + line for line in lines[1:]), *([review] if review else [])])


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


class Landed(NamedTuple):
    """An accepted return and the branch: `at` is a commit of the branch that holds its work, '' when none does and
    None when Git cannot tell; `same` are its files that read at the head as before it."""
    event: dict
    inside: bool
    same: list
    at: str | None


def in_branch(ctx, repo, head, now, events):
    """A `Landed` for each return of a ticket. `now` is what `head` holds.

    A file that a later return of the ticket changed as well is judged by that one, and so is a return that a later
    one was built on.
    """
    rows, later = [], set()
    for event in reversed(list({e["id"]: e for e in events}.values())):
        same = [n for n, was in event["changed"].items() if n not in later and now.get(n, "") == was]
        later |= set(event["changed"])
        inside = ctx.ancestor(repo, event["commit"], head)
        on = next((r for r in rows if ctx.ancestor(repo, event["commit"], r.event["commit"])), None)
        at = head if inside else "" if same else on.at if on else arrived(ctx, repo, head, event)
        rows.insert(0, Landed(event, inside, same, at))
    return rows


def arrived(ctx, repo, head, event):
    """The first commit of the branch, since the return left it, that merging the return would not change; '' or None.

    Asked along the branch and not only at `head`, where a line of a squash that was edited since reads as missing.
    """
    try:
        rows = ctx.tool.git(repo, "rev-list", "--reverse", "--full-history", "--format=%T", head, f"^{event['commit']}", "--",
                            *(f":(top,literal){n}" for n in event["changed"])).decode().split("\n")
        trees = [(line[len("commit "):], tree) for line, tree in zip(rows[::2], rows[1::2])] + [(head, ctx.tree(repo, head))]
        said = ctx.tool.git(repo, "merge-tree", "--write-tree", "--stdin", "--no-messages", "--name-only",
                            data="".join(f"{c} {event['commit']}\n" for c, _ in trees).encode()).split(b"\0")
    except (OSError, ValueError):
        return None
    # Each merge is a status, a tree and the files in conflict, ended by an empty field.
    for commit, tree in trees:
        if said[0] == b"1" and said[1].decode() == tree:
            return commit
        said = said[said.index(b"", 2) + 1:]
    return ""


def missing(rows):
    """The first return of `in_branch` whose work is not known to be all there, or None."""
    return next((row for row in rows if not row.inside and (row.same or not row.at)), None)


def accepted_ever(record, whole=False):
    """{(plan, ticket name): its accepted returns} over every route of the record, without the plans `back` ended;
    `whole`, the whole-branch reviews with rulings by the ID of their brief, those of ended plans too."""
    kept, now, plan = {}, {}, 0
    for event in record.events():
        kind = event.get("event")
        name = event.get("ticket") or (event["id"] if kind == "accept" and "reviews" in event else None)
        if kind == "accept" and name and whole != bool(event.get("ticket")):
            now.setdefault((plan, name), []).append(event)
        elif kind == "route":
            kept, now = {**kept, **now}, {}
        elif kind == "back" and "to-tickets" in event.get("undone", ()) and not whole:
            now = {}
        elif kind == "evidence" and event.get("step") == "to-tickets":
            plan += 1
    return {**kept, **now}


def put(record, accept):
    """[(the commit the range began at, the round)] of an accepted return's own reviews."""
    began = next(e["start"] for e in reversed(record.logged("brief")) if e["id"] == accept["id"])
    found, last = [], None
    for seen in accept["reviews"]:
        began = last if last not in (None, seen["reviewed"]) else began
        found.append((began, seen))
        last = seen["reviewed"]
    return found


def reviews(record):
    """[(ticket, the commit its range began at, the round)] of every accepted return."""
    return [(name, *row) for (_, name), events in accepted_ever(record).items() for event in events for row in put(record, event)]


def whole_reviews(record):
    """The accepted return of each whole-branch review whose findings were ruled as it was accepted."""
    return [events[-1] for events in accepted_ever(record, whole=True).values()]


def given(record, accept, name):
    """The ticket the ruling accepted in `accept` gave a finding to, and what became of that very ticket since."""
    rows = record.events()
    at = rows.index(accept) + 1
    end = next((n for n in range(at, len(rows)) if rows[n].get("event") == "reopened" and rows[n]["step"] == "to-tickets"),
               len(rows))
    place = max(n for n, life in enumerate(lives(record, at)) if life["ticket"]["ticket"] == name)
    ended = next((e for e in rows[end:] if e.get("event") in ("back", "route")), {})
    return f"given to ticket {name}" + (", which was dropped" if lives(record, end)[place]["dropped"] else
                                        ", whose plan was taken back" if ended.get("event") == "back" else "")


def told_reviews(record, accept):
    """The words of the report on an accepted return's own reviews."""
    from flow_kinds import review
    rulings = {ruling["id"]: ruling for ruling in accept["rulings"]}

    def ruled(finding):
        ruling = rulings[finding["id"]]
        return (f"{ruling['id']} {ruling['verdict']}" + (f" (fix commit {ruling['fix'][:12]})" if ruling["fix"] else "")
                + (f" ({given(record, accept, ruling['taker'])})" if ruling.get("taker") else "")
                + f": {finding['where']} | {finding['trigger']} | {finding['consequence']}; ruling: {ruling['why']}")

    return [line for base, seen in put(record, accept)
            for line in review.told(record, seen, f"{base[:12]}..{seen['reviewed'][:12]}", ruled)]


def earlier_lines(record):
    """The accepted returns with reviews that no closed step tells of: a ticket's after a change of route, and each
    whole-branch review."""
    told = {(name, number) for name, number, _ in (record.evidence().get(record.work_step()) or {}).get("tickets", [])}
    rows = [f"Ticket {name}: return {event['id']} at {event['commit'][:12]}; " + "; ".join(told_reviews(record, event))
            for (_, name), events in accepted_ever(record).items() for event in events
            if event["reviews"] and (name, event["id"]) not in told]
    rows += [f"Whole-branch review {event['id']}: " + "; ".join(told_reviews(record, event))
             for event in whole_reviews(record)]
    waits = awaited(record)
    return rows + [f"Whole-branch review {waits} was briefed, and no return of it was accepted"] * bool(waits)


def brought(ctx, record, repo, head):
    """({commit of `head`: tickets whose work it brought under another name}, the commits of the returns in `head`)."""
    import flow_place
    now, brings, own = flow_place.blobs(ctx, record, repo, head), {}, set()
    for (_, name), events in accepted_ever(record).items():
        rows = in_branch(ctx, repo, head, now, events)
        for at in {row.at for row in rows if row.at and not row.inside}:
            brings.setdefault(at, []).append(name)
        if missing(rows) is None:
            own.update(c for e in events for c in e["commits"])
    return brings, own


def unplaced(row):
    """In words, what `missing` said of a ticket."""
    return "merged" if not row else "not merged" if row.same else "flow could not tell whether it is merged" \
        if row.at is None else "flow did not find its work whole in the branch"


def left_of(ctx, record, name):
    """What each return of a dropped ticket left in the caller's branch, in words."""
    return left_by(ctx, record, next(x for x in reversed(dropped(record)) if x["ticket"]["ticket"] == name),
                   ctx.worktree(), ctx.head())


def left_by(ctx, record, life, repo, head):
    import flow_place
    import flow_proof
    events = [e for e in life["events"] if e["event"] == "accept"]
    last = next((e for e in reversed(life["events"]) if e["event"] == "brief"), None)
    claimed = None
    if not events:
        if not last:
            return ["no brief built it"]
        claimed = flow_proof.claimed(ctx, record, repo, last) if repo and head else None
        if not claimed:
            return [f"brief {last['id']} has no return that says where its work is"]
    if not (repo and head):
        return [f"accepted return {e['id']}" for e in events]
    now, said = flow_place.blobs(ctx, record, repo, head), []
    for row in in_branch(ctx, repo, head, now, [claimed] if claimed else events):
        how = unplaced(missing([row]))
        where = {"merged": "its work is in the branch", "not merged": "its work is not in the branch"}.get(how, how)
        said.append(f"return {row.event['id']} at {row.event['commit'][:12]} was never accepted, {where}" if claimed else
                    f"accepted return {row.event['id']} at {row.event['commit'][:12]}, {where}")
    return said


def delivered(ctx, record, repo, head, where, rules):
    """([ticket, return, commit] rows, notes): each accepted ticket's work is in `head`, or why flow cannot see it."""
    import flow_place
    now, rows, notes = flow_place.blobs(ctx, record, repo, head), [], []
    for name, ticket in tickets(record).items():
        found = in_branch(ctx, repo, head, now, accepts(record, name))
        absent = missing(found)
        if absent and not where:
            place, gone = f"in {records.tilde(repo)} at {head[:12]}", absent.event
            told = f"ticket {name} is not {place}" if absent.same else \
                f"flow could not tell whether ticket {name} is {place}" if absent.at is None else \
                f"flow did not find ticket {name} whole {place}"
            told += f": the commit of return {gone['id']} is not in this history" + (
                f" and these files read as before it: {some(absent.same)}" if absent.same else "")
            words = "its work is here already, solved by hand or under other names: " + ctx.command(
                'done implement --check CHECK --delivered "WHERE THE WORK IS"')
            rules.check("ticket-delivered", False, told, f"git merge {gone['commit'][:12]}, then the check again (only "
                        f"if {words})" if ctx.holds(repo, gone["commit"]) else f"if {words}")
        latest = accepts(record, name)[-1]
        rows.append([name, latest["id"], latest["commit"]])
        notes.append(ticket_note(record, ticket, latest, found, where if absent else None))
    for life in dropped(record):
        event = life["dropped"]
        notes.append(f"Ticket {event['ticket']} was dropped after building began: {event['reason']} ({event['source']}); "
                     + "; ".join(left_by(ctx, record, life, repo, head)))
    if builder(record) == "implement" and milestone(record):
        notes.append("the whole-branch review due at two thirds of the tickets of the plan in force was not briefed through "
                     "flow")
    return rows, notes


def ticket_note(record, ticket, latest, found, where):
    """One line on a ticket for the report: what flow saw of it, and what it only was told."""
    before = [n for row in found for n in row.same]
    said = [f"these files read here as before it: {some(before)}"] if before else []
    if where:
        said.append(f"as said with --delivered: {where}")
    said += [f"return {latest['id']} at {latest['commit'][:12]}",
             f"commits {some(c[:12] for c in latest['commits'])}, files {some(latest['changed'])}"]
    said += told_reviews(record, latest)
    if not latest["reviews"]:
        said.append("no review of its own")
    if latest["why"]:
        said.append(f"no behaviour: {latest['why']}")
    if latest.get("still"):
        said.append(f"changed after its brief and taken as covered: {latest['covered']}")
    for row in found:
        if not row.inside and not row.same:
            said.append(("its commit" if row.event["id"] == latest["id"] else f"the commit of return {row.event['id']}")
                        + " is not in this history" + (f"; {row.at[:12]} brought its work" if row.at else ""))
        elif not row.inside and row.event["id"] != latest["id"]:
            said.append(f"the commit of return {row.event['id']} is not in this history")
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
