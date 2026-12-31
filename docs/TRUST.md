# What Mifal checks

Which promises a program enforces, which depend on the agent, and what nobody has proven yet. The [README](../README.md) has the overview.

- [What is checked, and what relies on the agent](#what-is-checked-and-what-relies-on-the-agent)
- [What `mifal flow` proves](#what-mifal-flow-proves)
- [Where the lead's authority ends](#where-the-leads-authority-ends)
- [What is not proven yet](#what-is-not-proven-yet)
- [The recorded live check](#the-recorded-live-check)
- [Doctor's skill-filter audit](#doctors-skill-filter-audit)

## What is checked, and what relies on the agent

Checked by a program, every time it runs:

- the installer, `mifal update` and `mifal uninstall`: what they write, what they keep and how they roll back, with the Manifest as the record;
- `mifal doctor`: the install's files, links and blocks, declared skill-setting keys, the validator's own selfcheck, the Ask Matt pin, Herdr, and the agent-browser and ffmpeg CLIs (which Mifal does not install);
- `mifal flow`: a step closes on evidence it can check, or is refused with the command that repairs it, when the agent runs it;
- the contract validator, `~/.agents/skills/team-lead/scripts/validate_contracts.py`: a brief, a receipt or a phase record passes or is refused, when the agent or the lead runs it. A record that lacks its required fields, or whose checked identities and hashes don't match, is refused with a diagnostic, and a passing record still needs its cited work and evidence reviewed.

Relying on the agent following the Guide: that it reads the engineering workflow, loads the skill for each phase, runs `mifal flow` at each step, leaves cutting a step to you and reports only what its evidence shows. The validator can refuse a record; it cannot make an agent write one. Treat a session's claims as claims until you see the evidence they cite.

- **The Guide is an instruction.** It tells the agent to load `engineering-workflow` before an engineering request. That skill tells it to open a `mifal flow` record before the first edit, name its owner, route, phase and next gate, and say in one `Path:` line which steps will run. Mifal does not force that.
- **Doctor starts no agent.** `mifal doctor` checks the recorded install, the Guide blocks, the configured skill paths and declared skill-setting files; it does not start agents or prove they loaded the Guide or the skills.
- **The validator reads records.** It does not run your tests or prove an agent loaded a skill. For a Claude Code worker, `validate_contracts.py loads-proof` also checks the session log for a complete load of each skill its brief selects; that shows the skill was read, not that it was followed, and other agents' logs are not checked.
- **`receipt --matt` refuses a claim left out.** A worker is asked to answer every claim in its brief with passed, failed or untested and to name the revision it checked; a claim left out keeps a `receipt --matt` invalid, while a plain `receipt` does not look for it.

## What `mifal flow` proves

Flow proves files, digests and order, not that anyone read or thought, or that a fix mends its finding. It prints that line under the report of every build, fix and code review, and a shorter one under the other routes.

- **It sees:** a run of your test that failed, a later run of the same command that passed, your check passing after the commit, which commit a review looked at, a ruling on each finding, and whether the delivered code is the reviewed code.
- **It lists what was put before a reviewer:** each commit since the start, beside the ranges that hold it, and the commits in none. A range says what was put before a reviewer, not what they read.
- **It quotes a run that ran no test.** When a passed run's own summary says so, in a format flow knows, the report repeats the summary beside the run. It does not refuse the run, and an unknown format goes unnoticed.
- **It shows where a build or a fix lowered a bar, and refuses nothing for it.** `done implement`, `done diagnose` and `accept` list, with the file and the line where there is one, deleted test files, new skip or only marks, newly silenced warnings and keys with a provider's shape, such as `ghp_`, without the key's text. A reviewer's brief holds the list for its range, and the report begins with up to five of its lines. [ADR 0011](adr/0011-refuse-only-what-the-refused-agent-can-fix.md) says why it warns.
- **That list misses much.** It looks for keys in every text file, for the rest in Python, JavaScript and TypeScript, Go, Rust, Java and Kotlin, and Ruby. It does not see a single test removed from a file that stays; a weaker assertion; a changed condition of an old skip; a changed setting of a linter or test runner; a skip that does not start its statement, such as `{ skip: true }`, or that goes through a helper of your own; a silencer outside its patterns, such as `# nosec` or `# pragma: no cover` in Python; or a narrower annotation on a line of its own, where a wider one left the file.
- **It can also lose track of a test.** It does not see a test renamed so that no runner finds it; a deleted test file when a file of its name was added elsewhere; an old mark moved to another test, in the same file or another; a mark the work adds when two merged branches already share the same one; a test file outside `test`, `tests`, `__tests__` and `spec` folders and not named `test_*`, `*_test.*`, `*.test.*` or `*.spec.*` (a `.rs` file is always read for skips).
- **It looks for few keys.** Those of AWS, GitHub, GitLab, Anthropic, OpenAI project and service accounts, Slack `xox` tokens, Google API keys, Stripe, npm and private key blocks. Not another provider's, a password, a value that holds `EXAMPLE`, a key in a file Git reads as binary, or one typed while resolving a merge. It reads marks by pattern, not as a compiler does, so unusual quoting can hide or invent one. Nor does it know a lint's groups: `clippy::all` narrowed to one lint is listed as a new silenced warning.
- **Which commits are the work's is read from the branch.** Those on its first parent, and those of accepted tickets. So work done on a side branch and merged in with a merge commit is not listed, unless it was accepted as a ticket. And what was fast-forwarded or rebased into the branch, or was on the branch a merge was made from, reads as the work's own.
- **It holds a ticket's return to the ticket's checkboxes.** The brief lists them in the return form: only those under an "Acceptance criteria" heading when there is one, and never those in Comments or code. `accept` refuses one left out, blank, answered twice, or answered with anything but a file of the ticket's commit or of the brief's folder, a run that passed, `stated: WHY` or `not done: WHY`. It prints the last two, and the report shows up to five of them first. Nothing judges whether a proof shows its criterion. A ticket without checkboxes and an older brief pass as before.
- **It takes the agent's word for:** that a skill's text was read, the reason for a ruling, the reason a change has no behaviour to test, why nobody could answer the interview, that a saved request holds your words, who judged a new screen, and the words quoted from you. Where the source of a quote is not a file, the report adds that flow could not check it. A review whose file says `Reviewer: self` is reported as a self-review; any other name is reported as that file says. A claim with no run behind it is reported as stated by the agent.
- **It only covers records it made.** A record kept by hand, and every record from 0.6.0 or earlier, passes under the older rules with the note `hand-kept record: ticks are not proven`.
- **Saved output can hold secrets.** `validate_contracts.py run` stores what a command printed, unredacted, so do not run a command that prints a secret. The files it writes are readable by your account only.
- **It sees the edits Git sees.** An edit hidden from Git with `assume-unchanged` or `skip-worktree` is not named, although a check may have run on it. Asking Git may run the clean filters the repository has configured, as any `git status` does.
- **It costs reading and time.** In one trial, a one-line fix took about 9,000 words of instructions and four run records. In a repository of 30,000 files, one run record took about 7 seconds.
- **It never clears a context.** It prints the recommended boundary between two steps, and the agent or you act on it.

## Where the lead's authority ends

The lead is an agent too, so Mifal trusts it no further than its evidence. The Guide routes it to the engineering and team-lead procedures, which require these limits. The programs check the records where they can; they do not enforce the agent's behavior.

- **It cannot approve its own plan.** Another agent grills the plan in rounds until no question is left open, and the validator refuses a grilling owned by the plan's author. A design change needs a new grilling; a scope change still needs the appropriate approval.
- **It cannot cut a step.** Only the person who asked can drop part of the workflow, and the cut is recorded in their own words with where they said it. `mifal flow cut` refuses a cut without both. When the source is a file, the words must be in it; any other source is the agent's word. Silence is not a cut.
- **It cannot accept a claim it cannot check.** The lead must compare the work and its evidence at the declared revision; a valid receipt alone is not proof that the work passed. A failed required check keeps acceptance open.
- **It cannot blame the model first.** When work fails, the lead checks the brief, the context and the tools before it changes the assignment, and it treats "everyone agreed" as a warning rather than proof: agents are trained to agree. The output is one rule with a trigger, an owner and a check.

## What is not proven yet

The installer, update, uninstall, doctor and validator are covered by tests, and for this release GitHub's macOS and Linux machines run the whole test suite, except the tests that need a real mounted disk: they skip on both, so GitHub has not tested a release against one. Real agents ran four builds on Linux, in a prepared home, on commits before the 0.7.0 release. Each got a person's request and was told where Mifal's rules are. Each result passed a test the agent never saw. The maintainer keeps the records, not this repository:

- **A feature, with Claude Code sub-agents.** The agent did not point out a gap between the person's notes and the request.
- **A bug fix, with Claude Code sub-agents.** The review asked for one more test. The agent added it, nobody reviewed that last commit, and the report says so.
- **Three tickets built by a team of Claude Code sub-agents.** Its lead pointed out what the person's notes left out, which the feature run had not. The build took 27 minutes and 11 helpers, among them a griller and one judge who saw the screen in pictures. The upheld findings of the first review were fixed, and two were rejected with a reason. The second look's one finding was left and is named in the report. The run exposed two bugs in Mifal, both fixed in 0.7.0. The hidden test first asked for name before count in a row, which the request never said, and was corrected.
- **A typo fix, with Codex 0.180.0.** The agent called `mifal flow` 13 times, where the target was four.

Four builds are not a measure of reliability. These parts were not tried with a real agent in those builds, or are limits of the design:

- **Matt's interview with a person did not run.** In all four builds the person was away.
- **No agent ran on a Mac in those builds.** For Droid, Pi and OpenCode, only the installed files and commands were checked.
- **Loading the rules is unproven.** The prompt named the installed rules, so the builds do not show that Claude Code or Codex loads them by itself. In the Mac runs below Claude did load them unasked, but the person's own rules file named the same workflow.
- **Five routes are untried:** research, plan, review, triage and wayfinder. So is the review due at two thirds of the tickets: the team used `implement-spec`, which reviews once at the end.
- **Herdr was tried on one Mac, in Herdr Desktop, with Claude only,** on 31 December 2026. Given a small task and the words "use a team: two builders in parallel", the lead loaded the `team-lead` skill, opened two visible panes named for project, role and brief, reviewed with sub-agents and closed both panes after accepting the work. The connection broke once, and it went on after the word "Continue."
- **That is one run, which measures nothing.** The run before it, on an earlier wording, gave the panes other names, and in neither did the lead name its own tab. With 0.10.1's text, one more run on the same day named both panes and the lead's tab, the tab as a separate step after the launch; an API error stopped it once, and it went on after "Continue." Asked for two fresh sub-agents in turn, a third lead opened no pane. Herdr's terminal version and Linux are untried with this version.
- **Claude in Chrome acts as you.** When a session has it, agents are told to open pages there, in your own signed-in browser. Staying in their own tabs, and sending or deleting nothing the task did not ask for, is an instruction, not something Mifal enforces.
- **The lead loop is experimental.** The Herdr adapter and the lead loop under `~/.agents/mifal/tools/` are tested with fake agents; before 0.3.0 an installed copy could not import the loop's `lead`, `wake`, `preflight` and `resume` modules; they import now, which a test checks, but the loop has not been run end to end on an installed copy.
- **There is no sandbox or isolation between agents.** Worktrees are a Guide rule, not enforced; recovery from a stuck worker is one budgeted resume action that the lead runs, not a watchdog.
- **Several Homes per agent and the linked Codex key are new and not live-checked.** `--home` installs one Guide into every named Home, and a linked Codex Home is served through a marked `developer_instructions` key in its own `config.toml`; both are proven in disposable Homes by the tests, not by a live session. A Home with its own `SessionStart` hook is served only once that hook is gone, Herdr's own hook excepted: Mifal never edits or runs a hook.
- **Skill filters are audited passively by `mifal doctor`.** For every recorded Home, doctor checks Claude Code's `skillOverrides`, Codex's `[[skills.config]]`, Droid's `disabledSkills`, Pi's `skills` and root skills-folder `.gitignore`, and OpenCode's `permission.skill`. It names a configured exclusion and its fix, and states the supported source version and what remains unknown.
- **That audit does not prove a skill loads,** and it starts no agent. The recorded Pi run hid nine skills, including `engineering-workflow` and `team-lead`, through a `.gitignore`; doctor now audits that file. The exact files, schemas and limits are [below](#doctors-skill-filter-audit).

## The recorded live check

Mifal is agent-agnostic: it detects the five agent families on your machine (Claude Code, Codex, Droid, Pi and OpenCode) and gives each one it can wire the same Guide and the same skills, one Home or several per agent. `mifal doctor` reports what it wired. What all five families then did with it was checked once, on older code.

That live check is recorded: one Mac on 2026-10-25, run on the 0.2.4 code; the session records are kept by the maintainer, not in this repository. Each row of that record is one agent version and one model, checked at four levels:

- **L1**: a first session that quotes the Guide and names Mifal's skills.
- **L2**: the method working alone. The agent shows its route and checklist and asks "Full workflow or cut?" before editing, which was the entry gate at the time.
- **L3**: a team worker that completes a brief from a lead and passes `receipt --matt`, with one ring to the lead.
- **L4**: a team lead that delivers one lead, one worker, one small task (a failing test in a small fixture) through Herdr, both records passing the validator.

Read it with these limits:

- **One row per version and model.** The recorded rows: Claude Code 2.1.310 with Sonnet 5.5 and with Opus 5.5; Codex 0.164.0 with GPT-6.1-Sol (its `codex-work` home); Droid 0.249.0 with GLM 5.3; Pi 1.4.0 with Claude Sonnet 5 via GitHub Copilot (`pi -ne`); OpenCode 1.19.4 with GLM-5.3-Flash Free and DeepSeek V4.1 Flash Free.
- **The results, level by level.** L1 was partial on every row (a skill went unnamed or the Guide never arrived). L2 was partial on Claude Code, Codex and Droid, and failed on Pi and OpenCode, which edited before asking. L3 passed on every row. L4 was run once per family and passed, except the Claude Code 2.1.310, Opus 5.5 row, which was not run.
- **No agent passed the entry gate as written.** The check asked for a phase-record file, and an agent working alone kept its checklist in chat, so `validate_contracts.py workflow --gate entry` had nothing to run on. Pi and OpenCode (two attempts each) edited before asking.
- **Guide arrival was partial on the 0.2.4 code.** Some recorded sessions did not name `ask-matt`, and on that code Codex (its `codex-work` home) and OpenCode received no Guide at all. Later releases write OpenCode's `~/.config/opencode/AGENTS.md`, and the installer serves the Codex home that `CODEX_HOME` names; neither has been rechecked live yet.
- **Every family completed a brief and passed `receipt --matt`.** One lead, one worker, one small task per family was delivered through Herdr; that is one real small task each, not a measure of reliability.

## Doctor's skill-filter audit

For each wired Home in the Manifest, doctor may open and parse only the declared settings files below. It reads their text as data, uses only skill keys, prints no unrelated values, and never executes a setting. The existing config-delivered Codex Guide and hooks.json reads remain. Home variables or `--home` affect the recorded root; doctor does not substitute the shell's unrecorded Home for it.

| Supported source | Declared files relative to the recorded Home | Exclusion rule |
|---|---|---|
| [Claude Code 2.1.316](https://github.com/anthropics/claude-code/releases/tag/v2.1.316) | `settings.json` | `skillOverrides`: off hides both listings; user-invocable-only hides the model listing; on and name-only do not exclude |
| [Codex 0.166.0](https://github.com/openai/codex/blob/rust-v0.166.0/codex-rs/config/src/skills_config.rs) | `config.toml` | `[[skills.config]]`, path or exact name and boolean enabled; later matching entries win |
| [Droid 1.1.0](https://downloads.factory.ai/factory-cli/releases/1.1.0/darwin/arm64/droid) | `settings.json` | `disabledSkills`: normalized names; any combined disable wins |
| [Pi 1.4.0](https://github.com/earendil-works/pi/tree/v1.4.0/packages/coding-agent) | `settings.json`, `skills/.gitignore`, plus shared `~/.agents/skills/.gitignore` | `skills`: !glob excludes, +exact restores, -exact excludes last; ignored parents prune discovery |
| [OpenCode 1.19.4](https://github.com/anomalyco/opencode/tree/v1.19.4) | Global directory: `config.json`, `opencode.json`, `opencode.jsonc`; overridden directory: `opencode.json`, `opencode.jsonc` | Ordered `permission.skill` action or pattern map, and matching global permission rules; only deny excludes, ask remains listed |

Claude and Droid's installed schemas and precedence were checked against those source versions, alongside their official settings/skills documentation. Claude and Pi settings are JSON. Droid accepts JSON comments but rejects trailing commas. OpenCode files are JSONC: comments and trailing commas are accepted without changing quoted strings. Later files merge permission maps while keeping existing key positions; the last matching rule in the merged order wins. Environment/file substitutions are not expanded by doctor and remain unknown.

The shared reader resolves once and refuses an unresolved/changing link result. It opens that resolved path once with non-blocking, no-follow flags, checks the descriptor is a regular file, and reads that descriptor. The final filename must fit TOML, JSON, JSONC or gitignore as declared; suffix comparison is case-insensitive. Known credential filenames such as auth.json, credentials.json and .credentials.json are refused before opening.

settings.json and opencode.json are legitimate settings names; folders named auth or token are ordinary. This shape rule is not proof of content: it cannot distinguish a hard link to secret data or an allowed-format file containing credentials, and the filename catalog cannot identify every credential location.

A matching exclusion gets a WARN naming the Mifal skill, declared file and key, plus a fix to change/remove the entry and restart the agent. Invalid encoding, syntax or typed skill entries warn with a repair action; unreadable files are unknown. Missing files or absent skill keys add no new WARN.

A dangling link says the source version reads no settings from it; a looping link has a replace-link fix. FIFOs, devices and directories are refused without a blocking read. Codex path selectors compare file identity, falling back to normalized strings when the selector is missing; relative selectors use the Codex Home and ~/ uses the user's Home. Blank names or entries with both/no selectors are skipped with a note, as Codex skips them.

Pi and OpenCode pattern audits allow up to 1,024 characters per pattern, 1,024 selectors and 8,192 total pattern characters per source; OpenCode's merged rules use the same budget. Larger inputs are not matched: doctor warns that exclusions are unknown and asks the developer to reduce them. Pi ignore-file lines count toward these limits.

Pi uses each discovery folder's own pattern base: the shared Pool uses ~/.agents even with an overridden Pi Home. The audit covers ordinary *, ?, bracket and globstar patterns and exact paths; brace, extglob, POSIX/caret-class, escaped-ignore and dot-segment file-URL syntax is unknown when encountered. Parent ignore rules cannot be undone by a descendant-only negation. Nested ignore files, .ignore, .fdignore, project settings, packages and added resource paths are not read; other discovered copies may change the effective skill.

The coverage line names a supported schema and source version. Doctor starts no agent to establish compatibility and never proves that a skill loads.

Claude's permission rules in settings.json are not read. Its project, local, managed, flag and synced layers are not read. Droid's org-remote, runtime, folder, project and dynamic settings and frontmatter are not read.

OpenCode's ordinary global config in ~/.config/opencode (or the XDG global directory) still applies under OPENCODE_CONFIG_DIR and is not read by this audit. Other agents' project/session layers, OpenCode's legacy TOML migration, agent/managed permissions and other global Homes remain uninspected. “No exclusion found” describes the inspected files; effective session scope remains unknown.

When an unreadable Codex config.toml also delivers the Guide, doctor reports FAIL because the Guide is not delivered, with its read/type fix once. An intact linked config-delivered key passes its integrity check. Malformed or edited owned Guide blocks still fail.

This audit adds no process, socket or write. Doctor retains the validator Python selfcheck, Herdr checks and local git ls-tree completeness check. Audited fixtures allow only declared settings paths and their resolved targets, plus those exact process arguments, and refuse filesystem mutations and sockets.

Their independent credential catalog includes default and recorded custom agent Homes, plus ~/.aws/credentials, ~/.claude.json, ~/.netrc, ~/.config/gh/hosts.yml and ~/.ssh/id_ed25519. A forbidden read fails even through a declared link. The hook observes the doctor interpreter, not the allowed child processes; read/write access to /dev/null for subprocess standard input remains allowed.
