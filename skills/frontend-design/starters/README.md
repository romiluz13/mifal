# Starters

Four working pages to copy and turn into something of your own. Take one folder, serve it from any static server (`python3 -m http.server`) and change it until it is about your subject.

**Do not ship the starter's own look.** The palette, type, drawing, words and subject of each are placeholders that happen to be finished. Keep the machinery: how the picture follows the reader, what shows when something fails, and how it behaves with less motion.

## Which one

### `scene-3d/`

A live Three.js scene that the camera walks through as the reader scrolls.

- **For:** a thing with a shape worth walking round: a place, a building, a product, a machine.
- **Not for:** a flat idea, a page that must be light, or a subject you cannot model so it looks better than a photograph.
- **Replace first:** `STOPS` in `main.js` (where the camera stands), then `build()` (what it looks at), then the two skies. Then run `poster.py`, or the still picture shows the old scene. **Opened from disk:** it does not run; the still picture and every word show. If the WebGL context is lost, the still returns with the opening words, and the scene comes back with the context.

### `drawn-story/`

One inline SVG drawing with a camera moved by scroll; it rewinds exactly.

- **For:** a journey or a process with an order, told through one object that travels.
- **Not for:** unconnected points, or a subject nobody can draw in flat shapes.
- **Replace first:** the steps in `index.html`, the drawing (`draw.py`, then `python3 draw.py`), then the numbers at the top of `story.js`. Keep every frame a function of scroll progress alone. A new drawing keeps the ids `story.js` asks for (`course`, the path the boat rides from spring to sea; `far`, `clouds`, `sun`, `dusk`, `stars`, `lit`, `moon`, `boat-day`, `boat-night`, `rise`, `wheel`, `birds`, `swell`; class `flow`), drawn back to front: sky, far, clouds, land, boat. **Opened from disk:** it runs.

### `play/`

A small game in the hero: it plays itself until somebody takes over (mouse, touch, or keys once the focus is in the game).

- **For:** a rule whose result surprises, understood by trying it.
- **Not for:** something with no lever for the reader to pull, or a page read for reference.
- **Replace first:** `ROAD` in `road.js` (the model), then `paint()` (its look) and `DEMO` (what it shows by itself) in `game.js`. Run `node still.mjs` to redraw the picture without script, and reword the readout beside it in `index.html`. **Opened from disk:** it does not run; the words and the still drawing show.

### `film/`

A film made from code, sought back and forth by scroll, with a still for each moment.

- **For:** motion too heavy or too exact to draw live, the same for every visitor.
- **Not for:** anything the reader changes, words that change often (they are drawn into the frames), or a tight data budget.
- **Replace first:** `draw()` and the times in `scene.js`, then run `render.py`, then the chapters in `index.html`: one for each time in `STILLS`, and one for the end. **Opened from disk:** the stills follow the chapters; the film does not load.

`poster.py` and `render.py` need `agent-browser` on the PATH, `render.py` also `ffmpeg` with libx264 and `ffprobe`; `still.mjs` needs Node.

## Weight on the wire

Measured on 29 December 2026: every file a page fetched when scrolled to its end at 1440x900. Text is gzipped by `gzip -9`; a plain static server that does not compress sends the larger figure.

| Starter | Compressed | Uncompressed | Notes |
|---|---|---|---|
| `scene-3d/` | 208 KB + 320 to 380 KB | 236 KB + 2.2 MB | the second figure is Three.js from jsDelivr, sent with Brotli, which holds copies of two sizes; phones get a smaller still |
| `drawn-story/` | 79 KB | 167 KB | most of it is the drawing |
| `play/` | 51 KB | 79 KB | |
| `film/` | 1.45 MB | 1.46 MB | 1.34 MB is the film; with less motion asked for it is not fetched |

`tests/test_starters.py` in Mifal's repository holds each folder under a stated size.

## What comes with them

- **Three.js 0.188.0** comes from jsDelivr, pinned, with integrity hashes in the import map, because vendoring it would add 2.2 MB to every copy of this skill. Since 0.186 Three.js publishes no minified files, so these are its full ones; the `.min.js` names jsDelivr answers for are made on the fly, and an integrity hash cannot hold them. A project with a build step installs `three` and lets its bundler shrink it. MIT, `scene-3d/THREE-LICENSE.txt`. To run without the CDN, serve the two files yourself and point the import map at them.
- **Fonts** are Latin subsets from Fontsource, under the SIL Open Font License; each `fonts/OFL.txt` travels with its files. Text in another script needs another subset.
