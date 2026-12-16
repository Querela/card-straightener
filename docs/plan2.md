## Goal

Add a diagnostic extraction and evaluation pipeline that makes card detection failures visible, combines several independent geometric signals, measures output quality, and persists user feedback for later comparisons.

## Scope

- Apply the analysis primarily to inputs without `"official": true`.
- Keep official cards unchanged and use official PNG files as clean reference assets.
- Preserve the existing OpenCV-only default, with ONNX masking as an optional fallback.
- Store no model or generated analysis/output file outside project-relative paths.
- Keep `docs/plan.md` and `docs/approach.md` synchronized with implementation status and design.

## Diagnostic artifacts

Add `--debug-grid` to card extraction. For each non-official input, write one stitched PNG and a structured JSON record under `out/debug/<source>/`:

1. Original image with selected quad, expanded border, and occlusion refinement.
2. B/W Canny edge maps at multiple thresholds.
3. Hough major-line segments overlaid on the original image.
4. Convex hull and four-point contour candidates ranked and labeled.
5. GrabCut/holder segmentation or OpenCV foreground mask.
6. Optional ONNX card probability mask and convex mask hull.
7. Optional monocular depth pseudo-map and depth-based border support.
8. Lighting analysis overlay with blur, brightness, contrast, clipping, and exposure values.
9. Final corrected card plus a quality/checklist panel.

Keep every coordinate in original image space. Store measurements in `analysis.json`: source dimensions, edge thresholds, candidate quads/scores, selected detector, border expansion, curvature estimates, background margins, lighting metrics, and warnings.

The stitched grid will be one row per input image when practical, with fixed tile size and readable titles. A full-resolution original/corrected pair remains available separately.

## Combined candidate approach

Unify candidates as source-space records and score them with:

- standard 63:88 card ratio,
- area and fill ratio,
- edge strength around each side,
- convex-hull containment,
- border continuity and background margin,
- frame/off-frame confidence,
- mask overlap or GrabCut agreement,
- side straightness and curvature,
- 2D skew and estimated 3D perspective/tilt,
- holder or extra-object overlap.

Preserve OpenCV extraction as the baseline. Add a separate rank/fusion stage rather than burying heuristic changes inside the first contour pass. Emit the selected candidate, candidate IDs, per-signal contributions, and reject reasons.

## Completeness and extra-content heuristics

For each selected quad, measure:

- whether sides intersect or leave the image boundary,
- card border margin distribution around all four sides,
- background coverage in an exterior sampling ring,
- foreground support inside and outside the estimated border,
- holder/stand overlap and occluded edge length,
- asymmetry and side straightness,
- rough 2D/3D tilt and curved-edge indicators.

Warnings distinguish `border_cutoff`, `missing_background_margin`, `possible_extra_object`, `curved_edge`, `heavy_tilt`, `poor_lighting`, and `low_confidence`.

## Quality and layout measurements

Add a testable measurement module:

- Laplacian variance for blur,
- brightness and contrast,
- clipped highlight/shadow percentages,
- per-side border margin,
- quadrilateral ratio and skew,
- side curvature/line residual,
- final border continuity,
- image edge cutoff score,
- holder/stand overlap from mask disagreement.

Depth is optional. It will become an ONNX adapter only and will not be downloaded or enabled automatically.

## Synthetic test generator

Add `scripts/generate_test_images.py` and focused tests that:

- use official PNGs as clean card faces,
- place, rotate, scale, and perspective-distort cards on random backgrounds,
- add stand/holder occlusions to representative variants,
- vary brightness, blur, and edge contrast,
- write source metadata plus ground-truth corners and output ratio,
- optionally produce a debug-grid batch for human comparison.

Generated assets remain under `out/test-images/`; they are not committed.

## Feedback persistence

Add `scripts/evaluate.py` or extend extraction with `--feedback` to record human ratings for source/output pairs:

- JSONL at `out/evaluations/feedback.jsonl`,
- fields for source, output, timestamp, detector, rating, category, notes, analysis hash, and extracted quad,
- comment and empty-line tolerance when reading feedback.

Include feedback summaries in batch reports and support filtering by source name, category, or detector.

## Implementation order

1. Add shared analysis records and original-coordinate debug primitives.
2. Expose edge, Hough, contour, hull, GrabCut, and mask debug panels.
3. Add stitched grid and `analysis.json`.
4. Add completeness, lighting, tilt, curvature, and extra-object measurements.
5. Fuse candidate signals behind `detect_card_quad()`.
6. Add official-card synthetic transforms and corner ground truth.
7. Add local JSONL feedback evaluation.
8. Document usage and validate supplied non-official cards plus synthetic batches.

## Validation

- Unit tests for debug dimensions, coordinate overlays, candidate fusion, measurements, and feedback JSONL parsing.
- Regression tests for reported non-official examples and holder-occluded cards.
- Synthetic tests assert corner and ratio accuracy within configurable tolerances.
- Test missing models, official-image preservation, and debug-grid generation in offline mode.
