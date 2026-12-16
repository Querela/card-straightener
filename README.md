# Card Straightener

Extract a Pokémon card from a photo and turn it into a flat, scan-like image: perspective, tilt, rotation and slight bending are corrected. Everything runs on-device (OpenCV; optional small ONNX models stored in `.models/`). Scripts carry their dependencies inline (PEP 723), so `uv run` is all you need.

How it works: [docs/approach.md](docs/approach.md). Plan and scope: [docs/plan.md](docs/plan.md).

## Quick start

```bash
# extract every image in a folder (official reference scans listed in links.jsonl are skipped)
uv run scripts/extract_card.py examples --links examples/links.jsonl --skip-official -o out/cards

# one image, 20 px margin, transparent background and rounded corners (PNG)
uv run scripts/extract_card.py examples/image03.avif --margin 20 --transparent

# with the debug grid (one row of intermediate steps per image, plus out/debug/overview.jpg)
uv run scripts/extract_card.py examples --skip-official --links examples/links.jsonl --debug
```

Optional models (checksums are verified):

```bash
uv run scripts/download_models.py ocr     # title OCR + layout classification (~16 MB)
uv run scripts/download_models.py depth   # depth map in the debug grid (~27 MB)
```

## Scripts

| Script | Purpose |
| --- | --- |
| `scripts/extract_card.py` | Detect, rectify and export cards; warnings, `manifest.jsonl`, debug grids. |
| `scripts/extract_title.py` | OCR of title, HP, collector number and illustrator from extracted cards. |
| `scripts/find_images.py` | Find (and download) listing images from eBay pages, other pages or saved HTML. |
| `scripts/feedback.py` | Record your verdict on a result (`add`, `list`) and re-check rated images after code changes (`check`). |
| `scripts/make_synthetic.py` | Render synthetic photos from official scans with ground-truth corners. |
| `scripts/benchmark.py` | Corner accuracy on synthetic scenes and annotated photos, compared with the previous run. |
| `scripts/download_models.py` | Download the optional ONNX models into `.models/`. |
| `scripts/run_tests.py` | Run the test suite. |

Every script has `--help` with examples.

## Main options of `extract_card.py`

- `--width 750` output card width; the height follows 63:88 (750 × 1048).
- `--margin N` add N px around the card, filled with the photo's surroundings (or transparent with `--transparent`).
- `--transparent` PNG with alpha outside the card's rounded corners.
- `--dewarp auto|on|off` correct bent card edges (auto: only noticeable, well-supported bends).
- `--align auto|edges|content` level the card outline (`edges`) or the printed layout (`content`, for cards whose print is not square to the cut, common on metal or proxy cards); `auto` levels the layout only when it is clearly and consistently skewed.
- `--rotate 0|90|180|270` rotate the result (e.g. landscape cards).
- `--flat auto|yes|no` treat the input as an already-cropped scan (auto: card ratio and transparent or uniformly filled corners).
- `--ratio-tolerance 0.04` warn when the measured ratio deviates more than this from 63:88.
- `--debug`, `--debug-dir`, `--depth`, `--json`. The debug grid starts with a *fit check*: the photo with the extracted card area whitened (70 %) and the rest tinted red, so missed card border or included background stands out.
- `--stress` add a bend-stress heat map to the debug grid (how far each part of the card is displaced by bending; implies `--debug`).

## Warnings

Each result carries warnings (printed, and stored in `manifest.jsonl` and `analysis.json`), for example `ratio` (non-standard card ratio), `cutoff` (lists the corners/edges outside the photo), `multiple_cards`, `border_snap` (a side was moved from the inner border line onto the card edge), `corner_hidden` / `corner_off` (corner evaluator), `occluded_edge` (stand, finger), `curved_edge`, `heavy_tilt`, `glare`, `uneven_light`, `blurry`, `content_skew`, `extra_content`, and the layout classes `art_only` (painted / art-only custom card) and `nonstandard_layout`. The full list is documented in `src/card_straightener/analysis.py`.

## Tracking quality over time

- `data/annotations.jsonl`: checked reference corners for real photos.
- `data/feedback.jsonl`: your verdicts (`good`/`ok`/`bad` with notes), with a snapshot of the result and the git commit.
- `data/benchmarks/*.json`: one file per benchmark run with a label; each run is compared image by image with the previous one.

Typical loop after a code change:

```bash
uv run scripts/run_tests.py
uv run scripts/make_synthetic.py --links examples/links.jsonl -n 4 -o out/synthetic   # once
uv run scripts/benchmark.py --synthetic out/synthetic --label "what changed"
uv run scripts/feedback.py check
```

## Layout

```
src/card_straightener/   library (imageio, signals, candidates, refine, geometry, warp, pipeline,
                         analysis, layout, ocr, depth, debug, synth, sources, feedback, models)
scripts/                 command-line tools (uv inline metadata)
tests/                   pytest suite (synthetic scenes, no network)
data/                    annotations, feedback, benchmark history (tracked)
examples/                example photos (not committed) and links.jsonl
.models/                 optional ONNX models (not committed)
```
