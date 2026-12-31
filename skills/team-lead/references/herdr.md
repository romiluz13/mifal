# Leading a team through Herdr

Load the `herdr` skill when you need a command this page doesn't show, and trust the installed CLI's help over both.

First, check which Herdr you're inside. `HC_TERMINAL_ID` means Herdr Desktop, `HERDR_ENV=1` a herdr TUI pane. With both
set, the program nearest to your shell decides:

    p=$$; while [ $p -gt 1 ]; do ps -o comm= -p $p; p=$(($(ps -o ppid= -p $p))); done | grep -m1 -oE 'herdr(-core)?$'

- `herdr-core`: Herdr Desktop. Read [herdr-desktop](herdr-desktop.md) now too.
- `herdr`: a TUI pane.
- No output: ask the human.

If neither is set, say so and lead through another authorized channel. Don't drive a Herdr session from
outside it, except through `hc` after the user's yes (`herdr-core`).

## Know who's on the team

`herdr agent list` shows every team. Yours are those whose `workspace_id` is `$HERDR_WORKSPACE_ID` or a workspace the
agreement names; anything else isn't yours to onboard or message.

Record each teammate in `state.md`: name, `pane_id`, `agent` kind (Herdr's detection, not a model version) and
`agent_session.value` when present. Briefs, rings and the record all use names, so give every team pane a short, stable
one (`herdr agent rename <pane> <name>`), note it in `agreement.md`, and name your own pane, `$HERDR_PANE_ID`, so
workers can reach you. Workers and `--owner` are `PROJECT-ROLE-NUMBER` (`mifal-builder-2` for brief 2): `[a-z][a-z0-9_-]{0,31}`,
shorten PROJECT. Correction `7.2` ends `-7-2`.
Read live names first; a taken one gets a letter, its holder untouched. You are `PROJECT-lead`.

## Launch

**One ticket, one fresh context,** as Matt's flow says: on any agent a new process is one. A correction goes back to the
session that did the work; the next ticket gets a new worker. Starting a fresh agent in a pane the human gave the team,
with the same kind, account and permissions, is inside that grant. A new pane, Herdr session, account or model needs its
own. Asking for a team, team lead or panes (record it), or such a record in `agreement.md`, grants panes: your kind,
account and permissions, models the human names, up to five live opened by your team, nothing paid or remote.
"Sub-agents" or "parallel agents" alone don't: use sub-agents and don't ask for panes. Granted, builders get panes,
others sub-agents (panes if you have no sub-agents).

1. Use a free shell pane of the team. To free one whose ticket was accepted, first open [ending a
   session](herdr-watch.md#keeping-or-restarting-a-teammates-session): a wrong key loses work. A reused pane still
   stands in its last worktree: `herdr pane run <id> "cd <worktree>"`, and start the next agent only when `herdr pane
   get <id>` shows that `cwd`. To make a pane: `herdr pane split --current --direction right --cwd <worktree>
   --no-focus` (`down` when yours is narrow). The new id is `.result.pane.pane_id`: parse ids from the JSON, never
   predict them.
2. Launch a fresh worker plainly: Mifal's Guide makes Matt the owner in every harness. Preserve the requested account,
   provider, model and effort. Start it under the push lock: `herdr pane run <id> "sh
   ~/.agents/mifal/tools/no-push.sh <command>"`, account variables before `sh`. Once `herdr agent get <id>` shows it
   (`agent explain <id>` when unclear), rename it. A dialog, such as a new worktree's trust question, goes to
   [Blocked](#blocked).
3. A worker's mode is never freer than its lead's: a lead in `auto` or `bypassPermissions` starts Claude workers in
   `auto`; any other lead uses its own mode; a lead that cannot establish its mode holds the dispatch and names it.
   Codex: `--approve-for-me` by the same rule. Pass the mode at launch, and give Claude `--settings
   ~/.agents/mifal/tools/worker-deny.json`. Start a worker with the same or
   narrower approval, filesystem and network permissions as yours. Compare effective capabilities, not mode
   names: actions requiring approval, writable paths and network access, including tools and child processes. Take the
   worker's from the installed version's documented flags and settings, or documented defaults. Record yours, and its launch arguments, without credentials, in `state.md`. A flag that skips approvals needs
   the human's grant. A dimension whose effective behavior stays
   unestablished counts as not equal: name it, and it holds the dispatch. An approval mode, trust choice or bypass
   option is not proof of a sandbox or an active bypass.

The lock stops mistakes, not intent: not a remote with its own `pushurl`, cleared `GIT_CONFIG_*`, `gh`,
another repository or a sub-agent; it also locks addresses that start like a locked one. Non-Claude agents get the
lock and the words only.

## The ring

Pass `--ring herdr:<your pane's name>` to `flow brief` for every worker that returns something. It writes into the brief how
and when to ring you, from [ring](ring.md); for a brief kept by hand, copy that text in with an editor.

In a Claude Code builder's brief, add one line: check `git diff --stat` after the first edit to each file and before
each commit.

## Dispatch

**Before every prompt:** the pane is the teammate's, it is `idle` or `done`, no question or approval is open in it,
and its composer is empty. The guarded send checks this, for the dialogs and composers it knows, and sends once. It
never clears input or moves the focus: `python3 ~/.agents/mifal/tools/herdr_adapter/guard_send.py <name> "<text>"`

- Prompt only a teammate that is `idle` or `done`. To stop one that is `working`, use [the stop
  procedure](herdr-watch.md#stopping-and-scope-changes), not a message.
- **A refusal holds the send,** and none permits a raw send but `unsupported_profile`: then check the pane and its
  state, read the visible composer, and use `herdr agent prompt <name> "<text>"` only if it is readable and empty. An
  idle state alone doesn't prove that, and an approval dialog the guard doesn't know would take your text, so look.
- Never clear a user's draft: skip the send and leave a visible summary.
- `agent_blocked` came before any input: retry the full checks once it clears. After `send_uncertain`, a timeout or a
  stall, the prompt may have landed: run `agent get` and `agent read`, and look at the return file, before sending
  anything again.

A lead's chain of commands checks its gates, then records, then prompts. Write the task line, opening with its
dispatch time and deadline (`- Task <id>: Sent <time>; deadline <time> plus <minutes> min. ...`), before you run it.
The prompt points at the brief file by its absolute path, because the worker may stand in another worktree; a tiny
task can go inline. A correction uses its attempt id: `flow brief` gives `7.2` its own file, and a brief kept by hand
stays in `tasks/7.md`.

## Command chains

```bash
bash -euo pipefail <<'EOF'
v=~/.agents/skills/team-lead/scripts/validate_contracts.py
record='<record root, absolute>'; task='<id>'; brief='<brief, absolute>'; name='<teammate>'
step='<step it opens>'
[[ $record == /* && $brief == /* ]] || { echo "give record and brief as absolute paths: $record $brief" >&2; exit 1; }
python3 "$v" workflow "$record/state.md" --gate entry
python3 "$v" brief "$brief" --matt
digest=$(python3 "$v" brief-digest "$brief")
line=$(TASK="$task" awk 'index($0, "- Task " ENVIRON["TASK"] ": ") == 1' "$record/state.md")
at='([0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])T)?([01][0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9])?Z'
due="^Sent $at; deadline $at plus [1-9][0-9]* min([.;,] |[.;,]?$| )"
[[ ${line#"- Task $task: "} =~ $due ]] || {
  echo "task $task needs a line that starts: - Task $task: Sent <time>; deadline <time> plus <minutes> min" >&2; exit 1; }
python3 "$v" stamp "$record/state.md" "start $step | passed | brief --matt exit 0 brief=$digest"
python3 ~/.agents/mifal/tools/herdr_adapter/guard_send.py "$name" "Task $task: read $brief and start. Do not push, merge into the default branch or release. Ring me when done."
EOF
```

A ticket's review is part of Implement and keeps `entry` and
`implement`; only the review of the integrated work swaps in `--gate review` and `step='review'`. A record flow keeps
(`Flow: 1`) stays on `--gate entry` for that review too.

When the chain refuses your task line, write the line in the form it prints rather than adjust the check. After you
amend a brief, stamp it again.

## Wait

A send proves only that the text was submitted. See the work start first, `herdr agent wait <name> --until working
--timeout 30000`, because a wait on a worker that is still idle ends at once.

At dispatch, start `herdr agent wait <name> --timeout <ms>` running to the assignment's deadline, in the background
where your harness allows, so its end wakes you. In the foreground it shows you as `working`, so a ring has to wait:
keep it short. With several teammates, send all the prompts without `--wait`, then wait on each.

The file is authoritative; the ring is only a hint, so whenever you wake, and between your own steps, check the
expected return files whether or not a ring came. A return that closes the attempt goes to
[M5](moments.md#m5-a-report-comes-in). `idle` or `done` with no return is not completion: go to
[deadlines](herdr-watch.md#deadlines).

## Blocked

Read it: `herdr agent get <name>`, then `herdr agent read <name> --source visible`. [M4](moments.md#m4-blocked) says
whose answer it is. Never approve a dialog just to keep things moving: unless M4's grant covers it, leave that pane held
and keep the rest of the team working. A task question that is yours you answer in the dialog,
`herdr agent send-keys <name> <key>`, because the guarded send refuses a blocked pane. The herdr skill says to ask the
user before answering any dialog; here you sit in the user's seat for task questions, and only for those.

## House rules

Use `--no-focus`, and leave the user's focus where it is. Don't close panes, tabs or workspaces your team didn't create.
Never stop the Herdr server.

## Later

[herdr-watch](herdr-watch.md) has a section for each of these; open it when its moment comes: a deadline passed or a
wake with no return, a quiet teammate, reading a pane, stopping or a change of scope, paging the human, keeping,
restarting or closing a session, why a send was refused, a chain of your own, a short peer exchange or a sustained
fleet loop.
