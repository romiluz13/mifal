# Sources and maintenance

Mifal's local interface references: content-only adaptations, not the upstream
plugins. Matt's methodology is unchanged. The history of each review is in Git.

## Adapted text

- **Impeccable** 4.13.20, copyright Paul Bakaus and contributors, Apache-2.0,
  [reviewed revision](https://github.com/pbakaus/impeccable/tree/a6ee310ec2cd7dd51334d47a111dd25fc38ecdef)
  `a6ee310ec2cd7dd51334d47a111dd25fc38ecdef` (2026-12-24). First adapted at
  4.8.0, `4f956490f0056ae1ff5ea80372cf56e83c001d3c`; last full review of the
  text at 4.9.2, `d41d9860b0094dcb68030657da63461212835aaa`.
- **LottieFiles motion-design** 1.0.0, copyright LottieFiles, MIT,
  [reviewed revision](https://github.com/LottieFiles/motion-design-skill/tree/d77a9fc8cb371cab1ba5420df5bfd232cd14c9bb)
  `d77a9fc8cb371cab1ba5420df5bfd232cd14c9bb` (2026-12-06), adapted at
  `f9a8a041b85185ee4881b3471d3415e939aac772`.

The licence texts are in `licenses/`. The motion reviewer's brief,
`team-lead/references/judges.md`, adapts both. The visual judge, the direction
round, static-before-motion and prototype token controls are Mifal's own.

## Mifal's own, with sources linked inline

`scroll-media.md`, `scroll-video.md` and `engines.md` cite their sources where
they use them (research of 2026-12-02; audit of scroll-animation and
scroll-craft by reading only, 2026-12-03). The only borrowed code is the ffmpeg
flag set from scroll-craft (MIT), too small to carry a licence text. Pins, all
MIT unless a row says otherwise: gsap-skills
`aed9cfd3277740755f6bfc1155c7aa645403b760`, scroll-animation
`d9178e3817e21d5224f330a72c3658bc49b43540`, scroll-craft
`75d81f74e83692add18cd7a8a8e078b8a887a579`, mengto/skills
`7663ebfa9e663caf1b5e82952a8ae66fa8ede287`, scrolly-video
`164a40cd0507ddc83b4294dd831f36524a2f392f`, threejs-skills
`0e181866f095b5f06d005133876e926515390d95`.

WebKit source, which that does not cover, was read at
`404b744c3766ac48be04d27c7ccd656892cbca99`.

## We do not take

- A second lifecycle: mandatory context files, confirmation steps, decision
  pages, concept rolls, catalog worlds, comp build paths or their choice rounds.
- Binary launcher, hooks, engine, live mode, loop, MCP, site checks, journey,
  account or browser-extension tooling.
- Capture and measuring verbs (shot, measure, first-viewport, font-fetch,
  alignment): `look.py` and agent-browser capture instead.
- Judging committed screenshots when the app cannot run.
- Categorical visual bans, over a pinned brief included.
- Scores and saved critique reports.
- Mandatory three-layer motion, universal linear or opacity bans, fixed
  one-third constraints and contradictory stagger limits.
- Running a source's tools outside the shell sandbox.
- A headless-question wording (the Guide covers it), reload-after-compaction
  rules (Matt owns the process) and a WebKit focus workaround.
- Verify-from-goldens and per-surface modes: already covered.
- unslop, Emil Kowalski's skill, an image-sequence skill and a three.js template
  pack: found, not adopted.
- MengTo, Emil and Pro Max generators as default owners; use one reference only
  for a concrete gap.

## Refresh

An update from upstream is a reviewed change: compare the changed sections with
the revisions above, keep these refusals, accessibility and runtime precedence,
update `third_party/` and rerun the skill and layout checks. A reviewed revision
is evidence, not an automatic update target.
