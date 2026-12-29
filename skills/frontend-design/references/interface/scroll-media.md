# Scroll stories

Read for a pinned or scroll-driven story. Video that follows scroll or loops is
in [Scroll video](scroll-video.md). Written by Mifal from the sources linked
inline (research of 2026-12-02, corrected after source audits on 2026-12-03);
no third-party prose or code is copied. Tags: [P] spec, official docs or engine
source, [C] community or shipped third-party code (evidence, not authority),
[M] measured by Mifal with the stated limits, [I] inference, untested here. The
gates below outrank the effect, and [Motion craft](motion.md) still applies.
Check the project's lockfile first; gsap 3.15.1 was seen on 2026-12-02.

## Plan the story

Settle these before choosing an effect [C: scroll-craft
[feel](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/references/feel.md),
[uniqueness](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/references/uniqueness.md),
[layers](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/references/approved-collection.md)]:

- One line per scene: the intended feeling, then what on screen causes it. Two
  neighbours with the same feeling mean one is filler.
- One peak, with the best assets and a quieter lead-in, and an ending that
  resolves. Then scroll the built page cold and compare what you felt with the
  plan.
- Decide page structure separately from visual style, so a new brief does not
  produce the previous page in new colours.
- Before generating imagery for a layered scene, list each depth plane, how it
  moves and what it touches: a clean background plate, real alpha, shared
  anchor points. Assets are usually the hard part [I].

## Choose the mechanism

| Need | Use | Why |
|---|---|---|
| A stage that holds while its words or drawing change | CSS `position: sticky` inside a tall section | CSS pins by itself, with no library [P: [position](https://developer.mozilla.org/en-US/docs/Web/CSS/position)] |
| Reveal, parallax or progress tied to scroll, no script state | CSS `animation-timeline: scroll()/view()` | Baseline newly available since 2026-10-27 [P: [webstatus](https://api.webstatus.dev/v1/features/scroll-driven-animations)]. Feature-detect with `@supports`, declare it after the `animation` shorthand, gate on `prefers-reduced-motion: no-preference` |
| A drawing, canvas or camera that follows scroll | A small script: progress in, state out | A state that is a pure function of progress rewinds exactly; the `drawn-story` starter does this [I] |
| Snapping, callbacks, long sequenced scrubs | GSAP ScrollTrigger | When sticky and a timeline cannot say it [I] |
| Video, a shader uniform or an image sequence | [Scroll video](scroll-video.md) | CSS cannot write `currentTime` or uniforms [I] |

GSAP's licence is "no charge", not an OSI one, and bars tools that compete with
Webflow's visual animation builder [P: [licence](https://gsap.com/standard-license/)].

## Pinned scenes

- A callback is not proof anyone saw the item. By default a reload or jump fires
  `onEnter` for every trigger passed [P: [config](https://gsap.com/docs/v3/Plugins/ScrollTrigger/static.config()/)].
  Set `limitCallbacks: true`, or check the item is on screen before a once-only
  entrance [I].
- A pinned stage is also visible while it slides in and out. Map its picture's
  progress over the whole visible span and keep text timing on the pinned range,
  or a frozen frame slides past [C: [scroll-craft devices](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/references/devices.md)].
- Size a pinned stage in `lvh`: `dvh` resizes it as the phone's toolbar moves
  and `svh` can leave a gap. Compute progress against the stage's own height,
  not `innerHeight` [C: [scroll-animation scenes](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/scenes.md)].

## Gates before acceptance

- Every word is reachable without script, on a short phone (375x553), on a phone
  on its side and at 400% zoom; unpin where the stage cannot hold it [I]. Do not
  hide copy in CSS ahead of the script.
- Reduced motion reveals copy statically. Content that starts moving by itself
  for over 5 s needs a pause control
  [P: [WCAG 2.2.2](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide.html)].
- Split headings keep one readable copy for screen readers and keep their links;
  pinned acts that are not on screen are `inert`; a transformed horizontal rail
  follows keyboard focus [C: [scroll-animation accessibility](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/accessibility.md)];
  a fixed header must not hide the focused element
  [P: [WCAG 2.4.11](https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html)].
- Animate transform and opacity only, use `will-change` only on elements that
  animate, and pause loops offscreen [C: [gsap-performance](https://github.com/greensock/gsap-skills/blob/aed9cfd3277740755f6bfc1155c7aa645403b760/skills/gsap-performance/SKILL.md)].

## Evidence before acceptance

These add to [Motion craft](motion.md) and [UX acceptance](../../../team-lead/references/ux-acceptance.md).
Pass `look.py --step` the scenes, so it takes each one [C: [scroll-animation verification](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/verification.md),
[scroll-craft verify](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/references/verify.md)]:

- Move by scene progress, not pixel offset, and sample each scene's entry, middle
  and exit. Look for dead scroll.
- Compare the moving parts scrolling down, up, jumping and after a reload. A
  difference means state kept in script instead of derived from scroll.
- Judge text over moving imagery at its worst frame: hide the text, capture the
  same frame and measure contrast against what sat behind it.
- For a phone-only bug, include a small on-page diagnostic with the first fix
  and list every difference between a working and a failing case before
  theorising.

A screenshot proves layout, not smoothness, and headless runs cannot prove iOS
behaviour: that needs a real mid-range phone and stays untested until then.
