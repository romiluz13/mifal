#!/bin/sh
# no-push.sh COMMAND [ARG...]: starts COMMAND with the push address of every remote here locked, so a `git push` it
# runs by mistake fails. A remote with a pushurl of its own, or with a space in its name, is not locked. It sets no
# variable but GIT_CONFIG_*, so the command gets the caller's others unchanged, and it writes no file.

# Named so that no function the caller exported is likely to share it.
mifal_lock() {
    export "GIT_CONFIG_KEY_${GIT_CONFIG_COUNT:-0}=url.mifal-push-is-the-leads:///.pushInsteadOf" \
        "GIT_CONFIG_VALUE_${GIT_CONFIG_COUNT:-0}=$1"
    export GIT_CONFIG_COUNT="$((${GIT_CONFIG_COUNT:-0} + 1))"
}

# The address as written: Git matches the rule against it, not against what a user's own rules make of it. sed quotes
# each one into a `mifal_lock` command; an empty one, which would lock every address there is, makes none.
eval "$(git config --get-regexp '^remote\..*\.url$' |
    LC_ALL=C sed -n "s/'/'\\\\''/g; s/^remote\.[^ ]*\.url \(..*\)\$/mifal_lock '\1'/p")"
exec "$@"
