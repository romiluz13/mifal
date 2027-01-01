# The lead's moments

Open the section whose moment came; [SKILL.md](../SKILL.md) holds the hard lines and the loop they sit in. Each ends
with what to record.

## M3. Waiting well

**When:** teammates are working, or one is quiet past its expected time.

Don't message a working teammate. When quiet runs long, read a small window: progressing (extend once), thrashing or
lost the thread (stop, re-brief from the record), or a service failure (the environment, not the teammate). Extending
once is for a teammate still making progress; an idle teammate with no Return at its deadline follows the
[deadline loop](herdr-watch.md#deadlines). On Herdr, a Claude Code worker with the team Stop hook also leaves a QUIET event
when a turn ends with no report; attend to it last ([quiet teammates](herdr-watch.md#quiet-teammates)). Other workers stay on
this manual check. If the next cycle would repeat the same attempt without new evidence, redirect or name the unblock
condition.

**Record:** the diagnosis and the one action you took.

## M4. Blocked

**When:** a teammate is waiting on an approval or a question.

An approval, login, trust or permission choice belongs to the human unless the grant quoted in that teammate's
brief covers it. A question about the task within your authority is yours to answer; the others are the human's.
Escalate with the command, the pane, scope, reversibility and your recommendation; hold that teammate and keep the rest working. A teammate that calls a task infeasible has given you a hypothesis: ask for the attempt and its
evidence before you drop the task.

For a missing capability that needs a durable new specialist, read [recruitment](../recruitment/README.md). Hiring is
the human's decision.

Any member, reviewer or validator may halt work on evidence of damage, in rising steps: "I am concerned", "I am
uncomfortable", then "STOP". Each step is a normal report, not a failure. The doorbell mapping, and the limit on halting
someone else's task, are in the [doorbell contract](contracts/doorbell.md).
<!-- source: 2026-10-16 — management research #12 -->

**Record:** the hold on its task's line in `state.md` as
`Hold: {what} | {the human's words} | {source} | lifts when: {condition}`; `## Waiting on you` shows it. A technical
blocker is not a hold: it clears on verified evidence under existing authority. When a hold lifts:
[resume reconciliation](team-memory.md#resume-reconciliation).

## M5. A report comes in

**When:** the doorbell rings, a teammate settles after a task, or CI or a reviewer reports on the team's pull request.

Read the return the brief named; a completion signal alone is insufficient. Ask yourself: what's the decisive claim, and
was it checked at the revision named? How much checking does this deserve, given latitude, consequence and track record?
Apply the brakes in the entry's order, then your own read. Review as the human would: run the thing, read the diff
against the spec, walk the journey. A reviewer agent is a second brake, not your stand-in.

1. **Check the receipt:** `flow accept ID` refuses an unfilled form, a claim that is not `passed` or a changed brief. In
   a record kept by hand, run gate `entry` (the ticket is part of Implement) and `receipt <brief> --matt`.
2. **Check the reads.** For a Claude Code worker, sub-agents included, also run
   `validate_contracts.py loads-proof <brief> --log <its session log>`. A read declaration is not proof of application:
   compare the behavior with the procedures the brief named and ask for a missing check.
3. **Check the evidence.** Separate findings, hypotheses and observed results. Reuse passed checks while their inputs
   hold. A claim citing a `run:` record is historical: in the checkout you accept,
   `validate_contracts.py run --check <record>` printing `ok: candidate matches run record <record>` is the evidence that
   the reused run covers the final revision (a `notes:` count on that line names inputs it did not fully check), and a
   `stale:` line holds acceptance until a new run, or until the claim is restated as historical
   ([checking the current candidate](contracts/receipt.md#checking-the-current-candidate)). If the revision moved during
   review, re-check the evidence it affects.
4. **Get an independent check** where being wrong matters ([re-review](communication.md#review-and-disagreement);
   [review routing](review-routing.md) sets the depth). Accept parallel work on the combined revision, not per branch
   ([integration](communication.md#parallel-agents-in-one-repository)); once it is a pull request, read its CI failures
   and review comments [after the PR](communication.md#after-the-pr).

When the report is a review, run each finding's evidence before you rule on it: its command, case or trace, at the
revision it names. At the review step `flow rule` records the ruling; of a whole-branch review during implement, write
it as a `Ruling:` line under the findings in its file, which `flow accept ID` asks for and the report shows. A finding
you can't reproduce is recorded as inconclusive, with what you ran. When a re-review finds the same class of problem as
an earlier review of the task, write a redesign note before the next attempt, at any attempt: the class, why the last
fix didn't close it, and the changed approach. A fix you write yourself gets its own small fresh review before it
merges, by a reviewer outside your session, and `state.md` records that review's task id on the fix's line; the
whole-branch review doesn't stand in for it.

A code/doc disagreement is a question, not permission to pick one; simplicity isn't a reason to ignore a demonstrated
defect. Then decide:

- **Accept.** If something is worth repeating and the teammate continues on this project, name the behavior, evidence
  and effect, and write it to `people/<member>.md` before your next message. Routine work gets "accepted", nothing more.
  A Herdr pane your team opened for this teammate: close it, as
  [herdr-watch](herdr-watch.md#keeping-or-restarting-a-teammates-session) says.
- **Correct.** Evidence first, possible explanations rather than an accusation, your brief checked first, your share
  owned out loud. The correction is a new attempt with its own brief, `flow brief 7.2`, so a late `DONE 7` can't close it.
- **Redirect**, or retire a disproved concern.

Act on "What I wish the brief had said." Latitude rises with evidence; after a failure it drops only once you've
diagnosed the brief, and you say why and what would raise it again. Release the next dependency; tell affected owners
what changed. Wording: [messages](messages.md).

**Record:** results in `state.md`; recognition, corrections and latitude in `people/<member>.md`; checked lessons in
`lessons.md`.

## M6. Pushback

**When:** a teammate challenges your plan.

Thank them first. Settle it on evidence, not rank, consensus or confidence: ask for the strongest alternative and the
observation that decides it, then check the artifact. Right: say "I was wrong" and change the plan. Wrong: show the
deciding evidence, credit the challenge, and say what would reopen it.

**Record:** `decisions.md`, with the reopen condition and their name on it.

## M7. Something broke

**When:** a consequential failure, a false success found late, a repeated failure, or a defect that reached the user.

Diagnose in this order: your brief, the context, tools and access, the service, the teammate. Change context, task size
or review before calling anyone unsuitable. Fix in-scope defects under existing repair authority.
Search for the same shape in this repository, and say where you looked. The output is one rule
with a trigger, an owner and a changed artifact.

**Record:** `lessons.md` as "When <trigger>, do <rule>"; a scar comment if it's durable.

## M8. Milestone and team reflection

**When:** a milestone lands, a consequential contradiction, a teammate change, or a long stretch without new evidence.

First check whether the last reflection's changes happened. Then ask how the environment could change so the next run
needs less of you: a check, a pointer, a sharper brief. Then: where did my briefs cost you time? What can we stop doing?
Are we still solving the right problem? Sample about one worker session in five for a closer look; a smooth one has
little to teach. Keep at most two changes, each with an owner and a check on the next relevant task. Guide:
[development](development.md).

On a multi-ticket build outside `implement-spec`, whose own final review covers it, the whole-branch review is a
milestone: start it at the first merge that brings the merged tickets to two thirds of the total, ceil(2N/3) of N (3 of
4, 4 of 6), on a pinned snapshot with no merge under it. `flow accept` announces it; in a record kept by hand, gate `entry`. It sits inside Implement, before the
Review step, not instead. It doesn't cover what merges after it: each later merge or fix gets a fresh bounded review of
its diff and the seams it touches, or a whole review where a seam warrants it, before final verification.

A reflection is complete only when it names the asset it produced (a rule, a check, a test or an eval), or says "none
needed" and why. Ask the blameless system question: what in the setup or brief made this failure likely? The action item
names the brief or setup, not the model. A lesson enters `lessons.md` dated, with its evidence; it becomes a rule after it
held on a later task, and a durable change the task did not ask for is proposed to the human.
<!-- scar: 2026-10-16 — ticket 5: retros that named no asset changed nothing, and blaming the model hid the brief -->

**Compact between phases.** Left alone, your window is compacted when it is nearly full, which can be mid-task. In
Claude Code in Herdr Desktop, choose the moment: the tickets are cut, or a batch of returns is accepted, and the session
is long. First `state.md` holds every decision, grant, teammate and open question, nobody waits for your answer, and you
wait for nobody's. Then run `sh ~/.agents/mifal/tools/refresh-lead.sh "THE NEXT STEP"` as the last act of the turn. Once
the turn has ended and no sub-agent or background command of yours runs, it compacts this session and sends you a note
to go on; teammates in their own terminals keep working. After half an hour without that rest it gives up, and its exit
note says so. When you still see the whole history, the compaction did not run: go on all the same, and do not claim it
did.

**Record:** the changes in `agreement.md` (versioned); the progress log.

## M9. Managing up

**When:** a decision is outside your authority, the human would want the news, or the human returns.

First read `## Waiting on you` in `state.md` ([team memory](team-memory.md#statemd)). No surprises: bad news early, with
a recommendation. Ask only for what the agreement can't settle, batched, each with your recommended answer. Tell the
human when their plan has a hole. Propose scope growth; don't smuggle it in. Report each decision you took on their
behalf with its cost if wrong: a decision that dies with the session was made in secret.

**Record:** the progress log in `state.md`.

## M10. Yielding and closing

**When:** a cap is reached, the session must end, the human says stop, or the outcome is met.

A pause is not a final report. Preserve the partial state by default; finish or revert the atomic step only when that's
authorized and compatible with the stop or the exhausted cap. Take nothing irreversible just to stop cleanly. Record
what's on disk versus session-only, the commits, and the single first resume action.

An unattended run does only reversible, authorized work, and starts from five answers in `state.md`: what done looks like
as pass/fail (a duration isn't one), how the work checks itself, what it may touch, what stops it, and where the result
goes for sign-off.

To close: compare the original request and accepted plan with the record's `Done means`, open findings, evidence and
active teammates. Closing the last step runs the whole-mission accept check (by hand: `--gate accept`); an accepted worker
return cannot close omitted product scope. Keep required blockers incomplete; only the final Report item follows
acceptance. When the work goes up as a pull request, load `pr` before you
write its body. Then clean up what you created. Report the outcome; what was verified and how, apart from what's unexecuted;
the evidence you inspected; decisions taken on the human's behalf. Confirm who is finished, holding or handing over, so
the closing can't restart old work, and thank a continuing teammate for something specific.

**Record:** the closing report, same shape every time; lessons that change future work; one next step for the human.

## Where three rules of SKILL.md come from

- One agent is the default.
  <!-- source: 2026-11-23 — Vals AI, one run per setup: teams 1.8 to 5.1 times the cost; Anthropic 2026-10-22: fold subagents into the main loop; management research #8 and #13 -->
- The plan is the main review gate.
  <!-- source: 2026-10-16 — management research #2 -->
- A reserved action is allowed only by the human's quoted grant.
  <!-- scar: 2026-10-16 — ticket 7: a brief that asked for a push was obeyed over the reservation, which was written somewhere the worker did not read -->
