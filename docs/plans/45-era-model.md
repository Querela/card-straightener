# Plan 45: one model for era and category, learned for photos

Prompt: [45-prompt.md](45-prompt.md). Status: done (2026-12-29), version 0.20.0. Branch `plan/45-era-model` from `main` (c600b1d), in the main working directory.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Measuring script and baseline
- [x] 2. New training in `lab/layouts/eras.py`, choice of the settings
- [x] 3. `fields.py`: one answer, second look removed
- [x] 4. Final measurement on the untouched half, all of `info`
- [x] 5. Docs, version 0.20.0, outcome; ask how to merge

**Resume here:** finished; see *Outcome*. Only the merge is open.

## Context

`info` tells the category (Pokémon, Trainer, Energy, sideways) right on only 63 % of the 622 Miror photos after `extract --official`; the era on 77 %, with a second look at a cropped card since 0.19.1. The user asked to find out whether a model learned from scans with different cuts would help and would make the second look unnecessary.

Decided with the user:

- Work in the main directory, branch `plan/45-era-model` from `main` (plan 44 goes on in its worktree).
- On clean scans the era may be right up to 0.5 points less often than now (99.1 %, about 12 of 2,440 scans), in return for the gain on photos.

## What the exploration showed

**The cause.** Nearly all errors go one way: Pokémon and Trainer cards are taken for *Energy* (73 of the 128 Pokémon cards whose era was right). There is one set of weights for the category across all eras, although each era has other frames. What is left over looks like *Energy*, the cards with the fewest lines; and photos are softer than scans (mean edge strength 0.22 instead of 0.32).

**The remedy.** Trained in memory on about 4,700 scans, nothing saved. Share right, era / category, always answered, without a second look:

| Model | Scans not used | Miror, tuning half (311), 12 px cropped | 6 px cropped (looser outline) |
| --- | --- | --- | --- |
| shipped | 99.1 / 95.2 % | 79.1 / 55.0 % | 65.6 / 55.9 % |
| only other cuts | 98.1 / 97.6 % | 91.3 / 57.9 % | 87.5 / 58.2 % |
| only **one answer per era and category together** | 98.5 / 99.2 % | 82.3 / 87.8 % | 65.9 / 77.2 % |
| + features scaled to the same strength | 98.6 / 99.3 % | 89.4 / 94.9 % | 77.5 / 86.2 % |
| + other cuts | 98.7 / 99.2 % | 95.5 / 97.7 % | 91.0 / 95.8 % |
| + soft pictures | 98.3 / 99.2 % | 95.5 / 98.7 % | 92.3 / 97.4 % |

- So other cuts help the **era**, but hardly the category; what helps the category is the common answer. Both together make the second look unnecessary.
- Not yet comparable with the 63 / 77 % above: those are after `extract --official` and count "not sure" as not right.
- These settings were compared on the tuning half only. More weight decay (0.3, 1.0) brought no clear gain.

**The user's ideas, tried the same way** (energy and trainer cards first, finer kinds, averages per group, the printed label). About 3,800 cards for learning; era / category right:

| Model | Scans not used | Miror, 12 px cropped | 6 px cropped |
| --- | --- | --- | --- |
| **one answer per era and category (this plan)** | 98.1 / 99.0 % | **95.8 / 98.4 %** | **92.0 / 96.1 %** |
| category first, without the era | – / 97.3 % | – / 87.1 % | – / 83.9 % |
| averages per era and category instead of learned weights | 85.2 / 95.5 % | 49.5 / 59.5 % | 43.1 / 54.3 % |
| finer kinds per era: basic and special energy; Item, Supporter, Stadium, Tool | 97.3 / 99.1 % | 89.7 / 96.1 % | 85.9 / 91.6 % |
| plan + the upper 14 % of the card finer (*TRAINER*, *ENERGY*) | 98.2 / 99.2 % | 95.5 / 98.7 % | 89.1 / 93.6 % |

- **Splitting by series is the decisive step**, as the user suspected: *Energy* looks different in every era. That is what the plan does.
- **The category is not easier to find first**: without the era there is no common place for the label or the energy symbol.
- **Finer kinds** leave too few cards per group (the Black & White energies are 63 cards, older sets 10 to 30), and the kinds of trainer cards of one era share their frame. Special energies are found without it: 94 % of 63.
- **The label row** gains one card on an exact outline and loses more on a loose one, as small print moves out of its place.
- 5 of 311 photos remain wrong, 3 of them trainer cards taken for energy. If the full training leaves a pattern there, reading the label at its known place, after the era is found, is the next thing to try.

## What the Miror list can and cannot say

From the user's notes in the session of plan 44 (session log `2026-12-29_1347_b9b52c37.md`):

- **Ids of Japanese, Chinese and Korean cards name the western counterpart**, and a few cards may have a placeholder set, as theirs was not in TCGdex yet. The era in the list can therefore be wrong for them. Results are also given for western and Asian cards separately, and where the new model is sure but disagrees with the list, the photo is looked at before it counts as an error. Such corrections apply to the old and the new model alike.
- **Ten cards were corrected** (eight energies are `mee`, not `sve`; Mimikyu V; Plasma Energy). Checked: era, category, type and stage stay the same for all ten, so the numbers above and the saved runs remain valid. `lab/miror/truth.py` is **not** run on this branch, as the version on `main` would bring the wrong labels back.
- **Energy cards are the weak spot of the list and of the training data:** 50 photos, half of them Japanese, and TCGdex does not seem to have the ordinary Sword & Shield energies at all. So Energy is reported per era, and it is checked that fewer false *Energy* answers do not cost real energy cards (none lost in the exploration).

## Phases

### 0. Store the plan
Branch; `docs/plans/45-era-model.md`, `45-prompt.md` (with the notes above), row in `docs/plans/README.md`, pointer in `todo.md`. The user's own uncommitted files stay untouched. Number 45 is free on the branch of plan 44 (checked).

### 1. Measuring script and baseline
- `scripts/official.py`: option `--keep DIR`, which stores the straightened cards and uses them again. `extract --official` takes about 40 min for all cards, `info` alone about 5; every later measurement then needs only the second part. The folder is in the private `examples_miror/`; about 1.5 GB, removed at the end after asking.
- Option `--half tune|test`: every second row of `truth.jsonl`, as in 0.19.1. Limits only on `tune`; `test` once at the end.
- Baseline with version 0.19.1 on both inputs (`extract --official`, plain crop).

### 2. Training (`lab/layouts/eras.py`)
- **Classes:** era and category together, about 35 (`sv/Trainer`), instead of two separate models. Rare classes count as much as before (weight by the root of their number).
- **Features:** `fields.features` scaled to mean 0 and unit spread per card, in one place, so training and use cannot differ.
- **Pictures per card:** the scan, two with another cut (−2 to +2 % per side, slightly skewed), two soft ones (blur, contrast, brightness, noise), two with both. Deterministic, seeded per card. Features are kept in `out/layouts/`, so trying settings takes seconds. About 5 min for all cards (5,000 cards with three pictures took 1 min on the free computer), up to 15 min beside the training of plan 44.
- **Spot check first:** 60 cards per class are enough to see within 2 minutes whether the result is as in the exploration; only then all cards.
- **The held-out scans stay the same 2,440** as for the shipped model, by a stored list: plan 44 adds pictures to the collection, which would change the random choice.
- **Still linear**, least squares in one step, 8-bit weights. `eras.npz` grows by roughly 50 kB (137 kB now), as there are more classes.
- **The average prints `mean-*` stay byte for byte the same**: `extract --official` (`prints.py`) and `fields.fit` compare with them. The script therefore writes only the model part, unless asked for the averages.
- **Settings to choose on the held-out scans and the tuning half:** which pictures, how much the plain scans count (to keep the era on scans), weight decay.
- **Limit:** era on held-out scans at least 98.6 %, category at least as now. If not reached, scans get more weight; if that fails, back to the user.

### 3. Use (`src/card_straightener/fields.py`)
- `_model` and `_answers`: scores per class; the era is that of the best class, its lead is over the best class of another era (`ex` and `ex-e` count as one, as now); the category is that of the same class.
- `SURE` is set again, as the scores have another scale: on scans and the tuning half, so that wrong answers become fewer, not only right ones more. If the era is sure but the category is not, the present behaviour stays (the best one is given); a separate limit only if the numbers ask for it.
- **The second look goes** (`UNCLEAR`, `CROP`, `CLEARER`, its test), unless it still brings something on the tuning half. `recognise` keeps its signature; `info.py`, `rarity.py` and the web page need no change.
- The correction in `info.inspect` that turns *Energy* into *Pokémon* when a stage or a rule mark was found is checked: it stays if it still helps.
- Tests in `tests/python/test_fields.py`: classes and shapes of the model, features do not depend on contrast, a lead only counts other eras, noise has no era.

### 4. Final measurement
- `scripts/official.py --half test` once, then all cards: era, category, type and stage; right, wrong and no answer, gained and lost card by card.
- Held-out scans, by era and category, and `lab/icons/rarity.py test`, as the rarity uses the era.
- `scripts/info_boxes.py check`, and the user's annotated normal photos (`examples_official/`) by eye, as their designs are not listed.
- Custom cards in `examples/`: how often a design is now claimed for them, before and after. A model that is surer on photos must not become surer on fakes and other games.

### 5. Finish
`docs/card-info.md` (*Era and category*: model, quality, *A second look* removed), `lab/layouts/README.md`, the two todo items, `docs/plans/43-official-cards.md` (one line pointing here), version 0.20.0 in its three places, outcome. Then the question how to merge, with "I merge myself" first. Plan 44 is based on `main` (0.19.1), has not changed `fields.py` or `eras.npz`, and will need a version number too: whichever is merged second takes the next one. Its reading of the number uses the era from `info`, so it should profit after a rebase.

## Verification

- `uv run scripts/run_tests.py`, `npm run check`, `tests/e2e/e2e_info.py`, also in a clean clone without private photos.
- `uv run scripts/regression.py check`: `extract` unchanged, as the averages are.
- `extract --official` on the examples gives the same outlines as before (same `mean-*` arrays, compared by checksum).
- Load: plan 44 is training on the same computer. One heavy job at a time, two processes, low priority, free memory checked before.

## Outcome (2026-12-29)

`eras.npz` holds one linear model with a class per era and category, learned from scans that are also shown with other cuts and softer. The second look is gone. How it works: [card-info.md](../card-info.md), *Era and category*.

Share right, 0.19.1 → 0.20.0 ("not sure" counts as not right):

| | Era | Category | Energy type | Stage |
| --- | --- | --- | --- | --- |
| 622 Miror photos after `extract --official` | 77 → 89 % | 63 → 91 % | 33 → 34 % | 41 → 43 % |
| … only the half not used for limits (311) | 76 → 89 % | 61 → 91 % | 30 → 32 % | 35 → 39 % |
| 622 Miror photos, plain crop | 79 → 95 % | 65 → 96 % | 32 → 36 % | 40 → 45 % |
| 2,440 scans not used for learning, always answered | 99.1 → 98.7 % | 94.1 → 99.5 % | | |

- **Fewer wrong answers too**, not only more right ones: after `extract --official` 42 instead of 93 for the era, 27 instead of 183 for the category. Single cards got worse: 20 for the era, 14 for the category.
- **Normal photos** (22 cards annotated by the user, checked by eye): all right for era and category; before, 12 of them were taken for *Energy*.
- **Custom cards** in the examples: no design is claimed for 3 of 41, before for 2. Most copy an official design, so they are still recognised as one; this model does not tell custom from official.
- **Era on scans:** 0.4 points lower, within the agreed 0.5. What is left are mostly twins with nearly the same frame: trainer cards of Base Set and Neo, EX and its first sets.
- **What plain crops do better** is now mostly a matter of the outline: on them the era is right on 95 %, after `extract --official` on 89 %.
- **Different from the plan:**
  - The cuts of the sets up to HeartGold & SoulSilver lie around the edge of the real card, as their scans are cut 1.8 % tighter. Without this Base Set and Gym fell from 21 to 12 of 24 after `extract --official` and were taken for Neo; now 22. This was found after the untouched half had been measured once (era 88, category 91 %), chosen on the tuning half, and measured again.
  - Scans are not given more weight, as it made no difference; nor did cuts up to 3.5 % for all sets or another weight decay.
  - The correction of *Energy* to *Pokémon* in `info.inspect` was removed: it did not apply to a single one of the photos and scans any more.
- `scripts/official.py --keep` keeps the straightened cards, so a change in `info` is now measured on all photos in 2 minutes instead of 40.

## Not in this plan

A neural network for this (the linear model is enough); the kind of trainer or energy card as an answer of this model (Item, Supporter, basic, special …; goes to `todo.md`, as a step of its own after the era is known); recognising the card itself (plan 44); energy type and stage, which profit only as far as the era is right more often.
