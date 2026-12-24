"""Steps closed by a file, a run or a source: what the step found, never empty text."""
from __future__ import annotations

import re
from pathlib import Path

import flow_document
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
    """(the step `proof` closed, whether `step` may close on it again): it may when this same step was reopened and
    the route is still the one it was closed on."""
    was, closed, here = None, False, False
    for event in record.events():
        kind = event.get("event")
        if kind == "evidence" and event.get("proof") == proof:
            was, closed, here = event["step"], True, True
        elif kind == "reopened" and event["step"] == was:
            closed = False
        elif kind == "route" and not closed:
            here = False
    return was, was == step and here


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
    was, again = served(record, proof, step)
    rules.check("file-used", was is None or again, f"this already closed step {was}, so it does not show what step "
                f"{step} did", f"give what step {step} itself found: {fix}")
    rules.stop()
    notes = [f"{step}: the same {form} as before, given again after the step was reopened"] if again else []
    if form == "source":
        return {"kind": NAME, "form": form, "files": [], "proof": proof, "notes": notes, "covers": proof}
    kept = records.keep(record, target, step)
    return {"kind": NAME, "form": form, "files": [[str(kept), proof]], "proof": proof, "original": str(target),
            "notes": notes, "covers": str(target)}


def verify(ctx, record, entry, rules):
    rules.check("file-shape", bool(entry["files"]) or entry["form"] == "source",
                f"the {entry['step']} evidence lost its file", "restore the record")
