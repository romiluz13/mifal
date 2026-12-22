#!/bin/bash
# Mifal installer: ./install.sh [--dry-run] [--harness NAME...] [--herdr-script]
set -eu

here="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

system="$(uname -s)"
case "$system" in
    Darwin) python_help="Install the Xcode Command Line Tools with: xcode-select --install" ;;
    Linux) python_help="Install it with your distribution's package manager." ;;
    *) echo "mifal: this release supports macOS and Linux only (this system is $system)." >&2
       exit 1 ;;
esac
if ! command -v python3 >/dev/null 2>&1 || ! python3 -B -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
    echo "mifal: python3 3.9 or later is required. $python_help" >&2
    exit 1
fi
# A warning, not a refusal: only `git --no-lazy-fetch` needs it, and Apple has shipped older Git that installs fine.
if [[ "$(git --version 2>/dev/null)" =~ ([0-9]+)\.([0-9]+) ]] &&
    (( BASH_REMATCH[1] < 2 || (BASH_REMATCH[1] == 2 && BASH_REMATCH[2] < 45) )); then
    echo "mifal: git ${BASH_REMATCH[1]}.${BASH_REMATCH[2]} is older than 2.45. Mifal installs, but its review snapshot and team-lead Git evidence need Git 2.45 or later." >&2
fi

exec /bin/bash "$here/bin/mifal" install "$@"
