# Conditional creative engines

Read only for the requested output. This is a selection/reference map, not an
installed runtime bundle. Inspect the project lockfile and applicable official
docs before implementing. A source pointer is not an executed capability.

| Output | Selected branch | Load when needed |
|---|---|---|
| Simple website feedback | CSS/native browser APIs | Existing platform docs; no extra runtime required |
| Component state/layout/gesture motion | Existing Motion, if appropriate | [Official Motion guidance](https://github.com/motiondivision/ai-kit/blob/d1c5c26f424adfd47c112d894e9d424b57338c7e/plugins/motion/skills/motion/SKILL.md) and applicable best-practices file; paid MCP/editor paths are separate choices |
| Complex GSAP timeline/scroll scene | Existing GSAP, if appropriate | [Official GSAP skills](https://github.com/greensock/gsap-skills/tree/aed9cfd3277740755f6bfc1155c7aa645403b760/skills) and version-matched docs; load the actual needed body, not the whole bundle |
| Scroll-scrubbed video, pinned scroll story, looping scene video | Existing GSAP ScrollTrigger with native video; CSS scroll timelines for ornament | [Scroll media](scroll-media.md) first. For depth, read one body at a time, as reference rather than an install, after Known source boundaries (the first two were audited, the last two were not): [scroll-animation](https://github.com/gabros20/scroll-animation-skill/tree/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation) (video, sequences, iOS, accessibility, verification), [scroll-craft](https://github.com/nateherkai/scroll-craft/tree/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft) (design process: device variety, hero depth, mobile composition, scroll-state screenshots), [scroll-scrubbed-visual-sequence](https://github.com/mengto/skills/blob/7663ebfa9e663caf1b5e82952a8ae66fa8ede287/agent-skills/web-design/scroll-scrubbed-visual-sequence/SKILL.md) (normalised progress across video, canvas, SVG or DOM renderers), and the [scrolly-video](https://github.com/dkaoster/scrolly-video/tree/164a40cd0507ddc83b4294dd831f36524a2f392f) source as reference code |
| Plain Three.js scene or shader, no React | Three.js only when the project uses it | [threejs-skills](https://github.com/CloudAI-X/threejs-skills/tree/0e181866f095b5f06d005133876e926515390d95/skills); load only the needed body (textures, shaders, performance, loaders; only the first two were sampled), then project-version docs |
| React Three Fiber scene | R3F only when the project uses it | [Fundamentals](https://github.com/EnzeD/r3f-skills/blob/4a11805f097396fb0b893172efd1e359e8051f92/skills/r3f-fundamentals/SKILL.md), [animation](https://github.com/EnzeD/r3f-skills/blob/4a11805f097396fb0b893172efd1e359e8051f92/skills/r3f-animation/SKILL.md), then current project-version docs |
| Procedural illustration, explainer or interactive drawn art | Anidoodle, scoped to the project | [Reviewed entry](https://github.com/alexgreensh/anidoodle/blob/f649db6eb823562ae41608119beb53f04d9d7c05/skills/anidoodle/SKILL.md); load its applicable reference and inspect the project integration before running tools |
| Rendered video/composition | Remotion, scoped to the project | [Official consumer skills](https://github.com/remotion-dev/skills/tree/473352613039e718e46655a26df224851e84c4aa/skills), selecting markup/timing or the required creation/render branch |
| Rendered animation file (MP4, GIF, WebM, dotLottie, Lottie JSON) | LottieFiles Creator MCP, a hosted service | Only when the user asks for such a file and chooses the service; [reviewed handoff](https://github.com/LottieFiles/motion-design-skill/blob/2e1f3c052dd70c60b598413e2fc5d7704d9e9896/skills/motion-design/reference/export-and-render.md). Connecting it is the user's decision, not this skill's |

Match the branch to the real task. Tools may complement one another, but adding
a second engine needs an actual requirement. Runtime dependencies, generated
asset services and paid tooling remain explicit task decisions. A design skill
does not authorize publishing or a dependency migration.

## Known source boundaries

- Reviewed GSAP ScrollTrigger instructions reverse refreshPriority ordering;
  official docs say priority 1 refreshes before 0. Its horizontal sample also
  contains undefined `Max.max`, incorrect units and missing scrub. Use the
  [official runtime contract](https://gsap.com/docs/v3/Plugins/ScrollTrigger/)
  rather than copying that recipe.
- Anidoodle's host supports mount/state/pause/play/destroy and interactive input.
  Real output quality, performance and cross-browser behavior are untested here.
  Its optional Remotion backend is in the reviewed manifest; Hyperframes is
  documented but its install path was not verified. **Hyperframes is unselected.**
- R3F guidance is not generic Three.js or native-platform certification. Use
  actual project APIs and loaders; a newer recipe does not authorize an upgrade.
  The threejs-skills bundle (MIT) covers plain Three.js; two of its 13 bodies
  (textures, shaders) were sampled, the rest unread.
- scroll-animation (MIT) was read statically at its pin on 2026-12-03, nothing
  run. No malicious behaviour was found in what was read. Its `install.sh`
  replaces an installed skill of the same name, local edits included; its CLI
  can write outside the project with `--dir`, and `--force=false` still forces;
  its verification tools load `playwright` from the current directory. Code
  faults to fix before copying: a loop video treats any rejected `play()`,
  including one cut off by a pause, as blocked until the reader acts; one
  throwing queued start callback stalls the page's start queue. Its docs are stale on
  Firefox scroll timelines, wrong that all CSS animation runs off the main
  thread and that Chromium interpolates unregistered custom properties, and its
  per-visit loop cap can pass the WCAG 2.2.2 five seconds. Ignore its ledger
  file and proceed-unless-vetoed defaults; installs it suggests need approval.
  Plain TypeScript blocks exist beside the React ones, no WebGL renderer ships,
  and nothing was built in Astro.
- scroll-craft (MIT) was read statically at its pin on 2026-12-03, nothing run.
  No malicious behaviour or hidden instruction was found. Read it, do not
  install it: its skill pre-approves Bash, Write and Edit. Its paid
  asset-generation script spends money without a confirmation step, uploads any
  local file path it is given and takes the service key from the environment or
  the nearest `.env` in the current folder or up to seven parents. Its preview
  server serves dotfiles and ignores the byte ranges it advertises. Its engine
  hides copy until script runs, drops links inside split text and fetches the
  first clip at mount; one assert script cannot run on a normal page and one
  poster command writes near-unusable WebP. Take its design-process and
  verification ideas, not a second scroll engine.
- scroll-scrubbed-visual-sequence and scrolly-video were not audited: treat them
  as unread reference code. Only the former was selected from MengTo's skills,
  because it answers a concrete gap.
- None of these were run or benchmarked here. No skill found covers Astro
  lifecycle or WebGL video alpha; [Scroll media](scroll-media.md) holds those
  from primary docs, with its untested parts labelled.
- Remotion's frame-driven rendering rules belong to video output. They do not
  prohibit CSS animation in the website.
- MengTo/Emil references and Pro Max's broad design generator are not additional
  default owners. Use a specific reference only when it answers a concrete gap.

For a new unfamiliar dependency, apply DDD within the current Matt phase.
Reference revisions are starting evidence, not automatic update targets.
