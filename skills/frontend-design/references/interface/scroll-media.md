# Scroll-driven media

Read for scroll-scrubbed video, pinned scroll stories, looping scene video or a
WebGL media hero. Written by Mifal from the sources linked inline (research of
2026-12-02, corrected after source audits on 2026-12-03); no third-party prose
or code is copied apart from the ffmpeg flag set credited to scroll-craft below.
Tags: [P] spec, official docs or engine source, [C] community or shipped
third-party code (evidence, not authority), [M] measured by Mifal with the
stated limits, [I] inference, untested here. Accessibility and performance gates
below outrank the effect, and [Motion craft](motion.md) still applies. Check the
project's lockfile first; versions seen on 2026-12-02 were gsap 3.15.1 and astro
7.4.14.

## Plan the scroll story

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
| Reveal, parallax or progress tied to scroll, no JS state | CSS `animation-timeline: scroll()/view()` | Baseline newly available since 2026-10-27 (Chrome 115, Safari 26, Firefox 159) [P: [webstatus](https://api.webstatus.dev/v1/features/scroll-driven-animations)]. Feature-detect with `@supports (animation-timeline: scroll())`; declare it after the `animation` shorthand; gate on `prefers-reduced-motion: no-preference`. |
| Pinned multi-beat scenes, scrub, callbacks, snapping | GSAP ScrollTrigger | CSS timelines cannot pin across scenes or run callbacks [I]. |
| A video or WebGL uniform that follows scroll | ScrollTrigger plus a seek loop | CSS cannot write `currentTime` or uniforms [I]. |
| Frame-exact, short, or iOS-critical scene | Image sequence on a 2D canvas | No `play()` for iOS to refuse [C: scroll-animation sequences]; usually more bytes than video (see weight below). |
| Section swipe or wheel navigation | GSAP Observer | It normalises input; it does not scrub [P: [Observer](https://gsap.com/docs/v3/Plugins/Observer/)]. |

## Scrubbed video

- The video is seeked and never left playing: `muted`, `playsinline`, no
  `autoplay` or `loop`; the only `play()` calls are the iOS ones below, each
  paused at once.
- Ship each clip as an `<img>` poster layered over a `<video preload="none">`
  with no `src`. A `poster` attribute cannot serve as that cover: once `play()`
  or a seek clears it, only a reload brings it back [P: [HTML](https://html.spec.whatwg.org/multipage/media.html)].
  Script sets the source and `preload="auto"` only after the reduced-motion
  check, after the LCP paint for a hero, and when a lower scene is near [I].
- Create ScrollTriggers at setup, top to bottom, whether or not media has loaded;
  the seek loop does nothing until `loadedmetadata` and a finite `duration` [I].
  Creating a trigger only after metadata [C: [hontran](https://www.hontran.dev/blog/scroll-scrubbed-video-stutters-fix)]
  would, with lazy clips, create triggers late and out of order [I].
- Decouple scroll from the decoder. Scroll writes a target time; a rAF loop
  eases toward it and sets `currentTime` only when the difference exceeds a
  small deadband and `!video.seeking`; re-issue a seek stuck over ~700 ms.
  scroll-craft's engine uses a 0.008 s deadband on desktop, 0.02 s on mobile
  and an easing factor of 0.18 per frame (overridable); under reduced motion it
  fetches no clip [C: [scrollcraft.js](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/engine/scrollcraft.js)].
  A per-frame factor settles faster on a faster display, and where a smooth
  scroll library already eases the position, a second easing adds lag [I].
  A new seek supersedes a pending one [P: [HTML spec](https://html.spec.whatwg.org/multipage/media.html)].
- Setting `currentTime` is a precise seek. `fastSeek()` is approximate and not
  Baseline [P: [MDN](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/fastSeek)].
- Sparse keyframes make scrubbing muddy: each seek decodes from the previous
  keyframe [I from H.264 behaviour; [C] same sources]. Encode for scrubbing,
  not playback. Balanced desktop master [C: scroll-craft `encode.sh`, flags per
  the [ffmpeg libx264 docs](https://ffmpeg.org/ffmpeg-codecs.html)]:

  ```sh
  ffmpeg -i in.mp4 -an -vf "scale=-2:1080:flags=lanczos,format=yuv420p" \
    -c:v libx264 -profile:v high -preset slow -crf 20 -g 8 -keyint_min 8 \
    -sc_threshold 0 -movflags +faststart out.mp4
  ```

  Mobile variant: 720p, `-g 4`, crf 24. Use 24-30 fps. Never encode above the
  largest rendered size; the scale filter above upscales a smaller source, so
  lower it then.
- Check every clip. The first command prints keyframe times, some lines ending
  in a comma, and the second the duration: fail the asset if any gap, including
  last keyframe to end, exceeds GOP / fps seconds by more than half a frame
  (times are rounded). The third must print nothing (no audio stream) [M: run
  with ffmpeg 9.0.2].

  ```sh
  ffprobe -v error -select_streams v:0 -skip_frame nokey -show_entries frame=pts_time -of csv=p=0 out.mp4
  ffprobe -v error -show_entries format=duration -of csv=p=0 out.mp4
  ffprobe -v error -select_streams a -show_entries stream=codec_type -of csv=p=0 out.mp4
  ```

- What keyframe spacing bought on one test [M, 2026-12-03: synthetic 1080p30
  5 s test pattern, 60 random seeks on a blob-loaded file, headless Chrome on a
  Mac]:

  | Encode | Keyframe gap, frames | Size | Seek median / p95 |
  |---|---|---|---|
  | libx264, `-preset slow -crf 20`, default GOP | 150 | 5.0 MB | 32 / 55 ms |
  | Desktop recipe | 8 | 5.6 MB | 5 / 8 ms |
  | 720p mobile recipe (smaller picture) | 4 | 1.5 MB | 3 / 4 ms |
  | All-intra, `-g 1 -crf 20` | 1 | 9.2 MB | 7 / 7 ms |

  It shows the direction, not phone smoothness or the size of real footage.
  All-intra costs far more bytes (a 1080p clip can pass 100 MB [C: hontran]);
  try it only where `-g 4` or `-g 8` still lags on the target device [I].
- Negative `playbackRate` is not reliable across browsers [P: [MDN](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/playbackRate)].
  A pre-reversed file matters only for play-based reverse; scrubbing via
  `currentTime` needs none [I].
- iOS media servers must answer byte-range requests [P: [Apple, archived](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/SafariWebContent/CreatingVideoforSafarioniPhone/CreatingVideoforSafarioniPhone.html)].
  `curl -s -o /dev/null -w '%{http_code}\n' -r 0-1 <url>` must print 206; a
  framework route or service worker in front may answer 200 [C: [scroll-animation video](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/video.md)].
  From a server without ranges, a direct `src` could not be seeked in headless
  Chrome (seekable end 0) [M]. Fetching the file into a Blob avoids that
  dependence, at the price of downloading the whole clip first; revoke the blob
  URL on teardown [C: scrollcraft.js; M].
- [M] A seek loop with a blob fetch, about 30 lines, showed 0.00, 2.47 and
  4.94 s of a 5 s clip at 0, 50 and 100% scroll and, under reduced motion,
  fetched nothing. It did not exercise the poster layer, ScrollTrigger or the
  iOS steps below. Headless Chrome only: no iOS, teardown or framework test.
- Weight: scroll-craft reports about 3 MB desktop and 1.5 MB mobile per 5 s
  clip, and 5-6 MB desktop for grainy footage [C: [assets](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/references/assets.md)].
  Set the page's own budget. Many scenes need lazy fetching: load scene N within
  one or two viewports, release it when far [I].
- An image sequence costs bytes and memory. scroll-animation aims for about
  25 KiB per clean 1600x900 frame and measured 97-108 KiB for noisy ones, so 120
  frames are about 3-13 MB [C]. Decoded, each frame is about 5.5 MiB. Keep
  compressed blobs, decode a window around the current frame,
  `close()` the bitmaps and release far scenes [I arithmetic; C:
  [scroll-animation sequences](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/sequences.md)].

## iOS Safari

- Muted video may autoplay but needs `playsinline`; `play()` returns a promise
  that rejects without permission, so always handle `NotAllowedError`. A gesture
  is touchend, click or keydown, not touchstart [P: [WebKit](https://webkit.org/blog/6784/new-video-policies-for-ios/),
  [MDN Autoplay](https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Autoplay)].
- A never-played video can accept a seek and never paint, so prime each clip
  after `loadedmetadata`: hold the seek loop, call a muted `play()`, `pause()`
  on `playing`, seek to the current scroll position and lift the poster when
  that seek lands; treat `NotAllowedError` as blocked [C: scroll-craft and
  scroll-animation prime this way; I for these exact steps]. iOS may leave a
  refused `play()` pending for good, so never wait only for it to settle: with
  no `playing` after about 2 s, mark the clip blocked too; a late `playing`
  still finishes the steps [C:
  [scrollcraft.js](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/engine/scrollcraft.js#L1095)
  releases on a 2 s timer,
  [video-controller.ts](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/assets/media/video-controller.ts#L618);
  I]. scroll-craft also retries on later touch, pointer, click and scroll events
  [C: scrollcraft.js]. Do not count `touchstart` or `scroll` as unlocks: neither
  is an activating event [P:
  [HTML](https://html.spec.whatwg.org/multipage/interaction.html#activation-triggering-input-event)].
- Whenever the seek loop is released, here or below, first set both its target
  and its eased value to the current scroll position, or it glides back from the
  stale time [I].
- In Low Power Mode, WebKit source refuses playback of a video element created
  in that mode unless a user gesture is being processed, muted or not
  (site-specific quirks aside) [P: [MediaElementSession.cpp](https://github.com/WebKit/WebKit/blob/404b744c3766ac48be04d27c7ccd656892cbca99/Source/WebCore/html/MediaElementSession.cpp#L571)];
  `load()` or `play()` inside a gesture lifts it for that element
  [P: [HTMLMediaElement.cpp](https://github.com/WebKit/WebKit/blob/404b744c3766ac48be04d27c7ccd656892cbca99/Source/WebCore/html/HTMLMediaElement.cpp#L1743)].
  Thermal mitigation has the same rule. This is source behaviour, not tied to an
  iOS release and not tried on a device here.
- So keep the poster and static layout able to carry the page, mark a refused
  clip as blocked so the page can invite a tap, and unlock on a real one. Arm
  touchend, click and keydown handlers before the first `play()`. In the
  handler, synchronously for each clip that is blocked or has a source but has
  shown no frame: call `load()`, then a muted `play()`; on `playing`, `pause()`
  and seek to the current scroll position; lift the poster when that seek lands.
  Hold the seek loop meanwhile, ignore a touch that moved, and never retry a
  refusal from a timer [C: [scroll-animation
  video](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/video.md);
  I].
- Resuming needs more than a seek. After a 1-2 s iPhone lock its author saw
  seeks land and `currentTime` follow scroll while the screen kept the old
  frame, with nothing for script to detect. On hide, cover with the poster. On
  every return (tab shown, back/forward-cache restore), behind the poster and
  without waiting for a symptom: hold the seek loop, wait two animation frames,
  `play()`, wait for `playing`, `pause()`, seek to the current scroll position,
  lift when it lands and release the loop. If `playing` does not come within
  about 300 ms, `load()` and try once more, then fall back to the blocked state
  [C: scroll-animation video, one author's iPhone observations].
- `ScrollTrigger.normalizeScroll(true)` is experimental and does not fix the
  latest iOS portrait address bar; use `ScrollTrigger.config({ ignoreMobileResize: true })`
  [P: [normalizeScroll](https://gsap.com/docs/v3/Plugins/ScrollTrigger/static.normalizeScroll()/)].
- Size a pinned video stage in `lvh`: `dvh` resizes it as the toolbar moves and
  `svh` can leave a gap. Compute progress against the stage's own height, not
  `innerHeight` [C: [scroll-animation scenes](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/scenes.md)].

## GSAP rules for scenes

- Pin the trigger, animate its children, never the pinned element. Use `scrub`
  or `toggleActions`, not both [C: [gsap-scrolltrigger](https://github.com/greensock/gsap-skills/blob/aed9cfd3277740755f6bfc1155c7aa645403b760/skills/gsap-scrolltrigger/SKILL.md)].
  Do not put ScrollTrigger on a child tween of a timeline. Call
  `ScrollTrigger.refresh()` after fonts, images or video metadata change layout.
  Create triggers top to bottom or set `refreshPriority` (higher refreshes first) [P: [ScrollTrigger docs](https://gsap.com/docs/v3/Plugins/ScrollTrigger/)].
- A callback is not proof anyone saw the item. By default a reload or jump fires
  `onEnter` for every trigger passed [P: [config](https://gsap.com/docs/v3/Plugins/ScrollTrigger/static.config()/)].
  Set `limitCallbacks: true`, or check the item is on screen before a once-only
  entrance [I].
- A pinned stage is also visible while it slides in and out. Map clip progress
  over its whole visible span and keep text timing on the pinned range, or a
  frozen frame slides past [C: [scroll-craft devices](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/references/devices.md)].
- Branch with `gsap.matchMedia()` on reduced motion and mobile; its handler
  reverts automatically, so do not nest `gsap.context()` or call `ctx.revert()`
  inside it [P: [matchMedia](https://gsap.com/docs/v3/GSAP/gsap.matchMedia()/)].
- GSAP and its former Club plugins are free for commercial use since 3.13; the
  licence is a "no charge" licence, not an OSI one, and bars tools that compete
  with Webflow's visual animation builder [P: [3.13 post](https://gsap.com/blog/3-13/),
  [licence](https://gsap.com/standard-license/)]. Register plugins once.
- Flip: set transforms through GSAP, avoid 3D transforms, pass explicit targets
  when a framework re-renders [P: [Flip](https://gsap.com/docs/v3/Plugins/Flip/)].
  Scrubbing a Flip timeline is unverified.

## Astro lifecycle

- A plain `<script>` is bundled and runs once per page load, even when its
  component repeats. For per-instance logic use a custom element [P: [Astro scripts](https://docs.astro.build/en/guides/client-side-scripts/)].
- With `<ClientRouter />` bundled scripts run once across navigations. Set up on
  `astro:page-load`; Astro documents no teardown, so you own it on
  `astro:before-swap` [P: [view transitions](https://docs.astro.build/en/guides/view-transitions/)].
  `client:*` directives apply only to framework components [P: [directives](https://docs.astro.build/en/reference/directives-reference/)].
- Pattern [I, untested]: one `initScenes()` that builds inside `gsap.matchMedia()`,
  run on `astro:page-load`; on `astro:before-swap` call `mm.revert()`, cancel
  rAF loops, revoke blob URLs, remove global listeners and release WebGL
  contexts (`getExtension('WEBGL_lose_context')?.loseContext()`). Afterward
  `ScrollTrigger.getAll().length` should be 0. A single-page site without
  `ClientRouter` needs none of it.

## WebGL media with alpha

- Decoded video is opaque RGB. Alpha comes from a stacked alpha plane or a
  chroma key in the shader; keying costs edge quality, so avoid it for thin
  edges [I].
- Context attributes default to `alpha: true, premultipliedAlpha: true`, so the
  shader must output premultiplied colour: `vec4(rgb * a, a)`, leaving
  `UNPACK_PREMULTIPLY_ALPHA_WEBGL` off [P: [WebGL spec](https://github.com/KhronosGroup/WebGL/blob/main/specs/latest/1.0/index.html); multiply placement [I]].
- Texture: `CLAMP_TO_EDGE`, `LINEAR`, no mipmaps; upload with the six-argument
  `texImage2D` only when the video has data and a new frame, not every rAF
  [P: [MDN](https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/Tutorial/Animating_textures_in_WebGL)].
  Cross-origin video needs CORS or the upload throws a security error [P: WebGL spec].
- Before writing a shader, consider, least custom code first: a native alpha
  `<source>` pair, HEVC-with-alpha first then VP9 WebM, which splits across
  browsers and has Android caveats; the
  [stacked-alpha component](https://github.com/jakearchibald/stacked-alpha-video)
  (Apache-2.0); an alpha WebP or AVIF sequence on a 2D canvas. In one mostly
  flat demo the stacked files were far smaller than the native pair, with alpha
  adding about 8 kB [C: [Archibald](https://jakearchibald.com/2024/video-with-transparency/)].
- Keep at most two live WebGL contexts and pause render loops offscreen [I].

## Gates before acceptance

- A hero `<video>` counts for LCP through its poster or first frame
  [P: [LCP](https://web.dev/articles/lcp)]. Paint an explicit poster, start
  loading the video after that paint [I], and reserve its dimensions
  [P: [CLS](https://web.dev/articles/cls)]. `fetchpriority` is not a `<video>`
  attribute [P: [HTML attributes](https://html.spec.whatwg.org/multipage/indices.html#attributes-3)]:
  set it on the poster `<img>`, or on a
  `<link rel="preload" as="image" fetchpriority="high">` for a looping video
  that uses the `poster` attribute.
- Below the fold: `preload="none"` plus a poster. Chrome forces `none` under
  Data Saver; `preload` is only a hint [P: [web.dev](https://web.dev/articles/fast-playback-with-preload)].
- Reduced motion: fetch no clips, show an art-directed poster, reveal copy
  statically. Auto-starting moving content over 5 s needs a pause mechanism
  [P: [WCAG 2.2.2](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide.html)].
  A scrubbed video moves only on user input [I]; give any looping video a visible
  pause control.
- Copy stays readable if the script never runs: do not hide it in CSS ahead of
  the script [I]. Split headings keep one readable copy for screen readers and
  keep their links; pinned acts that are not on screen are `inert`; a
  transformed horizontal rail follows keyboard focus [C: [scroll-animation accessibility](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/accessibility.md)];
  a fixed header must not hide the focused element
  [P: [WCAG 2.4.11](https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html)].
- Animate transform and opacity only; use `will-change` only on elements that
  animate; pause loops and WebGL offscreen [C: [gsap-performance](https://github.com/greensock/gsap-skills/blob/aed9cfd3277740755f6bfc1155c7aa645403b760/skills/gsap-performance/SKILL.md)].

## Evidence before acceptance

These add to the capture and fresh motion review in [Motion craft](motion.md) and,
for new or substantially redesigned pages, to the visual judge in
[UX acceptance](../../../team-lead/references/ux-acceptance.md). With
agent-browser or an equivalent, capture the static design at desktop and mobile
before motion, then screenshots at scroll start, middle and end, and one with
reduced motion emulated. Read the console. Run both clip checks on every
scrubbed clip and the 206 check on the deployed or preview URL when one exists.
After an Astro navigation confirm the trigger count.

For a page with several scenes add [C: [scroll-animation verification](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/verification.md),
[scroll-craft verify](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/references/verify.md)]:

- Move by scene progress, not pixel offset, and sample each scene's entry, middle
  and exit. Look for dead scroll and frozen clips.
- Compare the moving parts scrolling down, up, jumping and after a reload. A
  difference means state kept in script instead of derived from scroll.
- Judge text over video at its worst frame: hide the text, capture the same
  frame and measure contrast against what sat behind it.
- For a phone-only bug, include a small on-page diagnostic with the first fix
  and list every difference between a working and a failing case before
  theorising.

A screenshot proves layout, not seek smoothness, and headless runs cannot prove
iOS behaviour: smoothness, unlock and resume need a real mid-range phone and
stay untested until then.
