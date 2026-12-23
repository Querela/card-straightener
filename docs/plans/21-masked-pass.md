# Plan 21: mask found cards, look again (several cards, follow-up of plan 20)

Prompt: [21-prompt.md](21-prompt.md) (the todo item of plan 20 "Mask found cards before generating more candidates"). Status: **done**. Branch: continue on `plan/20-multi-card` (user's request), main working directory.

## Progress

- [x] 0. Plan stored (`docs/plans/21-masked-pass.md`, `21-prompt.md`, README row in progress, todo pointer), committed
- [x] 1. Masked pass in `cards.py` (+ `Options`/CLI force switch), evaluation numbers, regression check, tests
- [x] 2. Docs, outcome, todo item ticked off, ask how to merge

**Resume here:** done; the user merges `plan/20-multi-card` (answered for plan 20).

## Context

The card list (plan 20) is built from the single candidate list, whose generators keep only the 32 strongest lines (`line_quads`) and the 4 largest contours per mask. In a grid the found cards' edges and frames fill those slots, so the missed cards never become candidates. A read-only probe (masking lines and contour pixels inside the found cards, re-running the generators on the existing signals) confirmed it: foto01 gets a candidate on its left card that today's list does not have at all (rel. score 0.52), foto11's top-left card improves from rel. 0.33 / weakest side 0.35 to 0.49 / 0.62. Both still fail the strict gates (weakest side ≥ 0.75, rel. ≥ 0.5). With looser gates for the masked pass only (weakest side ≥ 0.5, rel. ≥ 0.45, outside ≤ 0.12, area 0.75–1.33× the primary): foto01 2→3 of 4, foto11 3→4 of 4, foto08 and image24 unchanged, 0 false cards on all single photos (also when run on every photo). Cost 0.3–1 s per photo (scoring ~70–300 new quads).

User's answer: run it by default only when the strict pass found ≥ 2 cards (a grid is evidenced: no cost, no new risk for single photos), and allow forcing it from the Python CLI.

## Design

`src/card_straightener/cards.py`:

- `masked_candidates(sig, cards, diag) -> list[Candidate]`: a mask of the listed cards (each quad grown by ~4 % around its centre, `cv2.fillConvexPoly`); drop major lines with > 80 % of their extent (9 samples p0→p1) inside the mask; contours again with `signals.large_contours` on `closed canny`, `grabcut`, `fg_prob > 0.5` with the mask zeroed (the morphological close of `compute_signals` repeated on `sig.canny`; depth plateaus left out); then the same generator steps as `generate_candidates`: `contour_quads`, `snap_to_lines` on the kept lines, `line_quads`, `_valid_quad`, `dedupe`, `score_quad` on the full signals, sorted. Sources prefixed `mask:`. No completion, no `prefer_single_card`. `contour_quads` takes `sig.contours`: give it a small `contours` list argument (default `sig.contours`) instead of a fake object.
- Gates `MASK_MIN_SIDE 0.5`, `MASK_MIN_REL_SCORE 0.45`, `MASK_MAX_OUTSIDE 0.12`, `MASK_AREA_RANGE (0.75, 1.33)`; ratio and overlap as the strict gates; `is_other_card` gets the gate values as parameters (defaults = strict).
- `find_cards(cands, diag, sig=None, masked="auto")`: the strict pass as today; then, if `masked == "always"` or (`"auto"` and ≥ 2 cards), the masked pass: greedy over the masked candidates with the looser gates and `separate`, repeated with the grown card list until a round adds nothing (at most 3 rounds, for foto01's 4th card). The masked candidates are **appended** to the candidate list (the caller's list, after all existing ones), so `candidates[0..n]` and the primary result stay bit-identical and `CardHypothesis.candidate` indexes stay valid for `extract`/`card_at`; `outer_of` works on the extended list.
- `masked="off"` skips it (used by `--single`, which skips `find_cards` anyway).

`pipeline.py`: `Options.masked_pass: str = "auto"` ("auto" | "always" | "off"), passed by `detect` to `find_cards` together with the signals; timing stays under `cards`. Bridge and browser use the default (no picker switch).

`cli/extract.py`: `--masked-pass {auto,always,off}` in the several-cards group (help: "look again with the found cards masked: auto = when ≥ 2 cards were found"); not with `--single`.

`scripts/cards.py`: `--masked-pass` passed through (default auto); the saved run notes the mode; per photo the masked cards are marked (source `mask:`).

## Verification

- `uv run python scripts/cards.py` (auto): singles 0 false extra, foto01 3/4 (4/4 if the second round finds it), foto11 4/4, saved and compared with `20261223-120048.json`; `--masked-pass always`: still 0 false extra (else document it and keep "always" CLI-only).
- `uv run python scripts/regression.py check`: 0 changed (primary unchanged).
- Timing: detection time of single photos unchanged (pass not run); foto01/foto11 +≤ 1 s, reported.
- Tests (`tests/python/test_cards.py`, on the existing synthetic layouts): unit tests for `masked_candidates` (lines inside a card dropped, a quad outside found), `find_cards(..., masked="always")` on a single-card scene adds nothing, candidates list only appended (prefix unchanged), CLI flag validation. `uv run python scripts/run_tests.py`, `npm run check` unaffected.
- By hand: `uv run card-straightener extract examples/foto11.jpg --cards all -o <scratch>` gives 4 card images; `--card 4` the top-left card.

## Docs

`docs/approach.md` (Several cards: the masked pass and its gates), README (`--masked-pass`), plan 20 todo item marked as done via plan 21, `docs/plans/README.md` row 21, outcome section.

## Outcome

Implemented as planned, in `cards.py` (`masked_candidates`, the `MASK_*` gates, `find_cards(cands, diag, sig, masked)`), `Options.masked_pass`, `extract --masked-pass auto|always|off` (an error with `--single`) and `scripts/cards.py --masked-pass`. Differences and numbers:

- `scripts/cards.py` (auto, run `data/cards/20261223-145906.json`): singles 0 false extra cards of 38; multi 9/13 → 11/13 (foto01 2 → 3, foto11 3 → 4; foto08 2/3 and image24 2/2 unchanged); exact counts 39 → 40 of 42. Forced on every photo (`always`): the same counts, still 0 false extra.
- Cost: auto adds nothing on photos with one card (the pass does not run); foto01 3.1 → 4.8 s, foto11 2.8 → 3.9 s, foto08 1.5 → 2.2 s, image24 +0.15 s (detection stage, `scripts/cards.py`). foto01 is above the ~1 s expected: the second round (looking for the 4th card) finds nothing but costs as much as the first. Forced on all photos ~0.45 s each.
- `regression.py check`: 0 changed (the masked candidates are appended after the existing ones).
- foto01's new card 3 is the top-loader in the stand, with the card inside, not the card itself (as its card 2 before). foto11's new card 4 (top left, dark card in a dark binder) is extracted cleanly.
- `candidates.contour_quads` got an optional `contours` argument (the masked contours); its port-map hash was updated, the JS port needs no change (same behaviour with the default).
- No switch in the picker page: the browser uses the default (auto); the bridge takes `card-straightener picker --masked-pass auto|always|off` (added after the review, for completeness).
- After the review: each card records the round that found it (`CardHypothesis.found_in`) and the result the rounds run (`Result.mask_rounds`, `MaskRound`: masked ranks, added ranks, candidates; `mask_rounds` and each card's `round` in the JSON). `debug.cards_image` writes `cards.jpg` into the debug folder (several cards, or the pass ran) and the picker gets a *cards* layer (`layers.layer_cards`, group *Outline*; bridge and browser): each card in its colour, the masked area filled, labels with the round it was found and masked in, the rounds summed up at the top. Outlined text in layers uses `debug.put_text` (OpenCV 5 draws thicker strokes wider, so a thick dark copy under the text leaves ghost letters; the outline is the text shifted around).
