# Implementation approach

## Detection

The extraction CLI uses a deterministic OpenCV pipeline. It downscales large inputs to a bounded working size, then combines Canny edge contours, Otsu threshold contours, and adaptive threshold contours. Every contour is approximated to a convex four-point quadrilateral or replaced with a minimum-area rectangle.

Candidates are ranked by:

- area as a fraction of the working image,
- deviation from the `63:88` card ratio,
- edge filling,
- frame/boundary penalties.

The first run is intentionally conservative: partial off-frame cards are allowed when plausible, but candidate quads with two or more vertices clearly outside the image are rejected.

After selecting a quad, `expand_card_quad()` expands the convex candidate conservatively to recover missing border pixels. Very small enclosed candidates receive a stronger expansion because they often represent the card artwork rather than the full border. `--border-expand` overrides this automatically.

For a card partly hidden by a stand or holder, edge candidates may reflect the visible border rather than the full rectangle. The selector keeps the full card-like ratio, rejects frame-touching false contours, and expands the shorter edge toward the `63:88` portrait ratio. When ratio deviation is substantial, GrabCut foreground/background refinement can pull a distorted border back toward the card while excluding holder pixels.

## Perspective and curved sides

The normal path is a four-corner `cv2` homography. Card output dimensions default to `750x1048`; the source-to-output scale is inferred from the detected quad and standard card ratio.

For mildly bent cards, `--curved-remap` can split contour points into top/right/bottom/left boundary sets. Quadratic polynomial fits estimate normal-to-edge displacement and Coons interpolation blends the edge corrections. It is opt-in because contour noise can visibly damage otherwise planar cards. The default is a four-point homography and JSON reports `"curved": false`.

This is a local, low-cost approximation for concave/convex warping. Severe folds or crossed surfaces should be handled through an optional ML segmentation remap in a later pass.

## Transparency

Transparency describes the detected card silhouette, not the card's artwork interior. The outside margin and rounded corner mask are alpha-zero. A curved card is still mapped into the rectangular card output before the silhouette mask is applied.

## Ratio warnings

The warning is based on corrected card content size, excluding margin. A corrected width/height ratio is considered standard when relative deviation from `63/88` is within `--ratio-tolerance`, default 5%. Warnings go to stderr; JSON includes exact deviation for automation.

## OCR

OCR is isolated in `extract_title.py` to keep extraction lightweight. EasyOCR reads the upper 7.5%-20.5% title band. Model assets default to `.models/ocr/` and may be downloaded once. OCR text and confidence are written to JSON.

## Visual masking

An optional ONNX segmentation model can provide an additional card-mask detector. Relative model paths are resolved from the project root, so `.models/card-mask.onnx` and `.models/segmentation/` remain project-local. The extractor supports:

- `fallback`: use the mask when the OpenCV card confidence is low or the detected ratio is unusually distorted.
- `primary`: prefer the mask for every image.
- `threshold`: replace the probability threshold (default `0.5`).
- `mask-class`: select a channel for multi-class ONNX output.
- `mask-input-size`: set the square model input (dynamic model input shapes are also read).

If `fallback` mode is requested without an existing model, the CLI prints a warning and continues with the OpenCV detector. `primary` mode is strict and exits with an error because its result requires the model.

The default OpenCV-only path has no model download or ONNX dependency requirement. JSON records include `detector`, `mask_confidence`, and `mask_error` for fallback diagnostics.

A compatible ONNX visual-segmentation model should accept RGB float input in NCHW layout and return either a two-dimensional probability map or a C/H/W or H/W/C tensor. Channel `1` is used by default for multi-channel output. `scripts/download_model.py` stores downloaded bytes under project-relative `.models/` and optionally verifies SHA-256.

## Debug grids and measurements

`--debug-grid` writes a stitched comparison image plus `analysis.json` under `out/debug/<source>/`. Coordinates in every panel stay in the original source image space. Panels show the original/selected quad, multiple Canny thresholds, Hough segments, ranked four-point candidates, convex hulls, GrabCut, optional visual-mask probability, lighting measurements, quality warnings, and the final corrected card.

The quality module reports Laplacian blur variance, mean brightness, contrast, highlight/shadow clipping, card ratio, rotation/skew, edge curvature, border-cutoff score, side margins, and exterior-background support. Warnings describe missing border margin, cutoff, tilt, curvature, poor lighting, and low ratio confidence.

Depth is intentionally not a required panel. A future depth ONNX adapter can be added as an optional, clearly labeled tile without changing the default OpenCV pipeline.

## Synthetic and feedback workflows

`generate_test_images.py` uses official PNG references to produce rotated, perspective-distorted, brightness-varied, blurred, and holder-occluded scenes. It writes `ground-truth.jsonl` with exact destination corners and standard card ratio.

`evaluate.py --source ... --output ... --rating 1-5` appends human feedback to `out/evaluations/feedback.jsonl`. `evaluate.py --summary` reports average rating, rating distribution, categories, and detector usage.

## eBay discovery

eBay listing HTML is parsed with `BeautifulSoup` plus regular-expression fallbacks for CDN URLs. JSON-LD image fields and image/tag source attributes are accepted. `s-l...jpg` variants are canonicalized to `s-l1600.jpg` and asset IDs are deduplicated.

Direct downloads validate that the response content type is an image before streaming to disk.

## Official references

Entries in `examples/links.jsonl` with `"official": true` are treated as already-flat reference scans. In default extraction mode, the script copies those files unchanged and records `preserved: true`. `--margin` or `--transparent` intentionally opts into normal processing. JSONL comment lines beginning with `#` and blank lines are ignored.
