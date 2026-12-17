# Plan

Replaces the earlier Copilot plans (see git history). Source prompts: [01-prompt.md](01-prompt.md), [01-prompt-2.md](01-prompt-2.md).

## What went wrong before

- Quads came from contour approximation plus ad-hoc "border expansion". Rounded corners, card stands and inner artwork frames all pull such contours away from the real card edge.
- There was no shared notion of "evidence along an edge". Every heuristic rescored candidates differently, and nothing verified the final lines against image gradients.
- Debug panels showed signals but not why one candidate won.
- Synthetic data was generated, but nothing scored the detector on it, so changes could not be compared.

## Core idea

A card is a rectangle with four long, straight, high-contrast edges. Detect *lines* rather than contour vertices, intersect them to get corners (this makes rounded corners irrelevant), and verify every hypothesis with the same edge-support measure. Each stage keeps all of its intermediate data in original image coordinates so the debug grid can draw it.

## Pipeline (`src/card_straightener/`)

1. **Load** (`imageio.py`): EXIF orientation, alpha, a downscaled working copy (long side 1024 px) and its scale factor.
2. **Signals** (`signals.py`):
   - colour-aware gradient (Lab, max over channels) and auto-threshold Canny (B/W edge map),
   - LSD line segments merged into *major lines* (collinear clustering, support length),
   - background model from the image border ring (k-means in Lab) → foreground probability, refined by GrabCut,
   - contours and convex hulls of the edge and foreground masks,
   - optional depth map (Depth Anything V2 small, ONNX, `.models/`): silhouette candidates and depth-step edge support with `--depth`.
3. **Candidates** (`candidates.py`): quads from contour/hull approximation, from pairs of near-parallel major lines, and from contour quads snapped to nearby major lines. Sides hidden by a stand or finger are completed from the 63:88 ratio (vanishing-point geometry). Nested rectangles (inner border, art box) are resolved by promoting "the same rectangle, larger" (parallel sides, same ratio, all sides observed).
4. **Scoring** (`candidates.py`): one transparent score per candidate with named terms: per-side edge support (gradient magnitude *and* direction), perspective-corrected aspect ratio vs 63:88, foreground inside versus outside, outer-ring background similarity (penalises inner artwork frames), area, corner angles, out-of-frame penalty. All terms are stored for the debug grid.
5. **Refinement** (`refine.py`): per side, search along the normal for the strongest directional gradient and skip the rounded-corner zones. Robust line fit, then intersection gives sub-pixel corners. Per-side residuals give curvature (bend) and the missing-support fraction (occlusion). The search reaches further outwards than inwards; the card ratio referees it, so sleeve, top-loader or sill edges are rejected.
6. **Rectify** (`warp.py`): homography to a 63:88 canvas (default 750×1048). The margin shows the photo's real surroundings, or alpha 0 with `--transparent`, which also cuts the rounded corners (radius 4.7 % of width, measured on the official PNGs). Optional residual de-bending: Coons-patch remap of the measured edge curves *after* the homography, so foreshortening stays correct; iterated, and bent sides are moved onto the straightened edge. Optional content alignment levels the printed layout when it is skewed relative to the cut.
7. **Analysis** (`analysis.py`): ratio warning (focal-length-aware aspect estimate), 2D rotation and 3D tilt (homography decomposition), curvature/bend, cutoff at the image border, occlusion/extra objects per side, background presence, lighting (brightness, contrast, glare/clipping, sharpness, uneven illumination). Results are named warnings plus numbers. Layout classification (`layout.py`, PP-OCR text detector) flags painted / art-only custom cards and non-standard layouts.
8. **Debug** (`debug.py`): one row of tiles per image, all drawn on the original image: input+result, edges, lines+extensions+corners, foreground/background, contours+hulls, top candidates with scores, refinement samples, depth, rectified card with border analysis, final output on a checkerboard, metrics text. Batch runs also stack all rows into one overview. Each image also gets an `analysis.json`.

## Scripts (`scripts/`, PEP 723 inline deps, `uv run`)

| Script | Purpose |
| --- | --- |
| `extract_card.py` | extraction CLI: margin, transparency, ratio warning, debug grid, JSON |
| `extract_title.py` | title/HP/number OCR from rectified cards (RapidOCR ONNX, models in `.models/ocr`) |
| `find_images.py` | eBay listing / JSONL / saved HTML → image URLs (+ download) |
| `download_models.py` | fetch optional models into `.models/` |
| `make_synthetic.py` | official cards → random backgrounds, perspective, stands, glare, blur, bends + ground truth |
| `benchmark.py` | corner error on synthetic + annotated real photos; stores runs and diffs them against the previous one |
| `feedback.py` | record human verdicts with a snapshot of the result; re-check them after code changes |
| `run_tests.py` | pytest runner with inline deps |

## Evaluation data (tracked in git, `data/`)

- `data/annotations.jsonl`: hand-checked corners for the real example photos (regression ground truth).
- `data/feedback.jsonl`: user verdicts with quad, metrics and git commit.
- `data/benchmarks/*.json`: benchmark history to compare before and after changes.

## Out of scope / later

- A learned card segmenter. The pipeline accepts extra candidate sources, so one can be added without touching scoring.
- Multiple cards per photo: only one card is extracted (two side by side: the best outlined one, with a warning).
- Using the corner evaluator to move the outline (e.g. outer black border on a dark background, image26).
- Folded or creased cards: de-bending models one smooth (cubic) profile per side.
