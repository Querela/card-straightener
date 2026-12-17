# To do: out of scope and later items

Collected from the plans, which now link here. Each section names the plan the items came from. Raw ideas that are not planned yet stay in [02-ideas.md](02-ideas.md).

## 01 — Detection pipeline ([01-pipeline.md](01-pipeline.md))

- A learned card segmenter. The pipeline accepts extra candidate sources, so one can be added without touching scoring.
- Multiple cards per photo: only one card is extracted (two side by side: the best outlined one, with a warning).
- Using the corner evaluator to move the outline (e.g. outer black border on a dark background, image26).
- Folded or creased cards: de-bending models one smooth (cubic) profile per side.

## 02 — Interactive edge/corner picker ([02-picker.md](02-picker.md))

Kept in [02-ideas.md](02-ideas.md) order.

- Snap-to-edge: drag a corridor, points snap to the strongest gradient (needs a JS gradient pass or a bridge endpoint using `refine.fit_side`), then thin the points to a few distinctive ones while keeping the full set.
- Curved edges: a quadratic fit per edge for display and de-bending, but straight end segments for the corners. Export a bend to `warp.Bend`. The outline guides of `Adopt: outline` ([04-outline.md](04-outline.md), [../outline.md](../outline.md)) are the input this needs: bend guides are the key points of each side's bend profile, so `outline.fit_profile` / `rebuild` turn them back into a `Bend` (to port to JS). Still missing: the fit in the browser, its display, and the output warp with it (next item).
- Output warp with a bend in the browser: port `warp.output_maps` with `Bend` (Coons blend, then the inverse homography) to JS, recommended, since it is small and the picker already warps with a homography. Alternatives: Pyodide (has opencv-python and could run the pipeline code unchanged, but a large download) or OpenCV.js (fast remap, but the bend maps still need writing). A mesh warp (piecewise affine over the triangles of [../outline.md](../outline.md#triangle-mesh)) is a later option for strongly bent cards.
- Curve editing in the picker: drag Bézier handles and corner arcs (the 8-segment form of [../outline.md](../outline.md#bézier-segments)).
- Type checking for the web code: the files are `// @ts-check` with JSDoc, but nothing runs a checker yet. If the JS pipeline port brings a build step, add `tsc --checkJs --noEmit` to it.
- Snap to grid / snap to line intersections. Automatic corner detection from a sharp angle change.
- Offline auto-detect in the browser (OpenCV.js), and packaging as a PWA or mobile app.

## 03 — Print bleed ([03-bleed.md](03-bleed.md))

- Known limitation (from the outcome notes): on cards straightened from photos whose corners are rounder than the standard outline, mirror reflects leftover background into small star shapes at the bleed corners. *Ignore edge* (`--inset`) of a few px works around it.

## 04 — Card outline representations ([04-outline.md](04-outline.md))

- The "not now" items of section 3 (curve editing with Bézier handles and rounded corners, using guides for the browser output warp, a mesh warp) are merged into the 02 items above: *Curved edges*, *Output warp with a bend in the browser* and *Curve editing in the picker*.
- Investigate image10 (from the outcome notes): the detected left side (upper half) includes background; the measured outline shows it.
