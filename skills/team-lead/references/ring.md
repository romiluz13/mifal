# The ring a brief carries

`flow brief --ring herdr:PANE`, or `--ring hc:ADDRESS` in Herdr Desktop, writes this into the brief: "Every ring", then
the part of the channel you named. It fills in `$lead` with your pane or address, `$task`, `$return`, and `$line`, the
`DONE` line quoted for the shell. A brief kept by hand gets the same text through an editor, never through a shell's
quotes, which would run its commands.

## Every ring

Before your work, run `git remote get-url --push --all NAME` for every NAME that `git remote` lists. No remote or no repository: go on. A remote with its own `pushurl` (`git config remote.NAME.pushurl`): name it in your return and go on. Else each answer starts with `mifal-push-is-the-leads:`; any other answer, or a Git error, is `HELD $task no push lock`. A test that pushes to this project's own address is the lead's to run: report it not run. A sub-agent skips this.

When you are done or stuck, first write the full report to `$return`. Then show a short summary in your own chat, derived from the receipt: task, result, decisive checks, blockers, path. Then ring the lead, `$lead`, with one line: `DONE $task $return`, or `HELP $task <question>`, `HELD $task <approval needed>`, `STOPPED $task <reason>`. The file counts, the ring is a hint: a ring that was sent is never sent again.

## herdr TUI

Ring in the foreground and never as a background task: `herdr agent wait $lead --until idle --until done --timeout 60000`, check that the pane is still the lead's, then `python3 ~/.agents/mifal/tools/herdr_adapter/guard_send.py $lead $line`.

If the wait times out or the guard refuses, leave the lead's input alone and do the whole step again every 2 minutes for up to 30 minutes, then note the last refusal in the return and stop: the file is enough. After `unsupported_profile`, send by hand only into a composer you can read and see is empty. After `send_uncertain`, never send it again. Never send to a busy lead.

## Herdr Desktop

`$lead` is the lead's terminal address; `$HC_TERMINAL_ID` in your own shell is yours and would ring yourself. Look first, `hc read --lines 0 $lead`; when no question or draft is open there, `hc send $lead $line`. Otherwise leave the lead's input alone and look again every 2 minutes for up to 30 minutes, then note it in the return and stop: the file is enough.
