"""`rule`: one verdict on one finding, and for an upheld one the commit that fixes it."""
from __future__ import annotations

import os
import shlex

import flow_document
import flow_place
import flow_record as records
from flow_commands import show
from flow_kinds import review

NAME = "rule"
ORDER = 6
HELP = "rule on a review finding: upheld, rejected or later"


def add_arguments(parser):
    parser.add_argument("finding")
    parser.add_argument("verdict", help=", ".join(review.VERDICTS))
    parser.add_argument("why")
    parser.add_argument("--fix", help="upheld: the commit that fixes it")


def touched(ctx, repo, finding, reviewed, fix):
    """(the file `where` names, whether the fix changes it); None when `where` names no reviewed file."""
    named = finding["where"].split(":")[0].strip()
    if not ctx.holds(repo, reviewed):
        return None
    listed = ctx.tool.git(repo, "ls-tree", "-r", "-z", "--name-only", "--full-tree", reviewed).split(b"\0")
    if os.fsencode(named) not in listed:
        return None
    changed = ctx.tool.git(repo, "diff-tree", "-r", "-z", "--name-only", "--no-renames", f"{reviewed}", fix)
    return os.fsencode(named) in changed.split(b"\0")


def run(ctx, args):
    record = ctx.open_record()
    held = record.gate()
    if held:
        raise records.Refused(record.refusals(held))
    moved = flow_place.settle(ctx, record)
    rules = records.Rules()
    step, _ = record.current()
    rules.check("rule-step", step == "review", f"the current step is {step}, not review", ctx.command())
    rules.stop()
    known = {f["id"]: (f, e) for e in review.rounds(record) for f in e["findings"]}
    again = ctx.command(f"rule {args.finding} VERDICT \"WHY\"")
    rules.check("rule-id", args.finding in known,
                f"no finding '{args.finding}' was received" + (f" (there are {', '.join(known)})" if known else ""),
                ctx.command("findings FILE"))
    rules.check("rule-verdict", args.verdict in review.VERDICTS, f"the verdict is {', '.join(review.VERDICTS)}", again)
    rules.check("rule-why", records.filled(args.why) and "\n" not in args.why, "a ruling needs your reason", again)
    rules.check("rule-fix", args.fix is None or args.verdict == "upheld", "only an upheld finding has a fix", again)
    rules.stop()
    finding, seen = known[args.finding]
    found_in = "a document" if review.on_document(seen) else "code"
    rules.check("rule-fix", args.fix is None or review.fits(record, seen), f"{args.finding} was found in {found_in}, "
                "which this route does not deliver, so no fix can be named here",
                ctx.command(f"rule {args.finding} upheld \"WHY\"") + ", and the report says it is not fixed")
    rules.stop()
    fix, hit, changed = None, None, {}
    if args.fix is not None and not record.work():
        fix = flow_document.fixed(ctx, record, finding, seen, args.fix, rules)
    elif args.fix is not None:
        repo = flow_place.place(ctx, record)
        fix = ctx.commit(repo, args.fix)
        since = f"{seen['reviewed']}..HEAD" if ctx.holds(repo, seen["reviewed"]) else "HEAD"
        later = fix is not None and fix != seen["reviewed"] and fix in ctx.tool.git(
            repo, "rev-list", since).decode().split()
        name_it = ctx.command(f"rule {args.finding} upheld \"WHY\" --fix COMMIT")
        if fix is not None and not ctx.ancestor(repo, fix, "HEAD"):
            name_it = (f"bring it in: git -C {shlex.quote(str(repo))} merge {fix[:12]}, then {name_it}; or stand in "
                       f"the checkout that holds it, then {ctx.command('done --here')}")
        rules.check("rule-commit", later, f"'{args.fix[:20]}' is no commit made after the reviewed one, "
                    "in this branch", name_it)
        rules.stop()
        hit = touched(ctx, repo, finding, seen["reviewed"], fix)
        if ctx.holds(repo, seen["reviewed"]):
            was = flow_place.blobs(ctx, record, repo, record.work()["trees"][0])
            changed = {n: was.get(n, "") for n in flow_place.branch_files(ctx, record, repo, seen["reviewed"], fix)}
    record.log(event="ruling", id=args.finding, verdict=args.verdict, why=args.why.strip(), fix=fix, touches=hit,
               changed=changed, at=records.log_stamp(records.now()))
    errors = record.gate()
    if errors:
        raise records.Refused(record.refusals(errors))
    record.write()
    if moved:
        print(moved)
    if hit is False:
        print(f"Note: nothing between the reviewed commit and the fix changes {finding['where'].split(':')[0]}; "
              "the report will say so.")
    print(show.view(ctx, record))
    return 0
