# Occlusion mask: what covers the card

Fingers, card stands and similar objects often cover part of the card in listing photos. With `--occlusion`, the pipeline marks them: a mask of everything in front of the card, shown like the fit check (tile 1b). The mask is diagnostic only. It changes neither the outline nor the output. The figures are schematic; they are drawn by [scripts/doc_figures.py](../scripts/doc_figures.py). The code is in [src/card_straightener/occlusion.py](../src/card_straightener/occlusion.py); the plan and its outcome in [plans/07-occlusion.md](plans/07-occlusion.md). For the detection steps before this, see [approach.md](approach.md).

```bash
uv run scripts/extract_card.py examples/image15.jpg --occlusion --depth --debug
uv run scripts/serve_picker.py --occlusion --depth   # adds the "occlusion" layer on top of "fit"
```

Outputs:

- `<output>/<name>_occlusion.png`: the mask aligned with the card image (same size and margin; white = covered).
- `manifest.jsonl` / `analysis.json`: `metrics.occlusion` with the regions (name, covered `fraction` of the card, `beyond` the outline, `reach` into the card, photo `bbox`, `depth` confirmed), and an `occluded` note such as "something covers the card at bottom-left corner (1.6%, continues beyond the outline)".
- With `--debug`: tile **1d** (the fit check with covered parts magenta and the crossings yellow) and `occlusion.png`, the mask in photo coordinates.
- Picker: the `occlusion` layer (magenta, crossings yellow), the last in the list and so drawn on top. The detection layers end with `fit` (the final outline), and the mask is a check of that result.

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

## Growth into the card and beyond the outline

![Seeds inside and outside, the GrabCut window and the ring beyond the outline](img/occlusion-growth.svg)

Crossings whose windows overlap are grouped, and each group gets two GrabCut runs at half resolution, in a window reaching 30 % of the card width around it:

1. **Inside: card or not card.** "Not card" seeds lie outside the card and on the strip at the crossing; "card" seeds lie on the clean strip (edge visible, colour usual) and far from the crossing. Depth-near pixels are "probably not card". The window keeps the colour models local, so card art that resembles distant background is not swallowed.
2. **Outside: occluder or background.** In a ring of 6 % of the card width beyond the outline: the part found inside, plus the outside profile at the crossing, against the outside profile at clean points. An occluder often hides the real card edge, so the detected outline stops at it (a finger over a corner). This part shows what lies beyond. With `--depth`, nearer-than-card pixels in the ring that hang together with an occluded part inside are added as well. A table in front of a standing card is nearer too, but does not continue into the card.

## Which regions are kept

A connected region must touch a crossing and cover at least 0.1 % of the card. On cards whose art or foil reaches the edge, short stretches of the strip can look foreign, so a region must also meet one of these:

- it is mostly nearer than the card (depth);
- it reaches at least 6 % of the card width into the card;
- it crosses the outline over at least 20 % of the width.

The kept regions are named by the card edges they touch ("bottom edge", "top-right corner", "inside"). Their contours are mapped back to the photo through the outline model, exactly like the output warp (`OutlineModel.to_photo`, see [outline.md](outline.md#the-outline-of-tile-1b-a-model-not-points)).

## Results on the examples

| photo | occluder | without depth | with depth |
| --- | --- | --- | --- |
| image04 | 3D-printed stand, two legs over the art | both legs (0.5 % + 0.4 % of the card) | both legs, also below the outline |
| image15 | fingers at BL and TR | BL finger (1.6 %, also beyond the outline) | BL and TR (the TR thumb lies mostly beyond the outline: 0.5 % inside, 1.8 % beyond) |
| image01, image13, image14 | clear acrylic stands | not found | not found |
| image25 | corners cut off by the photo frame | nothing (correct) | nothing (correct) |
| the other 20 photos | none | nothing | nothing |

Time: 0.3 s per photo on average, at most 1.5 s.

Synthetic scenes (`make_synthetic.py` now writes the occluder mask, `benchmark.py --occlusion` scores it; 48 scenes, 21 with an occluder): fingers are found (3 of 4 at 99 % of their area), and found pixels are mostly right (precision 84 %). Synthetic stand bars are not found: they usually end just a few pixels below the card's edge, so outside the outline is background again and nothing crosses. In one scene the pipeline's outline itself was wrong. Overall recall is 14 %; 3 of the 27 scenes without an occluder get a small false region (0.1 % of the card on average).

## Limits

- **Clear acrylic stands** (image01, image13, image14) change the border strip about as much as the printed text in it does, so they are not found. Only where a stand visibly alters the border could they be.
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
| `NEAR` | 0.06 | depth residual (relative depth) that counts as nearer than the card |
