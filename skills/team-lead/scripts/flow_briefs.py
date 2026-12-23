"""The text of a brief: a role template, the record's lines and a receipt ready to fill in.

Stdlib only and imports nothing of flow: the Herdr adapter loads this file alone for the receipt part.
"""
from __future__ import annotations

import re
import string

FORM = "## Return — your receipt"
RESULT = "<what changed, with commit, path or digest; first, your premortem and what became of it>"
# phase is also the word a start Check names for the role, except the griller, whose bodies belong to grilling.
ROLES = {
    "implementer": {"route": "build", "phase": "implement", "step": "implement", "latitude": "own",
                    "kind": "implement", "skills": ("implement", "tdd", "code-review"),
                    "gate": "every Done means claim has passing evidence at your final commit"},
    "reviewer": {"route": "review", "phase": "review", "step": "review", "latitude": "look", "kind": "review",
                 "skills": ("code-review",), "gate": "every finding is filed and coverage is stated"},
    "griller": {"route": "plan", "phase": "resolve", "step": "grilling", "latitude": "look", "kind": "review",
                "skills": ("grill-with-docs", "grilling", "domain-modeling"), "gate": "the frontier is empty"},
    "researcher": {"route": "research", "phase": "investigate", "step": "investigate", "latitude": "look",
                   "kind": "research", "skills": ("research",), "gate": "the question is answered with sources"},
}
BINDING = ("Plan path: <the plan you grilled>", "Design digest: sha256:<what design-digest prints>",
           "Frontier: <empty, when no question is left>")


def receipt_part(closes, claims, procedures, owner, step=None, result=()):
    """The receipt the worker fills: nothing in it says a body was read, a check ran or a claim holds."""
    loaded = [f"- Loaded: {p} | {owner}: sha256:<digest of the body> <how you read it> at:<UTC time>"
              for p in procedures]
    check = [f"- Check: start {step} | <passed or failed> | <what you ran before the work> at:<UTC time>"] if step else []
    return "\n".join([
        FORM, "",
        "Fill this in place. Change only the status word of a claim and add your evidence after it.", "",
        f"Closes: <write {closes} here>", "",
        "### Result", RESULT, *result, "",
        "### Claims", *[f"- {name}: untested" for name in claims], "",
        "### Evidence", *loaded, *check, "<what you inspected or produced, as paths>"]) + "\n"


def template_sections(template, values):
    """{heading: body} of a role template from its '## How you work' on, comments dropped and values filled in."""
    text = re.sub(r"(?s)<!--.*?-->\n?", "", template)
    text = text[text.index("\n## How you work\n"):]
    text = string.Template(text).safe_substitute(values)
    return {part.split("\n", 1)[0]: part.split("\n", 1)[1].strip() for part in text.split("\n## ")[1:]}


def render(template, spec):
    """The whole brief; `spec` holds what the lead said and what the record says."""
    number = spec["number"]
    base = number.partition(".")[0]
    path = spec["path"]
    role = ROLES[spec["role"]]
    parts = template_sections(template, {"task": number, "return": path, "stop_rule": spec["stop"],
                                         "owner": spec["owner"]})
    front = [f"task: {base}", *([f"attempt: {number}"] if number != base else []), f"owner: {spec['owner']}",
             f"latitude: {role['latitude']}", f"kind: {role['kind']}", f"return: {path}"]
    procedures = spec["procedures"]
    out = ["---", *front, "---", f"# Task {number} — {spec['title']}", "",
           f"Read these completely before anything else: {', '.join(procedures)}. Then record each on its `Loaded:` "
           f"line in the receipt below and run `{spec['check']}`. `{spec['read']}` prints a body with its digest.",
           "", "## Why", spec["why"], "", "## Outcome", spec["goal"]]
    if spec["least"]:
        out += ["", "## Least sure of", *[f"- {line}" for line in spec["least"]]]
    out += ["", "## Done means", *[f"- {name}: {check}" for name, check in spec["claims"]]]
    how = parts["How you work"]
    if spec["how"]:
        how += "\n\n" + "\n".join(spec["how"])
    out += ["", "## How you work", how,
            "", "## Reserved", spec["reserved"] or parts["Reserved"],
            "", "## Workflow", *[f"{key}: {value}" for key, value in spec["workflow"]],
            *[f"Procedure: {p}" for p in procedures],
            "", "## Stop rule", parts["Stop rule"]]
    for heading in ("First reply", "Return"):
        out += ["", f"## {heading}", parts[heading]]
    out += ["", receipt_part(number, [name for name, _ in spec["claims"]], procedures, spec["owner"], role["step"],
                             BINDING if spec["role"] == "griller" else ())]
    return "\n".join(out)
