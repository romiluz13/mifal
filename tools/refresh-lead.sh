#!/bin/sh
# refresh-lead.sh NEXT: compacts the Claude Code session that calls it, in Herdr Desktop, once that session is at rest,
# and then tells it to go on with NEXT. A /compact sent while the turn runs is taken last, after the message that says
# go on, so a helper terminal waits and sends the two in order. A session is at rest when its turn has ended and no
# sub-agent or background command of its own runs. The helper types nothing into a session that is not at rest, or
# where Claude Code has ended and left a shell.
set -eu

# "claude-code STATE"; "claude-code busy" when Herdr calls the turn ended, and a record of the session, such as a
# background command, still works; "None None" when no Claude Code runs there; nothing when Herdr gives no answer.
status() {
    now=$(hc get "$1" --json) || return 0
    printf '%s\n' "$now" | python3 -c 'import json, sys
terminal = json.load(sys.stdin)
status, own = terminal.get("status") or {}, (terminal.get("records") or {}).values()
state = status.get("state")
if state in ("idle", "done") and any(record.get("state") == "working" for record in own):
    state = "busy"
print(status.get("app"), state)'
}

failed="not refreshed"
stop() { echo "$failed: $1"; exit 1; }

# Herdr calls a session that finished a turn "done", and one that has had none "idle".
rest() {
    tries=0
    while :; do
        # It also exits 0 when its time runs out, so the status is read after it.
        hc wait "$1" --timeout 60 --json >/dev/null || :
        case $(status "$1") in
            "claude-code idle" | "claude-code done") return ;;
            "claude-code working") pause=5 ;;
            # The wait ends at once here, so the minute is spent asleep.
            "claude-code "* | "") pause=60 ;;
            *) stop "no Claude Code runs in $1 any more" ;;
        esac
        tries=$((tries + 1))
        [ "$tries" -lt 30 ] || stop "$1 did not come to rest in half an hour; something of it still runs or waits for an approval"
        sleep "$pause"
    done
}

if [ "${1:-}" = --helper ]; then
    lead=$2 next=$3
    rest "$lead"
    hc send "$lead" "/compact Keep the goal, the human's words and grants, open decisions, who works on what, and the next step: $next" ||
        stop "Herdr refused the /compact"
    failed="the /compact was sent, but not the note to go on"
    sleep 5
    # Again: when a person sent a message first, the /compact runs only after that turn.
    rest "$lead"
    hc send "$lead" "Your own note from before the compaction, not from the human: do what your rules say after a compaction, then go on with: $next" ||
        stop "Herdr refused it"
    exit
fi

next=${1:-}
case $next in "" | -*) echo 'usage: refresh-lead.sh "THE NEXT STEP"' >&2; exit 2 ;; esac
[ -n "${HC_TERMINAL_ID:-}" ] || { echo "refresh-lead.sh needs Herdr Desktop (HC_TERMINAL_ID is not set)" >&2; exit 2; }
case $(status "$HC_TERMINAL_ID") in
    "claude-code "*) ;;
    *) echo "refresh-lead.sh was tried with Claude Code only, and this terminal does not report it" >&2; exit 2 ;;
esac
here=$(cd "$(dirname "$0")" && pwd)
# The last helper's terminal, which `hc rm` removes only when it has finished. This one is started without --rm, which
# would lose the exit note that tells the lead why it was not refreshed.
hc rm "refresh-$HC_TERMINAL_ID" >/dev/null 2>&1 || :
exec hc run --bg --outlive-parent --name "refresh-$HC_TERMINAL_ID" -- \
    sh "$here/refresh-lead.sh" --helper "$HC_TERMINAL_ID" "$next"
