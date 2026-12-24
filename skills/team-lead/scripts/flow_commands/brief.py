"""`brief`: write a worker's brief from the record; refuse to write one the brief check would refuse."""
from __future__ import annotations

import re
import shlex
from pathlib import Path

import flow_briefs as briefs
import flow_place
import flow_proof
import flow_record as records
import flow_tickets
from flow_commands import show
from flow_kinds import spec

NAME = "brief"
ORDER = 5
HELP = "write a worker's brief with its receipt"


def add_arguments(parser):
    parser.add_argument("number", metavar="ID", help="task number, or <task>.<n> for a correction")
    parser.add_argument("--role", required=True, help=", ".join(briefs.ROLES))
    parser.add_argument("--goal", required=True, help="what done looks like")
    parser.add_argument("--done", action="append", required=True, help="one 'CLAIM: CHECK' (repeat)")
    parser.add_argument("--stop", required=True, help="when the worker stops and reports")
    parser.add_argument("--why", help="what the user gains; default: the record's goal")
    parser.add_argument("--least-sure", action="append", default=[], help="the decision most likely wrong (repeat)")
    parser.add_argument("--how", action="append", default=[],
                        help="workspace, seam, files to read, machine limits (repeat)")
    parser.add_argument("--owner", help="who does it; default: ROLE-ID")
    parser.add_argument("--latitude", help=f"{', '.join(briefs.LATITUDES)}; default: the role's")
    parser.add_argument("--granted", metavar="WHAT", action="append", default=[],
                        help="what the human allowed this worker, with --quote and --source (repeat the three)")
    parser.add_argument("--quote", metavar="WORDS", action="append", default=[], help="the human's words for --granted")
    parser.add_argument("--source", metavar="FILE", action="append", default=[], help="the file that holds those words")
    parser.add_argument("--ring", metavar="CHANNEL",
                        help="where the worker rings you: herdr:PANE, or in Herdr Desktop hc:ADDRESS")
    parser.add_argument("--start", help="the commit the worker starts at; default: the record's")
    parser.add_argument("--plan", help="griller: the plan to grill")
    parser.add_argument("--ticket", help="implementer, in a build of several tickets: the ticket's name or file")
    parser.add_argument("--seams", help="implementer: the seams settled for its tests; default: what the plan says")
    parser.add_argument("--end", help="reviewer: the last commit to review; default: HEAD")
    parser.add_argument("--of", help="reviewer: the ID of the worker's brief whose return is under review")


def brief_path(record, number):
    return record.path.parent / "tasks" / f"{number}.md"


def absolute_grilling(record, value):
    """Grilling forms that name a file name it by its full path."""
    pinned = re.fullmatch(r"((?:accepted|self-settled):\s*sha256:[0-9a-f]{64}\s*\|\s*)(.+)", value, re.I)
    if not pinned:
        return value
    return pinned.group(1) + str(record.ctx.vc.workflow_path(pinned.group(2).strip(), record.path).resolve())


def commit(ctx, name):
    """The full commit `name` stands for, or None."""
    try:
        return ctx.tool.git(ctx.cwd, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}").decode().strip()
    except (OSError, ValueError):
        return None


def free_id(record, number):
    base = number.partition(".")[0]
    n = 2
    while brief_path(record, f"{base}.{n}").exists():
        n += 1
    return f"{base}.{n}"


def workflow_lines(ctx, record, role, owner, goal, start):
    grilling = record.value("Grilling")
    spec = briefs.ROLES[role]
    if role == "griller":
        grilling = f"interview: {goal}"
    elif role != "implementer" and not grilling.lower().startswith("accepted:"):
        grilling = ""
    lines = [("Methodology", "matt"), ("Executor", owner), ("State", str(record.path)), ("Route", spec["route"]),
             ("Phase", spec["phase"]), ("Next gate", spec["gate"]), ("Start", start or record.value("Start")),
             ("DDD", record.value("DDD")), ("UX", record.value("UX")),
             ("Grilling", absolute_grilling(record, grilling)), ("Route decision", record.value("Route decision"))]
    return [(key, value) for key, value in lines if value]


def procedures(ctx, record, role):
    names = list(briefs.ROLES[role]["skills"])
    if role == "implementer":
        if flow_tickets.builder(record) == "implement-spec":
            names.remove("code-review")
    if record.value("DDD").lower().startswith("applies:"):
        phase = briefs.ROLES[role]["phase"]
        names += ["ddd", *filter(None, [ctx.vc.DDD_PHASE_SKILL.get(phase)])]
    paths = [str(ctx.skill_path(name)) for name in names]
    if record.value("UX").lower().startswith("applies:"):
        paths.append(str(Path.home() / ".agents/skills/team-lead/references/ux-acceptance.md"))
    return paths


def ticket_of(ctx, record, args, rules, fix):
    """The ticket this brief builds, or None; a correction inherits it from the brief it corrects."""
    known = flow_tickets.tickets(record)
    asked = args.ticket
    if asked is None and args.role == "implementer":
        base = args.number.partition(".")[0]
        asked = next((name for name in known for e in flow_tickets.briefs(record, name)
                      if e["id"].partition(".")[0] == base and args.number != base), None)
        if asked is None or record.current()[0] != "implement":
            return None
    if asked is None:
        return None
    rules.check("brief-ticket-role", args.role == "implementer", "only an implementer brief builds a ticket", fix)
    step = record.current()[0]
    rules.check("brief-ticket-step", step == "implement", f"the current step is {step}; tickets are built at implement",
                ctx.command())
    rules.stop()
    path = str((ctx.cwd / asked).resolve())
    name = asked if asked in known else next((n for n, t in known.items() if t["path"] == path), None)
    rules.check("brief-ticket", name, f"no ticket '{asked}'" + (f" (there are {', '.join(known)})" if known else ""),
                ctx.command())
    rules.stop()
    return known[name]


SEAMS = re.compile(r"(?mi)^\s*(?:[-*]\s+)?(?:\*\*)?Seams?(?: under test)?:(?:\*\*)?[ \t]*(\S.*?)[ \t]*$")


def seams_heading(text):
    """The heading 'Seams' of `text` when something stands under it, or None."""
    rows = text.splitlines()
    for i, row in enumerate(rows):
        found = re.match(r"#{2,6}\s+(Seams?(?: under test)?):?\s*$", row, re.I)
        below = next((r for r in rows[i + 1:] if r.strip()), "#")
        if found and not re.match(r"#{1,6}\s|#$", below):
            return found.group(1)
    return None


def seams_line(ctx, record, said):
    """Which seams are settled for the tests: tdd writes no test at a seam nobody confirmed."""
    evidence = record.evidence()
    paths = [Path(evidence[step]["files"][0][0]) for step in ("grilling", "to-spec") if evidence.get(step, {}).get("files")]
    texts = {path: ctx.vc.workflow_text(ctx.vc.regular_text(path)) for path in paths}
    found = said or next((m.group(1) for m in map(SEAMS.search, texts.values()) if m), None)
    if not found:
        found = next((f"those under '{heading}' in {path}" for path, text in texts.items()
                      for heading in [seams_heading(text)] if heading), None)
    if not found:
        found = next((f"those in the Testing Decisions of {path}" for path, text in texts.items()
                      if (ctx.vc.find_section(ctx.vc.sections(text, 2), "Testing Decisions") or "").strip()), None)
    if found:
        return f"Seams: {found.strip().rstrip('.')}. The lead confirms any other seam before a test is written at it."
    return ("Seams: none settled in the plan. Write down the seams you will test at, ask the lead to confirm them, and "
            "wait for that answer before the first test.")


def blocked_how(ctx, record, ticket):
    """The ticket's own `Blocked by` line, and how those tickets stood when the brief was written."""
    line = flow_tickets.blocked_line(ctx, ticket["path"])
    if not line:
        return []
    found, whole = flow_tickets.blockers(ctx, record, ticket["ticket"], flow_tickets.unmerged(ctx, record))
    said = [f"{name} was {how}" for name, how, _ in found if how.startswith("dropped")]
    left = [name for name, how, holds in found if holds and how.startswith("not ")]
    unsure = [name for name, how, holds in found if holds and name not in left]
    if left:
        said.append(" and ".join(f"{name} was {how}" for name, how, _ in found if name in left)
                    + f", so {'its' if len(left) == 1 else 'their'} work is not in your start")
    if unsure:
        said.append(f"flow could not tell whether the work of {' and '.join(unsure)} was in the branch")
    if found and not said:
        said.append(f"{'its' if len(found) == 1 else 'their'} work was in the branch")
    return [f"Blocked by: {line.rstrip('.')}." + (f" When this brief was written, {'; '.join(said)}." if said else "")
            + ("" if whole else " flow could not read all of that line: check it before you start.")]


def corrects_how(record, earlier, holds, others):
    """What a correction corrects, whether it starts with that work in it, and the other returns before it."""
    if not earlier:
        return []
    said = f"This corrects return {earlier['id']} ({brief_path(record, earlier['id'])}), "
    if not earlier.get("commit"):
        said += ("which was never accepted. Its work is not in your start: read that return, and begin from the "
                 "commit it names if it names one.")
    else:
        said += f"accepted at {earlier['commit']}, which is " + (
            "in the branch and in your start." if holds else
            "not in the branch. You start from it: keep that work under yours.")
    taken = {e["id"] for e in record.logged("accept")}
    for other in others:
        path = brief_path(record, other)
        said += (f" Return {other} ({path}) was accepted before it." if other in taken else
                 f" Return {other} ({path}) was never accepted: read it too." if flow_tickets.written(record, other) else
                 f" No return of {other} ({path}) was written.")
    return [said]


def ticket_how(ctx, record, number, ticket, start, holds):
    """What only a ticket's worker needs: the ticket, how it is proven and, by builder, its review or its merge."""
    folder = brief_path(record, number).with_suffix("")
    run = ctx.validator_command(f"run --out {shlex.quote(str(record.runs(number) / 'NAME.json'))} -- COMMAND")
    branch = flow_place.branch(ctx, ctx.worktree())
    where = f" (published at {ticket['published']})" if ticket.get("published") else ""
    how = [f"Your ticket: {ticket['path']}{where}. Read it and the spec, {spec.decided(record, 'spec')}, first: its criteria "
           "are part of what done means.",
           f"Work in your own worktree on your own branch, from {start}" + (f" ({branch})" if branch and holds else "") + ". A new "
           "worktree that stands elsewhere and holds no work of yours may be reset to it.",
           f"Record three runs with `{run}`, a new NAME each: the ticket's test failing before the change, the same "
           "command passing after it, and the repository's own check at your final commit with nothing left uncommitted. "
           "Name them on the Red run, Green run and Check run lines. When the ticket changes no behaviour, replace the "
           "first two lines with `- No behaviour: WHY`."]
    how[1:1] = blocked_how(ctx, record, ticket)
    if flow_tickets.builder(record) == "implement":
        how.append(f"Run code-review's two fresh sub-agents on your commits and write what they found to {folder}/"
                   f"findings.md: {flow_proof.FORM}. Under them add your ruling on each finding: `Ruling: F1 | upheld | WHY "
                   "| COMMIT` with the commit that fixes it, `Ruling: F2 | rejected | WHY` or `Ruling: F3 | later | WHY`. "
                   "Make the Check run after the last fix. If you cannot start sub-agents, say so on the Findings line; "
                   "the lead then sends a reviewer.")
    else:
        how.append("Before the Check run, merge the integration branch" + (f" ({branch})" if branch else "")
                   + " into yours. The last step of `implement`, its code review, is done once for the whole spec, not "
                   "by you.")
    return how


GRANT = '--granted "WHAT" --quote "WORDS" --source FILE'


def reserved_more(ctx, record, rules):
    """The record's own reservations as they stand: every section headed Reserved, its comments left out."""
    rows, unclosed, opened = ctx.vc.scan_markdown(record.text)
    more, depth, hidden = [], 0, False
    for number, row in enumerate(rows):
        named = re.match(r"(#+)\s+(.*?)\s*$", row.line if row.fenced else row.shown)
        headed = named and re.match(r"reserved\b", named.group(2), re.I)
        hidden = hidden or unclosed and number >= opened and (depth or headed or re.match(r"#+\s+reserved\b", row.line, re.I))
        if named and not row.fenced:
            if headed:
                depth = min(depth or 9, len(named.group(1)))
                more += [named.group(2).rstrip(":") + ":"] * (named.group(2).lower() != "reserved")
                continue
            depth = 0 if len(named.group(1)) <= depth else depth
        if depth and (row.fenced or row.shown.strip() or not row.line.strip()):
            more.append(row.line if row.fenced else row.shown.rstrip())
    rules.check("brief-reserved", not hidden, f"a {unclosed} that never closes hides what the human reserves",
                f"close it in {records.tilde(record.path)}, then the same command")
    said = next((line for line in more if re.search(r"\bgrant", line, re.I)), "")
    rules.check("brief-reserved-grant", not said, f"'{show.clip(said.strip(), 80)}' under ## Reserved speaks of a grant, "
                "which goes with the one brief that uses it", f"take the line out, and for that brief add {GRANT}; if "
                "it reserves something, say it without that word")
    own = "\n".join(more).strip()
    return own and "The human also reserves, on the same terms:\n" + own


def granted(ctx, record, args, rules):
    """The human's grants for this brief alone, each in words that its file holds."""
    lines = []
    whole = len(args.granted) == len(args.quote) == len(args.source)
    rules.check("brief-grant", whole, "each grant needs its three parts", GRANT)
    for what, words, source in zip(args.granted, args.quote, args.source) if whole else ():
        plain = words.strip(" \"'\u201c\u201d")
        target = (ctx.cwd / source).resolve()
        filled = all(ctx.vc.workflow_value(part) and "\n" not in part for part in (what, plain, source))
        if not rules.check("brief-grant", filled and re.search(r"\w\W+\w", plain)
                           and (what, plain, source) != ("WHAT", "WORDS", "FILE"),
                           "a grant needs WHAT, and the human's own words that allow it", GRANT):
            continue
        try:
            held = target != record.path.resolve() and ctx.vc.quote_in(plain, ctx.vc.regular_text(target))
        except (OSError, UnicodeError, ValueError):
            held = False
        rules.check("brief-grant", held, f"{records.tilde(target)}, which may not be the record, is no file with the words "
                    f"'{show.clip(plain, 60)}'", GRANT)
        lines.append(f'- {what.strip()}: "{plain}" ({target})')
    return "\n".join(["For this brief the human granted:", *lines, "The quoted words are the limit, whatever stands before "
                      "them."]) if lines else ""


def run(ctx, args):
    record = ctx.open_record()
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    rules = records.Rules()
    fix = ctx.command('brief ID --role ROLE --goal GOAL --done "CLAIM: CHECK" --stop RULE')
    rules.check("brief-id", re.fullmatch(r"[0-9]+(\.[0-9]+)?", args.number),
                "a brief's ID is a task number such as 7, or 7.2 for its correction", fix)
    rules.check("brief-role", args.role in briefs.ROLES, f"--role is one of {', '.join(briefs.ROLES)}", fix)
    rules.check("brief-latitude", args.latitude in (None, *briefs.LATITUDES),
                f"--latitude is one of {', '.join(briefs.LATITUDES)}", fix)
    channel = re.fullmatch(r"(herdr|hc):([A-Za-z0-9][\w.:/@-]*)", args.ring or "")
    rules.check("brief-ring", args.ring is None or channel, "--ring needs the channel and one plain name, because the "
                "worker types it into a shell", "--ring herdr:PANE for a pane of herdr's TUI, --ring hc:ADDRESS for a "
                "terminal of Herdr Desktop")
    claims = [tuple(p.strip() for p in c.partition(":")) for c in args.done]
    rules.check("brief-done", all(sep and "\n" not in name + check and ctx.vc.workflow_value(name)
                                  and ctx.vc.workflow_value(check) for name, sep, check in claims)
                and len({c[0] for c in claims}) == len(claims),
                "--done needs 'CLAIM: CHECK', each part filled and each claim once", fix)
    for flag in ("goal", "stop", "owner", "why", "start", "seams"):
        value = getattr(args, flag)
        rules.check("brief-line", value is None or (value.strip() and "\n" not in value),
                    f"--{flag} needs one non-empty line", fix)
    said = [args.goal.strip(), args.stop.strip(), *(part for claim in claims for part in (claim[0], claim[2]))]
    rules.check("placeholder", not {"GOAL", "RULE", "CLAIM", "CHECK"} & set(said),
                "GOAL, CLAIM, CHECK and RULE stand for your own words", fix)
    plan = (ctx.cwd / args.plan).resolve() if args.plan else None
    rules.check("brief-plan", (plan is not None and plan.is_file()) if args.role == "griller" else plan is None,
                "a griller brief needs --plan FILE, the plan to grill, and no other role takes it", fix)
    if args.role == "griller" and plan is not None and plan.is_file():
        design, unclosed = ctx.vc.design_parts(ctx.vc.regular_text(plan))
        rules.check("brief-design", design and not unclosed,
                    "the plan has no readable '## Design decisions' section, so nothing can bind the grilling to it",
                    f"add the section to {records.tilde(plan)}, then {ctx.prog} {shlex.join(args.argv)}")
    rules.check("brief-review", args.role == "reviewer" or (args.end is None and args.of is None),
                "--end and --of are the reviewer's", fix)
    rules.check("brief-seams", args.role == "implementer" or args.seams is None, "--seams is the implementer's", fix)
    rules.check("brief-of", args.of is None or brief_path(record, args.of).is_file(),
                f"flow wrote no brief {args.of}", fix)
    reserved = "\n\n".join(filter(None, [reserved_more(ctx, record, rules), granted(ctx, record, args, rules)]))
    ticket = ticket_of(ctx, record, args, rules, fix)
    start = end = None
    if args.start:
        start = commit(ctx, args.start)
        rules.check("brief-start", start, f"--start {args.start} is no commit here", fix)
    elif ticket:
        earlier, holds, others = flow_tickets.corrected(ctx, record, args.number, ticket["ticket"])
        start = ctx.head() if holds or not earlier.get("commit") else earlier["commit"]
        rules.check("brief-start", start, "a ticket's worker starts at a commit; stand in the integration checkout", fix)
    if args.role == "reviewer":
        worker = next((e for e in record.logged("brief") if e["id"] == args.of), {})
        start = start or worker.get("start") or commit(ctx, record.value("Start"))
        end = commit(ctx, args.end or "HEAD")
        rules.check("brief-range", start and end and start != end,
                    "a reviewer brief names the range to review and there is none: commit the work, or pass "
                    "--start and --end", fix)
    rules.stop()
    path = brief_path(record, args.number)
    rules.check("brief-exists", not path.exists(), f"{records.tilde(path)} exists; a brief is never overwritten",
                "give a changed task its own ID, such as " + free_id(record, args.number))
    rules.check("brief-path", not re.search(r"[`\x00-\x1f]", str(path)), "the team's folder has a backtick or a control "
                "character in its path, which no command in a brief can carry", "keep the record in another folder")
    rules.stop()

    owner = args.owner or f"{args.role}-{args.number}"
    goal = args.goal.strip()
    how = list(args.how)
    if plan:
        how.insert(0, f"The plan to grill: {plan}")
    if end:
        how.insert(0, f"Review `git diff {start}..{end}`.")
    if args.of:
        how.insert(1, f"Return under review: {brief_path(record, args.of)}")
    selected = procedures(ctx, record, args.role)
    proof = ()
    if args.role == "implementer":
        how.append(seams_line(ctx, record, args.seams))
    if ticket:
        how += corrects_how(record, earlier, holds, others) + ticket_how(
            ctx, record, args.number, ticket, start, ctx.ancestor(ctx.worktree(), start, "HEAD"))
        proof = briefs.PROOF + (briefs.REVIEWED if flow_tickets.builder(record) == "implement" else ())
    elif args.role == "implementer" and any(p.endswith("/code-review/SKILL.md") for p in selected):
        how.append("Run code-review's two fresh sub-agents on your diff, write their findings and your ruling on "
                   "each to a file beside this brief and name it under Evidence; if you cannot start sub-agents, "
                   "say so there.")
    skill = Path(ctx.vc.__file__).resolve().parent.parent
    template = skill / "roles" / args.role / "brief-template.md"
    ring = channel and briefs.ring((skill / "references" / "ring.md").read_text(encoding="utf-8"),
                                   channel.group(1) == "hc",
                                   {"lead": channel.group(2), "task": args.number, "return": str(path),
                                    "line": shlex.quote(f"DONE {args.number} {path}")})
    text = briefs.render(template.read_text(encoding="utf-8"), {
        "number": args.number, "role": args.role, "owner": owner, "path": str(path), "goal": goal,
        "title": show.clip(goal, 60), "why": args.why or f"This task serves: {record.goal()}",
        "claims": [(name, check) for name, _, check in claims], "stop": args.stop.strip(),
        "latitude": args.latitude, "least": args.least_sure, "how": how, "reserved": reserved, "ring": ring,
        "procedures": selected, "worker": args.of,
        "proof": proof,
        "self_check": ctx.validator_command(f"receipt {shlex.quote(str(path))} --matt"),
        "workflow": workflow_lines(ctx, record, args.role, owner, goal, start),
        "check": ctx.validator_command(f"brief {shlex.quote(str(path))} --matt"),
        "read": ctx.validator_command("read BODY")})

    ctx.vc.READ_NOTES.clear()
    errors = ctx.vc.validate_brief(text, str(path)) + ctx.vc.validate_workflow(text, path, "entry", require_loads=False)
    if errors:
        unread = any("implement and tdd reads" in e for e in errors)
        repair = (f"{ctx.command('load implement')}, {ctx.command('load tdd')}, then " if unread else
                  "correct the record, then ") + f"{ctx.prog} {shlex.join(args.argv)}"
        raise records.Refused([f"refused: no brief written: {e.replace(f'{path}: ', '', 1)} | fix: {repair}"
                               for e in errors])
    (path.with_suffix("") if ticket else path.parent).mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        out.write(text)
    agreed = text.split("\n" + briefs.FORM + "\n")[0]
    record.log(event="brief", id=args.number, role=args.role, owner=owner, plan=str(plan) if plan else None, of=args.of,
               agreed=[len(agreed.splitlines()), ctx.vc.lines_digest(agreed.splitlines())],
               **({"ticket": ticket["ticket"], "digest": ticket["digest"], "start": start} if ticket else {}),
               at=records.log_stamp(records.now()))
    record.write()
    if args.role == "implementer" and not ticket and flow_tickets.tickets(record):
        print("This brief names no --ticket, so accepting it closes none.")
    print(f"Wrote {path}. Hand it to the worker unchanged, then: "
          f"{ctx.command('accept ' + args.number)}")
    return 0
