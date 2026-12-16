## Implementation plan

Status: implemented and validated.

## Goal

Build local, on-device Python CLIs that:

- Detect and perspective-correct Pokemon cards in input images.
- Support configurable pixel margins.
- Optionally remove outside background and rounded-card corners to transparency.
- Warn when the corrected width/height ratio differs from the standard card format.
- Optionally OCR the title area into metadata.
- Find and download eBay product images from listing URLs or the existing JSONL format.
- Keep runtime model assets under project-relative `.models/`.
- Use PEP 723 inline dependency metadata with `uv run --script`.

## Structure

- `scripts/extract_card.py`: extraction CLI.
- `scripts/extract_title.py`: optional title/OCR CLI.
- `scripts/find_images.py`: URL and JSONL image discovery CLI.
- `scripts/download_model.py`: verified project-local model downloader.
- `src/card_straightener/geometry.py`: contour, corner, and resizing helpers.
- `src/card_straightener/extract.py`: detection, warping, margins, alpha masks, and ratio checks.
- `src/card_straightener/ocr.py`: title-region OCR integration.
- `src/card_straightener/sources.py`: eBay URL discovery and downloading.
- `tests/`: geometry, extraction, OCR-interface, and source tests.
- `docs/approach.md`: implementation rationale.
- `README.md`: concise usage.

## Card extraction

1. Read image pixels with Pillow/EXIF orientation handling.
2. Resize for bounded processing and run Canny, Otsu, and adaptive-threshold contour candidates.
3. Rank convex quadrilaterals by area, standard-card aspect ratio, frame constraints, and center position.
4. Reject implausible off-frame rectangles and choose the strongest candidate.
5. Order corners, apply perspective correction, and output at a configurable standard-width size.
6. Fit mild edge curvature with sampled boundary curves and Coons-style remapping when evidence is sufficient.
7. Add margins after the card rectangle is mapped.
8. Optionally build a rounded alpha mask and warn for standard-ratio deviations.

The baseline is deterministic and model-free. ML/LLM detection can later replace or supplement candidate generation behind the same `detect_card_quad` interface.

## Bent card handling

- Card contours are refined into corner candidates and sampled edge curves.
- Mild edge deviation is remapped from source to output using Coons-style edge displacement interpolation.
- Weak or noisy curved-edge evidence falls back to a normal four-point homography.
- JSON output reports `curved` and candidate confidence so callers can distinguish remap and fallback modes.

## Transparency

With `--transparent`, output is BGRA:

- Pixels outside the rounded card rectangle have zero alpha.
- Pixels inside use the card image.
- Rounded corners use configurable radius, defaulting to 3.5% of content width.
- `--margin` remains outside the alpha card shape.

## OCR

`extract_title.py` opens corrected images, crops the upper title band, and uses EasyOCR. Models default to project-relative `.models/ocr/`. Output is JSON in both stdout and per-card metadata files.

## eBay discovery

`find_images.py` accepts a listing URL or JSONL with `name`, `url`, or `page` fields. It parses HTML/meta/JSON-LD images, canonicalizes eBay CDN URLs to `s-l1600`, deduplicates assets, optionally downloads them, and writes `manifest.jsonl`.

## Visual masking

The extraction CLI may use an optional ONNX segmentation model through `--mask-model`. Relative paths resolve under the project root, normally as `.models/*.onnx`. `fallback` mode activates it for weak or distorted OpenCV detections; `primary` mode prefers it for every image. The model remains optional and no model is downloaded automatically.

## Debug analysis and evaluation

`--debug-grid` writes one stitched comparison grid per non-official source, plus original/corrected images and `analysis.json`. Candidate, edge, Hough, hull, GrabCut, visual-mask, lighting, quality, and depth-status panels use original source coordinates.

Quality measurements include blur, brightness, contrast, clipping, border margins, card ratio, rotation/skew, curvature, cutoff, and exterior background support. Synthetic tests transform official references onto random backgrounds with known corners and lighting/occlusion variants.

Human results are appended to project-local `out/evaluations/feedback.jsonl` by `scripts/evaluate.py`; summaries aggregate rating, category, and detector values for later comparison.
