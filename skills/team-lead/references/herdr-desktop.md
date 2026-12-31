# Leading from Herdr Desktop

Read with [herdr](herdr.md). Load the `herdr-core` skill; for a command this page lacks,
`hc <command> --help`. The duties in herdr.md and [herdr-watch](herdr-watch.md) still hold; the commands
change:

- **Roster.** Name your tab (it holds `$HC_TERMINAL_ID` in `herdr-app ls`) and start a teammate through your login
  shell:
  `herdr-app do tab.rename --id YOUR-TAB --name PROJECT-lead; hc run --bg --outlive-parent --name PROJECT-builder-1 --label herdr.space=SPACE --cwd <worktree> -- "$SHELL" -lc 'exec sh ~/.agents/mifal/tools/no-push.sh <agent>'`.
  Run directly on macOS it gets only the system PATH, so a bare `claude` or `pi` fails with `spawn_failed`. Start Codex
  with `codex --no-daemon`, or its commands run outside hc. Start Claude on your account:
  `env CLAUDE_CONFIG_DIR="<yours>"` before `sh` (`env -u` if you have none). SPACE: your `herdr.space` label
  (`hc get $HC_TERMINAL_ID`), else your space id in `herdr-app ls`; never `terminal.keep`, which takes the human's view.
  Without `--outlive-parent` a teammate ends when your session ends. `hc ls` shows all; others'
  terminals aren't yours to onboard or message. Record each name and its `t` address in `state.md`: a later lead session
  reaches the team by those names, and kills and removes each teammate (`hc kill <name>; hc rm <name>`) when its last
  related work is accepted, after a look at its screen.
- **Read before every send.** `hc send` refuses a `blocked` teammate, but only Claude Code reports its status: on the others a trust, update
  or approval prompt takes whatever you send. Before each `hc send`, read the whole visible screen (`hc read --lines 0
  <name>`), and send only into an empty composer, never while a question stands anywhere on it: Claude Code in `auto`
  mode shows one above an empty composer after its first turn.
- **Dispatch.** Once it boots, read its screen, then send the brief. herdr.md's chain still gates and stamps:
  end it after the stamp, read the screen, then `hc send` its last line's message. For a teammate that reports no status, `hc wait <name>` returns only
  at its timeout, so bound each wait (`--timeout 10`) and read between them.
- **Doorbell.** Pass `--ring "hc:$HC_TERMINAL_ID"` to `flow brief`, so your address, not the teammate's own, stands
  in the brief. Reports reach you as your next input; treat each as a teammate's
  claim and read the actual result before accepting it.
- **Refresh between phases.** Left alone, your window is compacted when it is nearly full, which can be mid-task. In
  Claude Code, choose the moment: once the tickets are cut, or a batch of returns is accepted, and the session is long. First
  `state.md` holds every decision, grant, teammate and open question, and nobody waits for your answer. Then run
  `sh ~/.agents/mifal/tools/refresh-lead.sh "THE NEXT STEP"` as the last act of the turn. It waits until
  the turn has ended and no sub-agent or background command of yours runs, compacts this session and sends you a note to
  go on; teammates in their own terminals keep working. When it says `not refreshed`, or you still see the whole history
  when the note comes, the compaction did not run: go on all the same, and do not claim it did.
- **Wait.** `hc wait --children any --timeout <seconds>` returns the next news or a check-in at the timeout, which is not
  a failure. It is the bounded wait to each deadline; never sleep or poll. A later lead session isn't their
  parent: it waits on each by name, `hc wait <name> --timeout <seconds>`.
- **Blocked.** Read its screen; [M4](moments.md#m4-blocked) says whose answer it is. A task question within your authority you answer yourself, `hc keys <name> <key>`. Never `hc send --force`
  past a permission decision. Never stop or restart the user's core: every terminal runs in it.
- **Steering.** `hc read --lines 100 <name>`, `hc send <name> "<message>"` after a read, and
  `hc interrupt <name>` to stop only its turn.
- **TUI-only tooling.** The guarded send, fleet controller and `team-stop.sh` hook speak the TUI's socket; in Desktop
  they do nothing.
