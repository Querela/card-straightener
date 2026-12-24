# Plan 27: debug images and layers for the outline adjustments and candidate decisions

Prompt: [27-prompt.md](27-prompt.md) (the todo.md section "Debug images and layers for the steps that have none"). Status: **done**. Branch: `plan/27-step-layers` from `main`, main working directory.

## Progress

- [x] 0. Branch; plan stored (`docs/plans/27-step-layers.md`, `27-prompt.md`, README row "in progress", pointer in todo.md), committed
- [x] 1. Records of the steps (`steps.py`), no change in results
- [x] 2. Border snap: layer and `steps.jpg` panel
- [x] 3. Level / content align: layer and panel
- [x] 4. Corner anchor and glare: layers and panels
- [x] 5. Candidate decisions: layer and panel
- [x] 6. Docs, version 0.4.0, outcome, todo; then ask how to merge ("I merge myself" first)

**Resume here:** done; the merge is up to the user.

## Context

The photo-space steps can be looked at (signals, candidates, cards, refinement, fit, occlusion). The steps that adjust the outline on the rectified card, and the rules that swap one candidate for another, only leave a warning, a number or a source name. Border snap in particular changes the outline and is hard to follow. Their intermediate data is thrown away, so each step first needs a record on the `Result`.

Outcome: for every photo one can see what each step measured, what it did, and **why it did nothing**. The detected outline itself does not change.

Decisions (user's answers): all five steps; picker drawings mapped back onto the photo as ordinary layers; `--debug` writes one new file `steps.jpg`, the grid stays as it is; main working directory.

## Design

### Records (new `src/card_straightener/steps.py`, plain dataclasses)

Every card-space record keeps its **frame**: the quad and bend the step worked with. Later steps change both, so drawing with the final outline would put the lines in the wrong place. `Frame.to_photo(pts)` uses `OutlineModel(quad, size, bend, radius).to_photo` (`outline.py`), the mapping the output uses, bend included.

| Record | Content |
| --- | --- |
| `SnapRecord` | frame; offsets and the 4 edge profiles; inner peaks per side; border width (or none); outer peaks per side with `runs_on` (rejected: the line continues past the corners); proposals; ratio limit, ratio deviation before / after; chosen sides; result quad; reason when nothing moved |
| `LevelRecord` | frame; weak / strong side and their support; inner lines before; top / bottom skew before and after; angle; result quad; reason |
| `AlignRecord` | frame; inner lines (segments, angles); mean, top and bottom skew; strict or not; rotation applied; result quad; reason |
| `AnchorRecord` | frame (bend before); bend after; the summed `Anchor`s; per corner the best template position (points, arc, line and gain scores) and why it was not used |
| `Decision` | rule (`complete`, `promote_outer`, `single_card`, `inner_card`), the candidate before (`before: Candidate`), the side for a completion |

- `Result.steps: Steps` (snap, level, align, anchor; each `None` when the step did not run: flat, given, `Options.skip`, `align=edges`). `finish` fills it.
- The step functions in `pipeline.py` (`snap_to_border`, `level_weak_side`, `align_to_content`, `anchor_to_corners`) and `corners.corner_anchors` get an optional `record` argument that they fill, as `find_cards` does with `mask_rounds`. Return values stay the same, so callers and tests are untouched.
- `bend_and_snap` can run twice (the ratio referee's alternative). Keep the record of the run that was used, and note in it when the referee was undone.
- `analysis.content_skew`: split off `content_lines(card) -> (segments, angles)`; `content_skew` calls it and returns the same dict. No arrays go into it, because it ends up in `metrics["content"]`.
- `analysis.lighting_metrics`: split off `glare_mask(card)`; same threshold, same `glare_frac`. The mask is computed when drawn, not stored.
- `Candidate.decisions: list[Decision]`, set in `generate_candidates` (completion) and the three `prefer_* / promote_outer` functions, next to the existing `terms` marks. Not in `terms`: the legend turns those into numbers. `cards.outer_of` works on copies and returns only an index, so for further cards the promotion goes on a new `CardHypothesis.decisions`. The chain (e.g. completed, then promoted) follows `before.decisions`.
- `Result.to_json` gets a compact `steps` entry without profiles and segments: border width, moved sides, angles, reasons, decision rules. It makes photos where a step acted easy to find in a manifest.

### Picker layers (`layers.py`, drawn with `Canvas`)

Common colours: outline before the step yellow, after it green, rejected red or grey, evidence cyan. Each layer has a short status text at the top, as *cards* has. Text only through `Canvas.text`.

| Layer | Group | Shows |
| --- | --- | --- |
| `decisions` | outline | replaced outline(s) yellow, chosen one green, labels with rule and both scores; a completed side dashed. Only when the shown card has a decision |
| `border snap` | adjustments (new) | a heat strip along each side: edge strength per offset (−6 % to +8 % of the width); the expected border line; proposals; lines rejected because they run on; the moved sides with "+N px" |
| `align` | adjustments | the inner lines coloured by angle, labels with top / bottom / mean skew, the outline before and after levelling and rotation |
| `corner anchor` | adjustments | the side ends before and after, the rounded template where it was found, "TL +6 px", arc and gain scores |
| `glare` | masks | clipped highlights as a filled mask, with the percentage |

- An adjustment layer is listed whenever its step ran, also when nothing changed: the status text then gives the reason ("border width unclear: 1 side shows the inner line").
- Grouping (confirmed by the user), in list and drawing order: *Signals* unchanged; *Outline*: candidates, decisions, cards, refined (how the outline was found in the photo); *Adjustments* (new): border snap, align, corner anchor (what was changed afterwards on the straightened card); *Masks*: fit, glare, occlusion. `glare` lies above `fit`, whose white card area would hide it.
- Web: only the group title "Adjustments" in `GROUP_TITLES` and the flat-picture note (`src/web/picker/layers.js`). `LAYER_INFO` texts come with the hint. The bridge and the browser detection both use `render_layer`, so nothing else changes there.

### `steps.jpg` (`debug.steps_image`, written by `cli/extract.py` beside `edge_grid.jpg`)

One panel per step that ran, large enough to read, in the step's own card frame (rectified again when drawing):

- **Border snap:** the card with the offsets marked, and 4 plots (top, right, bottom, left) of edge strength over offset, with the search windows, thresholds (0.8 inner, 0.5 outer), border width, peaks and the chosen move.
- **Align:** the card with its inner lines before, and again after the final outline.
- **Corner anchor:** four corner crops, outline before and after plus the found template.
- **Glare:** the card with the mask.
- **Decisions:** the *decisions* layer over the dimmed photo, as `cards_image` does for *cards* (share that blending code).

`None` for flat and given inputs where no step ran.

## Files

- New: `src/card_straightener/steps.py`, `tests/python/test_steps.py`
- Changed: `pipeline.py`, `corners.py`, `candidates.py`, `cards.py`, `analysis.py`, `layers.py`, `debug.py`, `cli/extract.py` (all in `src/card_straightener/`), `src/web/picker/layers.js`
- Tests with a fixed group list or order: `tests/python/test_picker_bridge.py` (`test_layer_order_follows_groups`), `tests/e2e/e2e_picker.py` (group titles)
- Docs: `README.md` (debug files, Layers tab, module list), `docs/approach.md` (sections on the steps and *Review*), `docs/plans/README.md`, `docs/plans/todo.md`; version in `pyproject.toml`, `__init__.py`, `uv.lock`

## Verification

- **Results unchanged:** before phase 1, write a manifest of all example photos with `extract examples --cards all`; after each phase compare quads, bends, warnings and metrics (without timings and the new `steps`): must be identical. `uv run scripts/regression.py check` must pass as well (23 photos, about 2 minutes going by the 4–5 s per photo when they were recorded).
- **Unit tests** (`test_steps.py`): `content_skew` and `glare_frac` agree with the split-off functions; a frame maps the card corners back onto its quad; a synthetic card with one side placed on the inner border line gives a snap record with that side chosen; a no-change case has a reason; each of the four rules leaves a `Decision` with the right `before`; every listed layer renders; `to_json` is serialisable; flat and given inputs have no adjustment layers.
- **By eye**, crops of the layers and `steps.jpg`. Photos whose stored results triggered the step: border snap image02, 10, 24, 25, 26; corner anchor image01, 05, 08; align image08; completion image25; glare image01, 16, 22, 23, 26. For levelling, `promote_outer`, `single_card` and `inner_card`, find photos in the new manifest's `steps` entry; if a rule never fires there, use a synthetic case and say so in the outcome.
- **Suites:** `uv run python scripts/run_tests.py`, `npm run check`, `uv run --group e2e tests/e2e/e2e_picker.py --skip-reconnect` and `tests/e2e/e2e_detect.py`. New e2e check: *border snap* is listed under *Adjustments* and loads (waiting for the row, not reading right after the click).
- Look at the new layers once in the running picker on image02.

## Out of scope

- Pictures for the flat check and the pose (a yes/no and a few numbers).
- Card-space layers in the Output / Edges tabs, new tiles in `grid.jpg`.
- Any change to thresholds or behaviour of the steps. Problems the pictures reveal go to `todo.md`.

## Outcome

- Built as planned: `Result.steps` (`steps.py`), `Candidate.decisions`, five picker layers, the group *Adjustments*, `steps.jpg`, a compact `steps` entry in the manifest. Version 0.4.0.
- **Results unchanged:** all example photos with every card (82 rows: quads, bends, warnings, metrics, candidate order) are identical to `main` apart from the version number; the regression guard passes (23 photos, worst deviation 0.01 px).
- Every step and every rule acts on at least one real photo, so nothing had to be judged on synthetic cards only: snap image02, 10, 24, 25; level foto01 (card 4), foto03; align foto01 (card 4), foto08 (card 3), image08; anchor image01, 05, 08, 27, 28; `complete` foto08, image25; `promote_outer` image02, 13; `single_card` foto11, image24; `inner_card` foto06, 07, 10.
- One drawing function per step serves both the layer and the panel (`layers.View` maps card coordinates onto the photo or onto the rectified card), so the two cannot differ.
- Differences from the plan: `Decision` lives in `candidates.py` (next to `Candidate`, which it refers to) and also keeps the chosen quad; the *align* panel shows the inner lines of the final card always, not only when something was turned; `steps.jpg` places its panels in rows. A wide edge gives several neighbouring peaks in the snap's profile; the pictures show one per 4 px (`SnapRecord.outer_edges`), the record keeps all.
- The ported functions of `candidates.py` changed only in this bookkeeping: the hashes of `lab/port-eval` were refreshed, the JS port is unchanged.
- What the pictures showed about the pipeline itself is in [todo.md](todo.md) (27).
