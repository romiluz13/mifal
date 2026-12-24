"""What was looked at of all that was made since this record began, by content and nothing else.

A path is looked at when a chain of closed looks leads from its content at the record's first start to the content
asked about: a look that began at a content the chain has reached carries it on to the content it saw. A look is a round
of a closed review or an accepted ticket's own review. `unlooked` is the one answer: the report prints it, and `route`
asks it before it says anything about review, so a base chosen by hand narrows a review and never the question.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import flow_place
import flow_record as records
import flow_tickets
from flow_kinds import review


def looks(record):
    """[(the review's log entry, the round, the commit its diff began at)] of the closed reviews that count, over every
    route of the record; a review that `back` took back does not, nor a round no review closed on."""
    kept, now, waiting, last, closed = [], [], [], None, False
    for event in record.events():
        kind, step = event.get("event"), event.get("step")
        if kind == "findings":
            waiting.append(event)
        elif kind == "evidence" and event.get("kind") == review.NAME:
            for seen in waiting:
                now.append((event, seen, last or event.get("base") or record.value("Start")))
                last = seen["reviewed"]
            waiting, closed = [], True
        elif kind == "reopened" and step == review.NAME:
            closed = False
        elif kind == "route":
            kept, now, waiting, last = kept + now, [], [], None
        elif kind == "back" and (review.NAME in event.get("undone", ()) or not closed):
            now, waiting, last = [], [], None
    return kept + now


def first_start(record):
    """The commit the record's question begins at: where it started, or the base it started with as a review."""
    began = record.at_start()
    return began.get("base") or began.get("first") or record.value("Start")


def files_of(ctx, record, repo, commit):
    """What `commit` changed; of a merge, only what it resolved itself."""
    listed = ctx.tool.git(repo, "diff-tree", "-r", "-c", "-z", "--root", "--no-commit-id", "--name-only",
                          "--no-renames", commit).split(b"\0")
    folder = flow_place.record_folder(ctx, record)
    return [n for n in map(os.fsdecode, listed) if n and flow_place.outside(n, folder)]


def between(ctx, repo, tip, *without):
    """[(commit, committer time)] of the history of `tip` without that of the commits `repo` holds of `without`."""
    known = [f"^{c}" for c in without if ctx.holds(repo, c)]
    rows = ctx.tool.git(repo, "rev-list", "--timestamp", tip, *known).decode().split("\n")[:-1]
    return [(commit, int(when)) for when, commit in (row.split() for row in rows)]


class Chain:
    """Where the closed looks lead from what `first`, the record's first start, held. `repo` judges their commits."""

    def __init__(self, ctx, record, repo, first):
        self.ctx, self.record, self.repo, self.first = ctx, record, repo, first
        self.trees, self.steps, self.documents, self.commits = {}, {}, {}, set()
        self.start = self.held(first)
        for entry, seen, base in looks(record):
            if review.on_document(seen):
                path = Path(entry["unseen"][0])
                root = ctx.worktree(path.parent) if path.parent.is_dir() else None
                if root is not None:
                    self.documents.setdefault(path.relative_to(root).as_posix(), set()).add(seen["reviewed"])
            else:
                self.add(base, seen["reviewed"], False)
        for base, reviewed, own in flow_tickets.looks(record):
            self.add(base, reviewed, True, own)

    def held(self, commit):
        """{path: blob} of `commit`; of a start outside Git, what the work began from."""
        if commit not in self.trees:
            at = commit
            if not self.ctx.holds(self.repo, commit):
                trees = (self.record.work() or {}).get("trees")
                at = trees[0] if trees and commit == self.first else None
            self.trees[commit] = flow_place.blobs(self.ctx, self.record, self.repo, at) if at else {}
        return self.trees[commit]

    def add(self, base, reviewed, ticket, own=None):
        """A look at the diff from `base` to `reviewed`; a ticket's review speaks for the files of its `own` alone."""
        if not self.ctx.holds(self.repo, reviewed) or not (base == self.first or self.ctx.holds(self.repo, base)):
            return
        was, now = self.held(base), self.held(reviewed)
        for name in {*was, *now} if own is None else own:
            if was.get(name) != now.get(name):
                self.steps.setdefault(name, []).append((was.get(name), now.get(name), ticket))
        self.commits |= {c for c, _ in between(self.ctx, self.repo, reviewed, base)}

    def read(self, name, blob):
        """Whether a reviewer read the document `name` with this content: whole, whatever it was before."""
        if name not in self.documents or blob is None:
            return False
        text = self.ctx.tool.git(self.repo, "cat-file", "blob", blob.split()[1])
        return hashlib.sha256(text).hexdigest() in self.documents[name]

    def reaches(self, name, blob, tickets):
        """Whether the looks lead to `blob`; `tickets` says whether those of single tickets count."""
        steps = [(was, now) for was, now, ticket in self.steps.get(name, ()) if tickets or not ticket]
        found = {self.start.get(name), *(b for b in {blob, *(b for s in steps for b in s)} if self.read(name, b))}
        while blob not in found:
            more = {now for was, now in steps if was in found} - found
            if not more:
                return False
            found |= more
        return True

    def left(self, commits, names):
        """[(commit, files)] of `commits` for `names`: those no look's diff held, or, where each was in one, all."""
        made = [(c, [n for n in files_of(self.ctx, self.record, self.repo, c) if n in names]) for c in commits] \
            if names else []
        fresh = {n for c, files in made if c not in self.commits for n in files}
        rows = [(c, [n for n in files if c not in self.commits or n not in fresh]) for c, files in made]
        return [(c, files) for c, files in rows if files]


def unlooked(ctx, record):
    """{"delivered": rows, "tickets": rows, "elsewhere": rows, "loose": [(folder, files)]}, rows of (commit, files), or
    None when the record belongs to no repository here.

    "delivered" is what the checkout this record is judged in holds and nobody looked at, "tickets" what was looked at
    there ticket by ticket and not as a whole, "elsewhere" what was committed since the record began on any other
    branch or worktree, by this task or another, and nobody looked at."""
    work = record.work()
    repo = flow_place.place(ctx, record) if work else flow_place.repository(ctx, record)
    if repo is None or ctx.head(repo) is None:
        return None
    first = first_start(record)
    began, head = int(records.log_time(record.at_start()["at"]).timestamp()), ctx.head(repo)
    chain = Chain(ctx, record, repo, first)
    now = chain.held(head)
    off = {n for n in {*chain.start, *now} if chain.start.get(n) != now.get(n) and not chain.reaches(n, now.get(n), False)}
    single = {n for n in off if chain.reaches(n, now.get(n), True)}
    # On a branch that does not hold the start, only what is newer than the record was made since.
    whole = work or ctx.ancestor(repo, first, head)
    made = [c for c, when in between(ctx, repo, head, first) if whole or when >= began] if off else []
    # A ticket's branch keeps its commits when the work came over in a squash that the next ticket changed.
    elsewhere, brought = {}, flow_tickets.brought(ctx, record, repo, head)
    for tip in flow_place.tips(ctx, repo):
        fresh = [c for c, when in between(ctx, repo, tip, first, head) if when >= began and c not in brought]
        names = {n for c in fresh for n in files_of(ctx, record, repo, c)}
        there = chain.held(tip) if names else {}
        for commit, files in chain.left(fresh, {n for n in names if not chain.reaches(n, there.get(n), True)}):
            elsewhere[commit] = list(dict.fromkeys([*elsewhere.get(commit, []), *files]))
    loose = []
    for folder in dict.fromkeys((repo, flow_place.holder(ctx, record))):
        # The judged checkout of code is not asked: no step after its review closes on loose files there.
        if folder is None or work and folder == repo or ctx.common_dir(folder) != ctx.common_dir(repo):
            continue
        files = [n for n in flow_place.loose_now(ctx, record, folder)
                 if records.digest_or_none(folder / n) not in chain.documents.get(n, ())]
        loose += [(folder, files)] if files else []
    return {"delivered": chain.left(made, off - single), "tickets": chain.left(made, single),
            "elsewhere": list(elsewhere.items()), "loose": loose}
