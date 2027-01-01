# Occlusion mask: what covers the card

Fingers, card stands and similar objects often cover part of the card in listing photos. With `--occlusion`, the pipeline marks them: a mask of everything in front of the card, shown like the fit check (tile 1b). The mask is diagnostic only. It changes neither the outline nor the output. The figures are schematic; they are drawn by [scripts/doc_figures.py](../scripts/doc_figures.py). The code is in [src/card_straightener/occlusion.py](../src/card_straightener/occlusion.py); the models that were compared for the edges are in [plan 07](plans/07-occlusion.md). For the detection steps before this, see [approach.md](approach.md).

```bash
uv run card-straightener extract examples/image15.jpg --occlusion --depth --debug
uv run card-straightener webapp --occlusion --depth   # adds the "occlusion" layer on top of "fit"
```

Outputs:

- `<output>/<name>_occlusion.png`: the mask aligned with the card image (same size and margin; white = covered). Only written when something is found; an older file of the same name is removed otherwise.
- `manifest.jsonl` / `analysis.json`: `metrics.occlusion` with the regions (name, covered `fraction` of the card, `beyond` the outline, `reach` into the card, photo `bbox`, `depth` confirmed, `cues`: found by `colour`, `edges` or both), and an `occluded` note such as "something covers the card at bottom-left corner (1.6%, continues beyond the outline)".
- With `--debug`: tile **1d** (the fit check with covered parts magenta, the colour crossings yellow and the edge crossings orange) and `occlusion.png`, the mask in photo coordinates.
- Picker: the `occlusion` layer (magenta, colour crossings yellow, edge crossings orange), the last in the list and so drawn on top. The detection layers end with `fit` (the final outline), and the mask is a check of that result.

`--depth` makes it more reliable (fingers and stands are nearer than the card), but it also works without.

## The one assumption: an occluder crosses the outline

The detector looks only for things that cross the card's outline: a finger holding the card, a stand in front of its lower edge, another card or a coin lying partly on it. They need not reach the photo border. Something lying entirely inside the card looks like printed art, so it is not reported (see [Limits](#limits)). This assumption is what keeps card art from being flagged.

## Card space

Everything is computed on the de-bent card at 600 px width with a context margin of 15 % of the width around it (`warp.rectify` with the result's quad and bend). There the outline is a fixed rounded rectangle, and the strip just inside it is the printed border. Pixels that come from outside the photo are ignored: a card cut off by the photo frame (image25) is not occluded.

## Crossings

![A crossing changes both sides of the outline; glare and a changing background only one](img/occlusion-crossings.svg)

Every 4 px along the outline, two short profiles along its normal give a median colour (Lab): inside (3 to 18 px, the border strip) and outside (3 to 10 px). A point is a **crossing** when both sides change at the same place:

- **inside is foreign**: its colour is more than 12 Lab units from what is usual nearby, which is the median of its neighbours along the outline (±12 % of the width) or of its whole side, whichever is closer. An occluder covers only part of either.
- and **the outside changes too**: it differs from the outside nearby (> 8), or it continues the inside (the card's edge vanishes, < 10), or the depth map says either side is nearer than the card.

Glare changes only the inside; a background that changes behind the card only the outside. Neither is a crossing. A stand bar covering a whole side has no clean neighbours, so it is caught differently. There the card's edge vanishes (same hue inside and outside; lightness counts half, since the bar is often lit differently) over at least half the card width, in a colour whose hue or saturation is not the card's usual strip colour. The length requirement matters: a dark card on a dark background of a similar hue gives the same signal in short stretches.

## Edge crossings: clear stands

![Edges that cross the outline at a slant; a stand's hooks between two of them](img/occlusion-edges.svg)

Clear acrylic stands hardly change the colours, so the crossings above miss them. But they form visible shapes: in colour Canny, a stand's hooks or feet are lines that cross the card's bottom edge at a slant and continue on both sides of it. The same card space is used (a wider context of 50 % of the width was tried and found the same crossings at twice the cost: everything is decided within a few percent of the width of the outline).

1. **Edges across the outline.** Colour Canny (`signals.color_gradients` + `canny_from_gradients`) in a band of 6 % of the width around the outline. Edge pixels running along the outline (within 25°) are removed first: the card's own edge, a sleeve, the stand's base, the card's frame lines. This also splits the T-junctions where a slanted line meets the card's edge.
2. **Crossing chains.** A connected edge that reaches at least 0.8 % of the width into the card and 2 % out of it, crossing the outline at 30° or more. Printed lines and holo texture end at the card's edge, and background lines end where the card covers them. Only something in front of the card continues over it. The card's edge and its blur often interrupt the line right at the outline, so an inside and an outside piece whose ends meet there in line are joined.
3. **Sanity checks.** The card's own edge must run along the outline (within 3 px) on at least one side of a crossing. Otherwise the outline is off there, and printed art that reaches the card's edge seems to cross it. Five or more crossings within ±12 % of the width are a texture (stripes behind the card), not an object.
4. **Shapes.** Two crossings 1–8 % of the width apart, running in about the same direction, are the flanks of one thin object (a hook, a foot, a finger): the area between them, as far as they reach into the card. A stand's **lip** between its hooks is not marked. An earlier version took two crossings far apart on one side as the hooks of one stand if an edge along the outline ran between them, and marked the strip up to it. Against the hand-painted masks (below) that strip was mostly wrong (precision 14 % in image01, 30 % in image13): the lip is a thin, unclear sliver, and the edge taken for it was often the card's own edge or a printed line. Without it, the hooks are found with `--edge-model` only, which is the setting to use for clear stands anyway.

These shapes are not grown with GrabCut (the plastic is clear, so the colour models would only find the card). They join the colour regions and go through the same keep rule; for them, the contact with the outline is the stretch between the crossings.

## Learned edges (optional, `--edge-model`)

Colour Canny also fires on holo sparkle, printed texture and noise, and the keep rule has to be strict because of that: a stand's small hooks (image01, 13, 14) reach only a few pixels (image14: 11 px) into the card and are dropped. With `--edge-model` (download once with `uv run card-straightener models edges`), a learned edge detector checks the edges first:

- **TEED** ("Tiny and Efficient Edge Detector", Soria et al. 2023; MIT, 58k parameters, 0.25 MB ONNX) runs on the four strips of the canvas around the outline. A Canny edge counts only within 2 px of where TEED sees an edge (probability above 0.72; TEED's output never drops below about 0.44). TEED answers mostly on object outlines, so texture edges drop out, while Canny keeps the exact position and direction.
- **Looser keep rule for edge shapes.** A shape from edge crossings alone is kept from 0.02 % of the card area, without the reach and contact test, if at least two of its flanks reach 3.3 % of the width out of the card. A stand or a finger continues past the card. Printed art that seems to cross a slightly wrong outline ends just past it: on the synthetic scenes such art reached 13–17 px out, real hooks 23 px or more. Colour fragments attached to such a shape still need the normal test; if they fail, only the edge shape is kept.

Without the model, nothing changes. If the model is missing, an `edge_model` note says so.

## Growth into the card and beyond the outline

![Seeds inside and outside, the GrabCut window and the ring beyond the outline](img/occlusion-growth.svg)

Crossings whose windows overlap are grouped, and each group gets two GrabCut runs at half resolution, in a window reaching 30 % of the card width around it:

1. **Inside: card or not card.** "Not card" seeds lie outside the card and on the strip at the crossing; "card" seeds lie on the clean strip (edge visible, colour usual) and far from the crossing. Depth-near pixels are "probably not card". The window keeps the colour models local, so card art that resembles distant background is not swallowed.
2. **Outside: occluder or background.** In a ring of 6 % of the card width beyond the outline: the part found inside, plus the outside profile at the crossing, against the outside profile at clean points. An occluder often hides the real card edge, so the detected outline stops at it (a finger over a corner). This part shows what lies beyond. With `--depth`, nearer-than-card pixels in the ring that hang together with an occluded part inside are added as well. A table in front of a standing card is nearer too, but does not continue into the card.

## Which regions are kept

A connected region must touch a crossing (or be an edge shape) and cover at least 0.1 % of the card. On cards whose art or foil reaches the edge, short stretches of the strip can look foreign, so a region must also meet one of these:

- it is mostly nearer than the card (depth);
- it reaches at least 6 % of the card width into the card;
- it crosses the outline over at least 20 % of the width.

The kept regions are named by the card edges they touch ("bottom edge", "top-right corner", "inside"). Their contours are mapped back to the photo through the outline model, exactly like the output warp (`OutlineModel.to_photo`, see [outline.md](outline.md#the-outline-of-tile-1b-a-model-not-points)).

## Results on the examples

| photo | occluder | without depth | with depth |
| --- | --- | --- | --- |
| image04 | 3D-printed stand, two legs over the art | both legs (0.5 % + 0.4 % of the card; colour and edges) | both legs, also below the outline |
| image15 | fingers at BL and TR | BL finger (1.6 %, also beyond the outline) | BL and TR (the TR thumb lies mostly beyond the outline: 0.5 % inside, 1.8 % beyond) |
| image01 | clear stand, two feet | not found; with `--edge-model` both feet (0.04 % + 0.02 %, edges) | the same |
| image13 | clear stand, hooks up to the rarity stars | not found; with `--edge-model` both hooks (0.09 % + 0.06 %, edges) | the same |
| image14 | clear stand, small hooks | not found; with `--edge-model` both hooks (0.08 % + 0.03 %, edges) | the same |
| image25 | corners cut off by the photo frame | nothing (correct) | nothing (correct) |
| the other 20 photos | none | nothing | nothing |

Time: 0.3–0.5 s per photo on average (timings on the test machine vary by that much between runs), at most 1.5 s; of this, the edge crossings take 0.12 s on average (at most 0.3 s). `--edge-model` adds about 0.5 s (TEED on the strips around the outline; not optimised yet).

Ground truth for real photos: hand-painted masks next to the photos, in photo space. `examples/<stem>.occlusion.png` marks the occluder (any opaque pixel) for image01, 04, 13, 14 and 15. Every other photo has no occlusion, and none should be found (no empty mask files needed). `examples/image24.cards.png` marks two overlapping cards (red = foreground, blue = background). Both are valid cards: the red one is detected, but if the blue one were, the red card would be its occluder. This special case is left out of the score for now. Directory listings (`iter_images`) skip these masks. `benchmark.py --occlusion` scores all non-official photos in `examples/`, clipped to the card (reference corners from `data/annotations.jsonl`, else the detected outline): recall, precision, IoU, objects found (an occluder counts as found when a quarter of its pixels inside the card are marked), and the false area on clean photos. Flat inputs (image16, image18) are not scored. Inside the card the stands cover very little (0.1–0.4 % of the card for image01, 13 and 14), so a few pixels decide their precision; the object count is the steadier number there.

| benchmark settings (`dewarp=off`, `align=edges`) | objects found | recall | precision | IoU | clean photos with a region |
| --- | --- | --- | --- | --- | --- |
| no options | 3/10 | 31 % | 85 % | 22 % | 1/18 (image25, 0.26 %) |
| `--depth` | 4/10 | 36 % | 85 % | 24 % | 1/18 (image10, 0.34 %) |
| `--depth --edge-model` | 8/10 | 59 % | 81 % | 46 % | 1/18 (image10, 0.34 %) |

Without the edge model, the three clear stands (6 of the 10 objects) are not found; without depth, the finger at image15's top right is missed. With both, one hook each in image01 and image14 is marked too thinly to count (under a quarter of its pixels). With the lip strip (before it was dropped) the same settings found 9/10 at 52 % precision and 38 % IoU: more objects, but mostly through a strip the masks do not mark.

Synthetic scenes (`card-straightener synth` now writes the occluder mask, `benchmark.py --occlusion` scores it; 48 scenes, 21 with an occluder): fingers are found (3 of 4 at 99 % of their area), and found pixels are mostly right (precision 84 %). Synthetic stand bars are not found: they usually end just a few pixels below the card's edge, so outside the outline is background again and nothing crosses. In one scene the pipeline's outline itself was wrong. Overall recall is 14 %; 3 of the 27 scenes without an occluder get a small false region (0.1 % of the card on average). The edge crossings leave these numbers unchanged (the synthetic stands are opaque bars, not clear stands). On the way they showed where edges mislead: art breaking through the border where the outline is a few pixels off, and stripes behind the card; the sanity checks above come from these scenes. With `--edge-model` the numbers stay the same (recall 14 %, precision 84 %, 11 % of the clean scenes with a region); in one scene the false area shrinks.

## Limits

- **Clear acrylic stands** are found only from their edges, where their hooks or feet show as edges across the outline, and in practice only with `--edge-model` (image01, 13, 14). Their colour hardly changes the border strip. The stand's lip between the hooks is not marked.
- **Edge crossings and a wrong outline.** Where the outline is a few pixels off, printed art that reaches the card's edge (a character breaking through the border) crosses it like a finger would; the check for the card's own edge beside a crossing catches most such cases, not all.
- **Objects lying entirely inside the card** are not found: without crossing the outline they look like card art. The depth map's blobs inside the card are too noisy to help (it marks raised-looking art, such as a character's face, as near).
- Without depth, a finger that lies mostly beyond the detected outline is missed (image15 TR).
- The mask follows the detected outline. Where that outline is wrong, the "occlusion" is often the missing card part or the included background.
- Glare is not an occlusion and is not marked. A separate glare or lighting map is a later idea ([plans/todo.md](plans/todo.md)).

## Parameters

All in `occlusion.py`, relative to the card width unless noted:

| name | value | meaning |
| --- | --- | --- |
| `WORK_WIDTH` | 600 px | card width of the working canvas |
| `CONTEXT` | 0.15 | context margin around the card |
| `STRIP` | 0.03 | depth of the inside profile (border strip) |
| `NEIGHBOURS` | 0.12 | outline length on each side compared with |
| `FOREIGN` / `OUTSIDE_CHANGE` / `CONTINUOUS` | 12 / 8 / 10 Lab | inside foreign, outside changes, edge vanished |
| `LONG_RUN` | 0.5 | run length for an occluder along a side (stand bar) |
| `REACH` | 0.3 | GrabCut window around a crossing |
| `BEYOND` | 0.06 | ring beyond the outline |
| `MIN_AREA` | 0.001 of the card area | smallest region |
| `MIN_REACH` / `MIN_CONTACT` | 0.06 / 0.2 | how far into the card / along the outline a region without depth support must go |
| `MIN_EDGE_AREA` | 0.0002 of the card area | with the edge model: smallest edge shape kept without the reach / contact test ... |
| `EDGE_FAR_OUT` | 0.033 | ... if two of its flanks reach this far out of the card |
| `EDGE_MODEL_MIN` | 0.72 | TEED probability from which a Canny edge counts |
| `NEAR` | 0.06 | depth residual (relative depth) that counts as nearer than the card |
| `EDGE_BAND` | 0.06 | band around the outline searched for edge crossings |
| `EDGE_IN` / `EDGE_OUT` | 0.008 / 0.02 | how far an edge crossing reaches into the card / out of it |
| `PARALLEL` / `MIN_ANGLE` | 25° / 30° | edges along the outline are removed; crossings run at least this steeply |
| `JOIN` | 0.008 | an inside and an outside piece whose ends meet this close are one edge |
| `EDGE_IN_PLACE` | 0.5 | share of the outline beside a crossing where the card's edge must run along it |
| `CROWD` | 5 | this many crossings within `NEIGHBOURS` are a texture |
| `NARROW` / `NARROW_ANGLE` | 0.01–0.08 / 40° | spacing and agreement of the two flanks of a thin object |
