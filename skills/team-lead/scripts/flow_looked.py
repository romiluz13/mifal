"""What this record's closed reviews looked at, and what was made since the record began that none of them did.

`unlooked` is the one answer: the report prints it, and `route` asks it before it says anything about review. The
question always starts at the record's first start, so a base chosen by hand narrows a review and never the question.
"""
from __future__ import annotations

import os
from pathlib import Path

import flow_document
import flow_place
import flow_record as records
import flow_tickets
from flow_kinds import review


def looks(record):
    """The closed reviews that count, over every route of the record; one that `back` took back does not."""
    kept, now, closed = [], [], False
    for event in record.events():
        kind, step = event.get("event"), event.get("step")
        if kind == "evidence" and event.get("kind") == review.NAME:
            now.append(event)
            closed = True
        elif kind == "reopened" and step == review.NAME:
            closed = False
        elif kind == "route":
            kept, now = kept + now, []
        elif kind == "back" and (review.NAME in event.get("undone", ()) or not closed):
            now = []
    return kept + now


def files_of(ctx, record, repo, commit):
    """What `commit` changed; of a merge, only what it resolved itself."""
    listed = ctx.tool.git(repo, "diff-tree", "-r", "-c", "-z", "--root", "--no-commit-id", "--name-only",
                          "--no-renames", commit).split(b"\0")
    folder = flow_place.record_folder(ctx, record, repo)
    return [n for n in map(os.fsdecode, listed) if n and flow_place.outside(n, folder)]


def between(ctx, repo, tip, *without):
    """[(commit, committer time)] of the history of `tip` without that of the commits `repo` holds of `without`."""
    known = [f"^{c}" for c in without if ctx.holds(repo, c)]
    rows = ctx.tool.git(repo, "rev-list", "--timestamp", tip, *known).decode().split("\n")[:-1]
    return [(commit, int(when)) for when, commit in (row.split() for row in rows)]


class Seen:
    """What the reviews in `looks` saw of a change that began at `start`: `repo` judges their commits."""

    def __init__(self, ctx, record, repo, start, looks):
        self.ctx, self.record, self.repo = ctx, record, repo
        self.commits, self.trees, self.documents = set(), [], {}
        for look in looks:
            if not look.get("repo"):
                path = Path(look["unseen"][0])
                root = ctx.worktree(path.parent) if path.parent.is_dir() else None
                if root is not None:
                    self.documents[path.relative_to(root).as_posix()] = look["content"]
                continue
            base, head = look.get("base") or record.value("Start"), look["head"]
            if not ctx.holds(repo, head):
                continue
            self.commits |= {c for c, _ in between(ctx, repo, head, base)}
            changed = None  # the review looked at everything since `start`
            if base != start and not (ctx.holds(repo, start) and ctx.ancestor(repo, base, start)):
                changed = set(flow_place.differing(ctx, record, repo, base, head)) if ctx.holds(repo, base) else set()
            self.trees.append((flow_place.blobs(ctx, record, repo, head), changed))

    def left(self, tip, commits):
        """[(commit, files)] of `commits`, in the history of `tip`, that hold what no review saw. A squash or a rebase
        makes new commits of what was reviewed, so a file that reads at `tip` as a review saw it was looked at."""
        now, found = None, []
        for commit in commits:
            if commit in self.commits:
                continue
            if now is None:
                now = flow_place.blobs(self.ctx, self.record, self.repo, tip)
            files = [n for n in files_of(self.ctx, self.record, self.repo, commit) if not self.saw(tip, n, now.get(n))]
            if files:
                found.append((commit, files))
        return found

    def saw(self, tip, name, blob):
        if any(tree.get(name) == blob and (changed is None or name in changed) for tree, changed in self.trees):
            return True
        return name in self.documents and \
            flow_document.committed(self.ctx, self.repo, tip, name, self.documents[name])


def unlooked(ctx, record):
    """{"delivered": [(commit, files)], "elsewhere": [(commit, files)], "loose": [(folder, files)]}, or None when the
    record belongs to no repository here.

    "delivered" is the history of the checkout this record is judged in, "elsewhere" what was committed since the record
    began on any other branch or worktree, by this task or another."""
    repo = flow_place.place(ctx, record) if record.work() else flow_place.repository(ctx, record)
    if repo is None or ctx.head(repo) is None:
        return None
    closed = looks(record)
    first = record.at_start().get("first") or record.value("Start")
    began, head = int(records.log_time(record.at_start()["at"]).timestamp()), ctx.head(repo)
    # A review started on its own measures against a base older than the record.
    delivered = {}
    for start in dict.fromkeys((first, record.value("Start"))):
        made = [c for c, when in between(ctx, repo, head, start) if record.work() or when >= began]
        delivered.update(Seen(ctx, record, repo, start, closed).left(head, made))
    seen, elsewhere = Seen(ctx, record, repo, first, closed), {}
    # A ticket's branch keeps its commits when the work came over in a squash that the next ticket changed.
    cleared = flow_tickets.looked_at(ctx, record, repo, head)
    for tip in flow_place.tips(ctx, repo):
        made = [c for c, when in between(ctx, repo, tip, first, head) if when >= began and c not in cleared]
        left = dict(seen.left(tip, made))
        cleared |= set(made) - set(left)
        elsewhere = {c: f for c, f in {**elsewhere, **left}.items() if c not in cleared}
    loose = []
    for folder in dict.fromkeys((repo, flow_place.holder(ctx, record))):
        # The judged checkout of code is not asked: no step after its review closes on loose files there.
        if folder is None or record.work() and folder == repo or ctx.common_dir(folder) != ctx.common_dir(repo):
            continue
        files = [n for n in flow_place.loose_now(ctx, record, folder)
                 if n not in seen.documents or seen.documents[n] != records.digest_or_none(folder / n)]
        loose += [(folder, files)] if files else []
    return {"delivered": list(delivered.items()), "elsewhere": list(elsewhere.items()), "loose": loose}
