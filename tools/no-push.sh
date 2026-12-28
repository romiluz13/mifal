#!/bin/sh
# no-push.sh COMMAND [ARG...]: starts COMMAND with the push address of every remote here locked, so a `git push` it
# runs by mistake fails. Only GIT_CONFIG_* variables are set; no file is written.
n=${GIT_CONFIG_COUNT:-0}
for remote in $(git remote); do
    # The address as written: Git matches the rule against it, not against what a user's own rules make of it.
    while IFS= read -r url; do
        # An empty value would lock every address there is.
        [ -n "$url" ] || continue
        export "GIT_CONFIG_KEY_$n=url.mifal-push-is-the-leads:///.pushInsteadOf" "GIT_CONFIG_VALUE_$n=$url"
        n=$((n + 1))
        export GIT_CONFIG_COUNT="$n"
    done <<EOF
$(git config --get-all "remote.$remote.url")
EOF
done
exec "$@"
