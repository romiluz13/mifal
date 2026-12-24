"""`brief`: write a worker's brief from the record; refuse to write one the brief check would refuse."""
from __future__ import annotations

import re
import shlex
from pathlib import Path

import flow_briefs as briefs
import flow_record as records
from flow_commands import show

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
    parser.add_argument("--start", help="the commit the worker starts at; default: the record's")
    parser.add_argument("--plan", help="griller: the plan to grill")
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
        builder = next((e["builder"] for e in record.events() if e.get("event") == "branch" and e.get("builder")), None)
        if builder == "implement-spec":
            names.remove("code-review")
    if record.value("DDD").lower().startswith("applies:"):
        phase = briefs.ROLES[role]["phase"]
        names += ["ddd", *filter(None, [ctx.vc.DDD_PHASE_SKILL.get(phase)])]
    paths = [str(ctx.skill_path(name)) for name in names]
    if record.value("UX").lower().startswith("applies:"):
        paths.append(str(Path.home() / ".agents/skills/team-lead/references/ux-acceptance.md"))
    return paths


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
    claims = [tuple(p.strip() for p in c.partition(":")) for c in args.done]
    rules.check("brief-done", all(sep and "\n" not in name + check and ctx.vc.workflow_value(name)
                                  and ctx.vc.workflow_value(check) for name, sep, check in claims)
                and len({c[0] for c in claims}) == len(claims),
                "--done needs 'CLAIM: CHECK', each part filled and each claim once", fix)
    for flag in ("goal", "stop", "owner", "why", "start"):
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
    rules.check("brief-of", args.of is None or brief_path(record, args.of).is_file(),
                f"flow wrote no brief {args.of}", fix)
    start = end = None
    if args.start:
        start = commit(ctx, args.start)
        rules.check("brief-start", start, f"--start {args.start} is no commit here", fix)
    if args.role == "reviewer":
        start = start or commit(ctx, record.value("Start"))
        end = commit(ctx, args.end or "HEAD")
        rules.check("brief-range", start and end and start != end,
                    "a reviewer brief names the range to review and there is none: commit the work, or pass "
                    "--start and --end", fix)
    rules.stop()
    path = brief_path(record, args.number)
    rules.check("brief-exists", not path.exists(), f"{records.tilde(path)} exists; a brief is never overwritten",
                "give a changed task its own ID, such as " + free_id(record, args.number))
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
    if args.role == "implementer" and any(p.endswith("/code-review/SKILL.md") for p in selected):
        how.append("Run code-review's two fresh sub-agents on your diff, write their findings and your ruling on "
                   "each to a file beside this brief and name it under Evidence; if you cannot start sub-agents, "
                   "say so there.")
    template = Path(ctx.vc.__file__).resolve().parent.parent / "roles" / args.role / "brief-template.md"
    reserved = "\n".join(record.section("Reserved")).strip()
    text = briefs.render(template.read_text(encoding="utf-8"), {
        "number": args.number, "role": args.role, "owner": owner, "path": str(path), "goal": goal,
        "title": show.clip(goal, 60), "why": args.why or f"This task serves: {record.goal()}",
        "claims": [(name, check) for name, _, check in claims], "stop": args.stop.strip(),
        "least": args.least_sure, "how": how, "reserved": reserved, "procedures": selected, "worker": args.of,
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
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        out.write(text)
    agreed = text.split("\n" + briefs.FORM + "\n")[0]
    record.log(event="brief", ticket=args.number, role=args.role, plan=str(plan) if plan else None,
               agreed=[len(agreed.splitlines()), ctx.vc.lines_digest(agreed.splitlines())])
    record.write()
    print(f"Wrote {records.tilde(path)}. Hand it to the worker unchanged, then: "
          f"{ctx.command('accept ' + args.number)}")
    return 0
