# Plan 59: check outlines with the known card designs

Prompt: [59-prompt.md](59-prompt.md). Status: done (2027-01-01). Branch `plan/59-check-outline` from `main`, in the main working directory. Version 0.32.0 → 0.33.0.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Measuring: quick and full run, cut-off photos, baseline
- [x] 2. Choosing between finished outlines
- [x] 3. Cut-off cards: outline beyond the photo
- [x] 4. Hint: known card or possibly custom
- [x] 5. Debug tile, picker layer, settings
- [x] 6. On by default or not; docs, version, outcome

## Context

`info` knows what the designs of official cards look like. `extract` uses this only with `--official` (plan 43), and the learned card finder only with `--card-model` (plan 44). Both are off by default because they make a few cards worse. What is missing is a check that compares the finished outlines and keeps the better one. This is the todo item *Check an outline with the known layouts and icons*. It would also settle *`--card-model` makes a few good outlines worse* and *Switch `--card-model` on by default*.

Goal: `extract` and the picker get better without getting worse for any kind of card, custom ones included.

Decided with the user:

- On by default if the tests pass, and it can be switched off. Otherwise it stays optional.
- It never fails because something is missing: without a model or the design data, `extract` runs as it does today and adds a note that says how to get it.
- Cut-off cards: the outline is completed beyond the photo. The missing strip stays transparent or black; an extra option fills it.
- Custom or known card: a hint in `extract` if the identity model is installed. It never changes the outline.

## What the trial showed (2027-01-01, nothing saved)

Each annotated card was extracted in four ways: normal, `--official`, `--card-model`, both. The rule: take the outline that looks most like a known design, but keep the normal one unless another is at least 0.05 more similar.

| Mean corner error (cards below 1 %) | Examples (39) | Official photos (18) | Miror (10) |
| --- | --- | --- | --- |
| normal | 3.2 % (22) | 14.7 % (5) | 2.1 % (5) |
| `--card-model --official` | 1.4 % (24) | 1.3 % (13) | 0.8 % (8) |
| **chosen by similarity** | **1.4 % (28)** | **1.5 % (13)** | **0.7 % (8)** |
| best of the four | 1.1 % (29) | 0.6 % (16) | 0.4 % (9) |

- **One of 67 cards got more than 0.1 points worse** (9.8 → 10.9 %). One more card, not in the table as its run was incomplete, would get worse with a margin of 0.03 (0.6 → 2.2 %), not with 0.05. The margin was looked at on these same cards, so this is no proof yet.
- Only cards that all four ways found are counted. 4 more cards of the official photos were missed by the normal way.
- **Custom cards keep their outline** because of the tie rule. image08, image10, image13 and image25, which one of the options makes worse today, stay as they are.
- **Icons are no help for choosing:** on most photos none is recognised, even with the right outline. So they are only shown, not used.
- **Structural elements (the user's idea) work, but add nothing to the whole design**, which already contains their lines. Tried on 34 Miror cards with one side of the annotated outline moved, 24 moves per card. Share of moves where the true outline scores higher:

  | Side off by (share of the width) | 1.25 % | 2.5 % | 5 % |
  | --- | --- | --- | --- |
  | whole design, all 34 cards | 92 % | 98 % | 96 % |
  | TRAINER/ENERGY bar alone, 19 cards with one | 70 % | 74 % | 84 % |
  | whole design, the same 19 cards | 92 % | 98 % | 96 % |
  | whole design + bar, the same 19 cards | 92 % | 99 % | 96 % |
  | art window alone, 15 cards with one | 50 % | 67 % | 76 % |

  The bar is still found on 141 of 152 outlines that are 2.5 % off. So it says "this is a Trainer card, roughly here", not exactly where the sides are.
- **The designs do not tell custom from official:** true outlines of custom cards reach 0.09–0.63, of official ones 0.29–0.70. The identity model does better: official cards mostly above 0.72, custom ones below 0.58. Exceptions are image08 and image09 (fan cards with official art) and foto10 (official, 0.44).
- **Cut-off cards fail today.** 8 photos with 5 % of the card's width cut off at the right or bottom: 3–42 % error normally, 3–6 % with both options. The reported missing share was 0–1 % each time, so the cut is not noticed (whether the warning `cutoff` came anyway, as the outline touches the photo's border, was not checked). The true outline is more similar to a design than the one found in all 16 cases (for example 0.66 against 0.18).

## Phases

### 0. Store the plan
`docs/plans/59-check-outline.md`, `59-prompt.md`, README row, pointer in `todo.md`. The user's uncommitted files (`.ai/sessions/`, `todo-new-and-unsorted.md`) stay untouched.

### 1. Measuring
- `scripts/benchmark.py`: `--jobs 2` (two processes at most, as memory is tight), `--quick` with a fixed sample that takes about a minute, and a table per way with "got worse than normal" listed by name.
- `--cut SHARE`: cuts annotated photos and synthetic scenes at one side or at a corner, in memory. The truth stays known.
- **Halves:** limits are set on the tuning halves of `examples_official/` and `examples_miror/` plus half of the examples. The trial already looked at the official photos, so the final numbers come from the Miror annotations it did not reach (about 43) and from new synthetic scenes.
- Baseline of all sets, with times per step.

### 2. Choosing between finished outlines
- **New module `src/card_straightener/check.py`**; `Options.check`, and `check` in `pipeline.STEPS` for the ablation study.
- **Starts per card:** signals and candidates are computed once. `CardHypothesis` (`cards.py`) keeps alternative starts: the normal candidate, the one from `prints.best_by_print`, and the finder's if its model is installed. `with_found` keeps the outline it replaces as an alternative.
- **Comparison:** each start is refined the way its option does it today (`refine_quad`, `refine_by_print`, close reach for the finder), then bend and border snap. `prints.similarity` (about 3 ms) decides. The remaining steps run only for the chosen one.
- **Stop early:** if the normal outline is already clearly like a design, nothing else is tried. First value 0.55: in the trial all normal outlines from 0.52 on were within 1 %, one at 0.50 was 3.8 % off.
- **Ties go to the normal outline;** first margin 0.05. Below a least similarity nothing changes.
- Also tried here, and kept only if better: the overlap (IoU) of the design's lines with the card's edges, as the user suggested.
- **Structural elements where the whole design is unsure:** for ties and weak matches, bar (`bars.find`) and art window (`art.window_support`) are tried as a second opinion, and in phase 3 for cards of which a part is missing. Kept only if they help on the tuning half.
- **Nothing missing may stop it:**
  - *Finder model not installed, or it fails:* the check runs with the other starts. Info note `check_limited` with the command `uv run card-straightener models finder`, as for the other models; once per run in the CLI, not per photo. In the picker, a line in the detection info that leads to *Optional models…*.
  - *Design data (`eras.npz`, `layouts.npz`) missing or unreadable:* they are part of the package, so this means a broken installation. The normal outline is used, with the warning `check_unavailable`, which names the file and says to install the package again. `--official` gets the same treatment, as it would stop with an error today.
- `--official` and `--card-model` keep their present meaning.
- `Decision("checked", …)`, info note `checked` with the similarities, record in the manifest's `steps`.

### 3. Cut-off cards
- **Sign of a cut:** two opposite sides of the card run to the photo's border, and there is no closing side or corner arc there.
- **One side missing:** `complete_side` (`candidates.py`) places it by the card ratio, also outside the photo. `moved_to_print` then corrects it by the design. This works for custom cards too, by the ratio alone.
- **Two neighbouring sides missing:** the ratio does not suffice, so only with a clear match to a design. Otherwise the result stays as now, with a warning.
- `prints.likeness` compares only the visible cells. The limits that reject quads outside the photo (`_valid_quad`, `score_quad`) are relaxed for these candidates only.
- **Minor cuts only:** first limit 15 % of the card. The warning `cutoff` names the completed sides and the missing share.
- **Fill:** `--fill-missing` continues the border into the missing strip with the methods of `bleed.py`, up to about 5 % per side, with the warning `filled`. Off by default.
- The cut-off cards in foto01 and foto08 are looked at by eye. Cards hidden behind another card are not part of this.

### 4. Hint: known card or possibly custom
- `identity.art_input` and the list of known cards on the finished card, only if the model is installed: note `known_card` or `maybe_custom` with the likeness, using the limits `ALIKE` and `UNLIKE` of `identity.py`. Without the model there is no hint, and `check_limited` names the command for it too. The number and language readers are not run.
- A hint only: new sets and cards without a picture also look unknown. Extra time is measured; if it is above 0.2 s, it gets its own option.

### 5. What one can see
Read `docs/ui-style-guide.md` first. Text through `debug.put_text`.

- **Layer and debug tile *known print*** (`layers.draw_print`, `debug.py`), now also with the check: lines of the design that lie on an edge of the card green, those without one red, and the share that matches. Also the expected and the found art window with their IoU, and recognised bars and icons from `info.inspect`, computed only when drawn.
- **Tile *outlines compared*:** every outline tried in its colour with its similarity, the chosen one marked, or why nothing changed.
- **Cut-off cards:** completed sides dashed beyond the photo, filled strips hatched.
- **Picker:** setting *Check with known designs* beside *Official cards only*; part of the presets, and of the detection's cache key. Same path through `cli/webapp.py`, `browser.py` and `src/web/detect/`. Time in the browser is measured.
- **CLI:** `--no-check` if it is on by default, else `--check`.

### 6. Finish
- **On by default only if** the regression check shows no change for the worse, no untouched card gets more than 0.5 points worse, custom cards do not change, and the mean error falls. If only the time in the browser speaks against it, I ask the user.
- `docs/approach.md` (section 1, with a figure), `extraction-methods.md`, `cli.md`, `webapp.md`, `modules.md`; `todo.md`: delete what is solved; `lab/miror/README.md`: the kept straightened cards are outdated.
- Version in its three places, outcome in the plan, proposed message for the squash commit. No merge and no push.

## Main files

`check.py` (new), `pipeline.py` (`detect`, `finish`, `Options`, `STEPS`), `cards.py`, `prints.py`, `candidates.py`, `layers.py`, `debug.py`, `steps.py`, `cli/extract.py`, `cli/webapp.py`, `browser.py`, `src/web/picker/`, `src/web/detect/`, `scripts/benchmark.py`.

## Verification

- `uv run scripts/regression.py check` after phases 2 and 3; with the check off, results are the same as before.
- `scripts/benchmark.py`, quick after each change and complete at the end of a phase: normal, checked and cut-off. Every card that got worse is looked at in the debug image.
- `scripts/official.py` on its sample: era and category recognised by `info` after `extract`, before and after.
- New `tests/python/test_check.py` with synthetic pictures and a fake finder: clear match chosen, tie and weak match change nothing, early stop, missing or failing model, missing and damaged design data (result as without the check, plus the note), one cut side completed, two cut sides without a match left alone, fill only when asked for.
- `uv run scripts/run_tests.py --since HEAD` while working, complete at the end; `e2e_picker.py --synthetic --skip-reconnect`, also in a clean clone without `.models/`.
- Independent light checks run side by side; heavy jobs in at most two processes.

## Not in this plan

Cards hidden behind other cards, grid completion, a network for filling the missing strip, retraining the designs, changes to `info`.

## Outcome

`extract` and the picker compare the outlines by default (`--no-check`, *Check with known designs*). Largest corner error, share of the diagonal; a missed card is not counted:

| Cards | Used for the limits | Normal | With the check | Worse by more than 0.1 points |
| --- | --- | --- | --- | --- |
| Miror, second half (20) | no | 3.1 % | 0.6 % | 0 |
| New synthetic scenes (52) | no | 1.4 % | 0.5 % | 0 |
| Examples (51) | yes | 3.1 % | 1.4 % | 1: foto01 card 1, 4.3 → 5.8 % |
| Miror, first half (34) | yes | 3.8 % | 0.6 % | 0 |
| Photos of official cards (22) | yes | 14.7 %, 4 missed | 1.5 %, 1 missed | 1: 9.8 → 10.9 % |

- **What `info` recognises after `extract`** (57 private photos of official cards, `scripts/official.py`; plain and `--official` measured on 2026-12-29):

  | | Era | Category | Energy type | Stage |
  | --- | --- | --- | --- | --- |
  | plain, before | 26 of 57 | 27 of 57 | 6 of 27 | 7 of 27 |
  | `--official`, before | 53 | 53 | 10 | 15 |
  | with the check | 56 | 56 | 13 | 21 |

- The regression set of 23 confirmed results does not change, with and without the check.
- **Almost as good without the card finder's model** (second half of Miror and synthetic: 0.6 and 0.5 %): the designs alone find the better outline, it only takes their slower search.
- **Found on the way:** the best outline could be spoiled by the later steps. A bend measured where there is none was the most frequent reason; leaving it out made 13 more of the 107 cards better and none worse. That led to the todo item on measuring bends with the designs.
- **One card of the second half showed an error in the code** (swsh11tg-TG09, 0.0 → 0.6 %: taken for cut off, although the side was inside the photo). It was corrected, so this one card is no longer independent; the limits were not changed after the first look at that half.
- **Cut-off cards:** with 5 % cut off one side, 7 of 10 test photos are within 1.3 % (median 0.9 %), 3 stay 3 to 54 % off (foto03 and foto09, which are not recognised as cut off, and the custom card image10). These 10 photos were used while building it. The user saw in a debug picture that a visible side was off as well, so now all four sides move.
- **Time:** 1 to 8 s more per photo on the backend, 3 to 4.5 s in the browser (5–10 → 8–14 s, in Node on a desktop; not measured on a phone). The user decided to keep it on by default in the browser as well: the same as the backend, and not that much more time.

- **Added on the user's wish after the plan:** *Fill missing strip* in the picker's *Output* tab, the same as `--fill-missing` and also for outlines placed by hand. Off by default; part of presets, of the saved points and of what *Continue in* passes on.

Different from the plan: a script of its own, `scripts/outline_ways.py`, instead of more options in `benchmark.py`, as it compares ways card by card. The overlap (IoU), art window and bars are only drawn, as they added nothing to the choice. No figure in `approach.md`; the debug panels show it on real cards.
