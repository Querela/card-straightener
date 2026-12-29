# Plan 43: use known card designs to find the outline (`extract --official`)

Prompt: [43-prompt.md](43-prompt.md). Status: done (2026-12-29), version 0.19.0; follow-up in `info`: 0.19.1. Branch `plan/43-official-cards` from `main` (2b6411d), in the main working directory.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Test data and test script, baseline. **Stop: the user annotates**
- [x] 2. Choosing the outline by the print
- [x] 3. Keeping it right through the later steps
- [x] 4. Tight crops (Miror)
- [x] 5. Picker setting, debug tile and layer
- [x] 6. Docs, version 0.19.0, outcome; ask how to merge

**Resume here:** finished; see *Outcome*. Only the merge is open.

## Context

`extract` knows only that a card is a 63:88 rectangle. It therefore sometimes takes a line inside the card (print frame, art box) for the outline. `info` knows what the official designs look like, but is only used on finished cards. The 625 photos of the Miror app (`examples_miror/`, in sleeves, with glare, some with stickers) show the problem clearly.

Decided with the user:

- **Normal photos come first**; refining the tight Miror crops is a welcome extra.
- `info` only has to work on straightened cards, so `extract` always runs before it. `info` itself does not change (later it did, at the user's request: see *Outcome*).
- Custom and painted cards must work as before: **off by default**, on with `extract --official` and a picker setting. Even then a weak match changes nothing.
- Miror annotations stay private (`examples_miror/annotations.jsonl`). The user adds 10–20 normal photos of official cards and annotates them. Work in the main directory.

## What the trials showed

- **Miror, 57 cards:** many outlines lie on an inner line. The era is right on 37 % after `extract`, and on 80 % of 565 other cards with a plain crop of 12 px per side (83 % with white balance). So the outline is the main problem, not the photo quality.
- **Annotated photos (31 compared, 40 candidates each):** ranking the candidates by similarity to the average prints in `eras.npz`, corner error of candidate 1 → chosen one:
  - better: foto02 3.8 → 0.4 %, image22 3.4 → 0.4 %, image02 2.7 → 0.2 %, foto08 6.6 → 4.3 %
  - worse without a check: foto01 3.6 → 68 %, foto06 2 → 45 %, foto10 18 → 37 %
  - the good ones reach a similarity of 0.35 or more and gain at least 0.08; the bad ones stay below 0.30. This is the starting point for the gate, not a tested limit.
- foto03 and foto10 have no good candidate at all; choosing cannot fix them.

## Phases

### 0. Store the plan
Branch `plan/43-official-cards`; `docs/plans/43-official-cards.md`, `43-prompt.md` (both messages of the user), README row, todo pointer. The staged `.gitignore` line (`examples_*/`) is the user's and goes into this first commit.

### 1. Test data and baseline
- **`lab/miror/`** (`README.md`, `truth.py`): joins `miror_cards.csv` with TCGdex through `cards()` in `lab/collection/common.py`, including the set names that differ (`sv5` = `sv05`, `pt5` = `.5`, `swsh45`, `pgo`, `zsv10pt5` …). 622 of 625 matched in the trial. IDs of Asian cards appear to name the western counterpart, so number and set are not compared.
- **`scripts/official.py`**: runs `extract`, then `info`, and compares era, category, energy type and stage with TCGdex; right / wrong / no answer, per language. Options for `--official`, a fixed sample (default about 60 cards) and all cards; two worker processes with limited threads, as memory is tight. Results are compared with the previous run and stay in the private folder, as they contain card IDs.
- **Annotations:** a list of about 36 Miror cards, spread over eras and languages, with glare, stickers, dark borders and cards whose outline is wrong now. `card-straightener webapp` already takes a folder and `--annotations`; a new option `--only LIST` shows just these. Normal photos go to `examples_official/` (covered by the same ignore rule), also with their own `annotations.jsonl`.
- `scripts/benchmark.py` already takes `--annotations`; runs on private files use `--no-save` or a private folder.
- **Split:** half of the new cards for setting limits, half only for the final numbers, fixed before any tuning.
- **Stop:** the user annotates. Baseline of all sets recorded.

### 2. Choosing the outline by the print
- **New module `src/card_straightener/prints.py`:** `match(bgr, quad)` rectifies a candidate small and returns the best similarity over all eras and kinds, reusing `edge_maps` / `edge_vector` (`art.py`) and the averages in `eras.npz` (`fields.py`).
- **Offset per era:** scans from EX to HeartGold & SoulSilver are cut about 14 of 600 px tighter, so the raw averages would pull the outline inwards. Measured once and corrected.
- **New rule `prefer_known_print`**, last in `generate_candidates` (`candidates.py`), next to `promote_outer` and `prefer_inner_card`: compares the best distinct candidates; the best match wins only above a least similarity **and** a least gain. Records a `Decision`. The border from `borders.py` is tried as a second sign and kept only if it helps on the tuning half: it was hardly ever recognised on these photos (0–2 %).
- Further cards of a photo get the same check, as they do for the card-in-a-frame rule (`cards.py`).
- `Options.official = False`, the step in `STEPS` for the ablation study, `--official` in `cli/extract.py`. Help text states the difference to `--skip-official`, which is about scans.

### 3. Keeping it right through the later steps
On foto02 the refinement moved the outline further out than the candidate. With the option on, `finish` (`pipeline.py`) compares the match before and after refinement and border snap. If it falls clearly, the sides are searched again close to the candidate. Then `fields.fit` tells whether a shift or scale is left; a side only moves if there is a real edge at the new place, so the print suggests and the photo decides.

### 4. Tight crops
Only with the option: if the picture has nearly the card's shape, the whole picture and slightly smaller rectangles join the candidates, chosen by the same match and then moved to real edges as in phase 3. Goal: more right eras than the plain 12 px crop. If that fails, this phase is dropped and recorded as such.

### 5. Picker and pictures
- Setting *Official card* beside the detection, passed through the bridge (`cli/webapp.py`) and the browser version (`browser.py`); changing it detects again. Read `docs/ui-style-guide.md` first; written-out label, and part of the cache key of detections.
- Debug tile and picker layer *known print* (`debug.py`, `layers.py`): the average print's edges over the card, similarity before and after, or why nothing changed. Text through `debug.put_text`.

### 6. Finish
`docs/approach.md` (section 1, known limits), README, `docs/plans/todo.md`, version 0.19.0 in its three places, outcome in the plan. Ask how to merge, with "I merge myself" first.

## Verification

- **Without the option nothing may change:** `uv run scripts/regression.py check` and the benchmark on `data/annotations.jsonl` give the same results as before.
- **With it:** corner error on the 42 known photos (none clearly worse, custom ones included), the normal official photos and Miror, reported for the untouched half; `scripts/official.py` on the sample and once on all 625 (about 30 min with two processes, from 57 cards in 3 min).
- Extra time per photo measured; goal below 1 s.
- Unit tests in `tests/python/test_prints.py`: clear match chosen, weak match and small gain leave the order alone, option off gives identical candidates. They use synthetic pictures, so they run without private photos.
- `uv run scripts/run_tests.py`, `npm run check`, `uv run --group e2e tests/e2e/e2e_picker.py --synthetic --skip-reconnect`, also in a clean clone without `.models/`.

## Baseline (2026-12-29, before any change)

`scripts/official.py`, 57 Miror cards, share recognised correctly (rest wrong or no answer):

| What `info` sees | Era | Category | Energy type (27) | Stage (27) |
| --- | --- | --- | --- | --- |
| photo as it is | 28 % | 37 % | 19 % | 22 % |
| after `extract` | 46 % | 47 % | 22 % | 26 % |
| plain crop, 12 px per side | 77 % | 65 % | 30 % | 44 % |

The numbers differ a little from the trial, as the sample has other cards. `extract` has to beat the last row on tight crops.

`scripts/benchmark.py` on 42 annotated example photos, without the option: mean corner error 2.31 %, median 0.33 %, 26 below 1 %, 32 below 2 %. The worst: foto03 24.0 %, foto10 18.6 %, image32 13.5 %, foto08 6.0 %, foto01 4.3 %, foto02 4.2 %, foto09 3.8 %.

## Results of phases 2 and 3 (2026-12-29)

Built in `src/card_straightener/prints.py`. The user annotated 22 cards on 10 normal photos (`examples_official/`); `halves.txt` there assigns them. Limits were set on the 42 example photos and the tuning half; the test half was run once, at the end.

| Corner error | before | `--official` |
| --- | --- | --- |
| normal photos, test half (12 cards, 10 of them found): mean | 14.1 % | 1.7 % |
| … below 1 % | 3 | 7 |
| … extra cards that are none | 3 | 0 |

- Without the option nothing changed (`regression.py check`: worst deviation 0.001 %).
- Clearly better among the examples: image26 3.3 → 0.1 %, image25 2.7 → 0.2 %, foto02 4.2 → 1.8 %, two cards of foto11 5.4 → 0.9 % and 3.0 → 0.5 %. The custom cards checked during tuning kept their results. One card got worse at this point: foto08's third, 10.8 → 42.8 %, as the first card changed and with it what is left for the others (no longer so at the end, see *Outcome*).
- **Different from the plan:** choosing alone was not enough, as several photos have no good candidate although the true outline matches clearly (Cobalion photo: 0.62 against 0.32). So outlines are also *moved* until the print fits (`moved_to_print`). By itself that also fits wrong places, so below a very clear match the photo has to show edges there (support 0.16–0.25 for wrong moves, 0.67 and more for right ones).
- `refine_by_print` decides per side which edge fits the print, instead of `fields.fit` for the whole card.
- The 83 layouts of `layouts.npz` are compared as well; they know full art. `borders.py` is not used: the print was enough. The correction for the tighter scans came in phase 4.
- The step is not in `STEPS` of the ablation study, which switches off what is on by default.
- Still wrong: strongly overlapping cards, some full-art cards in a binder page, foto10.

## Outcome (2026-12-29)

`extract --official` and the picker's switch *Official cards only* use the 105 known designs to choose, move and refine the outline. Off by default. How it works: [approach.md](../approach.md), section 1.

Corner error on cards that were not used to set limits:

| Cards | | before | `--official` |
| --- | --- | --- | --- |
| Miror, test half (21) | mean | 3.3 % | 0.7 % |
| | below 1 % | 4 | 17 |
| normal photos, test half (12, of which 10 found) | mean | 14.1 % | 2.0 % |
| | below 1 % | 3 | 7 |

- The Miror test half was measured in two parts: 10 cards while phase 4 was built, and 11 annotated afterwards, when the code was final (3.34 → 0.74 %, none worse). The second part is the cleaner number. The test half of the normal photos was run three times; the limits were not set on it, but it is no longer untouched.
- On the 13 cards of the Miror tuning half that were annotated at the end: 6.1 → 1.1 %; three got worse by up to 0.8 percentage points.
- Annotations that adopt the detected outline favour it, so errors of exactly 0.00 % say little.

`info` on all 622 Miror cards with known data, share recognised correctly (added after the outcome was first written; it replaces the numbers of the sample of 57, which were too good for the category: 70 % instead of 56 %):

| | Era | Category | Energy type (290) | Stage (284) |
| --- | --- | --- | --- | --- |
| `extract` | 39 % | 36 % | 22 % | 24 % |
| `extract --official` | 65 % | 56 % | 31 % | 38 % |
| plain crop, 12 px per side | 75 % | 63 % | 31 % | 40 % |

- Against `extract` without the option, the era is now right on 181 more cards and no longer on 16.
- **The goal of phase 4 was only partly reached.** The outlines are much better, but on these tight crops the plain crop still does better for era and category. The option is behind most on Trainer cards (category 56 % against 74 %) and on the sets whose scans are cut tighter than the card (base: era 54 % against 100 % of 24 cards; HeartGold & SoulSilver: 0 % against 86 % of 7 cards, and 43 % without the option). For these a possible reason, not tested: `extract` now corrects for the tighter scans, while `info` still compares with the uncorrected ones, so the right outline fits its designs less well.
- **Follow-up in `info` (version 0.19.1).** The reason suspected above was wrong: with the missing strip added, scans of HeartGold & SoulSilver are still recognised at 97 %. The model for the era is sensitive to a little too much around the card, on modern sets as well. So `info` looks a second time without the outer 1.8 % if the era is unclear ([card-info.md](../card-info.md), *A second look*). Now right on all 622 cards:

  | | Era | Category | Energy type (290) | Stage (284) |
  | --- | --- | --- | --- | --- |
  | `extract --official` | 65 → 77 % | 56 → 63 % | 31 → 33 % | 38 → 41 % |
  | plain crop, 12 px per side | 75 → 79 % | 63 → 65 % | 31 → 32 % | 40 → 40 % |

  Half of these cards were used to set the limits; on the other half the gain is the same (era 63 → 75 % for `extract --official`, 36 gained, none lost). On 2,440 scans that were not used for learning: 3 gained, 2 lost. Replaced by a new model in version 0.20.0 ([plan 45](45-era-model.md)).
- On the sample of 57 the candidates for tight crops brought two cards more (61 → 65 %); the correction for tighter scans cost one (63 %).
- **Examples** (42 photos, with `--official`): better are foto02 4.2 → 0.1 %, image26 3.3 → 0.1 %, image25 2.7 → 0.2 %, foto01's second card 9.7 → 3.3 %, two cards of foto11. Worse are the custom cards image13 (0.01 → 0.6 %) and image08 (0.5 → 1.0 %), which look enough like a known design. This is why the option is off by default.
- **Without the option nothing changed**: `regression.py check` reports 0 changes, worst deviation 0.001 %.
- **Time:** about 1 to 2 s more per card, above the goal of 1 s.
- **Different from the plan:** outlines are moved, not only chosen; the border of `borders.py` is not used; the step is not in the ablation study.
- Still wrong: strongly overlapping cards (10–40 % off), some full-art cards in binder pages, foto10. See [todo.md](todo.md).

## Not in this plan

Reading number or name; changing `info`; new candidates for foto03 and foto10; retraining the averages with photos.
