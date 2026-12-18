# To do: out of scope and later items

Collected from the plans, which now link here. Each section names the plan the items came from. Raw ideas that are not planned yet stay in [02-ideas.md](02-ideas.md).

## 01 — Detection pipeline ([01-pipeline.md](01-pipeline.md))

- A learned card segmenter. The pipeline accepts extra candidate sources, so one can be added without touching scoring.
- Multiple cards per photo: only one card is extracted (two side by side: the best outlined one, with a warning).
- Using the corner evaluator to move the outline (e.g. outer black border on a dark background, image26). Partly done in 05: the corner anchor moves a side's end onto a clearly visible corner; image26 is fixed with `--depth`.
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

## 05 — Regression guard and corner anchor ([05-corner-anchor.md](05-corner-anchor.md))

- image01 (top-loader): the bottom's middle and BR end still sit 4–6 px out, on the loader's inner line. The BR corner gives no clear arc to anchor on. Main idea (the user's original intent for corner-based detection): choose the line by the corners. A sleeve, top-loader or frame adds parallel lines outside the card, and they can be stronger than the card edge. The rounded corners belong to the card, so the card's edge joins its corner arcs smoothly, while a line further out meets them with an offset or a break. Score each candidate line of a side (refine's `max` / `outer` / `near` peaks, or every strong parallel line) by how well it continues into the visible arcs at both ends, and take the line that joins them. This changes which line is fitted; the corner anchor only bends a side's end afterwards. Other ideas: prefer the `near` rule when `outer` wins only a near-tie, or let an anchored corner pull the whole side, not only its end. Measured on image01 (2026-12-18): the photo is 800 × 800 px with the card about 544 px wide. BL is clear: its corner sits 4 px inside the fitted bottom, and the loader line meets it about 11 px too low, so the corner check would reject that line there. BR is not: the dark blue card meets a brownish background of similar brightness. Its arc scores about 0.6–0.85 (tolerant template, out of 1) whether the corner is placed on the loader line or on the card's visible rim about 11 px higher. Along the bottom, every line candidate that follows the card (BL −4 → BR −12) is weaker than the loader lines (edge support 1.4 vs 2.0–2.6). So the idea needs a sharper photo, or a top-loader photo with clear corners at both ends, to be tested. On image01 it would not move BR.
- image15: the left side's upper two thirds follow a blurred blue object behind the card (`outer` peak rule). Ideas: reject an `outer` peak whose edge is much blurrier than the card's other sides, or check that the strip it adds looks like the card.
- image08: `--align auto` rotates by −0.59° to level the print, which shows background at TR and on the upper left. With `--align edges` the print measures −0.33°, but the same card in image09 gives +0.13°, so the skew comes from image08's outline, not from the print. `--align edges` removes the background, but the lower-left side then looks slightly distorted. Postponed; until then pass `--align edges` by hand if needed. Then record image08 in `data/regression.jsonl`.

## 06 — Measuring grid in the picker ([06-measure-grid.md](06-measure-grid.md))

- A card-aligned grid like `edge_grid.jpg`: lines parallel to each side of the outline, numbered by the distance from it. Not chosen for now (the measuring tool gives the offset to the outline instead).
- The ruler numbers along the top of the image can sit under the measure panel at the top left.

---

## Spontaneous ideas

- occlusion detection and masking, similar to "fit" layer, create a masking layer to mask everything that covers any part of the cards like fingers/stands/...
- gradient field as heatmap?
