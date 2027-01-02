# Plan 60: overlap bug, foto08 and cut-off cards

Prompt: [60-prompt.md](60-prompt.md). Status: done (2027-01-02). Branch `plan/60-overlap` from `main`, in the main working directory. Version 0.33.0 → 0.33.1.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. One exact overlap
- [x] 2. Trial: wider ratio limit (foto08 card 1)
- [x] 3. Cut-off cards: starts from three lines
- [x] 4. Docs, todo, version, outcome

Resume here: nothing open.

## Context

The user wants the bugs in the todo section *Several, framed and covered cards* fixed: first *`candidates.overlap` can miss an overlap*, and the three bugs at the top of the section if they fit. Scope chosen by the user: the overlap fix, the foto08 trial and a search for cut-off cards. Work happens in the main working directory.

### What the probes showed (2027-01-01, nothing saved)

- **Overlap:** `cv2.intersectConvexConvex` is wrong in both directions. On foto08 it gives 0.89 where 0.73 is right, and the limit is 0.85. Using the exact overlap changes the choice of `prefer_single_card` on none of the annotated or regression photos in `examples/`; only 3 of them (foto08, foto11, image24) reach that rule.
- **A second place uses it:** `cutoff.missing_share`. No wrong value was seen on foto08 or on foto03, foto09 and image10 with 5 % cut off, so it is not the cause of the cut-off bug.
- **foto08 card 1:** candidate 128 is 0.6 % off, with similarity 0.40; the normal outline has 0.25, the chosen one 0.37 and is 5.4 % off. It is not compared, as its ratio deviates by 11.6 % and `prints.POOL_RATIO` is 8 %. Cards 2 and 3 have another cause: for card 2 the 1.7 % candidate is compared but stays below `LEAST` (0.31 against 0.35); card 3 has no candidate better than 10 %.
- **foto01 card 4:** no candidate better than 10 %, and even the true outline has only similarity 0.27. Not solvable with the designs.
- **Cut-off cards:** the true outline is more similar to a design than the completed starts, so a good start is missing, not a better comparison. First try of starts from three lines, 5 % cut off:

  | Photo | Now | Starts from three lines |
  | --- | --- | --- |
  | foto09 | 3.3 % | 2.7 % |
  | foto03 | 54 % | no good start (best 11 %) |
  | image10 | 7.8 % | no good start (best 55 %) |

  So the result is open. The try used rough limits for angle, distance to the border and ratio, and these may have rejected good lines.

## Phases

### 0. Store the plan
Branch `plan/60-overlap` from `main`. `docs/plans/60-overlap.md`, `60-prompt.md`, README row, pointer in `todo.md`; commit. The user's untracked files (`.ai/sessions/`, `todo-new-and-unsorted.md`) stay untouched.

### 1. One exact overlap
- Move `clip_convex`, `quad_signed_area` and `overlap` from `cards.py` to `geometry.py`; `cards.py` imports from `candidates.py`, so the other direction would be circular.
- Delete `candidates.overlap`. `candidates.py`, `cards.py`, `prints.py` and `picks.py` import from `geometry.py`.
- `cutoff.missing_share` becomes 1 − `overlap(quad, photo)`.
- Tests: move the overlap test to the new import; add a pair for `prefer_single_card` and a case for `missing_share`, each with quads for which the OpenCV function is wrong (taken from a small search, so that the tests fail on the old code).
- Regression check, then commit.

### 2. Trial: wider ratio limit
- Baseline first: `outline_ways.py --part tune --save before60`.
- Try `POOL_RATIO` 0.12, for the primary card only and for all cards. Kept only if foto08 card 1 improves and no other card gets more than 0.1 points worse. Otherwise reverted, with the numbers in the outcome.

### 3. Cut-off cards
- Find out per photo which limit loses the right lines: for each true visible side, is there a line in `sig.lines`, and which step drops it? If a line is missing altogether, that photo is out of reach here.
- `cutoff.completed` also gets starts from two sides that run to the photo's border and the side opposite the cut (`sig.lines`), closed by `complete_side`. The gates `runs_on`, `outside` and `min_side` stay, and so does the choice by `best_completed`.
- Kept only if the cut-off photos get better on average, none gets more than 0.1 points worse, and uncut cards do not change. Cuts of 5 % and 10 %. Extra time at most about 1 s per photo.
- **Stop:** if the line analysis and one round of adjusted limits do not help foto03 or image10, keep what passes the rule (perhaps only foto09) and write the findings into `todo.md`. No tuning to these three photos. What lines cannot solve is left to the matching with real cards (see *For a later plan*), which is the more promising way for strongly cut or hidden cards.
- If kept: show the new starts in the existing *outlines compared* debug tile and picker layer, if they are not there already through the `cut` outline.

### 4. Finish
- `docs/approach.md` (the overlap note, cut-off cards), `docs/modules.md` if the dependencies change.
- `todo.md`: delete the overlap item; update the items on cut-off cards, foto01/foto08 and partly hidden cards with the findings above. The hidden cards stay open. Add the two items of *For a later plan*.
- Version 0.33.0 → 0.33.1 (`pyproject.toml`, `__init__.py`, `uv.lock`), outcome in the plan, proposed message for the squash commit. No merge and no push.

## For a later plan

The user's ideas from the review of this plan. Here they only go into `todo.md`, each as its own item:

- **Match the photo with the picture of the real card** (`photos` `big`, in *Several, framed and covered cards*):
  - Rough outline → `identity.py` names the most likely card → its picture from a local cache or a download, low resolution may do → matched with the photo, which gives the outline. The design of a frame only has lines; the real picture has many more points to match.
  - It also suits cards that are half hidden or cut off (top/bottom, left/right), as any visible part can be matched and the missing sides follow from it. For custom cards: the most similar real cards, or official ones with the same part of the artwork.
  - To find out first: whether a card is still recognised from a rough or partial outline, and whether matching works on the photos at hand with pictures that are already stored locally. Sources and downloads belong to `../card-data`, with the usage policy checked first; the apps must also work without them.
  - The same idea is in `todo-new-and-unsorted.md`, lines 2 and 4; that file is the user's and is not changed.
- **Annotate cards of which a part is not visible** (`picker`, in *Picker: points and outline*):
  - All four corners are needed today, and placing them for missing sides is guesswork from about 30 % missing.
  - Proposal: mark sides as not visible and place points only on the visible ones. The app suggests the rest from the card ratio, and the evaluation measures only the visible sides.
  - Needed before the hidden cards in foto01 can be measured, so it comes before work on them.

## Outcome

**Phase 1, overlap.** `geometry.overlap` is the only one now. `cv2.intersectConvexConvex` was wrong for 8 of some 35 000 random pairs of outlines with nearly shared sides, for example 0.50 where 1.00 is right, so that a pair of cards stayed the winner (now a test). For a card against the photo's frame (`cutoff.missing_share`) it was right in about 115 000 tries: that change only removes the unsafe function. The 23 confirmed results and the card counts (42 of 42 photos) do not change.

**Phase 2, wider ratio limit.** `POOL_RATIO` 0.08 → 0.12 for all cards. On the 105 cards used for the limits none got worse; foto08 card 1 5.4 → 4.5 %, foto11 card 3 0.9 → 0.7 %. The 0.6 % outline of foto08 is still not taken, as the print search moves on from it.

**Phase 3, cut-off cards.** Every visible side had a line in all photos looked at; the first try had dropped weak ones (foto03's top edge: a line over 11 % of the side, rank 102). With them, good starts are found for foto03 (54 → 1.4 %) and image10 (7.8 → 3.5 %) too. But three whole cards were then taken for cut off (18 to 57 % off), all with a weak match to a design. So such an outline needs a similarity of 0.42 and has to beat all others clearly. So none of the three photos that the todo item named gets better in the end: foto03 and image10 do not reach 0.42, and for foto09 (3.3 %, possible: 0.9 %) the print search finds an outline with 0.65 before, which ends the search. Other cut-off cards do get better:

Largest corner error with phases 2 and 3, before → after. *Worse* and *better*: by more than 0.1 points.

| Cards | Cut off | Mean error | Better | Worse |
| --- | --- | --- | --- | --- |
| Used for the limits (105 uncut, 76 cut) | – | 1.2 % → 1.2 % | 2 | 0 |
|  | 5 % | 5.5 % → 5.0 % | 5 | 1: bw7-149, 3.7 → 6.4 % |
|  | 10 % | 8.3 % → 6.3 % | 11 | 1: foto06, 24.2 → 24.4 % |
| Not used: Miror, second half (20) | – | 0.6 % → 0.6 % | 0 | 0 |
|  | 5 % | 3.7 % → 3.4 % | 1 | 0 |
|  | 10 % | 6.6 % → 5.0 % | 7 | 3: sm2-78, 4.1 → 6.5 %; two by 0.1 and 0.2 points |
| Not used: synthetic scenes (52) | – | 0.5 % → 0.5 % | 0 | 0 |
|  | 5 % | 2.3 % → 2.0 % | 3 | 1: 3.6 → 4.1 % |
|  | 10 % | 3.7 % → 3.2 % | 5 | 0 |

**Different from the plan:**

- The plan's rule was that no cut-off card gets more than 0.1 points worse. That is not met: 6 do, mostly ones that were several percent off before. Only bw7-149 comes from the new search, the others from the wider ratio limit. Uncut cards keep the rule. The user decided to keep both changes (2027-01-02): it is fine if it gets better overall.
- Both trials were measured together with cut-off cards, so phase 2 alone has no numbers for these.

**Time:** the lines take 0.1 to 0.3 s, moving a start to the print about 0.7 s. So only the best start is moved; with three, 3 of 30 cards more got better, for 1.5 to 2.8 s. It only runs if no outline is clearly like a design by then.

**Added on the user's wish:** one OpenBLAS thread in the scripts that run the pipeline (`scripts/few_threads.py`, `--threads default` for a complete check).

## Main files

`src/card_straightener/geometry.py`, `candidates.py`, `cards.py`, `cutoff.py`, `prints.py`, `picks.py`; `tests/python/test_cards.py`, `test_candidates.py`, `test_check.py`.

## Verification

- While working: `uv run scripts/run_tests.py --since HEAD`; at the end the complete `uv run scripts/run_tests.py`.
- `scripts/regression.py check` after each phase, split with `--only` into two halves that run side by side. Expected: 0 changed.
- `scripts/cards.py --no-save` after phase 1: the same card counts, no extra card on single photos.
- `scripts/outline_ways.py --quick` after each change; at the end of phases 2 and 3 `--part tune --against before60`, in phase 3 also `--cut 0.05` and `--cut 0.1` against a baseline of the same cut. The `test` part once at the end.
- The picker's browser check (`e2e_picker.py --synthetic --skip-reconnect`) only if a layer or panel changes.
- At most two heavy processes at a time, as memory is tight (about 3 GB free). `outline_ways.py` already uses two, so nothing heavy runs beside it.
