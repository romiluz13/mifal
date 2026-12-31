"""`start`: make the record, close scope and show the next step."""
from __future__ import annotations

import hashlib
import re
import shlex

import flow_lessons
import flow_record as records
import flow_request
import flow_route
from flow_commands import show
from flow_kinds import grilling

NAME = "start"
ORDER = 1
HELP = "open a record for one task"


def add_arguments(parser):
    parser.add_argument("route", help="build, debug, review, plan, research, triage or wayfinder")
    parser.add_argument("--goal", default="", help="what the task delivers, one line")
    parser.add_argument("--done", action="append", default=[], help="one 'CLAIM: CHECK' (repeat)")
    flow_route.add_arguments(parser)
    parser.add_argument("--check", help="the repository's agreed check, one command; the report says when implement "
                                         "closed on another")
    parser.add_argument("--single", help="with --stated: why the build fits one session, with no spec or tickets")
    parser.add_argument("--stated", help="the request's words stating the behaviour (with --single)")
    parser.add_argument("--source", help="where --stated was said")
    parser.add_argument("--read", action="append", default=[],
                        help="the skill bodies you read before flow could run, comma separated")
    parser.add_argument("--executor", default="agent", help="who does the work")
    parser.add_argument("--ddd", default=records.UNSAID["DDD"],
                        help="'applies: WHY' or 'n/a: WHY': whether unfamiliar technology needs its documentation checked")
    parser.add_argument("--ux", default=records.UNSAID["UX"],
                        help="'applies: WHY' or 'n/a: WHY': whether a user journey or a screen changes")
    flow_request.add_arguments(parser)


def scope_offers(ctx, record):
    """The offers of the scope `start` closes itself, so no later view shows them; setup's condition flow can see."""
    offers = [f"if {c}: {s}" for c, s in record.steps()[0].offers
              if s != "setup-matt-pocock-skills" or ctx.tracker_missing()] if record.goal_is_scope() else []
    return ["Offers of scope: " + "; ".join(offers)] if offers else []


def names(values):
    return [n.strip() for v in values for n in v.split(",") if n.strip()]


def run(ctx, args):
    def example_of(route):
        return records.start_example(route, flow_route.flags(route))

    example = example_of(args.route) if args.route in ctx.vc.ROUTE_BRANCHES else records.START_EXAMPLE
    fix = ctx.command(example)
    rules = records.Rules()
    path = ctx.path()
    rules.check("needs-record", path is not None, "outside Git the record must be named",
                ctx.command(example + " --record PATH"))
    rules.stop()
    if path.exists():
        existing = records.Record(ctx, path, path.read_text(encoding="utf-8"))
        if existing.is_flow() and existing.closed():
            rules.check("closed-record", False, f"{records.tilde(path)} holds a closed record ({existing.closed()})",
                        ctx.command(example + " --record NEW-PATH"))
        elif existing.is_flow():
            where = f"goal '{show.clip(existing.goal(), 60)}', step {existing.current()[0]}"
            rules.check("second-start", False, f"a record is open ({where})",
                        f"continue it: {ctx.command()}")
            rules.check("second-start", False, "or close it unfinished",
                        ctx.command("stop --reason \"WHY\""))
        else:
            rules.check("foreign-file", False, f"{records.tilde(path)} exists and flow did not write it",
                        ctx.command(example + " --record NEW-PATH"))
        rules.stop()
    default = ctx.default_record()
    if default and default != path and default.is_file():
        other = records.Record(ctx, default, default.read_text(encoding="utf-8"))
        rules.check("second-record", not other.is_flow(), f"this worktree has an open record at {records.tilde(default)}",
                    f"continue it: {ctx.prog}")
        rules.stop()
    flow_route.check(ctx, args, rules, lambda route: ctx.command(example_of(route)))
    rules.check("single-build", args.route == "build" or (args.single is args.stated is None),
                "--single and --stated are a build's", fix)
    rules.check("goal", bool(args.goal.strip()) and "\n" not in args.goal, "--goal needs one non-empty line", fix)
    claims = [tuple(p.strip() for p in c.partition(":")) for c in args.done]
    rules.check("done-means", bool(claims) and all(
        sep and "\n" not in name + check and ctx.vc.workflow_value(name) and ctx.vc.workflow_value(check)
        for name, sep, check in claims), "--done needs 'CLAIM: CHECK', each part filled", fix)
    rules.check("done-unique", len({c[0] for c in claims}) == len(claims), "--done claim names must be unique", fix)
    agreed = None if args.check is None else args.check.strip()
    rules.check("agreed-check", agreed is None or (agreed != "CHECK" and "\n" not in agreed
                                                  and ctx.vc.workflow_value(agreed)),
                "--check needs the command, one non-empty line", fix)
    rules.check("executor", ctx.vc.workflow_value(args.executor) and not set("|:\n") & set(args.executor),
                "--executor needs a plain name", fix)
    read = names(args.read)
    required = list(records.REQUIRED_AT_START)
    for key, value in (("DDD", args.ddd), ("UX", args.ux)):
        said = re.fullmatch(r"(applies|n/a):\s*(.+)", value.strip(), re.I)
        rules.check("applies-form", said and records.filled(said.group(2)),
                    f'--{key.lower()} needs "applies: WHY" or "n/a: WHY"', fix)
        if said and said.group(1).lower() == "applies":
            required += records.APPLIES_AT_START[key]
    for name in required:
        rules.check("start-reads", name in read, f"start needs the read of {name}",
                    f"read {name} in full and name it in --read; to print it: " + ctx.command(f"load {name}"))
    for name in read:
        rules.check("read-known", ctx.skill_path(name).is_file(), f"no skill '{name}' in ~/.agents/skills",
                    ctx.command("load NAME"))
    rules.check("single", args.single is None or (records.filled(args.single) and "\n" not in args.single
                                                  and ";" not in args.single), "--single needs one line of why", fix)
    rules.check("stated-single", args.stated is None or args.single is not None,
                "--stated is for a small build, which --single declares", ctx.command(
                    example + ' --single WHY --stated "WORDS" --source WHERE'))
    rules.check("single-stated", args.single is None or args.stated is not None,
                "--single goes with --stated; any other build chooses one session or more after grilling",
                ctx.command(example + ' --single WHY --stated "WORDS" --source WHERE')
                + "; or, to interview the human: " + ctx.command(example) + ", then, once grilling closes, "
                + ctx.command('branch no --reason "WHY"'))
    rules.check("grilling-source", args.stated is None or (args.source or "").strip(), "--stated needs --source",
                ctx.command(example + ' --single WHY --stated "WORDS" --source WHERE'))
    rules.stop()

    head = ctx.head() if ctx.worktree() else None
    pinned = head or "sha256:" + hashlib.sha256("\n".join([args.goal, *args.done]).encode("utf-8")).hexdigest()
    when = records.now()
    text = "\n".join([
        "# Flow record", "",
        "## Goal", args.goal.strip(), "",
        "## Done means", *[f"- {name}: {check}" for name, _, check in claims], "",
        "## Phase checklist", "",
        "## Workflow", "Flow: 1", "Methodology: matt", f"Executor: {args.executor}", f"Route: {args.route}", "Phase: scope",
        "Next gate: evidence for scope", f"Start: {pinned}", f"DDD: {args.ddd}", f"UX: {args.ux}",
        *(["Grilling: " + grilling.UNSETTLED] if args.route in grilling.ROUTES else []), "",
        f"## {records.LOG}", ""])
    record = records.Record(ctx, path, text)
    if args.single is not None:
        record.set("Route decision", f"multi-session: no; reason: {args.single.strip()} at:{records.stamp(when)}")
    root = ctx.worktree()
    record.log(event="start", request=None, at=records.log_stamp(when), untracked=ctx.untracked(root) if root else {},
               common=ctx.common_dir(root) if root else None, first=pinned,
               **({"check": agreed} if agreed else {}),
               **({"files": ctx.untracked(root, staged=True)} if root and not head else {}))
    flow_route.apart(ctx, record, root, rules)
    flow_route.begin(ctx, record, args, ctx.vc.uncommitted(ctx.tool, root) if args.route == "review" else ())
    record.set_checklist(record.step_names(), {"scope"} if record.goal_is_scope() else set())
    for name in read:
        record.record_read(name, "named at start by the agent", when)
    copy = flow_request.take(ctx, record, args.request, rules, ctx.command(example + " --request FILE")) \
        if args.request else None
    record.log(event="opened", step="scope", at=records.log_stamp(when))
    if record.goal_is_scope():
        record.start_step("scope", when, "flow start")
        record.close("scope", records.GOAL_EVIDENCE)
        record.advance()
    else:
        record.settle(when)
    if args.stated is not None:
        entry = grilling.close(ctx, record, "stated", args.stated, args.source, rules, fix)
        record.start_step("grilling", when, "flow start")
        record.close("grilling", entry)
        record.advance()

    folder_made = not path.parent.exists()
    if ctx.named is None:
        rules.check("record-folder", not path.parent.is_symlink(), ".mifal is a link", fix)
        rules.stop()
    path.parent.mkdir(parents=True, exist_ok=True)
    ignore = path.parent / ".gitignore"
    if ctx.named is None and not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    errors = record.gate()
    if errors:
        if folder_made and ctx.named is None:
            ignore.unlink()
            path.parent.rmdir()
        raise records.Refused(record.refusals(errors, "correct it, then " + fix))
    flow_request.keep(copy)
    record.write()
    print("\n".join([show.view(ctx, record), *scope_offers(ctx, record), *flow_lessons.at_start(ctx, record)]))
    if args.route in ("build", "debug"):
        named = f" (`{agreed}`)" if agreed else ""
        print(f"Run the repository's own check now, before the first edit{named}; keep a failing run record for "
              "--failed-before.")
    if len(str(path.parent).split()) > 1:
        print("No worker or griller can be briefed from this record: a brief cannot name a path with a space. For a "
              f"team or a grilling, {ctx.command('stop --reason WHY')}, then start again with --record in a folder "
              "without one.")
    folder = path.parent.relative_to(root).as_posix() if root and path.parent.is_relative_to(root) else "."
    if folder != "." and ctx.tool.git(root, "ls-files", "-z", "--", f":(top,literal){folder}"):
        own = shlex.quote(ctx.typed(path.parent / "record" / path.name))
        print(f"{folder}/ holds tracked files, and all of {folder}/ now counts as the record's and not as work. To keep it "
              f"as work: {ctx.command('stop --reason WHY')}, then start again with --record {own}")
    return 0
