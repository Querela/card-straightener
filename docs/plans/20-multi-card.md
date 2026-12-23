# Plan 20: several cards in one photo (detect, warn, choose, extract)

Prompt: [20-prompt.md](20-prompt.md). Status: **done**. Branch `plan/20-multi-card` in the main working directory.

## Progress

- [x] 0. Branch, plan stored (this file, the prompt, README row, todo pointers), committed
- [x] 1. Card-count evaluation (`scripts/cards.py`) and the baseline of today's pipeline
- [x] 2. Card list in the core (`cards.py`): other cards from the existing candidates, the `multiple_cards` warning, `cards` in the JSON
- [x] 3. ~~Grid completion~~: measured, skipped by the user's choice (to todo), see *Resume here*
- [x] 4. Choose and extract: `--single`, `--card N`, `--at X,Y`, `--cards all|N` (library and CLI)
- [x] 5. Picker: *Cards* row, optional outlines of the other cards, choose the card for Hint/Adopt, *Look for other cards* setting (bridge and browser)
- [x] 6. Docs, outcome, ask how to merge

**Resume here:** done; the numbers and deviations are under *Outcome*. Open: the user's choice how to merge `plan/20-multi-card` into `main`.

## Context

The pipeline finds exactly one card: candidates are scored and the best one (after `promote_outer` and `prefer_single_card`) becomes the outline; everything else is discarded. A photo with several cards (binder page, display stand, cards laid out on a table, two overlapping cards) then gives one card at best, chosen by score, and only the side-by-side case is noticed (`multiple_cards` warning via `split_from`). `examples/links.jsonl` now tags the real photos (`official`, `custom`, `multiple` + `number`, `cutoff`, `occluded`, `lighting`, …); the photos with several cards (>70 % visible) are foto01 (4), foto08 (3), foto11 (4) and image24 (2). These tags are evaluation metadata only: the pipeline and the picker never see them.

The main use stays one card per photo (the user crops the photo). The goal: (a) notice that there are other cards, as a warning, (b) let the user choose another card than the primary one (by number or by position), (c) optionally extract all of them, all without changing the single-card result.

Probe on today's candidates (greedy non-overlapping candidates, score ≥ 25 % of the winner): foto11 finds 3 of 4 (rel. scores 1.00 / 0.84 / 0.82, the 4th 0.50 with a weak side 0.58), image24 2 of 2 (0.87), foto01 2 of 4 (the other two lower-row cards are missing: `line_quads` keeps 32 lines, `large_contours` 4 contours), foto08 1 good + one large completed quad (wrong); single photos image09, foto07, image05 give nothing extra, image15 one false second quad (weak side 0.38, overlapping). So the candidates already carry most of the information; it needs gates, and a completion for grids.

## Design

### Principle: the primary card stays bit-identical

The card list is computed *after* the winner is fixed, from the same candidate list; it never re-ranks. With the default options (`card=1`, no `at`) `process_image` returns exactly today's `Result` (plus the new `cards` field and warning). Guard: `scripts/regression.py check` must pass unchanged after every phase; timing overhead of the card list is a few ms (overlap tests on ≤ 300 candidates).

### Card hypotheses (`src/card_straightener/cards.py`, new)

```python
@dataclass
class CardHypothesis:
    rank: int            # 1 = primary (what single mode extracts), then by score
    quad: np.ndarray     # working coordinates (candidate space), TL TR BR BL
    score: float
    rel_score: float     # score / primary score
    source: str          # candidate source, or "grid:<from rank>" (phase 3)
    candidate: int       # index into Result.candidates (the seed for extraction)
```

`find_cards(cands, sig) -> list[CardHypothesis]`: greedy non-maximum suppression over the ranked candidates, the primary first. A candidate becomes another card when all gates hold (calibrated in phase 2 on the examples; starting values from the probe):

- little overlap with every accepted card (both directions, `candidates.overlap` < ~0.15), so nested frames, the landscape pair rectangle and duplicates drop out;
- all four sides observed (no `complete:` source; matches the "> 70 % visible" of `number`: a card hidden behind another row is not counted), `min_side` ≥ ~0.8, `abs(ratio_dev)` ≤ ~0.04, mostly inside the frame (`outside` ≤ ~0.1);
- `rel_score` ≥ ~0.5 and area 0.5–2× the primary's (cards in one photo have a similar size);
- `promote_outer` applied per accepted card (the same rule as for the primary: an inner frame line of another card is replaced by its outline).

`Result.cards` holds the list (primary included, rank 1). `Result.to_json()` adds `"cards": [{"rank", "quad" (original coords), "score", "rel_score", "source"}]` and `"card": <rank of this result>`. The warning `multiple_cards` (existing code, severity warn) is reused: "N cards in the photo, extracted card 1 (choose with --card / --at, --cards all; --single turns this off)"; the old `split_from` case gives the same warning (its pair partner becomes card 2 through the list). With the flat path or `given` the list is just the one card.

### Grid completion (phase 3)

Cards in a binder or stand repeat with roughly constant steps, but not exactly: a binder page bends, so neighbouring cards differ in orientation, size and perspective (foto11: the pages curve towards the spine; its 4th card is the one the probe missed, one side at 0.58). So the shifted neighbour is only a *search region*, never a card by itself:

1. Regions: from ≥ 2 accepted cards of loosely similar size (0.6–1.6× area), the step between neighbours gives region centres (step and its multiples along the row/column, double steps between two cards; inside the frame, not overlapping an accepted card). The region is the shifted quad grown by ~25 % of the card size.
2. Local fit, in order: (a) candidates of the existing list whose centre lies in the region, with any orientation within ~15° of the neighbour and the size range above; (b) the shifted quad with each side snapped separately to lines in the region (`snap_to_lines` with a wider angle, ~12°, and distance, ~0.04 diag, so a tilted neighbour can be reached); (c) if neither passes, a local re-detection: signals and candidates on a crop of the region (higher resolution for that card, ~0.5–1 s per region, at most a few regions), best candidate mapped back.
3. Each result is scored with `score_quad` on the full signals and accepted by the gates of phase 2 (no relaxed gates for grid cards), sources `grid:<rank>` / `grid-local:<rank>`.

The bend of a card is handled later by its own `finish` (refinement and de-bending), as for the primary. Target: foto01 4 of 4, foto11 4 of 4, without a false card on any single photo; if a missed card has too little evidence, it stays missed (documented).

### Choosing a card (single mode)

`Options` gets `card: int = 1`, `at: tuple[float, float] | None = None` (photo pixels, EXIF applied) and `single: bool = False`.

- `single=True` (CLI `--single`, picker setting *Look for other cards* off): forced single card mode for photos where the card list is noise. `find_cards` is not run: `cards` holds only the primary card, no `multiple_cards` warning from the list (the old side-by-side `split_from` choice of the primary is part of the ranking and stays). `--card N` > 1 and `--cards` are errors with `--single`; `--at` still works (it searches the candidates, not the list).

- `card=N`: the N-th hypothesis; error (`DetectionError`) if there are fewer, listing how many were found.
- `at=(x, y)`: the hypothesis whose quad contains the point; else the best-scored candidate containing the point that passes the looser shape gates (all sides observed or completed, ratio, min_side ≥ 0.6), then `promote_outer` on it; else `DetectionError("no card at x,y")`. This also lets a user pick a card that the warning gates rejected (partly hidden, smaller).

Extraction of a chosen card: `process_image` is split into the detection stage (steps 1–3 up to the ranked candidates and the card list) and `finish(...)` (refinement → bend/snap → align → corner anchor → output → corners → analysis → occlusion) for one seed quad. The chosen seed is passed to `finish` with the candidate list reordered so the seed is first (so `analyze`'s confidence and gap describe that card). The full-resolution `GradientField(image.bgr)` is built once and shared.

### Extracting several cards

`process_cards(image, options, which="all" | int) -> list[Result]` (library) runs the detection stage once and `finish` per card, sharing image, signals and the gradient field; the first result is the primary card, identical to `process_image`. CLI `extract`:

- `--single`: forced single card mode (see above);
- `--card N`, `--at X,Y` (one card, exclusive with each other and with `--cards`);
- `--cards all|N`: extract up to N cards (all hypotheses with `all`).
- Outputs: card 1 keeps `<stem>.<ext>`; others `<stem>-<rank>.<ext>`; one manifest row per card with `"card": rank`, the `cards` list in each row; debug grids in `<debug-dir>/<stem>-<rank>/` for the others. `--picks`/`--compare` stay one card per image (a record has no card index yet: todo).

### Picker (bridge and browser)

- The hint (`hints.detect_json`) gets `cards` (rank, quad, rel_score) and `card` (the selected rank). `/api/detect` takes `card=N` or `at=x,y`; `browser.run` takes them in its options JSON; the hint cache key includes the selection.
- Info panel: when the hint has more than one card, a *Cards* row under the `multiple_cards` warning: a checkbox *Show other cards* (off by default, so a false positive costs nothing but the warning line), and one button per card ("Card 1 (primary)", "Card 2", …, written out, see the UI preference). Choosing one re-runs the detection for it (one run at a time, as Hint/Adopt), and Hint/Adopt/layers then refer to that card. The selection is per image and resets on a new image; the checkbox is kept for the next image (like the visibility checklist).
- Viewer: with the hint shown and *Show other cards* on, the other cards are drawn as dashed outlines with a number badge at their centre; the selected one is the normal hint quad. No click-to-select on the canvas (clicks add points there); selection is in the info panel.
- Single card mode in the picker: a setting *Look for other cards* in the detection settings (`cs.detect` in localStorage, next to the occlusion switch), on by default. Off sends `single` to the detection: no card list, no warning, no *Cards* row.
- Saving annotations stays one outline per image (the chosen card); a `card` field in the record is a todo.

### Evaluation (`scripts/cards.py`, new)

Reads `examples/links.jsonl` (comments and blank lines skipped, as `imageio.read_jsonl`), every non-official photo: expected count = `number`, else 1. Runs the detection stage only (signals, candidates, card list; no refinement), prints per photo expected / found / tags, and totals: **false extra cards on single photos** (must be 0, the main guard for single-card use), cards found on multi photos (sum found / sum expected), exact count matches; with `--save` the run goes to `data/cards/<timestamp>.json`, compared with the previous run like `benchmark.py`. Ground truth is the count only; per-card reference quads are a todo.

## Code

- New: `src/card_straightener/cards.py` (hypotheses, gates, grid completion, `select`), `scripts/cards.py`, `tests/python/test_cards.py` (gates on synthetic scenes with two/four cards from `synth.py`, selection by rank and point, errors), `data/cards/`.
- `pipeline.py`: `Options.card`, `Options.at`; split `process_image` into the detection stage and `finish`; `process_cards`; `Result.cards`, `to_json` fields; the generalised warning.
- `candidates.py`: reuse `overlap`, `contains`, `promote_outer`, `snap_to_lines`, `score_quad`; `prefer_single_card` unchanged.
- `cli/extract.py`: `--card`, `--at`, `--cards`, file names, manifest rows, debug dirs.
- `hints.py`, `browser.py`, `cli/picker.py` (`/api/detect` parameters), `src/web/detect/*` (options passing), `src/web/picker/{app,picker,viewer,ui}.js`; tests in `tests/web/picker.test.js`, `tests/e2e/e2e_picker.py` (and `e2e_detect.py` for the browser path) on a two-card fixture.
- Docs: `docs/approach.md` (section 1: "Several cards" replaces "Two cards side by side"; known limits), `README.md` (options, `scripts/cards.py`), `docs/plans/README.md` row, `docs/plans/todo.md`.

## Phases

0. Branch `plan/20-multi-card` from `main`; store this plan as `docs/plans/20-multi-card.md`, the prompt as `docs/plans/20-prompt.md`, README row (in progress), todo section pointer; commit. **Then stop and wait for the user.**
1. `scripts/cards.py` with today's pipeline (card count = 1 + 1 if `multiple_cards`): baseline numbers into *Resume here*. Commit.
2. `cards.py` + `Result.cards` + JSON + warning; calibrate the gates until 0 false extra cards on singles; `regression.py check` passes unchanged; unit tests. Commit.
3. Grid completion; numbers before/after (foto01, foto11); same guards. Commit.
4. Split `process_image`, `card`/`at`/`single`, `process_cards`, CLI flags and outputs; tests (selection by rank/point, `process_cards()[0]` equals `process_image`); regression check; timing of the primary path unchanged within noise. Commit.
5. Picker: hint fields, API parameters, viewer outlines, info panel row; unit + e2e tests; `npm run check`. Commit.
6. Docs and outcome section; tick the progress; ask the user how to merge (squash / `--no-ff` / user merges).

## Out of scope

Collected in [todo.md](todo.md) under *20*: per-card reference quads in `data/annotations.jsonl` (a `card` index) and corner error per card; picks/compare and saved annotations with several cards per image; click-to-select on the canvas; a learned multi-card detector; cards partly hidden by another card (stacks, fans) as extra cards; video/live multi-card scanning.

## Verification

- `uv run python scripts/cards.py` before/after: 0 false extra cards on single photos; multi photos: image24 2/2, foto11 ≥ 3/4 (4/4 after phase 3 if the gates allow), foto01 4/4 after phase 3, foto08 ≥ 2/3.
- `uv run python scripts/regression.py check` passes unchanged after phases 2–4 (primary outline bit-identical).
- `uv run python scripts/run_tests.py` (Python, web unit, e2e) and `npm run check` green per phase.
- By hand: `uv run card-straightener extract examples/foto11.jpg --cards all --debug -o <scratch>` gives four card images; `--at` on a point of each card gives that card; `--card 5` errors with the count. `--single` on foto11 gives today's output and no warning. In the picker (bridge and browser detection): foto11 shows the warning and the *Cards* row; *Show other cards* draws the numbered outlines; choosing card 3 moves the hint and Adopt to it; with *Look for other cards* off the row and warning are gone.

## Outcome

Built as planned except phase 3, with these differences:

- **Numbers** (`scripts/cards.py`): baseline `data/cards/20261223-115115.json` (a second card only from the side-by-side split): singles 0 false, multi 7/13. With the card list (`20261223-120048.json`): singles 0 false, and no separate candidate above 0.3 of the winner's score on any single photo; multi 9/13 (image24 2/2, foto11 3/4, foto08 2/3, foto01 2/4). `regression.py check`: 0 changed after every phase; the card list costs 1–10 ms per photo.
- **Overlap**: `cv2.intersectConvexConvex` (OpenCV 5.1) returns 0 for clearly overlapping quads whose sides nearly coincide; on image03 a nested quad at 0.85 of the winner's score looked like a second card. `cards.overlap` clips the quads itself (Sutherland–Hodgman). `candidates.overlap` (used by `prefer_single_card`) is unchanged (todo).
- **Gates**: `MIN_SIDE` 0.75 instead of 0.8 (foto01's second card: 0.795). `--at` takes the best candidate containing the point with the weakest side ≥ 0.5 (foto11's top-left card, which the list misses: 0.58), searching all candidates, not only the first 300.
- **Phase 3 skipped** (the user's choice): grid completion with unchanged gates finds nothing on the examples (foto11's 4th card at the grid position: 0.43 of the winner's score, weakest side 0.51; a local re-detection per region ~3 s and still a completed top side; foto01 has no correct grid to start from; foto08's 3rd card is not on a grid). In todo.md, with the user's idea from phase 5 to mask found cards before generating more candidates.
- **`single`** came in phase 2 with the warning, and also silences the old side-by-side note (the primary card is the same), so the forced single card mode has no multi-card warning at all.
- **Picker**: *Look for other cards* is in the info panel next to *Show other cards*, not in the *Optional models* dialog (that one is about the browser only, the switch applies to both). The `multiple_cards` note is reworded for the picker (it names the *Cards* row, not the CLI flags). Choosing a card in the browser re-runs only the steps after the detection (`browser.select`): card 2 of a two-card scene in 5.8 s against 12.1 s with the detection, the same quad as CPython. After the review: *Show main card* (on by default) hides the shown card's hint lines so only the other cards are drawn, and the Info tab shows the `links.jsonl` tags (with `number` for *multiple*) under the source line, also for photos without links.
- **Tests**: `tests/python/test_cards.py` (overlap, gates, 2- and 4-card scenes, selection, `process_cards`, bridge, browser), `tests/web/picker.test.js`, `e2e_picker.py` *several cards* (240/240), `e2e_detect.py` card checks (79/79). *corrupt model: a toast says so* failed twice when the browser detection took longer than the toast's 9 s (it read the toast after the detection); it now records error toasts as they appear (a `MutationObserver`), so it no longer depends on the detection's speed.
- **foto01 / foto08**: card 1 is wrong on both (foto01: the rectangle around two top-loaders; foto08: Bolardin's quad cuts into the card), a single-card detection issue in crowded photos; noted under known limits in [../approach.md](../approach.md).

