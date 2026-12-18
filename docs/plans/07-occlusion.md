# Plan 07: occlusion mask

Prompt: [07-prompt.md](07-prompt.md). Result: `--occlusion` for `extract_card.py` and `serve_picker.py`, described in [../occlusion.md](../occlusion.md). Later items: [todo.md](todo.md#07--occlusion-mask-07-occlusionmd).

## Context

Fingers, card stands (3D-printed, solid or clear acrylic) and similar objects often cover part of the card in listing photos. Before this, the pipeline noticed them only indirectly: a corner got the verdict `hidden`, or a side had weak edge support. The goal is an explicit **occlusion mask**: everything in front of the card, shown like the `fit` check. It is a debug and detection output of the Python pipeline (an opt-in CLI flag, a debug-grid tile, a mask file) and a layer in the picker. Reference photos: image01, image13 and image14 (clear stands), image04 (a 3D-printed stand over art and text), image15 (fingers at BL and TR). image25 must give no mask: its corners are cut off by the photo frame.

Scope: the mask is diagnostic only. It changes neither the outline nor the output.

## Approach (as planned)

A new module `occlusion.py`, run as the last step of `process()` when `Options.occlusion` is set and the input is not flat. It works in card space (the de-bent card with a wide context margin):

1. rectify with context; ignore pixels from outside the photo;
2. a robust model of the border strip's colour, overall and per side;
3. crossings along the outline: deviant strip, colour continuing outward or the card edge missing;
4. optional depth: residual against a plane fitted over the card;
5. growth into the card with GrabCut around each crossing;
6. clean-up: components that touch a crossing and are not tiny;
7. the mask back to the photo through `OutlineModel.to_photo`.

Outputs:
- the `Occlusion` result with an `occluded` note and `metrics.occlusion`;
- `<name>_occlusion.png` (card space) and `occlusion.png` (photo, with `--debug`);
- debug tile `1d`;
- a picker layer, with the layer order changed so `depth` comes before `fit`;
- the synthetic occluders recorded as ground truth, with an occlusion score in `benchmark.py`;
- tests and docs.

## Outcome: deviations from the plan (2026-12-18)

- **No global border model.** Thresholds scaled by the spread of the border strip were far too high on holo borders and on borderless painted cards (38 to 110 ΔE). Replaced by local comparisons along the outline: the strip colour against its neighbours (±12 % of the width) or its side, whichever is closer.
- **Crossing rule.** "Deviant strip" alone also caught glare and art at the edge, and "colour continues outward" alone missed ribbed or shaded stands (image04: lit legs inside, shadowed outside). The final rule needs both sides of the outline to change at the same place: the inside is foreign, and the outside differs from the outside nearby, continues the inside, or is nearer in depth.
  - A second kind of crossing covers a stand bar along a whole side, which has no clean neighbours. There the card edge vanishes (same hue, lightness at half weight) over at least half the card width, in a colour that is not the card's usual strip colour.
  - Shorter runs and full-weight lightness caused false positives on silver borders against grey backgrounds (image03, 13, 21, 24).
  - A tested "edges crossing the outline at a steep angle" cue for clear stands found nothing and was removed.
- **Beyond the outline (user's suggestion).** Occluders often hide the real card edge, so the detected outline stops at them. image15's fingers lie mostly beyond it.
  - A second GrabCut per crossing separates occluder from background in a ring of 6 % of the width outside the outline.
  - With depth, nearer-than-card pixels in that ring that continue into the card are added.
  - The ring is narrow on purpose: an occluder need not reach the photo border (another card, a coin half on the card).
  - Regions report `beyond` (area outside the outline) and `reach` (depth into the card).
- **Keep rule.** Art or foil reaching the card edge produced small regions inside the strip. A region must be nearer in depth, reach 6 % of the width into the card, or cross the outline over 20 % of the width. This also dropped the one partial hit on a clear stand (image13).
- **Speed.** Crossings with overlapping windows share one GrabCut run, and GrabCut works at half resolution: on average 0.3 s per photo (at most 1.5 s), down from up to 5 s.
- **Layer order (user's decision during the work).** `… fit, occlusion`: the detection layers end with `fit`, and the occlusion mask, a check of that result, is drawn on top. The plan had it under `fit`. Later in the session the Layers panel got group headings (*Signals*: edges, lines, foreground, contours, depth; *Outline*: candidates, refined; *Masks*: fit, occlusion; `LAYER_GROUPS` in `layers.py`), the list follows that order, and the photo is the first layer: on and opaque by default, with an opacity slider to dim it against the other layers.
- **Docs.** A reference page [../occlusion.md](../occlusion.md) in the style of `outline.md`, with two figures (`occlusion-crossings.svg`, `occlusion-growth.svg`).

Results:
- **Without depth:** both stand legs of image04 and the BL finger of image15.
- **With depth:** also the TR thumb of image15 and the parts beyond the outline.
- **Not found:** the clear acrylic stands (image01, 13, 14).
- **No regions:** image25 and the 20 other photos.
- **Regression check:** unchanged.
- **Synthetic scenes** (48, 21 with an occluder):
  - fingers found (3 of 4 at 99 % of their area), precision 84 %;
  - stand bars missed, since they usually end a few pixels below the card edge;
  - 3 of 27 clean scenes with a small false region.

Tests: `tests/test_occlusion.py` (a finger over the edge is found with recall > 60 % and < 1 % false area; a clean card and a card cut off by the frame give nothing; off by default; the card mask follows the output margin) and a layer-order test in `tests/test_picker_bridge.py`.
