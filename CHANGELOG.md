# Changelog

## 0.10.2

**Earlier lessons arrive at the start of a build, and a team lead can compact its own session between phases.**

- `mifal flow start` now shows up to three lessons from this project's newest closed records: what went wrong and what to change. Before, `flow` showed only what went wrong, and only at the last step, the retro. The briefs that `flow brief` writes for builders and reviewers hold the same lessons. Nothing checks that anybody follows them.
- `flow` now also finds lessons in the closed record of a team lead (`.team/state.md`, or `state.md` one folder below), and in a linked Git worktree it also looks in the main checkout. Before, it looked only in the worktree's own `.mifal/done/`. When the project has a `.team/lessons.md`, the start names it.
- In Herdr Desktop, a lead that runs in Claude Code can compact its own session between phases: `sh ~/.agents/mifal/tools/refresh-lead.sh "THE NEXT STEP"` waits until the turn has ended and no sub-agent or background command of the lead runs, sends `/compact`, and then a note to go on. Before, Mifal gave a lead no way to choose the moment, and Claude Code compacts a nearly full session wherever it is, which can be in the middle of a task. After about half an hour without that rest it gives up and says so. `flow` names the command when `done` closes a phase and when a return is accepted. It refuses other agents, because it was tried only with Claude Code. Whether this gives better work is not measured.
- The review step of `flow`, and the briefs of builders and reviewers, now ask whoever starts review sub-agents to tell them to start no agents. Matt Pocock's page on `code-review` names this as a known open bug: a reviewer can find the skill again and start more reviewers. Nothing checks that the words are passed on.
- After a compaction, a lead is told to skip the `## Flow log` part of `state.md`, which can be most of a long file. The file itself is as large as before.

## 0.10.1

**Small repairs: `look.py` starts again when the browser is lost and cleans up when it is killed, and agents are told to open pages in Claude in Chrome first.**

- `tools/look.py` starts again once, in a fresh browser, when `agent-browser` loses the browser or its page, and `SUMMARY.md` says so. Before, it stopped at the first loss; and when Chrome died between two commands, `agent-browser` started a new, empty one without a word, and the page could be reported as empty. After a second loss it exits 2 and says that the computer may be too busy, or that the page may crash, hang or leave by itself. A loss while filming still goes to the film's own four tries.
- A `look.py` that is killed no longer leaves its browser and work folder behind. `agent-browser` closes an idle browser by itself, but not while a command is still running; a small shell beside `look.py` now closes it at once.
- To open or check a page, agents are told to use Claude in Chrome when the session has its tools and they answer, and `agent-browser` otherwise. Claude in Chrome runs in your own browser, signed in as you, so they are told to work only in tabs they opened and to send, buy, post or delete nothing the task did not ask for. Nothing enforces that. `look.py` and recordings always use `agent-browser`.
- `flow brief --start-check CMD` names a smaller check for a builder to run before its first edit. Without it, the brief asks for the repository's own check, as before, and says that the option exists.
- In Herdr Desktop, the line that starts a teammate now also names the lead's own tab. As a separate instruction it was missed in the 0.10.0 trial. In one live run with the new line the lead did name its tab, though as a separate step after the launch.

For maintainers: `tests/run_files.py` runs `test_event_loop.py` and `test_look.py`, which failed in the 0.10.0 suites, last and alone. The `verify` skill now fails when the report does not name a skipped test that it planted.

## 0.10.0

**A team that organises itself, and a report that shows its weak points.**

- The engineering entry now loads the `team-lead` skill before the first of two or more workers, at once or in turn. A worker is an agent that writes files; reads, checks, grillers and reviews never count. Before, a team request or agreed parallel writers loaded it, and workers in turn did not.
- Asking for a team, a team lead or builders in panes now also allows the panes: same agent, account and permissions, at most five open at once. Another account, agent kind, paid service or machine, or a model you did not name, still needs your yes. "Sub-agents" or "parallel agents" alone open no pane.
- In Herdr, a builder gets its own named pane, and a read, a check or a review is a sub-agent, or a pane when your agent has no sub-agents. Names are `PROJECT-ROLE-NUMBER`, such as `shop-builder-2`, so two teams no longer clash over `reviewer`. In Herdr Desktop a worker opens in a tab of the lead's own space; before, it could run with no tab at all. The lead closes a pane when its work is accepted, after a look at the screen: a draft or a running program keeps it open.
- `mifal flow` shows where a build or a fix lowered a bar: a deleted test file, a new skip or only mark, a newly silenced warning, or a key with a known provider's shape. The list has the file, and the line where there is one, never the key's text. A reviewer's brief holds it, and "Look here first" in the report shows up to five lines. It refuses nothing for it ([ADR 0011](docs/adr/0011-refuse-only-what-the-refused-agent-can-fix.md)). It looks for keys in every text file, and for the rest in Python, JavaScript and TypeScript, Go, Rust, Java and Kotlin, and Ruby; `docs/TRUST.md` says what it misses.
- A worker's return answers every checkbox of its ticket with a file, a passed run, `stated: WHY` or `not done: WHY`. `accept` refuses one that is left out, blank or answered twice, or that names a file or run that is not there or failed. The report shows the last two kinds first. Nothing judges whether a proof is good. Tickets without checkboxes, and briefs written before the update, are accepted as before.
- The brief of a whole-branch reviewer lists the accepted returns.

Tried live on one Mac, in Herdr Desktop, with Claude and one small task: a lead asked for two builders gave each a named pane, had the work reviewed by sub-agents and closed both panes, but did not name its own tab; a lead asked for two sub-agents in turn opened no pane. An earlier run, on an earlier wording, got the pane names wrong. That is little evidence, and the lowered bar and the checkboxes were not part of it. [docs/TRUST.md](docs/TRUST.md) has the details. Not tried with this release: Herdr on Linux or in its terminal version, and the other agents.

## 0.9.0

**Mifal designs bolder screens and looks at them like a reader: rival sketches first, four working examples, a program that photographs and films a page, and a judge who saw no code.**

- Before a new page or a new look, the agent is told to build two or three working sketches in different media: type, a drawn scene, live 3D, film, a game. At most one may be the page anybody would draw for that subject. You pick; with nobody to answer, a fresh judge picks and the report says so.
- Four starters in the `frontend-design` skill show how the harder kinds are built: a 3D scene, a drawn story that moves as you scroll, a small game that explains something, and a film. Without scripts their words stay, with a still picture in place of what moved. The 3D one loads Three.js 0.188 from the jsDelivr network, about 320 to 380 KB compressed. Their technique is there to take, their look is not. With them, Mifal's skills grow from about 1.5 to 3.7 MB.
- `tools/look.py URL --out FOLDER` opens a page as a reader does. It takes pictures at five sizes, with less motion and without scripts, and films the scroll. It fails a page with words nobody can reach or that stay hidden until a script runs, with sideways overflow, with page errors, or with nothing to read. What only a person can decide is listed apart. It does not judge colours, contrast or type size. `--quick` looks at two sizes in under a minute, for use while building. It needs `agent-browser`, which Mifal does not install, and `ffmpeg` for the film; `mifal doctor` now warns when `ffmpeg` is missing.
- `references/judges.md` of the team lead tells a visual judge and a motion reviewer what to look at. They see the pictures and your request, never the code.
- In `mifal flow`, a task given to a worker with `--screen "WHAT"` tells the worker to photograph the screen and have it judged. Each screen keeps its own verdict, and "Look here first" in the report shows a screen nobody judged and a fault still open. A missing judge is now only a reminder; 0.8.0 refused a build's first screen without that line. A verdict that says too little is still refused.
- `flow start --check CMD` names the repository's own check once, and the report says when the build was closed with another command. `validate_contracts.py run` says so when the same named tests fail a third time in a row, each time on different code, so that the agent stops and thinks again.
- The design guides are shorter. The Astro advice is gone, and the advice on video for iPhone is less than half as long.

Not tested: Safari, a real phone and a screen reader.

## 0.8.0

**Mifal answers faster, says more plainly what proved each claim, gives a new lead less to read, and starts workers that cannot push by mistake.**

- A team lead in Herdr is told to start workers under a push lock. `tools/no-push.sh` starts the agent with Git settings that turn every push to the project's remotes into an error; commits, local merges and reading go on, and no file of yours changes. Each brief tells the worker to check the lock before it works. With `tools/worker-deny.json`, Claude workers are also denied `git push`, `gh pr merge` and `gh release`, and the guide tells the lead to give no worker a freer mode than its own. The lock stops mistakes, not intent; the team lead's Herdr guide says what gets past it.
- The report opens with "Look here first": claims the agent only stated, claims closed by another command than the agreed check, commits no reviewer was shown, rejected findings (five at most, each with its ticket), and decisions taken alone. It shows the red, green and check commands and the files changed between red and green, for each ticket in a team build.
- A change that reaches a user or a caller is checked with the project's own `verify` skill, and the report says whether a run of it closed a claim, or that flow cannot tell. With none, the lead checks by hand and proposes one at the retro; it does not add one unasked. `references/verify-recipe.md` of the engineering entry says how to write one. Mifal installs no `verify` skill.
- A test written first is refused as a red run when it shows only a test file that does not parse, or a runner that ran no test. A doubtful run is accepted, and a syntax error in another file is noted in the report. When you reproduce a bug neither is refused, since the failing command may be the bug itself, and the report says what was seen. `done implement` and `done diagnose` take `--failed-before RUN`, which records the tests that already failed when the work began.
- `flow` asks Git where a folder lies once per command instead of many times. A folder made, changed or removed while it runs is still seen.
- A lead in Herdr Desktop reads the help of the one command it is missing instead of `hc`'s whole manual, and reads the whole screen before it sends.
- `agent-browser` no longer claims bug hunts or reviews, which belong to Matt's skills, and no longer asks to be preferred over other tools.
- A Herdr install that was tried, failed and left no Herdr no longer stops Mifal: it installs, names the command that installs Herdr and exits 0. `mifal doctor` fails for Herdr until you run it. One that leaves an old or broken Herdr still stops the install.
- Two Mifal blocks in one rules file: `mifal doctor` names the file, `--overwrite-edits` saves it and leaves one block, and uninstall names a block it leaves. Coming from 0.7.x, first delete all but the block you did not edit, then update, because the update starts with the old version's code.
- An uninstall that stopped part-way: the installer, the update and `mifal doctor` name the command that finishes it. A rules file that is not UTF-8 is kept and named, and uninstall keeps the newline that ends your line.

## 0.7.3

**Seven small fixes: a team lead's loop names a slow teammate, the lead's guide covers usage limits, `flow brief` reads the project's default latitude, and `flow` points to the team's open record and to earlier lessons.**

- Matt's skills are at upstream a4351dd: `implement` now says to call `tdd` before you change behaviour, instead of "where possible", and the report page of `improve-codebase-architecture` no longer sets Mermaid to its loose security level.
- A team lead's loop (`lead.py`) now names a slow teammate. A task may set `expected_minutes` (60 when it does not); once a teammate that Herdr reports as `working` is past it with no return, "Lead attention needed" in `state.md` says to look at the pane, and that a sleeping computer adds time. Nothing is stopped, retried or asked.
- A team lead's loop accepts a `passed` claim line that holds the file's whole SHA-256 without the word `sha256` before it. It now sends back a digest with extra letters or digits stuck to it, which it used to accept, and the message for a miss says what the line must hold.
- The team lead's guide says what to do when a teammate's pane shows a usage limit: don't prompt it, read the reset time, wait if the work can wait, otherwise hand the task to a teammate you already granted, and with neither note it under `## Waiting on you`. It says never to sign in, switch an account or buy more.
- `flow brief` now reads the project's `.team/roles/<role>/role.json`: its `defaultLatitude` is used when you give no `--latitude`, and the command prints the value and the file. It names every other override in that folder as not used by the brief, and refuses a broken `role.json` or an invalid latitude. `resolve_role.py` now refuses a key the role does not have, names it and exits 2, instead of accepting it.
- Bare `mifal flow` in a folder with no open record of its own now names the team's open flow record at `.team/state.md` of that worktree and prints the command that opens it, instead of inviting a new start.
- At the retro step, `mifal flow` shows up to three candidates from the newest closed records in the worktree's `.mifal/done/`, each with its record, to a team lead too, and says: if one came back, say so and rank it higher. It does not match them for you, and it skips an old record it cannot read.

## 0.7.2

**A team lead reaches real Claude sessions: the lead's loop can send to one and hears its answer, the guarded send accepts a named session, and a teammate started in Herdr Desktop opens on the lead's own Claude account.**

- The lead's loop (`lead.py`) and the adapter's `dispatch` can send to a real Claude pane. Before, they knew only boxes marked by two lines of their own, which Claude does not draw. Give the member `"input_box": {"agent": "claude"}`, with no `start` or `end`. A draft, a known dialog or a screen without the box is still refused.
- The loop hears a doorbell on the first line of Claude's answer, after the mark Claude puts there (`⏺` or `●`), and does not take the lines of a prompt, or what a command printed, for a worker's doorbell while their first line is on screen.
- The guarded send no longer refuses a Claude session that has a name. Claude writes the name inside the upper line of its input box, and a long one fills that line. A name that long with wide characters, such as Chinese or emoji, is still refused.
- The Herdr Desktop guide says how to give a teammate the lead's `CLAUDE_CONFIG_DIR`. A Desktop terminal gets your login environment, so with more than one Claude setup a teammate could open on the wrong account.

## 0.7.1

**Updating from 0.7.0: do not use `mifal update --overwrite-edits`.** That update still runs 0.7.0's code, which suggests the flag in two cases where it breaks the install:

- Mifal's block in a rules file changed, for example in its line breaks: the flag adds a second block, and every later update and install then refuses.
- You replaced a Mifal skill folder with a link of yours: the flag removes Mifal's files from the folder your link leads to, then fails, and the skill is left broken.

Instead, in the clone you installed from, run `git pull --ff-only`, then `./install.sh --overwrite-edits`. Your own text and your own folder stay as they are; a link of yours is saved aside and Mifal's folder takes its place.

If you already ran the flag: with two blocks, delete the older one (from `mifal:begin version=0.7.0` to its `mifal:end`) and run `./install.sh`; with a broken linked skill, run the two commands above. Files you had edited are in `~/.agents/mifal-saved/`, and files you added stay in your folder.

**Fixes from the reviews of 0.7.0: a Herdr lead hears about a member that is gone, the copies flow keeps and the output it saves are readable by you only, and several checks no longer lose or overwrite what they should keep.**

Herdr

- The lead is woken when an assigned pane disappears, also one that goes while the lead is still watching (#39).
- The lead also wakes for a worker that vanished before the lead's first turn.
- A change that lands after a lead turn has read a pane, while it is still watching, now wakes the lead: a HELP rung then was counted as seen, and the waiter slept to its deadline.
- You can close or reuse a worker's pane once all its work is accepted, and the guide says how to replace one that vanishes mid-task.
- When the waiter cannot observe Herdr, it says why.
- The Stop hook reads dispatch times ending in `Z` on Python 3.9, and its example works when your folders have spaces.
- The adapter's guide states the right Python version, script names and limits.

Records and privacy

- The output `validate_contracts.py run` saves, and the copies `mifal flow` keeps of run records, your message, your files, returns and findings, are readable by your account only. A copy 0.7.0 wrote changes when flow keeps it again. The output is stored as printed, unredacted.
- The copy made for a review leaves out a folder named like a `.env` file, not only the files.

The step tracker

- A long path, such as a `--record` outside the project, no longer pushes the `Offers:` line out of what flow prints.
- In a project whose path has a space, `mifal flow start` says that no worker can be briefed from that record, and how to start one that can.
- A cut whose source flow could not check now says so.
- A record stopped by an Ask Matt that no longer matches the workflow map now names `mifal doctor` as the repair.

Other checks

- The compliance check reads a rule that wraps onto further indented lines whole, and refuses evidence that is not a list where a list is expected.
- A skill of your own that the steward cannot read is left out and named, instead of stopping the command.
- A second hire of the same member name is refused, instead of overwriting that member's onboarding files.
- An HTML tag in Ask Matt is no longer read as a skill name.
- After a compaction, the Guide, which every session gets, now says to load the entry skill again and run `mifal flow`. A team lead adds `--record` with the team's state file, which bare `flow` does not find; the entry says the same.

The wizard and `pr`

- The wizard writes a value holding an apostrophe so that `.env` readers load it whole, and reads it back correctly with the Bash that ships with macOS. When the value also holds `"`, `$`, a backtick or a backslash, it keeps the shell form and tells you to check what your app reads (#15).
- The `pr` skill's credit is one string, as the Agent Skills specification requires (#15). NOTICE and the README name this and the wizard change among the changes to Matt's skills.

Installer, update and upstream

The update that installs 0.7.1 still runs 0.7.0's code, so the fixes to `mifal update` below apply from the next update.

- Mifal recognises its block after an editor drops the last line break or uses Windows line endings: `--overwrite-edits` replaces it instead of adding a second, `uninstall` says it kept it, and your own text around the block stays.
- A second Mifal run stops and says so while one is changing the install, or while another program holds a lock on your home folder. 0.7.0 takes no lock, so a 0.7.0 run beside a newer one is not held back.
- An update made from 0.7.1 or later never takes files from a skill folder you replaced with a link.
- `mifal doctor` no longer crashes on an unexpected answer from Herdr, and says so when its TOML parser is missing.
- `mifal update` explains an empty or relative agent setting instead of crashing, and restores missing files also on an install newer than the latest release.
- The message about an edited Codex key gives steps that work, the install guide gives a way out of a late hook that works, and a printed command works when a folder name has a space or a quote.
- An installing agent is told to also show you what the preview prints after its count, such as agents not wired.
- For maintainers: the weekly upstream check goes on past a source it cannot reach, says when it did not finish, names new, renamed and removed skills for a person to take, and takes changed executable bits.

What the releases' tests leave out

- The tests that need a real mounted disk skip on GitHub's macOS and Linux machines, so GitHub has not tested a release against one.

## 0.7.0

**A new command, `mifal flow`, holds a build to Matt's steps with evidence, and setup asks less of you.**

The step tracker

- `mifal flow` records a build and refuses to close a step without its evidence: the interview or what stands in for it; a failing and a passing run, or the reason why no behaviour changes, which the report prints; the repository's own check; a findings file with every finding ruled; a retrospective.
- It runs every route: build, with or without a spec and tickets, debug, research, plan, review, triage and wayfinder. The entry skill sends agents to it before the first edit.
- `mifal flow start` offers `setup-matt-pocock-skills` when the repository has no tracker set up, and `wait-what` for a message that did not land.
- A build or a fix does not start on top of your unfinished edits: `mifal flow start` names the files and prints a worktree to work in, which leaves them as they are.
- `mifal flow back` returns to an earlier step and says what has to be done again, `mifal flow route` changes the route with the reason, and `mifal flow cut` drops a step. `cut` asks for your words and where you said them, checks them when that is a file, and prints them in the report.
- The interview closes on your recorded words, on an accepted plan or, for a small build, on a request that already states the behaviour. An agent working alone while you are away may settle the decisions itself, and must say why nobody could answer. A team lead can close it on a plan that another agent grilled.
- The review keeps Standards and Spec findings apart. The final report counts each, lists the retrospective's candidates, marks claims without a run record, and says what flow cannot prove.
- The report lists each commit since the start beside the ranges put before a reviewer, and names the commits in none of them. It cannot say what a reviewer read.
- Your request can be saved with the record in your own words (`--request`), and the reviewer of the plan and of the work is given it. With a spec, the agent is told to list there what only you can set up.
- `mifal flow brief` writes a worker's brief for an implementer, reviewer, griller or researcher, and `mifal flow accept` refuses an unfinished return.
- A worker's brief can name the screen it finishes (`mifal flow brief --screen`). The first one is judged by someone other than its author, or the return says why nobody could. When a passed run's own summary says that no test ran, `mifal flow` quotes it beside the run.
- A build of several tickets runs in flow. The spec and tickets are recorded with their digests, and one brief builds each ticket. A ticket's return needs its own check, a commit and, where behaviour changes, a failing and a passing run.
- With `implement`, each ticket's findings are ruled before its return is accepted. A review of the whole branch falls due at two thirds of the tickets; the report shows its findings, or says that it was skipped. With `implement-spec`, the one review comes at the end.
- The view says where each ticket stands and offers what can be done next. The build closes when Git finds every ticket's work on the branch, or when you say where it is; work that was merged and later reverted still counts, and the report names its files that read as before.
- `mifal flow ticket` records a ticket added, changed or dropped while the build runs, with the reason and where it was decided. The final report names each one, and the retrospective must name a source for every ticket.

The instructions

- The Guide, the entry skill and the team lead's skill are rewritten around `mifal flow`, with one home for each rule. A lead reads about 39,000 bytes of instructions before its first dispatch, against about 104,000 in 0.6.0. What flow prints and Herdr's reference come on top.
- With Herdr as the channel, the lead reads what the first dispatch needs, and opens the rest of its reference when the moment comes.

Records

- A bug fix no longer owes a grilled plan.
- A claim line may repeat its Done-means words before the status, as in `- tests: the suite passes: passed`.

Setup and installer

- Setup works with one command. A linked Codex Home is served through its `config.toml` key without being named, and Herdr's own Codex hook no longer makes it pending.
- A linked agent you did not name no longer stops the others: it is served through its link when that leads to a file Mifal writes, or skipped and named with the way out.
- The installer and `mifal doctor` list other accounts and print one command that serves them. An account that cannot be read is left out and named.
- Every fix line runs as printed, from any folder: it names your clone's own `install.sh`, or the commands that clone Mifal again.
- `mifal doctor` starts with the version and clone, and skills of your own are one note with a count.
- A skills folder on another filesystem can be updated, and `~/.claude/skills` may be a link to `~/.agents/skills`.
- Mifal never moves your files between filesystems, and stops with nothing changed when an install would have to, or when a disk it used is not mounted. A 0.6.0 install gets that disk check once this version has installed: mount its disks first.
- For a disk that is gone for good, `mifal uninstall --disk-gone` leaves what was on it, names each path, and removes the rest.
- A Mifal block or `config.toml` key left without a record says which lines to delete, and a rules file that cannot be read stops an install with its name.
- `mifal uninstall --dry-run` after an interrupted update shows what the real run does, and a half-saved Manifest is not left behind.
- After an uninstall, folders that held only Python caches or `.DS_Store` are gone, and an install starts over such leftovers instead of refusing.

Skills and files

- Matt's skills match mattpocock/skills at `688f28b1` (23 December 2026): `domain-modeling` now qualifies a generic noun that would mean two things in one context.
- The design guidance is reviewed against Impeccable 4.13.20: locale-aware casing, fresh captures after a fix, alternatives on the real page, and quoting page text in commands.
- The team lead's steward and recruit tools write to the project's team folder named with `--record`; without it they print the result and write nothing.
- `teach` no longer ships, so 36 skills do. Ask Matt still names it; the workflow map lists it as not shipped.
- No test is installed. An update removes unedited copies of `teach` and the old tests, and keeps any you edited, with a note.

What was tested

- For this release, GitHub's macOS and Linux machines run the whole test suite, which covers the installer, update and uninstall.
- Real agents ran four builds on Linux, in a prepared home, on commits before the release. Each agent got a person's request and was told where Mifal's rules are. In all four, the work passed a test the agent never saw.
- A feature, with Claude Code sub-agents: the agent did not point out a gap between the person's notes and the request.
- A bug fix, with Claude Code sub-agents: the review asked for one more test. The agent added it, nobody reviewed that last commit, and the report says so.
- A team build of three tickets, with Claude Code sub-agents: it took 27 minutes and 11 helpers, among them a griller and a judge who saw the screen in pictures. Its lead pointed out what the person's notes left out, which the feature run had not. The upheld findings of the first review were fixed, and two were rejected with a reason. The second look's one finding was left and is named in the report. The hidden test first asked for an order the request never gave, and was corrected. The run exposed two bugs in Mifal, both fixed in this version.
- A typo fix, with Codex: the agent called `mifal flow` 13 times, where the target was four.

What was not tested

- Matt's interview with a person: in all four builds the person was away.
- A real agent on a Mac.
- Droid, Pi and OpenCode, beyond their installed files and commands.
- Whether Claude Code or Codex loads the installed rules by itself: in the four builds, the prompt named them.
- The research, plan, review, triage and wayfinder routes with a real agent.
- The review at two thirds of the tickets in a live build: the team used `implement-spec`, which reviews once at the end.
- Herdr panes and Herdr Desktop with this version.

## 0.6.0

**Mifal installs on Linux as well as macOS, an edit you make while it works is no longer lost, and Matt's skills match his current workflow.**

Linux
- The installer accepts Linux and macOS and refuses other systems. Its advice fits the system: the PATH line names your shell's startup file, and Homebrew is mentioned on Linux only when `brew` is on your PATH.
- A Git older than 2.45 installs with a warning: the review snapshot and the team lead's Git evidence need 2.45 or later.
- What was tested: the test suite and the upgrade from 0.5.3 run on GitHub's macOS and Linux machines, under Python 3.9 and the current Python. By hand, this version was checked on one Linux machine, and not on a Mac.

Your edits
- A file you change while Mifal is installing or updating is no longer overwritten: the run stops, keeps it and asks you to run again.
- Recovering an interrupted install keeps a saved copy or backup you edited, and saves an edited file an older version had moved aside to `~/.agents/mifal-saved`.
- A release that turns a folder into a file no longer deletes your own files in that folder: the run stops.
- If an install, update or uninstall fails or is stopped part-way, your rules files and `config.toml` are restored in one step, also from another disk, and no backup is deleted until what it holds is back or saved. In 0.5.3 and earlier, a rollback that failed or was stopped at the wrong moment could delete them.
- The update to 0.6.0 from 0.5.x is run by the 0.5.x code you have installed, so these protections, and the installer fixes below, start with the next run.

Installer fixes
- The 32 KiB limit on a rules file applies to Codex only.
- A blank `AGENTS.override.md` no longer makes the installer skip Codex.
- An update installs every file of the release, whatever the clone's git attributes say, and stops if it cannot.
- A backup that fails part-way, on a full disk for example, leaves nothing behind, so the next install can go ahead.
- `mifal update` also warns when Git is older than 2.45.
- Known limit: when two Claude Homes share one skills folder, 0.5.3's own `mifal update` to this release fails and rolls back. Pull the clone, then run its `./install.sh` with the same `--home` flags.

Matt's skills
- `code-review`, `implement`, `improve-codebase-architecture`, `setup-matt-pocock-skills`, `teach`, `wayfinder` and `wizard` now match mattpocock/skills at `6634aff3`; `wizard` asks again for a saved value it cannot read instead of replacing it with nothing. `agent-browser` is updated to `04a1760c`.
- 37 skills ship, 27 of them Matt's. No in-progress skill ships.
- The `engineering-workflow` entry names Ask Matt's three on-ramps and its rules on context and on reading before stating, and offers a repository without checks its own check command.

One job for each skill
- DDD runs only when you ask for it or the engineering entry selects it.
- The team lead's record check no longer refuses an honest record when a skill is first needed part-way through a step, or when a lead takes on workers after starting alone. A skill promised for a step must still be read before it.
- Conflicting instructions between the shipped skills are removed: one rule says which check a ticket, the whole review and the close each need, one list says what stays with you, and an agent that cannot clear its own context no longer claims it did. `herdr-core` no longer tells an agent to prefer it over its own sub-agents, and triaging an outside contributor's code runs it only in a sandbox without credentials.
- The recruiter records only skills that are installed, and calls a gap the last uncovered one only when it is.

Removed
- `setup-pre-commit` (Matt removed it) and `receiving-code-review` (its rules are now in the team lead's review text, and nothing from Superpowers ships).
- On update, an unedited copy is deleted. A copy you edited is kept, but Mifal removes its own link to it in `~/.claude/skills`, so Claude Code no longer sees it. `mifal doctor` prints the command that restores the link, one skill at a time.

Maintenance
- The weekly upstream job pulls what it can, tests it and opens one pull request; it never merges or tags. It has not run on GitHub yet.
- `maint/upstream.py status` also lists new, renamed and removed upstream skills, and keeps decided skips quiet; `pull --all --clean` takes every skill that merges cleanly.

**After updating, reload changed skills.**

## 0.5.3

**Matt's skills catch up with upstream again, and a test whose Git command fails now says why.**

Matt's skills (the six that moved since 0.5.2, taken as Matt wrote them; Mifal's only edit, the removed invocation blocker, is kept)
- `ask-matt`, `grilling`, `setup-matt-pocock-skills`, `tdd`, `teach` and `wayfinder` now match mattpocock/skills at `8497ce4` (12 December 2026): `grilling` is done only once every fact is looked up, `tdd` names mock drift as an anti-pattern, `wayfinder` and the tracker templates put each decision under the map's `Decisions so far` heading, `setup-matt-pocock-skills` no longer tells the agent to keep quiet about the pull-request flag, `teach` drops a glossary format file it no longer used, and `ask-matt` counts three on-ramps.
- The workflow map's pinned `ask-matt` digest is updated.
- Nothing new is shipped: every skill in Matt's engineering and productivity folders is already here, and the in-progress drafts and the other misc skills stay out, as in 0.5.2.

Design
- Impeccable reviewed at 4.13.8; nothing adopted, and the review is recorded in `SOURCES.md`.

Maintenance
- Most test fixtures that build repositories now share one Git helper: a failure shows Git's error text, background maintenance is off, and every bare origin it creates gets `receive.autogc` turned off.
- `python3 -m unittest tests.test_content` runs one test file from the repository root.
- `MAINTAINING.md` asks for the CHANGELOG entry to be reviewed before the push that first carries it.

**After updating, reload changed skills.**

## 0.5.2

**Matt's skills catch up with upstream, and the entry follows his flow where it used to differ: his own commits, his interview, and a retro on every build.**

Matt's skills (all 14 that had moved, taken as Matt wrote them; Mifal's only edit, the removed invocation blocker, is kept)
- `ask-matt`, `code-review`, `domain-modeling`, `grilling`, `handoff`, `implement`, `implement-spec`, `improve-codebase-architecture`, `prototype`, `retro`, `setup-matt-pocock-skills`, `to-tickets`, `wayfinder` and `wizard` now match mattpocock/skills at `f72828b` (5 December 2026). Among the changes: `implement` commits before `code-review`, `code-review` reviews uncommitted work, `implement-spec` delegates all hands-on work and rewrites the pull request body, `grilling` no longer asks the rest of the frontier while a sub-agent explores, `handoff` dates its document, and `to-tickets` names its parent issue.
- The workflow map's pinned `ask-matt` digest is updated. Without it the doctor and every Matt gate refuse the new body.
- Nothing new is shipped. `ask-matt` routes only to skills Mifal already has, and the unshipped ones (`git-guardrails-claude-code`, `migrate-to-shoehorn`, `scaffold-exercises` and the in-progress group) are outside Matt's own plugin or edit settings and hooks, which Mifal never does.

The entry follows Matt where it differed
- Commits: the human keeps commits other than the local ones Matt's skills make on the task's own branch. Push, publish, release and merge are still the human's.
- A solo agent loads `grill-with-docs` and runs it with the human when they can answer, so the glossary and ADRs get written; the written decision list is the form when they are away.
- The retro runs on every build and fix. The sampled retro and its "skipped, smooth build" line are gone.
- The workflow map carries the step rules where each skill runs: a fresh context for each ticket, the review snapshot pinned again after a commit, `implement-spec`'s pull request steps (opening it still waits for the human's push), triage's comments to reporters, one wayfinder ticket per fresh session, and a sub-agent or worktree as the prototype's fresh session.
- After compaction the agent re-shows its Entry and `Path:` lines and reloads every skill still in use.
- One protection sentence is narrower: Team Lead's "the team never posts to the pull request" now ends "in answer to feedback", so `implement-spec`'s own comment of its review reports and its ready mark are allowed when a pull request exists or is requested. Replying to reviewers is still never done by the team.
- On the default branch, the agent creates the task's own branch before Matt's skills commit.

Design
- Impeccable is pinned at 4.13.1 and LottieFiles at its latest commit, with the review recorded in `SOURCES.md`. One rule is adopted in Mifal's own words: ask before replacing factual copy the product already states. The new side-stripe and loaded-symbol bans are declined, as bounded craft was chosen over categorical bans.
- The `frontend-design` description now also names user journeys, forms, interaction states, animation, motion and scroll-driven media, so a request about those loads it on its own.

Recorded work accepts a design Matt's interview skills settled with the human
- `## Design decisions` may carry one `Human-grilled: <skill> <id> | <source> | sha256:<design digest>` line, where the skill is `grill-with-docs`, `grill-me`, `triage` or `wayfinder`, in place of a second agent's `Griller:`. A design the human settled in a wayfinder human-in-the-loop ticket, a triage interview or a grilling session no longer needs a second interview. The source must be a web address or an existing file other than the plan, and the digest ties the line to the design, so editing the design afterwards is refused. A plan with neither line is still refused, and so is an `Accepted:` line in the design.
- This is weaker than a griller: the checker proves the form, the source and the digest, not that the human was interviewed. The lead verifies that, as it does for the scope's `Accepted:` line.

Maintenance
- `maint/upstream.py pull` now prints the digest to set when the workflow map pins another Ask Matt body, which a plain bump had left to the failing tests.
- A test holds that the interface `SOURCES.md` names the revisions `provenance.json` pins for Impeccable and LottieFiles.
- `MAINTAINING.md` says how to stop a suite run cleanly.
- The weekly upstream check closes its "Upstream changes waiting" issue once nothing is behind; it only ever opened or refreshed it before, so issue 14 stayed open for weeks.

Deliberately different from Matt
- Where Matt's skills ask the human to confirm (`tdd`, `to-spec`, `to-tickets`), the agent settles what the request, the repository and the agreement settle and continues: full autonomy is Mifal's choice, and Matt's confirmation steps are decisions the agent takes for the human and reports in its final brief.
- `implement-spec`'s parallel run still needs the request's or the agreement's word, because it spends.

Tests
- Before the entry fixes, a plain bump of the 14 skills failed 111 of 638 tests. With them the full selection passes under both Pythons.

**After updating, reload changed skills.** Most of the pool and the entry changed.

## 0.5.1

**The design guidance learns scroll-driven media: planning a scroll story, encoding video that scrubs, iPhone video behaviour, GSAP scene rules and the evidence such a page needs before acceptance.**

Design (`frontend-design`'s interface references and the team lead's UX acceptance)
- New `scroll-media.md`, loaded only for scroll-scrubbed or looping scene video, pinned scroll stories and WebGL media heroes. Its claims are tagged as spec or official source, community code, measured by Mifal, or inference.
- The interface router and UX acceptance both select it, so a lead or a solo agent meets its gates: reduced motion fetches no clip, byte-range answers for iOS, a poster layer, copy readable without script, and a real phone for iOS video claims.
- `engines.md` adds pinned reading pointers: two scroll skills audited by reading, to read and not install, with their install and spending risks listed; two more references labelled unaudited; plain Three.js textures and shaders.
- A test holds that every interface reference is linked from the router and that UX acceptance selects scroll media.

Tests and the upgrade rehearsal
- Git's detached background maintenance could rewrite objects while a test cloned the repository it had just committed to, failing the clone at random. Whether it started depended on the content of the files the fixtures copy, and this release's changes set it off. The fixtures that clone the whole repository and `maint/rehearse-upgrade.sh` now turn it off, on both sides of their local pushes; installed Mifal runs Git as before.

Not measured
- Nothing was tried on a real iPhone: priming, unlock, resume and Low Power Mode come from WebKit source, official docs, community reports and inference, and the exact step sequences are untested. The Astro lifecycle pattern and the seek loop under ScrollTrigger are untested. The encode and seek measurements ran in headless Chrome on a Mac. No agent's pages were compared with and without the guide.

**After updating, reload changed skills.** frontend-design and team-lead changed.

## 0.5.0

**The agent sits in the human's seat of Matt Pocock's flow: it chooses the path and starts instead of asking, a solo request reads less than half of what it read before, and Team Lead decides first whether a team is worth its cost.**

The stance, written once
- Matt's skills are followed as he wrote them, and the session that takes the request does what his flow leaves to a human: it starts each skill, answers the planning interview from written sources, decides at each phase boundary and reviews the result. With a team, that session is the lead. Matt's own unattended design says the same in his unreleased `software-factory` and `loop-me` skills, which Mifal does not ship ("A run never waits for a human"; "Push right: defer the checkpoint as far as it will go").
- What stays human is one list in the entry's "You are the driver": push, publish, deploy, release and merge; messages or posts outside the team; installs; destructive operations, spending and access; commits unless the request grants them; a cut of a workflow step; and durable changes to rules, memory or skills outside the task's repository. A human still reads the pull request before it merges.
- With no one to answer, the agent takes the reversible option, records the assumption and its cost if wrong, and continues; an irreversible choice waits. A loop of attempts at one gate stops after three tries without progress. The entry also lists what the agent does without asking: reading, creating branches and worktrees, tests and builds, a sub-agent for a read, a fresh check or a scoped task, and edits inside the task's scope. Parallel writers need the request's or the agreement's word.

No opening question
- The Guide and the entry no longer ask "full workflow or cut?" before every request. The agent chooses the path with Ask Matt's branches and shows it in one `Path:` line beside the entry line. A cut of a step Ask Matt keeps is still only the human's, in their words (`Cut: <steps> | <quote> | <source>`, unchanged in the checker).
- Solo form: a written list of design decisions stands in for the interview, and a decision that is hard to reverse (a public interface, data or a schema, removed behaviour, security, a new dependency) gets a second agent or the human; deleting data is a destructive operation and stays the human's. The interview is skipped only when the request states the behaviour concretely, which is Matt's `tdd`-on-its-own path. The solo retro is sampled, a local override recorded in the entry (Matt's upstream `docs/engineering/retro.md` says a smooth session has little to teach; the shipped `retro` body has no sampling rule): it runs when the session's record shows a failed check after a claim of done, a correction, a workaround, a repeated attempt, a long search, a mistake a tool could have caught, missing information, or a repository with no deterministic check; otherwise the report says `Retro: skipped, smooth build`. Recorded work (a team, or more than one session) keeps every checker step.

Less to read
- A solo agent reads the entry and Ask Matt and no record reference: about 28.5 KB where 0.4.1 asked for about 65 KB. A lead reads those, the new record card, the stewardship README and Team Lead: about 64 KB where 0.4.1 asked for about 96 KB. `tests/test_content.py` holds both totals and a cap on each body. Bytes are a proxy for tokens, and no session was measured.
- New `engineering-workflow/references/record-card.md`: one example record, the gate commands, the order (load, gate, stamp, then act or send) and what each phase adds. `phase-record.md` keeps its content and becomes the reference a refusal points into.
- A briefed worker no longer loads the two router bodies when its parent record lists and loaded both: `brief --matt` and `receipt --matt` accept its brief without `ask-matt` and `engineering-workflow` among its procedures. A brief with no `State:`, or whose parent lacks them, is held to the old rule. The three worker rules that lived only in the entry moved into the brief templates.

Matt's parts that had no place
- `triage`, `wayfinder` and `handoff` each have a line in the entry saying when the agent starts them (`wayfinder`'s human-in-the-loop tickets stay the human's, as Matt's skill says), and the phase-boundary decision (continue, clear, handoff, subagent, compact) is said in one line at each transition.
- Brakes first: the repository's deterministic checks (types, lint, tests) pass before any review, a done-means names its command, and a repository with none gets `setup-pre-commit` proposed.

Team Lead
- New sections before the loop: "In the human's seat" (which points at the entry's one list of what stays human), "One agent or a team" (one agent is the default; a teammate is for a large read the lead won't need afterwards, for truly independent slices with a written seam contract, or for a fresh check; the strongest model for planning, grilling and review, a cheaper one at lower effort for search and mechanical edits) and "Your context" (read by pointer, cap what comes back, write instructions down when given, Ask Matt's phase-boundary decision).
- Sub-agents are a channel beside Herdr: the brief is still a file, a sub-agent that cannot write files returns in its final message and the lead saves it unedited before the receipt check, and `loads-proof` applies only to a worker with its own session log.
- The four brief templates say what a return holds: under Claims only the names under Done means, and the whole return at most 60 lines unless the brief asks for more, pointing at files and sidecars instead of pasting output. They also tell a worker to load its procedures again after a compaction, and to give the return as its final message when it cannot write the file or ring, which is how a sub-agent returns.
- A done-means names a command wherever one exists; a report is checked brakes first (deterministic checks, a fresh reviewer, then the lead's own read); a teammate's "infeasible" is a hypothesis to test; an unattended run starts from five written answers (what done is, how it checks itself, what it may touch, what stops it, where the result goes).
- The retro asks first how the environment could change so the next run needs less of the lead, samples about one worker session in five, and a lesson becomes a rule only after it held on a later task; a durable change outside the task's repository is proposed to the human. Inside the task's repository such a change is part of the work, and the pull request is where the human reads it; the plan had every change to a skill or the Guide proposed separately.
- No larger than before, and a test holds that. The example brief moved to `references/messages.md`; the hard line on parallel work merged into "One agent or a team"; the closing table keeps three rows, the others being said in the moments they belong to; M3 keeps its Herdr sentences, which tests from the release that added QUIET hold; comments that cite reading are labelled `source:` and `scar:` is kept for incidents.

Fidelity to upstream
- The "Self-improvement" block Mifal appended to vendored skills is removed, so Matt's skill bodies differ from upstream only by the invocation flag (kept, because the agent must be able to start every skill a human would type). The block asked the user a question at the end of every skill run and competed with the one retro.
- `verification-before-completion` no longer ships: the entry's own completion rules and Matt's `code-review` cover it. 39 skills now ship.
- `NOTICE` names Impeccable 4.9.2, the version 0.4.1 already shipped; it still said 4.8.0. A test now holds it to `third_party/provenance.json`.

Not measured
- These are instruction and checker changes with string and unit tests. No agent session was run on the new text, and one agent against a team was not compared on real tasks.

**After updating, reload changed skills.** engineering-workflow, team-lead and every vendored skill that carried the self-improvement block changed.

## 0.4.1

**The design guidance catches up with Impeccable 4.9.2: motion is judged on captured evidence by a fresh reviewer, new UI gets a visual judge, and references set the craft bar rather than the style.**

Design (`frontend-design`'s interface references and the team lead's UX acceptance)
- Motion: changed web animation is captured normally, then with reduced motion (agent-browser `set media reduced-motion`, region screenshots and `record --contact-sheet`), and a fresh reviewer with no history and no browser checks continuity, craft and reduced motion and returns recapture, fix or ship. Hover motion keeps the hovered element and its neighbors in place, and a child carries it.
- Visual judge: for new UI and substantial visual redesigns, a fresh session sees only the brief, references, screenshots and a rubric of named dimensions, and returns accept or fix with its three largest gaps.
- One fresh-review rule for both: at most two rounds (the review, then a verdict on the fixes), stop when a round resolves nothing, the human overrides the reviewer, and without a second session the result is labeled self-review.
- Direction: for a new or replacement look, the product is settled first and proposed looks stay out of those questions; a cited product sets the craft bar, not the style; references are captured as screenshots. Vague feedback gets a description of what was built before any change. No invented prices, customers, metrics, addresses or phone numbers; illustrative content is labeled and listed for replacement.
- Order: static design first at desktop and mobile, motion after it passes; a dev-only token control may help compare prototype alternatives.
- engines.md lists LottieFiles' hosted Creator MCP for rendered animation files as the user's explicit choice.

Upstream
- Impeccable reviewed at 4.9.2 (`d41d986`) and LottieFiles at `2e1f3c0`; what was adopted and declined is in `SOURCES.md`. `maint/upstream.py status` reports everything current.

**After updating, reload changed skills.** frontend-design and team-lead changed.

## 0.4.0

**Mifal works in Herdr Desktop, and `mifal doctor` catches a Herdr that two updaters both own before their versions split.**

Herdr Desktop
- Herdr Desktop runs its terminals in herdr-core (`hc`), a server separate from the herdr TUI's, and sets `HC_TERMINAL_ID` instead of `HERDR_ENV`. The team lead's `references/herdr.md` now checks `HC_TERMINAL_ID` first and has a "Leading from Herdr Desktop" section: the roster, dispatch, doorbell, attention loop and steering through `hc run --bg --outlive-parent`, `hc send` after a screen read, `hc wait --children any --timeout`, `hc read` and `hc interrupt`; a brief carries the lead's resolved address, so a report can't ring its own sender. The socket adapter, its fleet controller and the `team-stop.sh` Stop hook stay TUI-only; in Desktop they do nothing, and the lead accepts through its own checks.
- New vendored skill `herdr-core` from herdrdev/herdr-core (Apache-2.0). It sends agents to `hc --skill`, the installed core's own manual. Mifal scoped its description to herdr-core terminals and explicit mentions, so it doesn't take over sub-agent work in other sessions. 40 skills now ship.
- The Guide's Herdr line and the team-lead description name Herdr Desktop terminals too.
- `mifal doctor` reports `herdr desktop` with the `hc` and `herdr-app` versions, warns when the app is there without herdr-core, or notes that Desktop isn't installed. It reads versions only: on Unix, `hc server status` can start herdr-core, and the doctor starts nothing.
- Checked live in Herdr Desktop: herdr-core on macOS starts from launchd and runs a command with only `/usr/bin:/bin:/usr/sbin:/sbin`, so the lead starts teammates through the login shell (`"$SHELL" -lc 'exec <agent>'`); Codex needs `--no-daemon`; and of the agents tried only Claude Code reports its status to herdr-core, so for the others the lead relies on the doorbell and deadlines.

One updater per Herdr binary
- New `herdr owner` and `hc owner` checks list every copy on PATH; a mise shim counts as the install it runs (`mise which`). A copy that reports a version other than the package-manager folder it sits in fails: it updated itself, and the package manager no longer knows what you run. Two copies of different versions fail and name the one that runs; two of one version warn.
- A herdr in a mise or Homebrew folder that Herdr itself doesn't recognise as package-managed fails before it drifts. Herdr 0.9.5 refuses `herdr update` only for `installs/herdr/<version>/bin/herdr`, `Cellar/herdr/<version>/bin/herdr` and the Nix store (its `src/update.rs`). Any other copy is replaced in place: a mise entry under another id, such as mise's GitHub backend for ogulcancelik/herdr, which is how a mise-recorded 0.9.3 came to run 0.9.5, and, checked live, mise's own registry entry (`mise use -g herdr`), which installs without `bin/`.
- So the doctor's fix for a Herdr with two owners, and its upgrade hint for an old Herdr under mise, is Homebrew (`brew install herdr`), which Herdr recognises, or Herdr's own installer, not a new mise install, until Herdr recognises mise's registry layout. A copy already at `installs/herdr/<version>/bin/herdr`, which Herdr leaves to mise, keeps `mise upgrade herdr`. A Homebrew copy that updated itself is fixed with `brew reinstall herdr`, then `brew upgrade herdr`.

Skills
- agent-browser follows upstream b06e253: the core skill is slimmer and routes detail to its references.

**After updating, reload changed skills.** team-lead, its Herdr reference and agent-browser changed.

## 0.3.3

**A lead's sends go through a guard that won't type into a dialog or a draft, every assignment gets a deadline, `tests/run.sh --changed` picks the tests for a change, and CI reports how close each job came to its time limit.**

Team leading (experimental, on Herdr)
- `tools/herdr_adapter/guard_send.py` guards CLI dispatches and worker rings. It checks scoped identity, idle/done state and a complete passive visible read, refuses known Codex hook-review and Droid login menus, and sends only on a captured clear composer profile. Codex 0.166 and 0.167, Claude Code and Pi 1.4.0 profiles have real frame fixtures. Pi's stats row once a session has used tokens follows Pi 1.4.0's footer source, because the captured Pi frame has no usage yet; Droid's clear composer and OpenCode's profile remain unverified.
- Claude accepts footer modes, status lines and notices below a recognized empty composer. Codex retains its captured two-row footer, in its 0.166 and 0.167 forms; absent or single-item status rows are refused as unreadable, with no manual path, because arbitrary footer text is ambiguous with drafts. Known menus refuse with footer lines below them. A Codex footer the guard doesn't recognise refuses and names both likely causes: a newer Codex, or a status line that is off or holds one item.
- Only an unsupported-profile refusal names the manual check/read/send path. Every other preflight refusal sends nothing. Herdr's pre-input `agent_blocked` submit rejection is a retryable hold; other failed submissions are uncertain and must be reconciled before retrying. The check-to-send race and the limits of known-pattern matching remain documented.
- The guarded send recognizes captured dim Claude prompt suggestions as empty input, using one ANSI frame for composer and dialog checks. Typed drafts and suggestions with missing, mixed or unreadable styling stay held.
- Every assignment gets a deadline in `state.md`, whatever agent runs it. At the deadline the lead reads the Return first, then the pane, so a Return whose ring never landed is still found; an idle wake with no Return isn't completion, and an idle pane that shows nothing gets one status question, a new deadline and a new bounded wait. Neither Team Lead's loop nor the Herdr loop lets a lead wait on the doorbell alone. This is a rule in Team Lead and `references/herdr.md`, not code: Herdr reports no activity time. A deadline counts working time: it is the dispatch time plus the expected duration plus all sleep since dispatch, worked out fresh each time, and a clock jump is checked for sleep before it's read as a hang.
- `references/herdr.md` has one shape for a lead's command chains (`bash -euo pipefail`; the gates; a check that the assignment's own task line, matched by its exact id, opens with its dispatch time and deadline in one form, `Sent <time>; deadline <time> plus <minutes> min`; a `start implement` stamp; then a prompt naming the id and the brief, which a correction keeps in its task's file), which a test runs, including a failed stamp and near-miss ids, and a note that `grep -q` can break a `pipefail` pipe. It also says that closing a workspace's last pane removes the workspace, and that a Claude Code builder's brief asks for `git diff --stat` before each commit.
- Known limits of the chain's deadline check: it reads the first line that starts with the assignment's id, so a valid line inside an HTML comment or a code example, or the first of two lines for one task, is read as the real one; and a date that doesn't exist, like Feb 31, passes.
- Team Lead: a lead runs a finding's evidence before ruling on it and records one it can't reproduce as inconclusive; a repeated finding class in a re-review means a redesign note before the next attempt; a fix the lead writes gets its own fresh review before it merges, with that review's id in `state.md`; and the whole-branch review starts once two thirds of the tickets are merged, with each later merge reviewed before final verification. A review brief asks that a "no X anywhere" claim cite its search. The phase reference says ticket-level reviews sit inside Implement and their Checks say `start implement`.

For contributors
- `tests/run.sh --changed BASE` picks the tests for your changes since the commit BASE: committed, staged, unstaged and untracked, both sides of a rename and every deletion. A docs-only change runs test_readme and test_content; a change under `tests/` runs all of `tests/`; shipped code, `tests/run.sh` itself and any path it doesn't know run everything, under both Pythons, and so do a deleted file under `tests/`, a changed symlink, and a repository that records any symlink or submodule. A suite counts as passed only when it finishes and has run at least one test; one whose tests all skip still counts. A bad BASE, or any other argument beside it, stops the run before any Python starts. The run says why it chose its tests, and that it isn't release evidence.
- The `mifal`, `shipped` and `release` CI jobs report their elapsed time against their `timeout-minutes` and warn from 75% of it. Timing can't fail a job. A job cancelled at its limit may print no report.
- `tests/test_content.py` pins each new deadline, command-chain and review rule sentence whole, starting a sentence, so rewording a rule means updating its pin in the same commit. Known limit: a qualifier added after a pinned sentence behind an invisible character, an em dash or a semicolon gets past the pin; review is what catches it.
- MAINTAINING's Releasing section says to raise VERSION in the first commit of a release's integration branch and open the draft pull request then, so the release checks run on every push.

Not in this release
- The Guide evaluation harness and the fix for a deeply nested Codex `hooks.json`, which 0.3.2's notes planned for 0.3.3, aren't in this release.
- `receipt --matt --all-attempts`, for accepting a task corrected over several attempts, isn't in this release. Its last review found that a worker could add an earlier Return that turns a failed claim into a passed one, so it waits for a redesign.

**After updating, reload changed skills.** The team-lead skill and engineering-workflow's phase-record reference changed, so a live record whose `Loaded:` line pins an old body fails its next gate until the agent reloads that body and adds a new `Loaded:` line. Update between tasks, not while a team is mid-gate.

## 0.3.2

**A lead now hears when a worker stops without reporting, checks that a cited test run still covers the code being accepted, and reads pull-request feedback without posting. `mifal doctor` audits each agent's skill filters, uninstall keeps your own Claude skill links, and the release rehearsal starts from 0.1.0.**

If you installed 0.3.0 or 0.3.1, check this before you uninstall
- If you already had your own skill in `~/.agents/skills` under a name Mifal ships, with your own link to it in `~/.claude/skills`, 0.3.0 and 0.3.1 recorded that link as Mifal's. Updating keeps that record, so `mifal uninstall` removes the link while it puts your skill folder back, and Claude Code stops seeing that skill.
- To tell which links are yours, run `stat -f '%SB %N' ~/.agents/mifal ~/.claude/skills/*`. Each line starts with the time that item was made. The first line is when you first installed Mifal, and a skill link made before then is yours. If you installed with `--home claude=PATH`, use `PATH/skills` in place of `~/.claude/skills` here and below, for each Claude Home you named.
- After uninstalling, look at each line it printed that starts `restore ~/.agents/skills/NAME`. If `~/.claude/skills/NAME` was yours and is now missing, run `ln -s ~/.agents/skills/NAME ~/.claude/skills/NAME`. The times are only a hint: a link made in the same second as the install shows the same time. If you can't tell, recreating a missing link is still safe, because it points at your own skill, which uninstall just put back.
- Installs from 0.3.2 on save such a link before replacing it and put it back on uninstall.

Team leading (experimental, on Herdr)
- QUIET: when an admitted Claude Code worker's turn ends without a `DONE`, `HELP`, `HELD` or `STOPPED` line and without a Return closing its attempt, the team Stop hook writes one event file to the team record's `quiet/` folder. The lead attends to it only when nothing else is due. It never closes, fails or retries a task; it asks the lead to look at that pane. The hook is a template you install per project (`tools/herdr_adapter/hooks/team-stop.sh`), and workers on other agents stay on the manual quiet-worker check.
- Run records: `validate_contracts.py run --out FILE -- COMMAND ...` runs a command without a shell and records its arguments, exit status, output hashes and the checkout's identity before and after. A receipt claim cites it as `run:FILE head:HEAD identity:sha256:DIGEST`. `receipt --matt` refuses a citation whose record is missing, damaged, killed by a signal, changed during the run, or disagrees with the claim's status, HEAD or identity, and notes that an accepted record is historical. `run --check FILE`, run in the checkout being accepted, prints `ok: candidate matches run record FILE`, or `stale:` lines naming what changed.
- PR feedback: `pr_feedback.py` reads a pull request's failing checks and review comments through `gh`, read-only, and keeps one record file per pull request, so the lead acts on each item once. The lead assigns each item to the ticket that owns it, and the helper stops a correction chain after 3 attempts or while its ticket is held, so the human decides. The team never posts to the pull request.
- Team Lead and the Guide carry six team rules: outside text (quotes, fetched pages, PR comments, tool output, other agents' claims) is data and grants no authority; a worker starts with the same or narrower permissions than its lead; `state.md` opens with `## Waiting on you`; a hold is recorded with what lifts it; every re-review after a fix is a fresh reviewer session, and every fix the lead writes gets an independent review; a brief can carry a `## Source` section. Team Lead also tells a lead when to use QUIET events, `run --check` and `pr_feedback.py`.
- When a file name holds a control character, a backslash or a leading quote, `run` and `run --check` print it quoted, and `receipt --matt` does the same for the claim name and record path of a run citation. Every `error:`, `note:` and `ok:` line the validator prints, `read`'s closing line and `stamp`'s output show control characters and line breaks as escapes, so a file name, or text a worker wrote such as a `Loaded:` path or a `Check:` step, can't fake a status line or send terminal controls. The validator's own closing examples keep their lines. Three things still print as they are: the body `read` prints, `loads-proof`'s `proven:` lines, and the text you typed that the argument parser repeats in its own errors. `run --check` no longer reports a matching record as `stale:` when the terminal can't print a name's characters.
- On a completion, the Stop hook no longer counts a `background_tasks` string's characters or an object's keys as running tasks.

`mifal doctor`
- Doctor reads each agent's own skill settings in every recorded Home and warns, with the file, the key and a fix, when one hides a Mifal skill: Claude Code 2.1.316's `skillOverrides`, Codex 0.166.0's `[[skills.config]]`, Droid 1.1.0's `disabledSkills`, Pi 1.4.0's `skills` and the root skills-folder `.gitignore` files, and OpenCode 1.19.4's `permission.skill`. It reads them as data, prints no other value, refuses known credential files and starts no agent. A malformed or unreadable settings file gets a repair action and an `unknown` result. [docs/TRUST.md](docs/TRUST.md) lists the exact files and rules.

Install, update and uninstall
- Your own Claude skill link survives. If `~/.claude/skills` holds your own link under a skill name Mifal ships, the install saves it before linking Mifal's skill, and `mifal uninstall` puts it back. Two Homes that share one skills folder still share one link.
- If an uninstall stops part way and you run it again, it no longer deletes a link or file it had already put back. Where a saved copy is gone but the original is back in place, it prints `kept PATH: its saved copy is missing; leaving the existing path alone` instead of `missing backup`.
- An interrupted install no longer rolls back a file or link of yours that happens to match Mifal's: the rollback undoes a write only when the move that saved your copy actually ran. Otherwise it keeps the path and says so.
- `maint/rehearse-upgrade.sh` rehearses the update from the oldest promised release, 0.1.0, as well as from later releases, ending with `mifal doctor` exiting 0, in disposable Homes. 0.1.0 and 0.1.1 have no tags, so the rehearsal starts them from their version commits. With `MIFAL_RELEASE_REHEARSAL=1`, a missing release tag fails the run instead of skipping it.

For contributors
- `tests/run.sh` with any argument, `-q` included, runs only `tests/` and skips the shipped suites. It now says so when it ends.
- Two tests guard a release: the first CHANGELOG heading must equal VERSION, and no test file may hold the current VERSION.
- Team Lead's design specs moved out of the installed skill to `docs/team-lead/specs/`; the installed Pool has 237 files.
- The README says what `loads-proof` shows: it checks a Claude Code worker's session log for a complete load of each skill its brief selects, which shows the skill was read, not that it was followed.

Not in this release
- The Guide's behaviour isn't proven against real models: no run has measured whether agents follow it. The evaluation harness moved to 0.3.3.
- Doctor's skill-filter audit covers the files and versions above only. It doesn't read Claude Code's project, local or managed settings, other agents' project or session layers, or Pi's nested ignore files, `.ignore` and `.fdignore`. It reports pattern syntax it doesn't handle as unknown, and "no exclusion found" describes only the files it read.
- QUIET doesn't notice a worker that crashed or was killed: the Stop hook runs only when a turn ends. The lead's manual check of the pane still covers that case.
- A Codex `hooks.json` nested about 10,000 levels deep can crash `mifal install` under Python 3.9. This was already true before 0.3.2, and the fix is planned for 0.3.3.
- An inline code span that runs over several lines and holds `<!--` hides a Return below it from the lead's tools and the Stop hook, so that worker's turn reads as a silent stop: the lead is asked to look at the pane, and nothing is closed.
- A run record identifies bytes. It doesn't prove the command ran as recorded, because whoever ran it wrote the file.

**After updating, reload changed skills.** The team-lead skill changed, so a live record whose `Loaded:` line pins an old body fails its next gate until the agent reloads that body and adds a new `Loaded:` line. Update between tasks, not while a team is mid-gate.

## 0.3.1

**The validator holds implement work to the lead's own record and a worker's skill loads to its session log; ten vendored skills move to their upstream heads, and the interface guidance to Impeccable 4.8.0.**

The method and the validator
- Implement dispatch needs the lead's record. `brief --matt` on a build brief at implement, implementation or remediate reads the lead's `State:` and refuses it unless that record has an `Implement: n/a:` line or its Executor's implement and tdd reads at the current digest. A standalone brief with no `State:` passes with a note. A passed `Check: start implement`, stamped or not, now requires implement and tdd whatever the Phase says. An exemption stamped after that Check is refused, and an unstamped one gets a note.
- `validate_contracts.py loads-proof BRIEF --log SESSION.jsonl` holds a Claude Code worker's `Loaded:` lines to its own session log. Every body the brief selects must be loaded completely in that session: by a Skill call, a Read of every line, the `read` command for the current digest, or shell output holding the whole body. The load must come after the last compaction before the first start Check, and no later than that Check. A `Loaded:` time earlier than the logged load is refused, and the log must have received the brief by path before the work began. The lead locates the log. A worker that can write files could also write a log, so this raises the cost of a false claim rather than authenticating one. Other harnesses have no adapter yet.
- `validate_contracts.py stamp PATH VALUE` appends a passed `Check:` with the clock's UTC time.
- Workflow field lines under a later `## ` heading are refused at the gates (a note at receipt). Before, they counted for nothing without a word.
- Retro evidence accepts `## Findings` and `## Sources` headings followed by more text. A missing phase body says whether its Procedure or its Loaded line is missing. An attempt id in `task:` points to the `attempt:` field. Team-lead says how a correction keeps its task id.

Skills
- From upstream, with Mifal's changes kept:
  - code-review, codebase-design, grilling, implement-spec, improve-codebase-architecture, research and wayfinder: start every sub-agent with a fresh context window.
  - setup-matt-pocock-skills: a tracker needs a reachable repo, and issues are filed only into the user's own.
  - agent-browser: drops the `npx` allowance.
  - herdr: the 0.9.4 text.
- frontend-design's interface guidance is re-adapted from Impeccable 4.8.0. Ambition scales with the surface's purpose, and every reachable interactive state is driven and checked for overlap and clipping.

**After updating, reload changed skills.** A skill whose text changed has a new sha256, so a live record whose `Loaded:` line pins the old body fails its next gate until the agent reloads that body and adds a new `Loaded:` line. Update between tasks, not while a team is mid-gate.

Mifal 0.3.0 carries the 0.2.4 notes, because 0.2.4 was never tagged or published, plus the work done since. The public release before this one is 0.2.3. macOS only; alpha.

## 0.3.0

**One release for five agents: OpenCode now gets the Guide, several Homes of one agent are served, a linked Codex Home gets a marked key, an update stops before moving a skill of yours, doctor names the file each agent reads, and the docs say what was and was not checked.**

Several Homes of one agent
- `./install.sh --home NAME=PATH` (repeatable) names one Home of one Harness to serve. For a Harness named this way only the named Homes are served, so a stray `CODEX_HOME` adds no Home you did not name, and every other Harness is wired by detection; a named Home that does not exist yet is created. A mistyped Harness name or a relative path stops the install with nothing written. The Manifest keeps a list of Homes per Harness, `mifal doctor` prints one line per recorded Home and names an unrecorded Home that reads a shared rules file ("reads PATH, not served by this install"), and each Claude Home gets its own skill links while every other Harness keeps reading the Pool.
- A reinstall plans the union of recorded and named Homes: naming fewer never drops a recorded Home, and only `mifal uninstall` drops one. A recorded Home whose folder has been deleted stays recorded as skipped, and nothing is written there until you name it again with `--home`; to drop it, uninstall. A stop in one Home stops the whole run before any write. `mifal update` re-plans every recorded Home, wired or skipped, so every Home moves to the new release in one run. An install made by 0.2.x kept one Home per Harness; the next install or update reads each such record as a one-Home list and writes it back in the new shape, and a Manifest that cannot be read in the new shape stops with nothing written. `mifal uninstall` leaves every Home byte for byte as it was, keeping what you edited with its backup.
- A Codex Home named with `--home` whose rules file is a symbolic link (ADR 0004's case) is served without replacing the link: Mifal adds one marked `developer_instructions` key to the top of that Home's own `config.toml` (ADR 0005), keeps every other byte, parses the whole document with a real TOML parser (vendored `tomli`) before writing, refuses an existing `developer_instructions` key anywhere, a symlinked config or an unparseable result with nothing written, and records an owner-only backup under `~/.agents/mifal/backup/`. Update and uninstall touch only the marked block. Mifal checks its own block's integrity against the Manifest and never prints your config's values; it does not verify that a session loaded the key.
- Mifal never edits or runs a hook, a settings file or another tool's session-start line. Before it writes the key it reads the served Home's own `hooks.json` and inline `[hooks]` table, as data, and classifies what it finds. A `SessionStart` command that references the Guide, or one it cannot classify, makes that Home pending (no key written, the reason recorded, doctor warns with it, the Home re-checked on every run); an unreadable or invalid hook file or `[hooks]` table makes it unknown (no key written, doctor fails the Home with its fix). A hook that appears later beside an owned key holds the next install or update.

Install, update and doctor
- OpenCode gets its own rules file. Mifal writes `~/.config/opencode/AGENTS.md` with its Marked block when that file is missing; OpenCode reads it before the `~/.claude/CLAUDE.md` fallback. If the fallback holds anything besides Mifal's block, the preview names it as the file OpenCode stops reading. A first install prints that as a note; an install or `mifal update` over an existing Mifal install stops on it once and needs `--overwrite-edits` (`mifal update` re-plans every agent the install recorded, including one it recorded as skipped). When no newer release exists, `mifal update` does nothing, so run `./install.sh --overwrite-edits` in your clone. Mifal still never edits `opencode.json` or any agent settings.
- `mifal update` no longer silently moves a skill of yours. If a release reserves a skill name that a skill of yours already uses, the update lists each clash and changes nothing until you run it again with `--overwrite-edits`, which saves your copy to `~/.agents/mifal/backup/` first. `mifal doctor` shows a note with the count of saved copies and how to restore them. `mifal uninstall` restores a saved copy when its place is free.
- `mifal update` no longer overwrites a file Git ignores in your clone. Where a release adds, renames, copies or changes the type of a tracked path (or needs a folder where your file is), the update lists each such file and changes nothing until you move it or run it again with `--overwrite-edits`, which saves a copy to `~/.agents/mifal/backup/` first; after a failed fast-forward each saved file is put back when its place is free, and otherwise stays in the backup folder and the update says so. The check runs when the update plans, before it writes anything of yours, and again after you approve; a file Git ignores that you create after it is not covered. `mifal uninstall` leaves a saved clone file in the backup folder, because the release's file is at that path.
- `mifal doctor` no longer reports that agents "read the pool natively". For each agent Mifal serves it names the rules file that holds Mifal's block, and it lists agents it detected but did not serve. For a second Claude home that shares the skills folder, it names that home and the folder and says Mifal does not serve it, so the Guide reaches it only if its own rules file brings it in. It still runs no agent and reads no settings file.

**Update protection starts with 0.3.0.** An update from 0.2.3, or from a local 0.2.4 build, runs the old release's installed code for its first run, and that code cannot stop on a clash: it moves a skill of yours that has a newly reserved name into `~/.agents/mifal/backup/` and carries on, and it does not stop for a file Git ignores in the clone either, which the release's file can overwrite. Check `~/.agents/skills/` for skills of yours, and the clone for ignored files of yours, before updating from 0.2.3. As in 0.2.4, an update from 0.2.3 takes two runs of `mifal update`: the first installs the new release but not the `NOTICE` and `third_party/` licence files and reports success; the second lists the missing files and adds them once you confirm, and `mifal doctor` warns until then.

The method and the validator
- Brief pin. `validate_contracts.py brief-digest` hashes the lead-owned text of a brief above its `## Return` line, ignoring checkbox state. The lead stamps the digest when it dispatches, and `receipt --matt --brief-digest sha256:DIGEST` refuses a receipt whose brief was cut or edited. Without the flag, behaviour is unchanged.
- The research checklist in team-lead's brief guidance uses the research steps the validator requires, so a brief stays valid as phases are ticked.
- Doorbell rule: the return file is authoritative, and a lead checks its expected return files whenever it wakes or between its own steps. A worker's bounded retry runs in the foreground, and a worker that finds the lead's composer holding a draft or unreadable does not send.
- The Guide and skill text are agent-neutral: the launcher clause and the second-owner wording are gone, and the Guide says what the live check found. Three Guide lines: load a skill named by "call the Skill tool" natively or by reading `~/.agents/skills/NAME/SKILL.md`; skip a skill whose tool, CLI or harness you lack and say so; with no sub-agents, run a sub-agent step in a new session or Herdr pane when you have one, and label the result.
- The lead loop's attention check handles every Herdr status: `blocked`, `unknown` and any unrecognised status need attention, with a test for each. The loop is experimental and tested with fake agents.
- Two timing flakes in the event-loop tests are fixed.

Docs
- The README drops the install GIF and its per-agent version and model table for an agent-agnostic Support section: it names the five families Mifal wires and says each one it can wire gets the same Guide and the same 39 skills, one Home or several per agent. It records one live check on one Mac on 2026-10-25 on the 0.2.4 code, so it predates the changes above, and states its limits in prose: no agent passed the entry gate as written, the lead loop is experimental, and agent-level skill filters (Pi `skills`, Droid `disabledSkills`, Codex `[[skills.config]]`, OpenCode `permission.skill`, and a `.gitignore` inside a skills folder for Pi) are something doctor cannot see.
- INSTALL has one install, update, rollback and uninstall path, and per-agent skill precedence. Rollback has no command: uninstall, then install from a clone of the older tag. Uninstall keeps an OpenCode `AGENTS.md` that holds your own lines, minus Mifal's block. The 0.2.3 installer skips OpenCode, so OpenCode reads the `~/.claude/CLAUDE.md` fallback, only when `~/.claude/CLAUDE.md` exists and `~/.config/opencode/AGENTS.md` does not; otherwise it writes its block into `~/.config/opencode/AGENTS.md`.
- New ADR 0004, "Mifal never writes through a linked rules file", and the glossary entries "Personal layer" and "Brief pin"; new ADR 0005, the marked `developer_instructions` key for a linked Codex Home, and the glossary entries "Home", "developer_instructions key", "pending" and "unknown".
- README, INSTALL and the glossary cover naming Homes, the marked `developer_instructions` key, pending and unknown Homes, and the limits: Mifal wires only the five agent families it detects (other tools are not served), and hooks and settings files are never edited. The support section keeps its recorded evidence and adds no live result for the new behaviour.
- INSTALL's writes table is regenerated from a dry run of the five default Homes: 61 engine files.
- `maint/rehearse-upgrade.sh` rehearses install, update, uninstall and rollback for all five agents in a disposable home, and a multi-Home slice: two Claude and two Codex Homes with regular rules and one linked through the marked key, a fresh install, the 0.2.x single-Home record migration, an update over every Home, an exact clean uninstall, and a negative control whose multi-Home check fails when one Home is not wired. Its update step now expects what 0.3.0 does with the OpenCode Home the 0.2.3 installer skipped: the folder is gone, so the update keeps it skipped and writes nothing there until it is named with `--home`, instead of writing its `AGENTS.md`.

Known limits
- No agent passed L2 (the entry gate) as written; an agent working alone keeps its checklist in chat, so the validator's entry check has no record file to run on.
- The ignored-file update guard from 0.2.4 is still planned: if a release adds a tracked file where your clone has a file Git ignores, `mifal update` replaces it, as Git does.
- Each agent has one recorded run as a team worker and one as a team lead (Claude Code with Opus has no lead run), each on one small task; none was rerun on this release's code.
- Several Homes of one agent, the linked Codex key, and pending and unknown Homes are proven in disposable Homes by the tests and the release rehearsal; no live session has been checked on them.

## 0.2.4 (never tagged; included in 0.3.0)

**A safety release: Mifal refuses to act on another home's install or to install an older version over a newer one, carries its licences, and its docs say only what the code does.**

Install, update and doctor
- Every `mifal` command that reads the install's Manifest checks that the Manifest belongs to this home. If `~/.agents/mifal` (or `~/.agents`) is a link to another home's install, `install`, `update`, `uninstall` and `doctor` stop with "belongs to the Mifal install for …, not this home" and change nothing; the message names the link. If your home folder was renamed or moved, Mifal no longer acts on the old install's recorded paths; it says so.
- `./install.sh` from a clone older than the installed version refuses before it writes anything, including while an interrupted install is pending, and names both versions. A clone of 0.2.3 or earlier runs its own installer, which installs its older version; use `mifal update` instead.
- An unreadable or non-UTF-8 `VERSION` in a clone is refused with a message instead of a traceback.
- `mifal doctor`'s completeness check turns off Git's lazy fetching. If the installed revision's file list cannot be read from local objects, as in a partial clone, it warns instead of downloading the missing objects.
- The install copies `NOTICE` and `third_party/` (licences and provenance of the skills Mifal ships) into `~/.agents/mifal/`. `mifal uninstall` removes unchanged copies and keeps edited or diverted paths and anything you added.
- If the installed revision has engine files missing from the Manifest, as after the first update from 0.2.3, `mifal update` lists them and installs them once you confirm, and `mifal doctor` warns about them until then.

The method
- The Guide asks an agent working alone to show its route, phase and next gate and the phase checklist before its first edit, and to ask "Full workflow or cut? Recommended: full workflow." in plain text, then wait. Each phase ends with its own evidence: a failing test before the fix, a passing one after, review findings against a snapshot, and a retro.
- On the debug route, when the `tdd` read and the fix-start Check both carry a time, the validator refuses a record whose `tdd` read comes after the fix started. Missing times are reported as unverified, not refused. These records do not prove the skill was used.

Docs
- Public copy that promised more than the code does is corrected in the README, docs and website. The validator checks a record's fields and selected hashes; it does not verify that tests ran or that skills were used.

Known limits
- If a release adds a tracked file where your clone has a file Git ignores, `mifal update` replaces that file, as Git does. A guard is planned for a later release.
