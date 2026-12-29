"""A brief with a screen: the bodies it adds to that brief alone, and who judged the screens a build finishes."""
from __future__ import annotations

from pathlib import Path

import flow_briefs
import flow_record as records
import flow_request
import flow_tickets
from flow_kinds import review

SKILL = "frontend-design"
FORMS = ("NAME | accept | PICTURES", "NAME | fix | PICTURES | WHAT STAYS OPEN", "none: WHY")
NOBODY = "Nobody judged the look of this screen"
# `UX: applies` also covers work with no screen, so where no brief named one the words ask first.
IF_ANY = "If a screen changed, nobody judged its look"
NO_SCREEN = "no screen changed"


def forms(dash=""):
    return ", or ".join(f"`{dash}Judge: {f}`" for f in FORMS)


def briefed(record):
    return any(e.get("screen") for e in record.logged("brief"))


def owed(record):
    """What the review's evidence text says of the Judge line while nobody has judged."""
    if not in_play(record) or words(record):
        return ""
    if briefed(record):
        return f" For the screen, a findings file says who judged it: {forms()}."
    return f" If a screen changed, a findings file says who judged it: {forms()}, or `Judge: none: {NO_SCREEN}`."


def judged(record):
    """Whether an accepted return already says who judged a screen. Why nobody did counts for that screen alone."""
    return any("name" in e.get("judge", {}) for e in record.logged("accept"))


def inherited(record, number, ticket):
    """The screen an earlier brief of this ticket has; without a ticket, of the brief that `number` corrects."""
    base = number.partition(".")[0]
    # `back to-tickets` forgets a ticket's briefs, not its screen; the name of a dropped ticket may be another's now.
    gone = {e["id"] for life in flow_tickets.dropped(record) for e in life["events"]}
    earlier = [e for e in record.logged("brief") if (e.get("ticket") == ticket["ticket"] and e["id"] not in gone if ticket
                                                     else number != base and e["id"].partition(".")[0] == base)]
    return next((e["screen"] for e in reversed(earlier) if e.get("screen")), None)


def how(record, screen, folder):
    lines = [f"Your screen: {screen}. Photograph and film it, and look at the pictures yourself: python3 "
             f"~/.agents/mifal/tools/look.py URL --out {folder} (a new folder for each look: `look-2` beside it after a fix)"]
    before = open_fix(record, screen)
    if before:
        lines.append(f"The judge of return {before['id']} said fix: {before['open']}. Get a second look at your correction "
                     f"and write it on a line under Evidence, `- Judge: {FORMS[0]}` or `- Judge: {FORMS[1]}`.")
    saved = [f["path"] for f in flow_request.files(record)]
    asked = f"the request and any reference, saved as {', '.join(saved)}" if saved else \
        "the request's words and any reference they gave, none of which is saved: ask the lead for them"
    judge = ("a fresh session or sub-agent that gets ~/.agents/skills/team-lead/references/judges.md, the name of the visual "
             f"judge's brief, the newest look's folder (the first is {folder}) and {asked}. Never this brief, no code, and "
             "nothing you say of your own work. Where motion changed, a second one gets the same with the motion reviewer's "
             "brief: still one Judge line, with both names in NAME and the harsher verdict")
    if not judged(record):
        lines.append(f"Nobody has judged a screen of this build yet, so somebody else judges this one before you hand it "
                     f"back: {judge}. Write what it said on the Judge line; pictures are files, a comma between two. When "
                     f"nobody can judge it, write `{FORMS[2]}`.")
    elif not before:
        lines.append(f"To have it judged too: {judge}.")
    return lines


def said_of(ctx, value, holder, builder, rules, fix):
    """(what a `Judge:` value says, its pictures), held to the forms; `holder` is the file that says it."""
    if value.lower().partition(":")[0].strip() == "none":
        why = value.partition(":")[2].strip()
        rules.check("judge-none", records.filled(why), "the Judge: line does not say why nobody judged it", fix)
        return {"none": why}, []
    name, verdict, pictures, still = ([p.strip() for p in value.split("|", 3)] + ["", "", ""])[:4]
    rules.check("judge-name", records.filled(name) and name != "NAME", "the Judge: line names nobody", fix)
    rules.check("judge-other", name.casefold() not in ("self", builder.casefold()),
                f"the Judge: line names {name}, who built it", fix)
    rules.check("judge-verdict", verdict in ("accept", "fix"), f"the Judge: line's verdict is accept or fix, not '{verdict}'", fix)
    rules.check("judge-open", verdict != "fix" or (records.filled(still) and still != "WHAT STAYS OPEN"),
                "the Judge: line says fix and not what stays open", fix)
    paths = [ctx.vc.workflow_path(p.strip().strip("`"), holder) for p in pictures.split(",") if p.strip()]
    rules.check("judge-pictures", paths, "the Judge: line names no picture", fix)
    for path in paths:
        rules.check("judge-picture", path.is_file() and path.stat().st_size, f"Judge: {path.name} is no picture: there is no "
                    "such file, or it is empty", fix)
    return {"name": name, "verdict": verdict, "open": still if verdict == "fix" else ""}, [p.resolve() for p in paths]


def judge(ctx, record, before, brief, latest, rules):
    """{"judge": what the return says of who judged the screen} and the pictures kept, for the brief `before`."""
    import flow_proof
    screen = before.get("screen")
    values = [v for v in flow_proof.said(latest, "Judge") if v != flow_briefs.JUDGE_BLANK] if screen else []
    if not values:  # nobody judging is reminded, never refused; a line that is there is held to the forms
        return {}, []
    fix = (f"make it one line under Evidence in {records.tilde(brief)}: {forms('- ')}, then "
           + ctx.command("accept " + before["id"]))
    if not rules.check("judge-line", len(values) == 1, "the return has more than one Judge: line", fix):
        return {}, []
    said, paths = said_of(ctx, values[0], brief, before["owner"], rules, fix)
    if "none" in said:
        return {"judge": {"screen": screen, **said}}, []
    if rules.lines:
        return {}, []
    kept = [flow_proof.keep(record, brief, path) for path in paths]
    return {"judge": {"screen": screen, **said, "pictures": [str(p) for p in kept]}}, \
        [[str(p), records.sha256_file(p)] for p in kept]


def found(ctx, record, values, holder, rules, fix):
    """The `Judge:` line of a solo findings file, or (None, []) where it has none."""
    if not values or not rules.check("judge-line", len(values) == 1, "the findings file has more than one Judge: line", fix):
        return None, []
    return said_of(ctx, values[0], holder, record.value("Executor"), rules, fix)


def verdict_in(ctx, path):
    """Whether the findings file at `path` has a Judge: line."""
    target = (ctx.cwd / path).resolve()
    values = review.parse(target.read_text(encoding="utf-8"))["judge"] if target.is_file() else []
    return bool(values)


def of_findings(record):
    """(findings file, what it says of the judge) of each round of the review that says it and still stands."""
    return [(e["file"], e["judge"]) for e in review.looked(record) if e.get("judge")]


def in_play(record):
    """Whether this work made a screen, as far as the record says: a build or fix whose user journey changes, or a
    brief that named its screen."""
    return bool(record.work_step()) and record.applies("UX") or any(e.get("screen") for e in record.logged("brief"))


def words(record):
    """{screen, or "" for the findings files: every `judge` said of it, in order}."""
    found = {}
    for event in record.logged("accept"):
        if "judge" in event:
            found.setdefault(event["judge"]["screen"], []).append({**event["judge"], "id": event["id"]})
    for _, said in of_findings(record):
        found.setdefault("", []).append(said)
    return found


def open_fix(record, screen):
    """The `fix` verdict on `screen` ("" for the findings files) that no second verdict has followed, or None."""
    said = words(record)
    named = [j for j in said.get(screen, []) if "name" in j]
    if len(named) != 1 or named[0]["verdict"] != "fix" or screen and any("name" in j for j in said.get("", [])):
        return None
    return named[0]


def second_look(record, number, screen):
    """What `accept` says of a correction that names no judge after a `fix` verdict, or ""."""
    before = open_fix(record, screen)
    if not before or before["id"] == number:
        return ""
    return (f"Reminder: the judge of return {before['id']} said fix and nobody has looked again ({before['open']}). Send the "
            f"correction's pictures to the judge and tell {number}'s owner to write the verdict on its Judge line.")


def unanswered(ctx, record, number, screen, brief):
    """What `accept` says of a return with a screen and no Judge line."""
    return second_look(record, number, screen) or (
        f"Reminder: {NOBODY} ({screen}): return {number} has no Judge: line. To say who did, add one line under Evidence "
        f"in {records.tilde(brief)}: {forms('- ')}, then {ctx.command('accept ' + number)}")


def reminder(ctx, record):
    """The line closing review prints where a screen was not judged, or its correction not looked at again."""
    if not in_play(record):
        return []
    said = words(record)
    again = next(filter(None, (open_fix(record, screen) for screen in said)), None)
    if said and not again:
        return []
    asks = not said and not briefed(record)
    lead = f"The judge of this screen said fix ({again['open']}): get a second look at the correction" if again \
        else IF_ANY if asks else NOBODY
    return [f"{lead}. Film it (python3 ~/.agents/mifal/tools/look.py URL --out FOLDER) and give FOLDER and "
            "~/.agents/skills/team-lead/references/judges.md to a fresh judge, naming the visual judge's brief, and the "
            "motion reviewer's too where motion changed (both names in NAME, the harsher verdict). Then write a findings "
            f"file that holds {review.form(ctx, record)}, and one line, {forms()}"
            + f" (with no screen changed, `Judge: none: {NO_SCREEN}`)" * asks + f"; and run {ctx.command('findings FILE')}"]


def still_open(record):
    """A `fix` that is a screen's last verdict, a second look's too. A findings file speaks after the returns."""
    named = {screen: [j for j in all_ if "name" in j] for screen, all_ in words(record).items()}
    last = [("", named[""][-1])] if named.get("") else [(screen, all_[-1]) for screen, all_ in named.items() if all_]
    return [f"The judge of the screen{f' {screen!r}' if screen else ''} said fix, still open: {said['open']}"
            for screen, said in last if said["verdict"] == "fix"]


def unjudged(record):
    """What the report says first of a screen nobody judged."""
    if not in_play(record):
        return []
    said = words(record)
    if any("name" in j for j in said.get("", [])):
        return []
    accepted = {e["id"] for e in record.logged("accept")}
    said = {**{e["screen"]: [] for e in record.logged("brief") if e.get("screen") and e["id"] in accepted}, **said}
    lines = [NOBODY + f" ({screen})" * bool(screen) + (f": {all_[-1]['none']}" if all_ else "")
             for screen, all_ in said.items() if not any("name" in j for j in all_)
             and not (all_ and all_[-1]["none"].rstrip(".").casefold() == NO_SCREEN)]
    return lines or ([] if said else [NOBODY if briefed(record) else IF_ANY])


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
            again = before and open_fix(record, screens[number])
            heard = words(record)
            somebody = any("name" in j for j in heard.get(screens[number], []) + heard.get("", []))
            lines.append(f"{head} names no judge" + (
                f"; return {again['id']} said fix and nobody has looked again" if again
                else "" if somebody else ": nobody judged it"))
        elif "none" in said:
            lines.append(f"{head} says nobody judged it: {said['none']}")
        else:
            lines.append(f"{head} says {said['name']} judged it: {said['verdict']}"
                         + (f", still open: {said['open']}" if said["open"] else "")
                         + f" ({', '.join(records.tilde(Path(p)) for p in said['pictures'])})")
    for file, said in of_findings(record):
        head = f"Screen, as {Path(file).name} says:"
        lines.append(f"{head} nobody judged it: {said['none']}" if "none" in said else
                     f"{head} {said['name']} judged it: {said['verdict']}"
                     + (f", still open: {said['open']}" if said["open"] else "")
                     + f" ({', '.join(records.tilde(Path(p)) for p in said['pictures'])})")
    return lines
