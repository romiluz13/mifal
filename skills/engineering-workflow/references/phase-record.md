# Phase record: what a refusal means

Reference for the refusals of `validate_contracts.py`. Open the section whose words the refusal uses, not the whole file. Flow writes these lines itself; in a record
kept by hand you do, starting from the [record card](record-card.md). Keep the information in the existing task note or
native task state: this is a checkable surface, not another workflow or tracker.

The checker reads form, files, digests and order. It cannot tell whether something was read, understood, applied or
really said. What it leaves to you is marked **Yours**.

## The commands

```sh
v=~/.agents/skills/team-lead/scripts/validate_contracts.py
python3 $v workflow <state.md> --gate entry|review|accept
python3 $v brief <brief.md> --matt
python3 $v receipt <brief.md> --matt [--brief-digest sha256:<digest>]
python3 $v read <SKILL.md>            # prints one complete body and its digest
python3 $v stamp <record> "<step> | passed | <evidence>"
python3 $v design-digest <plan>
python3 $v brief-digest <brief.md>
python3 $v loads-proof <brief.md> --log <session.jsonl>
```

`--matt` holds the file to `Methodology: matt` and refuses another; a file under another methodology keeps that one's
lifecycle. A caller that does not run the check can bypass it: nothing intercepts tools. When a harness keeps its own
record (a Pi journal, a native task tool), use that record or its export and make no second file; if it cannot be
checked, say that file validation was not run.

## Sections and keys

- One `## Workflow` section, in the active note or above the brief's return, of `Key: value` lines (a leading `- ` is
  accepted). It ends at the next `## ` heading, so a Workflow line under a later heading is refused.
- Keys: `Methodology`, `Executor`, `Route`, `Phase`, `Next gate`, `Start`, `DDD`, `UX`, `State`, repeated `Procedure`,
  `Loaded` and `Check`, and optional `Snapshot`, `Scheduler`, `Integration owner`, `Implement`, `Grilling`,
  `Route decision`, `Cut` and `Retro`. An unknown key is refused as a typo; prose goes outside the section.
- `## Phase checklist` items are exactly `- [ ] <item>` or `- [x] <item>`. `## Done means` holds one unique
  `- <claim>: <check>` per outcome. Any other list marker in either section is refused; prose is legal.
- `Phase` begins with the route's phase word, such as `implement slice 2`; the refusal lists the legal words. It
  describes current work and gives no permission to advance.
- `Executor` matches the brief's `owner`.
- `Start` is a full commit SHA or `sha256:<digest>`; research and plan work with no code can say `none: <reason>`. HEAD
  and main pin nothing. **Yours:** compare it with the code you actually start from. A person's
  uncommitted edits stay out of the task's commits: `flow start` prints the way.
- `DDD` and `UX` each say `applies: <trigger>` or `n/a: <reason>`. When one applies, its body is listed and loaded:
  `ddd` with `ddd-scope` (context, research), `ddd-ground` (planning) or `ddd-verify` (review, verification, report), or
  the UX acceptance reference. Research and planning define the checks; they authorize no build.
- **Yours:** keep the active state apart from old summaries, so that nothing superseded governs a return, and keep
  optional opportunities out of the required checklist.

## Grilling

| Line | When |
|---|---|
| `Grilling: interview: <unsettled decisions>` | while planning; refused from `implement`, and on a plan from `review` |
| `Grilling: accepted: sha256:<digest> \| <plan or ticket>` | before implementation, and on a plan from `review` |
| `Grilling: n/a: stated: <the request's words> \| <where>` | a small build whose request states the behaviour; needs `Route decision: multi-session: no`; a source file must hold the words and cannot be the record |

A debug record owes no line. A plan record owes one from `resolve` on. A worker brief copies the parent's `Grilling:`
line with its path made absolute instead of repeating the interview.

The accepted artifact holds one `## Accepted scope` that describes the work in its own words, with
`Accepted: <the human's approval or ticket id> | <source>`, and one nonempty `## Design decisions`. The human's quote
covers scope only: an `Accepted:` line among the design decisions is refused. Those rest on one of two lines:

- `Griller: sha256:<digest> | <griller task file>`, at least one that holds on every point: the file still has that digest; its latest
  return passes `receipt --matt` with no claim failed or untested; its `owner` is neither this record's Executor nor the
  parent `State:`'s (a parent with no readable `Executor:` is refused); it lists `grilling/SKILL.md` as a `Procedure` and
  records the read; its latest return says, outside fences and comments, `Frontier: empty` once, `Plan path: <this plan>`
  and `Design digest: sha256:<digest>`.
- `Human-grilled: <skill> <id> | <source> | sha256:<design digest>`, exactly one, for a design the human settled in
  `grill-with-docs`, `grill-me`, `triage` or `wayfinder`. The source is a web address or a file other than the plan.
  **Yours:** it counts only for what the human answered, not for a brief or map the agent wrote alone.

`design-digest` covers every `## Design decisions*` section, heading and lines, without the `Griller:` lines, line-ending
differences and trailing whitespace. Editing the design after the grilling therefore needs a new return; editing the
scope does not. A comment or fence left open inside the section, or in the griller's latest return, is refused, because
the gate cannot tell what is visible.

**Yours:** verify that the approval, the decisions and the fit with the task are real; your reviewer reads the griller's
rounds and a `Human-grilled:` source. Bring an old record up to today's rules with a real griller or the human's recorded
grant, never with invented rounds. A closed receipt is never rewritten or re-gated.

## Route decision

```text
Route decision: multi-session: yes; spec: <path>; tickets: <path> at:<UTC>
Route decision: multi-session: no; reason: <why this work needs no spec and tickets> at:<UTC>
```

Record the branch before acting on it, stamped no later than the first `start implement` Check. A build past the fork
without it is refused, and so is a worker's line that differs from its parent's. `yes` names both outputs before they
exist; pin each when it is made as `sha256:<digest> | <path>`. One digest covers one file, so with the local tracker write
an index that lists each ticket file and its sha256. `no` needs a reason in words.

| Next action | Ready first |
|---|---|
| `to-spec` selected | grilling accepted |
| `to-tickets` selected | grilling accepted, spec pinned |
| build `implement` onward, or a review or accept gate | spec and tickets pinned |

A pinned file must be readable, nonempty and unchanged. Give each producer its own phase. On a plan record a producer
runs at `resolve` or later.

## Procedures and reads

List only the current phase's bodies, one `Procedure` per path (`Procedures`, comma separated, is accepted), each with
`Loaded: <path> | <executor>: sha256:<body digest> [bytes:<n>] <read pointer> at:<UTC>`.

- Required bodies: `implement` and `tdd` for a behavioural build; `code-review` for a review and for a build's or fix's
  acceptance; `diagnosing-bugs` in debug, with `tdd` for the fix; `retro` and `writing-for-agents` for the retrospective
  and acceptance. The lead's own record also lists `engineering-workflow` and `ask-matt`; a worker's brief leaves those
  two out when its `State:` names a record that lists and loaded both.
- A path resolves to the body in `~/.agents/skills`; a link to it is accepted, a copy is not.
- The digest is that of the body you read. A changed body is refused until it is read again: read it first, because a
  freshly computed hash does not make an old or partial read complete. A pointer that begins `partial`, `truncated`,
  `excerpt`, `snippet`, `metadata-only`, `description-only` or `frontmatter-only`, or says `coverage: partial`, fails.
- **Yours:** the pointer names the tool event or log of a complete read. Keep one body per call, and finish a truncated
  read before the work.
- A worker puts its `Loaded` lines in its own return's Evidence. **Yours, as a lead:** name your record as `State:` in
  every brief.
- The executor loads its own procedure; a lead does not read every worker's references.
- To reload a body (after a compaction or a changed hash), add a new `Loaded:` line beside the original; the original
  stays. After a compaction a worker reloads what its brief lists, a lead or solo agent what the entry says, and Ask Matt
  while a routing decision is ahead.

**The order of reads.** `Check: start <step> | passed | <evidence> at:<UTC>` opens a step, a new one as each step begins.
`<step>` is a name from the workflow map's Required steps, or the route's phase word where the route has no such step; an
unknown name such as `start entry` is refused. A held body is on time when at least one `Loaded:` line for it is stamped
no later than the earliest start Check of its step. A later reload never makes an earlier on-time read late; a body whose
only read is late stays refused. Held bodies are those with a `Procedure:` line, the two routers, and the bodies a step
names; any other read was reached mid-step and is never late.

| Body | Held to the start of |
|---|---|
| grilling, grill-with-docs and domain-modeling | `grilling` (grill-me also `resolve`) |
| to-spec; to-tickets | the step of that name |
| implement and tdd, ddd-scope, ddd-ground | `implement` (`tdd` on debug: `fix`) |
| team-lead | the same step as tdd; a route with no such step leaves the `team-lead` read unverified |
| code-review; retro and writing-for-agents | `review`; `retro` |
| ask-matt, engineering-workflow | the earliest start Check of any step |

A line without a stamp is not refused; a `note:` counts it as unverified. The writer of the record writes its times, so
this is order evidence, not authentication.

## Exemptions from implement and tdd

`Implement: n/a: docs-only: <reason>`, or for a lead whose workers write the code
`Implement: n/a: coordination: <what workers own> at:<UTC>`, with `team-lead` loaded. Stamp it before the first
`start implement` Check. It lifts implement and tdd only, not review, DDD, UX or acceptance. A build with a passed
`start implement` Check is held to those bodies whatever its `Phase` says. Before an implement dispatch, `brief --matt`
reads the lead's `State:` and wants this line or the lead's own reads. **Yours:** compare the actual diff and assignments
with the reason. The worker that writes the code still loads its own procedures.

## Steps and cuts

The one list of a route's steps is the Required steps table at the end of [workflow-map.md](workflow-map.md). A step is
done when a checked item's label, or its words before the first colon, are its name: `- [x] To-spec: ...` counts,
`- [x] To-spec skipped` does not. A step is due when a later one is done, at the `review` gate (every step before review)
and at the `accept` gate (every step). A brief that keeps its own checklist copies its route's names in order.

```text
Cut: <steps> | <the human's own words> | <where they said it>
```

Only the human cuts. The line needs a step of the record's own route, the quote and a source; a source that is a path must
exist, hold the quote and be at most 2 MiB (cite a smaller file). A relative source resolves from the file that holds the
line. A cut lifts what stands behind its step: the Grilling line, the implement and tdd bodies, the code-review body, the
retrospective, or the pinned spec or tickets. A parent's cut covers the worker; one inside the worker's return counts for
nothing. **Yours:** your reviewer reads the source, since the check cannot prove who said it. Ask Matt's branch is not a
cut; it shows on the `Path:` line.

Ticket-level reviews sit inside Implement. A review of one ticket's diff, its re-reviews and their acceptances are part of
building that ticket, so the Checks that open them say `Check: start implement`. The two-thirds review says the same.
`Check: start review` opens the Review step, which begins with the whole-branch review of the integrated work. A ticket
review logged that way makes your later code-review read late.

## The workflow map

Every Matt check reads [workflow-map.md](workflow-map.md) and holds when Ask Matt's installed body differs from the hash
the map was reviewed against, when the map is missing or malformed, or when a shipped skill has no row. That check covers
structure, coverage, category and body freshness; whether a row's prose is right stays a reviewer's call. A user repairs
it with `mifal doctor`. Mifal's maintainer clears a changed body: review the map against it, then update its
`Ask Matt body:` line with the digest that `read` prints.

## Briefs and returns

- A worker runs its brief check before the work, so that a missing field can be challenged. `receipt --matt` takes the
  whole brief with its returns and judges the latest one.
- **Pin a brief you dispatch by hand** (flow does it for its own). `brief-digest` prints the digest of the text above its
  first `## Return` line, with every `- [x]` or `- [X]` read as `- [ ]`; line endings, trailing whitespace and closing
  blank lines do not count. Stamp it in the dispatch's line,
  `Check: start implement | passed | brief --matt exit 0 brief=sha256:<digest> at:<UTC>`, and accept with
  `receipt <brief> --matt --brief-digest sha256:<digest>`: a mismatch means the worker changed what it was asked. When you
  amend the brief yourself, run `brief-digest` again and stamp the new digest in a new Check line before the return is
  checked. The flag is opt-in; without it `receipt` behaves as before.
- **A Claude Code worker's reads** can be held to its session log with `loads-proof`, before acceptance. The log must have
  received the brief, and each body must be loaded completely there after the last compaction and before the start Check.
  Find the log yourself, from the pane, session id or agent id. A sub-agent has a log of its own,
  `subagents/agent-<id>.jsonl` in the folder named after the session that launched it: pass that one, because the
  session's own log leaves sub-agents out. There a message that gives an idle sub-agent its next task counts as a prompt,
  one that reaches it while it works does not, and it must have opened the brief itself before that Check. A worker that
  writes files could write a log too, so this raises the cost of a false claim; other harnesses have no such check yet.
- A passing receipt is a worker's return. It does not pass the parent's `accept`; the final phase and the comparison with
  the requirements stay the lead's.

## Snapshot

Before a review, `Snapshot: <absolute path of the JSON>` from
`~/.agents/mifal/tools/review-snapshot.py --repo <repo> --base <fixed point>`, with `--path` for every owned file,
untracked ones included. The review and accept checks run its `--check`; changed content holds the gate, so pin again after
a commit. A committed comparison can be recorded the same way and still records its scope and evidence.

Outside Git, `Snapshot: sha256:<digest> | <the reviewed artifact>`. On build and debug an artifact named `.diff` or
`.patch`, and a snapshot whose `reviewable` is `false`, are refused. **Yours:** the digest of a manifest or a frozen copy
is not the identity of changing code; check every artifact a manifest names on its own.

## Retro

After verification: `Retro: sha256:<digest> | <file>` and `Check: retro | passed | <evidence>`. The file holds nonempty
`## Sources` and `## Findings` (text may follow the heading); zero findings are valid when explained. It is owed at
acceptance, not before starting retro. Debug work that delivered a diagnosis only may record
`Retro: n/a: diagnosis-only: <why no fix was made>`; a build may not. **Yours:** compare that reason with the actual
changes. A retro's proposals authorize no edits, and an edit it leads to goes through review again.

## Acceptance

`--gate accept` runs once, on the whole task. Every claim under `## Done means`, a parent's included, has a passed
`Check: <claim> | passed | <evidence at the final identity>`; every checklist item is ticked except a final, bare
`- [ ] Report`, whose content goes in `Next gate`.

**Yours:** put the original outcomes there before execution, and compare them with the request, the accepted plan and the
open findings, because the checker cannot see an outcome nobody wrote down. Record blockers honestly: a scope change needs
the human's or the project's authority, a blocked requirement never becomes an optional limitation, and a limitation goes
under limits, not into a pass. Passed evidence stands only while its inputs hold. A failed gate holds completion; a
partial report is allowed and names the work that remains.
