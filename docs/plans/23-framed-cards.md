# Plan 23: cards in frames, screenshots and stands

Prompt: [23-prompt.md](23-prompt.md) (new annotations of the `foto*` examples; evaluate the detection with them and improve it). Status: **done**. Branch: `plan/23-framed-cards` (from `main` after the squash merge of plan 20–22), main working directory (answer).

## Progress

- [x] 0. Plan stored (`docs/plans/23-framed-cards.md`, `23-prompt.md`, README row in progress, todo pointer), committed
- [x] 1. Evaluation per card: the real-photo benchmark scores every annotated card (matched by overlap, misses and extras counted) and the candidate recall (is the card's outline among the candidates at all, and at which rank)
- [x] 2. Candidate recall: find where the card's own outline gets lost on foto03, foto06, foto07, foto10 and foto01, and fix that step
- [x] 3. The card over its container: a card-shaped candidate inside the winner, with card content and container content between them, replaces it ("same rectangle, smaller"), without undoing `promote_outer`
- [x] 4. Stands and pockets (foto01, foto08): the outline across two pockets, the pocket frame instead of the card, the two missed cards
- [x] 5. Docs (approach.md, README), outcome, todo; then ask how to merge (the user said for plan 20–22: squash merge by the user)

**Resume here:** done; ask the user how to merge `plan/23-framed-cards` (for plans 20–22 they squash merged themselves).

Phase 4 notes: both missed cards had no candidate because the masked pass re-ran `line_quads` with the area-biased pre-score (quads spanning several pockets won the 600 slots). `cards.masked_candidates` now adds up to 300 quads with `prescore="card"`: foto08#3 found (10.8 %), foto01#4 found (15.3 %). `cards.inner_cards`: for every card after the primary, the inner pass inside it (100 quads, `INNER_LIMIT`) and `prefer_inner_card` (source `+inner`): foto01#3 22.0 → 2.8 % (the top-loader around it was found as the card). Cost ~0.3 s per further card (foto11 4.0 → 4.9 s), nothing on single-card photos. Results (saved runs): cards.py 13/13 on the multi-card photos (was 11/13), exact count 42/42, no false extra; benchmark cards 30/30 found (missed 2 → 0), mean 4.05 → 4.01 % (ok@2% 57 → 53 % only because two rough cards now count); real (primaries) unchanged 3.01 %; regression 0 changed; synthetic ablation unchanged. The ablation's `-inner_card` switches off the primary's rule only (`find_cards` does not see `Options.skip`).

Phase 3b notes (the user chose "try a closer look first"): a second detection on a full-resolution crop of the frame (signals + candidates on the crop at 1.6–2.9× zoom) cost ~2 s per photo and only gave foto10 its card quad (IoU 0.99); foto03 0.76, foto07 0.56: not kept. Lines on the Lab a*/b* channels: foto07's card sides are fully covered by grey lines already, foto03's top/bottom are weak in every channel: not kept. The actual cause on foto07: the card's four sides are among the 32 lines inside the frame (ranks 19–30), but the inner pass kept its 300 quads by coverage × √area, which favours frame-sized quads. `line_quads(prescore="card")` (coverage × a card-like aspect of the side lengths) for the inner pass: foto07's card candidate IoU 0.99, foto03 0.92, foto10 0.85 (was 0.91). `prefer_inner_card`: 0.6 of the winner's score when ≥ 3 sides lie inside (foto07's card: 0.70, all four inside), 0.75 with two; then a synthetic scene (2M6P_Classic_EN_5-2x_02) took the text box of a Trainer card (three sides inside, 0.62), so also `bg_out` ≥ half the winner's (0.27× there, foto06 0.68×, foto07 0.77×). Results (saved runs): foto07 75.8 → 0.6 % (found), foto08#1 10.3 → 6.0 %, foto08#2 6.8 → 5.3 %; real mean 6.61 → 3.01 %, ok@5% 82 → 86 %; cards mean 4.39 → 4.05 %, missed 3 → 2, extra 1 → 0; regression 0 changed; cards.py unchanged; synthetic ablation: no scene worse with either step (`-inner_pass` 1 worse). Lab: port map hashes and the slice fixture's candidate count updated (330 → 347).

Phase 3 notes: the containers have the card's ratio (image boxes, panel, slab window: 0.705–0.715), so the ratio cannot tell them apart; only foto06 had a precise inner candidate (IoU 0.96, 71 % of the frame's area, 0.83 of its score). `candidates.prefer_inner_card` (skip name `inner_card`): inside the winner, ≤ 80 % of its area, ratio within 3 %, the same orientation (short sides within 30°: without it foto02 took the card's lower half, a landscape 88:63 quad, 4 → 42 %), ≥ 2 sides moved inside by ≥ 2 % of the diagonal (without it a synthetic scene, 2M6P_Classic_EN_12-2x_01, cut the tilted card at its weakness bar, 4.7 → 11.4 %), weakest side and edge ≥ 0.9, ≥ 0.75 of the winner's score, not after `promote_outer`. `terms["demoted"]`, warning `card_in_frame` (info), the picker's candidate note. Results (saved runs): foto06 17.6 → 1.7 %; real mean 7.32 → 6.61 %, cards mean 4.97 → 4.39 %, ok@5% 70 → 74 %; regression 0 changed; cards.py unchanged; ablation on 75 synthetic scenes (generated with `synth -n 3`, not in git): both new steps change nothing there, real: `-inner_pass` 3 worse, `-inner_card` 2 worse. Port map hashes updated again.

Phase 2 notes: trace (scratch script) showed both limits: card sides at line ranks 29–66 (beyond the 32 used: foto07, foto10, foto01 card 4, foto08 card 3), and on foto06 / foto01 all four sides within the 32 but the quad cut by the 600-quad pre-score limit; the contours are outermost only (`RETR_EXTERNAL`), never the card in a frame. Compared: no limit (best, but 4–6k quads), 64 lines (no help), quads kept per area bin (worse: foto07 0.39, foto03 0.76, foto01 0.76), the lines inside the first winner (chosen: foto06 0.99, foto03 0.85–0.92, foto10 0.91, foto01 0.93/0.88; 300 quads, 150 lost foto01's primary). `candidates.inner_quads` + the pass in `generate_candidates` (skip name `inner_pass`, `pipeline.STEPS`), legend text `inner:lines` in the picker. `line_quads` vectorised (bit-identical on 15 photos, 3.29 s → 0.51 s), so the candidate step costs about what it did before the plan (image05 1.03 → 1.22 s, image24 0.81 → 0.64 s, foto07 0.81 → 0.51 s). Port map hashes updated (lab JS port of plan 13: no inner pass there). Results (saved runs): real mean 10.65 → 7.32 %, cards mean 8.80 → 4.97 %; foto01#1 68 → 4.0 %, foto01#2 found (9.7 %), foto06 26.8 → 17.6 %, foto01#4 now missed (was a 42 % match), foto08#2 4.4 → 6.8 %; regression 0 changed; cards.py unchanged (no false extra, 11/13).

Phase 1 notes: `picks.pair_cards` (greedy one to one, IoU ≥ 0.3); `benchmark.py` runs `detect` + `finish` per listed card for real photos, keys `real/<photo>` (primary, as before) and `real/<photo>#<card>`, group `cards` with `missed` / `extra`, `recall` per card in the saved run; `--recall`, `--recall-images`. `ablation.py` unchanged (primary per photo against its best-overlapping annotation, as the `real` group). Ruff added as linter (`run_tests.py`, CI; the user's suggestion during phase 1). Baseline (saved run "plan 23 baseline, per card"): real n=22 mean 10.65 % ok@2% 59 %; cards n=27 of 30 annotated, mean 8.80 %, median 1.88 %, ok@5% 70 %, 3 missed (foto07, foto08#3, foto01#2), 1 extra (foto07's info panel).

## Context

The user annotated 18 cards on 10 new photos (`foto01`–`foto11` without `foto04`; foto01, foto08 and foto11 with several cards; 30 records on 22 photos in all). Measured before the plan with `card-straightener extract examples/foto*.jpg --cards all --compare data/annotations.jsonl` and a throwaway script over `pipeline.detect` (2026-12-23, commit `d777fbc`):

| photo | card | corner error | IoU | what happens |
|---|---|---|---|---|
| foto11 | 1, 2, 4 | 0–3 % | 0.91–1.00 | good (card 1 is an Adopt saved unchanged: not an independent reference) |
| foto05, foto08 card 2, foto09, foto02 | | 2–4 % | 0.86–0.97 | good |
| foto11 card 3, foto08 card 1 | | 5–10 % | 0.88–0.89 | sides off |
| foto07, foto03, foto06, foto10 | 1 | 19–76 % | 0.22–0.55 | a larger rounded rectangle around the card wins: the page's image box or info panel (screenshots foto03, foto06, foto07), the window of a slab bag (foto10) |
| foto01 | 1, 3, 4 | 22–68 % | 0.40–0.57 | the outlines span pocket frames of the stand, card 1 two pockets |
| foto08 card 3, foto01 card 2 | | – | – | not found |

Findings:

- `promote_outer` did not cause it: the containers win outright (no `promoted_over`).
- The card's own outline is mostly not a candidate: the best candidate for the annotated card has IoU 0.24 (foto07), 0.71 (foto03, foto10), 0.75 (foto06), 0.57 (foto01), at about half the winner's score. On foto05 and foto11 it is there (0.98–0.99). Re-ranking alone cannot fix it; candidate generation comes first.
- The cards are not tiny in the work image (long side 1024): foto07's card is about 205 px wide there. The cause is open (lines merged with collinear page lines, the 32-line / 4-contour limits, dedupe, `_valid_quad`, a side always completed …): phase 2 traces it.
- foto06 is a special case: a custom card with square corners. Corner checks report `corner_hidden`, and any rounded-corner evidence cannot help there; the container rule must not depend on it.
- `scripts/benchmark.py` scores only the primary card per photo against its best-overlapping reference: most new cards do not count, and misses not at all.

## Design

### Evaluation per card (phase 1)

- `scripts/benchmark.py`, real photos: run the card list (`pipeline.process_cards(..., "all")`, or `detect` + `finish` per card) and match the annotated cards of a photo to the found cards one to one by IoU (greedy, highest first, IoU ≥ 0.3 counts as a match). Per annotated card: the corner error (as today: largest corner distance / diagonal) or *missed*; per photo: extra cards (found, matched to no annotation; only counted where every card of the photo is annotated, i.e. the photo has as many records as its `links.jsonl` `number`, or 1 for single-card photos).
- Names: the primary keeps `real/<photo>` (comparable with earlier runs); the other cards `real/<photo>#<card>` (annotation card id). Summary: mean/median/max as today over matched cards, plus `missed` and `extra` counts; the comparison with the previous run lists misses that appear or disappear.
- Candidate recall (diagnostic, saved in the run): per annotated card the best IoU among all candidates of `det.candidates` (work space scaled to the photo) and that candidate's rank and score relative to the winner. Printed as a table with `--recall`; it shows whether a failure is generation (best IoU low) or ranking (a good candidate ranks low).
- `scripts/ablation.py` follows the same matching (it already groups quads per photo).
- Visualization: the benchmark is a script; the existing `compare.jpg` (via `extract --compare`) shows each case. A debug image of "the best candidate for the reference" would need the reference in the pipeline, so it stays a benchmark option: `--recall-images DIR` writes the photo with the winner, the best candidate and the reference (cheap, uses `debug.put_text`).
- New baseline run saved (`--label "plan 23 baseline, per card"`).

### Candidate recall (phase 2)

- Trace the annotated card through candidate generation on the failing photos: the lines found near each reference side (`sig.lines`, after merging), the contours near the card, the quads before and after `dedupe` / `_valid_quad`, and the score terms of the best quad. A small trace script in the scratchpad first; if it is useful beyond this plan, `scripts/trace_card.py` (reference card in, a table and an image out).
- Fix the step that loses it. Likely candidates, to be confirmed by the trace: long page lines (screenshot UI, the stand's shelves) merged with or outranking the card's sides in the 32 strongest lines; the 4 largest contours taken by the container; the card's side split at the container's corners. A remedy must keep the existing photos as they are (`regression.py check`) and not add extra cards on single-card photos (`scripts/cards.py`).
- Possible remedy if limits are the cause: a second look inside the winning candidate (lines and contours of the region inside it, as the masked pass of plan 21 does for found cards, on the existing signals; no new signals), proposals then scored as usual.
- Visualization: the new candidate source shows in the candidates layer and in the legend (source name, e.g. `inner:lines`); if the second look has its own region, the *cards* layer style (`cards.jpg`) for its rounds.

### The card over its container (phase 3)

- After `promote_outer` and `prefer_single_card`: a candidate replaces the winner when it is inside it (`contains`), card-shaped (ratio within the usual tolerance), well supported (all four sides observed, weakest side ≥ 0.8), scores at least a set share of the winner, and the band between the two is *not card*: the container's ratio is off the card's, or the band holds content that a card border does not (text lines of the layout analysis outside the inner quad, large uniform areas of UI colour, a large area share: inner < ~60 % of the outer).
- Conflict with `promote_outer` (inner frame → outline): there the inner rectangle is an art box or the inner border edge, the band is a thin card border (a few % of the width, uniform), and the outer has the card ratio. Here the band is wide and/or the outer is not card-shaped. The gates are set so that every photo where `promote_outer` fires today keeps its result (listed with the ablation `promote_outer` off before and after).
- Measured on all annotated photos and the 23 regression entries; foto06 (square corners) must work without corner evidence.
- Visualization: the replaced container stays visible (`terms["demoted"]`), drawn in the candidates layer and the `--debug` candidates tile like `promote_outer`'s pair, and named in the info panel's candidate note (the picker's candidate legend explains it).

### Stands and pockets (phase 4)

- foto01: the primary spans two pockets; the listed cards are pocket frames (top-loaders) rather than cards; foto08 card 3 and foto01 card 2 missed. Re-measure after phases 2–3 first; then targeted fixes (the pair rule `prefer_single_card` for two cards side by side in frames, the card-over-container rule for each card in its top-loader).
- Card counts (`scripts/cards.py`) and extra cards on single-card photos checked; saved run.

### Out of scope (to todo.md under 23)

- A learned card detector; a higher work resolution for all photos (slower; only if the trace shows resolution is the cause, then as an option).
- Screenshots as a recognised input kind (status bar, UI detection).
- New annotations of further photos.

## Code

- `scripts/benchmark.py`, `scripts/ablation.py` (per card, recall), maybe `scripts/trace_card.py`.
- `src/card_straightener/candidates.py` (generation, the container rule), `signals.py` (if the lines are the cause), `cards.py` (phase 4), `pipeline.py` (`SKIPPABLE` entry for the new rule, for the ablation), `debug.py` / `layers.py` (candidate drawing), `src/web/picker/ui.js` (candidate note).
- Tests: `tests/python/test_benchmark*.py` or a new test for the matching (one to one by IoU, misses, extras); candidate tests for the container rule on small synthetic scenes (a card inside a card-coloured panel with text rows; an inner border frame inside a card must still promote outwards).

## Verification

- `uv run python scripts/run_tests.py`; `uv run scripts/regression.py check` (23 entries; any change explained or re-recorded with the user's ok); `uv run scripts/cards.py` (no extra card on single-card photos); `uv run scripts/benchmark.py` per card before and after each phase (saved runs; the old photos must not get worse); `uv run scripts/ablation.py` for the new rule.
- By eye: `extract --compare` overlays of foto03, foto06, foto07, foto10, foto01, foto08; the picker's candidates layer on one of them.

## Outcome

Measured with the per-card benchmark (saved runs in `data/benchmarks/`, card counts in `data/cards/`), from the baseline before the plan to the end of phase 4:

| | before | after |
|---|---|---|
| real photos, primary card (22): mean corner error | 10.65 % | 3.01 % |
| … ok@5 % | 73 % | 86 % |
| annotated cards (30): found | 27 | 30 |
| … mean / median error of the found cards | 8.80 % / 1.88 % | 4.01 % / 1.81 % |
| extra cards on fully annotated photos | 1 | 0 |
| card count exact (`scripts/cards.py`, 42 photos) | 40 | 42 |
| regression entries changed (23) | | 0 |
| synthetic scenes (75, ablation) | | unchanged |

Fixed: foto01 card 1 (68 → 4 %), card 3 (22 → 2.8 %), cards 2 and 4 found; foto06 (26.8 → 1.7 %); foto07 (75.8 → 0.6 %); foto08 cards 1–2 (10.3 / 6.8 → 6.0 / 5.3 %), card 3 found. Not fixed: foto03 (24 %) and foto10 (18 %): the card inside the frame has no precise, card-shaped candidate (weak top and bottom edges in every channel); foto01 card 4 and foto08 card 3 are found but rough (15 % / 11 %).

How the implementation differs from the plan:

- The cause was not the resolution but two limits of `line_quads` (32 lines, 600 quads by an area-biased pre-score) and the outermost-only contours. The remedy is the inner pass (the lines inside the first winner), with a card-like pre-score instead of the area (phase 3b), and the same pre-score in the masked pass (phase 4). The "second look" at full resolution inside the frame was measured (phase 3b, the user's choice) and dropped: ~2 s per photo for one photo (foto10).
- `line_quads` was vectorised (bit-identical, 6× faster), so the extra passes cost about what they save on single-card photos; the per-card frame check costs ~0.3 s per further card.
- The container rule (`prefer_inner_card`) needed gates found by the measurements rather than "card content in the band": the same orientation (foto02), at least two sides inside (a synthetic scene: a tilted card's weakness bar), a lower score share only when framed on three or four sides (foto07), and the ring outside still background-like (a synthetic Trainer card's text box). It also runs for every card after the primary (`cards.inner_cards`, phase 4), which the plan had not foreseen.
- No `scripts/trace_card.py`: the traces stayed scratch scripts; `benchmark.py --recall` / `--recall-images` cover the reusable part. `scripts/ablation.py` was not changed (it scores the primary, as the benchmark's `real` group).
- Visualization: the new candidate source `inner:lines` and the replaced frame (`terms["demoted"]`, the picker's candidate note, the info warning `card_in_frame`); drawing the frame and the card in the candidates layer belongs to the todo item on candidate decisions. A card replaced in `find_cards` shows `+inner` in its source (cards layer, `cards.jpg`).
- Also done on the way: ruff as linter (the user's suggestion), in `run_tests.py` and CI.
- Not run: `tests/e2e/e2e_detect.py` (needs `build_offline.py` and `npm run build`); the browser runs the same Python, so its hints follow.
