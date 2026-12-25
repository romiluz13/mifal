# Retrospective: Mifal 0.6.0 (2026-12-21 to 2026-12-22)

## Sources
- state.md, lessons.md, interview.md; returns 08 and 10 to 21; every "What I wish the brief had said"; the first CI runs of pull request 36 (51092591159, 51092790772, 51092790759).

## Findings, most severe first
1. **Automated checks: the release PR was opened at the end.** MAINTAINING step 1 says open it as a draft at the first commit. The lead did not, so two faults waited a day: ubuntu-latest has no Python 3.9 for setup-python, and on real 3.9 the kill sweep tried 7 operations instead of 56. The rule existed and was not followed. Asset for the next release: `mifal flow` opens the draft at the first merge of a release branch.
2. **Automated checks: a test that cannot fail.** 11.2, 13.1 and the 3.9 sweep are one class: a green test that did not hold its rule. Asset made: the sweeps assert each file at every stop and print the count of stops. Rule on trial: a test of an invariant names the mutant it catches (held in 02.6 and review 20).
3. **Navigation: reading found no blocker that running did.** Three complete readings found 30-odd text conflicts; none found that an honest record is refused when a skill is reached mid-step. Two reviewers who built real records found it within minutes, three times. Asset made: tests that rebuild those records. Rule on trial: a harmony review always has one reviewer who runs the scenarios.
4. **Harmony fixes create conflicts.** Ruling Q on the Herdr reload added the line that 19.1 refuses. Asset made: the validator rule was changed instead of the prose (design-late-reads.md). Lesson: when prose and checker disagree twice, fix the checker's rule.
5. **Tool economy: briefs.** Three briefs lacked the receipt format, one lacked the claim form, and each repeated the same record lines by hand. Asset made for this round: make-briefs-06.py wrote five valid briefs from one template. the next release ships a generator.
6. **Shared scratch space.** One worker replaced another's clone. Asset: `mktemp -d` is in every brief since.
7. **Smaller:** v0.5.3 refuses Linux, so an upgrade test needs a faked `uname` (two workers met this); the rehearsal script already does it, and briefs should point at it.

## Follow-through on the last changes
`mktemp -d` and running all of tests/ after a shipping change both held in tasks 16 to 21. "Grep each brief for receipt.md" is retired: the generator does it.

## Proposed for the human, not done
- Required Linux checks on main. Nothing else outside this repository's task.

## Carried to the next release
Reviews: 12.2, 12.3, 13.2, 17.5 (does a bug fix need a grilled plan), 20 S4 and T1, 23.2 to 23.5. Tools: `mifal flow`, brief generator, draft release PR at the first merge.
