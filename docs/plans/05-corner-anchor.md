# Plan 05: regression guard for confirmed results, corner anchor for curled corners

Result: [../approach.md](../approach.md#3-rectify-warppy-pipelinepy) (corner anchor, with figure), [../approach.md](../approach.md#7-measure-synthpy-scriptsbenchmarkpy-feedbackpy) and the README (regression guard). Not a planning session: this records what was built and why, the diagnoses and what was tried and dropped, in the order it happened.

## Context

A full run over `examples/` was sorted by hand:
- 22 results are good (`out/cards-done`; image26 only with `--depth`).
- Four still show background or cut card: image01, image05, image08 and image15.

Code changes must not make the good ones worse, so they become test data first.

## 1. Regression guard: `scripts/regression.py`, `data/regression.jsonl`

- `record [--depth] [--note] PHOTOS`: stores per photo the quad, the bend profiles, the corner radius ratio, the commit and the outline. The outline is the exact output crop (`OutlineModel.of(r).polygon(12, 5)`, tile 1b) as 84 points in photo coordinates. Recording again replaces the entry.
- `check [--only] [--tolerance 2] [--relative 0.0015]`: re-runs every entry with its recorded options. It reports the largest and mean point distance, and where the largest one is (TL, top, TR …). It exits with 1 when any entry moves by more than max(2 px, 0.15 % of the card diagonal).
- Recorded: the 22 photos of `out/cards-done` at commit 79cf991; their quads match `out/cards-done/manifest.jsonl` exactly. image05 was added after the corner anchor fixed it.

## 2. Diagnosis of the four photos

| Photo | Cause |
| --- | --- |
| image01 | In a top-loader. The bottom was fitted to the loader's bright inner line about 5 px below the card: refine's `outer` peak rule won a near-tie. The bend then followed that line further down towards BL. |
| image05 | The bottom-left corner curls inwards. One smooth profile per side cannot follow a curl at one end. |
| image08 | Two causes. The bottom-left corner curls outwards, so card was cut off. Separately, `--align auto` rotated the card by −0.59° to level the print, which shows background at TR and on the upper left. |
| image15 | The `outer` rule on the left side takes the edge of a blurred blue object behind the card in the upper two thirds, so the line tilts outwards towards the top. |

## 3. Corner anchor (`corners.corner_anchors`, `pipeline.anchor_to_corners`)

Started from the user's suggestion that clearly visible corners (arc and both edges) mark the card edges. As built, it fixes where a side ends; the suggestion was meant for choosing the right line among several parallel ones (todo, image01).
- **Where it runs:** after content alignment, before the output warp, on the rectified card. Step name `corner_anchor` (can be switched off with `Options.skip`). Info warning `corner_anchor`, e.g. "bottom at BL -15px".
- **Score:** a sharp template score per corner, unlike the corner evaluator's tolerant one:
  - a ±1 px band;
  - edge strength clipped at 3 edge units;
  - the arc score plus the weaker of the two straight parts.
- **Search:** shifts of up to 3 % of the card width, with each radius.
- **Gates:**
  - gain over the score at the outline ≥ 1.0;
  - arc ≥ 1.5, lines ≥ 1.2;
  - 4 px ≤ |m| < the search reach;
  - the corner visible.
- **Moving inwards:** the strip given up must look like the background outside the card (colour ratio ≥ 0.8). Without this, the rounded inner print frame of image23 pulled TR 5 px in.
- **Correction:** m·t³ (or m·(1−t)³) is added to the side's `Bend` profile, so the shift fades out before the other corner. This repeats up to three times on the new rectification.

## Outcome (2026-12-18)

- **Fixed:**
  - image05: bottom at BL −15 px. Confirmed and recorded.
  - image08's curled corner: bottom at BL +9 px.
- **Partly fixed:** image01: bottom at BL −10 px. The middle and the BR end of the bottom still sit 4–6 px out, because the BR corner gives no clear arc.
- **Not addressed:** image15's left side (no corner signal there).
- **image08's rotation is the fit's, not the print's:**
  - Measured with `--align edges`, the print sits at −0.33° in image08 (top −0.44°, bottom −0.24°). The same card in image09 gives +0.13°, so the skew comes from image08's outline.
  - `--align edges` removes the background, but the lower-left side then looks slightly distorted.
  - Postponed, and `--align` unchanged.
- **Tried and dropped:**
  - Using the border width as a ruler to move image01's bottom in: the border widths of good photos differ by 8–12 px between sides, because the print is off-centre.
  - Edge evidence on the line's extension past the corners (a loader line runs on, a card edge ends): it did not tell image01's loader line from the card edge.
  - A colour test for outward moves: image08's dark metal edge misled it.
- **Checks:** `regression.py check` reports no change on all 23 entries (max 0.01 px). The anchor does not fire on any other confirmed photo. The full `run_tests.py` passes (85 tests).
- **Documentation:** a corner-anchor figure (`docs/img/pipeline-anchor.svg`, drawn by `scripts/doc_figures.py`). The approach doc, the README and the warning list in `analysis.py` were updated.
- **Open items:** in [todo.md](todo.md).
- **Idea for image01, choosing the line by the corners** (moved here from the todo list): This was the user's original intent for corner-based detection. A sleeve, top-loader or frame adds parallel lines outside the card, and they can be stronger than the card edge. The rounded corners belong to the card, so the card's edge joins its corner arcs smoothly, while a line further out meets them with an offset or a break. Score each candidate line of a side (refine's `max` / `outer` / `near` peaks, or every strong parallel line) by how well it continues into the visible arcs at both ends, and take the line that joins them. This changes which line is fitted; the corner anchor only bends a side's end afterwards. Other ideas: prefer the `near` rule when `outer` wins only a near-tie, or let an anchored corner pull the whole side, not only its end. Measured on image01 (2026-12-18): the photo is 800 × 800 px with the card about 544 px wide. BL is clear: its corner sits 4 px inside the fitted bottom, and the loader line meets it about 11 px too low, so the corner check would reject that line there. BR is not: the dark blue card meets a brownish background of similar brightness. Its arc scores about 0.6–0.85 (tolerant template, out of 1) whether the corner is placed on the loader line or on the card's visible rim about 11 px higher. Along the bottom, every line candidate that follows the card (BL −4 → BR −12) is weaker than the loader lines (edge support 1.4 vs 2.0–2.6). So the idea needs a sharper photo, or a top-loader photo with clear corners at both ends, to be tested. On image01 it would not move BR.
