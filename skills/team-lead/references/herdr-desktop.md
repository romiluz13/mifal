# Leading from Herdr Desktop

Read with [herdr](herdr.md). Desktop's terminals run in herdr-core, a server separate from
the TUI's: `herdr agent list` there shows none of them. Load the `herdr-core` skill and follow `hc --skill`, the manual
of the installed `hc`, for syntax. The duties in herdr.md and [herdr-watch](herdr-watch.md) still hold; the commands
change:

- **Roster.** Start each teammate named for its role, through your login shell: `hc run --bg --outlive-parent --name
  <role> --cwd <worktree> -- "$SHELL" -lc 'exec <agent>'`. On macOS a command herdr-core runs directly gets only
  `/usr/bin:/bin:/usr/sbin:/sbin`, so a bare `claude` or `pi` fails with `spawn_failed`. Start Codex with
  `codex --no-daemon`, or its commands run outside hc. A Desktop terminal gets your login environment, not yours as you
  run now: when `echo "$CLAUDE_CONFIG_DIR"` prints a folder, start Claude with
  `exec env CLAUDE_CONFIG_DIR="<folder>" claude`, and when it prints nothing with `exec env -u CLAUDE_CONFIG_DIR claude`,
  or it can open on another account. Without `--outlive-parent` a teammate ends when your session
  ends. `hc ls` shows every live terminal; others' terminals aren't yours to onboard or message. Record each name and
  its `t` address in `state.md`: a later lead session reaches the team by those names, and kills and removes each
  teammate (`hc kill <role>; hc rm <role>`) when its last related work is accepted.
- **Read before every send.** `hc send` refuses a `blocked` teammate, but only Claude Code reports its status (checked
  with Claude Code 2.1.327, Codex 0.167.1, Droid 1.12.1, OpenCode 1.19.4 and omp 18.5.0): on the others a trust, update
  or approval prompt takes whatever you send. Before each `hc send`, `hc read --lines 0 <role>`, and send only into an
  empty composer.
- **Dispatch.** After the teammate boots, read its screen, then send the brief. herdr.md's chain still gates and stamps:
  end it after the stamp, without its last line, read the screen, and then `hc send`. For a teammate that reports no status, `hc wait <role>` returns only
  at its timeout, so bound each wait (`--timeout 10`) and read between them.
- **Doorbell.** Pass `--ring "hc:$HC_TERMINAL_ID"` to `flow brief`, so your address, not the teammate's own, stands
  in the brief. Reports reach you as your next input; treat each as a teammate's
  claim and read the actual result before accepting it.
- **Wait.** `hc wait --children any --timeout <seconds>` returns the next news or a check-in at the timeout, which is not
  a failure. It is the bounded wait to each deadline; never sleep or poll. A later lead session isn't the teammates'
  parent: it waits on each by name, `hc wait <role> --timeout <seconds>`.
- **Blocked.** Read its screen; [M4](moments.md#m4-blocked) says whose answer it is. hc's manual sends every blocked
  teammate to a person; a task question within your authority you answer yourself, `hc keys <role> <key>`. Never `hc send --force`
  past a permission decision. Never stop or restart the user's core: every terminal runs in it.
- **Reading and steering.** `hc read --lines 100 <role>`, `hc send <role> "<message>"` after a read, and
  `hc interrupt <role>` to stop a turn without ending the agent.
- **TUI-only tooling.** The guarded send, the socket adapter with its fleet controller and the `team-stop.sh` Stop hook
  (all in `~/.agents/mifal/tools/herdr_adapter/`) speak the TUI's socket; in Desktop they do nothing. Accept through your
  own checks of each teammate's result.
