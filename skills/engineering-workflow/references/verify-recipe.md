# A project's `verify` skill

`verify` checks a change on the running product, the way a user or caller meets it. The skill belongs to the project: Mifal installs no `verify` skill, and never a global one, which Claude Code would run in place of the project's own.

## With none

Check the running product by hand where you can and say so. Put the ready text of a `verify` skill in the retro as a candidate: the text under its own heading in the retro file, and a candidate that points to it. Write it only when the request, the agreement or the repository's rules ask for it, because Claude Code then has every teammate's session run it before commits.

## Writing one

- Real files in `.agents/skills/verify/`, and a link from `.claude/skills/verify` to them: Codex reads the first, Claude Code the second. Where a real `.claude/skills/verify` folder exists already, use it and link the other way.
- `SKILL.md` with `name: verify`, a description that says when to run it, and one script it runs.
- The script does four things: **launch** the product in a throwaway place, **drive** it as a user would, **observe** what a user sees (output, exit status, a file, a response), **clean up** only what it made. It exits non-zero on any failure.
- Keep it quick, and say in `SKILL.md` when to skip: Claude Code runs a skill named `verify` before each commit that is not only docs or tests.
- Before you trust it, plant one break in the product: the script must turn red. Remove the break.
- Evidence goes in an ignored folder, so a run leaves the tree clean.

The planted break is borrowed from pstack's verification skills (cursor/plugins).
