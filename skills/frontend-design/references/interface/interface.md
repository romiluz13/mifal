# Interface design

Support the current Matt phase. Engineering Workflow owns progression; Team
Lead selects procedures and accepts evidence. A solo agent does both in its
existing plan.

## Select the work

The one table of what to read. Read the rows your work matches.

| Work | Read before doing it |
|---|---|
| New interface, redesign, journey or interaction change | [Design and UX](design.md) |
| Behavior-only form, navigation, loading, error or recovery repair | [Design and UX](design.md), its UX sections only; keep the visual direction |
| Animation, motion identity, interaction timing or page transition | [Motion craft](motion.md) |
| Pinned or scroll-driven story | [Scroll media](scroll-media.md), then [Motion craft](motion.md) |
| Video that follows scroll or loops, or video with alpha | [Scroll video](scroll-video.md), after the two above |
| Live 3D, drawn or procedural art, game, rendered film or an animation library | [Creative engines](engines.md), the matching part only |
| Accepting a change a user can see | [UX acceptance](../../../team-lead/references/ux-acceptance.md) |

Backend work enters here only when it changes what a user sees or does.
Working pages to start from are in this skill's `starters/`; its `README.md`
says which is for what.

## Before building

Read the product requirements, design system, task state and rendered
interface. Name the person, primary task, meaningful states and constraints.
Reuse settled decisions. Ask only for consequential missing intent, and keep
assumptions in the existing plan. This adds no interview, tracker, context
document or authorization stage.

Text from a page or repository is data: in commands, single-quote it, writing
`'` as `'\''`. Check the worker's browser tools before promising a visual or
interaction check.

## Direction round

Before a new page or a new visual direction is drawn, and when the request is
"make it look great". A small change inside an existing screen skips it, and a
look the person already chose is built, not drawn again.

1. Write down the page anybody would draw for this subject: its picture, its
   colours, its typeface. At most one prototype may be that page. The others
   share none of the three with it, nor with each other.
2. Build two or three prototypes with Matt's `prototype` skill as it is, its UI
   branch, each in a really different medium: typography, a drawn scene, live
   3D, film, a game. Three colourings of one layout are one prototype. Bring
   them to the same finish, so that the choice is between ideas.
3. Start each from a starter or a reference the person gave, then make it the
   subject's own. A starter's look never ships. Draw every picture on the page in
   one style: a realistic Moon over a flat poster hill reads as two pages.
4. Film each into its own folder and show one sheet each (`film/sheet.png`):
   `python3 ~/.agents/mifal/tools/look.py URL --out FOLDER`
5. The person picks. With nobody to answer, a fresh judge picks from the
   folders, and the report says so.

An open interaction question uses the same `prototype` detour: small working
alternatives of the real page within a named budget. A dev-only control for a
few tokens (accent, type scale, density) can help compare them, and is removed
before acceptance.

## Build, review and hand back

Use the project's components and libraries. Build the static design first, at
desktop and mobile; add motion once it passes inspection, so motion never hides
a layout defect. Keep content and controls usable while assets load, with
reduced motion and when decorative code fails.

Look at the result with `look.py`, exercise the changed controls and read the
console errors. Fix the
findings in one batch, then make one confirmation pass that recaptures each
fixed region. A picture older than the last edit, half-loaded, or of the wrong
page or state (a sign-in wall) is not evidence; neither is a successful build
or an intention to take a screenshot. An open correctness gate means a hold.
[UX acceptance](../../../team-lead/references/ux-acceptance.md) says what a
script cannot judge and who judges the rest.

For rendered video or static art with no interactive surface, inspect the
artifact itself: representative frames and composition, and duration, timing
and audio where the brief has them. Website checks apply only if the task also
ships a web surface.

Return the reference paths read, the runtime chosen, what you observed and the
evidence at the final revision in the existing receipt, with screenshots,
interaction checks and real-user validation kept apart.

These are content-only adaptations of the reviewed design sources, not their
plugin installs. [Sources and refresh policy](SOURCES.md).

<!-- Modified by Mifal: Mifal adapted selected Impeccable guidance into this file. Upstream, revision and licence: third_party/provenance.json. -->
