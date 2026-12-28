# Card outline: points, curves and meshes

How the card's outline can be described by points, and which description the picker uses. The figures are schematic (bends and radii exaggerated); they are drawn by [scripts/doc_figures.py](../scripts/doc_figures.py). The code is in [src/card_straightener/outline.py](../src/card_straightener/outline.py); the plan and its outcome in [plans/04-outline.md](plans/04-outline.md). For the detection steps before this, see [approach.md](approach.md).

## Edge lines: what the picker clicks

![Two points per edge, lines extended, corners at the intersections](img/outline-edge-lines.svg)

The picker (and the pipeline) never locate a corner directly. Each edge gets a line through its points, and each corner is where two lines cross. A rounded, chipped or hidden corner therefore does not matter. This is why *Adopt: corners* adds 2 points per edge, and why the quad, the output warp and the saved annotation come from these points (and pins) alone.

## The outline of tile 1b: a model, not points

![Quad, homography, bend profile and corner radius](img/outline-model.svg)

Tile 1b of the debug grid (the fit check) shows the card very tightly. It is not drawn from measured points but from the same model the output warp uses (`OutlineModel`):

1. **The quad** and its homography H, which maps it onto the 63:88 card rectangle (card space, e.g. 750 × 1048 px).
2. **A bend profile per side**: a polynomial p(t) (at most cubic) of how far the real edge lies outside the rectangle, over the position t ∈ [0, 1] along the side, clockwise (top TL→TR, right TR→BR, bottom BR→BL, left BL→TL). A bulge is zero at both ends; a curled corner is not.
3. **The corner radius** (measured by the corner check, else 4.7 % of the width).

The output warp maps every card pixel back to the photo: first it shifts the pixel by the bend (the four profiles blended across the card, a Coons patch), then it applies H⁻¹. The 1b outline is the rounded rectangle mapped the same way (`OutlineModel.to_photo`, exactly the arithmetic of `warp.output_maps`).

## Key points: the fewest points that rebuild the model

![Edge, bend and corner key points, and the corner geometry](img/outline-key-points.svg)

`key_points()` turns the model into points of three kinds. The debug image and tile 1c colour them the same way:

| kind | where | how many | fixes |
| --- | --- | --- | --- |
| edge (green) | on the quad's side lines at t = 0.25 / 0.75 | 2 per side | the four lines, so the quad and H |
| bend (orange) | on the curved outline, between the corner arcs | 0 on a straight side, 1–4 on a curved one | the side's bend profile |
| corner (magenta) | the 45° point of each rounded corner | 1 per corner | the corner radius |

The edge points are the same points *Adopt: corners* gives. The arc of a rounded corner touches both side lines, so its centre lies on the 45° line from the corner, and the 45° point lies d = r(1 − 1/√2) from the corner along each side. One point therefore gives the radius: r = d / (1 − 1/√2).

![Restricted profile shapes for 1, 2 and 3–4 points](img/outline-profiles.svg)

For bend points the shape family depends on the count, so that few points still fix the curve. One point is a symmetric bulge c·t(1−t). Two points are a bulge plus a lean, a·t(1−t) + b·t²(1−t). Both families are zero at the corners. Three or four points give a free polynomial of degree 2 or 3, needed for a curled corner. Each side gets the smallest count whose curve stays within 0.5 photo px of its profile over the whole side. Profiles are at most cubic, so four points always suffice.

`rebuild()` does the reverse:
1. lines from the edge points, and the quad from their intersections;
2. the bend points mapped into card space, and the profiles fitted to them (two rounds, removing the shift that a bent neighbour adds along the side);
3. the radius from the corner points.

The test suite checks that the rebuilt outline matches the model within 0.5 px, also for curls and leaning bulges.

## Measured outline and Douglas–Peucker

![Measured points thinned by Douglas–Peucker; gaps stay open](img/outline-douglas-peucker.svg)

For comparison, `measured_outline()` measures the photo itself along the whole outline, corners included. It runs the refinement's gradient-peak search (`refine.normal_profile` → `peak_selections` → `peak_points`, rule "near") along the normal of each of ~460 outline vertices. A point is dropped when it jumps away from its neighbours (robust running median) or lies far from the typical offset to the model; a run of wrong edges, such as an inner frame line, agrees with its own neighbours, so the first test alone misses it. Douglas–Peucker (`cv2.approxPolyDP`, tolerance 1 px) then thins each run of kept points on its own. Where nothing was measured (a finger, a sleeve edge) the outline stays open; joining the ends would cut across the corner. *Coverage* is the share of the outline where an edge was found. On a flat scan the card is the image border and there is nothing to measure, so the model outline is used.

## Bézier segments

![Anchors and handles of one corner and the following side](img/outline-bezier.svg)

`bezier_outline()` describes the model with 8 cubic Bézier segments (4 corner arcs, 4 sides), the form a vector editor would use. Anchors lie where an arc meets a side, and handles point along the outline there, so the segments join without a kink. Only the two handle lengths per segment are free; a least-squares fit to points on the true curve sets them (for a quarter circle they come out near 0.55·r). 24 control points describe the outline within 0.5 px on every example. This is a candidate for a later curve-editing mode in the picker.

## Triangle mesh

![The mesh on the photo and in card space; one affine map per triangle](img/outline-mesh.svg)

`mesh()` triangulates the thinned outline plus a few points inside the card (Delaunay, `cv2.Subdiv2D`), keeping the triangles inside the outline. As a description of the outline it adds nothing over its boundary. Its use would be a different warp: each triangle mapped to card space with its own affine map (piecewise-affine warp), an alternative to homography + bend for strongly bent cards.

## Results on the examples

`uv run card-straightener extract examples --debug` writes `out/debug/<image>/outline_points.jpg` with the four representations side by side (key points, measured + Douglas–Peucker, Bézier, mesh), each over the 1b outline in grey, with enlarged crops of the TL and BR corners below. Tile 1c of `grid.jpg` shows the key points alone.

Deviations are distances to the 1b outline in photo px (max / mean): both ways for key points and Bézier (they describe the whole outline), points-to-outline for the measured outline (plus its coverage).

| image | key points (bend) | key points max / mean | measured coverage | Douglas–Peucker points (runs) | max / mean | Bézier max |
| --- | --- | --- | --- | --- | --- | --- |
| image05 (bent, perspective) | 23 (11) | 0.35 / 0.05 | 84 % | 110 (5) | 3.88 / 0.79 | 0.31 |
| image06 (flat on a table) | 12 (0) | 0.00 / 0.00 | 93 % | 44 (4) | 1.41 / 0.27 | 0.19 |
| image07 | 15 (3) | 0.34 / 0.05 | 99 % | 29 (1) | 2.08 / 0.41 | 0.13 |
| image10 (held, curled) | 26 (14) | 0.39 / 0.07 | 89 % | 103 (5) | 3.19 / 0.66 | 0.41 |
| image17 | 12 (0) | 0.00 / 0.00 | 100 % | 20 (1) | 2.40 / 0.20 | 0.17 |
| image16 (flat scan) | 12 (0) | 0.00 / 0.00 | flat scan | 20 (1) | 0.79 / 0.02 | 0.10 |

Over all 27 examples, key points need 12–26 points and rebuild the outline within 0.48 px (mean ≤ 0.14 px); 9 cards have no bend points at all. On photos the measured outline covers 76–100 % of it, and where it disagrees with the model by more than a few pixels it is worth a look. On image10 it showed the detected left side (upper half) taking in background: the model was off there, not the measurement. The cause was the refinement's ratio referee, now fixed ([approach.md](approach.md#2-refine-to-sub-pixel-edges-refinepy)); coverage rose from 77 % to 89 %. All four representations take 0.04–0.5 s per photo together, most of it the measured outline.

## What the picker uses

*Adopt ▾ Outline* (with the Python bridge) asks `/api/outline` for the outline and the key points, and adds them as **guides**:
- the 1b outline as a thin line (display only);
- a bend guide (hollow dot) for each bend point;
- an arc guide (hollow square) for each corner point.

The edge points are not added again: *Adopt: corners* already places them. A straight card therefore gets 4 arc guides and no bend guides. Since [plans/12-corner-kinds.md](plans/12-corner-kinds.md), arc guides can also be placed and moved by hand (*Add: Arc guide* in the edges panel, one per corner; the click goes to the nearest corner), so the corner radius can be set without the backend. The info panel shows "bend +x px" per side (the largest distance of its guides from the edge line) and "arc r ≈ n px" per corner.

Guides are saved with the picks, as `guides: {bend: {edge: [[x, y]]}, arc: {corner: [x, y]}}` (older saves with `samples` load as bend guides). The quad and the annotation quad still come from the edge points and pins alone: the straight edge lines give the corners. A bend guide can be turned into an edge point (its menu: ●), and an edge point into a bend guide (its menu: ○), so curved edges also work without the backend. Arc guides cannot become points, because a point on the rounded corner does not lie on an edge line.

### Curved edges in the picker (plan 09)

Since [plans/09-curved-edges.md](plans/09-curved-edges.md) the guides shape the output, the same way `rebuild()` uses key points:
- **Bend**: each side's bend guides are mapped into card space through the quad and fitted with the restricted profile shapes above (`src/web/lib/bend.js`, a port of `outline.fit_bend`). A side with more than 4 guides, placed by hand, gets a least-squares cubic. A side whose fit would move the edge by more than 15 % of its length is ignored, and the info panel says so; this usually means a stray guide. In *Fitted* line mode each bent edge's curve is drawn in the edge colour, and the info panel gives its largest bend.
- **Output**: the Output tab's *Straighten bends* (shown when an edge is bent, on by default) warps with the bend: each output pixel is moved by the Coons blend, then mapped through the inverse homography, as `warp.output_maps` does. On image05 and image10 (bends up to 23 px) the picker's map from the adopted guides lies within 0.4 px of the pipeline's own. The mini preview follows the box.
- **Corner radius**: the arc guides' radius becomes the default *Corner radius* of the transparent output (as a % of the standard; a value typed by hand is kept).
- **Display**: the eye's ▾ in the toolbar (plan 11) hides the edge points and the straight edge lines on their own, so the bend guides and the fitted curves can be edited without them on top.
- **Export**: *Save: JSON* and *Annotate* add `bend: {size: [w, h], profiles: [[…] × 4]}` (the form of `warp.Bend.to_json`: coefficients highest power first, in card px of `size`, sides clockwise from the top; `Bend.from_json(d, size)` rescales it to any card size) and `radius_ratio` (corner radius / card width). Both describe the card, so they are saved even with *Straighten bends* off.

`tests/fixtures/bend-fixtures.json`, written by `tests/python/test_outline.py` (`UPDATE_BEND_FIXTURES=1`), keeps the JS port and the Python fit in step.
