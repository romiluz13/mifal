# Scroll video

Read for video that follows scroll or loops, and video with alpha, after
[Scroll media](scroll-media.md), whose tags, plan and gates apply. Written by
Mifal from the sources linked inline; no third-party prose or code is copied
apart from the ffmpeg flag set credited to scroll-craft.

## Scrubbed video

- The video is seeked and never left playing: `muted`, `playsinline`, no
  `autoplay` or `loop`; the only `play()` calls are the iPhone ones below, each
  paused at once.
- Ship each clip as an `<img>` poster layered over a `<video preload="none">`
  with no `src`. A `poster` attribute cannot serve as that cover: once `play()`
  or a seek clears it, only a reload brings it back [P: [HTML](https://html.spec.whatwg.org/multipage/media.html)].
  Script sets the source and `preload="auto"` only after the reduced-motion
  check, after the LCP paint for a hero, and when a lower scene is near [I].
- Create ScrollTriggers at setup, top to bottom, loaded or not; the seek loop
  does nothing until `loadedmetadata` and a finite `duration` [I].
- Decouple scroll from the decoder. Scroll writes a target time; a rAF loop
  eases toward it and sets `currentTime` only when the difference exceeds a
  small deadband and `!video.seeking`, and re-issues a seek stuck over ~700 ms.
  scroll-craft uses 0.008 s on desktop, 0.02 s on mobile and 0.18 per frame,
  and fetches no clip under reduced motion [C: [scrollcraft.js](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/engine/scrollcraft.js)].
  Where a smooth scroll library already eases, a second easing adds lag [I].
- `fastSeek()` is approximate and not Baseline [P: [MDN](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/fastSeek)],
  and negative `playbackRate` is unreliable [P: [MDN](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/playbackRate)].
- Each seek decodes from the previous keyframe, so encode for scrubbing, not
  playback [I]. Balanced desktop master [C: scroll-craft `encode.sh`, flags per
  the [ffmpeg docs](https://ffmpeg.org/ffmpeg-codecs.html)]:

  ```sh
  ffmpeg -i in.mp4 -an -vf "scale=-2:1080:flags=lanczos,format=yuv420p" \
    -c:v libx264 -profile:v high -preset slow -crf 20 -g 8 -keyint_min 8 \
    -sc_threshold 0 -movflags +faststart out.mp4
  ```

  Mobile: 720p, `-g 4`, crf 24. Use 24-30 fps, and never encode above the
  source or the largest rendered size. All-intra costs far more bytes; try it only where `-g 4` or `-g 8`
  still lags on the target device [I]. On a 5 s 1080p test pattern in headless
  Chrome, the desktop recipe cut the median seek from 32 ms to 5 ms [M,
  2026-12-03].
- Check every clip. The first command prints keyframe times, the second the
  duration: fail the asset if any gap, the last one to the end included, exceeds
  GOP / fps seconds by more than half a frame. The third must print nothing (no
  audio) [M: ffmpeg 9.0.2].

  ```sh
  ffprobe -v error -select_streams v:0 -skip_frame nokey -show_entries frame=pts_time -of csv=p=0 out.mp4
  ffprobe -v error -show_entries format=duration -of csv=p=0 out.mp4
  ffprobe -v error -select_streams a -show_entries stream=codec_type -of csv=p=0 out.mp4
  ```

- Servers must answer byte-range requests [P: [Apple, archived](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/SafariWebContent/CreatingVideoforSafarioniPhone/CreatingVideoforSafarioniPhone.html)]:
  `curl -s -o /dev/null -w '%{http_code}\n' -r 0-1 <url>` must print 206 on the
  deployed or preview URL. Without ranges a direct `src` cannot be seeked [M];
  fetching into a Blob avoids that at the price of the whole clip first, and the
  blob URL is revoked on teardown [C: scrollcraft.js].
- Weight: about 3 MB desktop and 1.5 MB mobile per 5 s clip
  [C: [assets](https://github.com/nateherkai/scroll-craft/blob/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft/references/assets.md)].
  Set the page's own budget, load a scene near the viewport and release it when
  far [I].
- A frame-exact, short or iPhone-critical scene can be an image sequence on a 2D
  canvas, with no `play()` to refuse, usually more bytes: 120 frames are about
  3-13 MB, each about 5.5 MiB decoded, so keep compressed blobs, decode a window
  and `close()` old bitmaps [C: [scroll-animation sequences](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/sequences.md);
  I].

## Loading and playing

- A hero `<video>` counts for LCP through its poster or first frame
  [P: [LCP](https://web.dev/articles/lcp)]. Paint the poster, load the video
  after it [I] and reserve its size [P: [CLS](https://web.dev/articles/cls)].
  `fetchpriority` goes on the poster `<img>` or its preload `<link>`, not the
  `<video>` [P: [HTML](https://html.spec.whatwg.org/multipage/indices.html#attributes-3)].
- Below the fold: `preload="none"` and a poster; `preload` is only a hint
  [P: [web.dev](https://web.dev/articles/fast-playback-with-preload)].
- Reduced motion: fetch no clips and show an art-directed poster. A looping
  video gets a visible pause control.

## iPhone

- `play()` can be refused: handle `NotAllowedError`. Only touchend, click and
  keydown count as a gesture, not touchstart or scroll
  [P: [WebKit](https://webkit.org/blog/6784/new-video-policies-for-ios/),
  [HTML](https://html.spec.whatwg.org/multipage/interaction.html#activation-triggering-input-event)].
  Low Power Mode and thermal limits refuse even muted playback outside a gesture
  [P: [WebKit source](https://github.com/WebKit/WebKit/blob/404b744c3766ac48be04d27c7ccd656892cbca99/Source/WebCore/html/MediaElementSession.cpp#L571)].
- A never-played video can accept a seek and never paint. Prime each clip after
  `loadedmetadata`: muted `play()`, `pause()` on `playing`, seek to the current
  scroll position, lift the poster when the seek lands. With no `playing` after
  about 2 s, mark it blocked; a refused `play()` may never settle [C:
  [video-controller.ts](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/assets/media/video-controller.ts#L618);
  I].
- The poster and static layout carry the page. A blocked clip invites a tap;
  that handler, armed before the first `play()`, primes it again with `load()`
  first. Ignore a touch that moved, and never retry a refusal from a timer [I].
- Before the seek loop runs again, set its target and its eased value to the
  current scroll position, or it glides back from the stale time [I].
- After a lock or a tab switch, seeks can land while the screen keeps the old
  frame. On hide, show the poster; on every return, prime again behind it. With
  no `playing` in about 300 ms, `load()` and try once more, then treat the clip
  as blocked [C: [scroll-animation video](https://github.com/gabros20/scroll-animation-skill/blob/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation/references/video.md),
  one author's observations].

None of this was tried on a device here: it stays untested until a real phone.

## Video with alpha

- Decoded video is opaque. Alpha comes from a stacked alpha plane or a chroma
  key; keying costs edge quality [I]. A WebGL canvas expects premultiplied
  colour [P: [WebGL](https://github.com/KhronosGroup/WebGL/blob/main/specs/latest/1.0/index.html)]:
  output `vec4(rgb * a, a)` [I].
- Before writing a shader, consider: a native alpha `<source>` pair (HEVC with
  alpha, then VP9 WebM, with Android caveats), the
  [stacked-alpha component](https://github.com/jakearchibald/stacked-alpha-video)
  (Apache-2.0), or an alpha WebP or AVIF sequence on a 2D canvas
  [C: [Archibald](https://jakearchibald.com/2024/video-with-transparency/)].
- Keep at most two live WebGL contexts [I].
