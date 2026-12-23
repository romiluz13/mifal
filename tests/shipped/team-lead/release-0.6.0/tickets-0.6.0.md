# Tickets for 0.6.0
01 Linux is a supported system. Blocked by: none. Stories 1-4, 16.
  Installer accepts Linux; messages fit the system; git minimum checked and reported; the 25 Linux test failures fixed without weakening the doctor's write audit; upgrade rehearsal works for tags older than Linux support; CI runs on Linux too.
02 An install never loses an edit. Blocked by: 01. Stories 5-6. (issue 15: R4, R5)
03 Remaining installer defects. Blocked by: 02. Stories 7-9. (issue 15: R3, R11, R14)
04 Matt's current workflow. Blocked by: none. Stories 10-13.
  Pull the seven changed Matt skills and agent-browser; remove setup-pre-commit everywhere; close adapter gaps 3a-3e of research/m1.md.
05 Remaining skill and recruiter defects. Blocked by: 04. Story 17. (issue 15: R8, R9, R10, R12; R13 leaves with setup-pre-commit)
06 Routine upstream updates. Blocked by: 04. Stories 14-15.
07 Docs and release: Linux wording, tested scope, VERSION, CHANGELOG, skill counts (37 shipped, 27 of Matt's). Blocked by: 01-06, 09.
08 Harmony of the shipped skills. Blocked by: 04, 05. Story 12.
  An audit of every shipped skill for overlap, competing triggers, contradictions, dead references and second records of state; then the fixes, made in Mifal's own layer, never in Matt's files.
09 The harmony fixes. Blocked by: 08. Story 12.
  Fixes for the audit's 15 conflicts and its guard gap, in Mifal's own files. ddd narrowed by its entry text; merging its three stubs waits for the next release. receiving-code-review folded into the team lead's text and dropped.
