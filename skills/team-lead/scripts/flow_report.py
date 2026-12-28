"""The end of a record: the report of what was proven, stated and left, and the move to the done folder."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
from pathlib import Path

import flow_document
import flow_looked
import flow_place
import flow_record as records
import flow_red
import flow_request
import flow_screen
import flow_tickets
import flow_words
from flow_kinds import implement, retro, review


def decisions(entry):
    """The self-settled decisions, each with what undoing it costs."""
    text = Path(entry["files"][0][0]).read_text(encoding="utf-8")
    return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]


def lies_now(record, path):
    """Where `path` is: a file of the record's folder moved with it when the record closed, and the plan that names it
    did not change."""
    folder, kept = record.path.parent.parent, record.path.with_suffix("")
    if path.exists() or record.path.parent.name != "done":
        return path
    path = Path(os.path.normpath(path))
    return kept / path.relative_to(folder) if folder in path.parents else path


def interview_lines(record):
    """How every interview of the record closed, in the words the record holds, and where there was none."""
    return [line for step, entry in flow_words.interviews(record) for line in interview(record, step, entry)]


def interview(record, step, entry):
    form, at = entry["form"], f" at {step}" * (step != "grilling")
    if form == "none":
        return [f"No interview{at}, as the agent judged: {entry['covers']}"]
    if form == "self_settled":
        why = f", because {entry['away'].strip()}" if entry.get("away") else "; the record does not say why"
        return [f"No interview{at}: the agent settled its own decisions{why}",
                "Decisions taken for you (self-settled):", *[f"- {d}" for d in decisions(entry)]]
    if form == "plan":
        path = Path(entry["files"][0][0])
        rows, _, _ = record.ctx.vc.scan_markdown(path.read_text(encoding="utf-8"))
        human = [row.shown.strip() for row in rows if re.match(r"Human-grilled:", row.shown, re.I)]
        tasks = [m.group(1) for m in (re.match(r"Griller:[^|]*\|\s*(.*\S)", row.shown, re.I) for row in rows) if m]
        by = ", ".join(records.tilde(lies_now(record, record.ctx.vc.workflow_path(task, path))) for task in tasks)
        if human:
            return [f"Interview{at} held before this record, as the accepted plan says: {records.tilde(path)} "
                    f"({'; '.join(human)})" + f"; another agent grilled it too: {by}" * bool(by)]
        return [f"Another agent grilled the accepted plan {records.tilde(path)}{at}; its brief and return: {by}"]
    said, _, where = re.sub(r"^(human|n/a: stated):", "", entry["covers"]).strip().rpartition(" | ")
    opening = f"Interview closed{at} on these words of the human, as the agent recorded them" \
        if form == "quote" else f"No interview{at}: the request stated the behaviour"
    return [f"{opening}: \"{said}\" ({records.tilde(where)})"
            + ("" if entry.get("said") else "; flow could not check the source")]


def review_lines(ctx, record, repo, head):
    """Every round of every route, each told by what it looked at: a commit, or a document's digest."""
    rulings, (ranges, taken) = record.rulings(), flow_looked.ranges(record)
    delivered = flow_place.blobs(ctx, record, repo, head) if repo and head else {}
    closed_at = {}
    for entry in review.closes(record):
        for name, took in entry.get("rulings", {}).items():
            closed_at.setdefault((name, *took), entry["head"])

    def fixed(found, ruling):
        line = f" (fix commit {ruling['fix'][:12]}"
        path = found["where"].split(":")[0]
        if path.casefold() != "missing":
            line += {True: f"; {path} changed between the reviewed commit and the fix",
                     False: f"; nothing between the reviewed commit and the fix changes {path}",
                     None: f"; flow cannot tell whether it touches '{found['where']}'"}[ruling["touches"]]
        closed = closed_at.get((found["id"], *review.taken(ruling)))
        line += f"; in the review that closed on {closed[:12]}" if closed else "; in no review that closed"
        if repo and head:
            if not ctx.ancestor(repo, ruling["fix"], head):
                line += "; that commit is not in the delivered history"
            if undone_here(ctx, record, repo, found, ruling, delivered):
                line += "; undone: what it changed reads as it did when the finding was made"
        return line + ")"

    def ruled(document):
        def line(found):
            ruling = rulings.get(found["id"])
            if ruling is None:
                return f"- {found['id']}, never ruled: {found['where']} | {found['trigger']} | {found['consequence']}"
            how = ", not fixed" if ruling["verdict"] == "later" else ""
            if ruling["verdict"] == "upheld":
                how = ", reported and not fixed here" if not ruling.get("fix") else \
                    f" (fixed in the document as sha256:{ruling['fix'][:12]})" if document else fixed(found, ruling)
            return review.told_finding(found, ruling, how)
        return line

    lines = []
    for seen in review.rounds(record):
        document = review.on_document(seen)
        name = next((r.told(ctx, repo) for r in ranges if r.seen == seen), None)
        if name is None:
            name = "sha256:" * document + seen["reviewed"][:12] + ", in a review that " + (
                "`back` took back" if seen in taken else "never closed")
        rows = review.told(record, seen, name, ruled(document))
        lines += rows if seen["findings"] else ["; ".join(rows)]
    for entry in review.closes(record):
        if entry.get("skipped") and entry.get("repo"):
            lines.append(f"No re-review of the fixes at {entry['head'][:12]}: {entry['skipped']} "
                         f"(changed after its last round: {', '.join(entry['unseen'])})")
        elif entry.get("skipped"):
            lines.append(f"No re-review of the document as fixed: {entry['skipped']}")
    return lines


def undone_here(ctx, record, repo, finding, ruling, delivered):
    """Whether every file the fix commit changed is delivered as the finding's review saw it."""
    seen = next(e for e in review.rounds(record) for f in e["findings"] if f["id"] == finding["id"])
    if not (ctx.holds(repo, ruling["fix"]) and ctx.holds(repo, seen["reviewed"])):
        return False
    listed = ctx.tool.git(repo, "diff-tree", "-r", "-z", "--no-commit-id", "--name-only", "--no-renames",
                          ruling["fix"]).split(b"\0")
    changed = [os.fsdecode(n) for n in listed if n]
    was = flow_place.blobs(ctx, record, repo, seen["reviewed"])
    return bool(changed) and all(delivered.get(n) == was.get(n) for n in changed)


def listed(names):
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


def split(text):
    try:
        return shlex.split(text)
    except ValueError:
        return []


def commands_in(argv):
    """The words of a run, and of each text it gave `sh`, `bash` or `zsh` with -c."""
    yield list(argv)
    for at, word in enumerate(argv):
        if os.path.basename(word) in ("sh", "bash", "zsh"):
            flag = next((n for n in range(at + 1, len(argv) - 1) if re.fullmatch(r"-[a-z]*c", argv[n])), None)
            if flag:
                yield split(argv[flag + 1])


def is_agreed_check(check, argv):
    """Whether the run of `argv` is the check agreed for its claim: its last words are the check's, the program perhaps
    with a folder in front."""
    agreed = split(check)
    for words in commands_in(argv) if agreed else ():
        start = len(words) - len(agreed)
        if start < 0 or words[start + 1:] != agreed[1:]:
            continue
        # One word after another is a file that was run, not the program: `python3 other/x.py` did not run `x.py`.
        program = start == 0 or len(agreed) > 1
        if words[start] == agreed[0] or program and words[start].endswith("/" + agreed[0]):
            return True
    return False


def plain(ctx, text):
    """Text that others wrote, on one line of its own."""
    return ctx.vc.shown(" ".join(text.split()))


def claim_lines(ctx, record, closing):
    lines, quoted, agreed = [], closing.get("quotes", {}), retro.claims(record)
    for name, (text, stated) in closing["met"].items():
        if stated:
            lines.append(f"Claim {name}: stated by the agent, no run record: {text}")
        else:
            proof, _, path = text.rpartition(" | ")
            beside = closing.get("lying", {}).get(name)
            run, check = ctx.vc.complete_run_record(Path(path)), agreed.get(name, "")
            lines.append(f"Claim {name}: passed, `{implement.command_line(run)}`, {proof}"
                         + ("" if is_agreed_check(check, run["argv"]) else
                            f"; another command than the agreed check `{plain(ctx, check)}`")
                         + (f"; ran with {listed(beside)} in no commit" if beside else "")
                         + (f"; {quoted[name]}" if name in quoted else ""))
    return lines


def verify_skills(ctx, repo):
    """{its name in the repository: the folder it resolves to} of the project's own `verify` skills, nested ones too."""
    listed = ctx.tool.git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
                          ":(glob)**/skills/verify", ":(glob)**/skills/verify/**")
    names = {".agents/skills/verify", ".claude/skills/verify"}
    for name in listed.split(b"\0"):
        found = re.match(r"((?:.*/)?\.(?:agents|claude)/skills/verify)(?:/|$)", os.fsdecode(name))
        names |= {found[1]} if found else set()
    folders = {name: (repo / name).resolve() for name in sorted(names)}
    return {name: folder for name, folder in folders.items() if repo in folder.parents and (folder / "SKILL.md").is_file()}


def product(ctx, record, closing):
    """(the line on the running product or None, whether a `verify` skill of the repository was left unused). It says
    what was run, not what that run reached."""
    if record.route() not in ("build", "debug"):
        return None, False
    repo = (flow_place.place(ctx, record) if record.work() else flow_place.repository(ctx, record)).resolve()
    skills, commands, used = verify_skills(ctx, repo), [], set()
    for text, stated in closing["met"].values():
        if stated:
            continue
        run = ctx.vc.complete_run_record(Path(text.rpartition(" | ")[2]))
        ran_in = Path(run["repo"]).resolve()
        inside = [repo / path.relative_to(ran_in) for path in flow_red.named_by(run) if ran_in in path.parents]
        here = {name for name, folder in skills.items() for path in inside
                if path.is_file() and folder in path.resolve().parents}
        if here:
            used |= here
            commands.append(plain(ctx, implement.command_line(run)))
    if not commands:
        return "Running product: no claim was closed by a `verify` run", bool(skills)
    changed = [(repo / name).resolve() for name in (record.work() or {}).get("changed", {})]
    said = any(skills[name] == path or skills[name] in path.parents for name in used for path in changed)
    line = "Running product: checked by " + ", ".join(f"`{c}`" for c in dict.fromkeys(commands))
    return line + "; files of that skill changed in this work" * said, False


NO_REVIEWER = "In the history since the start: in none of these ranges: "


def rejected(record):
    """(finding, why) of every finding that was rejected, in the record and in the accepted returns."""
    ruled = [*record.rulings().values(), *(r for event in record.logged("accept") for r in event.get("rulings", []))]
    return list(dict.fromkeys((r["id"], r["why"]) for r in ruled if r["verdict"] == "rejected"))


def look_first(ctx, record, closing, unused):
    """What a person should check before the rest, from facts the report already holds; `unused` says the repository
    has a `verify` skill that no claim used."""
    agreed, found = retro.claims(record), []
    for name, (text, stated) in closing["met"].items():
        if stated:
            found.append(f"Claim {name} was only stated by the agent")
        elif not is_agreed_check(agreed.get(name, ""), ctx.vc.complete_run_record(Path(text.rpartition(" | ")[2]))["argv"]):
            found.append(f"Claim {name} was closed by another command than its agreed check")
    if unused:
        found.append("The repository has a `verify` skill and no claim was closed by a run of it")
    if record.work():
        found += [f"Commits put before no reviewer: {line[len(NO_REVIEWER):]}"
                  for line in flow_looked.lines(ctx, record, whole=False) if line.startswith(NO_REVIEWER)]
    found += [f"Rejected finding {finding}: {why}" for finding, why in rejected(record)]
    for step, entry in flow_words.interviews(record):
        if entry["form"] == "self_settled":
            found += [f"Decided alone: {decision}" for decision in decisions(entry)]
        elif entry["form"] == "none":
            found.append(f"No interview, as the agent judged: {entry['covers']}")
    if not found:
        return ["Look here first: nothing flow knows of"]
    return ["Look here first:", *[f"- {plain(ctx, line)}" for line in found]]


def held_run(ctx, files, digest):
    """The run record among `files` that has `digest`, or None when it is gone or changed."""
    path = next((p for p, held in files if held == digest), None)
    if path is None or records.digest_or_none(Path(path)) != digest:
        return None
    try:
        return ctx.vc.complete_run_record(Path(path))
    except (OSError, UnicodeError, ValueError, TypeError, KeyError):
        return None


def differing_between(ctx, record, repo, red, green):
    """The files whose content differs between what the `red` and the `green` run saw, or None when `repo` cannot say."""
    heads = [red["before"]["head"], green["before"]["head"]]
    if not all(ctx.holds(repo, head) for head in heads):
        return None
    between = ctx.tool.git(repo, "diff-tree", "-r", "-z", "--no-commit-id", "--name-only", "--no-renames", *heads)
    names = {os.fsdecode(n) for n in between.split(b"\0") if n} if heads[0] != heads[1] else set()
    names |= {*red["before"]["files"], *green["before"]["files"]}

    def seen(run, name):
        """(the digest of the bytes, whether they can run) of `name` as `run` saw it, or None without the file."""
        state = run["before"]["files"].get(name)
        if state:
            return None if state["kind"] == "deleted" else (state["sha256"], state.get("executable", False))
        row = ctx.tool.git(repo, "ls-tree", "-z", "--full-tree", run["before"]["head"], "--", f":(top,literal){name}")
        if not row:
            return None
        mode, _, blob = row.split(b"\t", 1)[0].split()
        return hashlib.sha256(ctx.tool.git(repo, "cat-file", "blob", blob.decode())).hexdigest(), mode == b"100755"

    folder = flow_place.record_folder(ctx, record, repo)
    return sorted(n for n in names if flow_place.outside(n, folder) and seen(red, n) != seen(green, n))


def proof(ctx, record, repo, of, keys, files, digests):
    """One line with the commands of the runs `digests`, in the order of `keys`, and what changed from red to green."""
    runs = {key: held_run(ctx, files, digest) for key, digest in zip(keys, digests)}
    if not runs or not all(runs.values()):
        return f"Proof{of}: its run records are gone"
    said = ", ".join(f"{key} `{plain(ctx, implement.command_line(runs[key]))}`"
                     for key in ("red", "green", "check") if key in runs)
    if "red" in runs:
        names = differing_between(ctx, record, repo, runs["red"], runs["green"])
        said += "; changed between red and green: " + (
            "flow cannot tell" if names is None else listed([plain(ctx, n) for n in names]) if names else "nothing")
    return f"Proof{of}: {said}"


def proof_lines(ctx, record, repo):
    """The red, green and check commands of the delivered work, per ticket in a build of several."""
    work = record.work()
    if not work.get("names"):
        return []
    rows, lines = work.get("tickets", []), []
    for name, number, commit in rows:
        event = next(e for e in reversed(flow_tickets.accepts(record, name)) if e["id"] == number and e["commit"] == commit)
        keys = ("check", "red", "green")[:len(event["runs"])]
        lines.append(proof(ctx, record, repo, f" of ticket {name}", keys, event["files"], event["runs"]))
    of = " of the merged tickets" * bool(rows)
    return lines + [proof(ctx, record, repo, of, work["names"], work["files"], work["runs"])]


def step_lines(record):
    """What each step that owes no code was closed on, and by whom that is known."""
    lines = []
    for step, entry in record.evidence().items():
        if entry.get("cause"):
            lines.append(entry["cause"])
        if entry["kind"] not in STATED or step == record.work_step() and not entry.get("only"):
            continue
        lines.append(f"Step {step}: {entry['covers']}" + (f" ({flow_words.NOTE})" if entry["kind"] == "tracker" else ""))
        if entry.get("ranked"):
            lines += [f"Smallest failing case: `{entry['minimised']}`", "Hypotheses, as ranked before testing:",
                      *[f"- {guess}" for guess in entry["ranked"]]]
    return lines


def left_out(record):
    """What the agent left out on its own word and no other line tells: the test, the spec and tickets, and the checks
    that `start` asks about."""
    lines = [f"No test was seen failing and then passing, because the agent says no behaviour changed: {entry['why']}"
             for entry in record.evidence().values() if entry["kind"] == implement.NAME and entry.get("why")]
    one = re.match(r"multi-session:\s*no;\s*reason:\s*(.*?)(?:\s+at:\S+)?$", record.value("Route decision"), re.I)
    if one:
        lines.append(f"No spec and no tickets, as the agent judged: {one.group(1)}")
    for key, what in (("DDD", "The check against documentation (DDD)"), ("UX", "UX acceptance")):
        value = record.value(key)
        if re.match("n/a:", value, re.I) and value != records.UNSAID[key]:
            lines.append(f"{what} was not selected at start, as the agent judged: {value.partition(':')[2].strip()}")
    return lines


def ending(record):
    lines = left_out(record) + interview_lines(record) + flow_words.lines(record)
    for note in [n for e in record.evidence().values() for n in e.get("notes", [])]:
        lines.append(note[0].upper() + note[1:])
    lines += flow_tickets.earlier_lines(record)
    lines += [quote for step, e in record.evidence().items() if step not in ("retro", "report")
              for quote in e.get("quotes", [])]
    return lines + flow_screen.report_lines(record)


# The kinds whose steps the report names one by one; the others have lines of their own.
STATED = ("file", "tracker", "verify-claim", "hypothesis", "reproduce", "diagnose", "regression")
LIMIT = "Flow proves files, digests and order, not that anyone read or thought"


def plain_report(ctx, record, closing):
    """The report of a route that delivers no code."""
    repo = flow_place.repository(ctx, record)
    running, unused = product(ctx, record, closing)
    lines = [f"Report: {record.goal()}", *look_first(ctx, record, closing, unused),
             *flow_request.report_lines(record), *flow_document.report(record),
             *review_lines(ctx, record, repo, ctx.head(repo) if repo else None), *flow_looked.lines(ctx, record)]
    lines += claim_lines(ctx, record, closing) + [running] * bool(running)
    lines += step_lines(record) + ending(record)
    last = record.steps()[-1]
    lines += [f"Next, if {when}: {skill}" for when, skill in last.offers]
    if last.boundary != "continue":
        lines.append(f"Boundary: {last.boundary}")
    if closing["pr"]:
        lines.append(f"Pull request: {closing['pr']}")
    return [*lines, f"{LIMIT}; {flow_looked.LIMIT}."]


def report(ctx, record):
    evidence = record.evidence()
    closing = evidence.get("retro") or evidence["report"]
    if not record.work():
        return plain_report(ctx, record, closing)
    repo = flow_place.place(ctx, record)
    head = closing["head"]
    name = flow_place.branch(ctx, repo)
    against = record.value("Start")[:12]
    made = "Delivered" if record.work_step() else f"Judged against {against}" + \
        ", review cut by the human" * ("review" not in evidence)
    running, unused = product(ctx, record, closing)
    lines = [f"Report: {record.goal()}", *look_first(ctx, record, closing, unused),
             f"{made}: {records.tilde(repo)} at {head[:12]}" + (f" ({name})" if name else "")]
    lines += flow_request.report_lines(record)
    other = flow_place.elsewhere(ctx, record)
    if other:
        lines.append(f"The checkout flow was run from, {records.tilde(other)} at {ctx.head(other)[:12]}, holds "
                     "other content.")
    _, named = flow_place.loose(ctx, record, repo)
    if record.route() == "review":
        named = sorted({*named, *record.at_start().get("untracked", {})})
    if named:
        since = "there when the review began or the judging moved" if record.route() == "review" else \
            "first seen when the judging moved there"
        lines.append(f"In no commit, {since}: {', '.join(named)}")
    reason, same = flow_place.accepted(record, repo), flow_place.as_before(ctx, record, repo, head)
    if reason:
        missing = flow_place.work_missing(ctx, record, repo, head)
        lines.append(f"The checkout was accepted with --here --reason {reason}"
                     + ("; every file the work changed reads there as before the work" if missing else ""))
    if same:
        lines.append(f"These files of the work read as before the work: {listed(same)}")
    skipped = flow_place.left_out(ctx, record, repo, head)
    if skipped:
        lines.append(f"In the record's folder, delivered, and compared by no step: {listed(skipped)}")
    left = record.work().get("left")
    if left:
        lines.append(f"Left out of this review, untracked in {records.tilde(left['folder'])}: {listed(left['files'])}")
    lines += claim_lines(ctx, record, closing) + [running] * bool(running) + proof_lines(ctx, record, repo)
    lines += step_lines(record) + review_lines(ctx, record, repo, head)
    lines += flow_looked.lines(ctx, record)
    lines += ending(record)
    checked = record.work()["covers"].split()[-1]
    if not ctx.ancestor(repo, checked, head):
        step = record.work_step() or "review"
        lines.append(f"The commit {step} {'checked' if record.work_step() else 'began on'}, {checked[:12]}, is not in "
                     "the delivered history.")
    if closing["kind"] == "retro" and closing["smooth"]:
        lines.append(f"Retrospective: smooth, examined: {closing['smooth']}")
    elif closing["kind"] == "retro":
        found = closing["candidates"]
        lines.append(f"Retrospective, {records.tilde(closing['files'][0][0])}: " + (
            "what would make the next session better, most severe first as the retro orders it:" if found else
            f"no candidates ({closing['examined']})"))
        lines += ["- " + " | ".join(c) for c in found]
    if closing["pr"]:
        lines.append(f"Pull request: {closing['pr']}")
    lines.append(f"{LIMIT}, or that a fix mends its finding; {flow_looked.LIMIT}.")
    return lines


def open_steps(record):
    return [label for done, label in record.checklist() if not done and label != "Report"]


def slug(record, when):
    words = re.sub(r"[^a-z0-9]+", "-", record.goal().lower()).strip("-")[:40].rstrip("-") or "task"
    return f"{when:%Y%m%dT%H%M%S}Z-{words}"


def close(ctx, record, how, when, settle=None):
    """Mark the record closed and write it: a named record stays, the default one moves to done/ with its evidence.

    `settle` rewrites what names a path, once the paths are the final ones. Returns where the record is."""
    record.log(event="closed", how=how, at=records.log_stamp(when))
    if ctx.named is not None:
        if settle:
            settle()
        record.write()
        return record.path
    folder = record.path.parent
    done = folder / "done"
    name, n = slug(record, when), 1
    while (done / f"{name}.md").exists() or (done / name).exists():
        n += 1
        name = f"{slug(record, when)}-{n}"
    kept = done / name
    kept.mkdir(parents=True)
    moving = [p for p in folder.iterdir() if p.name not in (".gitignore", "done", record.path.name)]
    for path in moving:
        os.replace(path, kept / path.name)
        old, new = str(path), str(kept / path.name)
        # Log lines hold JSON strings, where a name outside ASCII is escaped.
        record.text = record.text.replace(old, new).replace(json.dumps(old)[1:-1], json.dumps(new)[1:-1])
    old, record.path = record.path, done / f"{name}.md"
    if settle:
        settle()
    record.write()
    old.unlink()
    return record.path
