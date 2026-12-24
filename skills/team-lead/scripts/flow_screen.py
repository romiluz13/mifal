"""A brief with a screen: the bodies it adds to that brief alone, and who judged the first one a build finishes."""
from __future__ import annotations

from pathlib import Path

import flow_record as records
import flow_tickets

SKILL = "frontend-design"
FORMS = ("NAME | accept | PICTURES", "NAME | fix | PICTURES | WHAT STAYS OPEN", "none: WHY")


def judged(record):
    """Whether an accepted return already says who judged a screen, or why nobody did."""
    return any("judge" in e for e in record.logged("accept"))


def inherited(record, number, ticket):
    """The screen an earlier brief of this ticket has; without a ticket, of the brief that `number` corrects."""
    base = number.partition(".")[0]
    # `back to-tickets` forgets a ticket's briefs, not its screen; the name of a dropped ticket may be another's now.
    gone = {e["id"] for life in flow_tickets.dropped(record) for e in life["events"]}
    earlier = [e for e in record.logged("brief") if (e.get("ticket") == ticket["ticket"] and e["id"] not in gone if ticket
                                                     else number != base and e["id"].partition(".")[0] == base)]
    return next((e["screen"] for e in reversed(earlier) if e.get("screen")), None)


def how(record, screen):
    lines = [f"Your screen: {screen}."]
    if not judged(record):
        lines.append("It is the first screen of this build, so somebody else judges it before you hand it back: a fresh session "
                     "or sub-agent that gets this brief, your pictures and the visual judge's rubric in ux-acceptance.md, "
                     "and no code. Write what it said on the Judge line; pictures are files, a comma between two. When "
                     f"nobody can judge it, write `{FORMS[2]}`.")
    return lines


def judge(ctx, record, before, brief, latest, rules):
    """{"judge": what the return says of who judged the screen} and the pictures kept, for the brief `before`."""
    import flow_proof
    screen = before.get("screen")
    values = flow_proof.said(latest, "Judge") if screen else []
    if not screen or (not values and judged(record)):
        return {}, []
    fix = (f"add one line under Evidence in {records.tilde(brief)}: " + ", or ".join(f"`- Judge: {f}`" for f in FORMS)
           + f", then {ctx.command('accept ' + before['id'])}")
    if not rules.check("judge-line", len(values) == 1, f"this is the first screen of the build ({screen}) and the return has "
                       f"{'no' if not values else 'more than one'} word of who judged it", fix):
        return {}, []
    if values[0].lower().partition(":")[0].strip() == "none":
        why = values[0].partition(":")[2].strip()
        rules.check("judge-none", records.filled(why), "the Judge: line does not say why nobody judged it", fix)
        return {"judge": {"screen": screen, "none": why}}, []
    name, verdict, pictures, still = ([p.strip() for p in values[0].split("|", 3)] + ["", "", ""])[:4]
    rules.check("judge-name", records.filled(name) and name != "NAME", "the Judge: line names nobody", fix)
    rules.check("judge-other", name.casefold() not in ("self", before["owner"].casefold()),
                f"the Judge: line names {name}, who built it", fix)
    rules.check("judge-verdict", verdict in ("accept", "fix"), f"the Judge: line's verdict is accept or fix, not '{verdict}'", fix)
    rules.check("judge-open", verdict != "fix" or (records.filled(still) and still != "WHAT STAYS OPEN"),
                "the Judge: line says fix and not what stays open", fix)
    paths = [ctx.vc.workflow_path(p.strip().strip("`"), brief) for p in pictures.split(",") if p.strip()]
    rules.check("judge-pictures", paths, "the Judge: line names no picture", fix)
    for path in paths:
        rules.check("judge-picture", path.is_file() and path.stat().st_size, f"Judge: {path.name} is no picture: there is no "
                    "such file, or it is empty", fix)
    if rules.lines:
        return {}, []
    kept = [flow_proof.keep(record, brief, path.resolve()) for path in paths]
    return {"judge": {"screen": screen, "name": name, "verdict": verdict, "open": still if verdict == "fix" else "",
                      "pictures": [str(p) for p in kept]}}, [[str(p), records.sha256_file(p)] for p in kept]


def same_work(one, other):
    """Whether two accepted returns are of one ticket or, without tickets, one task and its corrections."""
    if one.get("ticket") or other.get("ticket"):
        return one.get("ticket") == other.get("ticket")
    return one["id"].partition(".")[0] == other["id"].partition(".")[0]


def report_lines(record):
    """What each accepted return with a screen says of its judge."""
    screens = {e["id"]: e["screen"] for e in record.logged("brief") if e.get("screen")}
    latest = {e["id"]: e for e in record.logged("accept") if e["id"] in screens}
    lines = []
    for number, event in latest.items():
        before = [n for n, e in latest.items() if same_work(e, event)]
        before = before[:before.index(number)]
        said, head = event.get("judge"), f"Screen, {screens[number]}: return {number}" \
            + (f", made after {before[-1]} for the same work," if before else "")
        if said is None:
            lines.append(f"{head} names no judge; flow asks for one at the first screen")
        elif "none" in said:
            lines.append(f"{head} says nobody judged it: {said['none']}")
        else:
            lines.append(f"{head} says {said['name']} judged it: {said['verdict']}"
                         + (f", still open: {said['open']}" if said["open"] else "")
                         + f" ({', '.join(records.tilde(Path(p)) for p in said['pictures'])})")
    return lines
