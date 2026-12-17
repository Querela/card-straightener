# Plan: print bleed for card images (CLI + offline web page)

Status: implemented. Results, methods and sources: [bleed.md](../bleed.md). The section [Outcome](#outcome-deviations-from-the-plan) at the end lists where the implementation differs from this plan.

## Context

[02-ideas.md](02-ideas.md) "Bleed border for printers": print services want a bleed area beyond the cut line, because cutting is never exact. The bleed must be generated from the card itself; the existing `--margin` (extract_card.py and the picker) shows the photo's surroundings, which is not what a printer wants. Inputs are flat card images: official scans in `examples/*.png` (245×342 RGBA, transparent rounded corners) and `extract_card.py` output (opaque or transparent, rounded corners).

Decisions: a Python CLI plus a **separate** web page `web/bleed.html` (the picker stays unchanged), **pure JS, offline** (works from `file://`, like the picker). The first version has all strategies: edge replicate, mirror, sampled border colour, smear + blur, content-aware inpaint.

## Core model (same in Python and JS)

1. **Known mask**: pixels that carry card content. From alpha (`alpha == 255`) when present; for opaque inputs the standard rounded card shape (`CORNER_RADIUS_RATIO`); `--corners alpha|round|none|auto`. Then shrink by **inset** px (drop a white scan edge or dark cut line; this is "how much image context from the border is used").
2. **Canvas**: card + bleed per side; every unknown pixel (bleed *and* the rounded/transparent corners, which a printer needs squared) is filled by the strategy. Known pixels are never changed.
3. **Strategies**
   - `replicate`: nearest known pixel. Handles rounded corners naturally.
   - `mirror`: square the corners with replicate, then reflect about the card edges (`BORDER_REFLECT`); bleed deeper than the card band falls back to replicate.
   - `color`: median colour of a **band** (default ~2 % of width) inside the known edge; modes `uniform` (one colour), `sides` (per side), `along` (median per position along the edge, smoothed, so a gradient border continues).
   - `smear`: replicate, then blur with a radius growing with distance from the card, so print details in the border don't streak.
   - `inpaint`: Python `cv2.inpaint` (Telea, radius configurable); JS a port of Telea's fast-marching method (binary heap + weighted gradient average), slower but fine at card sizes.
4. **Amount and units**: `3mm`, `0.125in`, `9pt`, `36px`, `5%`; 1–4 values CSS-style (top right bottom left). Physical units need dpi: from `--dpi`, else from the file's dpi tag, else derived from the card width assuming 63 mm (a card's size is known, so mm/pt work without a dpi). `%` is relative to card width. Presets: `3mm` (common), `1/8in` (MakePlayingCards-style). Output PNG records the dpi.
5. Optional **guides** overlay (separate output / toggle): cut line, and safe area inset by the same amount.

## Steps

1. **Research** (short): print-bleed conventions (3 mm / 1/8 in, MPC 300 dpi templates), how proxxied.com and MTG proxy tools (e.g. MPC Autofill, bleed generators) fill bleed. Write `docs/bleed.md`: strategies with pros/cons and which suits which card type (uniform-border vs full-art), the chosen defaults, and the units/dpi rule.
2. **Python** `src/card_straightener/bleed.py`: `parse_lengths(spec, dpi, card_width) -> (t, r, b, l)`, `known_mask(...)`, one function per strategy, `add_bleed(...)`, guides. Reuse `CARD_W_MM`, `CORNER_RADIUS_RATIO` (`__init__.py`), `imageio.load_image`/`iter_images`.
3. `imageio.save_image`: add optional `dpi` (write via Pillow so PNG pHYs / JPEG density are set).
4. **CLI** `scripts/bleed.py` (PEP 723, same style as `extract_card.py`): inputs files/dirs, `-o out/bleed`, `--bleed`, `--method`, `--color-mode`, `--inset`, `--band`, `--dpi`, `--width`, `--corners`, `--guides`, `--grid` (one row per input, one column per method, with cut-line overlay), `--help` with examples.
5. **JS** `web/bleed.js`: same algorithms as pure functions on `{data, width, height}` RGBA, exported via the `CS` namespace + `module.exports` like `geometry.js` (node-testable). Reuse `CS.warp.withDpi` and `downloadBlob`.
6. **Page** `web/bleed.html` + `web/bleed-app.js`, using `style.css` custom properties: open/drop/paste an image; controls: amount + unit (linked sides, unlink for per side), presets, method, colour mode, inset, band, resolution; live preview with cut line and safe-area guides (toggle) and zoom; "Compare" view with all methods side by side; download PNG (with dpi). Written-out labels, grouped controls instead of abbreviations. Not linked from the picker; the README links the page.
7. **Tests**
   - `tests/test_bleed.py`: unit parsing (all units, 1–4 values, dpi fallback), output size, known pixels unchanged, no transparent/unfilled pixels (corners squared), colour mode on a synthetic bordered card, mirror symmetry, inset honoured.
   - `web/tests/bleed.test.js`: same cases; **parity** with a fixture `web/tests/bleed-fixtures.json` (small synthetic RGBA card + expected outputs per method produced by Python; exact for replicate/mirror/color, tolerance for smear/inpaint). A pytest regenerates/validates the fixture so drift shows up on both sides.
8. **Docs**: README (scripts table, a "Print bleed" section for CLI and page), mark the idea as done in `docs/ideas.md` with a link to `docs/bleed.md`.

## Critical files

New: `src/card_straightener/bleed.py`, `scripts/bleed.py`, `web/bleed.html`, `web/bleed.js`, `web/bleed-app.js`, `tests/test_bleed.py`, `web/tests/bleed.test.js`, `web/tests/bleed-fixtures.json`, `tests/e2e_bleed.py`, `docs/bleed.md`. Changed: `src/card_straightener/imageio.py` (dpi), `README.md`, `docs/ideas.md`, `web/style.css` (blocks for the bleed page).

## Verification

- `uv run scripts/run_tests.py` and `node --test web/tests/`.
- `uv run scripts/bleed.py examples/*.png out/cards --grid -o out/bleed` and look at the grid: corners squared, no seams at the cut line, sizes and dpi as expected.
- `uv run tests/e2e_bleed.py`: opens `web/bleed.html` from disk in headless Chromium, opens a scan, switches resolution, units, presets, per-side values and methods, uses the compare view, downloads (size and dpi), and compares the page's pixels with the Python output for the same settings.

## Outcome: deviations from the plan

- **Research**: 1/8 in is the de-facto proxy standard (MPC: 822 × 1122 px at 300 dpi), and 3 mm is common in Europe. The proxy tools don't document their fill method, with one exception: mpc-scryfall-upscayl squares the corners first, then uses colour bleed for uniform borders and mirror otherwise. This became a new method, **`auto`** (the default), which is not in the original plan. Default bleed: 1/8 in.
- **`auto` test**: first version: "90 % of the band within 24 levels of the band's median". It rejected EX-era yellow borders, which change slowly along the edge. Final version: the same test against the along-the-edge colour profile at each pixel's position.
- **dpi**: the file's dpi tag is **not** used. Scans often carry a meaningless 72 or 96 dpi, and a card's physical width (63 mm) is known. Physical units use `--dpi`, else the resolution at which the image is 63 mm wide. `--dpi` also resamples the card to 63 mm at that resolution, which makes it the same setting as *Resolution* on the page.
- **replicate**: clamped edge extension (`BORDER_REPLICATE`) after squaring the corners, not "nearest known pixel". It is deterministic and identical in Python and JS, whereas the nearest-pixel tie-breaking would differ between the two.
- **Corner squaring and smear**: both use one "peel" fill. Unknown pixels are filled layer by layer, each with the mean of the known pixels in its (2r+1)² neighbourhood. This continues straight edges and softens details with distance. It replaces "replicate + distance-dependent blur", whose Gaussian blur would not match exactly between OpenCV and the browser. Radius 1 squares the corners; `--smear-radius` (default 2) sets the smear's softness.
- **Rounded known mask**: a pixel counts when its whole square lies inside the rounded outline. This is computed analytically and the same in both languages, instead of reusing `warp.rounded_alpha` and `roundedCoverage`, which anti-alias differently. Alpha threshold: ≥ 250, so anti-aliased edge pixels (alpha 240 on official scans) are regenerated.
- **Parity**: `replicate`, `mirror`, `color` and `smear` are pixel-identical, including on a real scan in the browser. That needed floor(x + 0.5) rounding, lower medians and the same cumulative sums. The JS Telea port differs from OpenCV by about 0.4 levels on average. JS inpaint takes about 1 s at 300 dpi, after computing the weights once for all three channels.
- **Page**: the method select shows short names (Automatic, Mirror, …), with a description line below that changes with the choice. The long option texts were cut off in the panel. Units are shown next to each value, and a legend explains the guides (solid magenta: cut line, rounded like a card; dashed cyan: safe area). The CLI's `--guides` draws a square cut line.
- **Known limitation**: on cards straightened from photos whose corners are rounder than the standard outline, mirror reflects leftover background into small star shapes at the bleed corners. *Ignore edge* (`--inset`) of a few px removes them. Listed in [todo.md](todo.md#03--print-bleed-03-bleedmd).
