#!/bin/sh
# refresh-lead.sh NEXT: compacts the Claude Code session that calls it, in Herdr Desktop, once that session is at rest,
# and then tells it to go on with NEXT. A /compact sent while the turn runs is taken last, after the message that says
# go on, so a helper terminal waits and sends the two in order. Herdr counts a session as working while a sub-agent or
# a background command of its own runs. The helper types nothing into a session that is not at rest, or where Claude
# Code has ended and left a shell.
set -eu
next=${1:-}
[ -n "$next" ] || { echo 'usage: refresh-lead.sh "THE NEXT STEP"' >&2; exit 2; }
[ -n "${HC_TERMINAL_ID:-}" ] || { echo "refresh-lead.sh needs Herdr Desktop (HC_TERMINAL_ID is not set)" >&2; exit 2; }
hc get "$HC_TERMINAL_ID" --json | grep -Eq '"status": *\{"app": *"claude-code"' || {
    echo "refresh-lead.sh was tried with Claude Code only, and this terminal does not report it" >&2; exit 2; }
exec hc run --bg --rm --outlive-parent --name "refresh-$HC_TERMINAL_ID" -- sh -c '
    claude="\"status\": *\\{\"app\": *\"claude-code\""
    # `hc wait` also exits 0 when its time runs out, so the status is read after it. A session that finished a turn is
    # "done", which `hc send --if idle` refuses.
    rest() {
        tries=0
        while hc wait "$1" --timeout 60 --json >/dev/null; now=$(hc get "$1" --json)
            ! printf "%s\n" "$now" | grep -Eq "$claude[^}]*\"state\": *\"(idle|done)\""; do
            printf "%s\n" "$now" | grep -Eq "$claude" || { echo "not refreshed: Claude Code has ended in $1"; exit 1; }
            tries=$((tries + 1))
            [ "$tries" -lt 30 ] || { echo "not refreshed: $1 did not come to rest; run it again when no helper of yours runs"; exit 1; }
            sleep 5
        done
    }
    rest "$1"
    hc send "$1" "/compact Keep the goal, the human'"'"'s words and grants, open decisions, who works on what, and the next step: $2" || {
        echo "not refreshed: Herdr refused the /compact"; exit 1; }
    sleep 5
    # Again: when a person sent a message first, the /compact runs only after that turn.
    rest "$1"
    hc send "$1" "Your own note from before the compaction, not from the human: do what your rules say after a compaction, then go on with: $2"
' sh "$HC_TERMINAL_ID" "$next"
