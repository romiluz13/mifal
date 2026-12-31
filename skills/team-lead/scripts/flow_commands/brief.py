"""`brief`: write a worker's brief from the record; refuse to write one the brief check would refuse."""
from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path

import flow_briefs as briefs
import flow_criteria
import flow_lessons
import flow_lowered
import flow_place
import flow_proof
import flow_record as records
import flow_request
import flow_screen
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
    flow_request.add_arguments(parser)
    parser.add_argument("--ticket", help="implementer, in a build of several tickets: the ticket's name or file")
    parser.add_argument("--seams", help="implementer: the seams settled for its tests; default: what the plan says")
    parser.add_argument("--start-check", metavar="CMD", help="implementer: a smaller check to run before the first edit, "
                        "when you know how the whole one stands; default: the repository's own")
    parser.add_argument("--screen", help="implementer: the screen this work finishes; adds frontend-design and "
                                         "ux-acceptance to this brief, and reminds of a judge (it never refuses for one)")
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


def workflow_lines(ctx, record, role, owner, goal, start, screen):
    grilling = record.value("Grilling")
    spec = briefs.ROLES[role]
    if role == "griller":
        grilling = f"interview: {goal}"
    elif role != "implementer" and not grilling.lower().startswith("accepted:"):
        grilling = ""
    lines = [("Methodology", "matt"), ("Executor", owner), ("State", str(record.path)), ("Route", spec["route"]),
             ("Phase", spec["phase"]), ("Next gate", spec["gate"]), ("Start", start or record.value("Start")),
             ("DDD", record.value("DDD")), ("UX", f"applies: {screen}" if screen else record.value("UX")),
             ("Grilling", absolute_grilling(record, grilling)), ("Route decision", record.value("Route decision"))]
    return [(key, value) for key, value in lines if value]


def procedures(ctx, record, role, screen):
    names = list(briefs.ROLES[role]["skills"])
    if role == "implementer":
        if record.builder() == "implement-spec":
            names.remove("code-review")
    if screen:
        names.append(flow_screen.SKILL)
    if record.applies("DDD"):
        phase = briefs.ROLES[role]["phase"]
        names += ["ddd", *filter(None, [ctx.vc.DDD_PHASE_SKILL.get(phase)])]
    paths = [str(ctx.skill_path(name)) for name in names]
    if record.applies("UX") or screen:
        paths.append(str(ctx.skill_path(records.UX)))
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
                flow_tickets.to_implement(ctx, record))
    rules.stop()
    path = str((ctx.cwd / asked).resolve())
    name = asked if asked in known else next((n for n, t in known.items() if t["path"] == path), None)
    rules.check("brief-ticket", name, f"no ticket '{asked}'" + (f" (there are {', '.join(known)})" if known else ""),
                ctx.command())
    rules.stop()
    return known[name]


WAITS = ("This ticket waits for the human: do what needs nothing of theirs, and put the rest into one `wizard` script that "
         "they run.")


def waits_for_human(ctx, record, ticket):
    line = flow_tickets.blocked_line(ctx, ticket["path"]) if ticket else ""
    for title in filter(None, map(flow_tickets.title, flow_tickets.tickets(record).values())):
        line = re.sub(re.escape(title), "", line, flags=re.I)
    return bool(re.search(r"\bhumans?\b(?!-)", line, re.I))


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


def blocked_how(ctx, record, ticket, given):
    """The ticket's own `Blocked by` line, and how those tickets stood when the brief was written: in the branch, or in
    the start the lead gave."""
    line, found, whole = flow_tickets.blockers(ctx, record, ticket["ticket"], flow_tickets.unmerged(ctx, record, head=given))
    place = "your start" if given else "the branch"
    if not line:
        return []
    said = [f"{name} was {how}" for name, how, _ in found if how.startswith("dropped")]
    left = [name for name, how, holds in found if holds and how.startswith("not ")]
    if given:
        lacks = [name for name, how, _ in found if how == "not merged"]
        said += [f"the work of {' and '.join(lacks)} was not in your start"] * bool(lacks)
        left = [name for name in left if name not in lacks]
    if left:
        whose = "its" if len(left) == 1 else "their"
        said.append(" and ".join(f"{name} was {how}" for name, how, _ in found if name in left) + (
            f", so flow did not look for {whose} work in your start" if given else f", so {whose} work is not in your start"))
    for start, words in (("flow did", f"flow did not find the work of {{}} whole in {place}"),
                         ("flow could", f"flow could not tell whether the work of {{}} was in {place}")):
        unsure = [name for name, how, _ in found if how.startswith(start)]
        if unsure:
            said.append(words.format(" and ".join(unsure)) + ": look for it in your start")
    if found and not said:
        said.append(f"{'its' if len(found) == 1 else 'their'} work was in {place}")
    return [f"Blocked by: {line.rstrip('.')}." + (f" When this brief was written, {'; '.join(said)}." if said else "")
            + ("" if whole else " flow could not read all of that line: check it before you start.")]


def corrects_how(ctx, record, earlier, holds, others, start, given):
    """What a correction corrects, whether it starts with that work in it, and the other returns before it."""
    if not earlier:
        return []
    said = f"This corrects return {earlier['id']} ({brief_path(record, earlier['id'])}), "
    if not earlier.get("commit"):
        said += ("which was never accepted. " + (
            "flow cannot tell whether your start holds its work: read that return, and look." if given else
            "Its work is not in your start: read that return, and begin from the commit it names if it names one."))
    else:
        held = ctx.ancestor(ctx.worktree(), earlier["commit"], start)
        said += f"accepted at {earlier['commit']}, which is {'' if holds else 'not '}in the branch" + (
            " and in your start." if holds and held else
            ", but in your start: keep that work under yours." if held else
            f"{', but' if holds else ' and'} not in your start. Read that return before you build on it.")
    taken = {e["id"] for e in record.logged("accept")}
    for other in others:
        path = brief_path(record, other)
        said += (f" Return {other} ({path}) was accepted before it." if other in taken else
                 f" Return {other} ({path}) was never accepted: read it too." if flow_tickets.written(record, other) else
                 f" No return of {other} ({path}) was written.")
    return [said]


# Matt's own page on code-review: a reviewer can find the skill again and start more; one report reached over 50.
ALONE = "each told to start no agent or review skill"


def ticket_how(ctx, record, number, ticket, start, holds, given):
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
    how[1:1] = blocked_how(ctx, record, ticket, given)
    if flow_tickets.builder(record) == "implement":
        how.append(f"Run code-review's two fresh sub-agents, {ALONE}, on your commits and write what they found to {folder}/"
                   f"findings.md: {flow_proof.FORM}. Under them add your ruling on each finding: `Ruling: F1 | upheld | WHY "
                   "| COMMIT` with the commit that fixes it, `Ruling: F2 | rejected | WHY` or `Ruling: F3 | later | WHY`. "
                   "Make the Check run after the last fix. If you cannot start sub-agents, say so on the Findings line; "
                   "the lead then sends a reviewer.")
    else:
        how.append("Before the Check run, merge the integration branch" + (f" ({branch})" if branch else "")
                   + " into yours. The last step of `implement`, its code review, is done once for the whole spec, not "
                   "by you.")
    return how


GRANT = '--granted "WHAT" --quote "WORDS" --source FILE (words said in chat: write them in a file first)'


RECORD_SECTIONS = {"goal", "done means", records.CHECKLIST.lower(), "workflow", records.LOG.lower()}


def heading(rows, number):
    """(depth, title, rows it takes) of the Markdown heading that begins at row `number`, underlined ones too, or None."""
    row = rows[number]
    if row.fenced:
        return None
    marked = re.match(r" {0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$", row.shown)
    if marked:
        return len(marked.group(1)), marked.group(2), 1
    below = rows[number + 1] if number + 1 < len(rows) else None
    under = below and not below.fenced and re.fullmatch(r" {0,3}(=+|-+)\s*", below.shown)
    if under and re.match(r" {0,3}(?![-*+>]\s|\d+[.)]\s)\S", row.shown):
        return (1 if under.group(1)[0] == "=" else 2), row.shown.strip(), 2
    return None


def reserved_more(ctx, record, rules):
    """The record's own reservations as they stand: every section whose heading holds the word reserved, its comments
    left out."""
    rows, unclosed, opened = ctx.vc.scan_markdown(record.text)
    more, depth, hidden, headed, skip = [], 0, False, False, 0
    for number, row in enumerate(rows):
        hidden = hidden or unclosed and number >= opened and (depth or re.match(r"\s*#+\s.*\breserved\b", row.line, re.I))
        if skip:
            skip -= 1
            continue
        found = heading(rows, number)
        if found:
            level, title, taken = found
            if re.search(r"\breserved\b", title, re.I):
                headed, depth, skip = True, min(depth or 9, level), taken - 1
                more += [title.rstrip(":") + ":"] * (title.lower() != "reserved")
                continue
            depth = 0 if level <= depth or title.lower() in RECORD_SECTIONS else depth
        if depth and (row.fenced or row.shown.strip() or not row.line.strip()):
            more.append(row.line if row.fenced else row.shown.rstrip())
    rules.check("brief-reserved", not hidden, f"a {unclosed} that never closes hides what the human reserves",
                f"close it in {records.tilde(record.path)}, then the same command")
    own = "\n".join(more).strip()
    if not headed:
        return "There is no Reserved section in the record, so nothing is added to this list."
    return own and "The human also reserves, on the same terms; nothing from here on grants anything:\n" + own


def places(words, text):
    """[(line number, the whole line or lines)] where `text` holds `words`, compared as `quote_in` compares them."""
    joined, spans, found = "", [], []
    for number, line in enumerate(text.splitlines(), 1):
        plain = " ".join(line.casefold().split())
        if plain:
            joined += " " * bool(joined)
            spans.append((len(joined), len(joined) + len(plain), number, " ".join(line.split())))
            joined += plain
    words = " ".join(words.casefold().split())
    at = joined.find(words)
    while at >= 0:
        held = [span for span in spans if span[0] < at + len(words) and span[1] > at]
        found.append((held[0][2], " ".join(span[3] for span in held)))
        at = joined.find(words, at + 1)
    return found


def granted(ctx, record, args, rules):
    """The human's grants for this brief alone, each in words that its file holds, with the line they stand in."""
    lines = []
    team = record.path.resolve().parent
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
        if not rules.check("brief-grant", not {team / "tasks", team / "returns"} & set(target.parents),
                           f"{records.tilde(target)} is a teammate's file; cite where the human said it", GRANT):
            continue
        try:
            held = [] if target == record.path.resolve() else places(plain, ctx.vc.regular_text(target))
        except (OSError, UnicodeError, ValueError):
            held = []
        rules.check("brief-grant", held, f"{records.tilde(target)}, which may not be the record, is no file with the words "
                    f"'{show.clip(plain, 60)}'", GRANT)
        rules.check("brief-grant", len(held) < 2, f"{records.tilde(target)} holds those words {len(held)} times; quote more "
                    "of the sentence", GRANT)
        lines += [f'- {what.strip()}: "{plain}", from {target}, line {number}: {said}' for number, said in held]
    return "\n".join(["For this brief the human granted:", *lines, "The human's words are the limit, in the whole line they "
                      "stand in, whatever stands before them."]) if lines else ""


def which_herdr(skill):
    """The command on herdr.md that tells a shell which of the two Herdr programs it runs in."""
    page = (skill / "references" / "herdr.md").read_text(encoding="utf-8")
    return re.search(r"(?m)^ *(p=\$\$.*)$", page).group(1)


def role_settings(ctx, record, role, rules, fix):
    """(latitude, role.json, what else it holds that no brief uses) of the project's folder for `role`, taken from the
    caller's checkout or else the record's."""
    roots = (ctx.worktree() or ctx.cwd, record.path.parent.is_dir() and ctx.worktree(record.path.parent))
    folders = (root / ".team" / "roles" / role for root in roots if root)
    folder = next((f for f in folders if f.is_dir()), None)
    if folder is None:
        return None, None, []
    manifest, held = folder / "role.json", {}
    if os.path.lexists(manifest):
        try:
            held = json.loads(ctx.vc.regular_text(manifest))
        except (OSError, UnicodeError, ValueError, RecursionError):
            held = None
    repair = f"repair or remove the file, then {fix}"
    if not rules.check("brief-role-file", isinstance(held, dict),
                       f"{records.tilde(manifest)} is not a readable JSON object", repair):
        return None, None, []
    latitude = held.get("defaultLatitude")
    rules.check("brief-role-latitude", "defaultLatitude" not in held or latitude in briefs.LATITUDES,
                f"defaultLatitude in {records.tilde(manifest)} is not one of {', '.join(briefs.LATITUDES)}", repair)
    unused = [f"role.json key {key}" for key in held if key != "defaultLatitude"]
    return latitude, manifest, unused + [name for name in briefs.FOLDER_FILES if (folder / name).exists()]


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
    latitude, manifest, unused = (role_settings(ctx, record, args.role, rules, f"{ctx.prog} {shlex.join(args.argv)}")
                                  if args.role in briefs.ROLES else (None, None, []))
    skill = Path(ctx.vc.__file__).resolve().parent.parent
    channel = re.fullmatch(r"(herdr|hc):([A-Za-z0-9][\w.:/@-]*)", args.ring or "")
    rules.check("brief-ring", args.ring is None or channel, "--ring needs the channel and one plain name, because the "
                "worker types it into a shell", "--ring herdr:PANE for a pane of herdr's TUI, --ring hc:ADDRESS for a "
                "terminal of Herdr Desktop. With both HC_TERMINAL_ID and HERDR_ENV set, this tells which: "
                + which_herdr(skill))
    claims = [tuple(p.strip() for p in c.partition(":")) for c in args.done]
    rules.check("brief-done", all(sep and "\n" not in name + check and ctx.vc.workflow_value(name)
                                  and ctx.vc.workflow_value(check) for name, sep, check in claims)
                and len({c[0] for c in claims}) == len(claims),
                "--done needs 'CLAIM: CHECK', each part filled and each claim once", fix)
    for flag in ("goal", "stop", "owner", "why", "start", "seams", "start-check", "screen"):
        value = getattr(args, flag.replace("-", "_"))
        rules.check("brief-line", value is None or (value.strip() and "\n" not in value),
                    f"--{flag} needs one non-empty line", fix)
    said = [args.goal.strip(), args.stop.strip(), (args.screen or "").strip(),
            *(part for claim in claims for part in (claim[0], claim[2]))]
    rules.check("placeholder", not {"GOAL", "RULE", "CLAIM", "CHECK", "WHAT"} & set(said),
                ("WHAT" if args.screen == "WHAT" else "GOAL, CLAIM, CHECK and RULE") + " stand for your own words", fix)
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
    rules.check("brief-start-check", args.role == "implementer" or args.start_check is None,
                "--start-check is the implementer's", fix)
    rules.check("brief-screen", args.role == "implementer" or args.screen is None, "--screen is the implementer's", fix)
    rules.check("brief-request", args.role == "griller" or args.request is None, "--request is the griller's; the last "
                "reviewer's brief names what is saved", fix)
    rules.check("brief-of", args.of is None or brief_path(record, args.of).is_file(),
                f"flow wrote no brief {args.of}", fix)
    reserved = "\n\n".join(filter(None, [granted(ctx, record, args, rules), reserved_more(ctx, record, rules)]))
    ticket = ticket_of(ctx, record, args, rules, fix)
    start = end = None
    if args.start:
        start = commit(ctx, args.start)
        rules.check("brief-start", start, f"--start {args.start} is no commit here", fix)
        rules.stop()
    given = start
    if ticket:
        earlier, holds, others = flow_tickets.corrected(ctx, record, args.number, ticket["ticket"])
        start = given or (ctx.head() if holds or not earlier.get("commit") else earlier["commit"])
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

    copy = flow_request.take(ctx, record, args.request, rules, fix + " --plan FILE --request FILE") if args.request else None
    owner = args.owner or f"{args.role}-{args.number}"
    goal = args.goal.strip()
    how = list(args.how)
    if plan:
        how.insert(0, f"The plan to grill: {plan}")
    if end:
        how.insert(0, f"Review `git diff {start}..{end}`.")
    if args.of:
        how.insert(1, f"Return under review: {brief_path(record, args.of)}")
    accepted = [flow_tickets.accepts(record, name) for name in flow_tickets.tickets(record)]
    if args.role == "reviewer" and not args.of and any(accepted):
        how.append(f"Accepted returns, in {path.parent}/: " + ", ".join(
            f"{events[-1]['id']}.md (ticket {events[-1]['ticket']})" for events in accepted if events) + ".")
    if args.role == "reviewer":
        repo, built = ctx.worktree() or ctx.cwd, next((e for e in record.logged("brief") if e["id"] == args.of), {})
        # A ticket's own commits, as `accept` counts them: none of another ticket it merged in.
        own = flow_proof.claimed_commits(ctx, record, repo, built, start, end) if built.get("ticket") else None
        lowered = flow_lowered.lines(ctx, record, repo, start, end, own, squashed=not (args.of or args.start))
        how += ["Lowered bar in this range, for you to judge:", *[f"- {line}" for line in lowered]] if lowered else []
        how.append(f"If your procedures call for sub-agents, start those yourself, {ALONE}.")
    if args.role in ("implementer", "reviewer"):
        how += flow_lessons.in_brief(ctx, record)
    if args.role == "griller":
        how += flow_request.griller_how(record)
    if args.role == "reviewer" and flow_request.last_review(ctx, record, args.of):
        how += flow_request.reviewer_how(record, spec.decided(record, "spec"))
    whole = args.role == "reviewer" and not args.of and record.current()[0] == flow_tickets.builder(record) == "implement"
    screen = (args.screen or "").strip()
    if args.role == "implementer" and not screen:
        screen = flow_screen.inherited(record, args.number, ticket)
    selected = procedures(ctx, record, args.role, screen)
    proof = briefs.FILED if whole else ()
    if args.role == "implementer":
        how.append(seams_line(ctx, record, args.seams))
        agreed = record.at_start().get("check")
        named = f" (`{agreed}`)" if agreed else ""
        first = f"`{args.start_check.strip()}`" if args.start_check else f"the repository's own check{named}"
        how.append(f"Run {first} before your first edit. If it fails there, name that run " + (
            "on the Failed before line." if ticket else "under Evidence, for `--failed-before`."))
    if ticket:
        how += corrects_how(ctx, record, earlier, holds, others, start, given) + ticket_how(
            ctx, record, args.number, ticket, start, ctx.ancestor(ctx.worktree(), start, "HEAD"), given)
        how += [WAITS] * waits_for_human(ctx, record, ticket)
        proof = briefs.PROOF + (briefs.REVIEWED if flow_tickets.builder(record) == "implement" else ())
    elif args.role == "implementer" and any(p.endswith("/code-review/SKILL.md") for p in selected):
        how.append(f"Run code-review's two fresh sub-agents, {ALONE}, on your diff, write their findings and your ruling on "
                   "each to a file beside this brief and name it under Evidence; if you cannot start sub-agents, "
                   "say so there.")
    boxes = flow_criteria.of_ticket(ctx, ticket["path"]) if ticket else []
    if screen:
        how += flow_screen.how(record, screen, shlex.quote(str(path.with_suffix("") / "look")))
        proof += () if flow_screen.judged(record) else briefs.JUDGED
    template = skill / "roles" / args.role / "brief-template.md"
    ring = channel and briefs.ring((skill / "references" / "ring.md").read_text(encoding="utf-8"),
                                   channel.group(1) == "hc",
                                   {"lead": channel.group(2), "task": args.number, "return": str(path),
                                    "line": shlex.quote(f"DONE {args.number} {path}")})
    text = briefs.render(template.read_text(encoding="utf-8"), {
        "number": args.number, "role": args.role, "owner": owner, "path": str(path), "goal": goal,
        "title": show.clip(goal, 60), "why": args.why or f"This task serves: {record.goal()}",
        "claims": [(name, check) for name, _, check in claims], "stop": args.stop.strip(),
        "latitude": args.latitude or latitude, "least": args.least_sure, "how": how, "reserved": reserved, "ring": ring,
        "procedures": selected, "worker": args.of,
        "proof": proof, "criteria": flow_criteria.form(path.with_suffix(""), boxes),
        "self_check": ctx.validator_command(f"receipt {shlex.quote(str(path))} --matt"),
        "workflow": workflow_lines(ctx, record, args.role, owner, goal, start, screen),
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
               **({"criteria": boxes} if boxes else {}),
               **({"start": start} if whole else {}),
               **({"screen": screen} if screen else {}), at=records.log_stamp(records.now()))
    flow_request.keep(copy)
    record.write()
    if args.role == "griller" and not record.logged("request"):
        again = [free_id(record, args.number) if word == args.number else word for word in args.argv]
        print(f"No request is saved, so this griller gets the plan alone. To add it: {ctx.prog} {shlex.join(again)} --request FILE")
    if args.role == "implementer" and not ticket and flow_tickets.tickets(record):
        print("This brief names no --ticket, so accepting it closes none.")
    if args.role == "implementer" and not args.start_check:
        print("It asks for the repository's whole check before the first edit. --start-check CMD names a smaller one: remove "
              f"{records.tilde(path)} and run the command again with it.")
    if args.role == "implementer" and record.applies("UX") and not screen:
        print(f"Does this work finish a screen? Then, before you hand the brief over, remove {records.tilde(path)} and run "
              "the command again with --screen \"WHAT\".")
    if waits_for_human(ctx, record, ticket):
        print(WAITS)
    if latitude and not args.latitude:
        print(f"Latitude {latitude}, the role's default in {records.tilde(manifest)}.")
    if unused:
        print(ctx.vc.shown(f"This brief does not use these overrides in {records.tilde(manifest.parent)}: "
                           f"{', '.join(unused)}."))
    print(f"Wrote {path}. Hand it to the worker unchanged, then: "
          f"{ctx.command('accept ' + args.number)}")
    return 0
