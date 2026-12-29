#!/usr/bin/env python3
"""Validate the team-lead fleet contracts: doorbell lines, briefs, receipts.

Stdlib only. The shapes enforced here are defined in
references/contracts/ (ADR-0002); fixtures for the selfcheck live in
scripts/fixtures/.

Usage:
  validate_contracts.py doorbell [--parse] "DONE 7 .team/tasks/7.md"
  validate_contracts.py brief path/to/task.md
  validate_contracts.py receipt path/to/return.md
  validate_contracts.py receipt path/to/task.md --matt --brief-digest sha256:DIGEST
  validate_contracts.py brief path/to/task.md --matt
  validate_contracts.py brief-digest path/to/task.md
  validate_contracts.py workflow path/to/state.md --gate entry
  validate_contracts.py read path/to/SKILL.md
  validate_contracts.py stamp path/to/task.md "start implement | passed | brief exit 0"
  validate_contracts.py loads-proof path/to/task.md --log path/to/session.jsonl
  validate_contracts.py selfcheck

Exit codes: 0 valid, 1 invalid, 2 usage error.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

# QUIET is attention only: a lead reads it from a Stop hook's event file; it never closes, fails, retries or
# unholds anything, and no member rings it.
DOORBELL_TYPES = ("DONE", "HELP", "HELD", "STOPPED", "QUIET")

TASK_ID = r"[0-9]+(?:\.[0-9]+)?"
TASK_ID_RE = re.compile(r"^" + TASK_ID + r"$")

LATITUDES = {
    "look": "look",
    "propose": "propose",
    "do & tell": "do-tell",
    "do and tell": "do-tell",
    "do-tell": "do-tell",
    "own": "own",
}

REQUIRED_BRIEF_FIELDS = ("task", "owner", "latitude", "return")
REQUIRED_BRIEF_SECTIONS = ("Why", "Outcome", "Done means", "Stop rule")
REQUIRED_RECEIPT_SECTIONS = ("Result", "Claims", "Evidence")

DONE_PAYLOAD_HINT = "an artifact path"
PAYLOAD_HINTS = {
    "DONE": DONE_PAYLOAD_HINT,
    "HELP": "the reason",
    "HELD": "what it waits on",
    "STOPPED": "why it stopped",
    "QUIET": "the absolute path of its event file",
}


# The words the gates print to run flow; flow.py replaces them with the form it was called with.
FLOW_PROGRAM = "python3 ~/.agents/skills/team-lead/scripts/flow.py"


# These are local contract minima, not Ask Matt's semantic branch graph.
ROUTE_PHASES = {
    "research": {"scope", "source", "investigate", "synthesize", "review", "verify", "report"},
    "plan": {"scope", "inspect", "context", "research", "resolve", "plan", "review", "verify", "deliver", "report"},
    "build": {"scope", "research", "context", "plan", "implement", "implementation", "review", "remediate", "verify", "retro", "report"},
    "debug": {"scope", "reproduce", "research", "context", "hypothesis", "plan", "diagnose", "fix", "review", "regression", "verify", "retro", "report"},
    "review": {"fix", "base", "scope", "inspect", "context", "review", "substantiate", "verify", "report"},
}
# The two on-ramps only a record `flow` made may name: their steps are the phases.
FLOW_ROUTE_PHASES = {
    "triage": {"scope", "context", "recommend", "verify", "grill", "outcome", "report"},
    "wayfinder": {"scope", "destination", "frontier", "map", "tickets", "research", "claim", "resolve", "record", "report"},
}
# The plan route's phases from resolving design decisions onward, where grilling evidence is due.
PLAN_GRILLING_PHASES = {"resolve", "plan", "review", "verify", "deliver", "report"}
DDD_PHASE_SKILL = {
    **dict.fromkeys(("research", "context", "source", "investigate", "inspect", "reproduce"), "ddd-scope"),
    **dict.fromkeys(("plan", "resolve", "hypothesis"), "ddd-ground"),
    **dict.fromkeys(("review", "verify", "regression", "substantiate", "retro", "report", "deliver"), "ddd-verify"),
}
WORKFLOW_LINE_RE = re.compile(r"^\s*(?:- )?([A-Za-z][A-Za-z -]*):\s*(.*)$")
WORKFLOW_FIELDS = {"methodology", "executor", "route", "phase", "next gate", "start", "ddd", "ux", "state", "snapshot",
                   "scheduler", "integration owner", "implement", "grilling", "route decision", "retro", "flow", "mode"}
WORKFLOW_REPEATED = {"procedure", "procedures", "required skill paths", "loaded", "check", "cut"}
# Build phases that write behavioural code, so implement and tdd (or an Implement exemption) are due.
BUILD_IMPLEMENT_PHASES = {"implement", "implementation", "remediate"}


# ---------------------------------------------------------------- doorbell

def parse_doorbell(line: str):
    """Parse one doorbell line. Return (record, errors); record is None on error."""
    text = line.strip()
    if not text:
        return None, [
            "empty doorbell; expected '<TYPE> <task> <payload>', "
            "e.g. 'DONE 7 .team/tasks/7.md'"
        ]
    parts = text.split(None, 2)
    dtype = parts[0]
    if dtype not in DOORBELL_TYPES:
        return None, [
            f"unknown doorbell type '{dtype}'; "
            f"expected one of {', '.join(DOORBELL_TYPES)}"
        ]
    if len(parts) < 2:
        return None, [
            f"missing task id; expected '{dtype} <task> <payload>'"
        ]
    task_token = parts[1]
    if not TASK_ID_RE.match(task_token):
        return None, [
            f"bad task id '{task_token}'; use a stable task id ('7') "
            f"or an attempt id ('7.2')"
        ]
    if len(parts) < 3 or not parts[2].strip():
        return None, [
            f"{dtype} needs {PAYLOAD_HINTS[dtype]} after the task id; "
            f"e.g. '{dtype} {task_token} ...'"
        ]
    payload = parts[2].strip()
    if "\n" in payload:
        return None, [
            "doorbell payload must be one line; the doorbell is a single "
            "line — the detail lives in the record, not the pane"
        ]
    if dtype == "DONE" and len(payload.split()) != 1:
        return None, [
            f"DONE payload must be a single artifact path (no spaces); got "
            f"'{payload}'. Put prose in the return file and ring "
            f"'DONE {task_token} <path>'."
        ]
    if dtype == "QUIET" and (len(payload.split()) != 1 or not payload.startswith("/") or
                             not re.search(r"/quiet/[^/]+\.json$", payload)):
        return None, [
            f"QUIET payload must be the absolute path of one event file, "
            f"<record-root>/quiet/<id>.json, with no spaces or other text; "
            f"got '{payload}'"
        ]
    task, dot, attempt = task_token.partition(".")
    record = {
        "type": dtype,
        "task": task,
        "attempt": task_token if dot else None,
    }
    if dtype == "DONE":
        record["artifact"] = payload
    elif dtype == "QUIET":
        record["event"] = payload
    else:
        record["detail"] = payload
    return record, []


# ---------------------------------------------------------------- markdown

FRONTMATTER_EXAMPLE = (
    "e.g.:\n"
    "  ---\n  task: 7\n  owner: kai\n  latitude: do-tell\n"
    "  return: .team/tasks/7.md\n  ---"
)
WORKFLOW_EXAMPLE = (
    "e.g.:\n"
    "  ## Workflow\n  Methodology: matt\n  Executor: kai\n  Route: build\n  Phase: implement\n"
    "  Next gate: the slice's tests pass\n  Start: <full 40-character commit SHA>\n"
    "  DDD: n/a: no vendor behaviour in scope\n  UX: n/a: no user-facing change\n"
    "  Procedure: ~/.agents/skills/engineering-workflow/SKILL.md\n"
    "  Procedure: ~/.agents/skills/ask-matt/SKILL.md\n"
    "  Loaded: ~/.agents/skills/ask-matt/SKILL.md | kai: sha256:<digest> <where you loaded it>\n"
    "Executor is the brief's owner; `validate_contracts.py read <path>` prints a body's digest. A worker brief "
    "whose 'State:' names a lead's record that lists and loaded both bodies leaves out their two lines. "
    "The rerun names anything still missing; the full template is in "
    "engineering-workflow/references/phase-record.md."
)


def parse_frontmatter(text: str):
    """Parse minimal 'key: value' frontmatter. Return (fields, body, errors)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text, [
            "missing frontmatter; start the file with a '---' block holding "
            "task, owner, latitude, and return, " + FRONTMATTER_EXAMPLE
        ]
    fields = {}
    errors = []
    end = None
    for i in range(1, len(lines)):
        line = lines[i]
        if line.strip() == "---":
            end = i
            break
        if not line.strip():
            continue
        m = re.match(r"^([a-z][a-z0-9_-]*):\s*(.*)$", line)
        if not m:
            errors.append(
                f"frontmatter line {i + 1}: '{line}' is not 'key: value'; "
                f"use plain lowercase scalar keys (no lists or nesting)"
            )
            continue
        # Strip trailing '# ...' comments so the contract's own annotated
        # template ('attempt: 7.2        # only on corrections') validates.
        value = re.sub(r"\s+#.*$", "", m.group(2)).strip()
        fields[m.group(1)] = value
    if end is None:
        return None, text, ["frontmatter never closes; add a closing '---' line"]
    body = "\n".join(lines[end + 1:])
    if errors:
        return None, body, errors
    return fields, body, []


def sections(body: str, level: int):
    """Return ordered [(heading, text)] for headings at the given '#' level."""
    marker = "#" * level
    pat = re.compile(r"^" + marker + r"\s+(.+?)\s*$")
    out = []
    current = None
    buf: list[str] = []
    for line in body.splitlines():
        m = pat.match(line)
        if m and not line.startswith(marker + "#"):
            if current is not None:
                out.append((current, "\n".join(buf)))
            current = m.group(1)
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        out.append((current, "\n".join(buf)))
    return out


def find_section(secs, name):
    for heading, text in secs:
        if heading.lower().startswith(name.lower()):
            return text
    return None


# ---------------------------------------------------------------- brief

class Checklist(NamedTuple):
    """One '## Phase checklist' section; `items` are (mark, label) pairs."""
    items: list
    has_item: bool
    malformed: bool


class DoneMeans(NamedTuple):
    """The '## Done means' surface: the '- ' lines of the first section, and every section's marker lines that are not."""
    sections: int
    claim_lines: list
    stray_lines: list

    @property
    def claims(self):
        return [tuple(part.strip() for part in line[2:].partition(":")) for line in self.claim_lines]


class Return(NamedTuple):
    """The latest '## Return' of a task file; `claims` holds the text of each '### Claims' section."""
    check: list
    loaded: list
    closes: list
    claims: list


class Record(NamedTuple):
    """A record as parsed, before any rule judges it. Fields are keyed by their lowercased record names."""
    path: Path
    fields: dict
    procedure: list = ()
    loaded: list = ()
    check: list = ()
    cut: list = ()
    checklists: list = ()
    done_means: DoneMeans = DoneMeans(0, (), ())
    frontmatter: dict | None = None
    latest_return: Return = Return((), (), (), ())
    workflow_sections: int = 1
    field_errors: list = ()
    hidden: list = ()


def parse_requirements(body):
    """(checklists, done_means) of a record body, or of a parent State's whole text."""
    secs = sections(body, 2)
    checklists = [Checklist(re.findall(r"(?m)^\s*- \[([ xX])\]\s+(.+)$", b),
                            bool(re.search(r"(?m)^\s*- \[[ xX]\]\s+\S", b)),
                            any(marker_line(line) and not CHECKBOX_RE.match(line) for line in b.splitlines()))
                  for h, b in secs if h.lower() == "phase checklist"]
    done = [b for h, b in secs if h.lower().startswith("done means")]
    first = done[0] if done else ""
    return checklists, DoneMeans(
        len(done), [line.strip() for line in first.splitlines() if line.strip().startswith("- ")],
        [line.strip() for b in done for line in b.splitlines()
         if marker_line(line) and not line.strip().startswith("- ")])


def parse_record(text: str, path: Path):
    body = workflow_text(text).split("\n## Return", 1)[0]
    blocks = [b for h, b in sections(body, 2) if h.lower() == "workflow"]
    fields = {}
    field_errors = []
    repeated = {"procedure": [], "loaded": [], "check": [], "cut": []}
    for line in blocks[0].splitlines() if len(blocks) == 1 else ():
        m = WORKFLOW_LINE_RE.match(line)
        if not m:
            continue
        key, value = m.group(1).lower(), m.group(2).strip()
        if key in ("procedures", "required skill paths"):
            repeated["procedure"].extend(v.strip() for v in value.split(","))
        elif key in repeated:
            repeated[key].append(value)
        elif key in WORKFLOW_FIELDS:
            if key in fields:
                field_errors.append(f"duplicate Workflow field '{key}'")
            fields[key] = value
        else:
            field_errors.append(f"unknown Workflow field '{key}'; keep prose outside this section")
    identity, _, identity_errors = parse_frontmatter(text)
    _, portion = split_returns(text)[-1]
    shown = workflow_text(portion)
    latest = Return(re.findall(r"(?mi)^\s*(?:- )?Check:\s*(.+)$", shown),
                    re.findall(r"(?mi)^\s*(?:- )?Loaded:\s*(.+)$", shown),
                    CLOSES_LINE_RE.findall(portion),
                    [b for h, b in sections(shown, 3) if h.lower().startswith("claims")])
    checklists, done_means = parse_requirements(body)
    return Record(path=path, fields=fields, **repeated, checklists=checklists, done_means=done_means,
                  frontmatter=None if identity_errors else identity, latest_return=latest,
                  workflow_sections=len(blocks), field_errors=field_errors, hidden=hidden_workflow_errors(body))


def validate_workflow(record, path: Path = None, gate="entry", require_loads=True, receipt=False,
                      read_text=None, body_digest=None):
    """Judge a parsed Record; a record's text with its path is parsed first."""
    if isinstance(record, str):
        record = parse_record(record, path)
    read_text = read_text or regular_text
    body_digest = body_digest or workflow_digest
    path, fields = record.path, record.fields
    if record.workflow_sections > 1:
        return [f"{path}: {record.workflow_sections} '## Workflow' sections; keep one"]
    if not record.workflow_sections:
        return [f"{path}: missing '## Workflow' for the Matt check; add one before '## Return', " + WORKFLOW_EXAMPLE]
    errors = list(record.field_errors)
    if receipt:
        READ_NOTES.extend(record.hidden)
    else:
        errors.extend(record.hidden)
    for key in ("Methodology", "Executor", "Route", "Phase", "Next gate", "Start", "DDD", "UX"):
        if not workflow_value(fields.get(key.lower(), "")):
            errors.append(f"missing or placeholder Workflow {key}" + placeholder_note(f"{key}: {fields.get(key.lower(), '')}"))
    if fields.get("methodology", "").lower() != "matt":
        errors.append("Methodology must be matt; this check cannot change another owner")
    identity = record.frontmatter
    if identity is not None and identity.get("owner") != fields.get("executor"):
        errors.append("Executor must match the brief's owner")
    route = fields.get("route", "").lower()
    phases = {**ROUTE_PHASES, **(FLOW_ROUTE_PHASES if fields.get("flow") == "1" else {})}
    if route not in phases:
        errors.append("Route must be research, plan, build, debug or review")
    phase_match = re.match(r"\s*([a-z]+)", fields.get("phase", "").lower())
    phase = phase_match.group(1) if phase_match else ""
    if route in phases and phase not in phases[route]:
        errors.append(f"Phase must start with a {route} phase: {', '.join(sorted(phases[route]))}")
    mode = fields.get("mode")
    if mode not in (ROUTE_BRANCHES["wayfinder"] if route == "wayfinder" else (None,)):
        errors.append("Mode is chart or work on a wayfinder record, and absent on any other")
    start = fields.get("start", "")
    fixed = re.fullmatch(r"(?:[0-9a-f]{40}|sha256:[0-9a-f]{64})", start, re.I)
    no_code = re.fullmatch(r"none:\s*(.+)", start, re.I)
    if not fixed and not (route in ("research", "plan") and no_code
                          and workflow_value(no_code.group(1))):
        errors.append("Start needs a full commit SHA or sha256:<digest>; moving refs cannot pin work"
                      + (placeholder_note(no_code.group(1)) if route in ("research", "plan") and no_code else ""))
    for key in ("ddd", "ux"):
        disposition = re.fullmatch(r"(applies|n/a):\s*(.+)", fields.get(key, ""), re.I)
        if not disposition or not workflow_value(disposition.group(2)):
            errors.append(f"{key.upper()} needs 'applies: <trigger>' or 'n/a: <reason>'"
                          + (placeholder_note(f"{key.upper()}: {fields[key]}") if disposition else ""))
    procedures = []
    for value in record.procedure:
        if not workflow_value(value):
            errors.append("Procedure needs an available body path" + placeholder_note(value))
            continue
        procedure = workflow_path(value, path).resolve()
        if not procedure.is_file():
            errors.append(f"Procedure file unavailable: {value}")
        procedures.append(procedure)
    pool = Path.home() / ".agents" / "skills"
    errors.extend(workflow_map_errors(pool, read_text))
    map_path = pool.joinpath(*WORKFLOW_MAP)
    try:
        map_text = workflow_text(read_text(map_path))
        table, map_phases = read_steps(map_text)[0], workflow_map_phases(map_text)
    except (OSError, UnicodeError):
        table, map_phases = {}, {}
    map_steps = {key: [row.step for row in rows] for key, rows in table.items()
                 if key[0] in STEP_ROUTES or (key[0] == route and key[1] == mode)}
    owes = {step_key(n) for (r, _), names in map_steps.items() if r == route for n in names}
    # A receipt honours the same verified Cut as the gates: the brief's own (before its Return) or the parent State's.
    decided = fields.get("route decision") or next(
        iter(inherited_workflow_lines(fields, path, read_text, "route decision")), "")
    parent_record = workflow_path(fields["state"].split("#", 1)[0], path) if fields.get("state") else path
    cut, cut_problems = cut_errors(
        [(v, path) for v in record.cut]
        + [(v, parent_record) for v in inherited_workflow_lines(fields, path, read_text, "cut")],
        record_steps(map_steps, route, strip_stamp(decided)), read_text)
    errors.extend(cut_problems)
    flow = None
    if fields.get("flow") == "1" and not receipt:
        flow = flow_strict()
        errors.extend(flow.errors(SimpleNamespace(**globals()), path, read_text(path)))
    elif fields.get("flow"):
        errors.append("Flow is 1 on a record mifal flow made, and absent on a hand-kept one")
    elif not receipt and flow_log(path, read_text):
        errors.append("the record holds a '## Flow log' but no 'Flow: 1' line: restore the line")
    elif not receipt and any(mark != " " for c in record.checklists for mark, _ in c.items):
        READ_NOTES.append("hand-kept record: ticks are not proven")
    own_form = None
    if flow:
        own_form = flow.grilling_errors(SimpleNamespace(**globals()), path, fields.get("grilling", ""))
    elif (re.match(r"(human|self-settled):", fields.get("grilling", ""), re.I)
          and inherited_workflow_lines(fields, path, read_text, "flow") == ["1"]
          and inherited_workflow_lines(fields, path, read_text, "grilling") == [fields["grilling"]]):
        # A worker of a flow record carries its Grilling line; it is judged as that record's own.
        own_form = flow_strict().grilling_errors(SimpleNamespace(**globals()), parent_record, fields["grilling"])
    if own_form:
        errors.extend(own_form)
    stated = re.fullmatch(r"n/a:\s*stated:\s*(.*)", fields.get("grilling", ""), re.I)
    if stated:
        problems = stated_grilling_errors(stated.group(1), route, strip_stamp(decided), path, read_text)
        errors.extend(problems)
        if not problems:
            cut = cut | {"grilling"}
    router_missing = [message for name, message in (
        ("ask-matt", "Procedure must include the canonical Ask Matt SKILL.md routing body"),
        ("engineering-workflow", "Procedure must include the current Engineering Workflow SKILL.md"))
        if (pool / name / "SKILL.md").resolve() not in procedures]
    # brief --matt and receipt --matt check a worker; workflow --gate checks a lead's own record, which routes itself.
    worker = receipt or not require_loads
    lacks = parent_router_gaps(fields, path, read_text, pool, body_digest) if router_missing and worker else None
    if not worker or lacks:
        for message in router_missing:
            errors.append(message + (f"; a worker may leave it out only under a parent State: whose Workflow lists "
                                     f"and loaded both router bodies, and {lacks}" if worker else ""))
    exemption = re.fullmatch(r"n/a:\s*(docs-only|coordination):\s*(.+)", fields.get("implement", ""), re.I)
    if fields.get("implement") and not (exemption and workflow_value(exemption.group(2))):
        errors.append("Implement needs 'n/a: docs-only: <reason>' or 'n/a: coordination: <reason>'"
                      + (placeholder_note(exemption.group(2)) if exemption else ""))
        exemption = None
    required = []
    diagnosis_only = re.fullmatch(r"n/a:\s*diagnosis-only:\s*(.+)", fields.get("retro", ""), re.I)
    if fields.get("retro", "").lower().startswith("n/a:") and not (
            route == "debug" and diagnosis_only and workflow_value(diagnosis_only.group(1)) and phase != "fix"):
        errors.append("Retro exemption is only 'n/a: diagnosis-only: <reason>' for debug work that made no fix"
                      + (placeholder_note(diagnosis_only.group(1))
                         if route == "debug" and diagnosis_only and phase != "fix" else ""))
        diagnosis_only = None
    unfixed = bool(flow and diagnosis_only)  # its steps end at the diagnosis: nothing was fixed, so nothing is reviewed
    retro_required = ("retro" in owes and gate == "accept" and not receipt and not diagnosis_only
                      and "retro" not in cut)
    if phase == "retro" or retro_required:
        required.extend(required_bodies(table, route, "retro", phase))
    if retro_required or (phase == "retro" and fields.get("retro")):
        _, evidence_errors, _ = workflow_evidence(
            fields.get("retro", ""), path, read_text, "Retro", ("Sources", "Findings"), suffixed=True)
        errors.extend(evidence_errors)
    grilling = re.fullmatch(r"(interview|accepted):\s*(.+)", fields.get("grilling", ""), re.I)
    grilling_needed = "grilling" in owes and "grilling" not in cut
    if (route == "plan" and phase in PLAN_GRILLING_PHASES and not receipt and not fields.get("grilling")
            and "resolve" not in cut):
        errors.append(f"A plan record at resolve or later needs a Grilling line, and phase '{phase}' has none: record "
                      "'interview: <unsettled decisions>' while grilling or 'accepted: sha256:<digest> | <scope/decisions artifact>'")
    elif not stated and own_form is None and (grilling_needed or fields.get("grilling")):
        if not grilling or not workflow_value(grilling.group(2)):
            errors.append("Grilling needs 'interview: <reason>' or 'accepted: sha256:<digest> | <scope/decisions artifact>'"
                          + (placeholder_note(grilling.group(2)) if grilling else ""))
        elif grilling.group(1).lower() == "accepted":
            accepted, evidence_errors, raw = workflow_evidence(
                grilling.group(2), path, read_text, "Grilling", ("Accepted scope", "Design decisions"))
            errors.extend(evidence_errors)
            scope = find_section(sections(accepted, 2), "Accepted scope") or ""
            approvals = re.findall(r"(?mi)^Accepted:\s*(.+)$", scope)
            if len(approvals) != 1 or not workflow_value(approvals[0]):
                errors.append("Grilling evidence needs one Accepted: <actual approval or accepted-ticket source> in Accepted scope"
                              + (placeholder_note(approvals[0]) if len(approvals) == 1 else ""))
            elif not receipt and not quote_has_source(approvals[0]):
                errors.append("Grilling evidence's Accepted: needs the human's quote and a source pointer "
                              "('Accepted: <quote> | <source>'); the quote covers scope only")
            described = re.sub(r"(?mi)^Accepted:.*$", "", scope).strip()
            if not workflow_value(described):
                errors.append("Grilling evidence must describe the accepted work, not only name an approval"
                              + placeholder_note(described))
            pointer = re.fullmatch(r"sha256:[0-9a-f]{64}\s*\|\s*(.+)", grilling.group(2), re.I)
            if accepted and pointer and not receipt:
                errors.extend(griller_errors(accepted, raw, workflow_path(pointer.group(1).strip(), path),
                                             *parent_executors(fields, path, read_text), read_text, body_digest))
        elif phase in {"implement", "implementation", "remediate", "fix", "review", "verify", "deliver", "report"} or gate in {"review", "accept"}:
            errors.append("Grilling interview is unfinished; accepted scope/design evidence is required before implementation")
        elif phase in {"plan", "resolve"}:
            wrapper = "grill-with-docs" if (pool / "grill-with-docs" / "SKILL.md").resolve() in procedures else "grill-me"
            required.extend((wrapper, "grilling"))
            if wrapper == "grill-with-docs":
                required.append("domain-modeling")
    producers = {name for name in ("to-spec", "to-tickets") if (pool / name / "SKILL.md").resolve() in procedures}
    if route == "plan" and producers and phase not in PLAN_GRILLING_PHASES and not receipt:
        errors.append(f"A plan record at phase '{phase}' selects {' and '.join(sorted(producers))}, but a spec or "
                      "ticket producer runs after resolve: move the producer to a phase at resolve or later")
    if (fields.get("route decision") or producers) and not receipt:
        errors.extend(route_decision_errors(strip_stamp(fields.get("route decision", "")), path, route, phase, gate, producers,
                                            own_form == [] or bool(grilling) and grilling.group(1).lower() == "accepted",
                                            read_text,
                                            waived={"spec", "tickets"} & cut))
    if fields.get("route decision") and not receipt:
        errors.extend(route_decision_order_errors(
            fields["route decision"], inherited_workflow_lines(fields, path, read_text, "route decision"),
            record.check))
    if exemption and exemption.group(1).lower() == "coordination":
        required.append("team-lead")
    because = {}
    started, earliest = (False, None) if receipt or route != "build" or "implement" in cut else implement_starts(
        record.check)
    if earliest and exemption:
        errors.extend(implement_exemption_order_errors(fields["implement"], *earliest))
    if route == "build" and not exemption and "implement" not in cut and (phase in BUILD_IMPLEMENT_PHASES or started):
        required.extend(required_bodies(table, route, "implement", phase))
        if phase not in BUILD_IMPLEMENT_PHASES:
            because = dict.fromkeys(("implement", "tdd"), f"The {earliest[0]:%Y-%m-%dT%H:%M:%SZ} start Check of "
                                    f"{earliest[1]}" if earliest else "A 'Check: start' line of implement work")
    if (route == "build" and phase in BUILD_IMPLEMENT_PHASES and not require_loads
            and not receipt and not exemption and "implement" not in cut):
        if fields.get("state"):
            errors.extend(parent_implement_errors(fields, path, read_text, pool, body_digest))
        else:
            READ_NOTES.append("this implement brief names no State:, so no lead's ownership of the implement step was "
                              "checked; a brief a lead dispatches names the lead's record as State:")
    if route == "debug" and phase in {"reproduce", "hypothesis", "diagnose", "fix"}:
        required.extend(name for name in required_bodies(table, route, "diagnose" if phase == "fix" else phase, phase)
                        if name != "tdd" or (not exemption and "implement" not in cut))
    # A flow record owes the review bodies at its review step, which flow holds; `not flow` keeps the older rule.
    if (route == "review" and not flow) or ((phase == "review" or gate in {"review", "accept"})
                                            and "review" not in cut and not unfixed):
        required.extend(required_bodies(table, route, "review", phase))
    loaded_bodies = {workflow_path(v.partition("|")[0].strip(), path).resolve()
                     for v in record.loaded if v.partition("|")[0].strip()}
    for name in required:
        wanted = (pool / name / "SKILL.md").resolve()
        if wanted in procedures:
            continue
        who = because.get(name, f"Phase '{phase}'")
        if wanted in loaded_bodies:
            errors.append(f"{who} needs {name} SKILL.md: the record has a Loaded line for {name} SKILL.md but no "
                          f"'Procedure: {wanted}' line, and only a Procedure line selects a body")
        else:
            errors.append(f"{who} needs {name} SKILL.md: add 'Procedure: {wanted}' and a matching "
                          f"'Loaded: {wanted} | <executor>: sha256:<digest> <read pointer> at:<UTC time>'")
    if require_loads:
        load_values = record.loaded
        checks = list(record.check)
        if receipt:
            latest = record.latest_return
            checks += latest.check
            if identity is not None:
                current = identity.get("attempt") or identity.get("task")
                if current not in latest.closes:
                    errors.append("latest read records must close the current task/attempt")
            load_values = latest.loaded
            if len(latest.claims) != 1:
                errors.append("latest return needs exactly one Claims section")
            claims = latest.claims[0] if len(latest.claims) == 1 else ""
            declared = [claim for claim, _, _ in record.done_means.claims]
            errors.extend(validate_run_citations(claims, path, declared))
            reported = [found[0] for found in (claim_line(line.strip(), declared) for line in claims.splitlines())
                        if found]
            for claim in sorted(set(reported) - set(declared)):
                errors.append(f"latest return reports claim '{run_display_path(claim)}' absent from Done means")
            for claim in declared:
                if claim not in reported:
                    errors.append(f"latest return has no status for Done means claim '{claim}'")
                elif reported.count(claim) > 1:
                    errors.append(f"latest return has duplicate statuses for claim '{claim}'")
        loads, stale, load_errors = checked_loads(load_values, fields.get("executor", ""), path, procedures,
                                                  read_text, body_digest)
        errors.extend(load_errors)
        # A reload adds a matching line beside the original, which stays: a stale line is an error only when no
        # line of this record (same resolved path, same executor, complete read) matches the current body.
        for loaded_path in dict.fromkeys(stale):
            if loaded_path not in loads:
                errors.append(f"Loaded body changed: {loaded_path}; reload before proceeding")
        for procedure in procedures:
            if procedure not in loads:
                errors.append(f"missing Loaded read record for {procedure}")
        route_skills = {name for (r, _), rows in table.items() if r == route for row in rows for name, *_ in row.skills}
        if fields.get("ddd", "").lower().startswith("applies:"):
            route_skills.add("ddd-verify")  # ddd-scope and ddd-ground are governed, ddd is required at every phase
        errors.extend(late_read_errors(load_values, checks, phase, map_phases, valid_start_steps(map_steps), record=path,
                                       pool=pool, route=route, procedures=procedures, held_names=route_skills))
    if fields.get("ux", "").lower().startswith("applies:") and (
            pool / "team-lead" / "references" / "ux-acceptance.md").resolve() not in procedures:
        errors.append("UX applies: include the planning/acceptance reference in Procedure/Loaded")
    if fields.get("ddd", "").lower().startswith("applies:"):
        ddd_required = ["ddd"] + ([DDD_PHASE_SKILL[phase]] if phase in DDD_PHASE_SKILL else [])
        for name in ddd_required:
            if (pool / name / "SKILL.md").resolve() not in procedures:
                errors.append(f"DDD applies in phase '{phase}': include {name} SKILL.md in Procedure/Loaded")
    checklist, state_done = record.checklists, record.done_means
    if fields.get("state"):
        state_path = workflow_path(fields["state"].split("#", 1)[0], path)
        try:
            checklist, state_done = parse_requirements(workflow_text(read_text(state_path)))
        except (OSError, UnicodeError) as e:
            errors.append(f"cannot read State checklist: {e}")
            checklist, state_done = parse_requirements("")
    if len(checklist) != 1 or not checklist[0].has_item:
        errors.append("State needs one '## Phase checklist' with ordered task items")
    if len(checklist) == 1 and checklist[0].malformed:
        errors.append("Phase checklist has a malformed task item; every marker line must be exactly "
                      "'- [ ] <phase>' or '- [x] <phase>' ('*', '+', numbered and unspaced markers are refused)")
    if not receipt and len(record.checklists) == 1:
        # Only the record's own checklist is held to its own route; a parent State's checklist is the parent's, and
        # the parent's gates hold it to the parent's route. A worker with no checklist of its own gets no step check.
        decisions = ([fields["route decision"]] if fields.get("route decision")
                     else inherited_workflow_lines(fields, path, read_text, "route decision"))
        errors.extend(required_step_errors(
            map_steps, route, strip_stamp(decisions[0]) if decisions else None, phase, gate,
            record.checklists[0].items, cut, map_path, mode, "diagnose" if unfixed else None))
    if gate == "accept" and not receipt and len(checklist) == 1:
        items = checklist[0].items
        unfinished = [(i, label) for i, (mark, label) in enumerate(items) if mark == " "]
        report_only = (len(unfinished) == 1 and unfinished[0][0] == len(items) - 1
                       and unfinished[0][1].strip() == "Report")
        if unfinished and not report_only:
            errors.append(f"Accept holds unfinished Phase checklist work: '- [ ] {unfinished[0][1].strip()[:60]}'; "
                          "only the final item may remain open, and it must be exactly '- [ ] Report'. "
                          "Put the delivery description in Next gate, e.g. change '- [ ] Report: <text>' to '- [ ] Report'")
    if gate == "review" or (gate == "accept" and route in ("build", "debug", "review") and not unfixed):
        if not workflow_value(fields.get("snapshot", "")):
            errors.append("Snapshot is required before review or acceptance of code work"
                          + placeholder_note(fields.get("snapshot", "")))
        else:
            errors.extend(workflow_snapshot(fields["snapshot"], path, body_digest, read_text,
                                            guard=route in ("build", "debug") and not diagnosis_only))
    elif gate == "accept" and fields.get("snapshot"):
        errors.extend(workflow_snapshot(fields["snapshot"], path, body_digest))
    if gate == "accept":
        if not record.check:
            errors.append("Check needs at least one required final claim with passed evidence")
        checked_claims = set()
        for value in record.check:
            parts = [p.strip() for p in value.split("|", 2)]
            if len(parts) != 3 or not workflow_value(parts[0]) or parts[1] != "passed" or not workflow_value(parts[2]):
                errors.append("Check needs '<required claim> | passed | <final-identity evidence>'; failed/untested stays held"
                              + (placeholder_note(value) if len(parts) == 3 and parts[1] == "passed" else ""))
            else:
                checked_claims.add(parts[0])
        if retro_required and "retro" not in checked_claims:
            errors.append("Check needs 'retro | passed | <session review evidence>' before whole-task completion")
        required_claims = state_done.claims + (record.done_means.claims if fields.get("state") else [])
        for claim, _, _ in required_claims:
            if claim not in checked_claims:
                errors.append(f"missing passed Check for declared Done means claim '{claim}'")
    claim_sources = []
    if gate == "accept" and not receipt:
        claim_sources.append(state_done)
        if fields.get("state") and record.done_means.sections:
            claim_sources.append(record.done_means)
    elif worker:
        claim_sources.append(record.done_means)
    for source in claim_sources:
        if source.sections != 1:
            errors.append("Matt needs exactly one active Done means section per requirement surface")
        for line in source.stray_lines:
            errors.append(f"Done means line '{line[:60]}' is not a claim; "
                          "every marker line must be '- <claim>: <check>'")
        claims = source.claims
        if not claims or any(not sep or not workflow_value(claim)
                             or not workflow_value(check) for claim, sep, check in claims):
            offending = next((line for line, (claim, sep, check) in zip(source.claim_lines, claims)
                              if re.search(r"<[^>]+>", claim + check)
                              and (not workflow_value(claim) or not workflow_value(check))), "")
            errors.append("Matt Done means needs nonempty named claims and checks" + placeholder_note(offending))
        names = [claim for claim, _, _ in claims]
        if len(set(names)) != len(names):
            errors.append("Matt Done means claim names must be unique")
    return [f"{path}: {e}" for e in errors]


def flow_log(path, read_text):
    """Whether the record on disk holds flow's log, which only a `Flow: 1` record has."""
    try:
        text = read_text(path)
    except (OSError, UnicodeError):
        return False
    return any(heading.lower() == "flow log" for heading, _ in sections(workflow_text(text), 2))


def flow_strict():
    """The rules of a `Flow: 1` record, from the files beside this one."""
    return flow_module("flow_strict")


def flow_module(name):
    here = str(Path(__file__).resolve().parent)
    dont_write, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    sys.path.insert(0, here)
    try:
        return importlib.import_module(name)
    finally:
        sys.path.remove(here)
        sys.dont_write_bytecode = dont_write


ROUTE_DECISION_FORMS = ("Route decision needs 'multi-session: yes; spec: <path>; tickets: <path>' or "
                        "'multi-session: no; reason: <why no spec and tickets are needed>'")


# Build phases from implementation onward, where the spec and tickets must exist.
BUILD_PHASES_FROM_IMPLEMENT = {"implement", "implementation", "remediate", "review", "verify", "retro", "report"}


def route_decision_errors(value, record, route, phase, gate, producers, grilled, read_text, waived=()):
    """Ask Matt's multi-session branch, recorded: yes names its outputs, no states why.

    Only what the proposed next action needs is checked, read from the phase and the selected
    `producers` (to-spec, to-tickets): the outputs a later producer or implementer will make stay
    unpinned until then. A selected producer is held to its needs whatever the decision says, or
    whether one is recorded. `grilled` is whether the Grilling line is accepted."""
    outputs = {}
    if value:
        branch = re.fullmatch(r"multi-session:[ \t]*(yes|no)[ \t]*(?:;[ \t]*(.*))?", value, re.I)
        if not branch:
            return [f"{ROUTE_DECISION_FORMS}, found '{value[:80]}'"]
        if branch.group(1).lower() == "no":
            reason = re.fullmatch(r"reason:[ \t]*(.*)", branch.group(2) or "", re.I)
            if not reason or not workflow_value(reason.group(1)) or not re.search(r"[^\W_]", reason.group(1)):
                return ["Route decision 'multi-session: no' needs a reason: 'multi-session: no; reason: <why this work "
                        "needs no spec and tickets>'" + (placeholder_note(reason.group(1)) if reason else "")]
        else:
            for clause in (branch.group(2) or "").split(";"):
                named = re.fullmatch(r"(spec|tickets):[ \t]*(\S.*?)[ \t]*", clause.strip(), re.I)
                if named and named.group(1).lower() not in outputs and workflow_value(named.group(2)):
                    outputs[named.group(1).lower()] = named.group(2)
                else:
                    outputs = {}
                    break
            if set(outputs) != {"spec", "tickets"}:
                return [f"{ROUTE_DECISION_FORMS}; 'multi-session: yes' names its spec and its tickets once each, "
                        f"found '{value[:120]}'" + placeholder_note(value)]
    if outputs and route == "build" and (phase in BUILD_PHASES_FROM_IMPLEMENT or gate in {"review", "accept"}):
        action, ready = "implementation", "the pinned spec and tickets exist"
        needed = tuple(name for name in ("spec", "tickets") if name not in waived)
    elif "to-tickets" in producers:
        action, ready, needed = "the ticket producer (to-tickets)", "the pinned spec exists", ("spec",)
    elif "to-spec" in producers:
        action, ready, needed = "the spec producer (to-spec)", "grilling is complete", ()
    else:
        return []
    held = (f"Route decision 'multi-session: yes' holds {action} until" if outputs
            else f"The Procedure list selects {action}, which is held until")
    problems = [] if grilled or action == "implementation" else [
        f"{held} grilling is complete: record 'Grilling: accepted: sha256:<digest> | <scope/decisions artifact>'"]
    for name in needed:
        problem = (decision_output_problem(name, outputs[name], record, read_text) if name in outputs
                   else f"the {name} is not named; record 'Route decision: multi-session: yes; spec: sha256:<digest> | "
                        "<path>; tickets: <path>'")
        if problem:
            problems.append(f"{held} {ready}: {problem}")
    return problems


def decision_output_problem(name, ref, record, read_text):
    """Why a route decision's spec or tickets artifact is not ready, or None when it is pinned and unchanged."""
    label, be = ("the spec", "is") if name == "spec" else ("the tickets", "are")
    pin = re.fullmatch(r"sha256:([0-9a-f]{64})[ \t]*\|[ \t]*(\S.*)", ref, re.I)
    if not pin:
        return f"{label} {be} unpinned; name it '{name}: sha256:<digest> | <path>'"
    target = workflow_path(pin.group(2).strip(), record)
    try:
        text = read_text(target)
    except (OSError, UnicodeError) as e:
        return f"{label} {be} unavailable at {target} ({e})"
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != pin.group(1).lower():
        return f"{label} changed since the decision pinned it ({target}); reconcile it before proceeding"
    if not text.strip():
        return f"{label} {be} empty ({target})"
    return None


def quote_has_source(value):
    """`Accepted: <quote> | <source pointer>`: both halves present and not placeholders."""
    quote, bar, source = value.strip().rpartition(" | ")
    return bool(bar) and workflow_value(quote) and workflow_value(source)


def design_parts(text):
    """(digest, unclosed): the sha256 over a plan's design decisions and whether a comment or fence left open inside
    one makes its end unreadable. The digest covers every '## Design decisions*' section (heading and lines) with each
    visible `Griller:` and `Human-grilled:` line removed, so their own pins cannot make the hash circular. Line endings and trailing
    whitespace are normalised and a section's closing blank lines dropped; everything else, fenced and commented text
    included, stays significant. The digest is None when the text has no such section."""
    rows, unclosed, opened = scan_markdown(text)
    blocks, block, inside = [], None, set()
    for number, row in enumerate(rows):
        line = row.line.rstrip(" \t")
        if not row.fenced and not row.in_comment:
            heading = re.match(r"^##\s+(.+?)\s*$", line)
            if heading and not line.startswith("###"):
                block = [] if heading.group(1).lower().startswith("design decisions") else None
                if block is not None:
                    blocks.append(block)
        if block is not None:
            inside.add(number)
            if row.fenced or row.in_comment or not re.match(r"(?i)(?:Griller|Human-grilled):", line):
                block.append(line)
    if not blocks:
        return None, False
    lines = []
    for block in blocks:
        while block and not block[-1]:
            block.pop()
        lines.extend(block)
    digest = hashlib.sha256(("".join(line + "\n" for line in lines)).encode("utf-8")).hexdigest()
    return digest, unclosed is not None and opened in inside


def design_digest(text):
    return design_parts(text)[0]


HUMAN_GRILLERS = ("grill-with-docs", "grill-me", "triage", "wayfinder")


def human_pointer_problem(pointer, evidence):
    """The source of a Human-grilled: line is a web address or a file that exists and is not the plan itself."""
    if re.fullmatch(r"https?://\S+", pointer):
        return None
    if not workflow_value(pointer) or re.search(r"\s", pointer):
        return f"its source '{pointer[:60]}' is no web address or file path"
    target = Path(pointer).expanduser()
    target = target if target.is_absolute() else Path(evidence).parent / target
    if not target.is_file():
        return f"its source {pointer} is no existing file"
    if target.resolve() == Path(evidence).resolve():
        return "its source is the plan itself"
    return None


def human_grilled_errors(values, raw, evidence, design, ours_digest):
    """A design settled with the human by one of Matt's interview skills (a grilling session, a wayfinder
    human-in-the-loop ticket, a triage grilling) names it in one
    `Human-grilled: <skill> <id> | <source> | sha256:<design digest>` line. The checker proves the form, that the
    source is a web address or an existing file, and that the design is the one the line was written for; the lead
    verifies that the human interview happened, as for the scope's Accepted: line."""
    problems = []
    if design_parts(raw)[1]:
        problems.append("Grilling evidence: " + UNCLOSED_MESSAGE.format(evidence))
    if re.search(r"(?mi)^[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?Accepted:", design):
        problems.append("Grilling evidence puts an Accepted: line in Design decisions; the human's quote covers "
                        "scope only, so design decisions rest on a Griller: or a Human-grilled: line")
    if len(values) != 1:
        return problems + [f"Design decisions carry one Human-grilled: line, found {len(values)}"]
    shape = "'<grill-with-docs|grill-me|triage|wayfinder> <id> | <web address or file> | sha256:<design digest>'"
    match = re.fullmatch(r"(%s)\s+(\S.*?)\s+\|\s+(\S.*?)\s+\|\s+sha256:([0-9a-f]{64})" % "|".join(HUMAN_GRILLERS),
                         values[0].strip(), re.I)
    if not match or not workflow_value(match.group(2)):
        return problems + [f"Human-grilled needs {shape}, found '{values[0].strip()[:80]}'"]
    pointer = human_pointer_problem(match.group(3).strip(), evidence)
    if pointer:
        problems.append(f"Human-grilled: {pointer}")
    if ours_digest and match.group(4) != ours_digest:
        problems.append("Human-grilled: the design decisions changed after the human interview: it recorded "
                        f"sha256:{match.group(4)}, these hash to sha256:{ours_digest} (print it with "
                        "`validate_contracts.py design-digest <plan>` once the human has seen this design)")
    return problems


def griller_errors(accepted, raw, evidence, executors, parent_problem, read_text, body_digest):
    """Accepted means grilled by someone else: the design decisions must name a griller task that holds up."""
    design = "\n".join(block for heading, block in sections(accepted, 2) if heading.lower().startswith("design decisions"))
    named = re.findall(r"(?mi)^Griller:[ \t]*(\S.*)$", design)
    humans = re.findall(r"(?mi)^Human-grilled:[ \t]*(\S.*)$", design)
    if not named and humans:
        return human_grilled_errors(humans, raw, evidence, design, ours_digest=design_parts(raw)[0])
    if not named:
        return ["Grilling evidence needs a Griller: line in Design decisions: accepted means grilled by an agent "
                "other than the executor, and a plan only the lead wrote names none; a design Matt's own interview "
                "skills settled with the human names a Human-grilled: line instead"]
    problems = [parent_problem] if parent_problem else []
    ours, ambiguous = design_parts(raw)
    if ambiguous:
        problems.append("Grilling evidence: " + UNCLOSED_MESSAGE.format(evidence))
    if re.search(r"(?mi)^[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?Accepted:", design):
        problems.append("Grilling evidence puts an Accepted: line in Design decisions; the human's quote covers "
                        "scope only, so design decisions rest on a Griller:")
    unmet = []
    for value in named:
        found = griller_task_errors(value.strip(), evidence, ours, executors, read_text, body_digest)
        if not found:
            return problems
        unmet.extend(found)
    return problems + unmet


def griller_task_errors(value, evidence, ours, executors, read_text, body_digest):
    pin = re.fullmatch(r"sha256:([0-9a-f]{64})\s*\|\s*(.+)", value, re.I)
    if not pin:
        return [f"Griller needs 'sha256:<digest> | <griller task file>', found '{value[:80]}'"]
    target = workflow_path(pin.group(2).strip(), evidence)
    try:
        text = read_text(target)
    except (OSError, UnicodeError) as e:
        return [f"Griller task {target} unavailable: {e}"]
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != pin.group(1).lower():
        return [f"Griller task {target} changed since the evidence pinned it; reconcile it before proceeding"]
    problems = []
    try:
        invalid = (validate_receipt(text, str(target)) + validate_brief(text, str(target))
                   + validate_workflow(text, target, "entry", require_loads=True, receipt=True,
                                       read_text=read_text, body_digest=body_digest))
    except (OSError, ValueError) as e:
        invalid = [f"invalid Workflow record: {e}"]
    if invalid:
        problems.append(f"Griller task {target} receipt does not validate (receipt --matt): " + "; ".join(invalid))
    grilling = (Path.home() / ".agents" / "skills" / "grilling" / "SKILL.md").resolve()
    if grilling not in workflow_procedure_paths(text, target):
        problems.append(f"Griller task {target} has no grilling read record: it must list {grilling} as a "
                        "Procedure and record the complete read in its latest return")
    portion = split_returns(text)[-1][1]
    latest = visible(portion)
    if scan_markdown(portion)[1]:
        problems.append(f"Griller task {target}: " + UNCLOSED_MESSAGE.format(target))
    problems.extend(griller_frontier_errors(target, latest))
    problems.extend(griller_binding_errors(target, latest, evidence, ours))
    names = done_means_names(text)
    unpassed = [f"{found[0]}: {found[1]}" for body in
                (b for h, b in sections(latest, 3) if h.lower().startswith("claims"))
                for found in (claim_line(line.strip(), names) for line in body.splitlines())
                if found and found[1] != "passed"]
    if unpassed:
        problems.append(f"Griller task {target}: the griller's return reports a failed or untested claim "
                        f"({'; '.join(unpassed)}); a griller that did not pass its own claims has not grilled the plan")
    fields, _, _ = parse_frontmatter(text)
    owner = (fields or {}).get("owner", "")
    if owner.strip().casefold() in executors:
        problems.append(f"Griller task {target} is owned by {owner}, the same agent as the "
                        f"{executors[owner.strip().casefold()]} Executor; accepted means grilled by someone else")
    return problems


def griller_frontier_errors(target, latest):
    problems = []
    stated = re.findall(r"(?mi)^Frontier:[ \t]*(.*?)[ \t]*$", latest)
    if [line.lower() for line in stated] != ["empty"]:
        found = "none" if not stated else f"'Frontier: {stated[0]}'" if len(stated) == 1 else f"{len(stated)} lines"
        problems.append(f"Griller task {target} does not return an empty frontier: its latest return needs "
                        f"exactly one 'Frontier: empty' line, found {found}")
    return problems


def griller_binding_errors(target, latest, evidence, ours):
    """The griller's latest return names the plan it grilled and the digest of that plan's design decisions."""
    digests = re.findall(r"(?mi)^Design digest:[ \t]*(.*?)[ \t]*$", latest)
    plans = re.findall(r"(?mi)^Plan path:[ \t]*(.*?)[ \t]*$", latest)
    problems = []
    if len(digests) != 1 or not re.fullmatch(r"sha256:[0-9a-f]{64}", digests[0], re.I):
        problems.append(f"Griller task {target} does not bind itself to the design decisions: its latest return needs "
                        "exactly one 'Design digest: sha256:<digest>' line (validate_contracts.py design-digest <plan> "
                        f"prints it), found {len(digests)}")
    elif ours and digests[0][len("sha256:"):].lower() != ours:
        problems.append(f"Griller task {target} recorded design digest {digests[0]}, but these design decisions hash to "
                        f"sha256:{ours}: the griller did not grill these design decisions; a design edit needs a new "
                        "griller return, a scope edit does not")
    if len(plans) != 1 or not workflow_value(plans[0]):
        problems.append(f"Griller task {target} does not name the plan it grilled: its latest return needs exactly one "
                        f"'Plan path: <plan>' line, found {len(plans)}" + (placeholder_note(plans[0]) if len(plans) == 1 else ""))
    else:
        named = workflow_path(plans[0], target)
        try:
            same = os.path.samefile(named, evidence)
        except OSError:
            same = False
        if not same:
            problems.append(f"Griller task {target} names plan {named}, not {evidence}: the griller did not grill this plan")
    return problems


def visible(text):
    """What a reader sees of a return: fenced examples and HTML comments (an unclosed one runs to the end) are dropped."""
    return "\n".join(row.shown for row in scan_markdown(text)[0] if not row.fenced)


def workflow_procedure_paths(text, record):
    """Resolved paths of the Procedure lines in the Workflow section ahead of any return."""
    found = set()
    for heading, block in sections(workflow_text(text).split("\n## Return", 1)[0], 2):
        if heading.lower() == "workflow":
            for key, value in re.findall(r"(?mi)^[ \t]*(?:- )?(procedures?|required skill paths):[ \t]*(.*)$", block):
                parts = [value] if key.lower() == "procedure" else value.split(",")
                found.update(workflow_path(part.strip(), record).resolve() for part in parts if part.strip())
    return found


def checked_loads(load_values, executor, record, bodies, read_text, body_digest):
    """Check `Loaded:` values as a record's own gate does: (loads, stale, errors). `loads` holds each body of `bodies`
    that a well-formed, complete read by `executor` matches at its current digest; `stale` the bodies read at another."""
    loads, stale, errors = set(), [], []
    executor += ":"
    for value in load_values:
        target, separator, evidence = value.partition("|")
        evidence = evidence.strip()
        proof = re.fullmatch(r"sha256:([0-9a-f]{64})\s+(?:bytes:([0-9]+)\s+)?(.+)",
                             evidence[len(executor):].strip(), re.I)
        if (not separator or not workflow_value(target.strip())
                or not evidence.startswith(executor)
                or not proof or not workflow_value(proof.group(3))):
            errors.append("Loaded needs '<body path> | <executor>: sha256:<body digest> [bytes:<n>] <read pointer>'"
                          + placeholder_note(target.strip(), proof.group(3) if proof else ""))
        elif proof.group(3).lower().startswith("bytes:"):
            errors.append("Loaded byte count must be a nonnegative integer followed by a read pointer")
        elif re.search(r"(?i)^(?:partial|truncated|excerpt|snippet|metadata[- ]only|description[- ]only|frontmatter[- ]only)\b|\bcoverage:\s*(?:partial|truncated)\b", proof.group(3)):
            errors.append(f"Loaded declares a partial read of {target.strip()}; load the complete body before work")
        else:
            loaded_path = workflow_path(target.strip(), record).resolve()
            if loaded_path in bodies:
                try:
                    data = read_text(loaded_path).encode("utf-8") if proof.group(2) else None
                    digest = hashlib.sha256(data).hexdigest() if data is not None else body_digest(loaded_path)
                    if digest != proof.group(1).lower():
                        stale.append(loaded_path)
                    elif data is not None and len(data) != int(proof.group(2)):
                        errors.append(f"Loaded byte count differs from {loaded_path}; record the complete read")
                    else:
                        loads.add(loaded_path)
                except OSError as e:
                    errors.append(f"Loaded body cannot be checked: {e}")
    return loads, stale, errors


def parent_router_gaps(fields, record, read_text, pool, body_digest):
    """What the parent State lacks for a worker to leave out the router bodies: '' when its Workflow, outside comments
    and fences, lists both ask-matt and engineering-workflow as Procedure and has a Loaded line for each that its own
    gate accepts: well formed, by the parent's Executor, at the body's current digest."""
    if not fields.get("state"):
        return "this record names no parent State:"
    target = workflow_path(fields["state"].split("#", 1)[0], record)
    try:
        text = visible(read_text(target))
    except (OSError, UnicodeError) as e:
        return f"State {target} cannot be read ({e})"
    blocks = [b for h, b in sections(text.split("\n## Return", 1)[0], 2) if h.lower() == "workflow"]
    executors = [v.strip() for b in blocks for v in re.findall(r"(?mi)^[ \t]*(?:- )?Executor:[ \t]*(\S.*)$", b)]
    executor = executors[0] if len(executors) == 1 else ""
    routers = [(pool / n / "SKILL.md").resolve() for n in ("ask-matt", "engineering-workflow")]
    listed = workflow_procedure_paths(text, target)
    gaps = [f"no 'Procedure:' line for {body}" for body in routers if body not in listed]
    if len(executors) != 1:
        gaps.append(f"{len(executors)} 'Executor:' lines, so no Loaded line can be matched to its Executor")
    for body in routers:
        lines = [v.strip() for b in blocks for v in re.findall(r"(?mi)^[ \t]*(?:- )?Loaded:[ \t]*(\S.*)$", b)
                 if workflow_path(v.partition("|")[0].strip(), target).resolve() == body]
        if not lines:
            gaps.append(f"no 'Loaded:' line for {body}")
            continue
        refused = []
        for value in lines:
            loads, stale, errors = checked_loads([value], executor, target, {body}, read_text, body_digest)
            if body in loads:
                break
            refused.append(f"'Loaded: {value}', which " + (
                "is stale: the body changed since that read" if stale else
                f"its own gate refuses ({errors[0]}; its Executor is '{executor}')" if errors else "does not load it"))
        else:
            gaps.extend(refused)
    return f"State {target} has " + "; ".join(gaps) if gaps else ""


def parent_executors(fields, record, read_text):
    """Whom a griller must differ from: this record's Executor and, for a worker brief, its parent State's."""
    names = {fields.get("executor", "").strip().casefold(): "record's"}
    problem = None
    if fields.get("state"):
        target = workflow_path(fields["state"].split("#", 1)[0], record)
        reason = "it has no 'Executor:' line in its '## Workflow' section"
        try:
            state = workflow_text(read_text(target))
        except (OSError, UnicodeError) as e:
            state, reason = "", f"it cannot be read ({e})"
        parents = set()
        for heading, block in sections(state, 2):
            if heading.lower() == "workflow":
                for name in re.findall(r"(?mi)^[ \t]*(?:- )?Executor:[ \t]*(\S.*)$", block):
                    parents.add(name.strip().casefold())
        for name in parents:
            names.setdefault(name, "parent's")
        if not parents:
            problem = f"cannot determine the parent's Executor from State {target}: {reason}, so no griller can be shown to differ from it"
    names.pop("", None)
    return names, problem


# ---------------------------------------------------------------- required steps, cuts and read order

STEP_ROUTES = ("research", "plan", "build", "debug", "review")  # the routes a record's `Route` line may name
STEPS_SECTION = "Required steps"
STEPS_COLUMNS = ("Route", "Branch", "Step", "Skills", "Evidence", "Gate", "Boundary", "Offers", "Anchor")
ROUTE_BRANCHES = {"research": (None,), "plan": (None,), "build": ("yes", "no"), "debug": (None,), "review": (None,),
                  "triage": (None,), "wayfinder": ("chart", "work")}
READ_NOTES = []  # timing the record leaves unverified, printed after a pass; main() resets it per run
CUT_SOURCE_LIMIT = 2 * 1024 * 1024  # the per-file ceiling of the Herdr adapter's bounded reader, so both say the same
STAMP_RE = re.compile(r"(?i)(?<![\w-])at:\s*(\d\S*)")  # case and a space after the colon do not matter; "looked at: it" is prose


def step_key(text):
    """A checklist label or step name, compared as words: case, punctuation and a leading 'to' do not matter."""
    words = re.findall(r"[a-z0-9]+", text.split(":", 1)[0].casefold())
    return " ".join(words[1:] if words[:1] == ["to"] and len(words) > 1 else words)


def step_matches(step, label):
    """`label` is a step_key: only the words before the label's ':' (or the whole label) name the step, so
    'Grilling skipped' and 'Review later' are not the steps 'grilling' and 'review'."""
    return label == step


class Step(NamedTuple):
    """One row of the workflow map's Required steps table. `skills` holds (name, required, phase): a required body
    must be in the record, at that phase only when one is named; `offers` holds (condition, skill)."""
    step: str
    skills: tuple
    evidence: str
    gate: str
    boundary: str
    offers: tuple
    anchor: str


def step_skills(cell):
    """`a!, b! (fix) or c` as ((name, required, phase), ...); None when a part is not that form."""
    skills = []
    for part in [] if cell == "-" else re.split(r",\s*|\s+or\s+", cell):
        found = re.fullmatch(r"([a-z][a-z0-9-]*)(!?)(?:\s+\(([a-z]+)\))?", part.strip())
        if not found:
            return None
        skills.append((found[1], bool(found[2]), found[3]))
    return tuple(skills)


def step_offers(cell):
    """`condition: skill; condition: skill` as ((condition, skill), ...); None when a part is not that form."""
    offers = []
    for part in [] if cell == "-" else cell.split(";"):
        found = re.fullmatch(r"\s*(\S.*?): ([a-z][a-z0-9-]*)\s*", part)
        if not found:
            return None
        offers.append((found[1], found[2]))
    return tuple(offers)


def read_steps(map_text):
    """The map's Required steps table, the one place that lists a route's steps: ({(route, branch): [Step, ...]},
    errors), in row order. `branch` is None where the route has none."""
    secs = [b for h, b in sections(map_text, 2) if h.casefold() == STEPS_SECTION.casefold()]
    if not secs:
        return {}, [f"needs the section '## {STEPS_SECTION}', which lists the steps each route and branch requires"]
    repeats = [t for t in map_headings(map_text) if t.casefold() == STEPS_SECTION.casefold()]
    if len(repeats) > 1:
        return {}, [f"has the section '## {STEPS_SECTION}' {len(repeats)} times; it needs exactly one"]
    header, rows = workflow_map_rows(secs[0])
    if tuple(header) != STEPS_COLUMNS:
        return {}, [f"'{STEPS_SECTION}' table needs the columns " + " | ".join(STEPS_COLUMNS)]
    shipped = {n for table in WORKFLOW_MAP_TABLES for n in table[4]}
    found, errors = {}, []
    for cells in rows:
        line = f"'| {' | '.join(cells[:3])} |'"
        if len(cells) != len(STEPS_COLUMNS):
            errors.append(f"'{STEPS_SECTION}' row {line} needs {len(STEPS_COLUMNS)} cells, found {len(cells)}")
            continue
        route, branch, step, skills, evidence, gate, boundary, offers, anchor = cells
        skills, offers = step_skills(skills), step_offers(offers)
        key = (route, None if branch == "-" else branch)
        if (route not in ROUTE_BRANCHES or key[1] not in ROUTE_BRANCHES[route]
                or not re.fullmatch(r"[a-z][a-z-]*", step)):
            errors.append(f"'{STEPS_SECTION}' row {line} needs a route of {', '.join(ROUTE_BRANCHES)}, its branch "
                          "or '-', and a lower-case step name")
        elif skills is None or offers is None or {n for n, *_ in skills + tuple((o[1],) for o in offers)} - shipped:
            errors.append(f"'{STEPS_SECTION}' row {line} names its skills as 'name[!] [(phase)]' and its offers as "
                          "'condition: skill', each a shipped skill")
        elif gate not in ("entry", "review", "accept") or not all(map(workflow_value, (evidence, boundary, anchor))):
            errors.append(f"'{STEPS_SECTION}' row {line} needs evidence, a gate of entry, review or accept, a "
                          "boundary and an anchor")
        elif step_key(step) in {step_key(row.step) for row in found.get(key, [])}:
            errors.append(f"repeats a step in the '{STEPS_SECTION}' rows of '{route}'")
        else:
            found.setdefault(key, []).append(Step(step, skills, evidence, gate, boundary, offers, anchor))
    for route, branches in ROUTE_BRANCHES.items():
        for branch in branches:
            if (route, branch) not in found:
                errors.append(f"has no '{STEPS_SECTION}' row for '{route}{', ' + branch if branch else ''}'; every "
                              "route, and each of its branches, needs its rows")
    return found, errors


def required_bodies(table, route, step, phase):
    """The skills whose bodies a record at `phase` holds for `step` of `route`, in row order."""
    return list(dict.fromkeys(name for (r, _), rows in table.items() if r == route for row in rows if row.step == step
                              for name, required, only in row.skills if required and only in (None, phase)))


def read_stamp(text):
    """('none' | 'bad' | 'ok', datetime) for the `at:<UTC time>` token in `text`."""
    m = STAMP_RE.search(text)
    if not m:
        return "none", None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%MZ"):
        try:
            return "ok", datetime.strptime(m.group(1), fmt)
        except ValueError:
            pass
    return "bad", None


def inherited_workflow_lines(fields, record, read_text, key):
    """Values of `key:` lines in the parent State's Workflow section (a worker inherits the parent's decisions)."""
    if not fields.get("state"):
        return []
    try:
        path = workflow_path(fields["state"].split("#", 1)[0], record)
        text = read_text(path)
        # A flow record stores paths under its own folder in a relative form; a worker's copy holds them in full.
        if re.search(r"(?m)^(?:- )?Flow: 1$", text):
            text = flow_module("flow_record").expanded(text, path)
        state = workflow_text(text)
    except (OSError, UnicodeError):
        return []
    found = []
    for heading, block in sections(state, 2):
        if heading.lower() == "workflow":
            found += [v.strip() for v in re.findall(r"(?mi)^[ \t]*(?:- )?" + key + r":[ \t]*(\S.*)$", block)]
    return found


def record_steps(map_steps, route, decision):
    """Step keys the map requires for the route and, on build, the recorded branch (both branches while none is
    recorded). Every route's steps when the route is not one the map lists, so a bad Route is reported once."""
    branch = re.match(r"multi-session:[ \t]*(yes|no)\b", decision or "", re.I)
    branch = branch.group(1).lower() if branch else None
    keys = {step_key(n) for (r, b), names in map_steps.items() for n in names
            if r == route and (route != "build" or branch in (None, b))}
    return keys or {step_key(n) for names in map_steps.values() for n in names}


def cut_source_problem(quote, source, record, read_text, label="Cut"):
    """Why a cut's source does not hold its quote: a path (with an optional #anchor) must exist and contain the
    quote. Any other pointer ("the user, in the chat of 2026-10-17") is the reviewer's to read."""
    ref = source.split("#", 1)[0].strip()
    if not re.fullmatch(r"\S+", ref) or not ("/" in ref or re.search(r"\.[A-Za-z0-9]{1,6}$", ref)):
        return None
    target = workflow_path(ref, record)
    too_big = (f"{label} source {ref} is larger than {CUT_SOURCE_LIMIT} bytes ({target}); "
               "cite the part the human wrote in a smaller file")
    try:
        if os.stat(target).st_size > CUT_SOURCE_LIMIT:  # before the read, so every reader gives this one answer
            return too_big
        text = read_text(target)
    except (OSError, UnicodeError) as e:
        return f"{label} source {ref} is unavailable at {target} ({e})"
    if len(text.encode("utf-8")) > CUT_SOURCE_LIMIT:  # grew between the stat and the read
        return too_big
    if not quote_in(quote, text):
        return f"{label} source {ref} does not contain the quote {quote.strip()[:60]!r} ({target})"
    return None


def quote_in(quote, text):
    """Whether `text` holds the quoted words, case, spacing and the surrounding quote marks aside."""
    def words(s):
        return " ".join(s.casefold().split())
    return words(quote.strip(" \t\"'\u201c\u201d\u2018\u2019")) in words(text)


def stated_grilling_errors(value, route, decision, record, read_text):
    """`Grilling: n/a: stated: <quote> | <source>`: a small build whose request already states the behaviour
    (Ask Matt: tdd on its own) owes no interview. The record cannot be its own source."""
    if route != "build":
        return ["Grilling 'n/a: stated:' is only a build's; this route keeps its own rule"]
    if not re.match(r"multi-session:[ \t]*no\b", decision or "", re.I):
        return ["Grilling 'n/a: stated:' is for a small build: record 'Route decision: multi-session: no; reason: ...' "
                "first; 'multi-session: yes' needs its interview"]
    if not quote_has_source(value):
        return ["Grilling 'n/a: stated:' needs a quote and a source, 'n/a: stated: <the request's own words> | <where>'"
                + placeholder_note(value)]
    quote, _, source = value.strip().rpartition(" | ")
    if workflow_path(source.split("#", 1)[0].strip(), record).resolve() == record.resolve():
        return ["Grilling 'n/a: stated:' cites the record that holds it; cite where the request was made"]
    problem = cut_source_problem(quote, source, record, read_text, "Grilling")
    return [problem] if problem else []


def cut_errors(values, known, read_text):
    """Parse `Cut: <steps> | <the human's quote> | <source pointer>` lines, each paired with the record that holds it:
    (set of cut step keys, errors). `known` is the step keys of the record's route and branch."""
    cut, errors = set(), []
    for value, record in values:
        steps, bar, rest = value.partition(" | ")
        names = [n.strip() for n in steps.split(",") if n.strip()]
        if not names or not bar or not workflow_value(steps) or not quote_has_source(rest):
            errors.append("Cut needs the human's quote and a source pointer, "
                          f"'Cut: <steps> | <the human's own words> | <where they said it>', found '{value[:80]}'; "
                          "only the human cuts a step, and the lead cannot cut one itself" + placeholder_note(value))
            continue
        quote, _, source = rest.strip().rpartition(" | ")
        problem = cut_source_problem(quote, source, record, read_text)
        if problem:
            errors.append(problem)
            continue
        for name in names:
            if step_key(name) not in known:
                errors.append(f"Cut names '{name}', which is not a step the workflow map requires for this record's "
                              "route and branch")
            else:
                cut.add(step_key(name))
    return cut, errors


def required_step_errors(map_steps, route, decision, phase, gate, checklist, cut, map_path, mode=None, last=None):
    """Steps the workflow map requires for the route and the recorded branch, due when a later step is done,
    at the review gate (the steps before review), and at the accept gate or the report phase (all of them).
    A step still ahead of the record is pending, never a skip. `mode` picks wayfinder's rows; `last` ends the route
    early."""
    branch = re.match(r"multi-session:[ \t]*(yes|no)\b", decision or "", re.I)
    branch = branch.group(1).lower() if branch else None
    lists = {b: [step_key(n) for n in names] for (r, b), names in map_steps.items() if r == route}
    shown = {step_key(n): n for (r, _), names in map_steps.items() if r == route for n in names}
    if not lists:
        return []
    unknown = route == "build" and branch is None
    steps = lists["yes"] if unknown else lists.get(branch if route == "build" else mode, [])
    if last:
        steps = steps[:steps.index(last) + 1]
    label = f"{route}, multi-session: {branch}" if route == "build" and branch else route
    done = {i for i, step in enumerate(steps)
            for mark, text in checklist if mark != " " and step_matches(step, step_key(text))}
    listed = {i for i, step in enumerate(steps) for _, text in checklist if step_matches(step, step_key(text))}
    frontier = max(done, default=0)
    if gate == "review" and "review" in steps:
        frontier = max(frontier, steps.index("review"))
    if gate == "accept" or phase in ("report", "deliver"):
        frontier = len(steps)
    owed = [(i, step) for i, step in enumerate(steps[:frontier]) if i not in done and step not in cut]
    if unknown and any(step not in lists["no"] for _, step in owed):
        return ["Route decision is not recorded: the workflow map's required steps for build depend on Ask Matt's "
                "multi-session branch, and the record is already past the steps that differ. Record it "
                "('Route decision: multi-session: yes; spec: ...; tickets: ...' or 'multi-session: no; reason: ...') "
                "before the work that depends on it"]
    return [f"Phase checklist is missing the required step '{shown[step]}' for route {label}: the workflow map "
            f"requires it ({map_path.name}) and the record is past it"
            + ("; it is listed but not done" if i in listed else "")
            + f". Only the human can cut it: record 'Cut: {shown[step]} | <the human's own words> | <where they said it>'"
            for i, step in owed]


ROUTER_SKILLS = {"ask-matt", "engineering-workflow"}  # read at entry, whatever the phase
PHASE_WORDS = set().union(*ROUTE_PHASES.values())


def workflow_map_phases(map_text):
    """{skill: {phase, ...}}: the phase words each map row's 'Route and phase' cell names after a colon, before any
    parenthesis. A row that names none (all: any phase boundary) maps to an empty set."""
    found = {}
    steps = next((b for h, b in sections(map_text, 2) if h.casefold() == STEPS_SECTION.casefold()), "")
    for line in map_text.replace(steps, "").splitlines() if steps else map_text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or map_separator(line) or len(cells) < 2:
            continue
        words = set()
        for segment in cells[1].split("(")[0].split(";"):
            _, colon, after = segment.partition(":")
            if colon:
                words |= set(re.findall(r"[a-z]+", after.casefold())) & PHASE_WORDS
        found.setdefault(cells[0], words)
    return found

# The step a body's map row governs when the row's own phase word is not it (correction 28.2): the grilling bodies
# govern grilling, the producers their own step, tdd implement, team-lead implement too (a lead may begin alone and take on
# workers once tickets exist; both are fix on the debug route, see late_read_errors), code-review review,
# writing-for-agents (loaded with retro) retro; ddd-scope and ddd-ground serve the research and plan phases, which have
# no start step and precede implement.
GOVERNED_STEP = {
    **dict.fromkeys(("grilling", "grill-with-docs", "domain-modeling"), {"grilling"}),
    "grill-me": {"grilling", "resolve"},
    "to-spec": {"to-spec"}, "to-tickets": {"to-tickets"}, "implement": {"implement"}, "tdd": {"implement"},
    "team-lead": {"implement"},
    "code-review": {"review"}, "retro": {"retro"}, "writing-for-agents": {"retro"},
    "ddd-scope": {"implement"}, "ddd-ground": {"implement"},
}


def valid_start_steps(map_steps):
    """The names `Check: start <step>` may carry: the map's Required steps and the routes' phase words."""
    return {name for names in map_steps.values() for name in names} | PHASE_WORDS


def start_times(checks, valid=None):
    """({step: [time, ...]}, errors) from the passed `Check: start <step> | passed | ... at:<UTC time>` lines. With
    `valid`, a start Check naming anything else is an error: an unknown name would leave every read unheld."""
    starts, errors = {}, []
    for value in checks:
        parts = [p.strip() for p in value.split("|", 2)]
        named = re.fullmatch(r"start[ \t]+(.+)", " ".join(parts[0].casefold().split()))
        if named and valid is not None and named.group(1) not in valid:
            errors.append(f"Check '{parts[0]}' names an unknown step '{named.group(1)}': a start Check names a step of "
                          "the workflow map's Required steps or the route's phase word")
        elif named and len(parts) == 3 and parts[1] == "passed":
            state, when = read_stamp(parts[2])
            if state == "ok":
                starts.setdefault(named.group(1), []).append(when)
            elif state == "bad":
                errors.append(f"Check '{parts[0]}' has an at: stamp that is not an ISO-8601 UTC time "
                              "(2026-10-17T10:00:00Z)")
    return starts, errors


def strip_stamp(value):
    """`value` without its `at:<UTC time>` token."""
    m = STAMP_RE.search(value)
    return (value[:m.start()].rstrip() + value[m.end():]) if m else value


def route_decision_order_errors(value, inherited, checks):
    """A worker's Route decision is the parent State's. With stamped start Checks in the record, the decision carries
    an `at:` time no later than the earliest start Check of implement: the branch is recorded before execution."""
    def plain(text):
        return " ".join(strip_stamp(text).casefold().split())
    errors = []
    if inherited and plain(value) != plain(inherited[0]):
        errors.append(f"Route decision '{strip_stamp(value)[:60]}' differs from the parent State's "
                      f"'{strip_stamp(inherited[0])[:60]}': the branch is the parent's to record, not the worker's")
    starts, _ = start_times(checks)
    if starts:
        state, when = read_stamp(value)
        implement = min(starts.get("implement", []), default=None)
        if state == "none":
            errors.append("Route decision needs an at:<UTC time> (at:2026-10-17T10:00:00Z) because the record has "
                          "stamped start Checks: the branch must be recorded before execution, and an unstamped "
                          "branch cannot show that")
        elif state == "bad":
            errors.append("Route decision has an at: stamp that is not an ISO-8601 UTC time (2026-10-17T10:00:00Z)")
        elif implement and when > implement:
            errors.append(f"Route decision is stamped {when:%Y-%m-%dT%H:%M:%SZ}, after the "
                          f"{implement:%Y-%m-%dT%H:%M:%SZ} start Check of phase 'implement': the branch was recorded "
                          "after execution began")
    return errors


def hidden_workflow_errors(body):
    """Workflow-field lines under a later `## ` heading are outside the section the check reads, so they would count
    for nothing without a word. Under Done means and Phase checklist, `- <claim>: <check>` and `- [x] <item>` are
    their own grammar, so only an unlisted field line there is one the writer meant for the Workflow."""
    errors, after = [], False
    for heading, block in sections(visible(body), 2):
        if heading.lower() == "workflow":
            after = True
            continue
        if not after:
            continue
        listed_ok = heading.lower().startswith(("done means", "phase checklist"))
        hidden = [line.strip() for line in block.splitlines()
                  if (m := WORKFLOW_LINE_RE.match(line)) and m.group(1).lower() in WORKFLOW_FIELDS | WORKFLOW_REPEATED
                  and not (listed_ok and line.lstrip().startswith("- "))]
        if hidden:
            errors.append(f"'## {heading}' hides {len(hidden)} Workflow line(s) from the check, the first "
                          f"'{hidden[0][:60]}': keep every Workflow line above the next '## ' heading and put notes "
                          "below them")
    return errors


def implement_starts(checks):
    """(started, earliest): whether a passed `Check: start <implement phase>` exists, stamped or not, and the earliest
    stamped one as (time, step). The requirement needs only the line; the order rules need its stamp."""
    started = False
    for value in checks:
        parts = [p.strip() for p in value.split("|", 2)]
        named = re.fullmatch(r"start[ \t]+(.+)", " ".join(parts[0].casefold().split()))
        if named and strip_stamp(named.group(1)).strip() in BUILD_IMPLEMENT_PHASES and len(parts) == 3 and parts[1] == "passed":
            started = True
    stamped = [(when, step) for step, times in start_times(checks)[0].items() if step in BUILD_IMPLEMENT_PHASES
               for when in times]
    return started, min(stamped, default=None)


def implement_exemption_order_errors(value, start, step):
    """An Implement exemption covers a start Check of implement work only when it was recorded first."""
    state, when = read_stamp(value)
    if state == "bad":
        return ["Implement has an at: stamp that is not an ISO-8601 UTC time (2026-10-17T10:00:00Z)"]
    if state == "none":
        READ_NOTES.append(f"the Implement exemption has no at: time, so whether it was recorded before the "
                          f"{start:%Y-%m-%dT%H:%M:%SZ} start Check of {step} is unverified")
    elif when > start:
        return [f"Implement exemption is stamped {when:%Y-%m-%dT%H:%M:%SZ}, after the {start:%Y-%m-%dT%H:%M:%SZ} start "
                f"Check of {step}: record it before the work starts, or record the implement and tdd reads"]
    return []


def parent_implement_errors(fields, record, read_text, pool, body_digest):
    """Before implement work is dispatched, the lead's State holds its own implement and tdd reads or an exemption."""
    if any(re.fullmatch(r"n/a:\s*(docs-only|coordination):\s*(.+)", v, re.I)
           for v in inherited_workflow_lines(fields, record, read_text, "implement")):
        return []
    state = workflow_path(fields["state"].split("#", 1)[0], record)
    leads = {v.strip().casefold() for v in inherited_workflow_lines(fields, record, read_text, "executor")}
    read = set()
    for value in inherited_workflow_lines(fields, record, read_text, "loaded"):
        target, _, evidence = value.partition("|")
        who, _, proof = evidence.partition(":")
        digest = re.match(r"\s*sha256:([0-9a-f]{64})\s", proof, re.I)
        if target.strip() and who.strip().casefold() in leads and digest:
            body = workflow_path(target.strip(), state).resolve()
            try:
                if body_digest(body) == digest.group(1).lower():
                    read.add(body)
            except OSError:
                continue
    if {(pool / n / "SKILL.md").resolve() for n in ("implement", "tdd")} <= read:
        return []
    return [f"State {state} records neither its Executor's implement and tdd reads nor an 'Implement: n/a: "
            "coordination: <what workers own>' line: record one in the lead's Workflow before dispatching implement work"]


def stamp_check(path, value):
    """Append `Check: <value> at:<now>` after the last nonblank line of the record's one `## Workflow` section, so the
    time is the clock's, not a typed one. Returns the line written; raises ValueError and writes nothing otherwise."""
    parts = [p.strip() for p in value.split("|", 2)]
    if "\n" in value or "\r" in value:
        raise ValueError("the value must be one line")
    if len(parts) != 3 or parts[1] != "passed" or not workflow_value(parts[0]) or not workflow_value(parts[2]):
        raise ValueError("stamp takes '<step or claim> | passed | <evidence>'; a gate that failed gets no passed Check")
    if STAMP_RE.search(value):
        raise ValueError("the value already has an at: time; stamp writes the real one")
    path = path.resolve()
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    lines = text.splitlines(keepends=True)
    rows, unclosed, _ = scan_markdown(text)
    if unclosed:
        raise ValueError(UNCLOSED_MESSAGE.format(path))
    heads = [i for i, row in enumerate(rows) if not row.fenced and re.match(r"^##\s", row.line)]
    returns = [i for i in heads if re.match(r"^##\s+Return\b", rows[i].line)]
    workflow = [i for i in heads if (not returns or i < returns[0]) and rows[i].line[2:].strip().lower() == "workflow"]
    if len(workflow) != 1:
        raise ValueError(f"needs exactly one '## Workflow' section before any '## Return', found {len(workflow)}")
    end = next((i for i in heads if i > workflow[0]), len(lines))
    last = max(i for i in range(workflow[0], end) if lines[i].strip())
    line = f"Check: {value.strip()} at:{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"
    ending = "\r\n" if lines[0].endswith("\r\n") else "\n"
    if not lines[last].endswith("\n"):
        lines[last] += ending
    lines.insert(last + 1, line + ending)
    temp = path.with_name(f".{path.name}.stamp-{os.getpid()}")
    try:
        with open(temp, "w", encoding="utf-8", newline="") as f:
            f.write("".join(lines))
        os.chmod(temp, stat.S_IMODE(path.stat().st_mode))
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return line


def log_time(value):
    """A Claude Code log timestamp (`2026-10-31T21:25:10.917Z`, UTC) to the second, or None."""
    try:
        return datetime.strptime(str(value)[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


def log_text(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and isinstance(b.get("text"), str))


def session_loads(log, bodies):
    """({resolved body: [(time, how)]}, [compaction time], [(time, prompt text)], openings) from a Claude Code session
    log, for its own agent. A load is a complete body load; `openings` are a subagent's own [(time, Read or Bash, the
    file or command, its folder)], or None in a session's log.
    A Skill call counts when the harness injected the body under the skill's folder, a Read when its result covers
    every line from the first, `validate_contracts.py read` when its printed footer names the body, and any other
    shell output when it holds the whole current text of one of `bodies` ({path: text}). In a session's log the events
    of a subagent (`isSidechain`) are that subagent's, not the agent's; a log whose user and assistant rows are all one
    subagent's is that subagent's own."""
    rows = []
    for line in log.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    talk = [row for row in rows if row.get("type") in ("user", "assistant")]
    agents = {row["agentId"] if isinstance(row.get("agentId"), str) else None for row in talk}
    own = len(agents) == 1 and None not in agents and all(row.get("isSidechain") for row in talk)
    if not own:
        rows = [row for row in rows if not row.get("isSidechain")]
    uses = {}
    for row in rows:
        if row.get("type") == "assistant":
            for block in (row.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    uses[block.get("id")] = (log_time(row.get("timestamp")), block.get("name"), block.get("input"),
                                             row.get("cwd") or ".")
    if not uses:
        raise ValueError("the log records no tool calls, so it is not a Claude Code session log (.jsonl)")
    loads, compactions, prompts, openings = {}, [], [], []
    for row in rows:
        if row.get("type") == "system" and row.get("subtype") == "compact_boundary":
            compactions.append(log_time(row.get("timestamp")))
        if row.get("type") != "user":
            continue
        content = (row.get("message") or {}).get("content")
        origin = row.get("origin")
        # A continued subagent gets its next task as a meta row from the agent that launched it.
        task = own and isinstance(origin, dict) and origin.get("kind") == "coordinator"
        if (task or not row.get("isMeta")) and not row.get("isCompactSummary") and (isinstance(content, str) or (
                isinstance(content, list) and all(isinstance(b, dict) and b.get("type") == "text" for b in content))):
            prompts.append((log_time(row.get("timestamp")), log_text(content), row.get("cwd") or "."))
        use = uses.get(row.get("sourceToolUseID"))
        if row.get("isMeta") and use and use[1] == "Skill":
            folder = re.match(r"Base directory for this skill: (.+)", log_text(content))
            if folder:
                loads.setdefault((Path(folder.group(1).strip()) / "SKILL.md").resolve(), []).append((use[0], "Skill"))
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict) or block.get("type") != "tool_result" or block.get("is_error"):
                continue
            use = uses.get(block.get("tool_use_id"))
            if not use:
                continue
            if use[0] and use[1] in ("Read", "Bash") and isinstance(use[2], dict):
                openings.append((use[0], use[1], str(use[2].get("file_path") or use[2].get("command") or ""), use[3]))
            result = row.get("toolUseResult")
            file = result.get("file") if use[1] == "Read" and isinstance(result, dict) else None
            if (isinstance(file, dict) and file.get("filePath") and file.get("startLine") == 1
                    and file.get("numLines") == file.get("totalLines")):
                loads.setdefault(Path(file["filePath"]).resolve(), []).append((use[0], "Read"))
            elif use[1] == "Bash":
                output = log_text(block.get("content"))
                for target, digest in re.findall(r"-- end of body (.+?) \| sha256:([0-9a-f]{64}) bytes:[0-9]+ --", output):
                    body = Path(target).resolve()
                    if body in bodies and digest == hashlib.sha256(bodies[body].encode("utf-8")).hexdigest():
                        loads.setdefault(body, []).append((use[0], "the read command"))
                for body, whole in bodies.items():
                    if whole.strip() and whole.strip() in output:
                        loads.setdefault(body, []).append((use[0], "shell output"))
    return loads, [c for c in compactions if c], [p for p in prompts if p[0]], openings if own else None


def names_brief(prompt, cwd, brief):
    """Whether `prompt` names the file `brief` (resolved), by an absolute path or one relative to `cwd`."""
    for token in re.findall(rf"(?<![\w./~-])([\w./~-]*{re.escape(brief.name)})(?![\w-])", prompt):
        path = Path(token).expanduser()
        if (path if path.is_absolute() else Path(cwd) / path).resolve() == brief:
            return True
    return False


def opens_brief(tool, what, cwd, brief):
    """Whether a Read of the file `what`, or the shell command `what` from `cwd` or a folder it goes to, is of `brief`."""
    if tool == "Read":
        return Path(cwd, os.path.expanduser(what)).resolve() == brief
    folders = [found.strip("'\"") for found in re.findall(r"""\bcd\s+("[^"]*"|'[^']*'|[^\s;&|)]+)""", what)]
    return any(names_brief(what, Path(cwd, os.path.expanduser(folder)), brief) for folder in (".", *folders))


def load_proof(text, record, log):
    """(errors, proofs). The log must be the session that received the brief: a prompt there names the brief's file.
    Each body the brief selects must be loaded completely in it after the last compaction before the first start
    Check and before that Check, so the body was in context when the work began; and no `Loaded:` line of the latest
    return may claim a time before that load."""
    selected = sorted(workflow_procedure_paths(text, record))
    if not selected:
        return ["the brief selects no body (no Procedure: line), so there is nothing to prove"], []
    bodies = {}
    for body in selected:
        try:
            bodies[body] = regular_text(body)
        except (OSError, UnicodeError):
            continue
    loads, compactions, prompts, openings = session_loads(log, bodies)
    _, portion = split_returns(text)[-1]
    claims = {}
    for value in re.findall(r"(?mi)^\s*(?:- )?Loaded:\s*(.+)$", workflow_text(portion)):
        claims.setdefault(workflow_path(value.partition("|")[0].strip(), record).resolve(), []).append(value)
    starts = start_times(re.findall(r"(?mi)^\s*(?:- )?Check:\s*(.+)$", workflow_text(text)))[0]
    work = min((when for times in starts.values() for when in times), default=None)
    if not work:
        return ["the brief has no stamped start Check ('Check: start <step> | passed | ... at:<UTC>'), so the time "
                "the work began, which every load must precede, is unknown"], []
    brief = Path(record).resolve()
    if not any(when <= work and names_brief(prompt, cwd, brief) for when, prompt, cwd in prompts):
        return [f"this log never received {brief.name}: no prompt in it names the brief before the work began, so it "
                "is not the worker's session"], []
    # A message may name a brief only to say that another agent has it.
    if openings is not None and not any(when <= work and opens_brief(*call, brief) for when, *call in openings):
        return [f"this sub-agent never opened {brief.name} itself before the work began, so nothing shows the brief "
                "was its own"], []
    cutoff = max((c for c in compactions if c <= work), default=None)
    errors, proofs = [], []
    for body in selected:
        events = sorted(event for event in loads.get(body, []) if event[0])
        if not events:
            errors.append(f"{body}: the session log records no complete load of it (a Skill call, a Read of every "
                          "line, `validate_contracts.py read`, or shell output holding the whole body)")
            continue
        held = [event for event in events if (not cutoff or event[0] >= cutoff) and event[0] <= work]
        if not held:
            before = [event for event in events if event[0] <= work]
            if before:
                errors.append(f"{body}: its last load before the work, {before[-1][0]:%Y-%m-%dT%H:%M:%SZ}, came before "
                              f"the {cutoff:%Y-%m-%dT%H:%M:%SZ} compaction, so it was out of context when the work began")
            else:
                errors.append(f"{body}: first loaded {events[0][0]:%Y-%m-%dT%H:%M:%SZ} by {events[0][1]}, after the "
                              f"{work:%Y-%m-%dT%H:%M:%SZ} start Check: the read came after the work began")
            continue
        first = events[0][0]
        claim_errors = []
        for value in claims.get(body, []):
            stamp = STAMP_RE.search(value.partition("|")[2])
            state, when = read_stamp(value.partition("|")[2])
            if state != "ok":
                claim_errors.append(f"{body}: its Loaded line has no readable at: time, so it cannot be held to the "
                                    "log")
            elif when < (first.replace(second=0) if stamp.group(1).count(":") == 1 else first):
                claim_errors.append(f"{body}: its Loaded line claims at:{stamp.group(1)}, before the log's first load "
                                    f"at {first:%Y-%m-%dT%H:%M:%SZ}: the stamp was not taken from the read")
        errors += claim_errors
        if not claim_errors:
            proofs.append(f"proven: {body} by {held[0][1]} at {held[0][0]:%Y-%m-%dT%H:%M:%SZ}")
    return errors, proofs


def read_identity(target, record):
    """The body a `Loaded:` path names: the path resolved from the record's folder, as the load check resolves it."""
    path = workflow_path(target, record)
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return path


def pool_roles(pool):
    """{resolved SKILL.md: [pool entry names, sorted]} for the canonical pool, built once per check. An entry whose
    SKILL.md does not exist or does not resolve (dangling, cyclic) cannot be any read's body, so it is skipped. A pool
    that does not exist has no roles; a pool or entry that exists but cannot be read raises PermissionError or OSError,
    since no role can then be told from an unregistered one."""
    roles = {}
    try:
        entries = sorted(pool.iterdir())
    except FileNotFoundError:
        return roles
    for entry in entries:
        try:
            body = (entry / "SKILL.md").resolve()
            body.stat()  # is_file() reports an unreadable body as absent (3.14); stat() raises PermissionError
            if body.is_file():
                roles.setdefault(body, []).append(entry.name)
        except PermissionError:
            raise
        except (OSError, RuntimeError):
            continue
    return roles


def read_skill_names(body, roles):
    """The skills a resolved body stands for: its canonical pool names, else (an unregistered or custom reference)
    the name of the folder it sits in."""
    return roles.get(body) or ([body.parent.name] if body.name == "SKILL.md" else [""])


def late_read_errors(load_values, checks, phase, map_phases, valid=None, *, record, procedures, pool=None, route=None,
                     held_names=frozenset()):
    """A body is held when the work promised it: it has a `Procedure:` line (`procedures`), or it is an entry body,
    one with a GOVERNED_STEP or one the route's steps load (`held_names`). Any other `Loaded:` body was reached mid-step: recorded, never late. Every body a gate
    requires needs a `Procedure:` line, so none escapes. A held body is on time when at least one `Loaded:` read of it
    is stamped no later than the earliest passed start Check (`Check: start <step> | passed | ... at:<UTC time>`) of
    the step its map row governs: any step for the entry bodies, the row's own step otherwise, and the record's
    `Phase` for a body whose row names none. A later reload never makes an earlier on-time read late; a body with no on-time read is refused. Order evidence
    the record writes about itself; an unstamped line stays unverified. The body a path resolves to (from the
    record's folder) is its identity: it groups the reads, whatever the path is called. The skill comes from the
    canonical pool entries that resolve to that body (`pool`, default ~/.agents/skills), not from its folder's
    incidental name; pool names sharing one body hold the read to the earliest of their governed steps. On the debug
    route tdd and team-lead govern `fix`, where the fix is made, and on every other route `implement`."""
    starts, errors = start_times(checks, valid)
    pool = pool or Path.home() / ".agents" / "skills"
    try:
        roles = pool_roles(pool)
    except OSError as e:
        return errors + [f"the skill pool {pool} cannot be read ({e}): a read's skill comes from the pool entry "
                         "that resolves to its body, so no Loaded read can be timed until every pool entry can be read"]
    bodies, unstamped = {}, 0
    for value in load_values:
        target = value.partition("|")[0].strip()
        state, when = read_stamp(value.partition("|")[2])
        bodies.setdefault(read_identity(target, record), []).append((target, state, when))
    for body, reads in bodies.items():
        target = reads[0][0]
        names = read_skill_names(body, roles)
        if ROUTER_SKILLS.intersection(names):
            wanted = set(starts)
        else:
            governed = lambda n: {"fix"} if n in ("tdd", "team-lead") and route == "debug" else GOVERNED_STEP.get(n) or map_phases.get(n) or set()
            wanted = set().union(*(governed(n) for n in names)) or {phase}
        held = {step: min(times) for step, times in starts.items() if step in wanted}
        for _, state, _ in reads:
            if state == "bad":
                errors.append(f"Loaded {target} has an at: stamp that is not an ISO-8601 UTC time (2026-10-17T10:00:00Z)")
        if any(state == "bad" for _, state, _ in reads):
            continue
        if not (body in procedures or ROUTER_SKILLS.intersection(names) or GOVERNED_STEP.keys() & set(names)
                or held_names & set(names)):
            continue
        stamped = [when for _, state, when in reads if state == "ok"]
        if not held or not stamped:
            unstamped += len(reads)
            continue
        step, start = min(held.items(), key=lambda item: item[1])
        if min(stamped) > start:
            errors.append(f"Loaded {target} is stamped {min(stamped):%Y-%m-%dT%H:%M:%SZ}, after the "
                          f"{start:%Y-%m-%dT%H:%M:%SZ} start Check of step '{step}', and no earlier read of this body is "
                          "recorded: a read must come before the work, and a late read cannot establish earlier "
                          "compliance")
        elif len(stamped) < len(reads):
            unstamped += len(reads) - len(stamped)
    if unstamped:
        READ_NOTES.append(f"{unstamped} Loaded line(s) have no at: time, or no stamped 'Check: start <step>' for "
                          "the step that needs their body, so their order against the work is unverified")
    return errors


WORKFLOW_MAP = ("engineering-workflow", "references", "workflow-map.md")
WORKFLOW_MAP_COLUMNS = ("Route and phase", "Invoker", "Invocation path", "Dependencies", "Evidence", "Anchor")
WORKFLOW_MAP_ROUTES = r"\b(?:research|plan|build|debug|review|all|standalone)\b"
# The shipped set (Mifal's plan D9), by map table.
WORKFLOW_MAP_TABLES = (
    ("Ask Matt rows", None, "Skill", "ask-matt", (
        "ask-matt", "grill-with-docs", "grill-me", "grilling", "domain-modeling", "prototype", "handoff",
        "to-spec", "to-tickets", "implement", "implement-spec", "tdd", "code-review", "pr", "retro", "triage",
        "diagnosing-bugs", "wayfinder", "improve-codebase-architecture", "codebase-design", "research",
        "to-questionnaire", "wizard", "wait-what", "writing-for-agents", "setup-matt-pocock-skills")),
    ("Local attachments", None, "Skill", "attaches", (
        "ddd", "ddd-scope", "ddd-ground", "ddd-verify",
        "frontend-design", "agent-browser")),
    ("Factory section", "Factory core", "Skill", "factory", (
        "engineering-workflow", "team-lead", "herdr-adapter", "validate-contracts", "herdr", "herdr-core")),
    ("Factory section", "Starts Ask Matt does not cover", "Start", "factory", (
        "operational or one-off task", "team coordination")),
)
WORKFLOW_MAP_NOT_SHIPPED = "Named by Ask Matt, not shipped"
# Slash commands of the harness that Ask Matt names; they are not skills.
HARNESS_COMMANDS = ("clear", "compact")


def workflow_map_left_out(map_text, map_path, ask_matt, rows):
    """Errors of the not-shipped list, and of a /skill Ask Matt names that has neither a row nor a line there."""
    errors, listed = [], []
    block = next((b for h, b in sections(map_text, 2) if h == WORKFLOW_MAP_NOT_SHIPPED), "")
    for line in filter(str.strip, block.splitlines()):
        item = re.fullmatch(r"- `?([a-z][a-z0-9-]*)`?: +\S.*", line)
        if item:
            listed.append(item.group(1))
        elif marker_line(line):
            errors.append(f"workflow map {map_path} line '{line.strip()}' under '{WORKFLOW_MAP_NOT_SHIPPED}' needs "
                          "the form '- name: reason'")
    shipped = {n for table in WORKFLOW_MAP_TABLES for n in table[4]}
    for name in sorted(set(listed) & (shipped | set(rows))):
        errors.append(f"workflow map {map_path} lists '{name}' under '{WORKFLOW_MAP_NOT_SHIPPED}', but it is in "
                      "the shipped set; a skill is one or the other")
    for name in dict.fromkeys(re.findall(r"(?<![\w/.<>-])/([a-z][a-z0-9-]*)(?![\w/-])", ask_matt)):
        if name not in rows and name not in listed and name not in HARNESS_COMMANDS:
            errors.append(f"workflow map {map_path}: Ask Matt names /{name}, which has no row and is not listed "
                          f"under '{WORKFLOW_MAP_NOT_SHIPPED}'")
    return errors


def workflow_map_errors(pool, read_text):
    """Hold a Matt gate until the workflow map was reviewed against the installed Ask Matt body."""
    map_path = pool.joinpath(*WORKFLOW_MAP)
    try:
        map_text = workflow_text(read_text(map_path))
    except (OSError, UnicodeError) as e:
        return [f"workflow map unavailable: {map_path} ({e}); the gates read it, so a Matt gate cannot pass without it"]
    try:
        ask_matt = read_text(pool / "ask-matt" / "SKILL.md")
    except (OSError, UnicodeError) as e:
        return [f"Ask Matt body unavailable, so workflow map {map_path} cannot be held to it ({e})"]
    installed = hashlib.sha256(ask_matt.encode("utf-8")).hexdigest()
    lines = re.findall(r"(?m)^Ask Matt body:.*$", map_text)
    pins = [m.group(1) for m in (re.fullmatch(r"Ask Matt body: sha256:([0-9a-f]{64})\s*", line) for line in lines) if m]
    if len(lines) != 1 or len(pins) != 1:
        return [f"workflow map {map_path} must record exactly one 'Ask Matt body: sha256:<64 hex digits>' line"]
    if pins[0] != installed:
        return [f"Ask Matt changed since the workflow map {map_path} was reviewed: the map records Ask Matt body "
                f"sha256:{pins[0]}, the installed body is sha256:{installed}. Review the map against the new body, "
                "then update its 'Ask Matt body:' line"]
    # A repeated section or a table outside the four would read as authoritative to a human but never to the gate.
    errors = []
    titles = [title.casefold() for title in map_headings(map_text)]
    for level, name in ([(2, h) for h in dict.fromkeys(t[0] for t in WORKFLOW_MAP_TABLES)]
                        + [(3, t[1]) for t in WORKFLOW_MAP_TABLES if t[1]]
                        + [(2, WORKFLOW_MAP_NOT_SHIPPED)]):
        count = titles.count(name.casefold())
        if count > 1:
            errors.append(f"workflow map {map_path} has the section '{'#' * level} {name}' {count} times; "
                          "it needs exactly one")
    tables = sum(1 for line in map_text.splitlines() if map_separator(line))
    if tables != len(WORKFLOW_MAP_TABLES) + 1:
        errors.append(f"workflow map {map_path} has {tables} tables; it needs {len(WORKFLOW_MAP_TABLES) + 1}, "
                      "one under each of its table sections")
    if errors:
        return errors
    ask_matt_rows, all_rows = [], []
    for heading, subheading, column, kind, shipped in WORKFLOW_MAP_TABLES:
        block = next((b for h, b in sections(map_text, 2) if h == heading), None)
        if block is not None and subheading:
            block = next((b for h, b in sections(block, 3) if h == subheading), None)
        if block is None:
            errors.append(f"workflow map {map_path} needs the section '{'### ' + subheading if subheading else '## ' + heading}'")
            continue
        header, rows = workflow_map_rows(block)
        expected = (column,) + WORKFLOW_MAP_COLUMNS
        if tuple(header) != expected:
            errors.append(f"workflow map {map_path} table under '{subheading or heading}' needs the columns "
                          + " | ".join(expected))
            continue
        names = [cells[0].strip("`") for cells in rows]
        all_rows += names
        if kind == "ask-matt":
            ask_matt_rows = names
        for name in shipped:
            if name not in names:
                errors.append(f"workflow map {map_path} has no row for shipped skill '{name}' under '{subheading or heading}'")
        for name in sorted(set(names) - set(shipped)):
            errors.append(f"workflow map {map_path} lists '{name}', which is not in the shipped set")
        for name in sorted({n for n in names if names.count(n) > 1}):
            errors.append(f"workflow map {map_path} lists '{name}' more than once")
        for cells in rows:
            name, anchor = cells[0].strip("`"), cells[-1]
            if len(cells) != len(expected):
                errors.append(f"workflow map {map_path} row '{name}' needs {len(expected)} cells, found {len(cells)}")
                continue
            for cell_column, cell in zip(expected, cells):
                if not workflow_value(cell):
                    errors.append(f"workflow map {map_path} row '{name}' has an empty or placeholder '{cell_column}' cell")
            if not re.search(WORKFLOW_MAP_ROUTES, cells[1].lower()):
                errors.append(f"workflow map {map_path} row '{name}' Route and phase names no route "
                              "(research, plan, build, debug, review, all or standalone)")
            if not re.search(r"\b(?:lead|worker)\b", cells[2].lower()):
                errors.append(f"workflow map {map_path} row '{name}' Invoker names neither the lead nor a worker")
            if not re.match(kind + r":\s*\S", anchor):
                errors.append(f"workflow map {map_path} row '{name}' has Anchor '{anchor}', but rows under "
                              f"'{heading}' need an Anchor that starts '{kind}:'; a row restates Ask Matt, attaches to "
                              "an Ask Matt row or sits in the factory section, and never infers a branch")
            elif kind == "ask-matt" and name != "ask-matt" and not map_names(name, ask_matt):
                errors.append(f"workflow map {map_path} row '{name}' sits under 'Ask Matt rows', but the installed "
                              f"Ask Matt body does not name /{name}; a row cannot place a skill Ask Matt does not place")
            elif kind == "factory" and column == "Skill" and map_names(name, ask_matt):
                errors.append(f"workflow map {map_path} row '{name}' sits in the factory section, but the installed "
                              f"Ask Matt body names /{name}; it belongs under 'Ask Matt rows'")
            elif kind == "attaches":
                for target in re.split(r"\s*,\s*", anchor.partition(":")[2].strip()):
                    if target not in ask_matt_rows:
                        errors.append(f"workflow map {map_path} row '{name}' attaches to '{target}', which is not an Ask Matt row")
    errors.extend(workflow_map_left_out(map_text, map_path, ask_matt, all_rows))
    errors.extend(f"workflow map {map_path} {e}" for e in read_steps(map_text)[1])
    return errors


def map_names(name, ask_matt):
    """True when the Ask Matt body names the skill as /skill."""
    return re.search(r"(?<![\w/.-])/" + re.escape(name) + r"(?![\w-])", ask_matt) is not None


def map_separator(line):
    """True for a GFM table's delimiter row: up to 3 spaces of indent, outer pipes optional, cells of hyphens
    with optional colons. A pipe is required, so a bare `---` stays a thematic break or a setext underline."""
    return "|" in line and re.fullmatch(r" {0,3}(?![ \t])\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*", line) is not None


def map_headings(text):
    """Heading titles as a GFM reader sees them: ATX headings (up to 3 spaces of indent, optional closing `#` run)
    and setext headings (a paragraph line over `===` or `---`), at any level."""
    titles, paragraph = [], ""
    for line in text.splitlines():
        atx = re.fullmatch(r" {0,3}#{1,6}(?:[ \t]+(.*))?", line)
        underline = re.fullmatch(r" {0,3}(?:=+|-+)[ \t]*", line)
        if atx:
            titles.append(re.sub(r"(?:^|[ \t]+)#+$", "", (atx.group(1) or "").strip()).strip())
        elif underline and paragraph:
            titles.append(paragraph)
        # A line is a paragraph's text unless it is blank, indented as code, a table row or an underline.
        paragraph = "" if atx or underline or re.match(r"\s*$|    |\t|\|", line) else line.strip()
    return titles


def workflow_map_rows(block):
    """Header and data rows of the pipe table in `block`; the dashed row is skipped."""
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in block.splitlines() if line.startswith("|") and not map_separator(line)]
    return (rows[0], rows[1:]) if rows else ([], [])


CHECKBOX_RE = re.compile(r"^\s*- \[[ xX]\]\s+\S")
THEMATIC_BREAK_RE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")
LIST_MARKER_RE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])(?=[\s\[]|$)|-(?=[^\s-]))")


def marker_line(line):
    """A line that looks like a list item: list marker, numbered item or a dash glued to its text."""
    return bool(LIST_MARKER_RE.match(line)) and not THEMATIC_BREAK_RE.match(line)


def workflow_value(value):
    return bool(value.strip()) and value.lower() not in {
        "tbd", "todo", "pending", "unresolved", "unknown", "n/a", "none", "...",
    } and not re.search(r"<[^>]+>", value)


def placeholder_note(*values):
    """Why `workflow_value` refused text that only looks unfilled: names the first line holding angle-bracketed text.

    Empty when no value holds any, so a refusal for another reason stays unadorned. It never decides a verdict."""
    for value in values:
        found = re.search(r"<[^>]+>", value)
        if found:
            start = value.rfind("\n", 0, found.start()) + 1
            end = value.find("\n", found.start())
            line = value[start:end if end >= 0 else len(value)].strip()
            return (f" ('{line[:80]}' looks like a placeholder: text in angle brackets is read as unfilled; "
                    "write formats without angle brackets)")
    return ""


def workflow_path(value, record):
    target = Path(value).expanduser()
    return target if target.is_absolute() else record.parent / target


def workflow_evidence(value, record, read_text, label, headings, suffixed=False):
    """`suffixed` also accepts a heading that continues after a space or punctuation (`## Findings, most severe first`)."""
    pin = re.fullmatch(r"sha256:([0-9a-f]{64})\s*\|\s*(.+)", value, re.I)
    if not pin:
        return "", [f"{label} needs 'sha256:<digest> | <existing evidence artifact>'"], ""
    target = workflow_path(pin.group(2).strip(), record)
    try:
        text = read_text(target)
    except (OSError, UnicodeError) as e:
        return "", [f"{label} evidence unavailable: {e}"], ""
    errors = []
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != pin.group(1).lower():
        errors.append(f"{label} evidence changed; reconcile it before proceeding")
    body = visible(text)
    for name in headings:
        blocks = [b for h, b in sections(body, 2) if h.lower() == name.lower()
                  or (suffixed and re.match(re.escape(name.lower()) + r"\W", h.lower()))]
        if len(blocks) != 1 or not workflow_value(blocks[0].strip()):
            errors.append(f"{label} evidence needs one nonempty '## {name}' section"
                          + (" (the heading may go on after a space or punctuation)" if suffixed else "")
                          + (placeholder_note(blocks[0].strip()) if len(blocks) == 1 else ""))
    return body, errors, text


FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
CODE_SPAN_RE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
UNCLOSED_MESSAGE = "unclosed comment or fence in {}; the gate cannot tell what is visible"


class Scanned:
    """One physical line as a CommonMark reader sees it: `fenced` for a fence delimiter or its content, `shown` for the
    line with HTML comment spans removed, `in_comment` when the line starts inside a comment."""
    __slots__ = ("line", "fenced", "shown", "in_comment")

    def __init__(self, line, fenced, shown, in_comment):
        self.line, self.fenced, self.shown, self.in_comment = line, fenced, shown, in_comment


def scan_markdown(text):
    """The one line scanner behind every fence and comment decision. Comment and fence state exclude each other and
    are read in order: inside a comment only `-->` is looked for, inside a fence only its closing fence, otherwise
    openings are detected. A backtick fence whose info string holds a backtick is a code span, and a `<!--` inside a
    code span opens nothing. Returns ([Scanned], unclosed, opened): `unclosed` is 'comment', 'fence' or None, and
    `opened` the index of the line that began it."""
    rows, fence, comment, opened = [], None, False, None
    for number, line in enumerate(text.splitlines()):
        fenced, started_in_comment = False, comment
        if fence:
            fenced = True
            if re.fullmatch(" {0,3}" + re.escape(fence[0]) + "{" + str(fence[1]) + r",}[ \t]*", line):
                fence, opened = None, None
        elif not comment:
            opening = FENCE_OPEN_RE.match(line)
            if opening and not (opening.group(1)[0] == "`" and "`" in opening.group(2)):
                fence, fenced, opened = (opening.group(1)[0], len(opening.group(1))), True, number
        shown = ""
        if not fenced:
            masked = CODE_SPAN_RE.sub(lambda m: " " * len(m.group(0)), line)
            pos, search, parts = 0, 0, []
            while True:
                if comment:
                    end = line.find("-->", search)
                    if end < 0:
                        break
                    comment, opened, pos = False, None, end + 3
                else:
                    start = masked.find("<!--", pos)
                    if start < 0:
                        parts.append(line[pos:])
                        break
                    parts.append(line[pos:start])
                    comment, opened, search = True, number, start + 2
            shown = "".join(parts)
        rows.append(Scanned(line, fenced, shown, started_in_comment))
    return rows, ("fence" if fence else "comment" if comment else None), opened


def workflow_text(text):
    """Examples in fences cannot satisfy the opt-in contract. Comments stay: a fence marker inside one is not a fence."""
    return "\n".join(row.line for row in scan_markdown(text)[0] if not row.fenced)


def workflow_snapshot(value, record, body_digest=None, read_text=None, guard=False):
    """Check a pinned review identity. `guard` (build/debug) adds two refusals that read nothing
    beyond the caller's own callbacks: a .diff/.patch artifact name, and a JSON snapshot whose scope is empty."""
    artifact = re.fullmatch(r"sha256:([0-9a-f]{64})\s*\|\s*(.+)", value, re.I)
    if artifact:
        target = workflow_path(artifact.group(2).strip(), record)
        if guard and target.suffix.lower() in (".diff", ".patch"):
            return [f"Snapshot artifact {target.name} is a .diff/.patch file; a frozen diff does not identify live "
                    "code on build/debug work. Pin the changed live file or a review-snapshot JSON. "
                    "This is a filename heuristic, not proof of review scope"]
        if not target.is_file():
            return [f"Snapshot artifact unavailable: {target}"]
        try:
            digest = (body_digest or workflow_digest)(target)
        except OSError as e:
            return [f"Snapshot cannot be checked: {e}"]
        return [] if digest == artifact.group(1).lower() else ["Snapshot artifact changed; review the affected work again"]
    if value.lstrip().startswith(("{", "[")):
        return ["Snapshot takes the path of the saved review-snapshot.py JSON file, not its contents: save the "
                "tool's output to a file and record 'Snapshot: <that file's absolute path>'"]
    snapshot = workflow_path(value, record)
    if guard and read_text:
        try:
            saved = json.loads(read_text(snapshot))
        except (OSError, UnicodeError) as e:
            return [f"Snapshot cannot be read: {e}"]
        except ValueError:
            saved = None
        if isinstance(saved, dict) and saved.get("reviewable") is False:
            return ["Snapshot JSON has reviewable: false (its --path scope holds no changed file); "
                    "take a snapshot whose scope covers the changed files"]
    tool = Path.home() / ".agents" / "mifal" / "tools" / "review-snapshot.py"
    try:
        result = subprocess.run([sys.executable, "-B", str(tool), "--check", str(snapshot)],
                                capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        return [f"Snapshot check unavailable: {e}"]
    return [] if result.returncode == 0 else ["Snapshot not current: " + result.stderr.strip()]


def regular_stream(path):
    """Open `path` for binary reading, refusing anything but a regular file.

    O_NONBLOCK keeps open(2) from waiting for a FIFO writer; the kind is read from the opened
    descriptor, not a separate stat, so the object checked is the object read. The stream owns the
    descriptor from the moment it exists, so a refusal closes it. No size cap and no sandbox claim."""
    source = open(path, "rb", opener=lambda name, flags: os.open(name, flags | os.O_NONBLOCK))
    try:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise OSError(f"not a regular file: {path}")
    except BaseException:
        source.close()
        raise
    return source


def regular_text(path):
    with regular_stream(path) as source:
        return source.read().decode("utf-8")


def workflow_digest(path):
    digest = hashlib.sha256()
    with regular_stream(path) as source:
        for chunk in iter(lambda: source.read(262144), b""):
            digest.update(chunk)
    return digest.hexdigest()

TICK_RE = re.compile(r"^(\s*- \[)[xX](\])")


def lines_digest(lines):
    """The pin's line rule: every `- [x]` or `- [X]` reads as `- [ ]`; line endings, trailing whitespace and closing
    blank lines do not count, and every other character does."""
    lines = [TICK_RE.sub(r"\1 \2", line.rstrip(" \t")) for line in lines]
    while lines and not lines[-1]:
        lines.pop()
    return hashlib.sha256("".join(line + "\n" for line in lines).encode("utf-8")).hexdigest()


def brief_parts(text):
    """(digest, unclosed): the sha256 over the brief text above its first '## Return' line, which no code fence
    hides, and whether an unclosed fence left no such line to find. It follows `lines_digest`, so a worker can tick
    its Phase checklist without changing the digest."""
    rows, unclosed, _ = scan_markdown(text)
    lines = []
    for row in rows:
        if not row.fenced and RETURN_LABEL_RE.match(row.line):
            break
        lines.append(row.line)
    else:
        if unclosed == "fence":
            return None, True
    return lines_digest(lines), False


def brief_pin_errors(text, name, pinned):
    digest, unclosed = brief_parts(text)
    if unclosed:
        return [f"{name}: " + UNCLOSED_MESSAGE.format("the brief")]
    if digest != pinned.partition(":")[2]:
        return [f"{name}: the brief changed since it was pinned (pinned {pinned}, now sha256:{digest}); only "
                "checkbox ticks may differ. If the lead amended the brief, it stamps the new "
                "'validate_contracts.py brief-digest <brief>' output; otherwise do not accept this return"]
    return []


def validate_brief(text: str, name: str):
    errors = []
    fields, body, fm_errors = parse_frontmatter(text)
    if fm_errors:
        return [f"{name}: {e}" for e in fm_errors]
    hints = {
        "task": "add 'task: <n>' — the stable task id from the team record",
        "owner": "add 'owner: <member>' — who holds this task",
        "latitude": "add 'latitude: look|propose|do-tell|own'",
        "return": "add 'return: <path>' — the file the member writes and the "
                  "doorbell names",
    }
    for field in REQUIRED_BRIEF_FIELDS:
        if not fields.get(field):
            errors.append(f"missing frontmatter '{field}'; {hints[field]}")
    task = fields.get("task", "")
    if task and not re.match(r"^[0-9]+$", task):
        correction = re.fullmatch(r"([0-9]+)\.[0-9]+", task)
        errors.append(f"bad task id '{task}': for a correction, keep 'task: {correction.group(1)}' and add "
                      f"'attempt: {task}'" if correction else f"bad task id '{task}'; use a plain number like '7'")
    attempt = fields.get("attempt", "")
    if attempt:
        m = re.match(r"^([0-9]+)\.([0-9]+)$", attempt)
        if not m:
            errors.append(
                f"bad attempt id '{attempt}'; use '<task>.<n>', e.g. "
                f"'{task or '7'}.2'"
            )
        elif task and m.group(1) != task:
            errors.append(
                f"attempt id '{attempt}' must extend the task id; expected "
                f"'{task}.<n>', e.g. '{task}.2'"
            )
    latitude = fields.get("latitude", "")
    if latitude and latitude.strip().lower() not in LATITUDES:
        errors.append(
            f"unknown latitude '{latitude}'; expected one of "
            f"look, propose, do-tell, own"
        )
    ret = fields.get("return", "")
    if ret and len(ret.split()) != 1:
        errors.append(
            f"return path '{ret}' must be a single path token (no spaces)"
        )

    secs = sections(body, 2)
    # The brief ends where a return (receipt) begins, if one is present.
    brief_secs = []
    for heading, text_ in secs:
        if heading.lower().startswith("return"):
            break
        brief_secs.append((heading, text_))
    for name_ in REQUIRED_BRIEF_SECTIONS:
        if find_section(brief_secs, name_) is None:
            errors.append(
                f"missing section '## {name_}'; the brief contract requires: "
                f"{', '.join(REQUIRED_BRIEF_SECTIONS)}"
            )
    done_means = find_section(brief_secs, "Done means")
    if (
        done_means is not None
        and done_means.strip()
        and not any(
            line.lstrip().startswith("- ") for line in done_means.splitlines()
        )
    ):
        # An empty 'Done means' is an unfilled skeleton (the contract's own
        # template ships that way); prose without claim lines is the error.
        errors.append(
            "section 'Done means' names no claims; add one "
            "'- <claim>: <check>' line per thing done means"
        )
    return [f"{name}: {e}" for e in errors]


# ---------------------------------------------------------------- receipt

RUN_WRAPPER_ERROR = 125


def run_snapshot_tool():
    tool = Path(__file__).resolve().parents[3] / "tools" / "review-snapshot.py"
    if not tool.is_file():
        tool = Path.home() / ".agents" / "mifal" / "tools" / "review-snapshot.py"
    spec = importlib.util.spec_from_file_location("run_snapshot", tool)
    module = importlib.util.module_from_spec(spec)
    dont_write, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = dont_write
    return module


def uncommitted(tool, repo):
    """The tracked files that hold an uncommitted change, as Git counts it. A snapshot compares raw bytes, so it also
    lists what a checkout itself changes or leaves out: line endings, LFS and other filters, modes, a sparse checkout.
    Like any `git status` this may run the repository's clean filters; the snapshot never does."""
    rows = tool.git(repo, "status", "--porcelain", "-z", "--untracked-files=no", "--no-renames", "--ignore-submodules=dirty")
    return sorted(os.fsdecode(row[3:]) for row in rows.split(b"\0") if row)


def run_identity(tool, repo, paths):
    def refuse_unreadable(error):
        raise error

    head = tool.git(repo, "rev-parse", "HEAD").decode().strip()
    snapshot = tool.snapshot(repo, head, ["."])
    explicit = {}
    for path in paths:
        if path.is_dir() and not path.is_symlink():
            files = {}
            for directory, dirs, names in os.walk(path, followlinks=False, onerror=refuse_unreadable):
                for name in list(dirs):
                    nested = Path(directory) / name
                    if nested.is_symlink():
                        names.append(name)
                        dirs.remove(name)
                for name in sorted(names):
                    nested = Path(directory) / name
                    files[str(nested.relative_to(path))] = tool.file_identity(repo, str(nested))
            explicit[str(path)] = {"kind": "directory", "files": files}
        else:
            explicit[str(path)] = tool.file_identity(repo, str(path))
    state = {key: value for key, value in snapshot.items()
             if key not in ("snapshotSha256", "reviewCommands", "limits")}
    state["explicitPaths"] = [str(path) for path in paths]
    state["explicitFiles"] = explicit
    snapshot.update(state)
    snapshot["snapshotSha256"] = hashlib.sha256(json.dumps(state, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    return snapshot


def stream_record(path):
    digest, size, tail = hashlib.sha256(), 0, b""
    with regular_stream(path) as source:
        for block in iter(lambda: source.read(65536), b""):
            digest.update(block)
            size += len(block)
            tail = (tail + block)[-4096:]
    return {"path": str(path), "sha256": digest.hexdigest(), "bytes": size,
            "tail": tail.decode("utf-8", errors="replace")}


def run_ignore_checker(tool, repo):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}

    def ignored(path):
        result = subprocess.run(["git", "-C", str(repo), *tool.SAFE, "check-ignore", "-q", "--", str(path)],
                                capture_output=True, env=env, input=b"")
        if result.returncode not in (0, 1):
            raise ValueError(result.stderr.decode(errors="replace").strip())
        return result.returncode == 0

    return ignored


def run_output_scope(tool, repo, outputs, paths, ignored):
    for path in outputs:
        resolved = path.resolve()
        for selected in paths:
            try:
                input_path = selected.resolve(strict=True)
            except FileNotFoundError:
                input_path = selected.resolve()
            if resolved == input_path or (selected.is_dir() and not selected.is_symlink() and
                                          input_path in resolved.parents):
                raise ValueError(f"output must lie outside measured scope: {path}")
        if repo == resolved or repo in resolved.parents:
            name = str(resolved.relative_to(repo))
            if name == ".git" or name.startswith(".git/") or tool.names(repo, "ls-files", "-z", "--", name):
                raise ValueError(f"output must lie outside measured scope: {path}")
            if not ignored(name):
                raise ValueError(f"output must lie outside measured scope: {path}")


def execute_run(args):
    reserved, temporary = [], None
    try:
        argv = args.argv
        if not argv or argv[0] != "--" or len(argv) == 1:
            raise ValueError("run requires '-- {argv...}'")
        argv = argv[1:]
        tool = run_snapshot_tool()
        cwd = Path.cwd().resolve()
        repo = Path(os.fsdecode(tool.git(Path(args.repo or cwd).resolve(), "rev-parse", "--show-toplevel")).strip())
        try:
            tool.git(repo, "rev-parse", "--verify", "HEAD")
        except ValueError:
            raise ValueError("this repository has no commit yet | fix: git commit --allow-empty -m start") from None
        paths = sorted({(repo / path).parent.resolve() / (repo / path).name for path in args.path})
        ignored = run_ignore_checker(tool, repo)
        before, edited = run_identity(tool, repo, paths), uncommitted(tool, repo)
        output = args.out.expanduser().parent.resolve() / args.out.name
        stdout, stderr = (output.with_name(output.name + suffix) for suffix in (".stdout", ".stderr"))
        run_output_scope(tool, repo, (output, stdout, stderr), paths, ignored)
        for path in (output, stdout, stderr):
            reserved.append((path, open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600))))
        started = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        child = subprocess.run(argv, stdout=reserved[1][1], stderr=reserved[2][1], cwd=cwd)
        ended = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        for _, source in reserved:
            source.close()
        after = run_identity(tool, repo, paths)
        run_output_scope(tool, repo, (output, stdout, stderr), paths, ignored)
        status = child.returncode
        record = {
            "schemaVersion": 1, "argv": argv, "repo": str(repo), "cwd": str(cwd),
            "scope": {"paths": [str(path) for path in paths], "limits": [
                "Tracked, staged, unstaged and nonignored untracked inputs are measured.",
                "Ignored and external inputs are outside scope unless named with --path.",
                "Collection is not atomic; submodule worktrees are not inspected.",
                "Hashes identify bytes, not behavioral correctness or authenticated execution.",
            ]},
            "before": before, "after": after, "uncommitted": edited, "startedAt": started, "endedAt": ended,
            "candidate": {"head": before["head"], "identity": "sha256:" + before["snapshotSha256"]},
            "exitStatus": status if status >= 0 else None, "signal": -status if status < 0 else None,
            "execution": "producer", "producer": "unknown",
            "outcome": "crashed" if status < 0 else "passed" if status == 0 else "failed",
            "stdout": stream_record(stdout), "stderr": stream_record(stderr),
        }
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent,
                                         prefix=output.name + ".", delete=False) as destination:
            temporary = Path(destination.name)
            json.dump(record, destination, indent=2, ensure_ascii=True)
            destination.write("\n")
            destination.flush()
            os.fsync(destination.fileno())
        os.replace(temporary, output)
        temporary = None
        print(f"ok: run record {run_display_path(output)}")
        if record["outcome"] != "passed":
            try:
                if flow_module("flow_report").failed_again(sys.modules[__name__], output, record):
                    print("Same failure after two tries: change the approach or the brief, unless these tests failed "
                          "before your work.")
            except Exception:  # advice only: the record is written and the command's exit status must stand
                pass
        return status if status >= 0 else 128 - status
    except (OSError, RuntimeError, ValueError) as error:
        print(shown(f"error: run wrapper: {run_display_path(error)}"), file=sys.stderr)
        return RUN_WRAPPER_ERROR
    finally:
        for _, source in reserved:
            source.close()
        if temporary is not None:
            temporary.unlink()


ANSI_RE = re.compile(r"\x1b\[[0-9;]*[mK]")
# What flow knows of test runners: the summary each prints, and whether such a summary reports no test that ran.
TEST_SUMMARIES = {
    "unittest": (r"^Ran (\d+) tests? in [\d.]+s\n\n(\w+)(?: \((?:skipped=(\d+))?.*\))?$",
                 lambda ran, result, skipped: result == "OK" and int(skipped or 0) >= int(ran)),
    "pytest": (r"^(?:=+ )?((?:\d+ [a-z ]+, )*\d+ [a-z ]+) in [\d.]+s(?: \([\d:]+\))?(?: =+)?$",
               lambda counts: "skipped" in summary_words(counts)
               and summary_words(counts) <= {"skipped", "deselected", "warning", "warnings"}),
    "jest": (r"^Tests: +((?:\d+ [a-z ]+, )*)\d+ total$", lambda counts: summary_words(counts) <= {"skipped", "todo"}),
    "vitest": (r"^ *Tests +(\d+ [a-z ]+(?: \| \d+ [a-z ]+)*) \(\d+\)$",
               lambda counts: summary_words(counts) <= {"skipped", "todo"}),
    "jest or vitest": (r"^No test(?: file)?s found, exiting with code 0$", lambda: True),
    "node": (r"^(?:\u2139|#) tests (\d+)\n(?:(?:\u2139|#) (?:suites|pass|fail|cancelled) \d+\n)+"
             r"(?:\u2139|#) skipped (\d+)$", lambda tests, skipped: tests == skipped),
    "cargo": (r"^test result: \w+\. (\d+) passed; (\d+) failed; \d+ ignored; (\d+) measured;.*$",
              lambda *counts: not any(int(count) for count in counts)),
    # go prints the same line for a pass and for a skip.
    "go": (r"^ok[ \t]+\S+[ \t]+(?:\(cached\)|[\d.]+s).*$", lambda: False),
}
# Past this much saved output flow says nothing: it is read while a step closes or a return is accepted.
SUMMARY_BYTES = 4_000_000


def summary_words(counts):
    return {word.strip() for word in re.findall(r"\d+ ([a-z ]+)", counts)}


def test_summaries(output):
    """[(the summary on one line, whether it reports no test that ran)] of the runners known here, in `output`."""
    found = []
    for pattern, quiet in TEST_SUMMARIES.values():
        for match in re.finditer(pattern, output, re.M):
            lines = [" ".join(line.strip("=\u2139# ").split()) for line in match[0].splitlines()]
            found.append((", ".join(filter(None, lines)), quiet(*match.groups())))
    return found


def run_output(record):
    """[stdout, stderr] of a `complete_run_record` as plain text, or None when the saved files are gone, changed or too
    large to read."""
    found, left = [], SUMMARY_BYTES
    for stream in (record["stdout"], record["stderr"]):
        try:
            with regular_stream(Path(stream["path"])) as source:
                data = source.read(left + 1)
        except OSError:
            return None
        left -= len(data)
        if left < 0 or hashlib.sha256(data).hexdigest() != stream["sha256"]:
            return None
        found.append(re.sub(r"\r\n?", "\n", ANSI_RE.sub("", data.decode("utf-8", errors="replace"))))
    return found


def quiet_summaries(record):
    """A quote of the test summaries in a passed run's saved output (a `complete_run_record`) when each one known here
    reports no test that ran, or "". It says what was printed, not what happened: another runner may have run tests."""
    if record["outcome"] != "passed":
        return ""
    found = [summary for text in run_output(record) or () for summary in test_summaries(text)]
    if not found or not all(quiet for _, quiet in found):
        return ""
    said = list(dict.fromkeys(text for text, _ in found))
    more = [f"and {len(said) - 3} more"] if len(said) > 3 else []
    return ("the only test summary flow knows in it says: " if len(found) == 1 else
            "the test summaries flow knows in it say: ") + " / ".join(said[:3] + more)


CLAIM_RE = re.compile(r"^-\s*(?P<claim>[^:]+?):\s*(?P<status>passed|failed|untested)\b")
RUN_CITATION_RE = re.compile(
    r"\s*\|\s*run:(?P<path>\S+)\s+head:(?P<head>[0-9a-fA-F]{40}|[0-9a-fA-F]{64})"
    r"\s+identity:sha256:(?P<identity>[0-9a-fA-F]{64})(?:\s+limit:(?P<limit>.+))?\s*")


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def complete_run_record(path):
    record = json.loads(regular_text(path), object_pairs_hook=unique_json_object)
    if not isinstance(record, dict) or type(record.get("schemaVersion")) is not int or record["schemaVersion"] != 1:
        raise ValueError("unsupported or missing run record schemaVersion")
    required = {"argv", "repo", "cwd", "scope", "before", "after", "startedAt", "endedAt", "candidate",
                "exitStatus", "signal", "execution", "producer", "outcome", "stdout", "stderr"}
    if not required <= record.keys():
        raise ValueError("incomplete run record fields")
    edited = record.get("uncommitted", [])
    if not isinstance(edited, list) or not all(isinstance(name, str) for name in edited):
        raise ValueError("invalid run record uncommitted")
    argv = record["argv"]
    if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv) or not argv[0]:
        raise ValueError("invalid run record argv")
    for key in ("repo", "cwd"):
        if not isinstance(record[key], str) or not Path(record[key]).is_absolute():
            raise ValueError(f"invalid run record {key}")
    times = []
    for key in ("startedAt", "endedAt"):
        value = record[key]
        if not isinstance(value, str) or not value.endswith("Z"):
            raise ValueError(f"invalid run record {key}")
        times.append(datetime.fromisoformat(value[:-1] + "+00:00"))
    if times[1] < times[0]:
        raise ValueError("run record ends before it starts")
    scope = record["scope"]
    if (not isinstance(scope, dict) or not isinstance(scope.get("paths"), list) or
            not all(isinstance(p, str) and Path(p).is_absolute() for p in scope["paths"]) or
            not isinstance(scope.get("limits"), list) or not scope["limits"] or
            not all(isinstance(limit, str) and limit for limit in scope["limits"])):
        raise ValueError("invalid run record scope")
    identity_fields = {"schemaVersion", "repo", "baseCommit", "mergeBase", "head", "paths", "files",
                       "indexSha256", "workingTreePaths", "indexPaths", "indexWorktreeDifferPaths",
                       "untrackedPaths", "omittedUntrackedPaths", "reviewable", "explicitPaths", "explicitFiles"}
    for key in ("before", "after"):
        state = record[key]
        if (not isinstance(state, dict) or not identity_fields <= state.keys() or
                state["schemaVersion"] != 2 or state["repo"] != record["repo"] or
                state["paths"] != ["."] or state["explicitPaths"] != scope["paths"] or
                state["omittedUntrackedPaths"] != [] or
                not isinstance(state["files"], dict) or not isinstance(state["explicitFiles"], dict) or
                not isinstance(state.get("snapshotSha256"), str) or
                not re.fullmatch(r"[0-9a-f]{64}", state["snapshotSha256"]) or
                not isinstance(state["head"], str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", state["head"])):
            raise ValueError(f"incomplete run record {key} identity")
        canonical = {k: v for k, v in state.items() if k not in ("snapshotSha256", "reviewCommands", "limits")}
        digest = hashlib.sha256(json.dumps(canonical, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        if digest != state["snapshotSha256"]:
            raise ValueError(f"inconsistent run record {key} identity")
    candidate = record["candidate"]
    if candidate != {"head": record["before"]["head"],
                     "identity": "sha256:" + record["before"]["snapshotSha256"]}:
        raise ValueError("inconsistent run record candidate")
    if record["execution"] != "producer" or record["producer"] != "unknown":
        raise ValueError("invalid run record execution or unsupported producer identity")
    status, signal = record["exitStatus"], record["signal"]
    if signal is None and type(status) is int and 0 <= status <= 255:
        expected = "passed" if status == 0 else "failed"
    elif status is None and type(signal) is int and 0 < signal < 128:
        expected = "crashed"
    else:
        raise ValueError("invalid run record exit status or signal")
    if record["outcome"] != expected:
        raise ValueError("inconsistent run record outcome")
    for key in ("stdout", "stderr"):
        stream = record[key]
        if (not isinstance(stream, dict) or not {"path", "sha256", "bytes", "tail"} <= stream.keys() or
                not isinstance(stream["path"], str) or not Path(stream["path"]).is_absolute() or
                not isinstance(stream["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", stream["sha256"]) or
                type(stream["bytes"]) is not int or stream["bytes"] < 0 or not isinstance(stream["tail"], str)):
            raise ValueError(f"incomplete run record {key}")
    return record


def shown(line):
    # Every error:, note: and ok: line, read's footer and stamp's output go through here once. Worker text can reach
    # them, so any nonprintable character, newline included, is escaped. A text that ends in one of the two fixed
    # closing examples keeps that example's lines, wherever the text came from, so a path ending in the exact example
    # keeps those fixed lines and nothing else; everything before the example is escaped.
    text = str(line)
    example = next((e for e in (FRONTMATTER_EXAMPLE, WORKFLOW_EXAMPLE) if text.endswith(e)), "")
    head = text[:len(text) - len(example)]
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in head) + example


def run_display_path(path):
    # A shown name is printable, holds no backslash and starts with no quote; anything else is shown quoted, so a
    # printable name can never read as another name's quoted form, even after backslashreplace.
    value = str(path)
    plain = value.isprintable() and "\\" not in value and not value.startswith(("'", '"'))
    return value if plain else ascii(value)


def check_run_record(args):
    sys.dont_write_bytecode = True
    try:
        if args.path or args.argv:
            raise ValueError("--check uses the recorded scope and starts no command; do not pass --path or argv")
        record = complete_run_record(args.check)
        tool = run_snapshot_tool()
        repo = Path(os.fsdecode(tool.git(Path(args.repo or Path.cwd()).resolve(),
                                        "rev-parse", "--show-toplevel")).strip()).resolve()
        if repo != Path(record["repo"]).resolve():
            print(f"stale: repository differs from run record: {run_display_path(repo)} != {run_display_path(record['repo'])}")
            return 1
        notes = 0
        paths = [Path(path) for path in record["scope"]["paths"]]
        ignored = run_ignore_checker(tool, repo)
        for path in paths:
            if repo != path and repo not in path.parents:
                print(f"note: external input {run_display_path(path)}; file bytes or symlink link text are checked, dependencies are not vouched for")
                notes += 1
            else:
                ignored_paths = {repo / name for name in tool.names(
                    repo, "ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", str(path))}
                if ignored(path):
                    ignored_paths.add(path)
                for name in sorted(ignored_paths):
                    print(f"note: ignored input {run_display_path(name)}; file bytes or symlink link text are checked, dependencies are not vouched for")
                    notes += 1
        current = run_identity(tool, repo, paths)
        symlinks = set()
        for name, identity in current["explicitFiles"].items():
            if identity["kind"] == "symlink":
                symlinks.add(name)
            elif identity["kind"] == "directory":
                symlinks.update(str(Path(name) / nested) for nested, value in identity["files"].items()
                                if value["kind"] == "symlink")
        for name in sorted(symlinks):
            print(f"note: symlink input {run_display_path(name)}; link text is checked, target contents are not checked through this path; "
                  "name the target directly with --path to check its contents")
            notes += 1
        stale = False
        if any(current["head"] != record[key]["head"] for key in ("before", "after")):
            print("stale: HEAD differs from run record")
            stale = True
        for field in ("files", "explicitFiles"):
            names = set(current[field]) | set(record["before"][field]) | set(record["after"][field])
            for name in sorted(names):
                if any(current[field].get(name) != record[phase][field].get(name) for phase in ("before", "after")):
                    print(f"stale: file identity differs from run record: {run_display_path(name)}")
                    stale = True
        if any(current["indexSha256"] != record[phase]["indexSha256"] for phase in ("before", "after")):
            print("stale: index identity differs from run record")
            stale = True
        if not stale and any(current["snapshotSha256"] != record[key]["snapshotSha256"]
                             for key in ("before", "after")):
            print("stale: identity differs from run record")
            stale = True
        if stale:
            return 1
        limit = f"; notes: {notes}; named inputs were not fully checked" if notes else ""
        print(f"ok: candidate matches run record {run_display_path(args.check)}{limit}")
        return 0
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, RuntimeError, RecursionError) as error:
        print(f"stale: run record {run_display_path(args.check)}: {run_display_path(error)}")
        return 1


CLAIM_STATUS_RE = re.compile(r":\s*(passed|failed|untested)\b")


def claim_line(line, names=()):
    """(claim, status, end) of a Claims line, or None.

    `- CLAIM: CHECK: passed` counts as CLAIM when CLAIM is one of the Done-means `names`; a line that could also
    be read as another claim, or that holds two statuses, counts for none.
    """
    strict = CLAIM_RE.match(line)
    if strict:
        return strict["claim"].strip(), strict["status"], strict.end()
    head = line.split("|", 1)[0]
    name, colon, rest = head[1:].partition(":")
    name = name.strip()
    statuses = list(CLAIM_STATUS_RE.finditer(head, head.find(":")))
    if (not line.startswith("-") or not colon or len(statuses) != 1 or list(names).count(name) != 1
            or any(part.strip() in names and part.strip() != name for part in rest.split(":"))):
        return None
    return name, statuses[0].group(1), statuses[0].end()


def done_means_names(text):
    """The claim names of a task file's Done means, above its Return."""
    return [name for name, _, _ in parse_requirements(workflow_text(text).split("\n## Return", 1)[0])[1].claims]


def validate_run_citations(claims, task, names=()):
    errors = []
    for line in claims.splitlines():
        item = line.strip()
        found = claim_line(item, names)
        if not found:
            continue
        claim, status, end = found
        tail = item[end:]
        name = run_display_path(claim)
        if not re.search(r"(?:^|[\s|])run:", tail):
            if status == "passed":
                READ_NOTES.append(f"passed claim '{name}' has no run record")
            continue
        citation = RUN_CITATION_RE.fullmatch(tail)
        if not citation:
            errors.append(f"claim '{name}' has malformed run citation; use '| run:PATH head:HEAD identity:sha256:DIGEST'")
            continue
        target = workflow_path(citation["path"], task)
        try:
            record = complete_run_record(target)
            if record["outcome"] == "crashed":
                raise ValueError("run record was killed by a signal")
            if record["outcome"] != status:
                raise ValueError("run record outcome differs from claim")
            if record["before"]["snapshotSha256"] != record["after"]["snapshotSha256"]:
                raise ValueError("run record has identity drift during execution")
            if record["candidate"]["head"] != citation["head"].lower():
                raise ValueError("run record HEAD differs from claim")
            if record["before"]["snapshotSha256"] != citation["identity"].lower():
                raise ValueError("run record identity differs from claim")
            READ_NOTES.append(f"claim '{name}' run record {run_display_path(target)} is historical; "
                              "use run --check for the current candidate")
        except (OSError, UnicodeError, ValueError, TypeError, KeyError) as error:
            errors.append(f"claim '{name}' run record {run_display_path(target)}: {run_display_path(error)}")
    return errors


LEVEL2_HEADING_RE = re.compile(r"^##\s+[^\n]*$", re.M)
RETURN_LABEL_RE = re.compile(r"^##\s+Return\b")
ATTEMPT_IN_LABEL_RE = re.compile(r"\battempt\s+([0-9]+\.[0-9]+)\b", re.I)
CLOSES_LINE_RE = re.compile(r"^Closes:\s*(\S+)\s*$", re.M)


def split_returns(text: str):
    """Split a task file into its returns: one (label, portion) per
    '## Return' heading that starts a receipt.

    A heading starts a receipt when it names an attempt ('## Return —
    attempt 7.2') or its body carries a 'Closes:' line — this keeps the
    brief's own '## Return' section (return path + doorbell line, per the
    brief template) from being mistaken for a receipt. Each portion ends at
    the next level-2 heading, so corrections that append returns (the
    designed norm) validate independently. Falls back to the whole text
    when no receipt heading is found.
    """
    headings = list(LEVEL2_HEADING_RE.finditer(text))
    returns = []
    for i, h in enumerate(headings):
        if not RETURN_LABEL_RE.match(h.group(0)):
            continue
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        portion = text[h.end():end]
        label = h.group(0)[2:].strip()
        if ATTEMPT_IN_LABEL_RE.search(label) or CLOSES_LINE_RE.search(portion):
            returns.append((label, portion))
    if not returns:
        return [("", text)]
    return returns


def validate_receipt(text: str, name: str, names=None):
    errors = []
    returns = split_returns(text)
    names = done_means_names(text) if names is None else names  # a caller holding only the return names them
    multi = len(returns) > 1

    # Cross-check 'Closes:' ids against the file's own frontmatter, when
    # the file has one (a standalone return file has none).
    fields, _, fm_errors = parse_frontmatter(text)
    fm_task = None
    present_attempts = set()
    if not fm_errors and fields:
        fm_task = fields.get("task") or None
        if fields.get("attempt"):
            present_attempts.add(fields["attempt"])
    for label, _ in returns:
        m = ATTEMPT_IN_LABEL_RE.search(label)
        if m:
            present_attempts.add(m.group(1))

    for label, portion in returns:
        prefix = f"{name}: {label}: " if multi else f"{name}: "

        closes = CLOSES_LINE_RE.findall(portion)
        if not closes:
            errors.append(
                prefix +
                "missing 'Closes: <id>'; close the task id explicitly, e.g. "
                "'Closes: 7' — delivery is proven by receipts, never by "
                "transport return codes"
            )
        for cid in closes:
            if not TASK_ID_RE.match(cid):
                errors.append(
                    prefix +
                    f"bad Closes id '{cid}'; use a task id ('7') or an "
                    f"attempt id ('7.2')"
                )
            elif fm_task and not closes_task(cid, fm_task, present_attempts):
                known = ", ".join(sorted(present_attempts)) or "none yet"
                errors.append(
                    prefix +
                    f"Closes id '{cid}' does not match this file's "
                    f"task '{fm_task}'; close '{fm_task}' or an attempt "
                    f"present in this file ({known})"
                )

        if label == "Return — your receipt":
            for blank in flow_module("flow_briefs").unfilled(visible(portion)):
                errors.append(prefix + f"the receipt form still holds {blank}; write what it asks for, or put a quoted one "
                              "in a code fence")

        secs = sections(portion, 3)
        for name_ in REQUIRED_RECEIPT_SECTIONS:
            if find_section(secs, name_) is None:
                errors.append(
                    prefix +
                    f"missing section '### {name_}'; the receipt contract "
                    f"requires: {', '.join(REQUIRED_RECEIPT_SECTIONS)}"
                )

        claims = find_section(secs, "Claims")
        if claims is not None:
            items = [
                line.strip()
                for line in claims.splitlines()
                if line.strip().startswith("- ")
            ]
            if not items:
                errors.append(
                    prefix +
                    "section 'Claims' has no claims; list each done-means "
                    "claim as '- <claim>: passed|failed|untested' with the "
                    "revision checked"
                )
            for item in items:
                if not claim_line(item, names):
                    errors.append(
                        prefix +
                        f"claim line '{item}' has no status; end it with "
                        f"': passed|failed|untested' plus the revision "
                        f"checked, e.g. '- suite-green: passed (rev c3d4e5f)'"
                    )

        sidecars = find_section(secs, "Sidecars")
        if sidecars is not None:
            for line in sidecars.splitlines():
                item = line.strip()
                if item.startswith("- ") and len(item[2:].split()) != 1:
                    errors.append(
                        prefix +
                        f"sidecar '{item[2:]}' must be a single artifact "
                        f"path (no spaces)"
                    )
    return errors


def closes_task(cid: str, task: str, present_attempts) -> bool:
    """A Closes id must be the task itself or an attempt of it that is
    actually present in the file (a return heading or the brief's
    frontmatter 'attempt')."""
    if cid == task:
        return True
    base, dot, _ = cid.partition(".")
    return bool(dot) and base == task and cid in present_attempts


# ---------------------------------------------------------------- selfcheck

def check_one(kind: str, path: Path):
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        return [
            f"{path.name}: not valid UTF-8 (byte offset {e.start}); save "
            f"the file as UTF-8"
        ]
    if kind == "doorbell":
        _, errors = parse_doorbell(text)
    elif kind == "brief":
        errors = validate_brief(text, path.name)
    else:
        errors = validate_receipt(text, path.name)
    return errors


def selfcheck(fixtures: Path) -> int:
    total = 0
    failures = []
    for kind, pattern in (("doorbell", "*.txt"), ("brief", "*.md"),
                          ("receipt", "*.md")):
        for expect_valid, sub in ((True, "good"), (False, "bad")):
            folder = fixtures / kind / sub
            if not folder.is_dir():
                failures.append(f"missing fixture folder {folder}")
                continue
            for f in sorted(folder.glob(pattern)):
                total += 1
                errors = check_one(kind, f)
                ok = not errors
                label = f"{kind}/{sub}/{f.name}"
                if ok == expect_valid:
                    verdict = "accepted" if ok else "rejected"
                    print(f"pass  {label} ({verdict}, as expected)")
                    if not ok:
                        print(f"      first error: {errors[0]}")
                else:
                    failures.append(label)
                    if ok:
                        print(f"FAIL  {label} (accepted, expected rejection)")
                    else:
                        print(f"FAIL  {label} (rejected, expected acceptance)")
                        for e in errors:
                            print(f"      {e}")

    demo_path = fixtures / "doorbell" / "good" / "done-basic.txt"
    if demo_path.is_file():
        record, _ = parse_doorbell(demo_path.read_text(encoding="utf-8"))
        print()
        print("doorbell demo — pane-visible text:")
        print(f"  {demo_path.read_text(encoding='utf-8').strip()}")
        print("doorbell demo — parsed record any agent can read:")
        print("  " + json.dumps(record))

    print()
    print(f"{total} fixture checks, {len(failures)} unexpected outcomes")
    return 1 if failures else 0


# ---------------------------------------------------------------- cli

def pinned_digest(value):
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", value):
        raise argparse.ArgumentTypeError(f"'{value}' is not a pin; use the sha256:<64 hex digits> "
                                         "that brief-digest prints")
    return value.lower()


def write_body(target, data):
    """One whole body and the footer that proves it: what `read` and `flow load` print."""
    footer = shown(f"-- end of body {target} | sha256:{hashlib.sha256(data).hexdigest()} bytes:{len(data)} --")
    sys.stdout.flush()
    sys.stdout.buffer.write(data + f"\n{footer}\n".encode("utf-8"))
    sys.stdout.flush()


def main(argv) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_door = sub.add_parser("doorbell", help="validate one doorbell line")
    p_door.add_argument("line")
    p_door.add_argument(
        "--parse", action="store_true",
        help="print the parsed record as JSON on success",
    )

    p_brief = sub.add_parser("brief", help="validate a brief file")
    p_brief.add_argument("path", type=Path)
    p_brief.add_argument("--matt", action="store_true", help="also check Matt preparation and selected paths")

    p_receipt = sub.add_parser(
        "receipt", help="validate a receipt (the return in a task file)"
    )
    p_receipt.add_argument("path", type=Path)
    p_receipt.add_argument("--matt", action="store_true", help="also check Matt preparation and the executor's current return reads")
    p_receipt.add_argument("--brief-digest", type=pinned_digest, metavar="sha256:DIGEST",
                           help="refuse the file when its brief no longer hashes to this digest (see brief-digest)")

    p_work = sub.add_parser("workflow", help="check recorded Matt gate evidence in existing state")
    p_work.add_argument("path", type=Path)
    p_work.add_argument("--gate", choices=("entry", "review", "accept"), required=True)

    p_read = sub.add_parser("read", help="print one complete UTF-8 body with its exact-buffer hash and size")
    p_read.add_argument("path", type=Path)

    p_digest = sub.add_parser("design-digest", help="print the digest of a plan's design decisions, minus its Griller: lines")
    p_digest.add_argument("path", type=Path)

    p_pin = sub.add_parser("brief-digest", help="print the digest of a brief: the text above its first '## Return' "
                                                "line, checkbox ticks ignored")
    p_pin.add_argument("path", type=Path)

    p_stamp = sub.add_parser("stamp", help="append 'Check: <value> at:<now, UTC>' as the last line of the Workflow section")
    p_stamp.add_argument("path", type=Path)
    p_stamp.add_argument("value", help="'<step or claim> | passed | <evidence>', without an at: time")

    p_proof = sub.add_parser("loads-proof", help="check the bodies a brief selects against the worker's Claude Code "
                                                 "session log")
    p_proof.add_argument("path", type=Path)
    p_proof.add_argument("--log", type=Path, required=True, help="the worker's session log (.jsonl), located by the lead")

    sub.add_parser("selfcheck", help="run the validator against its fixtures")

    p_run = sub.add_parser("run", help="publish a command record or check its current candidate")
    run_mode = p_run.add_mutually_exclusive_group(required=True)
    run_mode.add_argument("--out", type=Path)
    run_mode.add_argument("--check", type=Path)
    p_run.add_argument("--repo", type=Path)
    p_run.add_argument("--path", action="append", default=[])
    p_run.add_argument("argv", nargs=argparse.REMAINDER)

    args = parser.parse_args(argv)

    if args.cmd == "run":
        sys.stdout.reconfigure(errors="backslashreplace")
        return check_run_record(args) if args.check is not None else execute_run(args)

    if args.cmd == "loads-proof":
        try:
            errors, proofs = load_proof(regular_text(args.path), args.path, regular_text(args.log.expanduser()))
        except (OSError, UnicodeError, ValueError) as e:
            print(shown(f"error: {e}"), file=sys.stderr)
            return 2
        for proof in proofs:
            print(proof)
        for e in errors:
            print(shown(f"error: {args.path}: {e}"), file=sys.stderr)
        return 1 if errors else 0

    if args.cmd == "stamp":
        try:
            line = stamp_check(args.path, args.value)
        except (OSError, UnicodeError, ValueError) as e:
            print(shown(f"error: {args.path}: {e}"), file=sys.stderr)
            return 1
        print(shown(line))
        return 0

    if args.cmd == "design-digest":
        try:
            digest, ambiguous = design_parts(regular_text(args.path.expanduser()))
        except (OSError, UnicodeError) as e:
            print(shown(f"error: {e}"), file=sys.stderr)
            return 2
        if ambiguous:
            print(shown("error: " + UNCLOSED_MESSAGE.format(args.path)), file=sys.stderr)
            return 1
        if digest is None:
            print(shown(f"error: {args.path}: no '## Design decisions' section"), file=sys.stderr)
            return 1
        print(f"sha256:{digest}")
        return 0

    if args.cmd == "brief-digest":
        try:
            digest, unclosed = brief_parts(regular_text(args.path.expanduser()))
        except (OSError, UnicodeError) as e:
            print(shown(f"error: {e}"), file=sys.stderr)
            return 2
        if unclosed:
            print(shown("error: " + UNCLOSED_MESSAGE.format(args.path)), file=sys.stderr)
            return 1
        print(f"sha256:{digest}")
        return 0

    if args.cmd == "read":
        target = args.path.expanduser().resolve()
        try:
            data = target.read_bytes()
            data.decode("utf-8")
        except (OSError, UnicodeError) as e:
            print(shown(f"error: {e}"), file=sys.stderr)
            return 2
        write_body(target, data)
        return 0

    if args.cmd == "doorbell":
        record, errors = parse_doorbell(args.line)
        if errors:
            for e in errors:
                print(shown(f"error: {e}"), file=sys.stderr)
            return 1
        print("ok: doorbell")
        if args.parse:
            print(json.dumps(record, indent=2))
        return 0

    if args.cmd in ("brief", "receipt", "workflow"):
        path: Path = args.path
        if not path.is_file():
            print(shown(f"error: no such file: {path}"), file=sys.stderr)
            return 2
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            print(shown(f"error: {path}: not valid UTF-8 (byte offset {e.start}); save the file as UTF-8"),
                  file=sys.stderr)
            return 1
        if args.cmd == "brief":
            errors = validate_brief(text, str(path))
        elif args.cmd == "receipt":
            errors = validate_receipt(text, str(path))
            if args.matt:
                errors += validate_brief(text, str(path))
            if args.brief_digest:
                errors += brief_pin_errors(text, str(path), args.brief_digest)
        else:
            errors = []
        READ_NOTES.clear()
        if args.cmd == "workflow" or args.matt:
            try:
                errors += validate_workflow(text, path, getattr(args, "gate", "entry"),
                                            require_loads=args.cmd != "brief",
                                            receipt=args.cmd == "receipt")
            except (OSError, ValueError) as e:
                errors.append(f"{path}: invalid Workflow record: {e}")
        if errors:
            for e in errors:
                print(shown(f"error: {e}"), file=sys.stderr)
            return 1
        suffix = " (record checks only; execution needs evidence)" if args.cmd == "workflow" or args.matt else ""
        print(shown(f"ok: {args.cmd} {path}{suffix}"))
        for note in READ_NOTES:
            print(shown(f"note: {note}"), file=sys.stderr)
        return 0

    return selfcheck(Path(__file__).resolve().parent / "fixtures")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
