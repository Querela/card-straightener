# Plan 04: card outline representations (key points, thinned measured, Bézier, mesh), explainer doc, picker guides, code comments

Prompt: [04-prompt.md](04-prompt.md). Result: [../outline.md](../outline.md) (representations, with figures), [../approach.md](../approach.md) (pipeline figures), picker notes in [02-picker.md](02-picker.md#implementation-notes-2026-12-17).

## Context

The picker's *Adopt ▾ Outline* currently adds 32 measured edge samples per side (`outline_samples` in `scripts/serve_picker.py`). That is too many, and it leaves the rounded corners out. Tile 1b of the debug grid shows the card shape very well. It is not drawn from points: `card_outline()` in `src/card_straightener/debug.py` builds it from a model, mapped to the photo through the output's own remap (`warp.output_maps`). The model has three parts:
- the quad (homography);
- a per-side `Bend` profile (a polynomial over t in rectified space);
- the corner radius (`analysis.metrics["corner_radius"]`, else `CORNER_RADIUS_RATIO`).

The user wants:
- the fewest points that rebuild that outline (model key points, the preferred option);
- for comparison: the measured outline thinned by Douglas–Peucker, a Bézier form with handles, and a triangle mesh;
- a debug image comparing these side by side;
- explainer documents with diagrams, because the approaches are hard to picture: for the outline representations and for every step of the existing detection pipeline;
- the picker to use the key points instead of the 32 dots;
- comments in long and math-heavy code;
- the plans numbered in `docs/plans/`.

**Answer recorded in the doc.** Outline points are saved today (`samples` in the JSON export, autosave and annotations), but they are hints only. The quad, the output warp and the annotation quad come from edge points and pins alone, and that stays. Guides matter for the output only with the later "curved edges" step: fit the bend from the guides, export a `Bend`, and warp with it in the browser.

## 1. Python — new `src/card_straightener/outline.py`

- `card_to_photo(r, pts_card)`: map card-pixel coordinates to the photo with the output maps. This is factored out of `debug.card_outline`, which then reuses it: same result, checked in a test.
- `key_points(r) -> list[KeyPoint(kind, where, x, y, weight)]`, the model key points:
  - **edge**: 2 per side at t = 0.25 / 0.75 through the homography only. They lie on the quad's side lines, as Adopt's corners do.
  - **bend**: only where a side's `Bend` profile peaks above ~0.5 photo px. A bulge gets 1 point at its extremum, a cubic or curl gets 2. They lie on the 1b curve.
  - **corner**: the 45° point of each rounded corner. With tangency to both sides, it fixes the arc.
  - **weight**: 1 for edge points; for the others, the deviation they explain.
  - **Flat scans**: the image border.
- `measured_outline(r)`: the photo measured along the whole 1b outline, corners included:
  - search along the normal of each `card_outline` vertex (~400) for the gradient peak;
  - the peak and sub-pixel search moves out of `refine.fit_side` into a shared helper that takes base points and normals;
  - outliers are dropped with a robust running median.
- `simplify(points, tol≈1 px)`: Douglas–Peucker on the closed polyline.
- `bezier_outline(r)`: 8 cubic segments (4 sides, 4 arcs). The anchors are where each arc meets its sides. Each handle points along the tangent and is fitted by least squares to the 1b points; the arcs start from k = 0.5523·r. Result: 8 anchors and 16 handles, plus the deviation.
- `mesh(points, polygon)`: a Delaunay triangulation (`cv2.Subdiv2D`) of a point set (the Douglas–Peucker or key points plus a few interior points), keeping the triangles inside the outline. It is shown as an alternative representation. The doc notes that such a mesh also allows a piecewise-affine warp, a later alternative to homography plus Bend.
- `accuracy(rebuilt, outline)`: the max and mean distance to the 1b outline, plus the point count, for each representation.

## 2. Debug image: `outline_points.jpg` (+ grid tile "1c")

- `debug.outline_points_image(r)`: four panels on the dimmed photo, each with the 1b outline as a thin reference line:
  1. **Key points**: colour by kind, size and brightness by weight.
  2. **Measured + Douglas–Peucker**: the measured points tiny and faint (inliers and outliers in different shades), the Douglas–Peucker vertices bright.
  3. **Bézier**: anchors as squares, handles as small circles on thin lines, the curve drawn from them, like an SVG path editor.
  4. **Mesh**: thin triangle edges, vertices as dots.

  Each panel title gives the point count and the max/mean deviation, and each panel has an enlarged crop of one corner.
- `scripts/extract_card.py --debug` writes the image next to `grid.jpg`. `build_row` gets the tile "1c outline points" (panel 1 only).

## 3. Explainer doc: `docs/outline.md` with annotated SVGs

- Hand-written schematic SVGs in `docs/img/outline-*.svg`, with exaggerated bend and radius and labelled parts. They are embedded in the Markdown as images. Prose is not hard-wrapped.
  1. **Edge lines → corners**: the picker principle; 2 points per side, lines extended, corners at the intersections.
  2. **Measured edge samples**: the current 32 per side, the corner zones left out, outliers rejected by the robust curve fit and bin means.
  3. **The 1b model**: quad → homography → rectified rectangle, `Bend` profile as a displacement over t, the rounded corner radius, mapped back through the remap.
  4. **Key points**: edge, bend and corner points on that model, and why they rebuild it.
  5. **Douglas–Peucker** thinning, with its tolerance band.
  6. **Bézier** anchors and handles, and why one is a polynomial over a straight base.
  7. **Triangle mesh**, and its use for a piecewise-affine warp.
- Each section gives its numbers on the examples (counts and deviations from section 1), and the doc closes with which representation the picker uses and why.
- **The detection pipeline gets the same treatment.** `docs/approach.md` gets one annotated SVG per step (`docs/img/pipeline-*.svg`), and its prose is checked against the code while commenting (section 5). The steps:
  1. **Signals → candidate quads**: Canny edges, LSD lines, the foreground model and GrabCut, contours and hulls; candidates scored (the `score_quad` terms).
  2. **Refine**: normal search along each side, the max/outer/near peak rules, the robust line fit with inliers, support, rms and bend.
  3. **Rectify**: homography to 63:88, bend measured in rectified space (`side_profile` → `Bend`), the Coons blend, the border snap (inner frame line → outer edge), content alignment.
  4. **Corner check**: corner crops, the radius estimate, missing corners.
  5. **Analysis**: ratio, tilt, glare, sharpness, layout, warnings.

  An overview diagram (`pipeline-overview.svg`) shows the steps as boxes, with the debug-grid tile number that shows each step (1, 1b, 2 … 11). The grid tiles and the doc then explain each other.
- Not now, recorded under "Later": an editing mode in the web app for curves (Bézier handles, rounded corners); using guides for the browser output warp (a JS port of `output_maps` with Bend recommended; or Pyodide, which has opencv-python, heavy; or OpenCV.js); and a mesh warp.

## 4. Bridge and picker

- `/api/outline` returns `{quad, outline (1b polygon, ~200 points), key: [{kind, side|corner, x, y, weight}], simplified}`, cached per path. `outline_samples` is removed.
- Model (`web/picker.js`):
  - **Bend guides** stay in the edges' point lists as `sample: true` with `kind: 'bend'`, so promote, delete and residuals keep working.
  - **Corner-arc guides** go into a new `arcs: Record<Corner, Point | null>`. They are not promotable.
  - **The 1b polyline** is display only.
  - All are set and removed together, undoable, by the existing *Outline* toggle (`setSamples` / `removeSamples`).
  - **Saving:** `picks()` writes `guides: {bend: {edge: [[x, y]]}, arc: {TL: [x, y]}}`; reading also accepts the old `samples` key. The bridge save stores `guides`.
- Viewer, info panel and help:
  - **Viewer:** with Outline on, a thin 1b outline; bend guides as hollow dots; arc guides as hollow squares.
  - **Info panel:** "bend +x px" per side and "arc r ≈ n px" per corner.
  - **Help:** the legend gets the new kinds.

## 5. Code comments

- **Long functions**: a docstring that outlines the flow, plus `# 1. …` step comments:
  - `pipeline.process`, `pipeline.snap_to_border`;
  - `candidates.score_quad`;
  - `analysis.analyze`;
  - `synth.make_scene`;
  - `serve_picker.make_handler`.
- **Math- and numpy-heavy code**: short what/why comments on non-obvious lines (homogeneous coordinates, normals, TLS/SVD, polyfit meaning, Coons blend, robust sigma via MAD, sub-pixel parabola):
  - `geometry.py`;
  - `warp.homography` / `output_maps` / `Bend`;
  - `refine.fit_side` / `_fit_points`;
  - `pipeline.side_profile` / `choose_bend` / `settle_bend`;
  - `corners.py`, `signals.py`;
  - the new `outline.py`;
  - `web/geometry.js`.
- No behaviour changes; the tests must stay green.

## 6. Docs reorganisation

- `git mv` the plans into `docs/plans/`, each next to the prompt it came from:
  - `plan.md` → `01-pipeline.md`; its prompts `prompt.md` → `01-prompt.md` and `prompt2.md` → `01-prompt-2.md`;
  - `picker-plan.md` → `02-picker.md`;
  - `ideas.md` → `02-ideas.md`, the source of both 02 and 03; it is still the living idea list, and both plans link to it;
  - `bleed-plan.md` → `03-bleed.md`;
  - `feedback.md` → `04-prompt.md`, the prompt of the new plan;
  - new: `04-outline.md`, this plan plus its outcome.
- The reference docs stay in `docs/`: `approach.md`, `outline.md`, `bleed.md`, `ablation.md`.
- Fix the relative links (`../prompt.md`, `../ideas.md`, …) and the references in README.md and the other docs. The `.ai/` logs stay untouched.
- Add a short `docs/plans/README.md` listing the plans in order with one line each. Cross-link `02-picker.md` ↔ `04-outline.md` ↔ `docs/outline.md`, and update the "Edge samples" note and the "Later" bullets in `02-picker.md`.
- Save a memory: plans go to `docs/plans/NN-name.md`. This updates the existing "plans-in-docs" memory.

## Files

- New: `src/card_straightener/outline.py`, `docs/outline.md`, `docs/img/outline-*.svg`, `docs/img/pipeline-*.svg`, `docs/plans/*`, `tests/test_outline.py`.
- Changed docs: `docs/approach.md` (diagrams per step).
- Changed: `debug.py`, `refine.py`, `extract_card.py`, `serve_picker.py`, `web/{picker,viewer,ui,app}.js`, the comment-only modules (section 5), README, the docs links, and the tests (`test_picker_bridge.py`, `web/tests/picker.test.js`, `tests/e2e_picker.py`).

## Verification

- **`tests/test_outline.py`** on a synthetic card with a known bend and radius:
  - key points rebuild the 1b outline within 0.5 px;
  - edge points lie on the quad's sides;
  - a straight card gives no bend points;
  - Douglas–Peucker keeps the deviation ≤ tol with far fewer points;
  - the Bézier deviation is under 0.5 px;
  - mesh triangles lie inside the outline;
  - `card_outline` is unchanged after the refactor.
- `uv run scripts/extract_card.py examples --debug`: inspect `out/debug/image05/outline_points.jpg`, image06 and a flat scan. The numbers go into `docs/outline.md`.
- **Model tests** (`node --test web/tests/`): `guides` round-trips, old `samples` still import, arc guides are not promotable.
- **Browser test** (`tests/e2e_picker.py`): Outline on adds at most 16 guides plus the line, the points and corners stay unchanged, and the export contains `guides`.
- The full `uv run scripts/run_tests.py`, with `NO_PROXY=127.0.0.1,localhost`. Check that the doc links resolve (a grep for `.md)` targets) and that the SVGs render (open them in a browser).

## Outcome: deviations from the plan (2026-12-17)

- **Model API**: instead of a free `card_to_photo(r, pts)`, `outline.OutlineModel` holds quad, card size, `Bend` and radius (`OutlineModel.of(result)`), with `to_photo` (exactly the arithmetic of `warp.output_maps`), `to_card`, `polygon` and `arcs`. `debug.card_outline` is now `OutlineModel.of(r).polygon()`. It is not identical to the old version: that one looked up the remap at the nearest output pixel, which moved points by up to 1.8 photo px on high-resolution photos; the new mapping is exact. `warp.bend_offset` was split out of `bend_displacement` for this.
- **Key points**: bend points use restricted shape families (1 point: symmetric bulge, 2: bulge + lean, 3–4: free polynomial), so few points still fix a profile; the count per side is the smallest that rebuilds the profile within 0.5 photo px over the *whole* side (a check only between the corner arcs let the corner arcs drift by 2 px). `rebuild` needs two refinements to get there: a second round that removes the shift a bent neighbour adds along a side, and a fixed-point iteration to undo the bend at the corner points (one step left the radius 5 % off). Weight of bend points: the side's largest displacement in photo px; of corner points: the radius in photo px.
- **Measured outline**: the refinement's peak search was split into `refine.normal_profile`, `peak_selections` and `peak_points` (behaviour of `fit_side` verified identical on four photos). Besides the running-median test, points must stay near the typical offset to the model, since a run of wrong edges agrees with its own neighbours. Douglas–Peucker runs per connected run of kept points (`simplify_measured`), so a hidden stretch stays open instead of being cut across (first version: 46 px "deviation" on image10 from such a shortcut); its accuracy is reported one way (points to the outline) plus *coverage*. Flat scans use the model outline (nothing to measure at the image border).
- **Mesh**: built on the thinned *model* outline, not the measured one (gaps).
- **Debug image**: each panel has crops of two corners (TL, BR) *below* the photo, centred on the arc's 45° point (first version: one inset over the photo hid the BR corner). Tile 1c shows the key points.
- **Picker**: bend guides keep `sample: true` without an extra `kind` field (every sample is now a bend guide); actions are `setGuides` / `removeGuides`. The outline line and the arc guides are part of the undo snapshots. Adopt's *Outline* counts as on when there are arc guides only (a straight card has no bend guides). The bridge also returns `radius` and `stats`; NaN (nothing measured) becomes `null` for JSON.
- **Figures** are drawn by `scripts/doc_figures.py` (computed curves, real Douglas–Peucker and Delaunay) rather than written by hand, so they can be regenerated; 13 SVGs in `docs/img/`.
- **Comments**: as planned. The comment pass also found seven issues in existing code, fixed afterwards:
  - `geometry.estimate_pose`: the comment said + = counter-clockwise; it is clockwise on screen.
  - `geometry.estimate_pose`: `tilt_axis` gave the direction the normal leans; it is now the axis the card turns about (+90°; unused elsewhere).
  - `candidates.py` docstring: now lists the four generators, including `minrect`, with depth silhouettes as a mask, plus completion and the two winner checks.
  - `candidates.score_quad`: the duplicate `if depth_sup` blocks are merged.
  - `refine.refine_quad`: the ratio note now says whether a side was searched symmetrically or kept on the candidate.
  - Bridge uploads: a leftover `.part` file is no longer taken for the stored picture (new test).
  - `orderCorners` in JS: gained the portrait option of the Python version.
- **Found with the new debug image**: on image10 the detected left side (upper half) includes background; the measured outline shows it. To investigate separately.

Tests: `tests/test_outline.py` (15), `tests/test_picker_bridge.py` (guides, save format), `web/tests/picker.test.js` (24), `tests/e2e_picker.py` (120 checks). Full suite: 85 pytest, 43 node.
