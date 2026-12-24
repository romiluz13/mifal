"""Steps closed by a file, a run or a source: what the step found, never empty text."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import flow_document
import flow_place
import flow_record as records
from flow_kinds import implement

NAME = "file"
FLAGS = ("file", "run", "source")
ASKS = {
    ("research", "source"): "the primary sources to read",
    ("research", "investigate"): "the notes, each claim with its source",
    ("research", "synthesize"): "the finished Markdown file, which is then reviewed",
    ("research", "verify"): "how the claims were held against their sources",
    ("plan", "inspect"): "what the code and documents say today",
    ("plan", "plan"): "the plan, which is then reviewed",
    ("plan", "verify"): "how the plan was held against the request",
    ("review", "inspect"): "what the change and its spec are, and what the repository's own checks say",
    ("review", "substantiate"): "what shows that each upheld finding is real",
    ("review", "verify"): "the last check of the review",
}


def add_arguments(parser):
    parser.add_argument("--file", help="a file this step wrote; flow keeps a copy")
    parser.add_argument("--run", help="a run record made in this step, whatever its result")


def only_file(record, step):
    return step == flow_document.step(record)


def hint(ctx, record):
    step = record.current()[0]
    owed = ASKS.get((record.route(), step), "what the step found")
    if only_file(record, step):
        return owed + " (--file)", "--file FILE"
    return (f"{owed}: a file (--file), a run of this step (--run; {implement.run_hint(ctx, record, 'NAME')}), or a "
            "source that exists (--source, a web address or PATH:LINE)", "--file FILE")


def used(record):
    """Every digest or source a step was ever closed on, history included."""
    return {e.get("proof"): e["step"] for e in record.logged("evidence") if e.get("proof")}


def served(record, proof, step):
    """(the evidence `proof` last was, whether `step` may close on it again): the same step of the same route may, once
    it was reopened, whatever the route was in between."""
    events = record.events()
    route = next((e["from"] for e in events if e.get("event") == "route"), record.route())
    last, of = None, None
    for event in events:
        if event.get("event") == "route":
            route = event["to"]
        elif event.get("event") == "evidence" and event.get("proof") == proof:
            last, of = event, route
    return last, bool(last) and (last["step"], of) == (step, record.route())


def content(ctx, record):
    """What this step speaks of, as one digest each: the document this record delivers, and the committed code."""
    root = flow_place.place(ctx, record) if record.work() else ctx.worktree()
    return {"document": flow_document.now(record),
            "code": flow_place.content(ctx, record, root, ctx.head(root)) if root else None}


def changed(before, now):
    """Whether the content moved between two answers of `content`: the document where there is one, else the code."""
    key = "document" if before.get("document") and now["document"] else "code"
    return None not in (before.get(key), now[key]) and before[key] != now[key]


def cited(ctx, source):
    """The digest of the lines `PATH[:LINE[-LINE]]` names, or None of a web address."""
    where = exists(ctx, source)
    if not where or not Path(where).is_file():
        return None
    lines, at = Path(where).read_bytes().splitlines(), re.search(r":(\d+)(?:-(\d+))?(#.*)?$", source)
    if at:
        lines = lines[int(at.group(1)) - 1:int(at.group(2) or at.group(1))]
    return hashlib.sha256(b"\n".join(lines)).hexdigest()


def exists(ctx, source):
    """The file `PATH[:LINE][#ANCHOR]` names, a web address as it is, or None."""
    if re.fullmatch(r"https?://[^\s/]+\S*", source):
        return source
    target = ctx.cwd / re.sub(r"(:\d+(-\d+)?)?(#.*)?$", "", source)
    return str(target.resolve()) if target.is_file() else None


def run_of_step(ctx, record, value, rules):
    """A complete run made since the step opened, on what the repository holds now."""
    again = implement.run_hint(ctx, record, "NEW-NAME")
    loaded = implement.load(ctx, value, "run", rules, again)
    rules.stop()
    target, run = loaded
    repo = Path(run["repo"]).resolve()
    implement.same_repository(ctx, record, repo, rules, again)
    rules.check("run-used", records.sha256_file(target) not in record.used_runs(),
                "--run already served another step", again)
    rules.check("run-fresh", records.log_time(run["startedAt"]) > record.opened(record.current()[0]),
                "--run ran before the step opened", again)
    rules.check("run-current", run["before"]["head"] == run["after"]["head"] == ctx.head(repo),
                "--run ran on an older commit", again)
    rules.stop()
    return target, run


def collect(ctx, record, args, rules):
    step = record.current()[0]
    fix = ctx.command(f"done {step} --file FILE")
    chosen = [n for n in FLAGS if getattr(args, n) is not None]
    allowed = ("file",) if only_file(record, step) else FLAGS
    rules.check("file-one", len(chosen) == 1 and chosen[0] in allowed,
                f"step {step} needs " + ("its document: --file FILE" if allowed == ("file",) else
                                         "exactly one of --file FILE, --run RECORD and --source WHERE"), fix)
    rules.stop()
    return close(ctx, record, chosen[0], getattr(args, chosen[0]), rules, fix)


def close(ctx, record, form, value, rules, fix):
    """The log entry of one file, run or source."""
    step = record.current()[0]
    if form == "run":
        target, run = run_of_step(ctx, record, value, rules)
        digest = records.sha256_file(target)
        return {"kind": NAME, "form": form, "files": [[str(target), digest]], "runs": [digest],
                "quotes": implement.quotes(ctx, {step: (target, run)}),
                "covers": f"a run that {run['outcome']}: {' '.join(run['argv'])[:200]}"}
    if form == "source":
        found = exists(ctx, value.strip())
        rules.check("source-there", found, f"--source '{value[:60]}' is no web address and no file here", fix)
        proof = value.strip()
    else:
        target = (ctx.cwd / value).resolve()
        rules.check("file-there", target.is_file() and target.read_bytes().strip() != b"",
                    f"{records.tilde(target)} is not a non-empty file", fix)
        rules.stop()
        proof = records.sha256_file(target)
    last, again = served(record, proof, step)
    rules.check("file-used", last is None or again, f"this already closed step {last and last['step']}, so it does not "
                f"show what step {step} did", f"give what step {step} itself found: {fix}")
    rules.stop()
    seen = {"held": content(ctx, record), "cited": cited(ctx, proof) if form == "source" else None}
    notes = []
    if again and last.get("cited") != seen["cited"]:
        notes = [f"{step}: {proof} was given before; what stands there changed since"]
    elif again:
        notes = [f"{step}: the same {form} as before, given again after the step was reopened"
                 + ", though the content changed since" * changed(last.get("held") or {}, seen["held"])]
    if form == "source":
        return {"kind": NAME, "form": form, "files": [], "proof": proof, "notes": notes, "covers": proof, **seen}
    kept = records.keep(record, target, step)
    return {"kind": NAME, "form": form, "files": [[str(kept), proof]], "proof": proof, "original": str(target),
            "notes": notes, "covers": str(target), **seen}


def verify(ctx, record, entry, rules):
    rules.check("file-shape", bool(entry["files"]) or entry["form"] == "source",
                f"the {entry['step']} evidence lost its file", "restore the record")
