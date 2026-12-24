# The ring a brief carries

`flow brief --ring NAME` writes this into the brief: "Every ring", then the part for the lead's channel, Desktop when
`HC_TERMINAL_ID` is set there. It fills in `$lead` with NAME, `$task` and `$return`. A brief kept by hand gets the same
text through an editor, never through a shell's quotes, which would run its commands.

## Every ring

When you are done or stuck, first write the full report to `$return`. Then show a short summary in your own chat, derived from the receipt: task, result, decisive checks, blockers, path. Then ring the lead, `$lead`, with one line: `DONE $task $return`, or `HELP $task <question>`, `HELD $task <approval needed>`, `STOPPED $task <reason>`. The file counts, the ring is a hint: a ring that was sent is never sent again.

## herdr TUI

Ring in the foreground and never as a background task: `herdr agent wait $lead --until idle --until done --timeout 60000`, check that the pane is still the lead's, then `python3 ~/.agents/mifal/tools/herdr_adapter/guard_send.py $lead "DONE $task $return"`.

If the wait times out or the guard refuses, leave the lead's input alone and do the whole step again every 2 minutes for up to 30 minutes, then note the last refusal in the return and stop: the file is enough. After `unsupported_profile`, send by hand only into a composer you can read and see is empty. After `send_uncertain`, never send it again. Never send to a busy lead.

## Herdr Desktop

`$lead` is the lead's terminal address; `$HC_TERMINAL_ID` in your own shell is yours and would ring yourself. Look first, `hc read --lines 0 $lead`; when no question or draft is open there, `hc send $lead "DONE $task $return"`. Otherwise leave the lead's input alone and look again every 2 minutes for up to 30 minutes, then note it in the return and stop: the file is enough.
