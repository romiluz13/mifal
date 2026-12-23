# Spec: Mifal 0.6.0, a sound base on Linux and macOS

## Problem Statement
Mifal refuses to install on Linux although it runs there. Two installer defects can silently lose a user's own edits, nine smaller defects remain (issue 15), Matt's skills are behind upstream, and staying current is manual work.

## Solution
One installer that works on Linux and macOS, never loses an edit, ships Matt's current skills, and learns of upstream changes by itself.

## User Stories
1. As a Linux user, I want the ordinary installer to work, so that I need no workaround.
2. As a Linux user, I want messages and advice that fit my system, so that I am not told to use Xcode or Homebrew.
3. As a user of another system, I want a clear refusal, so that nothing half-installs.
4. As a user with an old git, I want to be told the minimum version, so that failures are not mysterious.
5. As a user editing my rules file during an install, I want my edit kept, so that Mifal never costs me work.
6. As a user whose install crashed, I want recovery to keep files I edited, so that rollback is safe.
7. As a Claude-only user, I want no refusal over a Codex limit, so that my long rules file is accepted.
8. As a Codex user with a blank override file, I want Mifal wired, so that a blank file does not disable it.
9. As an updater, I want every shipped file present whatever my local git attributes are.
10. As an agent user, I want Matt's current skills word for word, so that I run his real workflow.
11. As an agent, I want the workflow entry to name Matt's real on-ramps and context rules, so that I miss none.
12. As a user, I want only skills that belong to the workflow, each with one job and no conflicting instruction, so that every piece works in harmony.
13. As a user, I want setup-pre-commit gone, since Matt removed it for committing unrelated work.
14. As the maintainer, I want a weekly pull request with upstream changes, tested, so that updating is a review and not a chore.
15. As the maintainer, I want new, renamed and removed upstream skills reported, including in-progress ones, and decided skips kept quiet.
16. As the maintainer, I want CI on Linux and macOS, so that neither breaks unseen.
17. As a recruiting lead, I want the recruiter to record only skills that exist and claims that are true.

## Implementation Decisions
- The installer accepts Linux and macOS and refuses the rest. Updates keep working from 0.5.x.
- A write whose target changed since planning stops and keeps the user's bytes; rollback removes only bytes Mifal wrote.
- Upstream sync goes through the existing maintenance tool and provenance record. Decided skips live in that record with a reason.
- The weekly job opens a pull request; it never merges or tags.
- No new runtime dependency.

## Testing Decisions
- Test through the highest existing seam: the installer and doctor commands in a disposable home. Journal races use the existing journal tests.
- Every behaviour fix starts with a failing test. Tests cover outcomes, not internals.
- Release evidence is the full suite with rehearsal on Linux and macOS, under Python 3.9 and current.

## Out of Scope
The step tracker, the lean lead rewrite, the Herdr loop, automatic merge, the README redesign, cloud orchestration, and a hand re-adaptation of impeccable.

## Further Notes
Evidence: research/m1.md and research/m2.md.
