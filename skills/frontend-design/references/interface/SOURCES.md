# Sources and maintenance

This is Mifal's local interface specialist, not an upstream Impeccable or
LottieFiles plugin installation. Matt's upstream methodology is unchanged.
The local prose adapts selected reviewed guidance, with these sources:

- Impeccable 4.13.20, copyright Paul Bakaus and contributors, Apache-2.0,
  revision `a6ee310ec2cd7dd51334d47a111dd25fc38ecdef` (the repository's
  package.json at that revision; the last full review of text was at the untagged
  revision `d41d9860b0094dcb68030657da63461212835aaa`, 4.9.2): entry, shape, operate, craft-floor and animate, first adapted
  at 4.8.0 revision `4f956490f0056ae1ff5ea80372cf56e83c001d3c`. [Repository](https://github.com/pbakaus/impeccable/tree/a6ee310ec2cd7dd51334d47a111dd25fc38ecdef).
  The 2026-11-01 review of changes since `bbcb29d9dee6c94915d760bcfc36818ad5be66ad`
  adopted mode-scaled ambition and driving each interactive state; it declined
  the craft-floor exception that keeps marked bans above a pinned brief.
  The 2026-11-18 review of changes since `4f95649` read the changed animate
  and the new new-work, new-work-world, critique-rubric and motion-reviewer
  files. It adopted the hover rule, motion evidence judged by a fresh
  reviewer in at most two rounds, product questions before any look, and
  references that set the craft bar rather than the style. It declined the
  concept-seed roll, decision server, catalog worlds, comp build paths, CLI
  motion capture (agent-browser captures instead) and Nielsen scoring. The
  visual judge, static-before-motion order and prototype token controls are
  Mifal's own, from its 2026-11 research on design agents.
  The 2026-12-06 review of changes since `d41d986` (1289 commits; the
  repository's package.json reads 4.13.1 at that revision) read the changed reference files, the release
  notes and the commit subjects, not the engine source. Most of the change is
  tooling Mifal excludes (shot, measure, first-viewport and font-fetch verbs,
  saved critique reports, site checks, loop and MCP) and rule compaction. It
  adopted one rule, to ask before replacing factual copy the product already
  states. It declined the new side-stripe and loaded-symbol bans as categorical
  visual bans, and the verify-from-goldens, per-surface mode and critique
  numbering changes as already covered or tooling.
  The 2026-12-12 review of 4.13.1 to 4.13.8 (`d5d8b752`) read the
  changed reference files and adopted nothing: the changes are rule compaction,
  tooling and live mode, plus a three-layout choice round for a new page, a step
  for a named catalog world and checking committed screenshots when the app
  cannot run, all declined. No adapted rule was removed or reversed.
  The 2026-12-23 review of `d5d8b752` to `e5dff61` (release skill-v4.13.20
  plus later commits, which change only critique.md among the references) read
  the changed reference, agent and entry prose. It adopted locale-aware casing
  (harden), recapturing fixed regions and rejecting outdated captures
  (new-work), rejecting wrong-page captures (critique), alternatives on the real
  page (new-work-world) and quoting page and repository text in commands (entry).
  It declined alignment measuring and other engine, hook, plugin, live and comp
  tooling (agent-browser still covers capture), including live mode's
  repository-root edit limit; the headless-question wording (the Guide covers
  it); reloading the build reference after compaction (Matt owns the process);
  and a WebKit focus workaround. No adapted rule was removed or reversed.
  The 2026-12-24 review of `e5dff61` to `a6ee310` (43 commits, still 4.13.20)
  read the two changed skill files and the commit subjects, and adopted
  nothing. It declined the rule that the user picks a new look on the decision
  page before any code, and running the concept roll and that page outside the
  shell sandbox: both belong to the concept-seed and decision-page tools Mifal
  excludes. The rest is CLI, account, journey and browser-extension tooling.
- LottieFiles motion-design 1.0.0, copyright LottieFiles, MIT, revision
  `d77a9fc8cb371cab1ba5420df5bfd232cd14c9bb`: main, context-adaptation and
  quality-checklist, adapted at `f9a8a041b85185ee4881b3471d3415e939aac772`.
  [Repository](https://github.com/LottieFiles/motion-design-skill/tree/d77a9fc8cb371cab1ba5420df5bfd232cd14c9bb).
  The 2026-11-18 review of the changes since found only a handoff to the
  hosted Creator MCP for file exports; engines.md lists it as an explicit
  choice, and no prose was adopted. The 2026-12-06 review of the two later
  commits (`4cc6b0d`, `d77a9fc`, revision `d77a9fc8cb371cab1ba5420df5bfd232cd14c9bb`)
  found only per-client install commands for that same handoff; no prose was
  adopted.
- 2026-12-02 scroll-media review: scroll-media.md is Mifal-written from the
  sources linked inline (WHATWG, MDN, gsap.com, Astro, WebKit, web.dev, W3C,
  ffmpeg, Khronos, Apple, Archibald and the community sources it tags); no
  third-party prose was copied, and the only borrowed code is the ffmpeg flag
  set credited inline to scroll-craft (MIT), too small to carry a licence text,
  so the file is listed under Mifal's own provenance entry. Pointers pinned in engines.md, all
  MIT unless stated: gsap-skills `aed9cfd3277740755f6bfc1155c7aa645403b760` (unchanged),
  scroll-animation `d9178e3817e21d5224f330a72c3658bc49b43540`, scroll-craft
  `75d81f74e83692add18cd7a8a8e078b8a887a579`, mengto/skills
  `7663ebfa9e663caf1b5e82952a8ae66fa8ede287`, scrolly-video
  `164a40cd0507ddc83b4294dd831f36524a2f392f`, threejs-skills
  `0e181866f095b5f06d005133876e926515390d95`. Found and
  not adopted: Impeccable (already adapted above), unslop, Emil Kowalski's skill,
  an image-sequence skill and a three.js template pack. The other community
  material found was not relied on beyond what scroll-media.md tags and links.
- 2026-12-03 audit of the two scroll pointers at those pins, by reading only,
  with nothing from either repository run: scroll-craft's 31 text files; and
  scroll-animation's 30 markdown and agent files and 99 other files, of which the
  comments in 30 were only pattern-scanned. Its root lockfile was only searched;
  five other root markdown files and its examples, site, docs, tests and evals
  were not read. Findings are in engines.md. The audit corrected scroll-media.md
  on priming, reduced-motion easing, clip weight, `fetchpriority` and Low Power
  Mode. Design-process and verification ideas from both (MIT) are restated in
  Mifal's words and credited inline. WebKit source was read at
  `404b744c3766ac48be04d27c7ccd656892cbca99`.
- Official runtime sources and their scope boundaries are linked in engines.md.

Changes are intentional: existing task/context instead of a second lifecycle;
no binary launcher/hook installation; bounded contextual craft rather than
categorical visual bans; accessibility/runtime precedence over motion rules.
The original packages offer more tools than this content-only adaptation.

Updating this guidance, or any vendored skill, from upstream is a reviewed change:
compare the changed upstream sections with the reviewed revisions, keep the
compatibility decisions above, update the provenance in `third_party/`, and rerun
the skill and layout checks. Repositories and skill bodies were inspected;
animation and runtime quality were not benchmarked.

Retain the included upstream license texts with this adapted guidance.
