# Mifal 0.6 to 0.8

## Accepted scope
Accepted: "start", after the plan was shown | approved-plan.md

Build three releases of Mifal as approved-plan.md describes: 0.6.0 (Linux, installer defects, current Matt skills, routine updates), the next release (step tracker, lean team lead), a later release (Herdr loop, guarded merge), then the README and validation.

## Design decisions
- 0.6.0 is the base release: Linux, defects of issue 15, Matt's skills at upstream HEAD, routine updates. The step tracker and lean lead are the next release; the Herdr loop and merge are a later release; each gets its own spec.
- A script, not prose, tracks the workflow steps.
- Matt's skills stay as upstream wrote them, except the setting that lets an agent start them. Mifal's rules live in its own layer.
- Ship every finished engineering and productivity skill and no in-progress one. Drop setup-pre-commit. Every shipped skill has one job, one place on the workflow map, and no instruction that competes with the workflow entry.
- Pin upstream HEAD, not the last tag, which is older than the current pin.
- Herdr is the team lead's first channel.
- Mifal may merge once every merge condition holds; per repository, off by default for other users; releases, deploys, deletions, data, security, spending and new dependencies stay human.
Human-grilled: grill-with-docs round-1 | interview.md | sha256:@design@
