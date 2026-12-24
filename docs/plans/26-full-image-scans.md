# 26 — Full-image scans: light borders in the flat check, "Image edges" in the picker

**Status:** done.

**Progress:** [x] 0 branch + plan · [x] 1 flat check · [x] 2 picker button · [x] 3 docs + outcome

## Context

`examples/m-p-168_gastly.webp` (600 × 838, no alpha) is an official scan that fills the whole image. The pipeline treats it as a photo and takes the inner print edge as the outline (quad 23,23 – 576,814), so the silver border is cut off.

Cause: `looks_flat` → `filled_corners` ([pipeline.py](../../src/card_straightener/pipeline.py)) recognises an opaque scan by its uniformly filled corner pockets, which must differ from the border at all four edge midpoints by more than 20 (Lab). White fill against the light silver border gives 19.9 / 20.8 / 24.7 / 19.9, so it fails by 0.1. All other conditions hold clearly (corner std 0.4, limit 6; corner difference 0.2, limit 10; ratio exact).

Only lowering the 20 would weaken the protection against photos in card ratio. The scan has better evidence: the fill ends where a rounded card corner starts.

Decisions by the user: button in the edges panel only; all four edges at once; the picker backend keeps ignoring the `official` flag (only the check is fixed); work in the main working directory.

## Phase 0 — branch and plan

- Branch `plan/26-full-image-scans` from main. Store this plan as `docs/plans/26-full-image-scans.md`, the request as `26-prompt.md`, and a README row "in progress"; commit.
- The uncommitted user changes in `docs/plans/todo.md` and `examples/links.jsonl` stay out of all commits (stage only own hunks).

## Phase 1 — flat check (`src/card_straightener/pipeline.py`)

- `filled_corners`: keep today's rule (all midpoints differ by > 20) unchanged, so everything accepted now stays accepted.
- Add a second way in for light borders: midpoints differ by > 8 **and** the corner pockets have the shape of a rounded card corner:
  - stricter fill: corner std < 2 and corner difference < 3;
  - on the 45° diagonal from each image corner, the fill ends (Lab distance > 6) at the place expected for the card radius: r·(1 − 1/√2) ≈ 0.0138 · width with `CORNER_RADIUS_RATIO`, accepted from 0.008 to 0.022, in all four corners.
- Measured: gastly 0.013–0.015, image18 (a real opaque scan) 0.011–0.012. No photo in `examples/` that is within the 2 % ratio tolerance has uniform corners, and the ones near it have the diagonal ending at about 0.
- A small helper, e.g. `rounded_pockets(lab, fill)`, holds the shape test. The browser detection runs the same Python code, so it gets the fix too.
- Known limit: a white border on white fill cannot be recognised this way. Phase 2 or `--flat yes` covers it.
- Tests in `tests/python/test_card_straightener.py`, synthetic (the examples are not needed): a silver-bordered card with rounded corners on white, saved opaque, is flat with the full-image quad; the same border colours with square, differently sized or unequal pockets are not flat; a white image with a card inset is not flat.
- Visualization: no new tile or layer. Flat inputs already say "flat scan (image border)" in the debug images.

## Phase 2 — "Image edges" button in the picker

- `src/web/index.html`: a button *Image edges* before *Clear* in the edges panel, `data-action="image-edges"`, title "Put all four edges on the image border, 2 points each (for a scan that fills the image; replaces points, pins and guides)". Style in `src/web/style.css` like the Clear button.
- `src/web/picker/picker.js`: a new reducer action `imageEdges`. It uses `sidePoints` ([geometry.js](../../src/web/lib/geometry.js)) on the image rectangle and places normal points (not marked `detected`). Pins, bend guides, arc guides and the adopted outline are removed, because after a wrong detection they would bend or round the result. Add it to the list of undoable actions and to `describe` ("put the edges on the image border").
- Coordinates: the picker counts pixel centres, so the image border is −0.5 … width − 0.5 and −0.5 … height − 0.5 (as in `viewer.js` and `warp.js`). That keeps every pixel and leaves no transparent row.
- `src/web/picker/app.js`: `case 'image-edges'` dispatches it and shows a toast that mentions Ctrl+Z. The saved card being edited does not change.
- The panel also shows for touch, so check that the wider panel still fits at phone width.
- Help text in `ui.js` (edges panel entry).
- Tests: `tests/web/picker.test.js` (points on the border, derived quad equals the image rectangle, guides and pins gone, one undo step restores everything); `tests/e2e/e2e_picker.py` (click the button after adopting: 2 points per edge, quad on the border, Undo brings the adopted points back; wait for the condition, do not just read).

## Phase 3 — docs and outcome

- `docs/approach.md`: the bullet on already-cropped inputs gets the second rule and its limit. `README.md`: `--flat auto` text and the *Points* paragraph of the picker.
- `docs/plans/todo.md`, section 26: the pipeline's flat quad is 0 … width while the picker's image border is −0.5 … width − 0.5 (half a pixel apart; not changed here); scans with a white border on white.
- Outcome section in the plan, README row "Done".
- Then ask how to bring the branch back (user merges / squash / `--no-ff`).

## Verification

- `uv run card-straightener extract examples/m-p-168_gastly.webp -o <scratchpad>` without `--links`: flat, full border visible in the output image (look at it).
- Flat decision before and after for every file in `examples/`: only gastly changes.
- `scripts/run_tests.py`, `npm run check`, `npm run build`, `scripts/regression.py`, and the e2e picker and detection tests. Independent suites run in parallel.
- In the picker with the backend: open gastly, Hint shows the image border; on a photo, *Image edges* and Undo; one desktop and one phone screenshot of the panel.

## Outcome

Built as planned; no differences in the design.

- `m-p-168_gastly.webp` is taken as flat, with the whole image as the card. It is the only file in `examples/` whose flat decision changed.
- The CSS class of the *Clear* button is now `edge-panel__button--plain`, shared with *Image edges*.
- All suites pass: pytest, web tests, type check, build, e2e picker (269 checks), e2e detection (79 checks). The regression references are unchanged (0 beyond the tolerance).

Open items: [todo.md](todo.md), section 26.
