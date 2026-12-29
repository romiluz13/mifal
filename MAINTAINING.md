# Maintaining Mifal

Mifal stands on things that move: other people's skills, Herdr, and five agents' rules-file conventions. This page says how each kind of change gets in, how a change of Mifal's goes back upstream, and how a release reaches users. Every step ends in `tests/run.sh -q` passing under both Pythons.

## Vendored skills

`third_party/provenance.json` records, for every vendored skill, its upstream repo and folder, the commit it was taken from, that folder's tree, and the files Mifal changed. `maint/upstream.py` works from that record.

```sh
python3 maint/upstream.py status          # what changed upstream (exit 1 when a vendored skill is behind)
python3 maint/upstream.py pull tdd grill-me
python3 maint/upstream.py pull --all --clean
python3 maint/upstream.py diff tdd        # Mifal's own changes to tdd, against the upstream it came from
```

`pull` merges each file three ways: the recorded upstream commit is the base, `skills/NAME` is Mifal's side, the upstream head is theirs. A file only upstream changed takes upstream's version; a file only Mifal changed stays; a file both changed is merged by `git merge-file`, and overlapping edits are left as conflict markers, listed, with exit 1. Upstream additions and deletions apply where Mifal did not touch the file; a file deleted on one side and changed on the other is kept as it is in Mifal and listed. `pull` then rewrites the skill's commit, tree and changed-file list. It never commits. It copies regular files only, with upstream's executable bit: a symlink in `skills/NAME` or among upstream's files stops it before it writes anything, and that skill is taken by hand. A skill removed or renamed upstream, or left without its `SKILL.md`, is named and left out, the others are still pulled, and the exit code is 1. A repository that cannot be reached is named and left out the same way. `--all` takes every skill that is behind, leaving out one upstream symlinks; with `--clean` a skill that would conflict is left untouched as well, so no markers are written.

After a pull:

1. Resolve any conflict markers. Keep Mifal's scrubs: `tests/test_content.py` fails on a personal string coming back.
2. `/bin/bash maint/rebuild-inventory.sh`, so the team lead's skill inventory matches the new skills. Run it only after a change under `skills/`; on its own it only moves the inventory's timestamp.
3. `/bin/bash tests/run.sh -q`, then the full `MIFAL_RELEASE_REHEARSAL=1 /bin/bash tests/run.sh` before a release.
4. Review the diff as any change, commit, release.

`status` also lists upstream skills that are new: not shipped and not skipped. It looks beside every vendored skill, in the folders a component's `"watch"` names, and in any new folder beside those. A renamed skill is named with both paths. A skill we decided not to take goes in the component's `"skipped"`, folder to reason, and stays quiet; `status` says when a skipped folder has left upstream. Taking one in is a decision, not a sync: copy the folder, add its record to `provenance.json` (`"repo"`, `"upstream"`, `"commit"`, `"tree"`, `"modified"`) and `skills/NAME/*` to the same component's `"paths"`, add it to `SHIPPED` in `tests/test_content.py` and raise the count in its `ShippedSet` test, add it to the matching list in `tests/shipped/team-lead/test_workflow_map.py`, and give it a row in [the workflow map](skills/engineering-workflow/references/workflow-map.md) and its name in that table's list in `validate_contracts.py` (`WORKFLOW_MAP_TABLES`); every Matt gate refuses a map that omits a shipped skill. A skill Ask Matt names that Mifal leaves out instead gets a line under **Named by Ask Matt, not shipped** in that map and a `"skipped"` entry here; every Matt gate refuses a `/skill` of Ask Matt's with neither a row nor such a line.

Taking a rename or a removal is a person's job; `pull` leaves both alone.

- **The folder moved and the name stayed.** Set the record's `"upstream"` to the new folder, add `"was"` with the old one, and `pull`: it reads `"was"` at the recorded commit, merges, and drops it. After a move without edits `status` says up to date, and `"was"` stays until the next change.
- **The skill was renamed.** `git mv skills/OLD skills/NEW`, rename the record's key and set `"upstream"` and `"was"` as above, rename it in every other place that adding a skill names, and look for links to the old name in the other skills.
- **The skill was removed.** To drop it, delete `skills/NAME`, its record and its `"paths"` entry, and take it out of every place that adding a skill names. To keep it as Mifal's own, move its path to the `mifal` component, delete its record, add the name to `own` in `test_every_vendored_skill_names_its_upstream_commit_and_tree`, and keep its licence.

Then continue with the steps above. At the next update an installed copy loses a dropped file, and keeps one its owner edited.

Impeccable and LottieFiles were adapted into `skills/frontend-design/references/interface/` by hand, so `status` reports their new upstream commits, without counting them in its exit code, and they are read and adapted by hand. Update the component's `revision` when you have.

The weekly `upstream` workflow runs `status` and `pull --all --clean`, rebuilds the inventory, runs `tests/run.sh` on macOS and opens or refreshes one pull request from `upstream/weekly` with the results. It never merges or tags. Anything that needs a person (a skill left out, a new or renamed skill, `ask-matt` changed, a pull request it could not open) keeps one issue open. A commit of yours on `upstream/weekly` stops the job from overwriting the branch.

- The upstream pull and the tests run in a job whose token can only read; a second job, which runs no upstream file, commits the patch.
- The repository setting *Settings, Actions, General, Allow GitHub Actions to create and approve pull requests* must be on. While it is off, the issue carries a link that opens the pull request.
- GitHub holds the `pull_request` checks of a pull request a workflow opened until someone with write access selects *Approve workflows to run* ([GitHub's `GITHUB_TOKEN` page](https://docs.github.com/en/actions/concepts/security/github_token)). The results in the pull request come from the weekly job itself and are macOS only.

## Offering a change upstream

`python3 maint/upstream.py diff NAME` prints Mifal's changes as a patch against the upstream folder's own paths. In a clone of the upstream at the recorded commit, `git apply` takes it; keep the part that is general, drop what is Mifal-specific, and open the PR there. Once upstream merges it, the accepted change disappears from Mifal's delta as soon as the files match; any Mifal-specific edit that remains stays recorded as modified.

## Herdr

The team lead's adapter (`tools/herdr_adapter/`) speaks Herdr's socket protocol 22 and keeps the exact schema it was built for in `tools/herdr_adapter/api-schema.json`. `mifal doctor` compares it with `herdr api schema --json` from the user's Herdr: identical passes; a changed schema within the protocol warns; another protocol warns too, because the experimental socket adapter may refuse it; the lead can use the raw `herdr` CLI route while that Herdr version stays compatible, which is not a guarantee about future CLI releases. The adapter is experimental: the team lead works without it.

When Herdr ships a new protocol:

1. `herdr api schema --json --output tools/herdr_adapter/api-schema.json` with the new Herdr, and read the diff.
2. Update the adapter for what changed, including the protocol check in `adapter.py`.
3. Run the adapter suite (`tests/run.sh` runs it) and one live lead-to-worker round trip.
4. Raise `MINIMUM` in `lib/mifal/herdr.py` if the new adapter needs the new Herdr, then release.

The vendored `herdr` skill updates through `maint/upstream.py` like any other.

Herdr Desktop runs its terminals in herdr-core (`hc`), a server separate from the TUI's. The adapter speaks only the TUI's socket. The vendored `herdr-core` skill points agents to `hc --help` and `hc <command> --help`, so its commands follow the user's version; upstream's copy says to read `hc --skill` whole, so keep Mifal's lines on a pull; the team lead's `references/herdr-desktop.md` maps the lead's duties to `hc`, including the login-shell launch that macOS needs (herdr-core runs commands with launchd's bare PATH) and its `references/herdr-watch.md` lists which agents report their status to herdr-core, with the versions checked. Recheck that list when an agent or herdr-core changes. `mifal doctor` reads `hc` and `herdr-app` versions only. When herdr-core changes how a terminal identifies itself (`HC_TERMINAL_ID`), update that reference and the skill.

`lib/mifal/herdr.py`'s `herdr_sees_manager` copies Herdr's own test for a package-managed install (`src/update.rs`), on the path Herdr runs from and on its resolved path: mise's `installs/herdr/<version>/bin/herdr` (or under `MISE_INSTALLS_DIR`), Homebrew's `Cellar/herdr/<version>/bin/herdr`, or the Nix store. `herdr update` replaces any other copy in place. mise's registry entry (`mise use -g herdr`, backend `aqua:herdrdev/herdr`) installs `installs/herdr/<version>/herdr`, without `bin/`, so Herdr 0.9.5 does not recognise it and updates it itself (checked live on 2026-11-18); that is why the doctor sends a Herdr owner to Homebrew or Herdr's own installer, not to a new mise install; only a copy already in the `bin/` layout keeps `mise upgrade herdr`. When Herdr changes its test, change this one and that advice with it.

## The five agents

`lib/mifal/harness.py` holds what Mifal knows about each agent: where its home folder is and which variable moves it, which rules file it reads first, and whether it reads `~/.agents/skills` itself. `tests/test_wiring.py` holds each fact as a test. When an agent changes its conventions:

1. Read the agent's docs or source at the new version, and keep the link in the commit message.
2. Change the test first, then `harness.py`.
3. The doctor re-checks the precedence rules Mifal knows on every run and reports the mismatches it recognises, with the fix; it does not start the agent or discover every change in its behaviour.

| Agent | Rules file Mifal writes | Read first instead, when present | Skills | Doctor skill-setting audit |
|---|---|---|---|---|
| Claude Code | `$CLAUDE_CONFIG_DIR/CLAUDE.md` (a block that imports the Guide) | | links in `$CLAUDE_CONFIG_DIR/skills/` | 2.1.316: `settings.json` skillOverrides |
| Codex | `$CODEX_HOME/AGENTS.md` | `AGENTS.override.md`, unless blank | native | 0.166.0: `config.toml` skills.config |
| Droid | `~/.factory/AGENTS.md` | | native | 1.1.0: recorded Home's `settings.json` disabledSkills |
| Pi | `$PI_CODING_AGENT_DIR/AGENTS.md` | `AGENTS.override.md`, then `AGENTS.md`, `AGENTS.MD`, `CLAUDE.md`, `CLAUDE.MD` | native | 1.4.0: `settings.json` skills and root skills-folder `.gitignore`, including the shared Pool |
| OpenCode | `AGENTS.md` in its config folder | `~/.claude/CLAUDE.md` is its fallback when its own file is absent, unless `OPENCODE_DISABLE_CLAUDE_CODE` or `..._PROMPT` is `true` or `1` | native | 1.19.4: global `config.json` then `opencode.json`/`.jsonc`; overridden directory omits `config.json`; permission.skill |

## The routine

One maintainer, several agents. Production is `main`; everything else is short-lived.

1. **Dogfood first.** Try a change in your own setup. A change that proves itself there becomes a pull request here; nothing flows back automatically.
2. **One branch, one worktree, one writer per task.** `git worktree add <folder> -b agent/<who>-<topic> origin/main` (run `git fetch` first; choose a folder outside your clone). Check `git worktree list` before starting, so two agents never share a branch or a folder. Never work in the folder you installed from.
3. **Pull request, then merge.** `main` takes only pull requests whose `mifal` check passed; merged branches delete themselves.
4. **Release on purpose.** Follow Releasing below. For tag-following installs, only a pushed `vX.Y.Z` tag publishes a release; older or branch-following installs and fresh `main` clones receive `main` directly. Production release tags are treated as immutable, so a bad release is fixed by the next one.
5. **Weekly cleanup.** `git fetch --prune`, `git worktree prune`, and `git branch --merged main`; delete a branch only after checking that it holds no commit `main` lacks (`git log main..<branch>`). Remove the worktrees of merged branches.
6. **Never:** force-push, push to `main`, delete a tag, or edit a shipped file inside an installed copy.
7. **Stopping a suite run:** `tests/run.sh` leaves its `unittest discover` child running when you stop the script, so stop that child by its exact pid too (its working folder is `tests/`).

What publishes what: merging a pull request that changes `site/` triggers the Pages deployment; confirm the deployment succeeded before saying the site is live. Only a pushed `vX.Y.Z` tag gives users a new version, if they updated to 0.2.0 or later. Installs on 0.1.x still follow the tip of `main`, and so does any update run with `--branch` or from a clone whose remote has no release tag; a fresh install follows release tags otherwise. Keep `main` releasable.

Words to give a coding agent:

- Start: "In the Mifal clone, create a worktree and branch `agent/<you>-<topic>` from `origin/main`. Do `<task>`. Run `tests/run.sh -q`. Do not push."
- Publish a website change: "Open a pull request for this branch. Wait for the `mifal` check. Show me the diff and screenshots. Wait for my yes, then squash-merge and confirm the Pages deploy passed."
- Release to users: "Raise `VERSION` to X in a pull request. Wait for the `release` workflow to pass. After my yes, merge it, tag that exact merge commit `vX`, push the tag, and confirm the tag's run passed."

## Releasing

`main` is protected: every change goes in by pull request, and the `mifal` check must pass. Release tags `v*` cannot be moved or deleted. Merging to `main` reaches branch-following installs and new `main` clones; an eligible pushed tag advances tag-following installs.

1. `VERSION` holds the release; raise it, in a pull request, for any change users get. For a release built on an integration branch, raise `VERSION` and add its CHANGELOG heading in that branch's first commit, and open the release pull request as a draft then. The `release` workflow runs its checks on a pull request only when the pull request changes `VERSION`, so a release pull request opened at the end meets the release checks only at the end; opened at the first commit, every push runs them.
2. In that pull request, run the full suite, `MIFAL_RELEASE_REHEARSAL=1 /bin/bash tests/run.sh`, under both Pythons, and `/bin/bash maint/rehearse-upgrade.sh <repo> <previous tag>`; the `release` workflow runs both on macOS and Linux when `VERSION` changes. It shares the test files among four Mac parts and two Linux parts (`tests/run_files.py` weighs a slow file by the seconds it took and any other file by its size), and the checks named `release` and `release (Linux)` pass only when every part did. The opt-in adds the historical upgrade and journal tests that need local release tags; tag-free rehearsal checks always run in the default suite. `tests/test_only_what_runs.py` is not opt-in and needs the tag `v0.6.0`, so every job that runs the suite checks out with `fetch-depth: 0`.
   The `mifal`, `shipped`, `mac` and `linux` jobs end with a step that runs even after a failure and reports the job's elapsed time against its `timeout-minutes`, which `maint/ci-time.py` reads from the workflow file, with a warning on the run from 75% of that limit. The report comes at the end of the job: GitHub cancels a job that reaches its limit, and a cancelled job may print no report, so a missing warning doesn't show the job had time to spare. Timing can't fail a job: both of its steps have `continue-on-error: true`, and an unusable clock or an unreadable limit is a warning.
   Before the push that first carries the CHANGELOG entry, have a fresh reviewer check each of its claims, stated causes included, against the repository: a correction pushed later restarts these checks.
3. Merge it, then tag that merge commit `vX.Y.Z` (the `release` workflow checks that the tag equals `VERSION` and sits on `main`) and push the tag. Tags are permanent, so a release found broken is fixed by the next version.
4. Users run `mifal update`: it fetches their clone, previews the managed changes before applying them unless `--yes` is set, and installs the revision it showed. An update from 0.2.3 runs 0.2.3's code, which leaves NOTICE and `third_party/` out; a second `mifal update` completes the payload.

Installs from 0.1.2 or earlier follow the branch, not tags: an update at any later time runs the old code and lands on the tip of `main`, and from then on the install runs the tag-following code. Keep `main` releasable, and keep it at the release commit until you have tagged it, so that landing is a release.

A tag counts only if it is `vX.Y.Z`, sits on the branch the clone tracks, and its `VERSION` file is the tag. A mistyped or off-branch tag is ignored by `mifal update`. Tags are still permanent. A fork that keeps its own commits without tagging follows them with `mifal update --branch`.
