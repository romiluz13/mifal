#!/bin/bash
# Run the suite under the system Python (3.9 on macOS; MIFAL_SYSTEM_PYTHON names another) and under the current
# python3. Both must pass.
# Any argument goes to unittest for tests/ only and skips the shipped suites; the run says so when it ends.
# --changed BASE instead runs the tests that tests/changed_tests.py picks for the changes since BASE.
# MIFAL_PARALLEL_PYTHONS=1 runs the two Pythons at the same time, as the workflows do; --changed ignores it.
# MIFAL_PART=K/N runs one of N parts of the test files and MIFAL_JOBS of them side by side (tests/run_files.py), so
# that the release workflow can share them between computers. Neither takes arguments.
# The shipped suites read ~/.agents, so they run in a disposable HOME whose Pool and tools are this tree's.
set -eu
here="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(dirname "$here")"
# Read once and dropped, so that a run.sh a test starts is not parallel too.
parallel="${MIFAL_PARALLEL_PYTHONS:-}"
unset MIFAL_PARALLEL_PYTHONS
part="${MIFAL_PART:-}"
jobs="${MIFAL_JOBS:-}"
unset MIFAL_PART MIFAL_JOBS

# Everything about --changed is checked here, before any interpreter starts.
changed=
for arg in "$@"; do
    case "$arg" in --changed*) changed=1 ;; esac
done
if [ -n "$changed" ]; then
    if [ $# -ne 2 ] || [ "$1" != --changed ]; then
        echo "usage: tests/run.sh --changed BASE    (BASE is a commit; nothing else goes with --changed)" >&2
        exit 2
    fi
    base="$(git -C "$repo" rev-parse --verify --quiet --end-of-options "$2^{commit}")" || {
        printf 'tests/run.sh --changed: %s is not a commit in %s\n' "'$2'" "$repo" >&2
        exit 2
    }
    git -C "$repo" merge-base "$base" HEAD >/dev/null || {
        printf 'tests/run.sh --changed: %s shares no history with HEAD\n' "'$2'" >&2
        exit 2
    }
fi
home="$(mktemp -d)"
trap 'rm -rf "${home:?}"' EXIT
home="$(cd -P "$home" && pwd)"
mkdir -p "$home/.agents/mifal"
ln -s "$repo/skills" "$home/.agents/skills"
ln -s "$repo/tools" "$home/.agents/mifal/tools"

nobytecode=
shipped() {
    local py="$1" dir="$2"
    echo "-- $dir"
    (cd "$repo" && env -i HOME="$home" PATH=/usr/bin:/bin TERM=dumb LANG=en_US.UTF-8 \
        ${nobytecode:+PYTHONDONTWRITEBYTECODE=1} "$py" -B -m unittest discover -s "$dir" -p 'test_*.py')
}

system="${MIFAL_SYSTEM_PYTHON:-/usr/bin/python3}"
status=0
if [ -n "$changed" ]; then
    plan="$(/usr/bin/python3 -B "$here/changed_tests.py" "$repo" "$base")" || exit 2
    modules="$(printf '%s\n' "$plan" | sed -n 's/^tests //p')"
    roots="$(printf '%s\n' "$plan" | sed -n 's/^shipped //p')"
    [ -n "$modules" ] || { echo "tests/run.sh --changed: no plan from tests/changed_tests.py" >&2; exit 2; }
    records="$(mktemp -d)"
    trap 'rm -rf "${home:?}" "${records:?}"' EXIT
    # A suite passes only if it exits 0 and its own completion record, written once unittest returns, counts a test.
    suite=0
    completed() {
        local what="$1" rc=0 record
        shift
        suite=$((suite + 1))
        record="$records/$suite"
        "$@" "$record" || rc=$?
        if [ ! -f "$record" ]; then
            echo "tests/run.sh --changed: $what did not finish, so it isn't a pass" >&2
            return 1
        elif [ "$(cat "$record")" = 0 ]; then
            echo "tests/run.sh --changed: $what ran no tests, which is never a pass" >&2
            return 1
        fi
        return "$rc"
    }
    in_tests() {
        (cd "$here" && MIFAL_TEST_PYTHON="$1" "$1" -B "$here/changed_tests.py" --suite "${@: -1}" "${@:2:$#-2}")
    }
    in_shipped() {
        echo "-- $2"
        (cd "$repo" && env -i HOME="$home" PATH=/usr/bin:/bin TERM=dumb LANG=en_US.UTF-8 \
            "$1" -B "$here/changed_tests.py" --suite "$3" discover -s "$2" -p 'test_*.py')
    }
    for py in "$system" "$(command -v python3)"; do
        echo "== $("$py" --version 2>&1) ($py), $(/bin/bash --version | head -1)"
        if [ "$modules" = all ]; then
            completed tests/ in_tests "$py" discover -s . -p 'test_*.py' || status=1
        else
            completed tests/ in_tests "$py" $modules || status=1
        fi
        for dir in $roots; do
            completed "$dir" in_shipped "$py" "$dir" || status=1
        done
    done
    echo "tests/run.sh --changed: a selection for one change, not release evidence;" \
        "a release needs the full MIFAL_RELEASE_REHEARSAL=1 tests/run.sh." >&2
    exit $status
fi
# One Python's suites: unittest's arguments for tests/, after the interpreter.
suites() {
    local py="$1" status=0 dir
    shift
    echo "== $("$py" --version 2>&1) ($py), $(/bin/bash --version | head -1)"
    (cd "$here" && MIFAL_TEST_PYTHON="$py" "$py" -B -m unittest discover -s . -p 'test_*.py' "$@") || status=1
    if [ $# -eq 0 ]; then
        for dir in tests/shipped/team-lead tests/shipped/stewardship tests/shipped/tools tests/shipped/herdr_adapter; do
            shipped "$py" "$dir" || status=1
        done
    fi
    return "$status"
}

current="$(command -v python3)" || current=
if [ -n "$part$jobs" ]; then
    if [ $# -gt 0 ]; then
        echo "tests/run.sh: MIFAL_PART and MIFAL_JOBS go with no arguments" >&2
        exit 2
    fi
    rc=0
    "$system" -B "$here/run_files.py" "$repo" "$home" "${part:-1/1}" "${jobs:-1}" "$system" "$current" || rc=$?
    exit "$rc"
fi
if [ "$parallel" = 1 ]; then
    # For CI: it takes twice the memory. The second Python gets its own HOME, and its output is held back so that
    # the two don't mix. Both HOMEs link into this tree, so neither side may write bytecode there.
    nobytecode=1
    export PYTHONDONTWRITEBYTECODE=1
    second="$(mktemp -d)"
    trap 'rm -rf "${home:?}" "${second:?}"' EXIT
    second="$(cd -P "$second" && pwd)"
    cp -R "$home/.agents" "$second/.agents"
    echo "tests/run.sh: $current runs at the same time as $system; its output follows $system's."
    (home="$second"; suites "$current" "$@") >"$second/output" 2>&1 &
    other=$!
    suites "$system" "$@" || status=1
    wait "$other" || status=1
    cat "$second/output"
else
    for py in "$system" "$current"; do
        suites "$py" "$@" || status=1
    done
fi
if [ $# -gt 0 ]; then
    echo "tests/run.sh: arguments given, so only tests/ ran and the shipped suites did not run" \
        "(validator, stewardship, tools, adapter); run tests/run.sh with no arguments for the full suite." >&2
fi
exit $status
