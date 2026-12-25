"""Retro: a pinned report, or one line of what a smooth solo session examined; and, because it is the last step,
the evidence for each Done means claim and the pull request, if the work goes up as one."""
from __future__ import annotations

import re
from pathlib import Path

import flow_place
import flow_record as records
import flow_tickets
from flow_kinds import implement, review

NAME = "retro"
FLAGS = ("retro", "smooth", "met", "pr")
FORMAT = ("a '- C1 | category | finding | change' line per candidate, most severe first, or one "
          "'none: <what was examined>'")
SCOPE = "the session log you read and the categories you looked at"


def add_arguments(parser):
    parser.add_argument("--retro", help="retro: the report: '## Sources', and '## Findings' with " + FORMAT)
    parser.add_argument("--smooth", help="retro, solo only, one line: " + SCOPE)
    parser.add_argument("--met", action="append", help="'CLAIM: EVIDENCE' (repeat): a passing run record, or words")
    parser.add_argument("--pr", help="the pull request the work goes up as")


def claims(record):
    lines = (line[2:] for line in record.section("Done means") if line.startswith("- "))
    return dict((name.strip(), check.strip()) for name, _, check in (line.partition(":") for line in lines))


def hint(ctx, record, report=False):
    wanted = " ".join(f"--met \"{n}: EVIDENCE\"" for n in claims(record))
    how = "--smooth \"SCOPE\"" if review.path_is_solo(record) and not report else "--retro FILE"
    sources = ", naming each ticket's return or session log," if flow_tickets.tickets(record) else ""
    return (f"the retro: --retro FILE with '## Sources'{sources} and '## Findings' ({FORMAT}), or, solo and smooth, --smooth "
            f"\"SCOPE\" ({SCOPE}); and for each claim a passing run record or your words (--met); with a pull request, "
            "also --pr URL", f"{how} {wanted}")


def candidates(ctx, body):
    """(candidates in the retro's order, what was examined when there are none, why the Findings hold neither or '')."""
    [held] = [text for heading, text in ctx.vc.sections(body, 2) if re.match(r"findings(\W|$)", heading.lower())]
    lines = (line.strip() for line in held.splitlines())
    found, examined, lacks = records.rows([line for line in lines if line and not line.startswith("#")], "candidate")
    ids = [c[0] for c in found]
    twice = next((i for i in ids if ids.count(i) > 1), "")
    return found, examined, lacks or (f"holds {twice} twice" if twice else "")


def commands(ctx, record):
    """Retro's commands, or, when the delivered content is no longer the reviewed one, the look it still owes."""
    owed, flags = hint(ctx, record)
    return review.unfinished(ctx, record) or (owed, ["Next: " + ctx.command(f"done retro {flags}")])


def met_value(ctx, value, owed, found, rules, fix):
    """(claim, evidence, run record path or None); words go straight into `found`."""
    name, sep, evidence = (p.strip() for p in value.partition(":"))
    if not rules.check("met-form", sep and name in owed and name not in found and records.filled(evidence)
                       and "|" not in evidence and "\n" not in evidence,
                       f"--met takes one 'CLAIM: EVIDENCE' per claim ({', '.join(owed)})", fix):
        return name, evidence, None
    target = (ctx.cwd / evidence).resolve()
    if target.is_file():
        return name, evidence, target
    rules.check("met-missing", not evidence.endswith(".json"), f"there is no run record {evidence}", fix)
    found[name] = (evidence, True)
    return name, evidence, None


def met(ctx, record, repo, head, values, rules, fix):
    """{claim: (evidence text, stated)}: a passing run at the final commit, or the agent's own words; and
    {claim: the loose files that lay there when the judging moved to the checkout}."""
    owed, found, lying = claims(record), {}, {}
    for value in values or []:
        name, evidence, target = met_value(ctx, value, owed, found, rules, fix)
        if target is None:
            continue
        loaded = implement.load(ctx, target, "met", rules, fix)
        if loaded is None:
            continue
        run = loaded[1]
        rules.check("met-passed", run["outcome"] == "passed", f"{evidence} did not pass", fix)
        rules.check("met-content", run["before"]["head"] == run["after"]["head"]
                    and flow_place.content(ctx, record, repo, run["before"]["head"])
                    == flow_place.content(ctx, record, repo, head),
                    f"{evidence} did not run on the final commit", fix)
        loose, lay = loose_in_run(ctx, record, run), flow_place.exempt(record, repo)
        rules.check("met-loose", not loose - lay,
                    f"{evidence} ran with {', '.join(sorted(loose - lay)[:3])} in no commit",
                    "commit it, if this task changed it, then run again: "
                    + implement.run_hint(ctx, record, implement.unused(record, "claim")) + flow_place.THEIRS)
        if loose & lay:
            lying[name] = sorted(loose & lay)
        found[name] = (f"run record sha256:{records.sha256_file(target)} at {run['before']['head'][:12]} | {target}", False)
    for name in owed:
        rules.check("met-missing-claim", name in found, f"claim '{name}' has no evidence", fix)
    return found, lying


def add_checks(record, evidence, stamp):
    for name, (text, stated) in evidence.items():
        record.add("Check", f"{name} | passed | {'stated by the agent: ' * stated}{text} at:{stamp}")


def quoted(ctx, evidence):
    """{claim: what its run printed} where `quiet_summaries` has something to quote."""
    # Taken now: closing moves the saved output away from the path its run record holds.
    runs = {name: text.rpartition(" | ")[2] for name, (text, stated) in evidence.items() if not stated}
    quotes = {name: ctx.vc.quiet_summaries(ctx.vc.complete_run_record(Path(path))) for name, path in runs.items()}
    return {name: quote for name, quote in quotes.items() if quote}


def check_pr(ctx, record, args, rules, fix):
    rules.check("pr-url", args.pr is None or records.filled(args.pr), "--pr needs the pull request", fix)
    if args.pr is not None:
        rules.check("pr-read", "pr" in record.read_names(), "a pull request needs the read of pr",
                    ctx.command("load pr"))


def loose_in_run(ctx, record, run):
    """What lay in no commit when the run began."""
    seen, folder = run["before"], flow_place.record_folder(ctx, record, Path(run["repo"]))
    # A record of 0.6.0 does not hold what Git said, only the raw comparison.
    names = {*run.get("uncommitted", [*seen["workingTreePaths"], *seen["indexPaths"]]), *seen["untrackedPaths"]}
    return {n for n in names - set(record.at_start().get("untracked", {})) if flow_place.outside(n, folder)}


def each_ticket(ctx, record, sources, rules, fix):
    """A build of several tickets was worked in several sessions; the retro says where it read each."""
    for name, path in flow_tickets.unsourced(record, sources or ""):
        rules.check("retro-ticket", False, f"the retro names no source for ticket {name}",
                    f"read its return, {records.tilde(path)}, or its session's log, name it ('ticket {name}: ...'), then {fix}")


def collect(ctx, record, args, rules):
    repo = flow_place.place(ctx, record)
    head = ctx.head(repo)
    review.hold(ctx, record, rules)
    fix = ctx.command("done retro " + hint(ctx, record, args.retro is not None)[1])
    solo = review.path_is_solo(record)
    rules.check("retro-one", (args.retro is None) != (args.smooth is None),
                "retro needs exactly one of --retro FILE and --smooth \"SCOPE\"", fix)
    rules.check("retro-solo", solo or args.smooth is None, "in a team the retro is a report: --retro FILE", fix)
    rules.check("retro-scope", args.smooth is None or (records.filled(args.smooth) and "\n" not in args.smooth),
                "--smooth needs what was examined", fix)
    check_pr(ctx, record, args, rules, fix)
    evidence, lying = met(ctx, record, repo, head, args.met, rules, fix)
    rules.stop()
    opened, found, examined = record.first_opened("retro"), [], ""
    if args.retro is not None:
        target = (ctx.cwd / args.retro).resolve()
        rules.check("retro-file", target.is_file() and "|" not in str(target), f"{args.retro} is not a file", fix)
        rules.stop()
        rules.check("retro-fresh", target.stat().st_mtime > opened.timestamp() - 1,
                    "the retro is older than the retro step", fix)
        each_ticket(ctx, record, ctx.vc.find_section(ctx.vc.sections(target.read_text(encoding="utf-8"), 2), "Sources"),
                    rules, fix)
    else:
        each_ticket(ctx, record, args.smooth, rules, fix)
        rules.stop()
        target = record.path.parent / "retro-smooth.md"
        text = ("# Retrospective of a smooth session, as the agent declared it\n\n## Sources\n"
                f"- {args.smooth.strip()}\n\n## Findings\n- none declared\n")
        rules.check("retro-exists", not target.exists() or target.read_text(encoding="utf-8") == text,
                    f"{records.tilde(target)} is in the way", "move it aside, then " + fix)
        rules.stop()
        target.write_text(text, encoding="utf-8")
    pin = f"sha256:{records.sha256_file(target)} | {target}"
    body, faults, _ = ctx.vc.workflow_evidence(pin, record.path, ctx.vc.regular_text, "Retro", ("Sources", "Findings"),
                                            suffixed=True)
    for fault in faults:
        rules.check("retro-report", False, fault, fix)
    rules.stop()
    if args.retro is not None:
        found, examined, lacks = candidates(ctx, body)
        rules.check("retro-candidates", not lacks, f"'## Findings' {lacks}; it needs {FORMAT}; notes go "
                    "under another heading", fix)
        rules.stop()
    record.set("Retro", pin)
    stamp = records.stamp(records.now())
    record.add("Check", f"retro | passed | {pin} at:{stamp}")
    add_checks(record, evidence, stamp)
    return {"kind": NAME, "files": [[str(target), records.sha256_file(target)]], "smooth": args.smooth,
            "quotes": quoted(ctx, evidence),
            "candidates": found, "examined": examined, "met": {n: list(v) for n, v in evidence.items()},
            "lying": lying, "pr": args.pr, "head": head, "repo": str(repo), "covers": f"commit {head}"}


def verify(ctx, record, entry, rules):
    fix = "restore it, or " + ctx.command()
    if not record.closed():
        found = review.stale(ctx, record)
        if found:
            review.not_finished(ctx, record, found, rules)
    rules.check("retro-pin", any(path in record.value("Retro") for path, _ in entry["files"]),
                "the Retro line no longer names the retro that closed the step", fix)
    verify_met(ctx, record, entry, rules, fix)


def verify_met(ctx, record, entry, rules, fix):
    rules.check("met-claims", set(entry["met"]) == set(claims(record)),
                f"the {entry['kind']} evidence does not cover every Done means claim", fix)
    for name, (text, stated) in entry["met"].items():
        if not stated:
            path = text.rpartition(" | ")[2]
            loaded = implement.load(ctx, path, "met", rules, fix)
            if loaded:
                rules.check("met-passed", loaded[1]["outcome"] == "passed", f"{path} did not pass", fix)
