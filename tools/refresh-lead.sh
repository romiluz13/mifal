#!/bin/sh
# refresh-lead.sh NEXT: compacts the Claude Code session that calls it, in Herdr Desktop, once its turn has ended, and
# then tells it to go on with NEXT. A /compact sent while the turn runs is taken last, after the message that says go
# on, so a helper terminal waits for the turn to end and sends the two in order.
set -eu
next=${1:-}
[ -n "$next" ] || { echo 'usage: refresh-lead.sh "THE NEXT STEP"' >&2; exit 2; }
[ -n "${HC_TERMINAL_ID:-}" ] || { echo "refresh-lead.sh needs Herdr Desktop (HC_TERMINAL_ID is not set)" >&2; exit 2; }
hc get "$HC_TERMINAL_ID" --json | grep -q '"app": *"claude-code"' || {
    echo "refresh-lead.sh was tried with Claude Code only, and this terminal does not report it" >&2; exit 2; }
# `hc wait` exits 0 when its time runs out too, so the status decides.
exec hc run --bg --outlive-parent --name "refresh-$HC_TERMINAL_ID" -- sh -c '
    tries=0
    while hc wait "$1" --timeout 60 --json | grep -q "\"status\": *\"working\""; do
        tries=$((tries + 1)); [ "$tries" -lt 30 ] || exit 1
        sleep 5
    done
    hc send "$1" "/compact Keep the goal, the human'"'"'s words and grants, open decisions, who works on what, and the next step: $2"
    sleep 5
    hc send "$1" "Your own note from before the compaction, not from the human: do what your rules say after a compaction, then go on with: $2"
' sh "$HC_TERMINAL_ID" "$next"
