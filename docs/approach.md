# Approach

How a photo becomes a flat card image, and which design choices matter. Module names refer to `src/card_straightener/`. The figures are schematic (drawn by [scripts/doc_figures.py](../scripts/doc_figures.py)); each names the debug-grid tiles that show the step on a real photo (`uv run card-straightener extract PHOTO --debug`). How the final outline can be described by points, curves or a mesh is in [outline.md](outline.md); what covers the card (fingers, stands) in [occlusion.md](occlusion.md).

![The steps from photo to card and their debug-grid tiles](img/pipeline-overview.svg)

## 1. Find the card outline (`signals.py`, `candidates.py`)

A card is a rectangle with four long, straight edges. Corners are rounded and often hidden, so the detector works with *lines*, and corners are intersections of lines.

![Candidates and their score terms](img/pipeline-candidates.svg)

- **Signals**: Lab colour gradients (strongest channel per pixel), Canny, LSD segments merged into long "major lines", and a background model learnt from the image border ring (k-means in Lab) giving a foreground probability. GrabCut refines it.
- **Candidates**: quads from contours and hulls, from pairs of near-parallel line pairs, and contour quads snapped to lines.
- **Score**: one product of named terms, all visible in the debug grid:
  - edge support per side: gradient *across* the side, not along it, so texture does not count;
  - the 63:88 ratio after perspective (focal length estimated from the quad, limited to a plausible range);
  - background outside and foreground inside, colour contrast across the side, area, corner angles;
  - overhang: an edge that continues beyond the corners is a stand, table or box edge, not the card.
- **Occlusion**: if one side is hidden (stand, finger), it is completed from the other three sides and the card ratio using vanishing-point geometry.
- **Nested rectangles**: inner border lines, art boxes and text boxes often score as well as the outline. The winner is replaced by "the same rectangle, larger": a candidate that contains it, has parallel sides, keeps the ratio and has all four sides observed.
- **Depth (optional, `--depth`)**: a monocular depth model (Depth Anything V2 small, ~0.7 s) sees the card as a near plateau even where its border has the background's colour. Its posterized silhouettes (Otsu and k-means levels) add candidates, and the depth step across each side (inside nearer than outside) counts as edge support. It is a veto, not a ranking: quads without a step on three sides lose up to 60 % of their score (an inner frame line has no depth step), while quads that step are left to the sharper colour evidence. The weakest side is ignored because a holding hand or stand can be as near as the card. Depth is used only when the map shows a plateau with a clear step at its boundary; a smooth slope (a table receding from the camera) has none, and its threshold slices would only add noise.
- **Two cards side by side** form a 126:88 rectangle, which turned by 90° has nearly the card ratio. If the winner is landscape and contains a fully outlined portrait card of half its area, that card wins (usually the one in front).
- **Several cards** (`cards.py`, plan 20): after the winner is fixed, the same ranked candidates are scanned for other cards, in score order (non-maximum suppression). A candidate counts when it shares less than 15 % of its area with every card found so far (either way: nested frames, the rectangle around a pair and duplicates drop out), has four observed sides (no completed side, so a card mostly hidden behind another is not counted), its weakest side at 0.75 or more, the card ratio within 4 %, at least half the winner's score and 0.5–2× its area; then it gets the same "same rectangle, larger" check as the winner. The overlap is clipped exactly (Sutherland–Hodgman), as `cv2.intersectConvexConvex` returns 0 for nested quads whose sides nearly coincide. The list never re-ranks, so the extracted card does not change; it costs a few ms. Two or more cards give the warning `multiple_cards`; another card can be chosen by rank or by a point (looser gates: the user says there is a card), or all extracted, each with the steps below on its own (`pipeline.detect` once, `finish` per card). Measured by `scripts/cards.py` on the tagged example photos: no extra card on the 38 single-card photos (none above 0.3 of the winner's score), 9 of 13 cards on the 4 multi-card photos.
- **Masked pass** (plan 21): the generators keep only the 32 strongest lines and the 4 largest contours per mask, and in a grid the found cards' edges and frames fill those slots, so a neighbour may never become a candidate. With two or more cards found (a grid is evidenced; `--masked-pass always` also after one), the found cards are masked (grown by 4 %): lines lying mostly inside them are dropped, the contour masks are zeroed there, and the generators run again on the same signals (no new signals, no completion). The new candidates are accepted with looser gates, as the neighbour of found cards: weakest side 0.5, 45 % of the winner's score, 0.75–1.33× its area, up to 12 % outside; repeated while a round adds a card (at most 3). They are appended after the existing candidates, so card 1 does not change. On the examples: 11 of 13 cards (foto01 2 → 3, foto11 3 → 4), still no extra card on the single photos, also when forced on all of them; 0.2–1.7 s more on the multi-card photos, nothing on the others. Each card records the round it was found in (`found_in`, 0 = strict pass) and the result the rounds run (`mask_rounds`: masked ranks, added ranks, candidates; in the JSON too); the debug image `cards.jpg` and the picker layer *cards* draw them.

## 2. Refine to sub-pixel edges (`refine.py`)

![Normal search along a side, peak rules and robust line](img/pipeline-refine.svg)

Each side is searched along its normal at full resolution, skipping the rounded-corner zones. Several peak hypotheses (strongest, outermost, nearest) are fitted with a robust (Tukey) line, and the best supported one is kept. The search reaches further outwards than inwards, because candidates tend to sit on inner lines. A ratio referee undoes outward moves that break 63:88 (sleeves, top-loaders, window sills). Its swaps are provisional: a wrong ratio can also come from sides that sit on the inner border line, which the border snap (section 3) moves out later. So the unswapped fit goes through the bend and border snap as well, and wins when its ratio is then fine (image10: the referee had kept the correct left side on the candidate to make up for top and right on the inner line, 20 px off at a corner). A rotation guard stops sides from turning onto unrelated lines.

## 3. Rectify (`warp.py`, `pipeline.py`)

![Homography, border as a ruler, bend profile](img/pipeline-rectify.svg)

- **Border as a ruler**: most cards have a border of about equal width on all sides. On the rectified card, the edge profile across each side shows the border's inner line one border width inside a correctly placed side. A side without it, but with an edge one border width outside, sat on the inner line (weak real edge: holo foil on skin, grey on grey) and is moved out. The outer edge must stop at the corners (sleeves, top-loaders, stands and tables run on) and the combination of moves must keep the 63:88 ratio.

- A homography maps the quad to 750 × 1048 (63:88).
- **Bending** (the model is explained with figures in [outline.md](outline.md#the-outline-of-tile-1b-a-model-not-points)): on the rectified card each side is measured again and its edge described by a smooth profile (cubic when the side is well supported along its whole length, else quadratic, because a cubic on a partly hidden side oscillates into an S-shape) relative to the card rectangle, extrapolated into the rounded-corner zone. This covers bulges and curled corners. The four profiles are blended across the card (Coons patch; the sides move along perpendicular normals, so corners stay consistent) and removed by a remap. The correction is iterated until the edges are straight and on the rectangle. `--stress` visualises the displacement field.
- **Content alignment**: the print of metal or proxy cards is often slightly rotated relative to the cut. Long horizontal lines inside the card (attack bars, weakness row) measure this skew separately in the top and bottom half. If they disagree and the top or bottom side is weakly supported (stand, finger), that side is re-tilted until its half of the print is as level as the other (a keystone error of the outline). If they agree, `--align auto` rotates the whole card.
- **Corner anchor** (`pipeline.anchor_to_corners`, `corners.corner_anchors`): a side's bend profile is one smooth curve, so it cannot follow a corner that curls on its own (image05, image08), and a side fitted to a top-loader's inner line runs past the card's corner (image01). A rounded corner that is clearly visible, with its arc and both edges joining it, fixes where the side has to end. On the rectified card, the corner template is searched over shifts of up to 3 % of the card width. When it fits clearly better at least 4 px away from the outline, the side's end is bent onto it: m·t³ is added to the side's profile, so the shift fades out before the other corner. This repeats up to three times. A move inwards also needs the strip it gives up to look like the background next to the card, because a rounded inner print frame (image23) gives the same arc. Reported as the info warning `corner_anchor`.

  ![Corner anchor: template at the real corner, the m·t³ correction, the colour test](img/pipeline-anchor.svg)
- **Output**: optional margin filled with the real surroundings, or transparency with rounded corners (radius 4.7 % of the width, measured on official scans).
- Already-cropped inputs (transparent corners, or a digital render with uniformly filled corner pockets) are passed through flat.
- **Given outlines** (`card-straightener extract --picks`, `pipeline.Given`): a picked or earlier outline (quad, bend, corner radius) replaces steps 1–3 up to the bend: no signals, candidates, refinement, border snap, alignment or corner anchor. Only the output, the corner check and the analysis run, so a hand-made outline is rendered exactly as given.

## 4. Check the corners (`corners.py`)

![Corner verdicts: ok, off, hidden, cut](img/pipeline-corners.svg)

Each corner is examined in the rectified canvas (only local context, no distractions from the rest of the photo): edge evidence along a rounded-corner template, searched over radius (custom cards are not always cut like official ones) and over small shifts, plus visibility. Verdicts: `ok`, `cut` (outside the photo), `hidden` (finger, stand), `off` (the outline fits clearly better a few px away: curled or chipped corner). When three corners agree on a radius, it is used for the rounded transparent output. A "pocket" score (does the area outside the arc look like background) is reported but not used, because dark backgrounds and black card borders make it unreliable. The verdicts do not move the outline; the corner anchor (section 3) does, with a sharper template and stricter gates.

## 5. Analyse (`analysis.py`, `layout.py`, `geometry.py`)

![What the analysis measures](img/pipeline-analyse.svg)

- Pose: 2D rotation and 3D tilt from the homography; measured ratio vs 63:88.
- Edges: cut-off at the image border, occluded sides, bent edges, extra content (stand, finger), missing background.
- Lighting: brightness, contrast, clipped highlights (glare), sharpness, uneven illumination.
- Layout: the PP-OCR text detector counts text lines; few lines means a painted / art-only card, and a missing title line means a non-standard layout.

## 6. Review

The debug grid's first tiles show the photo with the final quad, and a *fit check*: the exact output area (rounded corners and de-bending included) mapped back onto the photo, whitened to 70 % with the rest tinted red. Missing card border shows as an unwhitened strip, included background as whitened background. Tile 1c shows the outline's key points, and `outline_points.jpg` compares four point descriptions of the outline with the photo measured along it ([outline.md](outline.md)); where the measured edge leaves the outline by more than a few pixels, the detection is worth a look. `edge_grid.jpg` zooms into the de-bent card at the corners and at ¼, ½ and ¾ of each side, with a 5 px grid numbered by the distance from the output outline (+ = outward). Feedback such as "BR: bottom −12, right −2" then gives the error in output pixels, which a fix can be checked against. The picker's *Edges* tab draws the same tiles for the picked outline, one side at a time, and updates them while points move (plan 18). With `--depth` the grid also shows the depth map (see section 1 for how it is used).

With `--occlusion`, tile 1d marks what covers the card (fingers, stands) in magenta, and `<name>_occlusion.png` holds that mask for the card image (only when something is found). It is a check of the finished result and changes nothing in it. The detector looks for objects that cross the outline: both sides of the outline change at the same place, unlike glare (inside only) or a changing background (outside only). From there it grows the region into the card and into a narrow ring beyond the outline (GrabCut, plus depth with `--depth`). Clear stands, which hardly change the colours, are found from their edges instead: lines that cross the outline at a slant and continue on both sides; two close together enclose a hook or foot (the stand's lip between the hooks is not marked). With `--edge-model`, a small learned edge detector (TEED) confirms those edges first, which removes texture and lets such small shapes count; in practice clear stands are found only with it. Details, results and limits: [occlusion.md](occlusion.md).

## 7. Measure (`synth.py`, `scripts/benchmark.py`, `feedback.py`)

- Synthetic scenes place official card scans in 3D (realistic tilt, stands, fingers, shadows, glare, blur, bending, JPEG) with exact corners, and a mask of the card pixels a stand or finger covers (scored by `benchmark.py --occlusion`, which also scores the real photos against hand-painted occluder masks in `examples/`; see [occlusion.md](occlusion.md)).
- The ablation study (`scripts/ablation.py`, report in [ablation.md](ablation.md)) switches each step off in turn (`Options.skip`) and reports error, edge residual (remaining curvature of the output's sides) and time per step.
- The benchmark reports corner error (largest corner distance / card diagonal) on synthetic scenes and on annotated real photos, stores each run with a label, and lists per-image changes against the previous run.
- User verdicts (`card-straightener feedback add`) store a snapshot of the result. `card-straightener feedback check` re-runs rated images and shows whether they changed.
- Outline comparison (`picks.py`, `card-straightener extract --compare`): the detected outline against a reference (annotations, a picker download, another run's manifest), sampled densely along both outlines with bend and rounded corners: corner distances, the largest deviation and where, IoU, and a diff mask of the area only one of them covers. `--results` takes the detected side from an earlier manifest without running anything.
- Regression guard (`scripts/regression.py`, `data/regression.jsonl`): the final outline of each photo you have confirmed as good is stored as 84 points along the output crop's outline in photo coordinates. `check` re-runs them all and fails when any point moves more than 2 px or 0.15 % of the card diagonal, and names where (a corner or a side). A pipeline change must pass it before it lands.

## Known limits

- Overlapping cards: a low-contrast edge against the card behind (grey on grey) may be missed, so the result can sit on the inner border line (image24).
- Strongly curled or folded cards: each side is modelled by one smooth profile (at most cubic), blended across the card; a fold or a wave along a side is not.
- Very low contrast between card border and background (grey border on a grey table, black border on a dark background as in image26) relies on the line evidence alone; the inner frame can win. `--depth` fixes image26.
- The corner anchor needs a clearly visible corner. Where the side runs on a top-loader's inner line and the far corner gives no clear arc, only the anchored end moves (image01: the bottom right still sits about 5 px out).
- A side fitted to a blurred background object close to the card is not caught (image15, left side).
- Several cards: a card whose edges are weak against the background or that is not among the candidates is not listed (foto01's 4th card, foto08's 3rd); `--at` may still find it. Cards in top-loaders (foto01) are outlined by the top-loader, not the card inside. A photo full of cards can also give a wrong card 1 (foto01: the rectangle around two top-loaders), since detection is tuned for one card per photo.
