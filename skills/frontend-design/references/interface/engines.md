# Creative engines

Read the row for the output you were asked for. A starter is a working page to
copy from this skill's `starters/`; a link is reference, not an installed
bundle. Check the lockfile and the official docs of that version first. A
second engine needs an actual requirement, and runtime dependencies, asset
services and paid tools are task decisions.

| Output | Use, and what to read |
|---|---|
| Simple website feedback | CSS and browser APIs; no extra runtime |
| Component state, layout or gesture motion | The project's Motion: [official guidance](https://github.com/motiondivision/ai-kit/blob/d1c5c26f424adfd47c112d894e9d424b57338c7e/plugins/motion/skills/motion/SKILL.md); its paid MCP and editor are separate choices |
| GSAP timeline or scroll scene | The project's GSAP: the needed body of the [official skills](https://github.com/greensock/gsap-skills/tree/aed9cfd3277740755f6bfc1155c7aa645403b760/skills) |
| Pinned story or scroll video | [Scroll media](scroll-media.md) first. For depth, one at a time: [scroll-animation](https://github.com/gabros20/scroll-animation-skill/tree/d9178e3817e21d5224f330a72c3658bc49b43540/skills/scroll-animation), [scroll-craft](https://github.com/nateherkai/scroll-craft/tree/75d81f74e83692add18cd7a8a8e078b8a887a579/plugins/nateherk-design/skills/scroll-craft), [scroll-scrubbed-visual-sequence](https://github.com/mengto/skills/blob/7663ebfa9e663caf1b5e82952a8ae66fa8ede287/agent-skills/web-design/scroll-scrubbed-visual-sequence/SKILL.md), [scrolly-video](https://github.com/dkaoster/scrolly-video/tree/164a40cd0507ddc83b4294dd831f36524a2f392f) |
| Live 3D, plain Three.js | Starter `scene-3d`; [threejs-skills](https://github.com/CloudAI-X/threejs-skills/tree/0e181866f095b5f06d005133876e926515390d95/skills), the needed body |
| Live 3D, React Three Fiber, when the project uses it | [Fundamentals](https://github.com/EnzeD/r3f-skills/blob/4a11805f097396fb0b893172efd1e359e8051f92/skills/r3f-fundamentals/SKILL.md), [animation](https://github.com/EnzeD/r3f-skills/blob/4a11805f097396fb0b893172efd1e359e8051f92/skills/r3f-animation/SKILL.md) |
| Drawn or procedural art, explainer | Starter `drawn-story`; [Anidoodle](https://github.com/alexgreensh/anidoodle/blob/f649db6eb823562ae41608119beb53f04d9d7c05/skills/anidoodle/SKILL.md), checked against the project before running its tools |
| Small game or toy | Starter `play` |
| Rendered film | Starter `film`, made from code; or [Remotion's skills](https://github.com/remotion-dev/skills/tree/473352613039e718e46655a26df224851e84c4aa/skills) |
| Animation file (MP4, GIF, WebM, dotLottie, Lottie JSON) through a service | LottieFiles Creator MCP, hosted: only when the user asks for such a file and chooses it ([handoff](https://github.com/LottieFiles/motion-design-skill/blob/2e1f3c052dd70c60b598413e2fc5d7704d9e9896/skills/motion-design/reference/export-and-render.md)) |

## Live 3D checklist

Each passes or fails before acceptance:

- A still equal to the first live frame shows first.
- With no WebGL, and after a lost context (`WEBGL_lose_context`), the still
  stays and the words and controls still work.
- Drawing stops when the tab is hidden or the scene is off screen.
- Touch controls show only where there is touch.
- Weight is measured on the wire; a host may not compress model files.

## Known source boundaries

None was run or benchmarked here. Read them, install none, and add no second
scroll engine.

- GSAP skills reverse `refreshPriority` and ship a broken horizontal sample; use
  the [official docs](https://gsap.com/docs/v3/Plugins/ScrollTrigger/).
- scroll-animation: its installer replaces a same-named skill, local edits
  included, and its CLI can write outside the project; its loop video takes any
  rejected `play()` as blocked, and its docs are stale on Firefox timelines.
- scroll-craft: its skill pre-approves Bash, Write and Edit; its asset script
  spends money unasked, uploads any path given and reads a key from a `.env` up
  to seven folders up; its preview server serves dotfiles.
- scroll-scrubbed-visual-sequence and scrolly-video: not audited.
  threejs-skills: two of 13 bodies sampled. Anidoodle: quality and
  browsers untested; Hyperframes is unselected.
- Remotion's frame-driven rules belong to video output, not the website.

For a new unfamiliar dependency, apply DDD within the current Matt phase.
