"""A brief with a screen: the bodies it adds to that brief alone, and who judged the screens a build finishes."""
from __future__ import annotations

import re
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
NO_REASON, SELF_ONLY = "no reason given", "self-review only"
SELF = {"self", "self-review", "self review"}
# What a worker may put round a word without changing it.
DRESS = " `-–—."
# However a line says that nobody judged, it is never refused.
UNJUDGED = re.compile(r"[\W_]*(?:none|nobody|no[ -]one|not[ -]judged|unjudged|n/a)(?![^\W_])", re.I)
SELF_FIRST = re.compile(r"[\W_]*self(?![^\W_])", re.I)


def forms(dash="", screen=""):
    head = f"Judge ({screen})" if screen else "Judge"
    return ", or ".join(f"`{dash}{head}: {f}`" for f in FORMS)


def screens(record):
    """The screens the briefs named."""
    return list(dict.fromkeys(e["screen"] for e in record.logged("brief") if e.get("screen")))


def quoted(names):
    return ", ".join(f"'{name}'" for name in names)


def stands(verdicts):
    """The last verdict that names a judge, or None."""
    return next((v for v in reversed(verdicts) if "name" in v), None)


def fix_stands(verdicts):
    last = stands(verdicts)
    return last if last and last["verdict"] == "fix" else None


def open_fix(verdicts):
    """A standing `fix` that no second look has followed, or None."""
    named = [v for v in verdicts if "name" in v]
    fresh = named[-1:] and named[-1]["verdict"] == "fix" and (len(named) == 1 or named[-2]["verdict"] != "fix")
    return named[-1] if fresh else None


def unheard(verdicts):
    """Whether nothing said of a screen is a verdict or a reason why there is none."""
    return not stands(verdicts) and (not verdicts or verdicts[-1].get("owed", False))


def briefed(record):
    return any(e.get("screen") for e in record.logged("brief"))


def owed(record):
    """What the review's evidence text says of the Judge line while a screen has none."""
    if not in_play(record):
        return ""
    waiting = [screen for screen, verdicts in by_screen(record).items() if unheard(verdicts)]
    if not waiting:
        return ""
    if len(screens(record)) > 1:
        return f" For the screens {quoted(filter(None, waiting))}, a findings file says who judged each, one line a screen: " \
               f"{forms(screen='SCREEN')}."
    if briefed(record):
        return f" For the screen, a findings file says who judged it: {forms()}."
    return f" If a screen changed, a findings file says who judged it: {forms()}, or `Judge: none: {NO_SCREEN}`."


def judged(record):
    """Whether somebody is already on record as a screen's judge. Why nobody did counts for that screen alone."""
    return any(map(stands, words(record).values()))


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
    before = fix_stands(words(record).get(screen, []))
    if before:
        lines.append(f"The judge of {before['by']} said fix: {before['open']}. Get a second look at your correction "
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


def why_nobody(value):
    """What follows the words of a line that says nobody judged, or "" for no reason; None where it says no such thing."""
    if "|" in value:
        return None
    if value.strip(DRESS) == flow_briefs.JUDGE_BLANK.strip(DRESS):
        return ""
    found = UNJUDGED.match(value)
    if not found:
        return None
    why = value[found.end():].strip().lstrip(" `-–—:,.;)]").strip()
    opened = value.lstrip(" -–—")[:1]
    closing = {"(": ")", "[": "]", "`": "`"}.get(opened)
    if closing and why.rstrip(" .").endswith(closing):
        why = why.rstrip(" .")[:-1]
    if why[:1] + why[-1:] in ("()", "[]"):
        why = why[1:-1]
    return why if records.filled(why) and why.strip(DRESS) not in ("", "WHY") else ""


def names_builder(name, builder):
    # "agent" is the id of a solo worker that named none, and a word any judge's name may hold.
    if builder.casefold() == "agent":
        return name.casefold() == "agent"
    return bool(re.search(rf"(?<![\w-]){re.escape(builder)}(?![\w-])", name, re.I))


def said_of(ctx, value, holder, builder, rules, fix):
    """(what a `Judge:` value says, its pictures), held to the forms; `holder` is the file that says it."""
    why = why_nobody(value)
    if why is not None:
        return ({"none": why} if why else {"none": NO_REASON, "owed": True}), []
    name, verdict, pictures, still = ([p.strip() for p in value.split("|", 3)] + ["", "", ""])[:4]
    rules.check("judge-name", records.filled(name) and name != "NAME", "the Judge: line names nobody", fix)
    names = {n.strip(" `.") for n in re.split(r",|&|\+|\band\b", name.casefold())} - {""}
    if SELF_FIRST.match(name):
        return {"none": SELF_ONLY, "owed": True}, []
    rules.check("judge-other", not SELF & names and not names_builder(name, builder),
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
    # Beside a verdict, a line that says nobody judged is what was not taken out.
    values = [v for v in values if why_nobody(v) is None] or values[-1:]
    fix = (f"make it one line under Evidence in {records.tilde(brief)}: {forms('- ')}, then "
           + ctx.command("accept " + before["id"]))
    if not rules.check("judge-line", len(values) == 1, "the return has more than one Judge: line", fix):
        return {}, []
    said, paths = said_of(ctx, values[0], brief, before["owner"], rules, fix)
    if "none" in said:
        return {"judge": {"screen": screen, **said}}, []
    if rules.lines:
        return {}, []
    kept = [flow_proof.keep(record, brief, path, copy=True) for path in paths]
    return {"judge": {"screen": screen, **said, "pictures": [str(p) for p in kept]}}, \
        [[str(p), records.sha256_file(p)] for p in kept]


def split(line, known):
    """(the screen a findings line names or "", what it says)"""
    for name in sorted(known, key=len, reverse=True):
        found = re.match(rf"(?:- )?Judge\s*\(\s*{re.escape(name)}\s*\)\s*:(.*)", line, re.I)
        if found:
            return name, found[1].strip()
    found = re.match(r"(?:- )?Judge\s*(?:\((.*?)\))?\s*:(.*)", line, re.I)
    return (found[1] or "").strip(), found[2].strip()


def found(ctx, record, lines, holder, rules, fix):
    """(what it says, its pictures) for each `Judge` line of a findings file."""
    known = screens(record)
    several = len(known) > 1
    fix = f"write {forms(screen='SCREEN' if several else '')}, or take the Judge: line out, then {fix}"
    out = {}
    # Verdicts first: a line that says nobody judged only fills where none stands, and is never refused.
    for name, value in sorted((split(line, known) for line in lines), key=lambda one: why_nobody(one[1]) is not None):
        nobody = why_nobody(value) is not None
        if known and (name not in known if name else several and not nobody):
            which = f"the Judge: line names '{name}', which is no screen" if name else "the Judge: line names no screen"
            rules.check("judge-screen", nobody, f"{which}; the screens are {quoted(known)}", fix)
            continue
        name = name or (known[0] if len(known) == 1 else "")
        of = f" for '{name}'" if name else ""
        if nobody and name in out:
            continue
        if rules.check("judge-line", name not in out, f"the findings file has more than one Judge: line{of}", fix):
            said, paths = said_of(ctx, value, holder, record.value("Executor"), rules, fix)
            out[name] = ({**said, **({"screen": name} if name else {})}, paths)
    return list(out.values())


def verdict_in(ctx, path):
    """Whether the findings file at `path` has a Judge: line."""
    target = (ctx.cwd / path).resolve()
    return target.is_file() and bool(review.parse(target.read_text(encoding="utf-8"))["judge"])


def lines_of(event):
    """What a findings event says of screens; earlier releases logged one verdict, not a list."""
    said = event.get("judge", [])
    return said if isinstance(said, list) else [said]


def in_play(record):
    """Whether this work made a screen, as far as the record says: a build or fix whose user journey changes, or a
    brief that named its screen."""
    return bool(record.work_step()) and record.applies("UX") or any(e.get("screen") for e in record.logged("brief"))


def words(record):
    """{screen: every verdict on it, from returns and findings files, in the order recorded}.

    A findings verdict without a screen is from an earlier release, or from before any brief named one: it is of the
    screens briefed until then, or where there were none, of all of them. "" only where no brief names a screen."""
    known, rounds = screens(record), review.looked(record)
    found, earlier = {}, {}
    for event in record.events():
        if event.get("event") == "brief" and event.get("screen"):
            earlier[event["screen"]] = None
        if event.get("event") == "accept" and "judge" in event:
            said = [{**event["judge"], "by": f"return {event['id']}", "id": event["id"]}]
        elif event in rounds:
            said = [{**one, "by": "the review's findings"} for one in
                    sorted(lines_of(event), key=lambda one: "screen" in one)]
        else:
            continue
        for one in said:
            for screen in [one["screen"]] if one.get("screen") else earlier or known or [""]:
                found.setdefault(screen, []).append(one)
    return found


def by_screen(record):
    """words(), with every screen an accepted return finished, whether or not anything is said of it."""
    accepted = {e["id"] for e in record.logged("accept")}
    said = {e["screen"]: [] for e in record.logged("brief") if e.get("screen") and e["id"] in accepted}
    said.update(words(record))
    return said or {"": []}


def second_look(record, number, screen):
    """What `accept` says of a correction that names no judge while a `fix` stands, or ""."""
    before = fix_stands(words(record).get(screen, []))
    if not before or before.get("id") == number:
        return ""
    return (f"Reminder: the judge of {before['by']} said fix and nobody has looked again ({before['open']}). Send the "
            f"correction's pictures to the judge and tell {number}'s owner to write the verdict on its Judge line.")


def unanswered(ctx, record, number, screen, brief, said):
    """What `accept` says of a return with a screen and no verdict or reason; `said` is its Judge line, if any."""
    what, how_to = (f"says {said['none']}", "make its Judge line") if said else \
        ("has no Judge: line", "add one line under Evidence")
    return second_look(record, number, screen) or (
        f"Reminder: {NOBODY} ({screen}): return {number} {what}. To say who did, {how_to} "
        f"in {records.tilde(brief)}: {forms('- ')}, then {ctx.command('accept ' + number)}")


def reminder(ctx, record):
    """The line closing review prints of each screen that is unjudged, or told fix and not looked at again."""
    if not in_play(record):
        return []
    said = by_screen(record)
    pending = [(screen, open_fix(verdicts)) for screen, verdicts in said.items() if open_fix(verdicts) or unheard(verdicts)]
    if not pending:
        return []
    known = screens(record)
    naming = len(known) > 1 or not known and any(screen for screen, _ in pending)
    asks = not briefed(record) and not any(fix for _, fix in pending)

    def told(screen, fix):
        which = f"the screen '{screen}'" if naming and screen else "this screen"
        if fix:
            return f"the judge of {which} said fix ({fix['open']}): get a second look at the correction"
        return IF_ANY if asks else f"nobody judged the look of {which}"

    lead = "; ".join(told(screen, fix) for screen, fix in pending)
    if naming:
        lines = ", ".join(f"`Judge ({screen}): {FORMS[0]}`" for screen, _ in pending if screen)
        answer = f"and one line for each screen, {lines} (after the colon, `{FORMS[1]}` or `{FORMS[2]}` in its place)"
    else:
        answer = f"and one line, {forms()}" + f" (with no screen changed, `Judge: none: {NO_SCREEN}`)" * asks
    return [f"{lead[0].upper()}{lead[1:]}. Film it (python3 ~/.agents/mifal/tools/look.py URL --out FOLDER) and give "
            "FOLDER and ~/.agents/skills/team-lead/references/judges.md to a fresh judge, naming the visual judge's brief, "
            "and the motion reviewer's too where motion changed (both names in NAME, the harsher verdict). Then write a "
            f"findings file that holds {review.form(ctx, record)}, {answer}; and run {ctx.command('findings FILE')}"]


def still_open(record):
    """A `fix` that is a screen's last verdict, a second look's too."""
    return [f"The judge of the screen{f' {screen!r}' if screen else ''} said fix, still open: {said['open']}"
            for screen, said in ((s, fix_stands(v)) for s, v in words(record).items()) if said]


def unjudged(record):
    """What the report says first of a screen nobody judged."""
    if not in_play(record):
        return []
    lines = []
    for screen, verdicts in by_screen(record).items():
        why = verdicts[-1].get("none", "") if verdicts else ""
        if stands(verdicts) or why.rstrip(".").casefold() == NO_SCREEN:
            continue
        head = IF_ANY if not verdicts and not briefed(record) else NOBODY
        lines.append(head + f" ({screen})" * bool(screen) + (f": {why}" if why else ""))
    return lines


def same_work(one, other):
    """Whether two accepted returns are of one ticket or, without tickets, one task and its corrections."""
    if one.get("ticket") or other.get("ticket"):
        return one.get("ticket") == other.get("ticket")
    return one["id"].partition(".")[0] == other["id"].partition(".")[0]


def report_lines(record):
    """What each accepted return with a screen says of its judge."""
    briefs = {e["id"]: e["screen"] for e in record.logged("brief") if e.get("screen")}
    latest = {e["id"]: e for e in record.logged("accept") if e["id"] in briefs}
    heard, lines = words(record), []
    standing = [v for v in map(fix_stands, heard.values()) if v]
    for number, event in latest.items():
        before = [n for n, e in latest.items() if same_work(e, event)]
        before = before[:before.index(number)]
        said, head = event.get("judge"), f"Screen, {briefs[number]}: return {number}" \
            + (f", made after {before[-1]} for the same work," if before else "")
        if said is None:
            verdicts = heard.get(briefs[number], [])
            again = fix_stands(verdicts) if before else None
            lines.append(f"{head} names no judge" + (
                f"; {again['by']} said fix and nobody has looked again" if again
                else "" if stands(verdicts) else ": nobody judged it"))
        elif "none" in said:
            lines.append(f"{head} says nobody judged it: {said['none']}")
        else:
            lines.append(f"{head} says {verdict_said(said, standing)}")
    for event in review.looked(record):
        for said in lines_of(event):
            screen = f", {said['screen']}," if len(screens(record)) > 1 and said.get("screen") else ","
            head = f"Screen{screen} as {Path(event['file']).name} says:"
            lines.append(f"{head} nobody judged it: {said['none']}" if "none" in said else f"{head} {verdict_said(said, standing)}")
    return lines


def verdict_said(said, standing):
    # A fix that a later verdict ended is told as it was said, and not as open.
    still = said["open"] and any(all(now.get(key) == value for key, value in said.items()) for now in standing)
    return (f"{said['name']} judged it: {said['verdict']}" + (f", still open: {said['open']}" if still else "")
            + f" ({', '.join(records.tilde(Path(p)) for p in said['pictures'])})")
