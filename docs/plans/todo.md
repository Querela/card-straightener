# To do: out of scope and later items

Collected from the plans, which now link here. Each section names the plan the items came from. Raw ideas that are not planned yet stay in [02-ideas.md](02-ideas.md).

## 01 — Detection pipeline ([01-pipeline.md](01-pipeline.md))

- A learned card segmenter. The pipeline accepts extra candidate sources, so one can be added without touching scoring.
- Multiple cards per photo: only one card is extracted (two side by side: the best outlined one, with a warning).
- Using the corner evaluator to move the outline (e.g. outer black border on a dark background, image26). Partly done in 05: the corner anchor moves a side's end onto a clearly visible corner; image26 is fixed with `--depth`.
- Folded or creased cards: de-bending models one smooth (cubic) profile per side.
- `--width` with "auto" option, parity with picker web app to use the photos original resolution?

## 02 — Interactive edge/corner picker ([02-picker.md](02-picker.md))

Kept in [02-ideas.md](02-ideas.md) order.

- Done in [09-curved-edges.md](09-curved-edges.md): curved edges (a bend fitted from the bend guides, drawn per edge, exported in the form of `warp.Bend`) and the output warp with the bend in the browser (JS port of the Coons blend). The mesh warp below stays a later option.

- Snap-to-edge: drag a corridor, points snap to the strongest gradient (needs a JS gradient pass or a bridge endpoint using `refine.fit_side`), then thin the points to a few distinctive ones while keeping the full set.
- A mesh warp (piecewise affine over the triangles of [../outline.md](../outline.md#triangle-mesh)) for strongly bent cards, as an alternative to homography + bend.
- Curve editing in the picker: drag Bézier handles and corner arcs (the 8-segment form of [../outline.md](../outline.md#bézier-segments)).
- Done in [16-build.md](16-build.md): type checking for the web code (`npm run check`, `tsc --checkJs` over the JSDoc types).
- Snap to grid / snap to line intersections. Automatic corner detection from a sharp angle change.
- Offline auto-detect in the browser (OpenCV.js), and packaging as a PWA or mobile app. The PWA shell (installable, offline) is done in [16-build.md](16-build.md); offline detection is the Pyodide item under *13*.

## 03 — Print bleed ([03-bleed.md](03-bleed.md))

- Known limitation (from the outcome notes): on cards straightened from photos whose corners are rounder than the standard outline, mirror reflects leftover background into small star shapes at the bleed corners. *Ignore edge* (`--inset`) of a few px works around it.

## 04 — Card outline representations ([04-outline.md](04-outline.md))

- The "not now" items of section 3 (curve editing with Bézier handles and rounded corners, using guides for the browser output warp, a mesh warp) are merged into the 02 items above. The guides now drive the browser output ([09-curved-edges.md](09-curved-edges.md)); curve editing and the mesh warp remain.
- Investigate image10 (from the outcome notes): the detected left side (upper half) includes background; the measured outline shows it.

## 05 — Regression guard and corner anchor ([05-corner-anchor.md](05-corner-anchor.md))

- image01 (top-loader): the bottom's middle and BR end still sit 4–6 px out, on the loader's inner line. The BR corner gives no clear arc to anchor on. Main idea (the user's original intent for corner-based detection): choose the line by the corners. A sleeve, top-loader or frame adds parallel lines outside the card, and they can be stronger than the card edge. The rounded corners belong to the card, so the card's edge joins its corner arcs smoothly, while a line further out meets them with an offset or a break. Score each candidate line of a side (refine's `max` / `outer` / `near` peaks, or every strong parallel line) by how well it continues into the visible arcs at both ends, and take the line that joins them. This changes which line is fitted; the corner anchor only bends a side's end afterwards. Other ideas: prefer the `near` rule when `outer` wins only a near-tie, or let an anchored corner pull the whole side, not only its end. Measured on image01 (2026-12-18): the photo is 800 × 800 px with the card about 544 px wide. BL is clear: its corner sits 4 px inside the fitted bottom, and the loader line meets it about 11 px too low, so the corner check would reject that line there. BR is not: the dark blue card meets a brownish background of similar brightness. Its arc scores about 0.6–0.85 (tolerant template, out of 1) whether the corner is placed on the loader line or on the card's visible rim about 11 px higher. Along the bottom, every line candidate that follows the card (BL −4 → BR −12) is weaker than the loader lines (edge support 1.4 vs 2.0–2.6). So the idea needs a sharper photo, or a top-loader photo with clear corners at both ends, to be tested. On image01 it would not move BR.
- image15: the left side's upper two thirds follow a blurred blue object behind the card (`outer` peak rule). Ideas: reject an `outer` peak whose edge is much blurrier than the card's other sides, or check that the strip it adds looks like the card.
- image08: `--align auto` rotates by −0.59° to level the print, which shows background at TR and on the upper left. With `--align edges` the print measures −0.33°, but the same card in image09 gives +0.13°, so the skew comes from image08's outline, not from the print. `--align edges` removes the background, but the lower-left side then looks slightly distorted. Postponed; until then pass `--align edges` by hand if needed. Then record image08 in `data/regression.jsonl`.

## 06 — Measuring grid in the picker ([06-measure-grid.md](06-measure-grid.md))

- A card-aligned grid like `edge_grid.jpg`: lines parallel to each side of the outline, numbered by the distance from it. Not chosen for now (the measuring tool gives the offset to the outline instead).
- The ruler numbers along the top of the image can sit under the measure panel at the top left.

## 07 — Occlusion mask ([07-occlusion.md](07-occlusion.md))

- Use the mask during detection: drop refinement samples and corner checks under an occluder, and let a side's fit ignore the stretch a finger covers. The mask is diagnostic only so far.
- Clear acrylic stands: found from their edges since 07b (image01, image13); image14's small hooks only with `--edge-model` (07c). Without the model, ideas for image14: a veil (lighter, less saturated) over the strip between two crossings; the stand's legs below the card.
- `--edge-model` speed: TEED takes about 0.5 s on the four strips around the outline (corners are run twice; strips could be cut to the sides' middle parts, or run at half resolution). Its effect was measured on 10 occluders only: watch for edge shapes on new photos (the flank rule `EDGE_FAR_OUT` separates real hooks, 23 px or more out, from art breaking through the frame, 13–17 px, by a small margin).
- image13 with `--edge-model`: the lip strip reaches about 8 px higher than the stand's front plate.
- Segmenters as refiners (07c): MobileSAM, prompted with a point inside a found region and negative points on the clean card nearby, grew image14's hooks to their full area (33 % → 85 %) and changed nothing else; +1.1 s. Worth another look with more clear-stand photos. On their own (box prompt: occluded = card minus segment) segmenters are unreliable: they treat a card's border as an object of its own (image03, image16).
- A "possible" level in the mask (grey) for candidates the keep rule rejects: measured in 07c, it adds recall only without the edge model, and marks holo cards (image05, 06, 10) and image25. Reconsider with more examples.
- Not tried: MediaPipe hands (fingers are found by colour; the palm detector needs a visible palm), transparent-object segmentation (Trans10K-style models: too heavy).
- The wide canvas for the colour crossings: more background around the card for the outside GrabCut (the edge crossings did not need it; see 07b in the plan).
- Objects lying entirely inside the card (a coin, a sticker): not found, since nothing crosses the outline. Needs examples first; likely many false positives on card art.
- Occlusion in the output: flag or inpaint the covered pixels of the card image (the mask `<name>_occlusion.png` is already aligned with it), or hand it to the bleed tool as pixels to ignore.
- Synthetic occluders: irregular shapes (fingers as curved blobs, stand legs, a second card, coins), and stand bars that reach further below the card (now they often end a few pixels below its edge, so nothing crosses the outline there). Changing the renderer changes the corner benchmark's scenes, so do it with a new baseline.
- A picker legend for the occlusion layer: region names and sizes, like the candidates legend.
- A glare or lighting quality map of the card image (not an occlusion, and not part of the detection): where highlights clip, where light is uneven. Related: the `glare` warning fires on 8 of the 9 official `2M6P_*` scans. These are digital renders without real glare, so the warning reacts to bright artwork (foil, gold). Skip the lighting checks for official / flat digital renders, or tell bright print from clipped light.
- Observed on the new official scans (`2M6P_*`, flat, all extracted correctly): the layout classification finds no text on the BREAK card (`2M6P_Classic_EN_9-2x`, text rotated by 90°, labelled `art_only`) and only part of it on the connected-art card (`2M6P_Classic_EN_20-2x`, horizontal and vertical text). A stamp detector (the 30th-anniversary Pikachu stamp) is a later idea.

## 09 — Curved edges in the picker ([09-curved-edges.md](09-curved-edges.md))

- Done in [12-corner-kinds.md](12-corner-kinds.md): arc guides added or moved by hand (*Add: Arc guide*), so the corner radius can be set from the photo without the backend.
- Done in [11-visibility.md](11-visibility.md): a visibility checklist for edge points, edge lines, bend guides, bend curves and the detected outline (the eye's ▾).

## 11 — Visibility groups in the picker ([11-visibility.md](11-visibility.md))

- Edge lines as faint dotted lines, as a third state between shown and hidden (the prompt's idea; hidden completely was chosen for now).
- Keep the checklist in localStorage across page reloads (now it is kept only for the next image).
- Done in [12-corner-kinds.md](12-corner-kinds.md): more kinds for the edges panel's *Add*: *Corner* (pin a corner by clicking) and *Arc guide*, with the panel's buttons following the kind.
- Add to the nearest edge: a click adds its point (edge point or bend guide) to the edge whose line is nearest the click, instead of the active edge. Only once every edge has 2 points, so all four lines exist; until then the active edge and its automatic advance stay as they are. Bend guides profit most, since they are placed along one edge's curve.
- A warning for an edge point far off its line (e.g. image08's left edge, 35 px out, which tilts the line and moves the corner), beyond the residual label shown on click.

## 12 — Corner points and arc guides by hand ([12-corner-kinds.md](12-corner-kinds.md))

- With *Add: Corner*, a click on an unpinned corner's marker (the crossing of the edge lines) opens its menu instead of pinning there; *Pin here* in that menu, or a drag, pins it. Only *Arc guide* lets clicks pass the markers.
- An arc guide placed by hand is taken as it is. It could snap to the 45° point of the corner's rounded edge (strongest gradient along the diagonal), like the snap-to-edge idea under *02*.

## 13 — Detection in the browser ([13-port-eval.md](13-port-eval.md))

- Restored (lost from the *04* list in commit `45ecda5`): Pyodide has opencv-python and could run the pipeline code unchanged, but it is a large download; OpenCV.js has a fast remap, but the bend maps still need writing. Plan 13 compares both, plus a JS port and WebAssembly.
- Done in [16-build.md](16-build.md): type checking for the web code (`npm run check`).
- Raise the minimum to `opencv-python-headless>=5.1`: with OpenCV 4.x two regression photos fail, because `cv2.remap` quantises sub-pixel positions in 4.x and `measure_bend` flips on it ([docs/porting.md](../porting.md#dependency-versions)). Alternatively make the bend choice robust to resampling, which would also let Pyodide (OpenCV 4.11) and a bytedeco Java port (4.14) agree.
- Done in [17-pyodide.md](17-pyodide.md): in-browser detection in the picker via Pyodide with our OpenCV 5.1 build. The sketch was: move `lab/port-eval/pyodide/{build.py,build_opencv.sh,recipes/}` to `scripts/` (build the wheel in CI or keep it as a release asset), copy the bundle into `dist/web/pyodide/` after the Vite build (generated and large, so not in `src/web/public/`), load it in a module worker `src/web/detect/worker.js` on demand (`new Worker(new URL(…, import.meta.url), {type: 'module'})`, which works unbuilt and built; `worker.format: 'es'` is set), and cache it on first use with a Workbox `runtimeCaching` rule in the app's service worker (sketched in `vite.config.mjs`); keep `/api/detect` as the fast path. Since 16 the pages know whether a backend is there (static mode), which decides between the two.
- Speed of the pipeline in every runtime (plan 13, phase 5c): `np.intp` in `candidates.sample` done in plan 14 (float32 measured and dropped, vectorised `line_quads` evaluated, see section 14); still open: scoring many candidates per call instead of thousands of small NumPy calls; guarded by `scripts/regression.py check`.
- Grow the JS port stage by stage (rectify, refine, bend) behind the fixture and port-map guards, with the custom opencv.js build in CI; `src/web/` is on the Vite build since [16-build.md](16-build.md); a library build of the port can become another Vite config or mode.
- Speed of the JS path: a smaller grabCut input, then threads via `coi-serviceworker`, before more of our own WebAssembly.
- Java, if needed: JEP for reuse (native CPython beside the JVM), or a port on bytedeco OpenCV with the same guards.

## 10 — Picks as CLI input, comparison ([10-picks-cli.md](10-picks-cli.md))

- `benchmark.py` / `regression.py` taking the whole outline (bend, corners) from these comparisons, not only the corners.
- The picker reading `compare.jsonl` / the diff mask as a layer.
- `data/regression.jsonl` as an input format (its bend has no card size).
- Reference outlines made from the photo itself (not adopted from the pipeline), so known errors such as image01's bottom right show in `--compare`.

## 14 — Faster `candidates.sample` ([14-sample-speed.md](14-sample-speed.md))

- Not in scope (the user chose intp and float32 only): scoring many candidates per call in `score_quad` instead of thousands of small NumPy calls; `complete_side` (2,309 `ratio_at` calls per photo).
- Vectorised `line_quads`: evaluated, bit-identical and 6–7× faster (≈ 4% of the pipeline in CPython, 6% in Pyodide), not integrated because the loops read more easily; the code is in `lab/port-eval/py/line_quads_vec.py` if that is weighed differently later.

## 15 — One `src/` and one `tests/` ([15-src-layout.md](15-src-layout.md))

- Done in [16-build.md](16-build.md) (with `bleed/app.js` for bleed-app, and `lab/port-eval` kept as its own package): with the ES module / Vite step: split `src/web/` into `lib/` (geometry, bend, warp, bleed, storage), `picker/` (app, ui, viewer, layers, picker), `bleed/` (bleed-app) and `public/` (favicons), with `index.html`, `bleed.html` and `style.css` at the top. A root `vite.config.mjs` with `root: 'src/web'` and both pages as `rollupOptions.input` builds into `dist/web/`; further outputs (Pages vs. bridge, a library like the lab's) become Vite modes or extra configs, and `lab/port-eval` could become an npm workspace of the root `package.json`.
- Done in [16-build.md](16-build.md): type checking for `src/web/` in the root `package.json` (`npm run check` with a `jsconfig.json`).

## 16 — Build system for the web apps ([16-build.md](16-build.md))

- the type check of `tests/web/`. On 2026-12-22 it gave 27 errors without strict (fixture data as `number[]` instead of `[number, number]`, state literals with `mode: string`), 182 with strict (mostly "possibly null" after an assert). So probably a separate config with `strict: false` for the tests.
- Shared types as hand-written `.d.ts` files (types only, the browser never loads them, so no transpiling), if the JSDoc for the picker state, `Bend` or `Pixels` gets heavy. `.ts` sources are not planned: the backend serves `src/web/` unbuilt, and browsers do not run TypeScript.
- `npm run dev` starts in static mode when the backend is not running yet (Vite's proxy answers 502); reload after starting `card-straightener picker`.

## 17 — Detection in the browser ([17-pyodide.md](17-pyodide.md))

- `imageio.from_pixels` drops an alpha channel that is opaque everywhere (a decoded JPEG has none), while `load_image` keeps the alpha of an opaque RGBA PNG file. Results are the same on the regression set; align the two if a difference ever shows up (e.g. `warnings` about transparency on flat scans).
- The OpenCV wheel job in `pages.yml` has not run on GitHub yet (it was verified locally only through the build job's steps with the existing wheel): watch its first run (about 15 minutes, `OPENCV_JOBS=2`).
- Pyodide start-up: a memory snapshot would cut the 3–4 s, once Pyodide makes it public API. Preloading the runtime in idle time after the user agreed once (instead of on the first Hint) is a cheap alternative.
- Detection in the browser per photo is 5–10 s (with depth ~+5 s); the pipeline speed items under *13* help here most.
- Text recognition (OCR rec/cls) is not offered in the browser (`ModelFile.browser`): the layout notes need only the detector. Titles (`card-straightener title`) stay a CLI feature.
- `about.json` of the bridge has no build date; the version comes from the installed metadata (`uv sync` after a version bump).
- Firefox and Safari: depth and text detection should work (no JSPI needed), TEED reports "not used"; only Chromium is in the e2e checks.

---

## Spontaneous ideas

- using outline points create simple SVG in format of the original photo where the outline is the path; additional features could be adding each of the signals/layers from the pipeline as separate SVG groups (which could be controlled via javascript, -> visibility); image could be embed or relative import; either as python CLI extract card result or in webapp as download
- debug grid as 2D with rows according to steps described in the pipeline overview SVG; but it would also make it more difficult to just merge multiple grids from different images together.
- gradient field as heatmap?
- next level: "in-browser workflow management", storage of uploaded photos, their annotations; history and bulk upload/download; handover to different tools (e.g., picker -> bleed)
- parity check between webapp and python pipeline?
- web vm like https://progrium.github.io/minipg/ via https://progrium.github.io/hyper9/ ?

## questions

- does the webapp provide the python cli image as download or just the web version using the 4 corner points? the python cli is likely a bit more accurate? -- I think I already asked this...

## bugs

- slowly panning with measurement grid enabled: grid seems to wobble

## other project ideas - likely out of scope here?

- gather all official pokemon images
  - train a classifier for card detection
    - card detection should preferably also work with half of the card missing (e.g. on card shows often crowded and cards are layered on top of each othe), either horizontally or vertically
    - lots of card scanners out there, some open-source, some closed-source, investigate approaches
      - static/live images (videos)
      - single, multi card detection
  - cluster/group similar cards
    - either cards that have almost the exact art but differ in that they have stamps or different set icons, or some really minor modification --> goal is the detection of reprints
    - cards with similar style
      - cards from same artist (--> gold standard is the artist mentioned on the card, usually)
      - cards with a theme: cartoony, clay doll, knit doll, 3d render, ...
      - different types like groups of pokemon, cameo, evolutions
  - use it to detect card quality
    - occlusion detection
    - card modifications: stickers, drawings
    - card condition: creases, bends, rips
    - image quality: glares, blurs, ...
