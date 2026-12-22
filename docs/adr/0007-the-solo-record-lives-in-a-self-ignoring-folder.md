# A solo task's record lives in `.mifal/` in the worktree, which ignores itself

A solo task that edits files needs a record that is private to its worktree and never shows in `git status`. The Git folder looked right, but Codex's workspace sandbox mounts it read-only (seen on Linux with codex-cli 0.179.0), so a supported Harness could not write the record. `mifal flow` creates `.mifal/` with its own `.gitignore` holding `*`. No file of the user's is edited, and evidence can sit beside the record.

A worktree holds one open record. Starting a second task is refused until the first is finished or stopped, and two tasks at once use two worktrees. A team keeps its record in its team folder instead.

Rejected: the Git folder (above), the home folder (it separates the record from the worktree it describes), and an entry in the project's own `.gitignore` (it edits a user's file).
