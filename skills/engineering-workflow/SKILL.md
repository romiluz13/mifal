---
name: engineering-workflow
description: Required Matt Pocock workflow entry for engineering research, planning, building, debugging and review when Matt is the selected methodology. Matt owns engineering in every harness.
---

# Engineering workflow

Mifal's contract for Matt Pocock's methodology, not one of Matt's skills.

## You are the driver

Matt's flow assumes a human who starts each skill, answers, decides and reads. In Mifal the session that takes the request does that (with a team, the lead). Settle a skill's procedural confirmations from sources (`tdd` and `to-spec` seams, the `to-tickets` breakdown), except what the human keeps; a worker uses its brief or rings HELP.

- Settle what the request, the repository and the agreement settle, and say which. Yours without asking: reading, branches and worktrees, tests and builds, a sub-agent for a read, a fresh check or a scoped task, and edits in scope.
- Go to the human for a change of scope, a blocker you cannot clear, or a reserved action. A human can answer when they are in this session and have not said they are away; when that is unknown, ask once and continue. With no one to answer, take the reversible option, record the assumption and its cost if wrong. An action that cannot be undone waits for the human. When a step needs what only the human has (an account, a key, a dashboard), do what you may and write one `wizard` for the rest, unasked; the human runs it.
- The human keeps: push, publish, deploy, release and merge into the default branch; messages or posts to anyone outside the team; installs; destructive operations, spending and access; commits other than local ones on the task's own branch, integration merges and the throwaway branches Matt's skills name (on the default branch, create the task branch first); choosing the tracker (unanswered: local Markdown, posting nothing), rejecting or closing someone's request, a wayfinder destination, and which deepening to explore; a cut of a workflow step; and a durable change to rules, memory or skills the task did not ask for, which you propose with evidence.
- Three tries at one gate without progress end the loop: record the blocker and move to other unblocked work, or stop.
- Finish with one decision-ready brief: what was built, the evidence, the retro's candidates with the most severe first, each decision you took for the human, and what only they can do. A human reads the pull request before it merges.

## Start

1. Read the repository instructions and the existing task state. Declare the deliverable, what is authorized and one route: research, plan, build, debug, review, triage or wayfinder.
2. Load the `ask-matt` skill completely, and choose the path with its branches. Its three on-ramps are yours to start: `triage` for raw issues you did not write (recommend, then wait for the human's direction; a request that names the outcome gives it for those states; run an outside contributor's code only in a sandbox without credentials; with none, ask the human); `diagnosing-bugs` for a hard bug (known cause and stated behaviour: build with `tdd` on its own); `wayfinder` for work too large or unclear for one session (its human-in-the-loop tickets stay the human's).
3. Show `Owner: Matt | Route: <route> | Phase: <phase> | Next gate: <evidence>` and a `Path:` line: the steps that will run and the Ask Matt branch that dropped any. Repeat the first line at consequential transitions.
4. Before the first edit or dispatch, open the record, which flow keeps, for work that edits files, any team, and every triage or wayfinder session (one record each): `mifal flow start ROUTE --goal GOAL --done "CLAIM: CHECK" --read NAMES` (without `mifal` on the PATH: `python3 ~/.agents/skills/team-lead/scripts/flow.py`). The claims are the original required outcomes, each with its deciding command. Decide DDD and UX in words: pass both `--ddd` and `--ux`, as `"applies: WHY"` or `"n/a: WHY"`. Save the human's message word for word, pass it as `--request FILE`, then each file they gave: flow holds the griller and the last review to it. On triage, wayfinder and a diagnosis without a fix nobody does: check the result against it yourself. The brief for a screen takes `--screen "WHAT"`. Other read-only work for one session needs none: its `Path:` steps are the checklist; say when each closes. Then start.

One agent is the default. For a team request, or parallel writers on independent slices when the request or the agreement says so, load the `team-lead` skill completely before coordinating.

**Loading a skill.** Prefer the native skill tool; otherwise read `~/.agents/skills/<name>/SKILL.md`, or `flow load NAME`. Read a SKILL.md before saying what it does, that you loaded it, or that its step can be skipped; read a changed body again.

## Working with flow

`flow` alone shows the step, its skills, the evidence owed and the next command. It closes a step only on evidence, which never proves you read or thought, so these stay yours:

- Load a step's skills before its work. Scale depth, never the steps.
- Only the human cuts a step that Ask Matt's branches keep, at any time and in their own words; silence is not a cut. `flow cut` records it. Ask Matt's branch is not a cut: `flow branch` records it before you act on it. `flow route` changes a route that proved wrong.
- A delegate's claim or an unrelated passing command is not evidence. When evidence fails, return to diagnosis or implementation (`flow back`) and review again what changed. When it cannot be had, keep the step open and report the blocker.
- **Brakes, in order:** the repository's deterministic checks (types, lint, tests) pass before anyone reviews built work; then the review, once every worker writing to the reviewed tree has returned; then your own read. A review-only request reports failing checks as findings, and runs outside code only as `triage` does. Where checks are missing, propose the repository's own check command, installing nothing unasked.
- Check each finding against the code before applying it, one at a time; settle an unclear one from sources, else ask the lead or the human.
- Run the retro on every build and fix, from the session's record and not your memory.
- You cannot clear your own window: use a sub-agent or an allowed new session, else ask the human, and never claim you cleared.
- Material decisions and multi-session state go in the repository's existing task or document location.
- **After a compaction,** run `flow` and show the lines of step 3 again. Reload this skill, the bodies of the open step and every skill still in use (a lead also `team-lead`; Ask Matt when a routing decision is still ahead), then resume at the first open step.

When flow does not run, or the open record is an older one without `Flow: 1`, say so, follow the [record card](references/record-card.md) (only for a record kept by hand) and report the work as hand-kept. Open the [phase record](references/phase-record.md) when a refusal is unclear.

## What each route proves

- **Research:** answered questions, dated primary sources, contradictions and uncertainty; every material conclusion checked. It writes only its note; an explanation writes nothing.
- **Plan:** acceptance criteria, affected seams, dependencies, approach, check commands, no blocking decision open.
- **Build:** success stated before edits, behavioural slices.
- **Debug:** the original failure observed, a tested root cause, the fix removes that failure, regressions pass. Without a reproduction, no hypothesis: stop, say what you tried and ask. An existing failing test counts for `tdd`; diagnosis-only work says no fix was made.
- **Grilling:** a build's first step is Matt's interview. Skip it only when the request or an accepted plan or ticket states the behaviour concretely; calling it concrete is not enough. For the request's words, `flow start` takes `--single WHY --stated "WORDS" --source WHERE`. Run `grill-with-docs` with the human and close when they confirm a shared understanding. Only when nobody can answer, settle it yourself in the form flow prints. When a prototype ran, cite its branch. A design that is hard to reverse (a public interface, data or a schema, removed behaviour, security, a new dependency) goes to a second agent to grill, and then closes with `--plan`, or to the human; on a bug fix too.
- **Review:** a build reviews the commits from Start. Findings name the spec and stay in two axes, Standards and Spec, never merged; each has its place, trigger, rule or spec line, consequence and evidence; an empty axis says what was examined. Check for duplicates and false positives. Use `code-review`'s two fresh sub-agents when you can, else label yours self-review; independent review means a reviewer outside the session. A review-only request is remediated only when asked. Without a record, pin uncommitted work with `~/.agents/mifal/tools/review-snapshot.py` (`--path` for every changed file). Give reviewers the pinned identity, commands and file list, and check the same identity after; never commit just for a review diff.

## Beside the flow

- **Specialists.** At the start and when scope or technology changes, pick those that apply from your harness's skill descriptions, load only those, and record a consequential omission.
- **DDD** is Mifal's documentation check. Select it when the user asks, technology is unfamiliar, a consequential API, lifecycle or security assumption lacks evidence, or behaviour contradicts one: show `Validation: DDD`, and load `ddd` with `ddd-scope` in research, `ddd-ground` in planning, `ddd-verify` in review.
- **UI and UX.** For changed user journeys, visual direction or interaction, backend changes with user-visible effects included, read [UI/UX acceptance](../team-lead/references/ux-acceptance.md) at planning and before acceptance, solo too.
- **Many tickets.** Use `implement-spec` when parallel execution is authorized and the harness supports it, never inside an active Pi run; otherwise one writer in dependency order, each ticket in a fresh context. Record one scheduler and one integration owner.
- **Setup.** Run `setup-matt-pocock-skills` before a repository's first engineering flow. Without it a one-off fix still goes on, with the request as its spec, and says so. Once setup records a tracker, Matt's skills write to it, comments to reporters included: the one exception to the outside-post rule.
- **Local overrides of Matt's procedures** (record any other here): under Team Lead, the grilled user is the lead: another agent grills the lead, and only what the lead cannot settle goes to the human. Distributed grilling feeds to-spec: the lead runs `to-spec` and `to-tickets` itself, with the round and answer files as the conversation. `implement-spec`'s fix step takes the findings you upheld; read its [workflow map](references/workflow-map.md) row before you start it.
- Report a skill installed, its body loaded and its behaviour seen as three separate claims.
