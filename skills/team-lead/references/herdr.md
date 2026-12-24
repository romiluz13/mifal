# Leading a team through Herdr

What the first dispatch and the first stop need; the list at the end says where the later moments are. Load the
`herdr` skill when you need a command this page doesn't show, and trust the installed CLI's help over both.

First, check which Herdr you're inside, in this order; a herdr-core started from a TUI pane can pass `HERDR_ENV` on:

1. `test -n "${HC_TERMINAL_ID:-}"`: Herdr Desktop. The TUI can't see its terminals: read
   [herdr-desktop](herdr-desktop.md) now too, because the duties here hold and the commands change.
2. `test "${HERDR_ENV:-}" = 1`: a herdr TUI pane. Use this page.

If neither is set, say so and lead through whatever other channel is authorized. Don't drive a Herdr session from
outside it, except through `hc` after the user's yes (`herdr-core`).

## Know who's on the team

`herdr agent list` returns every agent on the server, other people's teams included. Yours are those whose
`workspace_id` is `$HERDR_WORKSPACE_ID` or a workspace the agreement names; anything else isn't yours to onboard or
message.

Record each teammate in `state.md`: name, `pane_id`, `agent` kind (Herdr's detection, not a model version) and
`agent_session.value` when present. Briefs, rings and the record all use names, so give every team pane a short,
stable one (`herdr agent rename <pane> <name>`), note it in `agreement.md`, and name your own pane, `$HERDR_PANE_ID`,
so workers can reach you.

## Launch

**One ticket, one fresh context,** as Matt's flow says: on any agent a new process is one. A correction goes back to
the session that did the work; the next ticket gets a new worker. New panes need the grant team-lead names.

1. Make a pane, unless a shell of yours is free: `herdr pane split --current --direction right --cwd <worktree>
   --no-focus` (`down` when yours is narrow). The new id is `.result.pane.pane_id`: parse ids from the JSON, never
   predict them.
2. Launch a fresh worker plainly: Mifal's Guide makes Matt the owner in every harness. Preserve the requested account,
   provider, model and effort. `herdr agent start <name> --kind <kind> --pane <id> -- <agent args>` returns when the
   agent is ready. When the requested account or setup needs its own shell command, use `herdr pane run <id>
   "<command>"`, check `herdr agent get <id>` (`agent explain <id>` when detection is unclear), then rename it.
3. Start a worker with the same or narrower approval, filesystem and network permissions as yours, because a worker
   can do whatever its launch allows, including what you could not authorize. Compare effective capabilities, not mode
   names: actions requiring approval, writable paths and network access, including tools and child processes. Take the
   worker's from the installed version's documented flags and settings, or its documented defaults when no settings
   exist. Record yours, and its launch arguments, without credentials, in `state.md`. Pass a flag that skips approvals
   only when you run that way too and the human's grant allows it. A dimension whose effective behavior stays
   unestablished counts as not equal: name it, and it holds the dispatch. An approval mode, project-trust choice or
   bypass option is not proof of a sandbox or of an active bypass.

## The ring

Every brief that expects a return carries these lines: pass them to `flow brief` as one `--how`, with your pane's name
for `<lead>`.

```text
Ringing <lead>: write the full report to the return file first, then show a short summary in your own chat, derived from the receipt: task, result, decisive checks, blockers, path.
Then, in the foreground and never as a background task: `herdr agent wait <lead> --until idle --until done --timeout 60000`, check that the pane is still the lead's, and send one line: `python3 ~/.agents/mifal/tools/herdr_adapter/guard_send.py <lead> "DONE <id> <path>"`, or `HELP <id> <question>`, `HELD <id> <approval needed>`, `STOPPED <id> <reason>`.
If the wait times out or the guard refuses, leave the lead's input alone and do the whole step again every 2 minutes for up to 30 minutes, then note the last refusal in the return and stop: the file is enough. After `unsupported_profile`, send by hand only into a composer you can read and see is empty. After `send_uncertain`, or once a ring was sent, never send it again. Never send to a busy lead.
```

In a Claude Code builder's brief, add one line: check `git diff --stat` after the first edit to each file and before
each commit. A formatter hook can rewrite a whole file on a one-line edit.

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
The prompt points at the brief file; a tiny task can go inline. A correction uses its attempt id: `flow brief` gives
`7.2` its own file, and a brief kept by hand stays in `tasks/7.md`.

## Command chains

```bash
bash -euo pipefail <<'EOF'
v=~/.agents/skills/team-lead/scripts/validate_contracts.py
record='<record root>'; task='<id>'; brief='<brief path>'; name='<teammate>'
step='<step it opens>'
python3 "$v" workflow "$record/state.md" --gate entry
python3 "$v" brief "$brief" --matt
digest=$(python3 "$v" brief-digest "$brief")
line=$(TASK="$task" awk 'index($0, "- Task " ENVIRON["TASK"] ": ") == 1' "$record/state.md")
at='([0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])T)?([01][0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9])?Z'
due="^Sent $at; deadline $at plus [1-9][0-9]* min([.;,] |[.;,]?$| )"
[[ ${line#"- Task $task: "} =~ $due ]] || {
  echo "task $task needs a line that starts: - Task $task: Sent <time>; deadline <time> plus <minutes> min" >&2; exit 1; }
python3 "$v" stamp "$record/state.md" "start $step | passed | brief --matt exit 0 brief=$digest"
python3 ~/.agents/mifal/tools/herdr_adapter/guard_send.py "$name" "Task $task: read $brief and start. Ring me when done."
EOF
```

`step` is the Required step the prompt opens. A ticket's review is part of Implement and keeps `entry` and
`implement`; only the review of the integrated work swaps in `--gate review` and `step='review'`. A record flow keeps
(`Flow: 1`) stays on `--gate entry` for that review too: flow holds its snapshot and runs the later gates itself.

When the chain refuses your task line, write the line in the form it prints rather than adjust the check. After you
amend a brief, stamp it again.

## Wait

A send proves only that the text was submitted. See the work start first, `herdr agent wait <name> --until working
--timeout 30000`, because a wait on a worker that is still idle ends at once.

At dispatch, start `herdr agent wait <name> --timeout <ms>` running to the assignment's deadline, in the background
where your harness allows, so its end wakes you; a ring only wakes you sooner. In the foreground it shows you as
`working`, so a ring has to wait: keep it short. That wait and the deadline replace polling: don't run a bare polling
loop. With several teammates, send all the prompts without `--wait`, then wait on each.

The file is authoritative; the ring is only a hint, so whenever you wake, and between your own steps, check the
expected return files whether or not a ring came. A return that closes the attempt goes to
[M5](moments.md#m5-a-report-comes-in). `idle` or `done` with no return is not completion: go to
[deadlines](herdr-watch.md#deadlines).

## Blocked

`blocked` means Herdr sees an approval or question UI. Read it: `herdr agent get <name>`, then `herdr agent read
<name> --source visible`. Never approve a dialog just to keep things moving: an approval is the human's, so leave that
pane held, keep the rest of the team working and follow [M4](moments.md#m4-blocked). A question within your authority
you answer in the dialog, with `herdr agent send-keys <name> <key>`; the guarded send refuses a blocked pane.

## House rules

Use `--no-focus`, and leave the user's focus where it is. Don't close panes, tabs or workspaces you didn't create.
Never stop the Herdr server.

## Later

[herdr-watch](herdr-watch.md) has a section for each of these; open it when its moment comes: a deadline passed or a
wake with no return, a quiet teammate, reading a pane, stopping or a change of scope, paging the human, keeping,
restarting or closing a session, why a send was refused, a chain of your own, a short peer exchange or a sustained
fleet loop.
