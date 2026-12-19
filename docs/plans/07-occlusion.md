# Plan 07: occlusion mask

Prompt: [07-prompt.md](07-prompt.md). Result: `--occlusion` for `extract_card.py` and `serve_picker.py`, described in [../occlusion.md](../occlusion.md); clear stands from their edges since [07b](#extension-07b-edge-crossings-2026-12-19). Later items: [todo.md](todo.md#07--occlusion-mask-07-occlusionmd).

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

## Extension 07b: edge crossings (2026-12-19)

Prompt: the second part of [07-prompt.md](07-prompt.md#extension-07b-edge-crossings). The colour crossings missed the clear acrylic stands (image01, image13, image14). In colour Canny, though, their hooks and feet are lines that cross the card's bottom edge at a slant and continue on both sides. The user's idea: take the fit outline as given and look for edge shapes that cross it at an unnatural angle. Models were to be researched, but only noted for later (see [todo.md](todo.md#07--occlusion-mask-07-occlusionmd)).

Plan:
- a wider perspective-corrected canvas (50 % context instead of 15 %), so the stands appear as whole objects;
- colour Canny with the edges along the outline removed;
- connected chains that cross the outline at ≥ 30° and reach a few percent of the width into the card and out of it;
- chains followed outward to close shapes;
- pairs of chains as the two flanks of an occluder;
- the enclosed shape as the mask, without GrabCut.

Outcome and deviations:

- **No wider canvas (measured).** With 15 % and 50 % context, all 26 photos gave the same crossings at the same places, while 50 % took twice as long. Every decision falls within about 6 % of the width of the outline, and image01's photo ends 30 px below the card anyway. So the edge cue reuses the existing canvas. Following the chains outward was dropped for the same reason.
- **Stands are smaller and wider than planned.** The hooks or feet rise only 2–6 % of the width into the card (the inside threshold became 0.8 % instead of 2.5 %). The two hooks of one stand are 42–47 % of the width apart, not ≤ 30 %.
- **The lip decides wide pairs.** Measured per chain, edge density and the change of direction across the outline did not separate stands from background lines that happen to meet a striped holo border (image05's wooden planks). The stand's lip does: an edge along the outline that runs between the two hooks and not beside them.
  - Lip scores: image01 0.66, image13 0.6, image05 0.10, image04 0.19 (its legs are found by colour anyway).
  - A lip may not be higher than the hooks, and both hooks must be on the same side.
  - A lip within 1 % of the outline needs a score of 0.5, since it could be the card's own edge under a slightly wrong outline.
  - The best lips are taken first, and a pair inside an accepted stand is ignored. A printed box border between image13's hooks otherwise made a lip of its own.
- **Narrow pairs.** Each hook or foot shows both flanks, 1–8 % of the width apart. The area between them is added, so image13's hooks are marked up to the rarity stars.
- **Joining across the card's edge.** Removing the card's edge, and its blur, cuts a crossing line in two right at the outline (image14, the synthetic test). An inside and an outside piece whose ends meet in line are joined.
- **Safeguards from the synthetic scenes.** The edge cue first lowered the synthetic precision from 84 % to 77 %. The cases and fixes:
  - stripes behind the card: five or more crossings close together are a texture;
  - art breaking through the border where the outline is off: the card's own edge must run along the outline beside a crossing;
  - a lip deeper than the hooks: rejected by the height rule above;
  - colour fragments merged into an edge shape: their contact with the outline no longer counts, only the edge shape's own.

  Afterwards the precision was back at 84 %.
- **Result fields.** Regions report `cues` (`colour`, `edges`). Tile 1d and the picker layer draw the edge crossings in orange. The tile's colour key moved to its bottom, since the title was cut.

Results:
- **image01:** the strip under the lip between the feet (0.7 %, edges only).
- **image13:** both hooks up to the rarity stars and the strip between them (0.5 %).
- **image04:** the legs, now also with edge crossings.
- **image15:** the BL finger, unchanged.
- **image14:** still missed. Its hooks cross the outline, but its card has a printed line along the whole bottom where the lip would be.
- **Other photos:** no new region on the other 21 photos.
- **Time:** +0.12 s per photo on average, at most +0.3 s.
- **Regression check:** unchanged.
- **Synthetic scenes:** unchanged (recall 14 %, precision 84 %, false area 0.10 %). The synthetic stands are opaque bars.

Tests: a clear stand (outline only, almost no tint) is found from its edges with recall > 50 %, and background stripes meeting a striped card border give nothing.

## Extension 07c: models (2026-12-19)

Prompt: the third part of [07-prompt.md](07-prompt.md#extension-07c-models). Investigate the lightweight models from the todo list; integrate one only if it brings a substantial gain. Precision counts most.

**Ground truth.** The 10 occluders of image01, 04, 13, 14 and 15 were traced by hand as polygons in card space, with an ignore band at the card's edge and over the stand lips (where the truth is unclear). The other 21 photos count as clean. Scores: objects found (≥ 30 % of an occluder's area), area recall, false area, and clean photos with any region. Baseline (no options): 7 of 10, 64 % area, 0 clean photos with a region. image14's two hooks and image15's TR finger (found with `--depth`) were missed.

**Candidates tried** (all ONNX on CPU through onnxruntime or OpenCV DNN, on the 780 × 1018 px canvas):

| model | licence | size | time | result |
| --- | --- | --- | --- | --- |
| TEED (edges) | MIT | 0.25 MB | 0.7 s full canvas, ~0.5 s on the band | clean object outlines, thin lines |
| PiDiNet (edges) | MIT text, but "research purpose; commercial use: contact the authors" | 3 MB | 1.7 s | the cleanest maps, but lines 4–6 px wide |
| DexiNed (edges, OpenCV zoo) | MIT | 47 MB | 1.9 s | wide lines; needs OpenCV DNN |
| MobileSAM (segmenter) | Apache-2.0 | 45 MB | 1.1 s + 0.2 s | see below |
| EfficientSAM-Ti (OpenCV zoo) | Apache-2.0 | 48 MB | 2.3 s | see below |
| SlimSAM-77, int8 | Apache-2.0 | 14 MB | 4.9 s | points only; many false gaps |
| EdgeSAM | S-Lab (non-commercial) | 38 MB | 1.3 s | reference only |

Not tried: MediaPipe hands (the fingers are found by colour; the palm detector needs a visible palm), U²-Net-p saliency (no way to tell card from occluder).

Findings:

- **Learned edges instead of Canny change nothing.** TEED thinned to 1 px gave the same 7 objects; PiDiNet and DexiNed thinned lost the stands (their thick lines merge the lip with the card's edge). Canny masked by any learned map gave the same as Canny. The bottleneck is the keep rule: image14's hooks are found as edge pairs, but they reach only 11 px into the card (`MIN_REACH` is 36 px) and have no lip for the contact length.
- **Loosening the keep rule for edge shapes** finds image14's hooks. With plain Canny it adds a false region on image05 (holo) and three small ones on the synthetic scenes; with Canny masked by TEED or PiDiNet, image05 stays clean. The synthetic ones are printed art breaking through the frame (Mimikyu's tail over a GX border): a learned detector rightly calls that an object edge. What separates them is how far the flanks reach out of the card: 13–17 px for the art (it ends just past a slightly wrong outline), 23 px or more for real hooks. Hence `EDGE_FAR_OUT` = 0.033.
- **Promptable segmenters, prompted with the card's box,** find all 10 occluders (MobileSAM 89 %, EfficientSAM 96 % of the area). But 8–9 of the 21 clean photos lose some card (1 % on average). SAM treats a card's border as an object of its own: on image16 (black border) and image03 (silver border) it returns only the inner card, and the border looks occluded. Keeping only gaps that a crossing or an edge chain supports still leaves image16 at 11–13 %. Not reliable enough on their own.
- **Segmenters as refiners** of regions the detector found (a point inside the region, negative points on the clean card nearby, the segment accepted only if it covers ≥ 60 % of the region and grows at most 4×): MobileSAM improved only image14 (33 % → 85 % of the hooks' area) and changed nothing else; EfficientSAM's segments never passed. +1.1 s for one photo: parked in todo.
- **A "possible" level (grey in the mask)** for candidates the keep rule rejects: without the edge model it would add image14's hooks, but also grey areas on 4 of the 21 clean photos (holo cards image05, 06, 10 and image25, 0.1–0.7 % of the card). With the edge model it adds no recall, only those false areas. Not built.
- **Ensemble with a final decision:** the detector already is one (colour crossings, edge crossings, depth, now TEED, with a rule-based keep decision). A learned decision would need far more than 10 labelled occluders.

Implemented: `--edge-model` (`extract_card.py`, `serve_picker.py`, `benchmark.py`; `Options.edge_model`). The model is registered as `edges` in `models.py` (`download_models.py edges`, pinned revision, SHA-256 checked); `edge_model.py` runs TEED on the four strips around the outline. In `occlusion.py`: Canny edges count only near TEED edges, and with the model a shape from edge crossings alone is kept from `MIN_EDGE_AREA` without the reach / contact test if two flanks reach `EDGE_FAR_OUT` out (colour fragments attached to it still need the normal test, or are dropped). `Occlusion.to_json` reports `edge_model`; a missing model gives an `edge-model` note. Small regions print with two decimals.

Results (against the traced outlines):

| options | objects | area | clean photos with a region |
| --- | --- | --- | --- |
| none | 7 / 10 | 64 % | 0 |
| `--depth` | 8 | 67 % | 0 |
| `--edge-model` | 9 | 76 % | 0 |
| both | 10 | 79 % | 0 |

- image14: both hooks (0.08 % + 0.03 %). image13: the strip between the hooks now reaches the stand's front plate (1.9 %; about 8 px higher than traced).
- Synthetic scenes with `--edge-model`: one scene's false area shrinks (SM8_149_00, precision 79 % → 88 %); nothing else changes.
- Time: about +0.5 s per photo with the model. Tests: small hooks without a lip are found only with the model (skipped if it is not installed); a missing model gives the note. Regression check unchanged.

