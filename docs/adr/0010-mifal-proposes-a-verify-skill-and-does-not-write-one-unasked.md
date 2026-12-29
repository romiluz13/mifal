# Mifal proposes a project's `verify` skill, and does not write one unasked

A project's `verify` skill says how to run the real product and check it. Mifal uses the one a project has. When there is none, the lead checks by hand where it can and puts the ready text of one in the retrospective, without stopping to ask. It writes the skill only when the request, the team's agreement or the repository's rules ask for it.

Writing it unasked would look helpful, but Claude Code runs a skill with that name before commits, so the file changes how every later session works in that repository. That is a lasting change to skills, which the human keeps.

Mifal also never installs a `verify` skill of its own in the home folder: there it would hide every project's own.
