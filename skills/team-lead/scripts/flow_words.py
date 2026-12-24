"""The human's words: what flow can check of a quote, and how the record and the report speak of it.

An agent can type any quote. When the source is a file flow sees that the file holds the words, never who wrote them;
any other source it cannot see at all. So every line says "as the agent recorded it".
"""
from __future__ import annotations

from pathlib import Path

import flow_record as records

NOTE = "as the agent recorded it"


def heard(ctx, record, quote, source, rules, fix, what):
    """{"quote", "source", "seen"} of the human's words, or a refusal; `what` needs them."""
    words, where = (quote or "").strip(), (source or "").strip()
    rules.check("words-needed", words and where, f"{what} needs the human's own words and where they said them: "
                "--quote and --source", fix)
    rules.check("words-printed", "WORDS" != words and "WHERE" != where and "\n" not in words + where
                and " | " not in where,
                "WORDS and WHERE stand for what was said and where, one line each", fix)
    rules.stop()
    cited = (ctx.cwd / where.split("#", 1)[0]).resolve()
    rules.check("words-record", cited != record.path, "--source names the record itself; cite where the human said it",
                fix)
    seen = cited.is_file()
    if seen:
        anchor = where.partition("#")[2]
        where = str(cited) + (f"#{anchor}" if anchor else "")
        rules.check("words-source", holds(ctx, words, cited), f"{records.tilde(cited)} does not hold the words "
                    f"{words[:60]!r}", fix)
    rules.stop()
    return {"quote": words, "source": where, "seen": seen}


def holds(ctx, words, path):
    try:
        return ctx.vc.quote_in(words, ctx.vc.regular_text(Path(path)))
    except (OSError, UnicodeError):
        return False


def verify(ctx, said, rules):
    """A source file still holds the words at every later gate."""
    if said and said["seen"]:
        path = said["source"].split("#", 1)[0]
        rules.check("words-kept", holds(ctx, said["quote"], path), f"{records.tilde(path)} no longer holds the words "
                    f"{said['quote'][:60]!r}", "restore that file")


def shown(said):
    return f"\"{said['quote'].strip(chr(34))}\" | {records.tilde(said['source'])} ({NOTE}" \
        + ("; that file holds the words)" if said["seen"] else ")")


def lines(record):
    """The report's lines for every place where the human's words, or the agent's change of path, decided."""
    found = []
    for value in record.values("Cut"):
        steps, _, rest = value.partition(" | ")
        quote, _, source = rest.rpartition(" | ")
        seen = holds(record.ctx, quote, record.ctx.cwd / source.split("#", 1)[0])
        found.append(f"Cut by the human: {steps}: {shown({'quote': quote, 'source': source, 'seen': seen})}")
    for step, entry in record.evidence().items():
        if step == "grilling":
            continue
        entry = entry.get("grilled") or entry
        if entry.get("words"):
            found.append(f"The human at {step}: {shown(entry['words'])}")
        elif entry.get("form") == "quote":
            quote, _, source = entry["covers"].removeprefix("human: ").rpartition(" | ")
            found.append(f"The human at {step}: "
                         + shown({"quote": quote, "source": source, "seen": bool(entry.get("said"))}))
    for event in record.events():
        if event.get("event") == "back":
            found.append(f"Went back to {event['to']}: {event['reason']}")
        elif event.get("event") == "route":
            found.append(f"The route changed from {event['from']} to {event['to']}: {event['reason']}"
                         + (f"; the human's cut of {', '.join(event['uncut'])} was said on the {event['from']} route and "
                            "dropped" if event.get("uncut") else ""))
    return found
