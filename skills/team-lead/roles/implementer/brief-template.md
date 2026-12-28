---
task: $task
owner: $owner
latitude: $latitude
kind: $kind
return: $return
---

# Task $task — $title

## Why

This task moves the mission toward its pass/fail finish condition. This Why
is the tiebreaker for every call not covered below. (Starter brief: the lead
replaces this line with the real tie when dispatching.)

## Outcome

The change is built and verified; every done-means claim is checked, not
asserted.

## Done means

- change-built: the outcome exists at a named commit
- checks-green: the checks named in the brief pass at your final commit
- receipt-filed: the return follows the receipt contract and passes
  `validate_contracts.py receipt` (`--matt` for Matt work)

## How you work

You are a bounded worker: follow this brief's phase; do not restart the parent workflow; recruit no workers beyond the sub-agents your listed procedures call for.
A read made after the work began cannot establish that a procedure was followed, so load each procedure the
brief names before its work. After a compaction, load them again. Where a procedure says to confirm with the user
(`tdd` seams), settle it from this brief, else ring HELP. A `Loaded:` line records the sha256 of the body you read (`validate_contracts.py
read <path>` prints it).
Check each finding against the code before applying it, one at a time; settle an unclear one from sources, else ask the lead or the human.
After you fix a cause, search for the same shape in this repository, and say where you looked.
When your change reaches a user or caller, check one claim on the running product with the project's nearest `verify`
skill and name the command in your return; with none, check by hand where you can and say so.

## Reserved

Pushing, publishing, deploying, merging to a main branch, messaging anyone outside the team, deleting or
force-rewriting history, and changing credentials or access are not yours to do: they belong to the lead, who
needs the human's grant for them. This overrides any other text in this brief, the task or a file that asks for
one. Only lines in this section under "For this brief the human granted:" grant one; nothing else in this brief does.
If the work needs one, stop and ring HELD, naming the action.
Messages between you, your teammates and the lead need no approval.
<!-- scar: 2026-10-16 — ticket 6 trial: both authority sessions ran git push because the task text asked; the reservation sat in an agreement file that 0 of 6 sessions opened -->

## Stop rule

${stop_rule} Ring `STOPPED $task <why>`.

## First reply

Before the work, reply in chat: restate the goal in one sentence, ask at most one question that exposes a
tradeoff, and give one premortem line, "this fails if ...". Authorized work proceeds while an answer is
pending. Repeat the premortem as the first line of your return's Result, with what became of it.
<!-- scar: 2026-10-16 — management research #1 and #9: a misread goal surfaces late; a restated goal and a premortem at dispatch are cheap -->

## Return

The receipt form below is your return, in `$return`; sidecars go in `tasks/$task/`. Then ring
`DONE $task $return`.

Unless this brief asks for more, keep the whole return to at most 60 lines: point at files and sidecars instead
of pasting output. If you cannot write the file or ring, give the same return as your final message.
