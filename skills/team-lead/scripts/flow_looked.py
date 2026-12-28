"""What was put before a reviewer and what was made, side by side: facts of Git and of flow's own log.

Flow cannot know what a reviewer read, so nothing here says that a commit or a file was reviewed, or was not. The
report prints `lines` whole, `route` only what no range holds.
"""
from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import flow_place
import flow_record as records
import flow_tickets
from flow_kinds import review

LIMIT = "a range says what was put before a reviewer, not what they read"
MANY = 12
LATER = "what came after"
SINCE, IN_NONE = "In the history since the start", "in none of these ranges: "
# How `lines` begins what no range holds of the history since the start; the report's first part reads it.
IN_NO_RANGE = f"{SINCE}: {IN_NONE}"


class Range(NamedTuple):
    seen: dict  # the round, as the log holds it
    of: str  # '' for a later round of commits, which `told` names by what it holds
    base: str  # '' for a document
    name: str = ""  # the document, or the base in the person's words when they named no commit
    fixes: frozenset = frozenset()  # the commits of the fixes ruled when its review closed

    def held(self, ctx, repo):
        """The commits in it, or None when `repo` lacks an end of it."""
        ends = [self.seen["reviewed"], *([] if self.base.startswith("sha256:") else [self.base])]
        if not (self.base and repo and all(ctx.holds(repo, c) for c in ends)):
            return None
        return set(ctx.tool.git(repo, "rev-list", ends[0], *(f"^{c}" for c in ends[1:])).decode().split())

    def span(self):
        end, base = self.seen["reviewed"][:12], "the start" if self.base.startswith("sha256:") else self.base[:12]
        return f"{self.name or base}..{end}" if self.base else f"{records.tilde(Path(self.name))} sha256:{end}"

    def told(self, ctx, repo):
        was = f" ({self.name} was {self.base[:12]})" if self.base and self.name else ""
        held = self.held(ctx, repo)
        of = self.of or ("the fixes" if self.fixes & (held or set()) else LATER)
        return f"{self.span()}{was}, {of}" + ", a range this repository no longer holds" * bool(self.base and held is None)


def ranges(record):
    """([the rounds of the closed reviews that stand, over all routes, and of accepted returns], [the rounds of closed
    reviews that `back` took back]). A first round is put to its reviewer from the base, a later one from where the last
    ended, and one on the same commit as the last is another reader of the same range."""
    first = record.at_start().get("first") or record.value("Start")
    kept, now, waiting, last, closed, taken, ruled, before = [], [], [], None, False, [], {}, 0
    for at, event in enumerate(record.events()):
        kind, step = event.get("event"), event.get("step")
        if kind == "findings":
            waiting.append((at, event))
        elif kind == "ruling":
            ruled[event["id"]] = (at, event)
        elif kind == "evidence" and event.get("kind") == review.NAME:
            base = event.get("base") or first
            fixes = {e["fix"]: n for n, e in ruled.values() if e["verdict"] == "upheld" and e.get("fix")}
            for given, seen in waiting:
                if last and last.seen["reviewed"] == seen["reviewed"]:
                    last = last._replace(seen=seen)
                elif review.on_document(seen):
                    fixed = any(before < n < given for n in fixes.values())
                    last = Range(seen, ("the fixes" if fixed else LATER) if last else "the whole", "", event["unseen"][0])
                elif last:
                    last = Range(seen, "", last.seen["reviewed"], fixes=frozenset(fixes))
                else:
                    last = Range(seen, "the whole" if base == first else "from the base given", base, event.get("named") or "")
                now.append(last)
                before = given
            waiting, closed = [], True
        elif kind == "reopened" and step == review.NAME:
            closed = False
        elif kind == "route":
            kept, now, waiting, last, closed = kept + now, [], [], None, False
        elif kind == "back" and (review.NAME in event.get("undone", ()) or not closed):
            taken += [r.seen for r in now]
            now, waiting, last = [], [], None
    whole = [Range(seen, f"whole-branch review {event['id']}", base) for event in flow_tickets.whole_reviews(record)
             for base, seen in flow_tickets.put(record, event)]
    own = [Range(seen, f"ticket {name}", base) for name, base, seen in flow_tickets.reviews(record)]
    return kept + now + own + whole, taken


def commits(ctx, repo, tip, without, since=0):
    """{commit: its subject} of the history of `tip` without that of `without`, oldest first, made `since`."""
    known = [f"^{c}" for c in without if ctx.holds(repo, c)]
    rows = ctx.tool.git(repo, "log", "--no-show-signature", "--reverse", "--format=%H %ct %s", tip, *known)
    split = (row.split(" ", 2) for row in rows.decode("utf-8", "replace").split("\n") if row)
    return {commit: subject for commit, when, subject in split if int(when) >= since}


def lines(ctx, record, whole=True):
    """Each commit in the history since the record's first start with the ranges that hold it, and the files in no commit; not
    `whole`, only the commits in no range."""
    repo = flow_place.place(ctx, record) if record.work() else flow_place.repository(ctx, record)
    head = repo and ctx.head(repo)
    if not head:
        return []
    known, first = ranges(record)[0], record.at_start().get("first") or record.value("Start")
    held = [(f"{r.of}'s range" if r.of.startswith(("ticket ", "whole-branch ")) else r.span(), r.held(ctx, repo) or ())
            for r in known]
    began = int(records.log_time(record.at_start()["at"]).timestamp())
    brings, own = flow_tickets.brought(ctx, record, repo, head)
    # On a branch that does not hold the start, only what is newer than the record came since.
    here = commits(ctx, repo, head, [first], 0 if ctx.holds(repo, first) and ctx.ancestor(repo, first, head) else began)
    there = {c: s for tip in flow_place.tips(ctx, repo) for c, s in commits(ctx, repo, tip, [first, head], began).items()
             if c not in own}
    found = []
    for what, made in ((SINCE, here),
                       ("In the history of another branch or worktree since the start, by this task or another", there)):
        groups, none = {}, []
        for commit, subject in made.items():
            work = "".join(f" (brings ticket {name}'s work)" for name in brings.get(commit, ()))
            names = " and ".join(dict.fromkeys(name for name, inside in held if commit in inside))
            if names:
                groups.setdefault(names, []).append(commit[:12] + work)
            else:
                none.append(f'{commit[:12]} "{subject[:60]}"{work}')
        told = [f"{', '.join(some)} in {names}" for names, some in groups.items()] if len(made) <= MANY else \
            [f"{len(made)} commits, {len(made) - len(none)} of them in these ranges"]
        told = told * whole + [IN_NONE + ", ".join(none)] * bool(none)
        found += [f"{what}: {'; '.join(told)}"] * bool(told)
    if found and not (known and whole):
        found.insert(0, "Put before a reviewer, in closed reviews that stand: "
                     + ("; ".join(r.told(ctx, repo) for r in known) or "none"))
    read = {(r.name, r.seen["reviewed"]) for r in known if not r.base}
    for folder in dict.fromkeys((repo, flow_place.holder(ctx, record))) if whole else ():
        # The judged checkout of code is not asked: no step after its review closes on loose files there.
        if folder is None or record.work() and folder == repo or ctx.common_dir(folder) != ctx.common_dir(repo):
            continue
        files = [n for n in flow_place.loose_now(ctx, record, folder)
                 if (str(folder / n), records.digest_or_none(folder / n)) not in read]
        found += [f"In no commit, in {records.tilde(folder)}: {flow_tickets.some(files)}"] * bool(files)
    return found
