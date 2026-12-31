# Motion craft

Read for changed animation or meaningful interaction timing. Runtime
requirements and accessibility take precedence over style heuristics.

## Direct the motion

Name the purpose: feedback, state change, spatial continuity, hierarchy or an
authored creative moment. Identify the focal element, sequence and settled
state, and match intensity to the task and brand. Ordinary controls stay
simple; add a supporting layer only when it improves the message.

Rough starting ranges: 100–150ms for immediate feedback, 150–300ms for routine
state changes, 300–500ms for larger transitions. Storytelling can justify
another pace. Entrances often decelerate; keep velocity when an interaction can
be interrupted. Scroll-scrubbed movement may need linear timing (GSAP
containerAnimation takes `ease: "none"`). A fade or an instant change can be
the right state or reduced-motion response.

One coordinated sequence beats decoration on every section. Keep essential
controls usable without waiting for secondary motion, and comfortable after
repeated use. On hover, keep the hovered element and its neighbors in place and
let a child move, so the target stays under the pointer. A hover preview may
wait on entry; it responds at once on exit.

## Select and implement

Use CSS for simple effects, and the project's existing Motion, GSAP or native
API for state, gestures and sequences, with docs matching its installed
version. One owner per animated property and clock. Keep content visible by
default, prefer composited properties, bound costly filters, shadows and canvas
work, pause loops offscreen or hidden, and release observers, listeners, timers
and animation resources on unmount.

Support reduced motion without erasing state feedback. Keep keyboard, focus and
touch paths usable, give sustained motion a pause control, and keep a way out
of immersive scroll scenes.

## Prove behavior

Run the ones the change can break:

- **Interrupt:** reverse the change at about 30% and again at about 70% of its
  duration, then toggle it quickly five times. It continues from where it is; a
  jump to an end state, a flash or a replayed entrance fails.
- **Slow replay:** watch it at a tenth of the speed. Right after starting it,
  run `document.getAnimations().forEach(a => a.playbackRate = 0.1)` (CSS and Web
  Animations), or `gsap.globalTimeline.timeScale(0.1)`.
- **Page or view transition:** the page moves and the header stays; Back goes
  back, reversing the direction; each `view-transition-name` is unique.
- **Lifecycle:** hidden-tab return, resize and remount where affected.
- **Speed:** a performance claim needs a measurement on the target workload;
  label simulations and device limits.

Judge changed motion from captured film, never one screenshot. `look.py` films
the page (see [UX acceptance](../../../team-lead/references/ux-acceptance.md)).
For one control, record it yourself into the same folder, with `agent-browser`
([why](../../../team-lead/references/ux-acceptance.md#which-browser)), normally and again
after `agent-browser set media reduced-motion`: `agent-browser record start
<file> --fps 60 --contact-sheet --contact-sheet-threshold 0.005` (needs ffmpeg;
the low threshold keeps a small region's changes), plus a still before and
after. Name those files in `SUMMARY.md`, where the motion reviewer starts.

<!-- Modified by Mifal: Mifal adapted selected Impeccable and LottieFiles guidance into this file. Upstream, revision and licence: third_party/provenance.json. -->
