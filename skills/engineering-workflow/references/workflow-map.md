# Workflow map

Ask Matt body: sha256:9a09d9820b3c758ae687cd938d20358a106169144def985c850d51e0bc403319

A hand-written table of the shipped skills: where each one runs, who invokes it, by what path, what it needs and what evidence shows it ran. It is not a router. Ask Matt (`skills/ask-matt/SKILL.md`) stays the only branch map, no row here decides a branch, and none of Matt's text is copied. `validate_contracts.py` reads this file at every Matt gate.

## Keeping it true

The `Ask Matt body:` line pins the Ask Matt body this map was reviewed against. When the installed body differs, every Matt gate holds with a message naming this map. `mifal doctor` names the repair for a user, whose map comes with a release; Mifal's maintainer clears it: read the new Ask Matt body, fix the rows that no longer match, then replace the digest with the one that `validate_contracts.py read ~/.agents/skills/ask-matt/SKILL.md` prints in its footer.

The same check refuses a map that omits a shipped skill, lists one that is not shipped, gives a `/skill` that Ask Matt names neither a row nor a line under **Named by Ask Matt, not shipped**, lists a shipped skill there, or places a skill the wrong way:

- **Ask Matt rows** hold only skills that the installed Ask Matt body names as `/skill`. The Anchor says where Ask Matt places the skill.
- **Local attachments** attach to an Ask Matt row by name. They add a specialist at a phase, never a branch.
- **Factory section** holds what Ask Matt does not name: the factory core, and the starts Ask Matt does not cover.

It also refuses a map with a repeated authoritative section, or with more tables than its four skill tables and the steps table. Both are read the way GitHub-flavored Markdown reads them: a heading is ATX (up to 3 spaces of indent, an optional closing `#` run) or setext (`===` or `---` underline), matched without regard to case or level; a table is any delimiter row outside a fence, with or without outer pipes, one or more hyphens per cell and up to 3 spaces of indent. Headings and tables written as raw HTML, or nested in a blockquote or a list item, are not recognised. The check covers structure, coverage, category and body freshness. It does not show that a row's prose matches Ask Matt or describes what the skill does; a reviewer reads the rows against the installed body.

Columns: Route and phase also decides which step's start Check a body's read is held against (only a body with a `Procedure:` line or a step of its own is held; the steps are in the phase record, under 'Procedures and reads'). Route and phase uses the route words of the Required steps table below (research, plan, build, debug, review), plus `all` and `standalone`. Invoker is the lead (a solo agent counts as the lead) or a worker by brief. Evidence is what a gate or a reviewer can check; a `Loaded:` line records a read declaration and a hash, never that the skill was retrieved completely or applied. Anything not listed here is not shipped; the steward inventory discovers it from the user's own library.

## Ask Matt rows

| Skill | Route and phase | Invoker | Invocation path | Dependencies | Evidence | Anchor |
|---|---|---|---|---|---|---|
| ask-matt | all: scope (entry; picks the procedure for the active phase) | lead; a worker only when its brief lists it | engineering-workflow, Start step 2; brief `Procedure:` line | the skills it routes to | `Procedure:` and `Loaded:` lines in the lead's record (the validator requires both); a worker brief under that record leaves them out | ask-matt: this body |
| grill-with-docs | plan: resolve (main flow step 1, in a working directory) | lead; the griller worker by brief when the lead's plan is grilled | Skill tool (lead); brief `Procedure:` line | grilling, domain-modeling | `Grilling:` line; `Procedure:` and `Loaded:` for grill-with-docs, grilling and domain-modeling; at accepted, the plan artifact pinned by digest with `## Accepted scope` and `## Design decisions` | ask-matt: main flow step 1 |
| grill-me | plan: resolve (main flow step 1, with no working directory) | lead | Skill tool (lead); brief `Procedure:` line | grilling | `Grilling:` line; `Procedure:` and `Loaded:` for grill-me and grilling | ask-matt: Standalone |
| grilling | plan: resolve (the interview primitive under every grill wrapper; triage, wayfinder and improve-codebase-architecture also run it; used directly only when you want the interview with no wrapper around it) | lead, through a wrapper or directly; the griller worker by brief | the wrapper's own Skill tool call; or a direct Skill tool call or brief `Procedure:` line | no dependencies | `Loaded:` line (the validator requires it with the wrapper, and in a griller task at `Grilling: accepted`) | ask-matt: Standalone |
| domain-modeling | plan: resolve (driven by grill-with-docs; or used directly when the words, not the process, are the problem) | lead, through grill-with-docs; the lead or a worker (by brief) directly | the wrapper's own Skill tool call; or a direct Skill tool call or brief `Procedure:` line | no dependencies | `Loaded:` line; edits to GLOSSARY.md and ADRs when the interview settles a term or a hard-to-reverse decision | ask-matt: Vocabulary underneath |
| prototype | plan: resolve (the detour in main flow step 2, when a question needs a runnable answer) | lead | Skill tool (lead), in a fresh session after a handoff (a sub-agent or worktree is that session; a taste choice between variants goes to the human in the brief) | no dependencies | the throwaway program on its `prototype/NAME` branch (the skill's own commit there), pointed at from the implementation ticket | ask-matt: main flow step 2 |
| handoff | all: any phase boundary (the bridge to and from a prototype; a new harness, a new directory, a colleague or a side task found mid-phase) | lead | Skill tool (lead) | no dependencies | the handoff Markdown file, named in the next session's brief | ask-matt: main flow step 2 |
| to-spec | plan: plan (main flow step 3, when the build is multi-session) | lead | Skill tool (lead), in the grilling context | no dependencies | the spec on the configured tracker (local form: `.scratch/FEATURE/spec.md`); `Loaded:` line | ask-matt: main flow step 3 |
| to-tickets | plan: plan (main flow step 3, after to-spec) | lead | Skill tool (lead), in the grilling context | no dependencies | the tickets on the configured tracker (local form: one file per ticket under `.scratch/FEATURE/issues/`, each with `Blocked by:`); `Loaded:` line | ask-matt: main flow step 3 |
| implement | build: implement (main flow step 3: right here, in the same context window, on a single-session build; on a multi-session build, one ticket per worker with context cleared between tickets) | lead, on a single-session build; worker (by brief), one ticket each, on a multi-session build | Skill tool in the current context window (lead); brief `Procedure:` line (worker); the validator requires implement and tdd at a behavioral build implement phase unless `Implement: n/a:` is declared | tdd, code-review | `Loaded:` lines; the commit it makes on the task's own branch, then the fix commits after code-review, with the review snapshot pinned again after each; a fresh context for each ticket on a multi-session build (how: the entry); the commit named in the receipt; `Check:` lines | ask-matt: main flow step 3 |
| implement-spec | build: implement (the whole spec in one run, parallel across the ticket frontier). The lead loads `team-lead` and records `Implement: n/a: coordination: implementers build the tickets`; each implementer brief lists `implement` and `tdd`, carries the parent's `Grilling:` line and leaves `code-review` to the run's one final review, so no ticket gets its own reviewer. Its reset of a new worktree holding no work of its own is not destructive, and the brief says so; its steps on a pull request the human asked for are allowed | lead (scheduler) | Skill tool (lead) when parallel execution is authorized; brief `Procedure:` line for each implementer | tdd, code-review | `Scheduler:` and `Integration owner:` lines; the integration branch, whose merges are the run's own; one code-review over it; with a pull request open or requested, its body rewrite, review-report comment and ready mark, while opening it waits for the human's push | ask-matt: main flow step 3 |
| tdd | build: implement and remediate | lead, directly or through implement (on its own, without a full spec); worker (by brief) | Skill tool (lead); implement calls it; brief `Procedure:` line (worker) | codebase-design | `Loaded:` line; the red-then-green tests named in the receipt Claims | ask-matt: main flow step 3 |
| code-review | build and debug: review; review: review | lead, directly (on its own, against a fixed point) or through implement; worker (by brief) | Skill tool (lead); implement calls it; brief `Procedure:` line (worker); the validator requires it at the review and accept gates | no dependencies | `Loaded:` line; `Snapshot:` pinned by review-snapshot; findings, each with a location, a trigger and a consequence | ask-matt: main flow step 3 |
| pr | build: report (when the work goes up as a pull request) | lead or worker, whoever writes the PR body | model-invoked (Ask Matt: the agent reaches for it whenever it writes a PR) | no dependencies | the PR body with its visual, its before-and-after evidence and its one-way or two-way door call; opening or pushing the PR stays a reserved action | ask-matt: main flow step 3 |
| retro | build and debug: retro | lead (one parent retrospective closes a coordinated build) | engineering-workflow, Working with flow; brief `Procedure:` line | writing-for-agents | `Retro:` line pinned by digest to a report with `## Sources` and `## Findings`; the `Check:` line for retro; `Loaded:` lines for retro and writing-for-agents | ask-matt: main flow step 4 |
| triage | plan: scope (an on-ramp for incoming issues and external pull requests you did not create) | lead | Skill tool (lead) | grilling, domain-modeling | agent-ready issues on the tracker, each with its triage state, and its comments to reporters (tracker writes setup authorizes); `Loaded:` line | ask-matt: On-ramps |
| diagnosing-bugs | debug: reproduce, hypothesis, diagnose and fix | lead (solo) or worker (by brief) | brief `Procedure:` line; the validator requires it in those phases | no dependencies | `Loaded:` line; the failing one-command loop; the regression test; a retro after the fix | ask-matt: On-ramps |
| wayfinder | plan: scope and resolve (a foggy effort too big for one session) | lead | Skill tool (lead) | grilling, domain-modeling, research, prototype | the shared map of decision tickets on the tracker, one ticket per fresh session; its research branch commits are the skill's own and any push it asks for is the human's; it hands off at to-spec | ask-matt: On-ramps |
| improve-codebase-architecture | plan: inspect (the upkeep survey of deepening opportunities) | lead | Skill tool (lead) | codebase-design, grilling, domain-modeling | the visual HTML report; the chosen opportunity continues at grill-with-docs | ask-matt: Codebase health |
| codebase-design | all: reference vocabulary for design, loaded by tdd and improve-codebase-architecture, or used directly when the shape of a module is the problem | lead or worker (by brief), directly or through tdd or improve-codebase-architecture | a direct Skill tool call or brief `Procedure:` line; otherwise called by those skills | no dependencies | `Loaded:` line when a design question arises | ask-matt: Vocabulary underneath |
| research | research: investigate (also the research phase before a plan or a build) | lead delegates the reading to a worker by brief | Skill tool (lead); brief `Procedure:` line | no dependencies | the cited Markdown file in the repository, with dated primary sources | ask-matt: Standalone |
| to-questionnaire | plan: resolve (when the missing answer sits with someone else) | lead | Skill tool (lead) | no dependencies | the questionnaire file sent to its recipient; the answers feed grill-with-docs or to-spec | ask-matt: Standalone |
| wizard | build: implement (steps only a human can take: credentials, dashboards, cutovers) | lead hands the script to the human | model-invoked when the agent reaches a step only the human can pass | no dependencies | the generated wizard script and the human's own completion of each step | ask-matt: Standalone |
| wait-what | all: any phase in which a message did not land | lead | Skill tool (lead), when the human says the message did not land | no dependencies | the re-pitched message in plain words | ask-matt: Standalone |
| writing-for-agents | standalone (also build and debug: retro, where it is loaded with retro) | lead or worker (by brief) | Skill tool; brief `Procedure:` line with retro | no dependencies | `Loaded:` line (the validator requires it with retro) | ask-matt: Standalone |
| setup-matt-pocock-skills | plan: scope (the precondition before the first engineering flow in a repository) | lead | Skill tool (lead) | no dependencies | the repository's docs/agents files for tracker, triage labels and domain layout | ask-matt: Precondition |

## Named by Ask Matt, not shipped

- teach: it teaches a person a topic over several sessions, which is not engineering work. When Ask Matt points to `/teach`, say that Mifal does not ship it, and go on.

## Local attachments

| Skill | Route and phase | Invoker | Invocation path | Dependencies | Evidence | Anchor |
|---|---|---|---|---|---|---|
| ddd | all: only when DDD applies | lead selects; worker loads by brief | brief `Procedure:` line; the validator requires it with the current phase body when `DDD: applies:` is recorded | the DDD phase body for the current phase | `DDD: applies:` line; `Loaded:` lines for ddd and the phase body | attaches: research, grill-with-docs, code-review |
| ddd-scope | all: the research, context, source, investigate, inspect and reproduce phases, when DDD applies | lead (solo) or worker (by brief) | brief `Procedure:` line | ddd | `Loaded:` line; the official-documentation findings cited in the plan | attaches: research |
| ddd-ground | all: the plan, resolve and hypothesis phases, when DDD applies | lead or worker (by brief) | brief `Procedure:` line | ddd | `Loaded:` line; decisions cited to their sources in the plan | attaches: grill-with-docs |
| ddd-verify | all: the review, verify, regression, substantiate, retro, report and deliver phases, when DDD applies | lead (solo) or worker (by brief) | brief `Procedure:` line | ddd | `Loaded:` line; the finished code compared with its cited sources | attaches: code-review |
| frontend-design | build and debug: review (offered at grilling and implement when a screen changes) | lead (solo) or worker (by brief) | brief `Procedure:` line, with the ux-acceptance reference; the validator requires the reference when `UX: applies:` is recorded | no dependencies | `UX: applies:` line; a `Loaded:` line for `team-lead/references/ux-acceptance.md`, the one read the gate asks for (a brief with `--screen` lists frontend-design too); the journey walkthrough in the receipt | attaches: grill-with-docs, code-review |
| agent-browser | build and debug: verify (no step of its own: it exercises the affected journey during implement and at review; to open a page, Claude in Chrome comes first where the session has it) | lead (solo) or worker (by brief) | brief `Procedure:` line; for a discovery stub, also load the installed CLI's workflow guide before running browser commands | the installed agent-browser CLI and its workflow guide | `Loaded:` line; the traced steps and observed results in the receipt | attaches: code-review |

## Factory section

Starts and parts that Ask Matt does not name. Nothing here claims an Ask Matt branch.

### Factory core

| Skill | Route and phase | Invoker | Invocation path | Dependencies | Evidence | Anchor |
|---|---|---|---|---|---|---|
| engineering-workflow | all: every phase (the routes, the record and the gates) | lead; a standalone worker brief | the per-harness entry pointer; brief `Procedure:` line | ask-matt, team-lead, code-review, ddd, ddd-scope, ddd-ground, ddd-verify | `Procedure:` and `Loaded:` lines in every Matt record; the Phase checklist; the `workflow` gate runs | factory: the common execution contract |
| team-lead | all: coordination (assign, dispatch, accept) | lead | Skill tool (lead); `Implement: n/a: coordination:` requires its `Loaded:` line | herdr-adapter, validate-contracts, and the herdr skill when Herdr is the channel | the `Implement:` line; `Loaded:` line; one brief and one receipt per task | factory: team coordination |
| herdr-adapter | all: dispatch, resume and acceptance of Matt tasks | lead | the `tools/herdr_adapter` command line; its task JSON carries the Workflow keys into the brief | validate-contracts | its journal and task state, the doorbell lines and a receipt per attempt | factory: team coordination |
| validate-contracts | all: the entry, review and accept gates, and the brief and receipt checks | lead and worker | `python3 ~/.agents/skills/team-lead/scripts/validate_contracts.py` with brief, receipt or workflow; the adapter loads it as a module | no dependencies | the exit code and stderr of each run, recorded as `Check:` lines | factory: the gates |
| herdr | all: coordination (when the check in `herdr.md` says a TUI pane: the lead's channel to teammates in panes) | lead; a worker only when its brief lists it | Skill tool (lead), after `team-lead/references/herdr.md` | the installed herdr CLI | the pane checks before each prompt; the teammate's receipt | factory: the team's channel |
| herdr-core | all: coordination (when the check in `herdr.md` says Desktop: the same channel in Herdr Desktop) | lead; a worker only when its brief lists it | Skill tool (lead), after `team-lead/references/herdr.md` | the installed hc CLI | the terminal checks before each prompt; the teammate's receipt | factory: the team's channel |

### Starts Ask Matt does not cover

| Start | Route and phase | Invoker | Invocation path | Dependencies | Evidence | Anchor |
|---|---|---|---|---|---|---|
| operational or one-off task | build: scope through report (the build steps below, unchanged) | lead | engineering-workflow, Start step 1, declares the build route; no Ask Matt branch is claimed | engineering-workflow, code-review, retro, and wizard for steps only a human can take | the Workflow record with Route build and the build steps' evidence; reserved actions wait for the human's quoted grant | factory: Ask Matt has no start for an agent-doable operational task |
| team coordination | all: coordination (assign, dispatch, accept) | lead | team-lead, with the herdr-adapter or plain briefs | team-lead, herdr-adapter, validate-contracts | the `Implement: n/a: coordination:` line; one brief and one receipt per task; the parent `workflow` gate runs | factory: Ask Matt covers building, not running workers |

## Required steps

The one list of every route's steps, in order, with build split by Ask Matt's multi-session branch and wayfinder by its two modes. The gates read only this table. Every route here runs through `mifal flow`; a record written by hand, without its `Flow: 1` line, takes research, plan, build, debug or review. It restates the engineering entry and Ask Matt; it decides no branch, and when this table and Ask Matt disagree, Ask Matt is right. A row anchored `factory:` is Mifal's own step, which no skill of Matt's states.

A step is a checklist item whose label, or whose words before the first colon, are the step's name (case, punctuation and a leading "to" do not matter: `- [x] To-spec: done` counts; `- [x] To-spec skipped` does not). A step before one that is already done, or before the review or accept gate, must show as done on the Phase checklist, or a `Cut:` line must quote the human who cut it. A step still ahead of the record is pending, never a skip. The branch is the record's `Route decision`; it is read from the parent `State:` when the record has none.

Skills: `!` marks a body the gates require in the record, `(fix)` only at that phase, `or` an alternative. Offers are `condition: skill`, shown at the step and never owed.

| Route | Branch | Step | Skills | Evidence | Gate | Boundary | Offers | Anchor |
|---|---|---|---|---|---|---|---|---|
| research | - | scope | - | file | entry | continue | a message did not land: wait-what | factory: Mifal adds this step |
| research | - | source | - | file | entry | continue | - | factory: Mifal adds this step |
| research | - | investigate | research | file | entry | continue | - | ask-matt: Standalone |
| research | - | synthesize | - | file | entry | continue | - | ask-matt: Standalone |
| research | - | review | - | review | review | continue | - | factory: Mifal adds this step |
| research | - | verify | - | file | accept | continue | - | factory: Mifal adds this step |
| plan | - | scope | - | file | entry | continue | no docs/agents/issue-tracker.md: setup-matt-pocock-skills; a message did not land: wait-what | factory: Mifal adds this step |
| plan | - | inspect | - | file | entry | continue | - | factory: Mifal adds this step |
| plan | - | resolve | grill-with-docs or grill-me, grilling, domain-modeling | grilling | entry | continue | a question needs a runnable answer: prototype; the detour needs a fresh session: handoff; the missing answer sits with someone else: to-questionnaire; a fact needs outside reading: research; the shape of a module is the problem: codebase-design | ask-matt: main flow step 1 |
| plan | - | plan | - | file | entry | continue | the build is multi-session: to-spec; a spec needs tickets: to-tickets | factory: Mifal adds this step |
| plan | - | review | - | review | review | continue | - | factory: Mifal adds this step |
| plan | - | verify | - | file | accept | continue | - | factory: Mifal adds this step |
| build | yes | scope | - | file | entry | continue | no docs/agents/issue-tracker.md: setup-matt-pocock-skills; a message did not land: wait-what | factory: Mifal adds this step |
| build | yes | grilling | grill-with-docs or grill-me, grilling, domain-modeling | grilling | entry | continue | a question needs a runnable answer: prototype; the detour needs a fresh session: handoff; the missing answer sits with someone else: to-questionnaire; a fact needs outside reading: research; the shape of a module is the problem: codebase-design; a screen changes: frontend-design; the look is still open, run a direction round (frontend-design references/interface/interface.md): prototype | ask-matt: main flow step 1 |
| build | yes | to-spec | to-spec | spec | entry | continue | - | ask-matt: main flow step 3 |
| build | yes | to-tickets | to-tickets | tickets | entry | continue | - | ask-matt: main flow step 3 |
| build | yes | implement | implement! or implement-spec, tdd! | implement | entry | fresh context per ticket | a design question needs a runnable answer: prototype; a step only the human can take: wizard; a new harness, a new directory, a colleague or a side task found mid-phase: handoff; the shape of a module is the problem: codebase-design; a screen changes: frontend-design; the look is still open, run a direction round (frontend-design references/interface/interface.md): prototype | ask-matt: main flow step 3 |
| build | yes | review | code-review! | review | review | continue | the work goes up as a pull request, before its body is written: pr | ask-matt: main flow step 3 |
| build | yes | retro | retro!, writing-for-agents! | retro | accept | continue | - | ask-matt: main flow step 4 |
| build | no | scope | - | file | entry | continue | no docs/agents/issue-tracker.md: setup-matt-pocock-skills; a message did not land: wait-what | factory: Mifal adds this step |
| build | no | grilling | grill-with-docs or grill-me, grilling, domain-modeling | grilling | entry | continue | a question needs a runnable answer: prototype; the detour needs a fresh session: handoff; the missing answer sits with someone else: to-questionnaire; a fact needs outside reading: research; the shape of a module is the problem: codebase-design; a screen changes: frontend-design; the look is still open, run a direction round (frontend-design references/interface/interface.md): prototype | ask-matt: main flow step 1 |
| build | no | implement | implement!, tdd! | implement | entry | continue | a design question needs a runnable answer: prototype; a step only the human can take: wizard; a new harness, a new directory, a colleague or a side task found mid-phase: handoff; the shape of a module is the problem: codebase-design; a screen changes: frontend-design; the look is still open, run a direction round (frontend-design references/interface/interface.md): prototype | ask-matt: main flow step 3 |
| build | no | review | code-review! | review | review | continue | the work goes up as a pull request, before its body is written: pr | ask-matt: main flow step 3 |
| build | no | retro | retro!, writing-for-agents! | retro | accept | continue | - | ask-matt: main flow step 4 |
| debug | - | scope | - | file | entry | continue | no docs/agents/issue-tracker.md: setup-matt-pocock-skills; a message did not land: wait-what | factory: Mifal adds this step |
| debug | - | reproduce | diagnosing-bugs! | reproduce | entry | continue | - | ask-matt: On-ramps |
| debug | - | hypothesis | diagnosing-bugs! | hypothesis | entry | continue | - | ask-matt: On-ramps |
| debug | - | diagnose | diagnosing-bugs!, tdd! (fix) | diagnose | entry | continue | no good seam locks the fix: improve-codebase-architecture; a step only the human can take: wizard; a new harness, a new directory, a colleague or a side task found mid-phase: handoff; the shape of a module is the problem: codebase-design | ask-matt: On-ramps |
| debug | - | review | code-review! | review | review | continue | the work goes up as a pull request, before its body is written: pr | factory: every behavioural fix is reviewed |
| debug | - | regression | - | regression | review | continue | - | ask-matt: On-ramps |
| debug | - | retro | retro!, writing-for-agents! | retro | accept | continue | no good seam locks the fix: improve-codebase-architecture | ask-matt: On-ramps |
| review | - | scope | - | file | entry | continue | a message did not land: wait-what | factory: Mifal adds this step |
| review | - | inspect | - | file | entry | continue | - | ask-matt: main flow step 3 |
| review | - | review | code-review! | review | review | continue | - | ask-matt: main flow step 3 |
| review | - | substantiate | - | file | review | continue | - | factory: Mifal adds this step |
| review | - | verify | - | file | accept | continue | - | factory: Mifal adds this step |
| triage | - | scope | triage | tracker | entry | continue | no docs/agents/issue-tracker.md: setup-matt-pocock-skills; a message did not land: wait-what | ask-matt: On-ramps |
| triage | - | context | - | tracker | entry | continue | - | ask-matt: On-ramps |
| triage | - | recommend | - | tracker | entry | continue | - | ask-matt: On-ramps |
| triage | - | verify-claim | - | verify-claim | entry | continue | - | ask-matt: On-ramps |
| triage | - | grill | grilling, domain-modeling | grilling | entry | continue | - | ask-matt: On-ramps |
| triage | - | outcome | - | tracker | accept | continue | - | ask-matt: On-ramps |
| wayfinder | chart | scope | wayfinder | tracker | entry | continue | no docs/agents/issue-tracker.md: setup-matt-pocock-skills; a message did not land: wait-what | ask-matt: On-ramps |
| wayfinder | chart | destination | grilling, domain-modeling | grilling | entry | continue | - | ask-matt: On-ramps |
| wayfinder | chart | frontier | grilling, domain-modeling | grilling | entry | continue | - | ask-matt: On-ramps |
| wayfinder | chart | map | - | tracker | entry | continue | - | ask-matt: On-ramps |
| wayfinder | chart | tickets | - | tracker | entry | continue | - | ask-matt: On-ramps |
| wayfinder | chart | research | research | tracker | accept | continue | the map is clear: to-spec | ask-matt: On-ramps |
| wayfinder | work | scope | wayfinder | tracker | entry | continue | a message did not land: wait-what | ask-matt: On-ramps |
| wayfinder | work | claim | - | tracker | entry | continue | - | ask-matt: On-ramps |
| wayfinder | work | resolve | grilling, domain-modeling | tracker | entry | continue | a research ticket: research; a prototype ticket: prototype | ask-matt: On-ramps |
| wayfinder | work | record | - | tracker | accept | new session per ticket | the map is clear: to-spec | ask-matt: On-ramps |
