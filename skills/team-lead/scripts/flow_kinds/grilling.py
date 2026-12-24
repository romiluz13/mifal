"""Grilling: an accepted plan, the human's confirmation of a shared understanding, a solo list of decisions settled
while nobody could answer, or a stated request."""
from __future__ import annotations

import re
from pathlib import Path

import flow_record as records

NAME = "grilling"
FLAGS = ("plan", "quote", "source", "self_settled", "away", "stated")
FORMS = ["--plan FILE", "--quote WORDS --source WHERE", "--self-settled FILE --away WHY"]
SMALL = "--stated WORDS --source WHERE"


def add_arguments(parser):
    parser.add_argument("--plan", help="grilling: an accepted plan with its Griller: or Human-grilled: line")
    parser.add_argument("--quote", help="grilling: the human's own words confirming a shared understanding")
    parser.add_argument("--self-settled",
                        help="grilling, solo only, with --away: a file of decisions, each with its cost")
    parser.add_argument("--away", help="grilling: why nobody could answer the interview")
    parser.add_argument("--stated", help="grilling, small build: the request's words stating the behaviour")
    parser.add_argument("--source", help="where --quote or --stated was said: a file, or the place in words")


def hint(ctx, record):
    owed = ("the interview: ask in rounds until the human confirms a shared understanding, in their words (--quote "
            "\"WORDS\" --source WHERE); or an accepted plan (--plan FILE)")
    if is_team(record.path):
        return owed, "--plan FILE"
    return (owed + "; or, solo with nobody to answer, your decisions (--self-settled FILE --away \"WHY\", a line each: "
            "- decision | source: X | cost: Y | reversible: yes)", "--quote \"WORDS\" --source WHERE")


def commands(ctx, record):
    owed, flags = hint(ctx, record)
    if is_team(record.path):
        return owed, ["Next: " + ctx.command(f"done grilling {flags}")]
    unread = "grilling" not in record.read_names()
    return owed, ["Next: " + ctx.command("load grilling" if unread else f"done grilling {flags}"),
                  "or, with an accepted plan: " + ctx.command("done grilling --plan FILE")]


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


def is_team(path):
    return path.name == "state.md"


def line_errors(ctx, path, value):
    """Judge `self-settled:` and `human:` Grilling values; None for any other form."""
    vc = ctx.vc
    settled = re.fullmatch(r"self-settled:\s*sha256:[0-9a-f]{64}\s*\|\s*(.+)", value, re.I)
    human = re.fullmatch(r"human:\s*(.*)", value, re.I)
    rules = records.Rules()
    if settled:
        rules.check("settled-team", not is_team(path), "self-settled grilling is a solo record's",
                    "use --plan FILE or --quote WORDS --source WHERE")
        fix = ctx.command("done grilling --self-settled FILE --away \"WHY\"")
        target = vc.workflow_path(settled.group(1).strip(), path)
        try:
            check_decisions(vc.regular_text(target), rules, fix)
        except (OSError, UnicodeError) as e:
            rules.check("settled-read", False, f"the self-settled file is unavailable ({e})", fix)
        return rules.lines
    if human:
        fix = ctx.command('done grilling --quote "WORDS" --source WHERE')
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
    chosen = [n for n in ("plan", "quote", "self_settled", "stated") if getattr(args, n) is not None]
    forms = FORMS + [SMALL] * (record.branch() == "no")
    rules.check("grilling-one", len(chosen) == 1,
                f"grilling needs exactly one of {', '.join(forms[:-1])} or {forms[-1]}",
                ctx.command("done grilling --plan FILE"))
    settled = chosen[0:1] == ["self_settled"]
    rules.check("grilling-away", settled or args.away is None, "--away goes with --self-settled",
                ctx.command("done grilling --self-settled FILE --away \"WHY\""))
    rules.check("settled-away", not settled or (records.filled(args.away) and "\n" not in args.away),
                "--self-settled needs --away with why nobody can answer; when the human can, interview them",
                ctx.command("done grilling --self-settled FILE --away \"WHY\""))
    rules.check("grilling-read", chosen[0:1] not in (["quote"], ["self_settled"]) or "grilling" in record.read_names(),
                "step grilling needs the read of grilling", ctx.command("load grilling"))
    rules.stop()
    return {**close(ctx, record, chosen[0], getattr(args, chosen[0]), args.source, rules), "away": args.away}


def close(ctx, record, name, value, source, rules, fix=None):
    """Write the Grilling line for one form and return its log entry; `fix` is the command that called."""
    def command(rest):
        return fix or ctx.command("done grilling " + rest)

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
    form = {"plan": "accepted:", "quote": "human:", "self_settled": "self-settled:", "stated": "n/a: stated:"}
    rules.check("grilling-line", record.value("Grilling").lower().startswith(form[entry["form"]]),
                "the Grilling line no longer matches the evidence that closed grilling",
                f"restore 'Grilling: {entry.get('covers', '')}'")
    if entry.get("said"):
        check_said(ctx, entry["said"], rules, "restore the source file, or " + ctx.command())
