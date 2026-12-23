# Mifal 0.6.0

Record root: .. Integration branch: agent/lead-0.6.0. Integration owner and scheduler: lead. Three Sonnet writers at most, since memory freed up on 2026-12-22 02:00, one worktree each; the human asked for Sonnet teammates and approved the plan. Reserved: merge, tag, release.

Note 2026-12-22T00:16:13Z: scope change by the person (no in-progress skills, harmony audit). design.md, spec and tickets were edited and re-pinned at this time; the Route decision keeps the time of the original decision, 2026-12-21T22:46Z.

Note 2026-12-22T00:45:12Z: ticket 09 added from the accepted 08 audit; tickets re-pinned. Lead decisions for the person to confirm at release: ddd narrowed inside Mifal; receiving-code-review folded into the team lead text and dropped. Cost if wrong: revert ticket 09.

Review 10 rulings (lead reran each): F1 important, reproduced on v0.5.3 and 908970d (shared Codex/Pi rules file: 0.5.3 exit 0, 0.6.0 exit 1): fix, 02.4. F2 minor: fix if small, else record. F3 minor: accepted; warn from `mifal update`, which already runs git, not from doctor, whose process allow-list stays closed (ticket 01).
Review 11 rulings (lead reran 1-3, read 4-5 in the text): all five accepted. 11.1 and 11.2 go to 02.4 (lib/mifal and its tests); 11.3, 11.4 and 11.5 go to 09.3 (adapter message, entry and implementer text). Each fix then gets a fresh bounded review. 09.3 merged; 02.4 merged; now a fresh bounded review of 908970d..HEAD (task 12).
Review 12 rulings: 12.1 blocker, accepted, reproduced by the lead; older than this release but it breaks story 5, so it is fixed before release: 02.5. 12.5 accepted into 02.5. 12.2 and 12.3 are older, lose no data: listed for the next release. 12.4 rejected: `mifal update` carries the warning by decision (doctor's process list stays closed).
Redesign note (the third finding of the class "a journal step or its undo leaves a file missing or stuck"): earlier fixes guarded single steps. The new approach is two invariants over all undo code: a user's path is never absent while it is being restored, and .txn is never deleted while it holds something not yet restored. They are tested by killing a rollback at every file operation, on one and on two filesystems.
Review 13 rulings (undo code, b6ee4c4..50173fa, no user file lost): 13.1 important, accepted, rerun by the lead: 15 of 15 tests pass with the invariant broken. 13.3, 13.4, 13.5 accepted into 02.6. 13.2 preview only, loses nothing: listed for the next release. Second finding of the class "a test that does not hold its rule" (after 11.2): from here a test of an invariant asserts the invariant itself at each stop, not only that the text survives somewhere, and names the mutant it catches.
Ticket 02.6 accepted at f5da9c2 and merged: the lead reran test_rollback (21 of 21) and two mutants, absent (4 fail, for that reason) and half-written (5 fail). Its diff still needs a fresh reader before the pull request: reviewed together with task 16.
Every-word read at 50173fa (tasks 14 and 15, asked for by the person on 2026-12-22): 17 conflicts and 7 gaps, 14 conflicts and 8 gaps, plus 4 of the lead's own; both readers' logs show every shipped .md delivered to them. Rulings in returns/harmony-rulings.md; carried out in task 16; then a third fresh reader reads every word of the result.

## Done means
- Linux installs, updates and uninstalls: tests/run.sh and maint/rehearse-upgrade.sh exit 0 on this machine
- No edit is lost: new tests for R4 and R5, red before and green after
- Matt's skills are at upstream HEAD: maint/upstream.py status shows none of his behind
- macOS still works: CI green on macos-latest and ubuntu-latest for the release commit

## Phase checklist
- [x] Scope: approved-plan.md
- [x] Grilling: design.md, interview.md
- [x] To-spec: spec-0.6.0.md
- [x] To-tickets: tickets-0.6.0.md
- [x] Implement: tickets 01-09 accepted, merged at 908970d
- [x] Review: whole branch, returns 10 to 13 and 17 to 21, 23
- [x] Retro: retro-0.6.0.md
- [x] Report

## Workflow
Methodology: matt
Executor: lead
Route: build
Phase: review
Next gate: macOS and Linux checks green at the release commit, then accept
Start: f979974db48c3f9a527f460cc6c1ff3810d5680a
DDD: n/a: existing code and its tests are the authority; no new technology
UX: n/a: command line wording only
Grilling: accepted: sha256:@file:design.md@ | design.md
Route decision: multi-session: yes; spec: sha256:@file:spec-0.6.0.md@ | spec-0.6.0.md; tickets: sha256:@file:tickets-0.6.0.md@ | tickets-0.6.0.md at:2026-12-21T22:46:00Z
Implement: n/a: coordination: Sonnet workers own the code; the lead owns integration at:2026-12-21T22:46:15Z
Procedure: ~/.agents/skills/engineering-workflow/SKILL.md
Loaded: ~/.agents/skills/engineering-workflow/SKILL.md | lead: sha256:@skill:engineering-workflow@ read in session at:2026-12-21T22:46:15Z
Procedure: ~/.agents/skills/ask-matt/SKILL.md
Loaded: ~/.agents/skills/ask-matt/SKILL.md | lead: sha256:@skill:ask-matt@ read in session at:2026-12-21T22:46:15Z
Procedure: ~/.agents/skills/team-lead/SKILL.md
Loaded: ~/.agents/skills/team-lead/SKILL.md | lead: sha256:@skill:team-lead@ read in session at:2026-12-21T22:46:15Z
Procedure: ~/.agents/skills/implement-spec/SKILL.md
Loaded: ~/.agents/skills/implement-spec/SKILL.md | lead: sha256:@skill:implement-spec@ read in session at:2026-12-21T22:46:15Z
Procedure: ~/.agents/skills/code-review/SKILL.md
Loaded: ~/.agents/skills/code-review/SKILL.md | lead: sha256:@skill:code-review@ read through the Skill tool at:2026-12-22T05:12:04Z
Procedure: ~/.agents/skills/retro/SKILL.md
Loaded: ~/.agents/skills/retro/SKILL.md | lead: sha256:@skill:retro@ read through the Skill tool at:2026-12-22T16:12:18Z
Procedure: ~/.agents/skills/writing-for-agents/SKILL.md
Loaded: ~/.agents/skills/writing-for-agents/SKILL.md | lead: sha256:@skill:writing-for-agents@ read through the Skill tool at:2026-12-22T16:12:22Z
Retro: sha256:@file:retro-0.6.0.md@ | retro-0.6.0.md
Snapshot: snapshot.json
Check: start implement | passed | entry gate exit 0; briefs 01 and 04 exit 0 at:2026-12-21T22:46:44Z
Check: start implement | passed | ticket 05: entry gate and brief 05 exit 0 at:2026-12-21T23:00:44Z
Check: start implement | passed | ticket 06: entry gate and brief 06 exit 0 at:2026-12-21T23:58:57Z
Check: start implement | passed | ticket 08 audit: entry gate and brief 08 exit 0 at:2026-12-22T00:41:19Z
Check: start implement | passed | ticket 09: entry gate and brief 09 exit 0 at:2026-12-22T00:45:13Z
Check: start implement | passed | ticket 02: entry gate and brief 02 exit 0 at:2026-12-22T01:17:02Z
Check: start implement | passed | ticket 03: entry gate and brief 03 exit 0 at:2026-12-22T03:33:02Z
Check: start implement | passed | ticket 07: entry gate and brief 07 exit 0 at:2026-12-22T04:21:49Z
Check: start review | passed | review gate and briefs 10, 11 exit 0; snapshot-review.json at 908970d at:2026-12-22T05:12:17Z
Check: start review | passed | review gate and brief 12 exit 0; bounded review of 908970d..b6ee4c4 at:2026-12-22T06:18:15Z
Check: start review | passed | review gate and brief 13 exit 0; bounded review of b6ee4c4..50173fa at:2026-12-22T07:17:29Z
Check: start review | passed | briefs 14 and 15 exit 0; every-word harmony read at 50173fa at:2026-12-22T07:37:46Z
Check: start implement | passed | brief 02.6 and entry gate exit 0, brief=sha256:caab727cfda0f32faadeaf1d99c2cee21c997baa7008a9ee19603e8698574d11 at:2026-12-22T07:40:26Z
Check: start implement | passed | brief 16 and entry gate exit 0, brief=sha256:f598e083861220119657cb2b759b641181297b17bf9202236742ec6bb9b69d56 at:2026-12-22T07:45:28Z
- 2026-12-22: the person approved shipping 0.6.0 (interview.md). Draft release PR opened at 3609e01 for the first macOS run; briefs 17-21 written, dispatched only after task 16 is merged and frozen.
- 2026-12-22: CI fix by the lead (Linux image pinned to ubuntu-24.04, setup-python has no 3.9 on 26.04); its fresh review is task 20.
- 2026-12-22: CI on real 3.9 failed 5 tests; lead fixed two test helpers (test_rollback KILLED, audited_doctor); 3.9 and 3.15 now both sweep 22-59 operations. Fresh review: task 20.
Check: start review | passed | review gate and briefs 17 to 21 exit 0; ticket 09 accepted (receipt 16 exit 0, diff read by lead); frozen at 7755f07, snapshot-review4.json at:2026-12-22T15:41:53Z
- task 17 | owner opus-17 | latitude look | return .team/returns/17.md | sent 2026-12-22T15:41:53Z, deadline +120 min
- task 18 | owner sonnet-18 | latitude look | return .team/returns/18.md | sent 2026-12-22T15:41:53Z, deadline +120 min
- task 19 | owner sonnet-19 | latitude look | return .team/returns/19.md | sent 2026-12-22T15:41:53Z, deadline +120 min
- task 20 | owner sonnet-20 | latitude look | return .team/returns/20.md | sent 2026-12-22T15:41:53Z, deadline +120 min
- task 21 | owner sonnet-21 | latitude look | return .team/returns/21.md | sent 2026-12-22T15:41:53Z, deadline +120 min
- 2026-12-22 rulings: 17.1, 17.2, 19.1 upheld, one class, see design-late-reads.md (validator rule). 17.3, 17.4, 17.5, 18.1-18.3, 19.2-19.6 upheld as text fixes; 17 wording item (receipt --matt in role templates) upheld. One fresh implementer takes all, after 20 and 21 return.
- task 22 | owner sonnet-22 | own | return .team/returns/22.md | sent 2026-12-22T15:55:29Z, deadline +90 min
Check: start implement | passed | brief 22 and entry gate exit 0 brief=887731b66091d999 at:2026-12-22T15:55:30Z
- 2026-12-22: tasks 17 to 21 returned, receipts checked, tree unchanged. 20: S1, S3 added to task 22; S2 = 18.2; S4, T1 deferred to the next release. Lead's full gated run at 7755f07 on 3.9, 3.14, 3.15: 1,823 each, exit 0; v0.5.3 rehearsal exit 0.
- 2026-12-22: first macOS CI run: test_platform HerdrAdvice expected the Linux wording on a Mac; test corrected by the lead; fresh review with task 22's.
Check: start review | passed | review gate and brief 23 exit 0; frozen at ec26955, snapshot-review5.json at:2026-12-22T18:18:15Z
- task 23 | owner sonnet-23 | look | return .team/returns/23.md | sent 2026-12-22T18:18:15Z, deadline +90 min. Task 22 merged from its final commit d64f61a, diff read by the lead; its receipt is still due.
- 2026-12-22: lead's full gated run at ec26955: 315 1832 tests  [exited with code 0] 
- Review 23 rulings: 1 upheld, it is the release condition (macOS release job green at ec26955, rehearsal step included). 2 to 5 upheld, deferred to the next release: 2 fails loudly, 3 needs a dropped line and a skipped gate, 4 is wording for the debug route, 5 is two missing tests for clauses that behave correctly. 57630d2 and 576aac3 were in review 20's range; their 3.9 behaviour was run by 23.
Check: retro | passed | retro-0.6.0.md, seven findings; lessons.md extended at:2026-12-22T18:34:05Z
Check: Linux installs, updates and uninstalls | passed | full gated suites and rehearsal from v0.5.3 at ec26955 exit 0; reviews 20 and 21 in disposable HOMEs at:2026-12-22T18:34:05Z
Check: No edit is lost | passed | test_rollback, test_lost_edits, test_preservation at ec26955 on 3.9, 3.14, 3.15; review 20 kill sweeps, 0 lost at:2026-12-22T18:34:05Z
Check: Matt's skills are at upstream HEAD | passed | maint/upstream.py status current; mattpocock/skills HEAD 6634aff3 at 18:33Z at:2026-12-22T18:34:06Z
- Task 22 receipt exit 0, accepted. Its worker read implement, tdd and writing-for-agents after the work and said so; the tests' red runs and review 23's mutants stand in as evidence. Its three open points match review 23 findings 3 and 4 (the next release).
Check: macOS still works | passed | PR 36 at ec26955: mifal, mifal (Linux), release, release (Linux) all green, rehearsal step included (runs 51134127469, 51134127346) at:2026-12-22T19:49:32Z
- 2026-12-22T19:50Z: PR 36 squash-merged as 5761888 (same tree as ec26955), tag v0.6.0 pushed, GitHub release published, Actions PR setting on. Published release checked from GitHub in disposable HOMEs: fresh install, update from 0.5.3, uninstall. Tag run 51153751585 pending.
- 2026-12-22T22:54:41Z: repeat runs on tag v0.6.0 and main read: success success 
