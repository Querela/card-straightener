# To do: later items and ideas

Everything that is open, grouped by topic. Finished items are deleted, not struck through; what was done is in the plans and in git.

**How to read it:** the bold start of an item says what it is, measurements, reasons and ideas are folded away under *Details* (shown in the preview, not needed to choose an item). The number at the end is the plan it came from. Plans that say "todo.md, section 26" mean the items with the number 26.

**Keywords** (search for them with the backticks):

| Keyword | Meaning |
| --- | --- |
| `bug` | something is wrong today |
| `wish` | noted by the user, not left over from a plan |
| `small` | probably done in one go, without a plan (a guess) |
| `big` | needs a plan of its own |
| `photos` | waits for more example photos or cards |

**Topics**

- Detection: [outline of a card](#outline-of-a-card) · [several, framed and covered cards](#several-framed-and-covered-cards) · [occlusion and light](#occlusion-and-light) · [speed and browser](#speed-and-browser)
- Picker: [points and outline](#picker-points-and-outline) · [view and panels](#picker-view-and-panels)
- Other apps: [measuring](#measuring) · [print bleed](#print-bleed) · [line art and pens](#line-art-and-pens) · [card info](#card-info) · [card collection](#card-collection) · [library and sharing](#library-and-sharing) · [all apps](#all-apps)
- Rest: [tests, evaluation and build](#tests-evaluation-and-build) · [larger ideas](#larger-ideas) · [parked](#parked)

## Outline of a card

- **image01 (top-loader): the bottom's middle and right end sit 4–6 px out**, on the loader's inner line. `bug` `photos` [05](05-corner-anchor.md)
  <details><summary>Details</summary>

  - Idea: choose a side's line by how well it continues into the visible corner arcs. image01 is not sharp enough to test it; it needs a top-loader photo with clear corners at both ends. Reasoning and measurements are in the outcome of plan 05.
  - Other ideas: prefer the `near` rule when `outer` wins only a near-tie, or let an anchored corner pull the whole side, not only its end.

  </details>
- **image15: the left side's upper two thirds follow a blurred blue object** behind the card (`outer` peak rule). `bug` [05](05-corner-anchor.md)
  <details><summary>Details</summary>

  - Ideas: reject an `outer` peak whose edge is much blurrier than the card's other sides, or check that the strip it adds looks like the card.

  </details>
- **image08: `--align auto` turns the card by −0.59°**, which shows background at the top right and upper left. `bug` [05](05-corner-anchor.md)
  <details><summary>Details</summary>

  - The skew comes from the outline, not from the print (the same card in image09: +0.13°). `--align edges` removes the background, but the lower left then looks slightly distorted. Postponed. Once fixed, record image08 in `data/regression.jsonl`.

  </details>
- **image28: the right side sits on an inner line** and the outline ends up bent instead of moved. `bug` [27](27-step-layers.md)
  <details><summary>Details</summary>

  - The snap finds the edge 23 px outside, but rejects it because it "runs on past the corners" (busy background). The corner anchor then moves only the bottom right end; the top right is dropped, as its best shift lies at the edge of the search window.

  </details>
- **Black border on a dark background (image26)** is right only with `--depth` or `--official`. [01](01-pipeline.md)
  <details><summary>Details</summary>

  - Using the corner evaluator to move the whole outline might fix it without them.

  </details>
- **Folded or creased cards:** de-bending models one smooth (cubic) profile per side. `photos` [01](01-pipeline.md)
- **Full-art cards in binder pages:** some stay 6–13 % off with `--official`. `bug` [43](43-official-cards.md)
- **Average prints for `--official` made from photos** instead of scans. [43](43-official-cards.md)
- **foto01, card 4 is turned twice:** check whether levelling and alignment together are better than one alone. `small` [27](27-step-layers.md)
  <details><summary>Details</summary>

  - Levelling turns the top by +0.86°, as it is weakly supported; the alignment then turns the whole card by −0.90°.

  </details>
- **Depth map (`full+depth`) hurts the real photos** (3.05 → 5.96 %), but fixes foto03 (25.1 → 0.5 %). [25](25-ablation-cards.md)
  <details><summary>Details</summary>

  - It loses foto01's cards 1 and 2 (4.3 → 100 %, 9.7 → 65 %), and foto07 jumps 0.6 → 76 %. Worth finding out why it helps on foto03 (the edges of the image box?), and whether that signal can be used without the model, or depth only as a tie-breaker.

  </details>
- **`--width auto`:** use the photo's own resolution, as the picker does. `wish` `small` [01](01-pipeline.md)
- **Flat scans with a white border and white corners** are not recognised as flat (`--flat yes` or *Image edges* help). `bug` [26](26-full-image-scans.md)

- **Measure bends and distortion with the known designs,** and show in which part the card differs from them. `wish` [59](59-check-outline.md)
  <details><summary>Details</summary>

  - Idea of the user (2027-01-01): bends are harder than the perspective, and the lines inside the card are known too, not only its sides. So a bend would also be measured where a side is hidden or has no clear edge.
  - Trial (26 official scans, each bent twice by up to 1.5 % of the width, top and bottom alike, blurred, darkened, corners 0.3 % off): mean error of the bend 0.77 % if none is assumed, 0.22 % with the average designs, 0.18 % with the picture of the same card. Not tried on photos, and only with this simple bend.
  - Already in use: if the measured bend makes the card clearly less like the design, the check leaves it out (me3-108: 10 to 14 px measured where there was no bend, similarity 0.27 instead of 0.44). Only for outlines other than the normal one.
  - Proposal: (1) the same safeguard for the normal outline; (2) fit the bend of each side to the design, starting from the measured one, and keep it only if the similarity rises clearly; (3) per block of the card, how far its lines are from the design, as arrows in the debug picture: even shifts mean the outline is off, curved ones a bend. First annotate some bent cards, as the corners alone do not show an error in a bend.

  </details>

## Several, framed and covered cards

- **Cards partly hidden by another card or cut off by the photo** are found with `--card-model`, but their outline can be far off. `bug` [20](20-multi-card.md) [44](44-own-models.md)
  <details><summary>Details</summary>

  - The three cards of the upper row in foto01: the outline is too low and takes in the holder and the title of the card below. The fourth of foto08 is good. None of them is annotated, so the benchmark counts them as extra cards; annotate them first, for which the picker should allow [sides that are not visible](#picker-points-and-outline).
  - Idea: compare only the visible part with the known designs, and take the size of the hidden part from the card ratio.

  </details>
- **Cut-off custom cards** are often not completed, or only roughly (foto03 and image10 with 5 % cut off); foto09 stays 3.3 % off. `bug` [59](59-check-outline.md) [60](60-overlap.md)
  <details><summary>Details</summary>

  - The right outline is found since plan 60 (`cutoff.from_lines`: foto03 1.4 % off, image10 3.5 %), but not used: it looks too little like a known design (0.33 and 0.36). With a limit that low, three whole cards were taken for cut off (foto06, image12, image30: 0.32 to 0.35, 18 to 57 % off).
  - foto09 (official): an outline that is 3.3 % off already looks clearly like a design (0.65), which ends the search before the better one (0.9 %) is tried.
  - So another sign is needed that tells a cut card from a whole one, for example background beyond the supposed side, or a whole card with four good sides inside the photo. Or the match with the picture of the real card (below).

  </details>
- **foto01 card 4 and foto08 cards 2 and 3** stay rough (5 to 9 %), also with `--card-model --official`. `bug` [23](23-framed-cards.md) [44](44-own-models.md)
  <details><summary>Details</summary>

  - Looked at in [60](60-overlap.md): foto01 card 4 and foto08 card 3 have no candidate better than 10 %. For foto08 card 2 a candidate 1.7 % off is compared, but it is not similar enough to a design (0.31, needed 0.35). Even the true outline of foto01 card 4 only reaches 0.27, so the designs cannot help there.

  </details>
- **Grid completion:** propose cards at the grid positions next to found ones, with relaxed gates. `photos` [20](20-multi-card.md)
  <details><summary>Details</summary>

  - Measured on foto11: score 0.43, weakest side 0.51. A local re-detection per region (about 3 s) did not help.

  </details>
- **Match the photo with the picture of the real card,** instead of only with the lines of its design. `wish` `photos` `big` [60](60-overlap.md)
  <details><summary>Details</summary>

  - Idea of the user (2027-01-01): rough outline → `info` names the most likely card → its picture from a local cache or a download, low resolution may do → match it with the photo, which gives the outline.
  - Also for cards that are half hidden or cut off (top/bottom, left/right): any visible part can be matched, and the missing sides follow from it. For custom cards the most similar real cards, or official ones with the same part of the artwork.
  - Find out first: is a card still recognised from a rough or partial outline, and does the matching work on the photos at hand with pictures that are already stored? Sources and downloads belong to `../card-data`, with the usage policy checked first; the apps must work without them.

  </details>
- **Live video** with several cards. `big` [20](20-multi-card.md)

## Occlusion and light

- **Use the mask during detection,** so that fingers and stands do not disturb the outline. [07](07-occlusion.md)
  <details><summary>Details</summary>

  - Drop samples and corner checks under an occluder, and let a side's fit ignore the part a finger covers. So far the mask is only diagnostic.

  </details>
- **Occlusion in the output:** flag or inpaint the covered pixels, or hand the mask to print bleed as pixels to ignore. [07](07-occlusion.md)
- **Find clear stands without the edge model** (image14's small hooks). [07](07-occlusion.md)
  <details><summary>Details</summary>

  - Ideas: a veil (lighter, less saturated) over the strip between two crossings; the stand's legs below the card.

  </details>
- **`--edge-model` takes about 0.5 s** on the four strips. [07](07-occlusion.md)
  <details><summary>Details</summary>

  - Corners are run twice; strips could be cut to the middle of the sides, or run at half resolution. Its effect was measured on 10 occluders only: watch new photos, as `EDGE_FAR_OUT` separates real hooks (23 px or more out) from art breaking through the frame (13–17 px) by a small margin.

  </details>
- **image13 with `--edge-model`:** the lip strip reaches about 8 px higher than the stand's front plate. `bug` [07](07-occlusion.md)
- **MobileSAM to refine found regions.** `photos` [07](07-occlusion.md)
  <details><summary>Details</summary>

  - Grew image14's hooks from 33 to 85 % of their area, changed nothing else, +1.1 s.
  - On their own (box prompt) segmenters are unreliable: they take a card's border for an object (image03, image16).

  </details>
- **A "possible" level (grey)** for candidates the keep rule rejects. `photos` [07](07-occlusion.md)
  <details><summary>Details</summary>

  - Measured in 07c: more recall only without the edge model, and it marks holo cards (image05, 06, 10) and image25.

  </details>
- **Objects entirely inside the card** (coin, sticker) are not found, as nothing crosses the outline. Likely many false positives on art. `photos` [07](07-occlusion.md)
- **More kinds of synthetic occluders** for the benchmark. [07](07-occlusion.md)
  <details><summary>Details</summary>

  - Fingers as curved blobs, stand legs, a second card, coins, bars that reach further below the card (now they often end a few px below its edge, so nothing crosses the outline there).
  - Changes the benchmark scenes, so it needs a new baseline.

  </details>
- **A legend for the occlusion layer** in the picker: names and sizes of the regions, like the candidates legend. `small` [07](07-occlusion.md)
- **The `glare` warning fires on bright print** such as foil and gold. `bug` `small` [07](07-occlusion.md)
  <details><summary>Details</summary>

  - It does so on 8 of the 9 official `2M6P_*` scans, digital renders without real glare. Skip the light checks for flat digital renders, or tell bright print from clipped light.

  </details>
- **`glare_frac` counts the square corners outside the rounded card** and white print (image22: white background, its moon). Leaving out the corners is simple. `bug` `small` [27](27-step-layers.md)
- **A map of glare and light quality:** where highlights clip, where light is uneven. [07](07-occlusion.md)
- **Turned text is not found** by the layout notes, or only in part. [07](07-occlusion.md)
  <details><summary>Details</summary>

  - None on the BREAK card (`2M6P_Classic_EN_9-2x`, text turned by 90°, labelled `art_only`), only part of it on the connected-art card (`2M6P_Classic_EN_20-2x`, both directions).

  </details>

## Speed and browser

- **Score many candidates per call** instead of thousands of small NumPy calls. Helps most in the browser. [13](13-port-eval.md) [14](14-sample-speed.md) [17](17-pyodide.md)
  <details><summary>Details</summary>

  - In `score_quad`; also `complete_side` (2,309 `ratio_at` calls per photo). A photo takes 5–10 s in the browser, with depth about 5 s more. Guarded by `scripts/regression.py check`.

  </details>
- **16-bit copies of the 8-bit models for `CS_DEVICE=cuda`:** depth, SlimSAM. On Colab the depth model is most of what the models of the detection still take (1.3 s), but the detection as a whole gains little. [58](58-online-demo.md)
- **The 8-bit ISNet is slower than the original** in the browser (20.7 against 12.9 s, Firefox on Windows), but 44 instead of 176 MB. Look for weights that are small and fast, or a smaller input. [58](58-online-demo.md)
- **Pyodide start-up:** a memory snapshot would cut the 3–4 s, once Pyodide makes it public API. [17](17-pyodide.md)
- **Firefox and Safari** are not in the browser checks. Depth and text detection should work, TEED reports "not used". [17](17-pyodide.md)
- **`imageio.from_pixels` drops an opaque alpha channel, `load_image` keeps it.** `small` [17](17-pyodide.md)
  <details><summary>Details</summary>

  - Same results on the regression set; align them if a difference shows up (e.g. warnings about transparency on flat scans).

  </details>
- **`about.json` of the bridge has no build date.** `small` [17](17-pyodide.md)

## Picker: points and outline

- **Switching to a new image should reset *Add* to *Edge point*** (now it is kept on purpose, e.g. *Bend guide*). Others, like *Aid*, can stay. `wish` `small` [02](02-picker.md)
- **Annotate cards of which a part is not visible.** `wish` [60](60-overlap.md)
  <details><summary>Details</summary>

  - All four corners are needed today, and the user finds it difficult to place points for the missing sides from about 30 % missing.
  - Proposal: mark sides as not visible and place points only on the visible ones; the app suggests the rest from the card ratio, and the evaluation measures only the visible sides. Needed before the hidden cards of foto01 can be measured.

  </details>
- **Snap to the edge:** drag a corridor, and the points snap to the strongest gradient. `big` [02](02-picker.md)
  <details><summary>Details</summary>

  - Needs a gradient pass in JS or a bridge endpoint with `refine.fit_side`; then thin the points to a few distinctive ones, keeping the full set.
  - The same for a hand-placed arc guide: snap to the 45° point of the rounded corner. [12](12-corner-kinds.md)

  </details>
- **Add to the nearest edge** instead of the active one, once every edge has 2 points. Bend guides profit most. [11](11-visibility.md)
- **Warn about an edge point far off its line.** `small` [11](11-visibility.md)
  <details><summary>Details</summary>

  - Beyond the residual label shown on click. Example: image08's left edge, 35 px out, which tilts the line and moves the corner.

  </details>
- **With *Add: Corner*, a click on a corner's marker should pin it** instead of opening its menu. `small` [12](12-corner-kinds.md)
  <details><summary>Details</summary>

  - For unpinned corners (the crossing of the edge lines). Now *Pin here* in the menu or a drag pins it; only *Arc guide* lets clicks pass the markers.

  </details>
- **Helper lines of the user's own** that points snap to, pinned or free, with a fixed length or angle. Tried in the mockup, still confusing to operate. [42](42-placement-aids.md)
- **Corner angles while a corner is pinned.** `small` [42](42-placement-aids.md)
- **Snap to a grid or to line crossings;** find corners from a sharp change of angle. [02](02-picker.md)
- **Edit curves:** drag Bézier handles and corner arcs (the 8-segment form of [../outline.md](../outline.md#bézier-segments)). `big` [02](02-picker.md) [04](04-outline.md)
- **A mesh warp for strongly bent cards** (piecewise affine over the triangles of [../outline.md](../outline.md#triangle-mesh)) instead of homography and bend. `big` [02](02-picker.md) [04](04-outline.md)
- **An adopted flat scan is half a pixel off the image border.** Not visible. [26](26-full-image-scans.md)
  <details><summary>Details</summary>

  - The pipeline counts 0 … width, the picker −0.5 … width − 0.5, as whole numbers are pixel centres there. A change would touch the output of every scan.

  </details>

## Picker: view and panels

- **Remember view settings across reloads:** the eye's checklist [11](11-visibility.md); side and window of the Edges tab [18](18-edge-grid.md). `small`
- **Edges tab: mark the selected tile (or all) in the photo**, by a border or an animation. `wish` [18](18-edge-grid.md)
- **Edges tab: only the four corners** as another choice beside top, left, right, bottom. `wish` `small` [18](18-edge-grid.md)
- **Edges tab: all four sides at once** (like `edge_grid.jpg`) in a wider panel or a window of its own. [18](18-edge-grid.md)
  <details><summary>Details</summary>

  - Not chosen before, with mockups in the plan: the grid instead of the photo, two columns, and a card-aligned measuring grid on the photo.

  </details>
- **Edges tab: measure inside a tile** with two clicks. [18](18-edge-grid.md)
- **Edge lines as faint dots,** between shown and hidden. `small` [11](11-visibility.md)
- **Thumbnails in the image list,** made small by the backend, cached, loaded only for visible rows. [28](28-menu-icons.md)
- **Browse and restore old annotations** (`annotations.history.jsonl`), now only a file. [22](22-multi-annotations.md)
- **Show the comparison as a layer:** `compare.jsonl` or the diff mask. [10](10-picks-cli.md)
- **Art window as a layer,** also to save it alone and correct it by hand. [30](30-lineart.md)
  <details><summary>Details</summary>

  - Card info can do this for flat cards. Corrected windows could improve the layout templates (`art.py`, [lab/layouts](../../lab/layouts/README.md)).

  </details>
- **Era, kind of card, right way up, is it a card at all,** shown in the picker too ([lab/layouts](../../lab/layouts/README.md)). [30](30-lineart.md)

## Measuring

- **The perimeter and area of a polygon can be out of view** when zoomed in, as they stand at its centre (fixed for lines). `bug` `small` [06](06-measure-grid.md) [42](42-placement-aids.md)
- **The ruler numbers along the top can sit under the measure panel.** `bug` `small` [06](06-measure-grid.md)
- **mm in the picker,** from the straightened position on the card. [36](36-measure-all.md)
- **Measuring in print bleed's *Compare methods*.** [36](36-measure-all.md)
- **Keep measurements for a card,** or draw them into a saved picture. [36](36-measure-all.md)

## Print bleed

- **Small star shapes at the bleed corners** with *mirror*, on photographed cards. `bug` [03](03-bleed.md)
  <details><summary>Details</summary>

  - If the corners are rounder than the standard outline, leftover background is reflected. *Ignore edge* (`--inset`) of a few px works around it.

  </details>

## Line art and pens

- **A spinner on the step pictures** (top right corner) while they are computed again after a change. `wish` `small` [30](30-lineart.md)
- **A stepper `[<] [Step N] [>]`** at the bottom right of the canvas, in the style of the minimap, to go through the steps with the side panel closed. `wish` `small` [30](30-lineart.md)
- **Icons by topic in the headings of the settings** (card, text, subject, colours, lines, shading, light, result, numbers, layout), so that a group is found faster. Drawn as variant C for the undo list and not used there: `node lab/lineart-eval/undo_icons.mjs` shows them. `wish` `small` [49](49-shading-analysis.md)
- **Compute only the current step** while trying settings, the following ones on request. `wish` [30](30-lineart.md)
- **A print page:** A4 or Letter, orientation, margins, printed or saved as PDF. [30](30-lineart.md)
- **Fill the gaps under printed text** better than the present simple inpainting. [30](30-lineart.md)
  - Test card: SWSH9_EN_TG17, art window, *Remove icons and labels* on, *Use the tones as colours* on. A few greys show mistakes in the filling more clearly than colours do: where the attack text was, the filling is blurred and streaky, which gives wavy borders between the tones on the brown arm and the ground, and stray lines at the bottom left. [49](49-shading-analysis.md)
  - To try first: a larger *Smallest area of a tone*. It may calm the wavy borders without a better filling.
- **Leftovers of the name bar** on full art cards with *Remove icons and labels*: on SWSH9_EN_TG17 pieces of the bar and of the red *VMAX* lettering stay at the top, while the badge, the energies, the weakness row and the set line go. [49](49-shading-analysis.md)
- **Generative models** (ControlNet and similar) that redraw the art or complete hidden parts, as Gemini did in the user's example. `big` [30](30-lineart.md)
- **A small network of our own for the subject of the art,** so that no large model has to be downloaded. `wish` `big` [44](44-own-models.md)
  <details><summary>Details</summary>

  - A first trial (1.3 million parameters, 27 ms per card) learned from the masks of ISNet and u2netp. By eye it was better on about 10 of 40 cards and worse on about 6, so it is not built in ([results](../../lab/training/README.md#subject-of-the-art-a-trial-phase-6)).
  - Next: correct some hundred masks by hand, as the teachers are often wrong themselves, and combine all three.

  </details>
- **A size setting in the page,** for example *Standard (1024 px)* and *Fine (2048 px)*, as `--size` in the command. `wish` `small` [49](49-shading-analysis.md)
  <details><summary>Details</summary>

  - The page always computes at 1024 px on the long side, and what it saves is twice that. Scans above 1024 px are reduced, so fine detail is lost, also in the SVG.
  - 2048 px has four times as many pixels: measure time and memory first, above all in the browser, and say so beside the setting.
  - Small scans gain nothing, as enlarging adds no detail: offer it only when the drawn part of the card is larger than 1024 px.

  </details>
- **Merge thin colour areas, not only small ones:** long, narrow areas are hard to colour and leave no room for a number. `wish` `small` [49](49-shading-analysis.md)
  <details><summary>Details</summary>

  - Fringes of 1 to 2 px, as in the statistics of plan 49, are no problem here: the median filter and `flatten.merge_small` already remove them. Measured on ME02_EN_42, HGSS4_EN_63 and EX6_EN_63 (art window, default settings, 1024 px): 0 or 1 area of at most 6 px thickness.
  - What remains are areas that are nowhere thicker than 12 px: 26 of 155, 23 of 204 and 11 of 86, together 1 to 2 % of the picture. `merge_small` looks only at the area, so a long thin one stays. How many of them are real shapes was not counted.
  - Idea: a smallest thickness beside the smallest area, first for colour by numbers. What stands out from its neighbours (eyes, mouths) has to stay, as with *Small details*.
  - Not for the card detection: masks of occlusion, depth and text are already cleaned in a similar way, and the outline search needs thin lines.

  </details>
- **Hatching for shadows** in the line drawing, from the picture *Light and shadow*. [49](49-shading-analysis.md)
- **Thinner lines for distant planes,** so that the drawing gains depth. It would need the depth model for the drawing, too. [49](49-shading-analysis.md)
- **Move a single area to another plane by hand** in *Planes*. Today only the marks of the subject correct them. [49](49-shading-analysis.md)
- **Negative space** as a picture of *Analysis*: the large calm areas around the subject, which the guides cannot show as they do not look at the picture. `wish` [49](49-shading-analysis.md)
- **Compare two cards** in *Analysis*: their colours, tones or composition side by side. [49](49-shading-analysis.md)
- **Pipette and statistics in other apps,** for example the library or print bleed. The computing part (`lib/color-stats.js`) knows nothing of line art. [49](49-shading-analysis.md)
- **The card layout picture in `card-straightener info`,** which finds what it shows. [49](49-shading-analysis.md)
- **A small depth model of our own for drawings.** `big` [49](49-shading-analysis.md)
  <details><summary>Details</summary>

  - Depth Anything V2 Small was made for photos and often takes a drawing for flat. Models made for art exist, but are too large or not free enough (table in the plan).
  - *Planes* needs an order of the areas, not distances, which may be easier to learn.

  </details>
- **A release with large models,** or models for a graphics card, beside the normal one. Models of about 150 MB were tried in the plan and were not clearly better. `wish` `big` [49](49-shading-analysis.md)
- **Palettes:** as CSV; edit colours in the page; more brands (needs a table or picture of the colours). [31](31-pen-palettes.md)
- **Share the ticks of owned pens** between devices. [31](31-pen-palettes.md)
- **Mix or layer pens** to reach colours that no pen has. [31](31-pen-palettes.md)
- **Measure real pens** from a photographed swatch sheet; the pipeline can straighten it. [31](31-pen-palettes.md)

## Card info

- **The title bar is missed on more than a quarter of real photos of Trainer and Energy cards,** mostly by strong reflections or a wrong era. Idea: compare the two ends of the bar separately, so that a reflection on one of them does no harm. [54](54-structure-stamps.md)
- **The text box of pink ACE SPEC cards is too large,** as the vertical text at the sides counts as text. `bug` [54](54-structure-stamps.md)
- **A strong colour of the light can give a wrong kind** (3 of 152 photos), as the kind comes from its colour. [54](54-structure-stamps.md)
- **Kind of energy card** (basic, special) where the title bar does not say it. The kind of Trainer cards is told where it is printed, except on a few (no kind on 59 of 941 Trainer and Energy scans that print one; for example the full art `xy12/107`, whose word is hardly visible). [45](45-era-model.md) [54](54-structure-stamps.md)
- **Choose a card that was not suggested:** browse and search the known cards, or enter data of one's own if it is not in the list. `wish` `big` [44](44-own-models.md)
- **Links to other sites** (Cardmarket, TCGplayer, Serebii …) for a recognised card. `wish` [44](44-own-models.md)
  <details><summary>Details</summary>

  - The card must be the right one there, not only a search. TCGdex has the product numbers of Cardmarket and TCGplayer.

  </details>
- **Train with confirmed cards:** collect the answers of *Your answer* and use their photos. `wish` `photos` [44](44-own-models.md)
  <details><summary>Details</summary>

  - Only photos that the user confirms for it; the Miror photos stay for measuring. How to train and measure: [lab/training](../../lab/training/README.md).

  </details>
- **Say "Promo card, not in the list" instead of "possibly custom"** if the card shows a promo mark, as new promos are missing in the list for a while. `small` [44](44-own-models.md)
  <details><summary>Details</summary>

  - Example: Gastly `168/M-P` (`examples/m-p-168_gastly.webp`), an official card. On 2026-12-30 TCGdex had 132 cards of `M-P`, up to 164, 32 numbers in between missing, none with a picture.
  - Its number was read as 164/191, so the reason "the number belongs to another card" was wrong too. On a card with a promo mark, a number that does not look like one of a promo should be no reason.
  - *Official* cannot be confirmed for such a card yet, see *Choose a card that was not suggested*.

  </details>
- **Official cards painted over:** a card whose art is not in the list gets the hint *possibly custom* in 199 of 306 trials, and is taken for an official one in 46. `photos` [44](44-own-models.md)
  <details><summary>Details</summary>

  - Measured with official cards taken out of the list, as there are few real custom cards. More photos of custom cards would show how good the hint is for them.

  </details>
- **Read the values:** *Fighting ×2* for the weakness, *2* for the retreat cost, *050/185* for the number. `wish` `big`
  <details><summary>Details</summary>

  1. Energy symbols in weakness, resistance and retreat, with the templates `icons.py` has for the type, and how many there are; the regulation letter, from the cut-outs; the Japanese rarity letters since Black & White (C, U, R, RR, RRR, SR, HR, UR, AR, SAR, S, SSR, CHR, CSR, K, ACE …). Other rarity symbols are done ([card-info.md](../card-info.md#rarity-symbol)). What they mean: [Elite Fourum](https://www.elitefourum.com/t/the-different-rarity-symbols-in-pokemon-card-sets-explained/46673), [Bulbapedia](https://bulbapedia.bulbagarden.net/wiki/Rarity_(TCG)), [Samurai Sword Tokyo](https://samuraiswordtokyo.com/de/blogs/news/japanese-pokemon-card-rarities-explained) (Japanese letters, large pictures).
  2. Digits: HP, number, damage, ×2, −30, with templates per era or the optional OCR model.
  3. Free text: name, attacks, illustrator, Pokédex text. Needs an OCR model for all languages, as an optional download.
  - TCGdex has the truth for all of it, and number with set code also gives the official identity.

  </details>
- **Art beyond the window** as a mask, for cards whose picture reaches over the frame (Raikou *Amazing Rare*, ex and V cards). Output: a transparent PNG. `wish` `big`
  <details><summary>Details</summary>

  - To try: compare with the empty frame of its kind, as what differs outside the window and touches it is art (the frames are only local, so the page needs edge averages of them); or the subject separation of line art. Leave out texts and icons, whose places are known.

  </details>
- **Correct values by hand** (type, stage, stamp names) and name an added stamp. [35](35-info-edit.md)
- **Edit mode:** snap to edges; different border widths per side; remove kept test data from the page. [35](35-info-edit.md)
- **The box of the HP is wrong on some full art cards.** `bug` [34](34-frames-icons.md)
  <details><summary>Details</summary>

  - A digit is joined with a line of the art. Too small or covers the lower half: `sm10/222`, `sm11/152`, `smp/SM69`; starts a few px too far right: `sm9/162`.

  </details>
- **`sma/SV58`: the row with the name is about 4 px too low,** as the energy type is found too low. `bug` [34](34-frames-icons.md)
- **Pokémon of XY *Evolutions* (`xy12`) are taken for XY,** so the places of their texts are wrong; its Trainer cards are told by their bar. `bug` [34](34-frames-icons.md) [54](54-structure-stamps.md)
  <details><summary>Details</summary>

  - Examples: `xy12/52`, `xy12/104`; `xy12/2` has no HP box. The set imitates the first ones and needs an era of its own: average print, places, icon templates.

  </details>
- **LEGEND and BREAK cards** only give a warning; the places of their texts are missing. [34](34-frames-icons.md)

## Card collection

- **Use the number endings of the Chinese gem packs** with the next update of the known cards. `small` [53](53-card-data.md)
  <details><summary>Details</summary>

  - `CBB1C` to `CBB7C` number each print: `0103/09` is card 01, print 03 of 09. So the ending differs within a set, and `lab/training/chinese.py` takes none for some of them, as it looks for one per set. The catalogue has it for each card in `tcgmikmoe.numberEnding`.
  - The prints of a card often have the same drawing and differ in foil, stamp or the pattern behind the text, so only the number tells them apart.

  </details>
- **Check the metadata of TCGdex:** run the extraction over all cards and list the differences for review. `wish` `big`
  <details><summary>Details</summary>

  - Compare type, stage, rule mark, era, trainer and stamps; show the card with the places in question beside both values. A difference can be a mistake of the metadata, the image or the recognition, so sort by similarity and leave out what is known ([lab/collection](../../lab/collection/README.md)). About 24,000 small images at 0.1 s are about 40 min in one process.

  </details>
- **Use the Simplified Chinese cards** (`data/collection/extra-data/tcgmikmoe`, 105 sets) also for places of the texts, set symbols and codes, and names for the metadata check. `wish`
  <details><summary>Details</summary>

  - Which card it is, is done. A local copy made by the user, may have a few errors.
  - The website excludes Claude in its robots.txt, so only this copy is used.
  - If TCGdex gets these sets, use its data for the recognition instead ([update](../../lab/training/README.md)).

  </details>
- **The catalogue as a page of the site:** the cut-outs of `out/catalogue/`, so far only local. `wish` `big`
  <details><summary>Details</summary>

  - Proposal: a local script exports small cut-outs (at most 256 px, WebP, about 1.2 MB) with an index of their sources to `src/web/public/catalogue/`, committed to git as the Pages build has no collection; loaded as needed, not for offline use. Without empty frames (closest to a template for fake cards) and vector files (partly from the official PDFs).
  - Other sites (pkmncards, Limitless, TCG Collector, tcg.mik.moe) show pictures with a notice like the one in *About*; that is transparency, not a permission. *About* says that the site contains no card pictures; that would have to change, name the sources and exclude the pictures from any code licence. Deleted pictures stay in the git history; a repository of their own would avoid that.

  </details>
- **Letters of the set codes:** T, K, W, R and 3 still come from a similar free font. `photos` [34](34-frames-icons.md)
  <details><summary>Details</summary>

  - Most useful are close-ups of codes with C, G, T, K, W, R and 3 (SCR, CRI, MEG, TWM, OBF, DRI), to check the letters drawn by hand and replace the others in `lab/icons/codes.py`.

  </details>
- **Set codes in other languages,** such as "SVP DE". [34](34-frames-icons.md)
  <details><summary>Details</summary>

  - `lab/icons/codes.py` can set any letters, but measures width and place on English cut-outs only. The Simplified Chinese codes are in `data/collection/extra-data/cardlists/` as pictures of 126 × 72 px.

  </details>
- **More stamps** (Regional Championships, Professor Program …), and more cards for Prerelease, Pokémon Center, GameStop and EB Games, which are known from two or three cards, so that new ones may be missed. Saved by hand; list in [lab/stamps/wanted.md](../../lab/stamps/wanted.md). `photos` [54](54-structure-stamps.md)
- **Stamps of *Play! Pokémon Prize Packs*:** no source with pictures; a scan or photo of a few cards would do. `photos` [34](34-frames-icons.md)
- **Empty frames have small leftovers.** [34](34-frames-icons.md)
  <details><summary>Details</summary>

  - White spots beside the type on *Darkness* (Mega Evolution), grey specks beside the type of Sword & Shield (*Fire*, *Darkness*), a white piece of the line below the HP on Sun & Moon. *Base* and *e-Card* have few cards and show smears around the header, the line below the window and the bottom edge, most on *Water*.

  </details>
- **Link the Japanese cards without a picture** to their western counterpart, by translated name, type, HP and attacks. [44](44-own-models.md)
- **Check the numbers of cards with the lists of [card-corner.de](https://www.card-corner.de/glory-of-team-rocket-card-list)** (named by the user), above all Korean ones: their trainers and energies often have another number than the Japanese ones. [44](44-own-models.md)
  <details><summary>Details</summary>

  - Check the usage policy of the site first.

  </details>

## Library and sharing

- **Tag many projects at once.** So far one by one. [55](55-library-tags.md)
- **Tags by themselves** from what card info knows (type, rarity, set), as a suggestion. [55](55-library-tags.md)
- **Names of Pokémon and trainers in the word list of the tags,** from `../card-data`; so far only the name of a card that card info found is suggested. [55](55-library-tags.md)
- **Show the tags in the other apps,** for example beside the name of an opened picture. [55](55-library-tags.md)
- **Synchronise between devices;** so far the backup file moves a library by hand. `big` [37](37-library.md)
- **Pictures of the backend (`examples/`) in the library.** [37](37-library.md)
- **"Share image" in Chrome on Android opens the app without the picture;** sharing a downloaded picture works. `bug` [19](19-share-target.md)
  <details><summary>Details</summary>

  - Reported by the user on 2026-12-30. The service worker takes every file of the request, so probably none is in it; the library now says so. Chrome has open reports of files that it drops before the app gets them, since version 153 ([561877898](https://issuetracker.google.com/issues/561877898), [560272217](https://issuetracker.google.com/issues/560272217)). Whether they are about this case is not known: check again after an update of Chrome.

  </details>
- **HEIC and HEIF photos:** the share sheet offers the app, but Chrome cannot decode them. [19](19-share-target.md)
  <details><summary>Details</summary>

  - Cheap: recognise them (`image/heic`, `image/heif`, `.heic`, `.heif`) and say why, with the hint to share as JPEG. `small`
  - Fuller: a WebAssembly decoder (libheif, a few MB), loaded only for such a file, its licence in *About*.

  </details>
- **"Open with" on the desktop:** `file_handlers` in the manifest and `window.launchQueue` (Chromium only). `small` [19](19-share-target.md)
- **iOS and iPadOS** have no share target for web apps; look again if WebKit adds it. [19](19-share-target.md)
- **The backend in a subfolder of a domain** (`https://example.org/cards/`). [38](38-qr-code.md)
  <details><summary>Details</summary>

  - The apps call `/api/…` at the root. The bridge client has a `base` already; it would have to come from the address of the page.

  </details>
- **Another port or address of the backend** for static pages and `npm run dev`. [38](38-qr-code.md)
  <details><summary>Details</summary>

  - A field in the picker's *No backend* dialog instead of the fixed `http://127.0.0.1:8765/`; for `npm run dev` a port from an environment variable.

  </details>
- **Print the LAN address and QR code** when the backend starts with `--host 0.0.0.0`. Under WSL2 it only knows its internal address. `small` [38](38-qr-code.md)

## All apps

- **Start a visit with a chosen preset.** Presets exist since [plan 50](50-presets.md); the last settings are still the start, and *Reset all* is one click. `small` [50](50-presets.md)
- **Offer the optional models after loading a backup.** `models.json` in the backup says which models were downloaded and switched on, with their hashes; loading ignores it so far. Offer the downloads with their size, and switch the models on as they were. `small` [50](50-presets.md)
- **A light theme.** The colours are tokens in `ui/base.css`, but icons and canvas drawings have fixed ones. `big` [32](32-webapp-cleanup.md)
- **The [known gaps](../ui-style-guide.md#known-gaps) of the style guide:** contrast of two status colours, reduced motion, messages that cover the floating panel. `small` [32](32-webapp-cleanup.md) [33](33-layout-guideline.md)
- **Small differences between the picker's `viewer.js` and `ui/stage.js`** when dragging, pinching and resizing. `small` [32](32-webapp-cleanup.md)
  <details><summary>Details</summary>

  - Pinch threshold and refit on resize in the picker, drag distance per pointer type in the stage. The viewers stay separate: mouse buttons, pixel-centre coordinates and point editing differ too much.

  </details>

## Tests, evaluation and build

- **Reference outlines made from the photo itself,** not adopted from the pipeline, so that known errors such as image01's bottom right show in `--compare`. `photos` [10](10-picks-cli.md)
- **`benchmark.py` and `regression.py` with the whole outline** (bend, corners) of the comparisons, not only the corners. [10](10-picks-cli.md)
- **`data/regression.jsonl` as input for `--picks` and `--compare`;** its bend has no card size. [10](10-picks-cli.md)
- **Type check of `tests/web/`,** probably with its own config and `strict: false`. On 2026-12-22 it gave 27 errors without strict, 182 with it. [16](16-build.md)
- **Shared types as `.d.ts` files,** if the JSDoc gets heavy. [16](16-build.md)
  <details><summary>Details</summary>

  - For the picker state, `Bend` or `Pixels`. Types only, never loaded by the browser. `.ts` sources are not planned: the backend serves `src/web/` unbuilt.

  </details>
- **Vite modes or extra configs for further outputs** (a library like the lab's); `lab/port-eval` as an npm workspace. [15](15-src-layout.md)
- **Debug grid in rows,** by the steps of the pipeline overview. It would make merging the grids of several images harder. `wish`

## Larger ideas

- **An SVG with the outline as a path,** in the format of the photo. `wish`
  <details><summary>Details</summary>

  - The layers of the pipeline could be groups that can be switched. Image embedded or linked; from the command line or as a download.

  </details>
- **The gradient field as a heatmap.** `wish` `small`
- **A style guide of the cards** per series, set, category and rarity: layout regions and colours. `wish` `big`
  <details><summary>Details</summary>

  - For synthetic and more realistic test images, and for finding cards that are less than half visible.
  - The full note is in `~/privat/pkmn/card-data/docs/plans/todo.md`, section *Larger ideas*, where the images and metadata are.

  </details>
- **Finding cards on crowded tables and in video,** where cards lie on top of each other, as at card shows. `wish` `big`
  <details><summary>Details</summary>

  - Start from the card finder (`--card-model`), which finds overlapping cards on photos; not tried with many cards or with video. Training pictures from all official images are possible.

  </details>
- **Group similar cards** (rather for the grouping project). `wish` `big`
  <details><summary>Details</summary>

  - Reprints: almost the same art with a stamp, another set symbol or a minor change.
  - Similar style: the same artist (the name on the card is the truth), themes (cartoony, clay, knitted, 3D render), groups of Pokémon, cameos, evolutions.

  </details>
- **Judge the card and the picture:** stickers and drawings on it, creases, bends, rips; glare and blur. `wish` `big`

## Parked

Tried without success, or unlikely to be worth it. Not part of the regular review; look here before proposing one of them again.

- **A higher work resolution for all photos:** the trace showed that it is not the cause of the missed cards. [23](23-framed-cards.md)
- **Screenshots as a kind of input of their own** (status bar, interface). Struck out by the user with a question mark. [23](23-framed-cards.md)
- **A saved card as the reference for the expected side.** Dropped, as it is confusing with several cards or if not all lie flat. [42](42-placement-aids.md)
  <details><summary>Details</summary>

  - Its proportions are exact for image24; its corners as the plane of a tilted photo gave 1.2 instead of 81 px off in the mockup.

  </details>
- **MediaPipe hands** (fingers are found by colour; it needs a visible palm) and **networks for transparent objects** (Trans10K, too heavy). Not tried. [07](07-occlusion.md)
- **A wider canvas for the colour crossings:** more background for the outside GrabCut. The edge crossings did not need it. [07](07-occlusion.md)
- **Speed of the JS path:** a smaller grabCut input, then threads via `coi-serviceworker`, before more WebAssembly. The site uses Pyodide. [13](13-port-eval.md)
- **Java:** JEP (CPython beside the JVM), or a port on bytedeco OpenCV with the same guards. [13](13-port-eval.md)
- **OCR titles in the browser:** `card-straightener title` stays on the command line; the browser needs only the text detector. [17](17-pyodide.md)
- **A web VM** like [minipg](https://progrium.github.io/minipg/) on [hyper9](https://progrium.github.io/hyper9/). `wish`
- **WebGPU for the models in the browser.** The drawing model failed on the GPU in Firefox on Windows and took the GPU away from the browser; of four small models only the upscaler gains clearly (4×). Only if it fits in seamlessly. [58](58-online-demo.md) [trial](../../lab/webgpu-eval/README.md)
- **GitHub Codespaces as a second demo,** for the web apps with the Python backend. Could cost something beyond the free quota. [58](58-online-demo.md)
