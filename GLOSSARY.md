# Glossary

**Guide**: the one generic set of always-on rules every Mifal session follows. It is installed once and delivered to each Harness.

**Harness**: a coding-agent tool Mifal wires into: Claude Code, Codex, Droid, Pi or OpenCode.

**Home**: one root folder of one Harness that Mifal serves. The Manifest keeps a list of Homes per Harness; `--home NAME=PATH` names one, and for a Harness with named Homes only those are served.

**Marked block**: the bounded text Mifal owns inside a file it shares with the user, such as a Harness's global rules file. Mifal adds, updates and removes only its own block.

**developer_instructions key**: the Guide as one Mifal-marked top-level key in a linked Codex Home's own `config.toml`. Mifal owns only the marked block's bytes and checks their integrity, never that a session loaded it.

**Served through its link**: an agent whose rules file links to a file that holds Mifal's text block (for Claude Code, its import block counts too). Mifal writes nothing into the link.

**Skipped**: an agent Mifal found and did not wire, with its reason and way out.

**Default Home**: the Home an agent uses when nobody names another.

**pending**: a recorded Codex Home whose own `SessionStart` hook may already deliver the Guide. Mifal writes no key, records the reason, warns in doctor and re-checks the Home on every run; it never edits the hook.

**unknown**: a recorded Codex Home whose hook file or `[hooks]` table Mifal cannot read. No key is written and doctor fails the Home with its fix.

**Manifest**: the record of every write an install made, and what each write displaced. Preview, doctor, update and uninstall all read it.

**Pool**: the shared folder of Agent Skills that every Harness reads, directly or through links.

**Personal layer**: a developer's own rules, kept outside Mifal's Marked block in each Harness's regular rules file. Mifal never writes through a linked rules file to reach it; a Codex Home that links to it is served through a marked key in its own `config.toml` (ADR 0005).

**Flow record**: a task's record made by `mifal flow` and marked as such. Each ticked step in it must have evidence that can be checked.

**Hand-kept record**: a task's record without that mark. Its ticks are the writer's word, and the gates say so.

**Offer**: a skill shown at a step under a condition. It is never owed, unlike a step.

**Self-settled**: design decisions a solo agent took while the human was away, each with its source or reason, its cost if wrong and whether it can be reversed.

**Ruling**: the one decision on a review finding: upheld, rejected or later.

**Boundary**: the recorded decision about context between two steps, such as continue or start fresh.

**Agreed check**: the check written beside a claim when the work starts. The report says so when a claim was closed by something else.

**False red**: a failing run that does not show the missing behaviour, such as a test file that does not parse or a runner that ran no tests.

**Running product**: the line of the report that names the passing run of a project's own `verify` skill that closed a claim, says there was none, or says that flow cannot tell. It shows that the run passed, not what the run touched.

**Push lock**: the settings in a worker's environment that make Git refuse to push to the project's remotes. It stops mistakes, not intent.

**Look**: one run of `look.py` on a page: its pictures, film and list of faults, in a new folder. A quick Look serves building; acceptance needs a full one.

**Listed apart**: what a Look noticed and does not count as a fault, because only a reader can say whether it is one.

**Direction round**: two or three working prototypes in different media, made before a new page is drawn, from which the person or a fresh Judge picks.

**Starter**: a small working page an agent begins from. Its technique ships; its look never does.

**Judge**: a fresh reader of a screen's pictures who saw no code and did not build it. A missing Judge is reminded, never refused.

**Worker**: an agent that writes files for a slice of the task. A reader, a griller and a reviewer are not workers.

**Pane grant**: the person's yes, in the request or in the team's agreement, for a lead to open and close its own team's panes. It holds for that team's record.

**Lowered bar**: a test file deleted, a skip mark added, a warning silenced or a key committed by the work. It is shown and never refused.

**Criterion answer**: what a return says for one checkbox of its ticket: a file, a passed run, `stated: WHY` or `not done: WHY`.
