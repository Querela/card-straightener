# Card Straightener

Local tools for detecting, perspective-correcting, and extracting Pokemon cards from photographs.

## Run

`uv` reads dependencies directly from each script:

```bash
# Extract one image or every image in a directory
uv run --script scripts/extract_card.py examples -o out/cards

# Add a 20 px margin and PNG transparency
uv run --script scripts/extract_card.py examples/s-l1600.jpg \
  --margin 20 --transparent -o out/cards

# Optional title OCR (downloads EasyOCR models once into .models/ocr/)
uv run --script scripts/extract_title.py out/cards --json

# Find eBay images from a listing or the existing JSONL file
uv run --script scripts/find_images.py "https://www.ebay.de/itm/205390944395" --download
uv run --script scripts/find_images.py examples/links.jsonl --download -o out/images
```

## Outputs

- `extract_card.py` writes PNG for `--transparent`, JPEG otherwise, plus `manifest.jsonl`.
- Default card content size is `750x1048` pixels, matching a `63:88` ratio.
- `--margin` adds pixels around the card before output.
- Ratio warnings are printed for content ratios outside `--ratio-tolerance` (default 5%).
- `--json` prints one JSON record per successful input.
- `--debug` writes a green detected-quadrilateral overlay beside each card.
- `--debug-grid` writes edge, Hough, candidate, hull, mask, lighting, quality, and final-card panels.
- `--debug-dir` changes the default `out/debug/` grid directory.
- `--curved-remap` enables optional edge-curve correction for visibly bent cards; default output uses a stable four-point homography.
- `--border-expand` overrides automatic full-card border expansion; useful for difficult scenes.
- `--mask-model .models/card-mask.onnx` enables optional ONNX visual segmentation.
- `--mask-mode fallback` uses the mask only for weak or ratio-distorted OpenCV detections; `primary` prefers the mask.
- In `fallback` mode, a missing or unreadable model warns and continues with OpenCV. In `primary` mode, loading it is required.
- `--mask-threshold`, `--mask-class`, and `--mask-input-size` tune compatible segmentation ONNX models.
- Holder occlusions are tolerated with convex border extrapolation and optional foreground/background refinement.
- JSONL entries with `official: true` are detected from `examples/links.jsonl`; default extraction copies those already-flat PNGs unchanged.

## Models

No model is required for card extraction. Optional EasyOCR assets are stored under `.models/ocr/`; no model path outside the project is used.

No card-specific visual segmentation model is bundled. Download a compatible ONNX model to `.models/card-mask.onnx`:

```bash
# Direct URL
uv run --script scripts/download_model.py \
  "https://example.org/card-mask.onnx" \
  -o .models/card-mask.onnx

# Hugging Face repository
uv run --script scripts/download_model.py \
  --repo owner/repository \
  --hf-file path/card-mask.onnx \
  --revision main \
  -o .models/card-mask.onnx
```

The ONNX model must accept RGB float input in NCHW layout and expose a per-pixel card probability mask. Then run:

```bash
uv run --script scripts/extract_card.py examples/s-l1600-6.jpg \
  --mask-model .models/card-mask.onnx --mask-mode fallback -o out/cards
```

## Debug grids and synthetic tests

```bash
# One row of intermediate analysis for a non-official input
uv run --script scripts/extract_card.py examples/s-l1600-6.jpg \
  --debug-grid --debug-dir out/debug -o out/cards

# Generate official-card perspective/lighting/holder variants
uv run --script scripts/generate_test_images.py \
  --count-per-card 5 --seed 20261216 -o out/test-images

# Store a human evaluation
uv run --script scripts/evaluate.py \
  --source examples/s-l1600-6.jpg \
  --output out/cards/s-l1600-6-card.jpg \
  --rating 4 --category border --notes "Top border held correctly"

# Summarize evaluations
uv run --script scripts/evaluate.py --summary
```

See [approach](docs/approach.md) and [implementation plan](docs/plan.md) for design details.
