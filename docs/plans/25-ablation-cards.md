# Plan 25: every skip reaches every card; per-card scores in the ablation

Prompt: [25-prompt.md](25-prompt.md) (the todo item of plan 23 on `Options.skip` "inner_card"). Status: **done**. Branch: `plan/25-ablation-cards` from `plan/24-card-matching` (answer; merge plan 24 first), main working directory.

## Progress

- [x] 0. Plan stored (`25-ablation-cards.md`, `25-prompt.md`, README row in progress, todo pointer), committed
- [x] 1. The skip reaches `find_cards`: `inner_cards` off with "inner_card" or "inner_pass"; unit test
- [x] 2. Ablation per card: real photos detect once, finish every card, pair with the annotated cards; a *Cards* table per variant; a `-masked_pass` variant; tests for the scoring
- [x] 3. Run the ablation (real + synthetic, about 40–50 min), `docs/ablation.md` regenerated; docs (README, approach if needed), outcome, todo; then ask how to merge (offer "I merge myself" first)

**Resume here:** done; the user merges (after plan 24).

## Context

`Options.skip` switches pipeline steps off for the ablation (`pipeline.STEPS`, `scripts/ablation.py`). Plan 23 added `prefer_inner_card` for the primary (`candidates.generate_candidates`, skip "inner_card") and `cards.inner_cards` for every further card, which runs its own inner pass and `prefer_inner_card`. `find_cards` never gets the skip set, so "-inner_card", "-inner_pass" and "minimal" leave the further cards' rule on. And the ablation scores only `process(path).quad` (the primary) against the closest annotated card: further cards, the masked pass (plan 21) and `inner_cards` are invisible to it. The per-card scoring exists in `scripts/benchmark.py` (`score_cards`, `picks.pair_cards`), not in the ablation.

## Design

- **Skip** (`src/card_straightener/cards.py`, `pipeline.py`): `find_cards(..., skip=frozenset())`; `inner_cards` is not run when "inner_card" or "inner_pass" is in it (both name the step: the inner pass inside a further card and the rule choosing from it). `pipeline.detect` passes `opts.skip`. Default runs unchanged (regression 0 changed).
- **Ablation per card** (`scripts/ablation.py`): for real photos `run_one` runs `detect` once and `finish` for every card of `det.cards` (as `benchmark.py`: the primary first, the same result as `process`), so the primary's error and residual stay what they are; with several annotated cards it pairs the found cards with them (`pair_cards`, IoU ≥ 0.3) and records per annotated card the corner error or *missed*. Photos with one annotated card score the primary as today (also as their one card). Synthetic scenes unchanged (one card).
- **Report**: per variant a *Cards (real photos, every annotated card)* table: annotated cards, found (recall), mean / median error of the found ones, ok@2 %, missed, worse / better against `full` (per card, > 0.5 %). Raw numbers in `data/ablations/<date>.json` as today.
- **Variant** `-masked_pass`: `masked_pass="off"` (not a STEPS entry: the option exists already); listed with its own description.
- Extra cost: `finish` per further card only on multi-card photos.

## Verification

- `uv run python scripts/run_tests.py` (ruff, pytest, web); `scripts/regression.py` 0 changed (default skip empty); a quick `ablation.py --only full,-inner_card,-masked_pass --no-save` on the real photos to see the further cards move; then the full run, report regenerated.

## Outcome

As planned, with these notes:

- `find_cards(..., skip)` with `INNER_STEPS = {"inner_card", "inner_pass"}`: either one switches `inner_cards` off; `detect` passes `opts.skip`. Default runs unchanged (`regression.py`: 0 changed). Tests: `test_skip_reaches_the_further_cards_inner_rule`, `test_pipeline_passes_the_skip_to_the_card_list`.
- `scripts/ablation.py`: real photos with several annotated cards run `detect` once and `finish` per card (the primary's numbers stay those of `process`); `card_errors` pairs found and annotated cards (`pair_cards`, IoU ≥ 0.3); `card_rows` / `summarize_cards` build the new table *Every annotated card* (photos with one annotated card count their primary, missed above 50 % error); per-card changes are listed under *Images that change* as `photo#N`. A `-masked_pass` variant (`masked_pass="off"`, described in `EXTRA`). Tests: `tests/python/test_ablation.py`.
- Full run (`data/ablations/20261224-001128.json`, `docs/ablation.md`): 17 variants × 97 images (22 real, 75 synthetic), 52 min on 3 processes. Every annotated card (30): `full` finds all 30, mean error 4.03 %. Off: `-inner_pass` 28 found, 8 cards worse; `-inner_card` 29, 4 worse (foto01#3 2.8 → 22 %, foto07 0.6 → 76 %: visible now); `-masked_pass` 27 (loses foto01#4, foto08#3, foto11#4); `-single_card` 25, 7 worse; `minimal` 23, 20 worse. The mean error of the found cards can drop when a step is off (`-masked_pass` 3.41 %): hard cards are then missed, not counted; read it with *found* and *missed*.
- A finding for later (todo): `full+depth` is worse on the real photos now (3.05 → 5.96 %, 2 cards missed: foto01 and foto07), but fixes foto03 (25.1 → 0.5 %), one of plan 23's open cases.
- Time: the last report (2026-12-17) had 10 real photos and 64 synthetic scenes; the real set's mean error rose from 0.15 % to 3.05 % because of the new foto* photos, not a change in the pipeline.
