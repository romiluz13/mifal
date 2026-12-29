# Installing Mifal

How to install, update and remove Mifal, what it writes, and how it treats files that are yours. The [README](../README.md) has the short version.

- [Before you install](#before-you-install)
- [Install](#install)
- [What gets written](#what-gets-written)
- [Your rules files](#your-rules-files)
- [Your own skills and edits](#your-own-skills-and-edits)
- [Update](#update)
- [Go back to an older release](#go-back-to-an-older-release)
- [Uninstall](#uninstall)
- [Several Homes of one agent](#several-homes-of-one-agent)
- [A linked Codex Home](#a-linked-codex-home)
- [A skills folder on another disk](#a-skills-folder-on-another-disk)
- [Which skill wins, and skill filters](#which-skill-wins-and-skill-filters)

Five words this page uses:

- **Guide**: the rules Mifal gives each agent.
- **Home**: an agent's own folder, such as `~/.claude`.
- **Pool**: `~/.agents/skills/`, the one skills folder your agents share.
- **Marked block**: the part of a file between Mifal's `mifal:begin` and `mifal:end` lines.
- **Manifest**: Mifal's record of everything it wrote.

## Before you install

Check these six points first:

- **System.** macOS and Linux are supported; the installer refuses other systems.
- **Tools.** You need git and Python 3.9 or later; check them with `git --version` and `python3 --version`. On a Mac, `xcode-select --install` provides both; on Linux, use your distribution's package manager. The review snapshot and the team lead's Git evidence need Git 2.45 or later; an older Git installs with a warning.
- **Agents.** Mifal wires five agent families: Claude Code, Codex, Droid, Pi and OpenCode. Other tools, Gemini say, are not served.
- **Herdr.** If Herdr is missing and Homebrew is on your PATH, the installer runs `brew install herdr`, and the dry run shows that line first. Without Homebrew, the installer downloads Herdr's install script, shows its checksum and asks before running it; without a terminal it stops unless you pass `--herdr-script`. If that install is tried and fails, and leaves no Herdr behind, Mifal is installed all the same, and its last line names the command that installs Herdr. If it leaves one that is too old or does not run, the installer stops and Mifal is not installed.
- **PATH.** The install puts the `mifal` command in `~/.local/bin`; if that folder is not on your PATH, the installer prints the line to add to your shell's startup file.
- **The clone.** Keep the clone you installed from: `mifal update` and `mifal doctor`'s completeness check read it. Deleting it leaves the installed skills and rules in place, but you would then clone Mifal again to update.

## Install

1. Clone the release you want. The [README](../README.md#quickstart) has the commands.
2. Run `./install.sh --dry-run` in the clone. It lists every file, link and Marked block the install would write, and changes nothing.
3. Run `./install.sh`. A skill of yours with one of Mifal's names is moved to a backup first; see [Your own skills and edits](#your-own-skills-and-edits). Its last lines name the agents it wired, and any it did not, with the way out.
4. Run `mifal doctor` to check the result. Each failure it reports comes with its fix.
5. Open a wired agent and ask for engineering work. For a team in panes, start the session inside Herdr (`herdr`) or in a Herdr Desktop terminal, and ask for a team.

### Choose the agents

The installer looks for each agent's program on your PATH and for its home folder. It can still skip or refuse one it finds, when writing there is not safe.

- `./install.sh --harness codex --harness pi` wires only the ones you name, on a first install. A reinstall keeps what was wired before.
- `--home NAME=PATH`, repeatable, names one Home of one agent. For an agent named this way only the Homes you name are served, so a stray `CODEX_HOME` adds none. Every other agent is still found by detection. See [Several Homes of one agent](#several-homes-of-one-agent).

### What `mifal doctor` does

Doctor does not intentionally edit your files or use the network, and it runs none of your agents.

- **It names the rules files.** For each agent Mifal serves, it says which file holds Mifal's block. It also lists agents it found but did not serve.
- **It reads settings as data.** It opens only the [declared skill-setting files](#which-skill-wins-and-skill-filters), uses only their skill keys and prints no unrelated values. A check of the file's name and type refuses known credential files; [TRUST.md](TRUST.md#doctors-skill-filter-audit) has the limits.
- **It reads two Codex files for Mifal's own part:** `config.toml` for the marked key, and `hooks.json` for that Home's hooks. See [A linked Codex Home](#a-linked-codex-home).
- **It checks the install.** It runs the installed validator's selfcheck, and one local `git ls-tree` of the recorded revision in your clone. Lazy fetching is off, so a partial clone is never filled in.
- **It asks Herdr** for `status --json`, `--version` and `api schema --json`; Herdr reads its own configuration to answer.
- **It checks for one updater.** It runs `--version` of every `herdr` and `hc` on your PATH, and of `herdr-app`. A copy that updated itself inside mise's or Homebrew's folder fails. It does not run `hc server status`, which can start herdr-core.

## What gets written

This is the list with all five agents, default paths and no conflict:

<!-- writes:begin -->
| Where | What Mifal writes |
|---|---|
| `~/.agents/mifal/` | The engine: the `mifal` command and its library, the experimental Herdr adapter and tools, the Guide (`AGENTS.md`) and the Manifest; 49 files |
| `~/.agents/skills/` | 36 skills, 307 files |
| `~/.local/bin/mifal` | A link to the engine's `mifal` command |
| `~/.claude/CLAUDE.md` | A Marked block that imports the Guide |
| `~/.claude/skills/` | 36 links, one per skill, into `~/.agents/skills/` |
| `~/.codex/AGENTS.md` | A Marked block holding the Guide |
| `~/.factory/AGENTS.md` | A Marked block holding the Guide |
| `~/.pi/agent/AGENTS.md` | A Marked block holding the Guide |
| `~/.config/opencode/AGENTS.md` | A Marked block holding the Guide |
<!-- writes:end -->

- **Where.** Mifal writes under your home folder. A folder that leads outside it is refused, unless you pass `--allow-root-outside-home`.
- **Herdr.** The dry run also shows how Herdr would be installed. Herdr's own files are outside what Mifal can roll back.
- **Folders.** Folders Mifal creates are recorded, and removed on uninstall once they are empty.
- **Licences.** `~/.agents/mifal/NOTICE` and `~/.agents/mifal/third_party/` record where each component comes from, with most licence texts. The adapted frontend references carry theirs in the installed frontend-design skill.

## Your rules files

Mifal never replaces a rules file. It adds only its own Marked block and leaves the rest as you wrote it, so your own rules belong in the same file, outside the block.

Some setups need a closer look:

| What Mifal finds | What it does | Your way on |
|---|---|---|
| Codex has a non-blank `AGENTS.override.md` | Skips Codex and names the file it reads now | Move what you want to keep into `AGENTS.md`, remove the override, install again |
| Pi reads a `CLAUDE.md` | Skips Pi and names the file it reads now | Copy what you want to keep into Pi's `AGENTS.md`, install again |
| OpenCode reads `~/.claude/CLAUDE.md`, with your own lines in it | A first install goes on with a note; later runs stop once | See [OpenCode](#opencode-and-your-claudemd) |
| The rules file is a link | Never writes through it | See [Linked rules files](#linked-rules-files) |

### OpenCode and your CLAUDE.md

OpenCode reads `~/.config/opencode/AGENTS.md` first and falls back to `~/.claude/CLAUDE.md`. When the first file is missing, Mifal writes its block there. From then on OpenCode no longer reads the `CLAUDE.md`. Mifal never edits `opencode.json`.

If `~/.claude/CLAUDE.md` holds anything besides Mifal's block, the preview names it. Copy what you want to keep into `~/.config/opencode/AGENTS.md`.

- **A first install** prints this as a note and goes on.
- **A reinstall or `mifal update`** that would write the OpenCode file stops on it once, with nothing changed. The message ends with the way to accept: run again with `--overwrite-edits`, or `mifal update --overwrite-edits`.

In every case `~/.claude/CLAUDE.md` stays as it is: Mifal neither moves it nor saves a copy.

### Linked rules files

In some setups, dotfiles for example, an agent's rules file is a symbolic link. Mifal writes nothing through a linked rules file ([ADR 0004](adr/0004-never-write-through-a-linked-rules-file.md) says why). What happens depends on the link:

- **It leads to a file Mifal writes.** The agent is served through its link.
- **It is a Codex Home's.** That Home is served through [a marked key in its own `config.toml`](#a-linked-codex-home).
- **It is any other agent's, not served yet, and you did not name it.** That agent is skipped and the others are installed. The last lines say "Not wired" with the way out, and `mifal doctor` warns the same.
- **The agent is already served, or you named it** with `--harness` or `--home`. The install stops with nothing written.

To wire a skipped agent, replace the link with a regular file and run the installer again. The agent then reads its own copy.

## Your own skills and edits

Skills of your own can live beside Mifal's in `~/.agents/skills/`. Skills with other names than Mifal's are never touched.

**Mifal's skill names are reserved.** If a skill or skill link of yours has one of those names:

- a first install moves yours to `~/.agents/mifal/backup/`, when that is safe;
- an update or reinstall that reserves a name you already use stops, lists each clash and changes nothing. Run it again with `--overwrite-edits` to have yours backed up first;
- `mifal uninstall` puts a backup back only when its old place is free. Otherwise the backup is kept and reported;
- `mifal doctor` notes how many backups exist.

**A file you edit after the install is yours.** A reinstall stops before overwriting it. With `--overwrite-edits` it first saves a copy in `~/.agents/mifal-saved/`. Files you add inside a Mifal skill's folder are kept on update and uninstall.

**An unsafe place stops the install.** If the engine folder or a rules file cannot be written safely, the install refuses.

### A linked skills folder

A skills folder can be a link, for example when a second Claude Home shares the first one's skills.

- **A link to a real folder in your home** is written through. Mifal puts its links in the folder behind it and leaves your link and your own skills alone. `mifal uninstall` removes only Mifal's links.
- **A link that points outside your home** needs `--allow-root-outside-home`.
- **A broken link, or one to a file or to another link,** stops the install, and nothing is written. Point it at a real folder, or leave that agent out by naming the others with `--harness`.

## Update

One command moves Mifal to the newest release:

```sh
mifal update
```

It works in three steps:

1. It fetches in the clone you installed from.
2. It picks the newest release tag (`vX.Y.Z`, never a pre-release), so commits on `main` that are not released yet are not offered. If the clone's remote has no release tags, it follows the recorded upstream branch instead.
3. It shows the changes and asks before it applies them, unless you pass `--yes`.

A release the install already includes is never downgraded. A file of Mifal's that you edited, or a skill of yours with a newly reserved name, stops the update with nothing changed; see [Your own skills and edits](#your-own-skills-and-edits). From 0.7.0, read [Updating from 0.7.0](#updating-from-070) first.

**Every agent and Home is planned again,** also one that was skipped before, so all your Homes move to the new release in one run. An install from before 0.3.0 that skipped OpenCode picks it up this way if its folder exists. A skipped Home whose folder is gone stays skipped, with nothing written there, until you name it with `--home`.

### When there is no newer release

`mifal update` moves to no new release. If nothing needs repair, it prints "Mifal is up to date". It looks for two things:

- **Missing files.** If the install lacks files its release installs, the update lists them and adds them once you confirm.
- **A Codex Home that waited for its hooks.** Agents served through `config.toml` or through a link are checked again, so a Home gets its key once those hooks are gone. This happens only if at least one agent is served that way, or waits to be.

In both cases the update plans every recorded Home again, so it also wires an agent that was skipped before and can be served now. It shows the changes and asks first.

In every other case it changes nothing, with or without `--overwrite-edits`. To add an agent that was skipped, or one you installed since, run `./install.sh` in your clone. Doctor gives that advice too. For a skipped OpenCode that now reads your own lines in `~/.claude/CLAUDE.md`, it prints:

```text
WARN guide opencode: found at ~/.config/opencode, not served
     fix: run `CLONE/install.sh --overwrite-edits`; OpenCode then reads ~/.config/opencode/AGENTS.md, not ~/.claude/CLAUDE.md
```

If the skipped Home's folder is gone, the fix names it, here with `--home opencode=PATH`. Without lines of yours in `CLAUDE.md`, the fix leaves out `--overwrite-edits`.

### What stops an update

| In the clone | What happens | Your way on |
|---|---|---|
| Uncommitted changes to tracked files | The update refuses | Set them aside, for example with `git stash`. A commit of your own stops the update too, as the next row says |
| Your own commits, so that the release is not a fast-forward | The update refuses | Install from a fresh clone |
| An untracked file where the release adds one | Git refuses, the update rolls back and your file is kept | Move the file out of the clone |
| A file Git ignores where the release adds, renames or copies a tracked file, changes its type, or needs a folder | The update lists each file, says "Nothing was changed" and stops | Move it out of the clone and update again, or use `--overwrite-edits` |

Other untracked files do not stop an update.

**Ignored files are checked twice:** while the update plans, and again after you approve. At the first check the fetch has already updated the clone's Git data, but nothing of yours is written. A file you create after the second check is not covered: Git can replace it, the update has not saved it, and nothing restores it.

**With `mifal update --overwrite-edits`,** each ignored file it found is first saved under `~/.agents/mifal/backup/`.

- If the fast-forward then fails, each file goes back when its place is free. Otherwise it stays in the backup folder, and the update says so.
- After a good update the copy stays in the backup folder, because the release's file is now in its place. `mifal uninstall` keeps the copy and says so.

### After an interrupted install or update

The next `mifal update` or `mifal uninstall` rolls it back. If either ends in an error or the shell finds no `mifal`, run `./install.sh` in the clone Mifal was installed from, which rolls it back too. So does an install from a clone of the version you had before, or a newer one. An install from an older clone, of 0.3.0 or later, refuses while an interrupted one is pending.

### After an interrupted uninstall

The installer, `mifal update` and `mifal doctor` name the command that finishes it. Run that command before anything else; until then `./install.sh` refuses.

### Two Mifal blocks in one rules file

`mifal doctor` names the file. With 0.8.0 or later, `./install.sh --overwrite-edits` in the clone saves a copy of it and leaves one block; everything outside the blocks stays. An older version refuses: delete all but the block you did not edit yourself, then run `mifal update`.

### Updating from 0.7.0

The update from 0.7.0 runs 0.7.0's code. If it stops because a Mifal block changed, or because a skill folder is now a link of yours, do not use `mifal update --overwrite-edits`: it breaks the install. Run `git pull --ff-only` in your clone, then `./install.sh --overwrite-edits`. The [0.7.1 changelog entry](../CHANGELOG.md) says how to repair an install where the flag already ran.

### Updating from 0.2.3

The first run of an update from 0.2.3, or from a local 0.2.4 build, uses the old release's code. The protection described above starts with 0.3.0, so look at two things first:

- **Your skills in `~/.agents/skills/`.** The old code moves a skill with a newly reserved name into `~/.agents/mifal/backup/` and carries on, without stopping.
- **Ignored files in the clone,** at paths a release might add. The old code does not check for them, and the release's file can overwrite yours.

Then run `mifal update` twice. The first run installs the new release without its licence files; the second lists them and adds them once you confirm. `mifal doctor` warns until then.

An install made by 0.2.x kept one Home per agent. The next install or update rewrites that record in the new shape and keeps every recorded Home. A Manifest that cannot be read that way stops the run with nothing written.

## Go back to an older release

There is no rollback command: you uninstall, then install the older release. On Linux you can go back to 0.6.0 and no further, because older releases refuse Linux.

1. Run `mifal uninstall`. It keeps your edits and your own skills.
2. Clone the older release tag: `git clone --branch v0.6.0 https://github.com/romiluz13/mifal.git`.
3. Run `./install.sh` from that clone, with `--harness` for each agent you want wired.

Your own text and skills stay on disk through all three steps, though not always in place:

- **Skill files with a Mifal name** (your own skill, one of Mifal's you edited, or a file you added to one) are moved by the older installer to `~/.agents/mifal/backup/`. They come back when you uninstall that version.
- **A file you edited in `~/.agents/mifal/`,** such as the Guide, is kept by uninstall. The older installer then stops because the folder "exists but holds no Manifest". Move that folder aside and run it again.

In a rules file, Mifal's block may end up below your own text where it stood above it before, because uninstall takes the block out and the next install adds it at the end.

**OpenCode after going back to 0.2.3.** Uninstall removes the `~/.config/opencode/AGENTS.md` Mifal created; if it holds your own lines, only Mifal's block is taken out. What 0.2.3 does next depends on your files:

- If `~/.claude/CLAUDE.md` exists and `~/.config/opencode/AGENTS.md` does not, it skips OpenCode, which then reads the `CLAUDE.md`.
- Otherwise it writes its block into `~/.config/opencode/AGENTS.md`, which OpenCode reads first.

**Uninstall first.** Do not run an older clone's installer over a newer install:

- `./install.sh` from a clone of 0.3.0 or later refuses, changes nothing and names both versions, even while an interrupted install is pending. Use `mifal update`, install from a newer clone, or run `mifal uninstall` first if you want the older version.
- A clone of 0.2.3 or earlier has no such check and installs its older version over the newer one. Use `mifal update` instead.

## Uninstall

Look at the dry run first. It prints what would be removed or restored, and changes nothing:

```sh
mifal uninstall --dry-run
mifal uninstall
```

What uninstall does with your files:

- **It removes** the recorded files, links and Marked blocks that are unchanged, in every recorded Home. Each Home is then left byte for byte as it was. A linked Codex Home loses only the marked key.
- **It keeps** whatever you edited after the install, with its backup, and any path that now leads elsewhere, and says so.
- **It restores** a backup only if its old place is free, and reports what it keeps.

**One install per home folder.** A Manifest belongs to the home that installed it, and Mifal refuses to act on another home's. If `~/.agents/mifal` is a link into another home's install, remove the link first.

**After 0.3.0 or 0.3.1.** If one of these recorded your own Claude link as Mifal's, uninstall removes the link while it restores your skill folder. Recreate it with `ln -s ~/.agents/skills/NAME ~/.claude/skills/NAME`. If you installed with `--home claude=PATH`, use `PATH/skills` in place of `~/.claude/skills`, for each Claude Home you named. Installs from 0.3.2 on back up and restore your links.

Herdr stays installed after uninstall, because other tools may use it. If Mifal installed it with Homebrew, remove it with:

```sh
brew uninstall herdr
```

If Mifal installed it with Herdr's own script, uninstall prints the command for that route.

## Several Homes of one agent

An agent can have several Homes: a work and a personal Codex account, or two Claude Code configurations. One install serves them all.

1. Run `./install.sh`. If it finds the folder of another account, it lists it and prints one command that serves them all, the default Home first. `mifal doctor` prints the same.
2. Remove any account you do not want from that command, and run it. You can also write it yourself, with `--home NAME=PATH` for each Home.

A printed command includes `--allow-root-outside-home` when a folder it covers lies outside your home. Each Claude Home gets its own skill links; every other agent keeps reading `~/.agents/skills/`.

**What counts as another account:** a `~/.codex-*` or `~/.claude-*` folder with that agent's own configuration. Other tools keep a `settings.json` of their own, so a Claude folder counts only with a sign of use: `CLAUDE.md`, `.claude.json`, `.credentials.json`, `projects` or `history.jsonl`.

**Left out, and named:** folders with backup, bak, old or copy as a whole word between `-`, `_` or `.` in their name, Homes that could not be wired, and Homes that hold something Mifal cannot read.

**What doctor says about them.** It prints one line per recorded Home. If a Home that is not recorded links to or imports a shared rules file that a recorded Home reads, it says "reads PATH, not served by this install".

### Reinstalling with several Homes

- **Naming fewer Homes drops none.** A reinstall plans the recorded Homes and the ones you name. Only `mifal uninstall` drops one.
- **A stop in one Home stops the whole run** before any write, so one run over all your Homes is all or nothing.
- **A deleted Home that was wired** is planned again, and its folder is recreated.
- **A deleted Home that was skipped** stays recorded as skipped, and nothing is written there until you name it again with `--home`. To drop it, uninstall.

## A linked Codex Home

When a Codex Home's `AGENTS.md` is a link to a shared file, Mifal serves that Home without touching the link. It adds one marked `developer_instructions` key at the top of that Home's own `config.toml`. This happens for a Home that was detected and for one named with `--home codex=PATH`. [ADR 0005](adr/0005-a-marked-developer-instructions-key-for-a-linked-codex-home.md) has the reasons.

- **Your link stays a link.** The shared file is never written, and your edits to it keep reaching every Home that reads it.
- **Every other byte of `config.toml` is kept.** Update and uninstall touch only the marked block, so a model or provider change you make later survives.
- **It is checked before it is written.** A real TOML parser reads the whole document first, so Mifal never writes a config Codex cannot read. A copy of the file that only you can read is saved under `~/.agents/mifal/backup/`.
- **What is not proven.** Mifal checks its own block against the Manifest and never prints your config's values. It does not verify that a session loaded the key, which is up to Codex.

**When the key is refused.** Mifal adds no key if `config.toml` is itself a link, already sets `developer_instructions` anywhere, or would not parse with the key added. A Home that is not served yet and that you did not name is then skipped, with the reason, and the other agents are installed. A Home that you named, or that is already served, stops the install with nothing written.

### Your Codex hooks

Mifal never edits or runs a hook, a settings file or another tool's session-start line. The marked key is its one settings write. Before writing it, Mifal reads that Home's `hooks.json` and the `[hooks]` table in `config.toml`, as data:

| What it finds | What happens | Your way on |
|---|---|---|
| No `SessionStart` hook, or only Herdr's own: `bash 'CODEX-HOME/herdr-agent-state.sh' session`, from `herdr integration install codex` | The key is written | None needed |
| A `SessionStart` command that names the Guide, or one Mifal cannot classify | The Home is **pending**: no key, the reason is recorded, doctor warns, and every run checks again | Remove the hook, then run `mifal update` |
| A hook file or `[hooks]` table Mifal cannot read | The Home is **unknown**: no key, and doctor fails with the fix | Repair the file |
| A hook that appears later, beside a key Mifal wrote | The next install or update is held | Remove the hook, or run `mifal uninstall` |

## A skills folder on another disk

Skip this part unless your skills folder, or another folder Mifal writes to, is on another disk than `~/.agents/mifal`, or is bound in from elsewhere as a container's mounts are.

**Mifal never moves a file, link or folder of yours between filesystems.** So on another disk:

- The skills folder must not hold a skill of your own with a Mifal name, not even a link or an empty folder.
- A file of Mifal's that you edited cannot be saved away with `--overwrite-edits`.

In both cases the install stops before it writes anything and names the path. Move it out of the way yourself. If the system refuses a move of your file, as with a bound folder, the run is rolled back and nothing of yours is copied.

**Mifal knows a disk only after one install made with it mounted.** After you move a folder to a disk, install once there. An install made by 0.6.0 recorded no disks, so mount every disk it used before you update or uninstall it. An unmounted one is not noticed until this version has installed once with its disks mounted.

### When a disk is not mounted

Install, update, recovery and uninstall stop, and nothing is written. Choose what fits:

| Your case | What to do |
|---|---|
| The disk can be mounted | Mount it and run again |
| You copied the disk here, or made the folder a plain one on purpose | Run `mifal uninstall`, then the install command the stop prints |
| The disk is gone for good | Run `mifal uninstall --disk-gone`, then the install command the stop prints if you want Mifal back |

`--disk-gone` leaves what was on the disk, names each path it left, and undoes the rest. While no disk is missing, the flag changes nothing.

**How Mifal decides that a disk is missing.** A folder that was on another disk is now on your home's filesystem, or a recorded mount point is no longer one. There is one exception for uninstall and recovery: if something Mifal recorded under that mount point is there with its recorded bytes, the disk counts as copied here, and they go on. A recorded path that is not found there is named and left, and the run says that Mifal's files stay on the disk if it comes back.

**That exception covers only Mifal's own files.** Uninstall never puts a saved file of yours back into a folder that is not on its recorded disk; it stops instead. Mount the disk. If you copied the disk here, move the saved file back with the commands it prints.

**If a disk you gave up on comes back,** what Mifal wrote is still on it, and an install stops. On that disk, delete Mifal's skill folders and skill links. In a rules file or `config.toml`, delete the lines from `mifal:begin` to `mifal:end` and keep everything else.

## Which skill wins, and skill filters

When a skill of yours and a Mifal skill share a name, the agent decides which one it uses. Mifal does not move its links to change that. This is what each agent documents, for the versions in [the recorded live check](TRUST.md#the-recorded-live-check):

- **Claude Code**: personal skills (`~/.claude/skills`, where Mifal's links are) win over a project's `.claude/skills` skill of the same name.
- **Pi**: a project skill wins over `~/.pi/agent/skills`, which wins over `~/.agents/skills`; the first discovered name is kept with a warning.
- **Droid**: project and project-plugin skills win over personal ones; it keeps one effective copy and shows the others as overridden. Where `~/.agents/skills` falls against `~/.factory/skills` is not documented.
- **Codex**: no precedence is documented; two skills with one name both appear in its selectors.
- **OpenCode**: no precedence is documented; its source logs a duplicate name and keeps one copy, and which one is not deterministic.

So a project skill named like a Mifal skill replaces Mifal's on Pi and Droid, not on Claude Code, and is listed beside it on Codex.

### Settings that can hide a skill

`mifal doctor` audits these user settings in every wired Home recorded in the Manifest. Paths in the table are relative to that Home, except the shared Pi Pool file.

| Agent and supported source version | Declared files | Skill keys |
|---|---|---|
| Claude Code 2.1.316 | `settings.json` | `skillOverrides` |
| Codex 0.166.0 | `config.toml` | `[[skills.config]]`: path or name, enabled |
| Droid 1.1.0 | `settings.json` | `disabledSkills` |
| Pi 1.4.0 | `settings.json`, `skills/.gitignore`, `~/.agents/skills/.gitignore` | `skills`: !glob, +exact, -exact; ignore rules |
| OpenCode 1.19.4 | Global directory: `config.json`, `opencode.json`, `opencode.jsonc`; overridden directory: `opencode.json`, `opencode.jsonc` | `permission.skill`, including matching global permission rules |

- **A hidden Mifal skill** gets `WARN … configured exclusion detected` with the file, the key and `fix:`. Removing the entry removes that warning.
- **Malformed or unreadable settings** get a repair action and `unknown`. A missing file or no skill key adds no warning.
- **File formats.** Claude and Pi settings use JSON. Droid also accepts comments but rejects trailing commas, while OpenCode accepts both.
- **What is not read.** Claude's project, local and managed settings, and other agents' project and session layers. The coverage note states the supported schema; it is not a check of the version you run, or a promise that the agent loads a skill. [TRUST.md](TRUST.md#doctors-skill-filter-audit) details precedence and limits.

For Pi:

- The audit handles ordinary globs and exact paths, and root `.gitignore` rules with parent-directory pruning. Complex pattern syntax is reported as unknown.
- Pi also reads nested ignore files, `.ignore` and `.fdignore`; doctor does not.
- A Pool exclusion can coexist with another discovered copy, so a warning does not prove the skill is absent.
- If your skills folder is a git repository, put names you want Git alone to ignore in `.git/info/exclude`; Pi does not read it.
