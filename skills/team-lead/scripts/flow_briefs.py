"""The text of a brief: a role template, the record's lines and a receipt ready to fill in.

Stdlib only and imports nothing of flow: the Herdr adapter loads this file alone for the receipt part.
"""
from __future__ import annotations

import re
import string

FORM = "## Return — your receipt"
# What the form leaves to the worker: written from here, and refused from here while it is still there.
BLANK = {
    "result": "<what changed, with commit, path or digest>",
    "digest": "<digest of the body>",
    "how": "<how you read it>",
    "when": "<UTC time>",
    "verdict": "<passed or failed>",
    "ran": "<what you ran before the work>",
    "seen": "<what you inspected or produced, as paths>",
    "red": "<run record of the test failing before the change>",
    "green": "<run record of the same command passing after it>",
    "check": "<run record of the repository's check at the final commit>",
    "findings": "<findings file, each finding ruled>",
    "proof": "<the proof of this criterion>",
    "filed": "<your findings file>",
    "plan": "<the plan you grilled>",
    "design": "<what design-digest prints>",
    "frontier": "<empty, when no question is left>",
}
LATITUDES = ("look", "propose", "do-tell", "own")
# Beside role.json, what a project's role folder may replace.
FOLDER_FILES = ("ONBOARDING.md", "DOORBELL.md", "tools.md", "brief-template.md")
# phase is also the word a start Check names for the role, except the griller, whose bodies belong to grilling.
ROLES = {
    "implementer": {"route": "build", "phase": "implement", "step": "implement", "latitude": "do-tell",
                    "kind": "implement", "skills": ("implement", "tdd", "code-review"),
                    "gate": "every Done means claim has passing evidence at your final commit"},
    "reviewer": {"route": "review", "phase": "review", "step": "review", "latitude": "look", "kind": "review",
                 "skills": ("code-review",), "gate": "every finding is filed and coverage is stated"},
    "griller": {"route": "plan", "phase": "resolve", "step": "grilling", "latitude": "look", "kind": "review",
                "skills": ("grill-with-docs", "grilling", "domain-modeling"), "gate": "the frontier is empty"},
    "researcher": {"route": "research", "phase": "investigate", "step": "investigate", "latitude": "look",
                   "kind": "research", "skills": ("research",), "gate": "the question is answered with sources"},
}
BINDING = (f"Plan path: {BLANK['plan']}", f"Design digest: sha256:{BLANK['design']}",
           f"Frontier: {BLANK['frontier']}")


# Not in BLANK: a worker whose check passed before the work leaves this line as it is.
BEFORE = "<for --failed-before: the check's run, only if it failed before your first edit>"
# Not in BLANK: a screen nobody judged is reminded, never refused.
JUDGE_BLANK = "<who judged the screen, accept or fix, the pictures and what stays open; or none: and why>"
PROOF = (f"- Red run: {BLANK['red']}", f"- Green run: {BLANK['green']}", f"- Check run: {BLANK['check']}",
         f"- Failed before: {BEFORE}")
REVIEWED = (f"- Findings: {BLANK['findings']}",)
FILED = (f"- Findings: {BLANK['filed']}",)
JUDGED = (f"- Judge: {JUDGE_BLANK}",)


def unfilled(portion):
    """The form's blanks still in a return."""
    return [blank for blank in BLANK.values() if blank in portion]


def receipt_part(closes, claims, procedures, owner, step=None, check=None, result=(), proof=(), criteria=()):
    """The receipt the worker fills: nothing in it says a body was read, a check ran or a claim holds."""
    loaded = [f"- Loaded: {p} | {owner}: sha256:{BLANK['digest']} {BLANK['how']} at:{BLANK['when']}"
              for p in procedures]
    started = [f"- Check: start {step} | {BLANK['verdict']} | {BLANK['ran']} at:{BLANK['when']}"] if step else []
    ask = f" Before you ring, run `{check}` until it exits 0." if check else ""
    return "\n".join([
        FORM, "",
        "Fill this in place. Change only a claim's status word and add evidence after it. A limit, a decision you "
        "need or a lesson gets its own `###` section." + ask, "",
        f"Closes: <write {closes} here>", "",
        "### Result", BLANK["result"], *result, "",
        "### Claims", *[f"- {name}: untested" for name in claims], *criteria, "",
        "### Evidence", *loaded, *started, *proof, BLANK["seen"]]) + "\n"


def template_sections(template, values):
    """{heading: body} of a role template from its '## How you work' on, comments dropped and values filled in."""
    text = re.sub(r"(?s)<!--.*?-->\n?", "", template)
    text = text[text.index("\n## How you work\n"):]
    text = string.Template(text).safe_substitute(values)
    return {part.split("\n", 1)[0]: part.split("\n", 1)[1].strip() for part in text.split("\n## ")[1:]}


def ring(page, desktop, values):
    """The ring's lines from its one page: every ring's, then the part of the lead's channel."""
    parts = {name: body.strip() for name, body in re.findall(r"(?ms)^## (.+?)\n(.*?)(?=^## |\Z)", page)}
    return string.Template("\n\n".join((parts["Every ring"], parts["Herdr Desktop" if desktop else "herdr TUI"]))
                           ).safe_substitute(values)


def render(template, spec):
    """The whole brief; `spec` holds what the lead said and what the record says."""
    number = spec["number"]
    base = number.partition(".")[0]
    path = spec["path"]
    role = ROLES[spec["role"]]
    stop = spec["stop"] if spec["stop"].endswith((".", "!", "?")) else spec["stop"] + "."
    parts = template_sections(template, {"task": number, "return": path, "stop_rule": stop,
                                         "owner": spec["owner"]})
    front = [f"task: {base}", *([f"attempt: {number}"] if number != base else []), f"owner: {spec['owner']}",
             f"latitude: {spec['latitude'] or role['latitude']}", f"kind: {role['kind']}", f"return: {path}"]
    procedures = spec["procedures"]
    out = ["---", *front, "---", f"# Task {number} — {spec['title']}", "",
           f"Read these completely before anything else: {', '.join(procedures)}. Then run `{spec['check']}`. "
           f"`{spec['read']}` prints a body with its digest.",
           "", "## Why", spec["why"], "", "## Outcome", spec["goal"]]
    if spec["least"]:
        out += ["", "## Least sure of", *[f"- {line}" for line in spec["least"]]]
    out += ["", "## Done means", *[f"- {name}: {check}" for name, check in spec["claims"]]]
    how = parts["How you work"]
    if spec["how"]:
        how += "\n\n" + "\n".join(spec["how"])
    out += ["", "## How you work", how,
            "", "## Reserved", "\n\n".join(filter(None, [parts["Reserved"], spec["reserved"]])),
            "", "## Workflow", *[f"{key}: {value}" for key, value in spec["workflow"]],
            *[f"Procedure: {p}" for p in procedures],
            "", "## Stop rule", parts["Stop rule"]]
    if not spec["worker"]:
        parts["First reply"] = parts["First reply"].split("\n\nAlso say")[0]
    out += ["", "## First reply", parts["First reply"]]
    if spec["ring"]:
        out += ["", "## How to ring", spec["ring"]]
    out += ["", "## Return", parts["Return"]]
    out += ["", receipt_part(number, [name for name, _ in spec["claims"]], procedures, spec["owner"], role["step"],
                             spec["self_check"], BINDING if spec["role"] == "griller" else (), spec["proof"],
                             spec["criteria"])]
    return "\n".join(out)
