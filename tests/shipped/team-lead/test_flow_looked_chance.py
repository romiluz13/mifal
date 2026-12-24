"""Small histories by chance, and what of them nobody looked at: flow's answer beside a second one that knows no flow.

The rule, by content and nothing else. A path is looked at when a chain of closed looks leads from its content at the
record's first start to its content now: each look begins at a content the chain has reached and goes on to the one it
saw. A look is a round of a closed review or an accepted ticket's own review; one that `back` took back is none. A look
at a document read all of it, so it goes on from anywhere. Whatever is off the chain is named, and what only holds with
the looks at single tickets is named as looked at ticket by ticket.
"""
import collections
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flow_ticket_env import Tickets, findings_text
from paths import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
import flow_looked  # noqa: E402
import flow_record  # noqa: E402
import validate_contracts  # noqa: E402

SEEDS = range(320)
FILES = ("a.py", "b.py", "c.py", "d.md")
DOCUMENT = "d.md"
BEGAN = 1_800_000_000


def at(second):
    return flow_record.log_stamp(flow_record.datetime.fromtimestamp(BEGAN + second, flow_record.timezone.utc))


class Commit:
    def __init__(self, tree, parents, when):
        self.tree, self.parents, self.when, self.number = tree, parents, when, None

    def history(self):
        """This commit and all before it."""
        found, more = [], [self]
        while more:
            commit = more.pop()
            if commit not in found:
                found.append(commit)
                more += commit.parents
        return found

    def touched(self):
        """The files that read otherwise than in every parent."""
        was = [p.tree for p in self.parents] or [{}]
        return {n for n in FILES if all(self.tree.get(n) != tree.get(n) for tree in was)}


class Look:
    """`before` is the content it began at, None for a document, which is read whole."""

    def __init__(self, before, after, ticket=False):
        self.before, self.after, self.ticket = before, after, ticket


class History:
    """One record's life: commits, looks and turns by chance, as this test knows them and as flow's log tells them."""

    def __init__(self, seed):
        self.chance, self.clock = random.Random(seed), 0
        self.commits, self.log, self.told = [], [], []
        self.looks, self.route, self.work = [], "build", None
        self.kept = []  # looks of earlier routes, which no `back` reaches
        self.open, self.last = [], None  # the rounds of a review that has not closed, and where the last one ended
        self.apart, self.answered = [], set()  # commits on no path to the head, and those of accepted tickets
        self.tips, self.draft, self.tickets, self.numbers = {}, None, 0, 0
        self.head = self.commit({n: "0\n" for n in FILES if self.chance.random() < .8}, [], -1000)
        self.first = self.pinned = self.head
        if self.chance.random() < .1:
            self.begin_as_review()
        else:
            self.base = self.first
            self.write(event="start", untracked={}, common="COMMON", first=self.first)
        for _ in range(self.chance.randint(3, 9)):
            self.turn()
        if self.route == "build" and self.work is None:
            self.implement()

    # ------------------------------------------------------------ the log, in flow's words

    def write(self, **event):
        self.clock += 1
        self.log.append({**event, "at": at(self.clock)})

    def say(self, words):
        self.told.append(words)

    def stand(self, **event):
        """What flow writes of the checkout under judgement."""
        self.work = self.head
        self.write(repo="REPO", checkout="main", branch="main", own=True, trees=[self.base, self.head], content="",
                   changed={}, covers=("commit", self.head), **event)

    def implement(self):
        self.write(event="opened", step="implement", head=self.first, common="COMMON")
        self.stand(event="evidence", step="implement", kind="implement")

    def begin_as_review(self):
        for _ in range(self.chance.randint(1, 3)):
            self.head = self.commit(self.edited(self.head.tree), [self.head], self.head.when + 1)
        self.route, self.base, self.pinned = "review", self.first, self.head
        self.write(event="start", untracked={}, common="COMMON", first=self.head, base=self.first)
        self.stand(event="work", loose=[], left=None)
        self.say("start review from the first commit")

    # ------------------------------------------------------------ what happens

    def commit(self, tree, parents, when=None):
        self.clock += 1
        made = Commit(tree, parents, self.clock if when is None else when)
        made.number = len(self.commits) + 1
        self.commits.append(made)
        return made

    def edited(self, tree, names=FILES):
        """`tree` with one or two files changed; few contents, so that an old one comes back now and then."""
        tree = dict(tree)
        for name in self.chance.sample(names, min(len(names), self.chance.randint(1, 2))):
            now = self.chance.choice([None, *(f"{n}\n" for n in range(5))])
            tree.pop(name, None) if now is None else tree.update({name: now})
        return tree

    def turn(self):
        turns = [(self.edit, 5), (self.review, 4), (self.back, 1), (self.side, 2), (self.change_route, 2)]
        if self.route == "build" and self.work is None:
            turns.append((self.ticket, 6))
        if self.route == "research":
            turns.append((self.write_draft, 4))
        self.chance.choices([t for t, _ in turns], [w for _, w in turns])[0]()

    def edit(self):
        self.settle_draft()
        self.head = self.commit(self.edited(self.head.tree), [self.head])
        self.say(f"commit {self.head.number} {self.head.touched()}")

    def write_draft(self):
        self.draft = f"draft {self.chance.randint(0, 2)}\n"
        self.say("draft, in no commit")

    def settle_draft(self):
        """What lay loose is committed before anything else moves the checkout."""
        if self.draft is not None:
            self.head = self.commit({**self.head.tree, DOCUMENT: self.draft}, [self.head])
            self.say(f"commit {self.head.number}, the draft")
            self.draft = None

    def review(self):
        """One or two rounds of a review, which then closes or stays open."""
        if self.route == "build" and self.work is None:
            self.implement()
        document = self.route == "research"
        text = self.head.tree.get(DOCUMENT) if self.draft is None else self.draft
        if document and text is None:
            return
        seen = hashlib.sha256((text or "").encode()).hexdigest() if document else self.head
        self.write(event="findings", file="review-1.md", sha256="", reviewed=seen, reviewer="self", spec="s", findings=[],
                   scopes={}, content=seen if document else "content")
        if document:
            self.open.append(Look(None, {DOCUMENT: text}))
        else:
            self.open.append(Look((self.last or self.base).tree, self.head.tree))
            self.last = self.head
        if self.chance.random() < .2:
            self.say(f"round at {'document' if document else self.head.number}, open")
            return
        self.looks += self.open
        self.open, skipped = [], None
        if not document and self.chance.random() < .2:
            self.edit()  # The fix, and nobody looked at it again.
            seen, skipped = self.head, "one line"
        self.write(event="evidence", step="review", kind="review", content=seen if document else "content", files=[],
                   runs=[], head=seen, skipped=skipped, rulings={}, check="", covers="",
                   **({"unseen": ["DOCUMENT"]} if document else {"base": self.base, "repo": "REPO", "unseen": []}))
        self.say(f"review closed on {'document' if document else f'{self.base.number}..{self.head.number}'}"
                 + ", the last commit not looked at again" * bool(skipped))

    def back(self):
        step = self.chance.choice(["review", "to-tickets"] if self.tickets and self.route == "build" else ["review"])
        closed = any(not look.ticket for look in self.looks)
        if step == "review" and not closed:
            return
        gone = (["to-tickets"] if step == "to-tickets" else []) + (["implement"] if step == "to-tickets" and self.work
                                                                   else []) + ["review"] * closed
        for name in reversed(gone):
            self.write(event="reopened", step=name, history=True)
        self.write(event="back", to=step, reason="r", undone=gone)
        self.looks = [look for look in self.looks if look.ticket and step == "review"]
        self.open, self.last = [], None
        if step == "to-tickets":
            self.tickets, self.work = 0, None
        self.say(f"back {step}")

    def side(self):
        """A colleague's branch, or one of this task: merged, squashed or left."""
        self.settle_draft()
        began, tip = self.head, self.head
        for _ in range(self.chance.randint(1, 2)):
            tip = self.commit(self.edited(tip.tree), [tip])
        if self.chance.random() < .5:
            self.edit()
        self.bring(began, tip, "side")

    def ticket(self):
        """A ticket built on a branch of its own, with a review of its own or none, accepted, then brought in or not."""
        self.tickets += 1
        self.numbers += 1
        name, number = f"{self.tickets:02d}", str(self.numbers)
        if self.tickets == 1:
            self.write(event="branch", answer="yes", builder="implement")
            self.write(event="evidence", step="to-tickets", kind="tickets", files=[], covers="", tickets=[
                {"ticket": f"{n:02d}", "path": f"/{n}", "digest": str(n), "published": None} for n in range(1, 9)])
        began, own = self.head, self.chance.sample(FILES, 2)
        self.write(event="brief", id=number, role="implementer", owner=f"implementer-{number}", plan=None, of=None,
                   agreed=[0, ""], ticket=name, digest=str(self.tickets), start=began)
        commits, tip = [], began
        for _ in range(self.chance.randint(1, 2)):
            tip = self.commit(self.edited(tip.tree, own), [tip])
            commits.append(tip)
        changed = {n for n in FILES if began.tree.get(n) != tip.tree.get(n)}
        if not changed:
            self.tips[f"ticket-{number}"] = tip
            return
        seen = tip if self.chance.random() < .7 else None
        self.write(event="accept", id=number, ticket=name, digest=str(self.tickets), commit=tip, commits=commits,
                   changed={n: ("blob", began, n) for n in sorted(changed)}, runs=[], why="", rulings=[], notes=[], files=[],
                   reviews=[{"reviewer": "x", "reviewed": seen, "spec": "s", "findings": [], "scopes": {}}] if seen else [])
        if seen:
            self.looks.append(Look({n: began.tree.get(n) for n in changed}, {n: tip.tree.get(n) for n in changed}, True))
        self.answered |= set(commits)
        self.say(f"ticket {name}: {[c.number for c in commits]} {sorted(changed)} {'reviewed' if seen else 'no review'}")
        self.bring(began, tip, f"ticket-{number}")

    def bring(self, began, tip, name):
        how = self.chance.choice(("merge", "merge", "squash", "left"))
        branch = f"{name}-{tip.number}"
        if how == "left" or self.chance.random() < .3:
            self.tips[branch] = tip
        if how != "left":
            tree = dict(self.head.tree)
            for n in FILES:
                was, here, there = (c.tree.get(n) for c in (began, self.head, tip))
                now = there if here == was else here if there in (was, here) else f"both {here!r} {there!r}\n"
                tree.pop(n, None) if now is None else tree.update({n: now})
            self.head = self.commit(tree, [self.head, tip] if how == "merge" else [self.head])
        self.say(f"{name} {tip.number}: {how}" + (f" as {self.head.number}" if how != "left" else ""))

    def change_route(self):
        self.settle_draft()
        if self.route == "build" and self.work is None:
            self.implement()
        route = self.chance.choice([r for r in ("build", "review", "review", "research") if r != self.route or r == "review"])
        closed = [name for name, there in (("to-tickets", self.route == "build" and self.tickets),
                                           ("implement", self.route == "build"),
                                           ("review", any(not look.ticket for look in self.looks))) if there]
        for name in reversed(closed):
            self.write(event="reopened", step=name, history=True)
        self.write(event="route", **{"from": self.route}, to=route, reason="r", mode=None, uncut=[])
        self.kept, self.looks = self.kept + self.looks, []
        self.open, self.last, self.tickets, self.work = [], None, 0, None
        self.route, self.base = route, self.pinned
        if route == "review":
            self.base = self.chance.choice(self.head.history())
            self.stand(event="work", loose=[], left=None)
        self.say(f"route {route}" + (f" --base {self.base.number}" if route == "review" else ""))

    # ------------------------------------------------------------ the second answer

    def looked(self, name, target, tickets):
        """Whether some order of the looks is a chain to `target`, found by trying them all."""
        def follow(content, unused):
            if content == target:
                return True
            for look in unused:
                if name in look.after or look.before is not None and name in look.before:
                    if look.before is None or look.before.get(name) == content:
                        if follow(look.after.get(name), [other for other in unused if other is not look]):
                            return True
            return False

        return follow(self.first.tree.get(name), [x for x in self.kept + self.looks if tickets or not x.ticket])

    def answer(self):
        """{what flow may say: the files it has to say it of}."""
        found = {"delivered": set(), "tickets": set(), "elsewhere": set(), "loose": set()}
        for name in FILES:
            now = self.head.tree.get(name)
            if now != self.first.tree.get(name) and not self.looked(name, now, False):
                found["tickets" if self.looked(name, now, True) else "delivered"].add(name)
        here = self.head.history()
        for tip in self.tips.values():
            for commit in tip.history():
                # Whether a ticket's work arrived is another question, with tests of its own.
                if commit in here or commit.when < 0 or commit in self.answered:
                    continue
                found["elsewhere"] |= {n for n in commit.touched() if not self.looked(n, tip.tree.get(n), True)}
        if self.draft is not None and self.draft != self.head.tree.get(DOCUMENT) and self.route == "research" \
                and not any(look.before is None and look.after[DOCUMENT] == self.draft for look in self.kept + self.looks):
            found["loose"].add(DOCUMENT)
        return found

    # ------------------------------------------------------------ flow's answer

    def build(self, repo):
        """The history as a repository, and the record that lies in it; returns {commit id: Commit}."""
        def git(*args, **kw):
            return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, **kw).stdout

        subprocess.run(["git", "init", "-q", "--template=", "-b", "main", str(repo)], check=True)
        stream = []
        for made in self.commits:
            stream += [f"commit refs/made/{made.number}", f"mark :{made.number}",
                       f"committer t <t@example.invalid> {BEGAN + made.when} +0000", "data 0"]
            stream += [f"{word} :{p.number}" for word, p in zip(["from"] + ["merge"] * 9, made.parents)] + ["deleteall"]
            for name, text in made.tree.items():
                stream += [f"M 100644 inline {name}", f"data {len(text)}", text]
            stream.append("")
        git("fast-import", "--quiet", input="\n".join(stream).encode())
        rows = git("for-each-ref", "--format=%(refname:lstrip=2) %(objectname)", "refs/made").decode().split("\n")[:-1]
        ids = {self.commits[int(n) - 1]: commit for n, commit in (row.split() for row in rows)}
        moves = [f"create refs/heads/{name} {ids[tip]}" for name, tip in {**self.tips, "main": self.head}.items()]
        moves += [f"delete refs/made/{made.number}" for made in self.commits]
        git("update-ref", "--stdin", input="\n".join([*moves, ""]).encode())
        git("reset", "-q", "--hard")
        (repo / ".git" / "info").mkdir(exist_ok=True)
        (repo / ".git" / "info" / "exclude").write_text(".mifal/\n")
        if self.draft is not None:
            (repo / DOCUMENT).write_text(self.draft)

        def spell(value):
            if isinstance(value, Commit):
                return ids[value]
            if isinstance(value, dict):
                return {k: spell(v) for k, v in value.items()}
            if isinstance(value, list):
                return [spell(v) for v in value]
            if isinstance(value, tuple) and value[0] == "commit":
                return f"commit {ids[value[1]]}"
            if isinstance(value, tuple):
                text = value[1].tree.get(value[2])
                raw = (text or "").encode()
                return "" if text is None else "100644 " + hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
            return {"REPO": str(repo), "COMMON": str(repo / ".git"), "DOCUMENT": str(repo / DOCUMENT)}.get(value, value) \
                if isinstance(value, str) else value

        (repo / ".mifal").mkdir()
        (repo / ".mifal" / "flow.md").write_text("\n".join([
            "# Flow record", "", "## Goal", "g", "", "## Workflow", "Flow: 1", f"Route: {self.route}",
            f"Start: {ids[self.base]}", "", f"## {flow_record.LOG}", *("- " + json.dumps(spell(e)) for e in self.log), ""]))
        return {commit: made for made, commit in ids.items()}

    def flow_says(self):
        """(flow's answer in the form of `answer`, what is wrong with the commits it names)."""
        with tempfile.TemporaryDirectory(prefix="flow-chance-") as folder:
            repo = Path(folder).resolve() / "repo"
            made = self.build(repo)
            ctx = flow_record.Context(validate_contracts, "flow", None, repo)
            said = flow_looked.unlooked(ctx, ctx.record())
        found, wrong = {"loose": {n for _, files in said["loose"] for n in files}}, []
        for key in ("delivered", "tickets", "elsewhere"):
            rows = [(made[c], files) for c, files in said.get(key, ())]
            wrong += [f"{key}: commit {c.number} does not touch {files}" for c, files in rows if not set(files) <= c.touched()]
            found[key] = {n for c, files in rows if c not in self.answered or key != "elsewhere" for n in files}
        return found, wrong


class ByChance(unittest.TestCase):
    def test_the_log_of_a_history_is_what_flow_writes(self):
        """Every kind of line, with its fields and what they hold, against a record flow wrote itself."""
        build = Tickets(self, count=1)
        build.ticket(7, 1)
        build.ok("done", "implement", "--check", build.integration_check())
        build.have("code-review")
        build.ok("done", "review", "--findings", str(build.whole_review()))
        build.ok("back", "review", "--reason", "read too fast")
        build.ok("route", "review", "--base", "HEAD~1", "--reason", "only look")
        build.ok("route", "research", "--reason", "a question")
        build.have("research")
        build.ok("done", "source", "--source", "t1.py:1")
        build.ok("done", "investigate", "--source", "test_t1.py:1")
        document = build.env.write("doc.md", "text\n")
        build.ok("done", "synthesize", "--file", str(document))
        reviewed = build.env.out / "read.md"
        reviewed.write_text(findings_text(hashlib.sha256(b"text\n").hexdigest(), reviewer="another agent", source="t1.py"))
        build.ok("done", "review", "--findings", str(reviewed))

        def shape(event):
            return (event["event"], event.get("kind") if event.get("step") != "review" else f"review {len(event['head'])}") \
                if event["event"] == "evidence" else (event["event"], event.get("step") == "implement")

        written = {shape(e): e for e in build.events()}
        for seed in SEEDS[:40]:
            history = History(seed)
            for event in history.log:
                event = dict(event, head="x" * (64 if "unseen" in event and event["unseen"] else 40)) \
                    if event.get("kind") == "review" else event
                real = written[shape(event)]
                # Only a record that starts as a review logs the base it started with.
                self.assertEqual(set(event) - set(real) - ({"base"} if event["event"] == "start" else set()), set(), event)

    def test_flow_names_what_no_chain_of_looks_leads_to_and_nothing_else(self):
        def compare(seed):
            history = History(seed)
            (said, wrong), owed = history.flow_says(), history.answer()
            return history, said, owed, wrong

        with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
            rows = list(pool.map(compare, SEEDS))
        kinds, shown = collections.Counter(), {}
        for seed, (history, said, owed, wrong) in zip(SEEDS, rows):
            here = [f"{'hides' if n in owed[key] else 'names'} {n} under {key}"
                    for key in owed for n in sorted(owed[key] ^ said[key])] + wrong
            text = len(history.told), f"seed {seed}: {'; '.join(here)}\n    " + "\n    ".join(history.told)
            for kind in {" ".join(w for w in line.split() if w not in FILES) for line in here}:
                kinds[kind] += 1
                shown[kind] = min(shown.get(kind, text), text)
        self.assertFalse(shown, f"histories with a wrong answer, by kind: {dict(kinds)}; the shortest of each:\n"
                         + "\n".join(text for _, text in shown.values()))
        # The histories hold what they are for: every answer is asked for, and silence too.
        asked = collections.Counter(key for _, _, owed, _ in rows for key in owed if owed[key])
        self.assertTrue(all(asked[key] > 5 for key in ("delivered", "tickets", "elsewhere", "loose")), asked)
        self.assertGreater(sum(not any(owed.values()) for _, _, owed, _ in rows), 20)


if __name__ == "__main__":
    unittest.main()
