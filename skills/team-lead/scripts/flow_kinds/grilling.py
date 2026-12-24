"""Grilling: an accepted plan, the human's confirmation of a shared understanding, a solo list of decisions settled
while nobody could answer, or a stated request."""
from __future__ import annotations

import re
from pathlib import Path

import flow_record as records

NAME = "grilling"
UNSETTLED = "interview: not settled yet"
# The routes whose record carries a Grilling line before anything is settled.
ROUTES = ("build", "plan")
# The routes whose skill keeps the human in the interview: no griller and no agent answers for them.
HUMAN_SIDE = ("triage", "wayfinder")
FLAGS = ("plan", "quote", "source", "self_settled", "away", "stated", "no_grill")
FORMS = ["--plan FILE", "--quote WORDS --source WHERE", "--self-settled FILE --away WHY"]
SMALL = "--stated WORDS --source WHERE"


def add_arguments(parser):
    parser.add_argument("--plan", help="grilling: an accepted plan with its Griller: or Human-grilled: line")
    parser.add_argument("--quote", help="grilling: the human's own words confirming a shared understanding")
    parser.add_argument("--self-settled",
                        help="grilling, solo only, with --away: a file of decisions, each with its cost")
    parser.add_argument("--away", help="grilling: why nobody could answer the interview; triage recommend: why nobody "
                                       "could direct, and the issue then stays needs-triage")
    parser.add_argument("--stated", help="grilling, small build: the request's words stating the behaviour")
    parser.add_argument("--no-grill", help="triage: why the issue needs no interview")
    parser.add_argument("--source", help="where --quote or --stated was said: a file, or the place in words")


def hint(ctx, record):
    if record.route() in HUMAN_SIDE:
        fog = ("If no fog came up, the way is clear and no map is needed: stop and ask the human how to go on; "
               "`route` changes this record to a build, `stop` closes it. ") * (record.current()[0] == "frontier")
        skip = '; or, when the issue leaves nothing to ask, --no-grill "WHY"' * (record.route() == "triage")
        return (fog + "the human's own answers (--quote \"WORDS\" --source WHERE). With nobody here, leave your questions "
                "under '## Waiting on you' in the record and stop" + skip, '--quote "WORDS" --source WHERE')
    both = " (grilling and domain-modeling read, with a griller too)" * in_repository(record)
    owed = (f"the interview{both}: ask in rounds until the human confirms a shared understanding, in their words (--quote "
            "\"WORDS\" --source WHERE); or an accepted plan (--plan FILE)")
    if is_team(record.path):
        return owed, "--plan FILE"
    return (owed + "; or, solo with nobody to answer, your decisions (--self-settled FILE --away \"WHY\", a line each: "
            "- decision | source: X | cost: Y | reversible: yes)", "--quote \"WORDS\" --source WHERE")


def commands(ctx, record):
    owed, flags = hint(ctx, record)
    step = step_of(record)
    unread = [name for name in reads(record, "quote") if name not in record.read_names()]
    ways = ["Next: " + ctx.command(f"load {unread[0]}" if unread else f"done {step} {flags}")]
    if record.route() in HUMAN_SIDE:
        return owed, ways + ["or, with nothing to ask: " + ctx.command(f'done {step} --no-grill "WHY"')] \
            * bool(unread and record.route() == "triage")
    if is_team(record.path):
        return owed, ["Next: " + ctx.command(f"done {step} {flags}")]
    return owed, [*ways,
                  "or, with an accepted plan: " + ctx.command(f"done {step} --plan FILE")]


def check_decisions(text, rules, fix):
    """A self-settled file holds when each decision has a source or reason, its cost and `reversible: yes`."""
    written = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    body = [line for line in written if line.startswith("- ")]
    stray = next((line for line in written if line not in body), "")
    rules.check("settled-stray", not stray, f"'{stray.strip()[:40]}' is no '- decision | ...' line, so it is unjudged",
                fix)
    rules.check("settled-empty", bool(body),
                "the self-settled file holds no '- decision | source: ... | cost: ... | reversible: yes' line", fix)
    for line in body:
        parts = {}
        for part in line[2:].split("|")[1:]:
            key, _, value = part.partition(":")
            parts[key.strip().lower()] = value.strip()
        name = line[2:].split("|")[0].strip()[:40]
        missing = [k for k in ("cost", "reversible") if not parts.get(k)]
        if not (parts.get("source") or parts.get("reason")):
            missing.insert(0, "source or reason")
        rules.check("settled-field", not missing, f"decision '{name}' has no {', '.join(missing)}", fix)
        reversible = parts.get("reversible", "yes").lower()
        rules.check("settled-word", reversible in ("yes", "no"),
                    f"decision '{name}' needs 'reversible: yes' or 'reversible: no'", fix)
        rules.check("settled-hard", reversible != "no",
                    f"decision '{name}' is hard to reverse, so a griller or the human decides it",
                    "use --plan FILE or --quote WORDS --source WHERE")


def step_of(record):
    """The step this route's interview closes: grilling on a build, resolve on a plan."""
    step, row = record.current()
    return step if row and row.evidence == NAME else NAME


def in_repository(record):
    """Whether this build or plan is about a Git repository, where Matt's interview is grill-with-docs."""
    return record.route() in ROUTES and bool(record.at_start().get("common"))


def has_griller(ctx, plan):
    """Whether an agent grilled this plan; a Human-grilled: line speaks of an interview held before this record."""
    try:
        return bool(re.search(r"(?mi)^Griller:[ \t]*\S", ctx.vc.regular_text((ctx.cwd / plan).resolve())))
    except (OSError, UnicodeError):
        return False


def reads(record, form):
    """The bodies an interview is held by: grill-with-docs calls both. grill-me, for work outside a repository, calls
    grilling alone, and so does an agent that settles its own decisions, which is no interview."""
    both = record.route() in HUMAN_SIDE or in_repository(record) and form != "self_settled"
    return ("grilling", "domain-modeling") if both else ("grilling",)


def owe_reads(ctx, record, rules, form="quote"):
    """No interview closes with its procedure unread."""
    for name in reads(record, form):
        rules.check("grilling-read", name in record.read_names(),
                    f"step {record.current()[0]} needs the read of {name}", ctx.command(f"load {name}"))


def is_team(path):
    return path.name == "state.md"


def settle_line(record):
    """The Grilling line after evidence was taken back or a step was cut: that of the last interview still closed."""
    still = [e.get("grilled") or e for e in record.evidence().values()]
    lines = [e["covers"] for e in still if e and e.get("kind") == NAME and e.get("form") != "none"]
    if lines:
        record.set("Grilling", lines[-1])
    elif record.route() in ROUTES and not any(row.evidence == NAME and record.is_cut(row.step)
                                              for row in record.steps()):
        record.set("Grilling", UNSETTLED)
    else:
        record.unset("Grilling")


def undo(ctx, record, entry):
    settle_line(record)


def closed_by(ctx, value):
    """The step that wrote this Grilling line."""
    record = ctx.record()
    return next((step for step, entry in (record.evidence() if record else {}).items()
                 if (entry.get("grilled") or entry).get("covers") == value), NAME)


def line_errors(ctx, path, value):
    """Judge `self-settled:` and `human:` Grilling values; None for any other form."""
    vc = ctx.vc
    settled = re.fullmatch(r"self-settled:\s*sha256:[0-9a-f]{64}\s*\|\s*(.+)", value, re.I)
    human = re.fullmatch(r"human:\s*(.*)", value, re.I)
    rules = records.Rules()
    if settled:
        rules.check("settled-team", not is_team(path), "self-settled grilling is a solo record's",
                    "use --plan FILE or --quote WORDS --source WHERE")
        fix = ctx.command(f"done {closed_by(ctx, value)} --self-settled FILE --away \"WHY\"")
        target = vc.workflow_path(settled.group(1).strip(), path)
        try:
            check_decisions(vc.regular_text(target), rules, fix)
        except (OSError, UnicodeError) as e:
            rules.check("settled-read", False, f"the self-settled file is unavailable ({e})", fix)
        return rules.lines
    if human:
        fix = ctx.command(f'done {closed_by(ctx, value)} --quote "WORDS" --source WHERE')
        said = human.group(1)
        if not rules.check("human-form", vc.quote_has_source(said),
                           "grilling needs the human's words and where they said them", fix):
            return rules.lines
        quote, _, source = said.strip().rpartition(" | ")
        rules.check("human-record", vc.workflow_path(source.split("#", 1)[0].strip(), path).resolve() != path.resolve(),
                    "--source names the record itself; cite where the human said it", fix)
        problem = vc.cut_source_problem(quote, source, path, vc.regular_text, "Grilling")
        rules.check("human-source", not problem, problem, fix)
        return rules.lines
    return None


def collect(ctx, record, args, rules):
    if record.route() in HUMAN_SIDE:
        return collect_human(ctx, record, args, rules)
    rules.check("no-grill-triage", args.no_grill is None, "--no-grill is a triage's; here the design is settled",
                ctx.command(f"done {step_of(record)} --plan FILE"))
    chosen = [n for n in ("plan", "quote", "self_settled", "stated") if getattr(args, n) is not None]
    step = step_of(record)
    settle = ctx.command(f"done {step} --self-settled FILE --away \"WHY\"")
    forms = FORMS + [SMALL] * (record.branch() == "no")
    rules.check("grilling-one", len(chosen) == 1,
                f"grilling needs exactly one of {', '.join(forms[:-1])} or {forms[-1]}",
                ctx.command(f"done {step} --plan FILE"))
    settled = chosen[0:1] == ["self_settled"]
    rules.check("grilling-away", settled or args.away is None, "--away goes with --self-settled", settle)
    rules.check("settled-away", not settled or (records.filled(args.away) and "\n" not in args.away),
                "--self-settled needs --away with why nobody can answer; when the human can, interview them", settle)
    if chosen[0:1] in (["quote"], ["self_settled"]) or \
            chosen == ["plan"] and in_repository(record) and has_griller(ctx, args.plan):
        owe_reads(ctx, record, rules, chosen[0])
    rules.stop()
    return {**close(ctx, record, chosen[0], getattr(args, chosen[0]), args.source, rules), "away": args.away}


def collect_human(ctx, record, args, rules):
    """Triage and wayfinder interview the human: their words, or on a triage why there was nothing to ask."""
    step = step_of(record)
    fix = ctx.command(f'done {step} --quote "WORDS" --source WHERE')
    if args.no_grill is not None and record.route() == "triage":
        rules.check("no-grill-why", records.filled(args.no_grill) and "\n" not in args.no_grill and
                    all(getattr(args, n) is None for n in FLAGS if n != "no_grill"),
                    "--no-grill goes alone and needs your reason", ctx.command(f'done {step} --no-grill "WHY"'))
        rules.stop()
        return {"kind": NAME, "form": "none", "files": [], "said": None, "covers": args.no_grill.strip(),
                "tell": [f"{step}: no interview, as the agent judged: {args.no_grill.strip()}"]}
    others = [n for n in ("plan", "self_settled", "away", "stated", "no_grill") if getattr(args, n) is not None]
    rules.check("human-side", args.quote is not None and not others,
                f"on a {record.route()} the answers at {step} are the human's: --quote and --source only", fix)
    owe_reads(ctx, record, rules)
    rules.stop()
    return close(ctx, record, "quote", args.quote, args.source, rules)


def close(ctx, record, name, value, source, rules, fix=None):
    """Write the Grilling line for one form and return its log entry; `fix` is the command that called."""
    def command(rest):
        return fix or ctx.command(f"done {step_of(record)} " + rest)

    flag = "--" + name.replace("_", "-")
    rules.check("grilling-empty", bool(value.strip()) and "\n" not in value, f"{flag} is empty",
                command(f"{flag} " + ("FILE" if name in ("plan", "self_settled") else '"WORDS" --source WHERE')))
    needs_source = name in ("quote", "stated")
    rules.check("grilling-source", not needs_source or (source or "").strip(), f"{flag} needs --source",
                command(f'{flag} "WORDS" --source WHERE'))
    rules.check("placeholder", not needs_source or (value.strip() != "WORDS" and (source or "").strip() != "WHERE"),
                "WORDS and WHERE stand for what was said and where", command(f'{flag} "WORDS" --source WHERE'))
    rules.stop()
    files = []
    said = None
    if name == "stated":
        again = records.START_EXAMPLE + ' --single WHY --stated "WORDS" --source WHERE'
        rules.check("stated-single", record.branch() == "no", "--stated is for a small build, which start declares",
                    ctx.command('stop --reason "WHY"') + ", then "
                    + (f"{ctx.prog} {again} --record NEW-PATH" if ctx.named else ctx.command(again))
                    + "; or, to interview the human: " + ctx.command('done grilling --quote "WORDS" --source WHERE'))
    if name == "self_settled":
        rules.check("settled-team", not is_team(record.path), "self-settled grilling is a solo record's",
                    command("--plan FILE"))
    if needs_source:
        cited = (ctx.cwd / source.strip().split("#", 1)[0]).resolve()
        rules.check("human-record", cited != record.path, "--source names the record itself; cite where it was said",
                    command(f'{flag} "WORDS" --source WHERE'))
    rules.stop()
    if name in ("plan", "self_settled"):
        target = (ctx.cwd / value).resolve()
        rules.check("grilling-file", target.is_file() and target.stat().st_size > 0 and "|" not in str(target),
                    f"{records.tilde(target)} is not a non-empty file", command(f"{flag} FILE"))
        rules.stop()
        digest = records.sha256_file(target)
        files = [[str(target), digest]]
        line = f"{'accepted' if name == 'plan' else 'self-settled'}: sha256:{digest} | {target}"
    else:
        where = source.strip()
        cited = ctx.cwd / where.split("#", 1)[0]
        if cited.is_file():
            where = str(cited.resolve())
            said = [value.strip(), where]
            check_said(ctx, said, rules, command(f'{flag} "WORDS" --source WHERE'))
        line = f"{'human' if name == 'quote' else 'n/a: stated'}: {value.strip()} | {where}"
    record.set("Grilling", line)
    return {"kind": NAME, "form": name, "files": files, "said": said, "covers": line}


def check_said(ctx, said, rules, fix):
    """The quoted words are in the source file, whatever its path looks like."""
    words, source = said
    try:
        held = ctx.vc.quote_in(words, ctx.vc.regular_text(Path(source.split("#", 1)[0])))
    except (OSError, UnicodeError):
        held = False
    rules.check("human-source", held, f"Grilling source {source} does not contain the quote {words[:60]!r}", fix)


def verify(ctx, record, entry, rules):
    if entry["form"] == "none":
        return
    form = {"plan": "accepted:", "quote": "human:", "self_settled": "self-settled:", "stated": "n/a: stated:"}
    rules.check("grilling-line", record.value("Grilling").lower().startswith(form[entry["form"]]),
                "the Grilling line no longer matches the evidence that closed grilling",
                f"restore 'Grilling: {entry.get('covers', '')}'")
    if entry.get("said"):
        check_said(ctx, entry["said"], rules, "restore the source file, or " + ctx.command())
