"""Review: findings received while the reviewed commit was the tree, one ruling each, a named fix for each upheld
one, and then either a look at the fixes with a passing check, or the solo statement that there was none."""
from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path

import flow_document
import flow_place
import flow_record as records
import flow_request
from flow_kinds import implement, spec

NAME = "review"
FLAGS = ("findings", "no_rereview", "check")
VERDICTS = ("upheld", "rejected", "later")
AXES = ("Standards", "Spec")
FORMAT = ("'Reviewed: <commit>', 'Reviewer: self' or their name, 'Spec: PATH' or 'Spec: none: WHY', then "
          "'## Standards' and '## Spec', each with a '- F1 | where, or missing | trigger, rule, smell or spec line | "
          "consequence' line per finding, or one 'none: <what was examined>'")

# Matt's page on code-review: a reviewer can find the skill again and start more; one report reached over 50.
ALONE = "Sub-agents that review are told to start no agents."
SAME_CAUSE = ". Look for the same cause elsewhere in this repository, and say in the findings file where you looked"


def add_arguments(parser):
    parser.add_argument("--findings", help="review: the findings file, when nothing in it is still to be ruled")
    parser.add_argument("--no-rereview", help="review, solo only: why nobody looked at the fixes again")


def spec_owed(ctx, record):
    """The 'Spec:' line this review owes when a request is saved, as typed from here, or ''."""
    return flow_request.spec_line(record, spec.decided(record, "spec"), lambda path: str(path.relative_to(ctx.cwd))
                                  if ctx.cwd == ctx.worktree() and ctx.cwd in path.parents else str(path))


def form(ctx, record):
    """What a findings file holds, with the line this record's request asks for."""
    line = spec_owed(ctx, record)
    return FORMAT.replace("'Spec: PATH' or 'Spec: none: WHY'", f"'{line}'") if line else FORMAT


def rounds(record):
    return record.logged("findings")


def looked(record):
    """The rounds that count as a look: a review taken back by `back` or `route` starts again without them."""
    found = []
    for event in record.events():
        if event.get("event") == "findings":
            found.append(event)
        elif event.get("event") == "route" or \
                event.get("event") == "reopened" and event.get("step") == NAME and event.get("history"):
            found = []
    return found


def on_document(seen):
    """Whether a round looked at a document: its digest is then both what was reviewed and its content."""
    return seen["reviewed"] == seen.get("content")


def closes(record):
    """Every time review closed, the reopened ones included."""
    return [e for e in record.logged("evidence") if e.get("kind") == NAME]


def since(record):
    """Evidence of the review must be newer than this: its opening, or the close that no longer holds."""
    earlier = [records.log_time(e["at"]) for e in closes(record)[-1:]]
    return max([*earlier, *filter(None, [record.opened("review")])], default=None)


def stale(ctx, record):
    """Why the delivered content is not the reviewed one: ('loose', files), ('differs', what), or None."""
    if not record.work():
        return flow_document.stale(record)
    repo = flow_place.place(ctx, record)
    head = ctx.head(repo)
    loose, _ = flow_place.loose(ctx, record, repo)
    if loose:
        return "loose", ", ".join(loose[:5])
    entry = record.evidence().get("review")
    if entry is None:
        return None  # the human cut the review
    reviewed = entry["head"]
    if flow_place.content(ctx, record, repo, head) == entry["content"]:
        return None
    if not ctx.holds(repo, reviewed):
        return "differs", f"the reviewed commit {reviewed[:12]} is gone from the repository"
    commits = ctx.tool.git(repo, "log", "--format=%h %s", "--max-count=5", f"{reviewed}..{head}").decode()
    files = flow_place.differing(ctx, record, repo, reviewed, head)
    named = "; ".join(commits.split("\n")[:-1]) or f"the history moved off {reviewed[:12]}"
    return "differs", f"commits {named}; files {', '.join(files[:5])}"


def not_finished(ctx, record, found, rules):
    """Refuse `found` of stale() as an unfinished review."""
    kind, what = found
    if kind == "loose":
        rules.check("delivered-loose", False, f"nobody looked at the uncommitted {what}",
                    f"commit or ignore what this task changed, then {ctx.command()}{flow_place.THEIRS}")
    else:
        rules.check("delivered-reviewed", False,
                    f"the review is not finished: the delivered content is not the reviewed one ({what})",
                    ctx.command("findings FILE"))


def is_self(record, reviewer):
    return reviewer.strip().casefold() in ("self", record.value("Executor").casefold())


def parse(text, axes=AXES):
    """What a findings file says: reviewed, reviewer, spec, findings, scopes ({axis: what a 'none:' line examined})
    and faults ({axis: why the lines it holds are no review}). A line under no axis of `axes` has the axis ''."""
    heads, held, axis, judge = {}, {}, "", []
    for line in (line.strip() for line in text.splitlines()):
        if line.startswith("## "):
            axis = next((a for a in axes if re.match(rf"{a}(\W|$)", line[3:].strip(), re.I)), "")
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if sep and key in ("Reviewed", "Reviewer", "Spec") and key not in heads:
            heads[key] = value.strip()
        elif re.match(r"(?:- )?Judge\s*(?:\(.*\)\s*)?:", line, re.I):
            judge.append(line)
        else:
            held.setdefault(axis, []).append(line)
    found, scopes, faults = [], {}, {}
    for axis, lines in held.items():
        listed, examined, faults[axis] = records.rows(lines, "finding")
        found += [{**dict(zip(("id", "where", "trigger", "consequence"), row)), **({"axis": axis} if axis else {})}
                  for row in listed]
        if examined:
            scopes[axis] = examined
    return {"reviewed": heads.get("Reviewed", ""), "reviewer": heads.get("Reviewer", ""), "spec": heads.get("Spec", ""),
            "findings": found, "scopes": scopes, "faults": faults, "judge": judge}


def no_spec(spec):
    """Why there is no spec, '' when words like 'none' or 'no spec' do not say, or None when `spec` names one."""
    said = re.match(r"(?:none|no spec(?:ification)?)(?![-/\w]|\.\w)\s*(:?)(.*)", spec.strip(), re.I)
    return (said.group(2).strip() if said.group(1) else "") if said else None


def fault(said):
    """The first thing that keeps a parsed findings file from being a review on both axes, or ''."""
    why = no_spec(said["spec"])
    if not records.filled(said["spec"]):
        return "it has no 'Spec:' line with what the change was held to"
    if why is not None and not records.filled(why):
        return f"'Spec: {said['spec']}' does not say why there is no spec; write 'Spec: none: WHY'"
    if "" in said["faults"]:
        loose = next((f["id"] for f in said["findings"] if "axis" not in f), f"'none: {said['scopes'].get('')}'")
        return f"it {said['faults']['']}" if said["faults"][""] else \
            f"{loose} is under neither '## Standards' nor '## Spec'"
    if why is not None and any(f["axis"] == "Spec" for f in said["findings"]):
        return "it names no spec, so '## Spec' can hold no finding"
    for axis in AXES:
        empty = "" if axis == "Spec" and why is not None else records.rows([], "finding")[2]
        if said["faults"].get(axis, empty):
            return f"'## {axis}' {said['faults'].get(axis, empty)}"
    return ""


def told(record, seen, name, line):
    """The report's lines on one round: each axis with its own count and `line(finding)` for each; never one list."""
    def count(found):
        return f"{len(found)} finding{'s' * (len(found) != 1)}"

    who = "self-review" if is_self(record, seen["reviewer"]) else \
        f"review by {seen['reviewer']}, as its findings file says"
    head = f"Review: {who} of {name}"
    if "spec" not in seen:
        # Received before the axes were asked for.
        what = f"no findings ({seen['scope']})" if seen["scope"] else count(seen["findings"])
        return [f"{head}, {what}, in one list and not by axis", *map(line, seen["findings"])]
    lines = [head]
    for axis in AXES:
        found, label = [f for f in seen["findings"] if f["axis"] == axis], axis
        if axis == "Spec":
            why = no_spec(seen["spec"])
            if why is not None:
                lines.append(f"Spec: not reviewed, the findings file says there is no spec: {why}")
                continue
            label = f"Spec ({seen['spec']}" + (f"; the record pins {seen['pinned']})" if seen.get("pinned") else ")")
        lines.append(f"{label}: " + (count(found) if found else f"no findings ({seen['scopes'][axis]})"))
        lines += map(line, found)
    return lines


def told_finding(found, ruling, how):
    """One finding with its ruling; `how` is what became of it."""
    return (f"- {found['id']} {ruling['verdict']}{how}: {found['where']} | {found['trigger']} | {found['consequence']}; "
            f"ruling: {ruling['why']}")


def missing_work(ctx, record, repo, head, rules):
    rules.check("work-missing", not flow_place.lacks_work(ctx, record, repo),
                f"none of what implement changed is in {records.tilde(repo)} at {head[:12]}", flow_place.ways_on(ctx))


def work_absent(ctx, record):
    """The view of a judged checkout that holds none of the work, or None."""
    repo = flow_place.place(ctx, record)
    if not flow_place.lacks_work(ctx, record, repo):
        return None
    reason = ctx.command('done --here --reason "WHERE THE WORK IS"')
    return (f"the work: none of what implement changed is in {records.tilde(repo)}. Bring it there, or stand in the "
            "checkout that holds it", ["Next: " + ctx.command("done --here"),
                                       "or, only if it is there under other names: " + reason])


def found_content(ctx, record, repo, seen):
    return seen.get("content") or flow_place.content(ctx, record, repo, seen["reviewed"])


def undone(ctx, record, repo, head):
    """The upheld findings not closed before whose content is still, or again, the one they were found in."""
    before, rulings = history(record), record.rulings()
    now = flow_place.content(ctx, record, repo, head)
    return [f["id"] for e in rounds(record) for f in e["findings"]
            if f["id"] in rulings and rulings[f["id"]]["verdict"] == "upheld" and rulings[f["id"]].get("fix")
            and before.get(f["id"]) != taken(rulings[f["id"]]) and found_content(ctx, record, repo, e) == now]


def dropped(ctx, record, repo, head):
    """(finding, why) for each upheld fix, not closed before, that `head` does not deliver."""
    before = history(record)
    documents = {f["id"] for e in rounds(record) if on_document(e) for f in e["findings"]}
    for name, ruling in record.rulings().items():
        if name not in documents and ruling["verdict"] == "upheld" and ruling.get("fix") and before.get(name) != taken(ruling) \
                and not ctx.ancestor(repo, ruling["fix"], head):
            yield name, f"{ruling['fix'][:12]} is not in {head[:12]}, the commit being closed"
    for name in undone(ctx, record, repo, head):
        yield name, "its fix is undone: the content is the one it was found in"


def receive(ctx, record, path, rules):
    """Judge a findings file against the commit it speaks of and log it as a round; returns what to tell, or ''."""
    fix = ctx.command("done review --findings FILE")
    target = (ctx.cwd / path).resolve()
    if not rules.check("findings-file", target.is_file() and "|" not in str(target),
                       f"{records.tilde(target)} is not a findings file ({form(ctx, record)})", fix):
        return ""
    said = parse(target.read_text(encoding="utf-8"))
    reviewed, reviewer, found = said["reviewed"], said["reviewer"], said["findings"]
    lacks = fault(said)
    rules.check("findings-format", not lacks, f"{lacks}; the findings file needs {form(ctx, record)}", fix)
    pinned, line = spec.decided(record, "spec"), spec_owed(ctx, record)
    if rules.check("findings-spec", no_spec(said["spec"]) is None or not (pinned or line),
                   f"the record {'pins a spec' if pinned else 'holds a request'}, so '## Spec' is owed; write "
                   f"'{line or 'Spec: ' + pinned}'", fix) and line:
        lost = flow_request.unnamed(record, [said["spec"]])
        if lost and looked(record):
            lost = flow_request.unnamed(record, [said["spec"], *earlier_specs(ctx, record, reviewed)])
        rules.check("findings-request", not lost, f"the review does not say it read {lost} of the human's request; read "
                    f"it, then write '{line}'", fix)
    rules.check("findings-reviewer", records.filled(reviewer), "the findings file needs a 'Reviewer:' line", fix)
    rules.check("findings-team", path_is_solo(record) or not is_self(record, reviewer),
                "in a team the reviewer is not the Executor", fix)
    if record.work():
        repo = flow_place.place(ctx, record)
        head = ctx.head(repo)
        commit = ctx.commit(repo, reviewed)
        seen = flow_place.content(ctx, record, repo, commit)
        current = seen == flow_place.content(ctx, record, repo, head)
        moved_on = "" if current else f"the file reviewed {(commit or '')[:12]}; the tree moved on to {head[:12]}"
        # A fix made before the file was handed over is no reason to lose the finding: the close asks for a look at it.
        rules.check("findings-commit", current or commit and ctx.ancestor(repo, commit, head),
                    f"the file says it reviewed {reviewed[:12] or 'no commit'}, and the tree is at {(head or '')[:12]}",
                    f"stand on it: git -C {shlex.quote(str(repo))} switch --detach {commit[:12]}, then "
                    f"{ctx.command('findings FILE')}, then come back: git -C {shlex.quote(str(repo))} switch -"
                    if commit else fix)
        missing_work(ctx, record, repo, head, rules)
        loose, _ = flow_place.loose(ctx, record, repo)
        rules.check("findings-clean", not loose,
                    f"the findings did not see the uncommitted work in {', '.join(loose[:3])}",
                    f"commit what this task changed, review it, then {fix}{flow_place.THEIRS}")
    else:
        commit, moved_on = flow_document.seen_by(record, reviewed, rules, fix)
        seen = commit
    earlier = {f["id"] for e in rounds(record) for f in e["findings"]}
    ids = [f["id"] for f in found]
    rules.check("findings-id", len(set(ids)) == len(ids) and not earlier & set(ids),
                "each finding needs an id no other round used", fix)
    import flow_screen  # it imports this module
    judged = flow_screen.found(ctx, record, said["judge"], target, rules, fix)
    opened = since(record)
    rules.check("findings-fresh", opened is not None and target.stat().st_mtime > opened.timestamp() - 1,
                "the findings file is older than the review step", "review again, then " + fix)
    if rules.lines:
        return ""
    # Flow pins its own copy: the next round may reuse the name, and a worktree may go.
    kept, n = record.path.parent / "review-1.md", 1
    while kept.exists() and kept.read_bytes() != target.read_bytes():
        n += 1
        kept = record.path.parent / f"review-{n}.md"
    kept.touch(0o600)
    kept.chmod(0o600)
    kept.write_bytes(target.read_bytes())
    named = {os.path.realpath(ctx.cwd / os.path.expanduser(part)) for part in (said["spec"], *said["spec"].split(", "))}
    beside = pinned if pinned and os.path.realpath(pinned) not in named else ""
    import flow_proof
    for verdict, pictures in judged:
        if pictures:
            verdict["pictures"] = [str(flow_proof.keep(record, kept, p, copy=True)) for p in pictures]
    judge = [verdict for verdict, _ in judged]
    record.log(event="findings", at=records.log_stamp(records.now()), file=str(kept), sha256=records.sha256_file(kept),
               reviewed=commit, reviewer=reviewer, spec=said["spec"], findings=found, scopes=said["scopes"], content=seen,
               folder=list(record.path.parent.parts),
               **({"pinned": beside} if beside else {}), **({"judge": judge} if judge else {}))
    return f"Received: {moved_on}." if moved_on else ""


def earlier_specs(ctx, record, reviewed):
    """What the rounds before one of `reviewed` were held to, where their own commit holds all the work it holds."""
    if not record.work():
        return [e.get("spec", "") for e in looked(record)]
    repo = flow_place.place(ctx, record)
    return flow_request.told(ctx, record, repo, ctx.commit(repo, reviewed) or ctx.head(repo), looked(record))


def keep(ctx, record, path, rules):
    """Receive a findings file and write the record, so no later refusal or file can lose what it holds."""
    moved_on = receive(ctx, record, path, rules)
    rules.stop()
    errors = record.gate()
    if errors:
        raise records.Refused(record.refusals(errors))
    record.write()
    if moved_on:
        print(moved_on)


def take(ctx, record, args, rules):
    """`done --findings FILE` receives as `findings FILE` does, before anything can refuse the close. The file
    received last, given again with the command flow printed, is the same round. Returns whether it wrote."""
    if args.findings is None:
        return False
    target, seen = (ctx.cwd / args.findings).resolve(), looked(record)
    if seen and target.is_file() and records.sha256_file(target) == seen[-1]["sha256"]:
        return False
    keep(ctx, record, args.findings, rules)
    return True


def path_is_solo(record):
    return record.path.name != "state.md"


def fixes(record):
    return {r["fix"] for r in record.rulings().values() if r["verdict"] == "upheld" and r.get("fix")}


def unreviewed(ctx, record, repo, head):
    """The commits after the last reviewed one that no upheld ruling names as its fix."""
    last = rounds(record)[-1]["reviewed"]
    if not ctx.holds(repo, last):
        return [head]
    listed = ctx.tool.git(repo, "rev-list", f"{last}..{head}").decode().split()
    return [c for c in listed if c not in fixes(record)]


def history(record):
    """{finding id: ruling line} as an earlier close of the review took them."""
    return {name: taken for entry in closes(record) for name, taken in entry.get("rulings", {}).items()}


def taken(ruling):
    return [ruling["verdict"], ruling.get("fix")]


def fix_word(ctx, record):
    """What `--fix` takes: a commit, or the reviewed document itself."""
    return "COMMIT" if record.work() else flow_document.typed(ctx, record)


def fits(record, seen):
    """Whether a round looked at what this route delivers: code, or a document."""
    return on_document(seen) == (not record.work())


def owes_fix(record, ruling, seen):
    """An upheld finding is fixed; a review route only reports it, unless the agent names a fix, and so does a route
    that delivers a document with what an earlier one found in code, or the reverse."""
    return ruling["verdict"] == "upheld" and not ruling.get("fix") and record.route() != "review" and fits(record, seen)


def judge_rulings(ctx, record, rules):
    """Every finding is ruled and every upheld one names a fix; needs no Git."""
    if not rules.check("review-findings", bool(rounds(record)), f"review needs findings first ({form(ctx, record)})",
                       ctx.command("done review --findings FILE")):
        return
    rulings = record.rulings()
    for seen, found in ((e, f) for e in rounds(record) for f in e["findings"]):
        ruling = rulings.get(found["id"])
        if rules.check("review-ruled", ruling is not None, f"{found['id']} has no ruling",
                       ctx.command(f"rule {found['id']} VERDICT \"WHY\"")):
            rules.check("review-fix", not owes_fix(record, ruling, seen), f"{found['id']} is upheld with no fix commit",
                        ctx.command(f"rule {found['id']} upheld \"WHY\" --fix {fix_word(ctx, record)}"))


def reopened_look(ctx, record, rules):
    return rules.check("review-looked", bool(looked(record)), "every look at this is from before the review "
                       "began again, so it is history", ctx.command("findings FILE"))


def judge(ctx, record, repo, head, no_rereview, rules):
    """What `done review` holds the content to."""
    judge_rulings(ctx, record, rules)
    if rules.lines or not reopened_look(ctx, record, rules):
        return
    for name, why in dropped(ctx, record, repo, head):
        rules.check("review-fix-held", False, f"{name}: {why}",
                    ctx.command(f"rule {name} upheld \"WHY\" --fix COMMIT"))
    if rules.lines:
        return
    missing_work(ctx, record, repo, head, rules)
    if rules.lines:
        return
    last = rounds(record)[-1]
    if found_content(ctx, record, repo, last) == flow_place.content(ctx, record, repo, head):
        return
    last = last["reviewed"]
    if no_rereview:
        rules.check("review-solo", path_is_solo(record), "only a solo record may skip the re-review",
                    ctx.command("findings FILE"))
        loose = unreviewed(ctx, record, repo, head)
        rules.check("review-unnamed", not loose,
                    f"commit {loose[0][:12] if loose else ''} is no ruled fix, so nobody reviewed it",
                    ctx.command("findings FILE"))
    else:
        rules.check("review-current", False, f"commits after {last[:12]} are ones nobody reviewed",
                    ctx.command("findings FILE") + " (a findings file on the fix diff)")


def hint(ctx, record):
    return f"a findings file: {form(ctx, record)}", "--findings FILE"


def finding_commands(ctx, record, seen):
    """What the first unfinished ruling of `seen` owes, or None."""
    rulings = record.rulings()
    for look, found in ((e, f) for e in seen for f in e["findings"]):
        ruling = rulings.get(found["id"])
        if ruling is None:
            return (f"a verdict ({', '.join(VERDICTS)}) and your reason for {found['id']}: {found['trigger']}",
                    ["Next: " + ctx.command(f"rule {found['id']} VERDICT \"WHY\"")])
        if owes_fix(record, ruling, look):
            return (f"the {'commit' if record.work() else 'document'} that fixes {found['id']}: {found['consequence']}",
                    ["Next: " + ctx.command(f"rule {found['id']} upheld \"WHY\" --fix {fix_word(ctx, record)}")])
    return None


def since_when(record):
    return f"after {record.work_step()}'s check" if record.evidence().get(record.work_step()) else "since this review began"


def commands(ctx, record):
    """What the review owes now and the commands that move it."""
    if not record.work():
        return flow_document.commands(ctx, record)
    import flow_screen  # it imports this module
    screen = flow_screen.owed(record)
    owed = (f"a findings file: {form(ctx, record)}.{screen} {ALONE} Findings are ruled one by one; upheld ones are fixed, then "
            "looked at again")
    if record.route() == "review":
        owed = owed.replace("are fixed, then looked at again", "are reported, or fixed with --fix and looked at again")
    seen = rounds(record)
    absent = work_absent(ctx, record)
    if absent:
        return absent
    repo = flow_place.place(ctx, record)
    head = ctx.head(repo)
    loose, _ = flow_place.loose(ctx, record, repo)
    if loose:
        return f"commit or ignore first what this task changed: nobody can review the uncommitted {', '.join(loose[:5])}", \
            ["Next: " + ctx.command()]
    now = flow_place.content(ctx, record, repo, head)
    files, lacking = implement.next_runs(ctx, record, {
        "after": lambda loaded, rules, found: check_run(ctx, record, loaded[0], repo, head, rules, "")})
    check = f" --check {files['after']}"
    if now == record.work()["content"]:
        check = lacking = ""
    if not looked(record):
        if flow_request.files(record):
            owed += ". An ask of the request that is missing or changed is a Spec finding, in the human's words"
        if record.route() == "debug" and path_is_solo(record):
            owed += SAME_CAUSE
        if check:
            owed += f". The code changed {since_when(record)}, so the review closes on a check of it too"
        return owed, [*implement.in_turn(lacking, ctx.command("done review --findings FILE" + check)),
                      "or, to rule findings: " + ctx.command("findings FILE")]
    unruled = finding_commands(ctx, record, seen)
    if unruled:
        return unruled
    for found, why in dropped(ctx, record, repo, head):
        return (f"the commit that fixes {found}; {why}",
                ["Next: " + ctx.command(f"rule {found} upheld \"WHY\" --fix COMMIT")])
    if found_content(ctx, record, repo, seen[-1]) == now:
        return (f"the check at {head[:12]}" if check else "nothing more: close the review") + (screen and "." + screen), \
            implement.in_turn(lacking, ctx.command("done review" + check))
    owed = (f"a look at the fixes (a findings file on the diff since {seen[-1]['reviewed'][:12]}) and the check at "
            "the new commit")
    if path_is_solo(record):
        owed += SAME_CAUSE.replace("file where", "file or the --no-rereview reason where")
    lines = ["Next: " + ctx.command("findings FILE")]
    if path_is_solo(record):
        lines += implement.in_turn(lacking, ctx.command('done review --no-rereview "WHY"' + check),
                                   "or, without a second look: ")
    return owed, lines


def check_run(ctx, record, target, repo, head, rules, fix):
    """A passing run of the repository's check on the final content."""
    loaded = implement.load(ctx, target, "check", rules, fix)
    if loaded is None:
        return None
    path, run = loaded
    ran = flow_place.content(ctx, record, repo, run["before"]["head"])
    rules.check("review-check-here", ran is not None, f"--check ran in another repository ({run['repo']})", fix)
    opened = since(record)
    rules.check("review-check-fresh", opened is not None and records.log_time(run["startedAt"]) > opened,
                "--check ran before the review step opened", fix)
    rules.check("review-check-passes", run["outcome"] == "passed", f"--check {run['outcome']}; it must pass", fix)
    rules.check("review-check-head", run["before"]["head"] == run["after"]["head"]
                and ran in (None, flow_place.content(ctx, record, repo, head)),
                "--check ran on another commit than the one the review closes on", fix)
    return path


def unfinished(ctx, record):
    """After review: the look the delivered content still owes, as (owed, commands), or None when it owes none."""
    if record.work():
        absent = work_absent(ctx, record)
        if absent:
            return absent
    found = stale(ctx, record)
    if found is None:
        return None
    kind, what = found
    if kind == "loose":
        return f"commit or ignore first what this task changed: nobody looked at the uncommitted {what}", \
            ["Next: " + ctx.command()]
    return f"a finished review: nobody looked at {what}", ["Next: " + ctx.command("findings FILE")]


def hold(ctx, record, rules):
    """After review, no step closes on content nobody looked at."""
    if record.work():
        repo = flow_place.place(ctx, record)
        missing_work(ctx, record, repo, ctx.head(repo), rules)
        rules.stop()
    found = stale(ctx, record)
    if found:
        not_finished(ctx, record, found, rules)
    rules.stop()


def undo(ctx, record, entry):
    record.unset("Snapshot")


def collect(ctx, record, args, rules):
    if not record.work():
        return flow_document.collect(ctx, record, args, rules)
    repo = flow_place.place(ctx, record)
    head = ctx.head(repo)
    why = args.no_rereview
    rules.check("review-why", why is None or records.filled(why), "--no-rereview needs your reason",
                ctx.command("done review --no-rereview \"WHY\" --check FILE"))
    rules.stop()
    judge(ctx, record, repo, head, why, rules)
    rules.stop()
    loose, _ = flow_place.loose(ctx, record, repo)
    rules.check("review-clean", not loose, f"uncommitted work was not reviewed: {', '.join(loose[:3])}",
                f"commit what this task changed, then {ctx.command('findings FILE')}{flow_place.THEIRS}")
    now = flow_place.content(ctx, record, repo, head)
    need = now != record.work()["content"]
    again = implement.run_hint(ctx, record, implement.unused(record, "after"))
    rules.check("review-check", bool(args.check) or not need,
                f"the code changed {since_when(record)}, so review needs --check at this commit",
                again + ", then " + ctx.command("done review --findings FILE --check FILE" if args.findings
                                               else "done review --check FILE"))
    rules.stop()
    files, runs, checked, quotes = [[e["file"], e["sha256"]] for e in rounds(record)], [], head, []
    if args.check:
        target = (ctx.cwd / args.check).resolve()
        rules.check("review-check-used",
                    not target.is_file() or records.sha256_file(target) not in record.used_runs(),
                    "--check already served another step", again)
        rules.stop()
        path = check_run(ctx, record, args.check, repo, head, rules, again)
        rules.stop()
        digest = records.sha256_file(path)
        files.append([str(path), digest])
        runs = [digest]
        # The caller may stand in another checkout: the same content under another commit.
        run = ctx.vc.complete_run_record(path)
        checked, quotes = run["before"]["head"], implement.quotes(ctx, {"check": (path, run)})
    import flow_screen  # it imports this module
    pin(ctx, record, repo, head)
    last = rounds(record)[-1]
    skipped, unseen = None, []
    if found_content(ctx, record, repo, last) != now:
        skipped = why
        unseen = flow_place.differing(ctx, record, repo, last["reviewed"], head) if ctx.holds(repo, last["reviewed"]) \
            else ["the reviewed commit is gone"]
    return {"kind": NAME, "content": now, "files": files, "runs": runs, "head": head, "checked": checked,
            "base": record.value("Start"), "named": record.work().get("named", ""),
            "skipped": skipped, "unseen": unseen, "quotes": quotes,
            "rulings": {name: taken(r) for name, r in record.rulings().items()}, "repo": str(repo),
            "check": str(files[-1][0]) if runs else "", "covers": f"commit {head}",
            "tell": flow_screen.reminder(ctx, record)}


def pin(ctx, record, repo, head):
    """The `Snapshot:` of a flow record is the reviewed content itself, which outlives its worktree; while the
    record is open the retro evidence holds the delivered content to it."""
    target = record.path.parent / "reviewed.json"
    target.write_text(json.dumps({"commit": head, "tree": ctx.tree(repo, head),
                                  "start": record.value("Start")}, indent=2) + "\n", encoding="utf-8")
    record.set("Snapshot", f"sha256:{records.sha256_file(target)} | {target}")


def verify(ctx, record, entry, rules):
    fix = "restore the findings and run records, or " + ctx.command()
    for seen in rounds(record):
        try:
            # A round without a spec was received when a heading said nothing.
            said = parse(Path(seen["file"]).read_text(encoding="utf-8"), AXES if "spec" in seen else ())
        except (OSError, UnicodeError):
            continue
        logged = {"spec": "", "scopes": {"": seen["scope"]} if seen.get("scope") else {}, **seen}
        # A close and a renamed project change the paths in the log, never those in the findings file.
        here = record.path.parent
        there = Path(*seen["folder"]) if "folder" in seen else here
        keys = ("findings", "reviewer", "spec", "scopes")
        same = records.placeless({k: said[k] for k in keys}, record.path, there) == \
            records.placeless({k: logged[k] for k in keys}, record.path, here)
        rules.check("review-log", same
                    and seen["reviewed"].startswith(said["reviewed"].replace("sha256:", "", 1).lower()),
                    "the log does not say what the findings file says", fix)
    if not rules.check("review-shape", entry["files"][:len(rounds(record))]
                       == [[e["file"], e["sha256"]] for e in rounds(record)],
                       "the review evidence lacks its findings files", fix):
        return
    judge_rulings(ctx, record, rules)
    now = {name: taken(r) for name, r in record.rulings().items()}
    rules.check("review-ruling-log", now == entry.get("rulings"), "the rulings are not the ones review closed on", fix)
    if entry["runs"]:
        loaded = implement.load(ctx, entry["check"], "check", rules, fix)
        if loaded:
            run = loaded[1]
            rules.check("review-check-passes", run["outcome"] == "passed"
                        and run["before"]["head"] == entry.get("checked", entry["head"]),
                        "the review's check is not a passing run of the reviewed commit", fix)
