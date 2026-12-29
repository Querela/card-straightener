# To do: out of scope and later items

Collected from the plans, which now link here. Each section names the plan the items came from.

## 43 — Official cards ([43-official-cards.md](43-official-cards.md))

- New candidates for photos where none fits the card (foto03, foto10): choosing by the print cannot fix them.
- Average prints made from photos instead of scans.
- Strongly overlapping cards stay 10–40 % off with `--official` too: the part of a card that is covered counts against the match. Comparing only the visible part might help.
- Full-art cards in binder pages: some stay 6–13 % off.
- The model for era and category (`eras.npz`) could be learned from scans with slightly different cuts, so that it needs no second look at the card. It could also help the category, which is right on only 54 % of the Miror cards.
- Trainer cards from tight crops: category right on 56 % after `--official`, 74 % with a plain crop (before `info` took a second look).

## 42 — Placement aids ([42-placement-aids.md](42-placement-aids.md))

- Helper lines: lines of the user's own that points snap to, pinned or free, with a fixed length or angle. Tried in the mockup, still confusing to operate.
- A saved card as the reference for the expected side: its proportions (exact for image24), or its corners as the plane of a tilted photo (1.2 instead of 81 px off in the mockup). Dropped for now, as it is confusing with several cards or if not all lie flat.
- Corner angles while a corner is pinned.
- The perimeter and area of a measured polygon still stand at its centre, which can be outside when zoomed in (the texts of lines no longer do).

## 39 — Library structure and settings ([39-library-structure.md](39-library-structure.md))

- Use the measured needs of the tests (`tests/resources.json`) to run the parts that fit side by side. In one trial with a single file, one thread for OpenBLAS and two to four for OpenCV saved about 30 % of the processor time at the same duration (`OPENBLAS_NUM_THREADS`, `OPENCV_FOR_THREADS_NUM`); files that use many cores, such as `test_icons.py`, are not tried.

## 37 — Library ([37-library.md](37-library.md))

- Synchronising between devices (the backup file moves a library by hand); the pictures of the backend (`examples/`) in the library.

## 36 — Measuring in all apps ([36-measure-all.md](36-measure-all.md))

- Measuring in print bleed's *Compare methods* view.
- mm in the picker, from the straightened position on the card.
- Keep measurements for a card, or draw them into a saved picture.

## 01 — Detection pipeline ([01-pipeline.md](01-pipeline.md))

- A learned card segmenter. The pipeline accepts extra candidate sources, so one can be added without touching scoring. A general model is no substitute: Mirage was tried in [lab/mirage-eval](../../lab/mirage-eval/README.md) and changed no result.
- Multiple cards per photo: only one card is extracted (two side by side: the best outlined one, with a warning).
- Using the corner evaluator to move the outline (e.g. outer black border on a dark background, image26). Partly done in 05: the corner anchor moves a side's end onto a clearly visible corner; image26 is fixed with `--depth`.
- Folded or creased cards: de-bending models one smooth (cubic) profile per side.
- `--width` with "auto" option, parity with picker web app to use the photos original resolution?

## 02 — Interactive edge/corner picker ([02-picker.md](02-picker.md))

Kept in [02-ideas.md](02-ideas.md) order.

- Snap-to-edge: drag a corridor, points snap to the strongest gradient (needs a JS gradient pass or a bridge endpoint using `refine.fit_side`), then thin the points to a few distinctive ones while keeping the full set.
- A mesh warp (piecewise affine over the triangles of [../outline.md](../outline.md#triangle-mesh)) for strongly bent cards, as an alternative to homography + bend.
- Curve editing in the picker: drag Bézier handles and corner arcs (the 8-segment form of [../outline.md](../outline.md#bézier-segments)).
- Snap to grid / snap to line intersections. Automatic corner detection from a sharp angle change.

* switching to a new image should reset "Add: Edge point" (and not keep bend guide etc.), other options like "Aid: ..." can be kept

## 03 — Print bleed ([03-bleed.md](03-bleed.md))

- Known limitation (from the outcome notes): on cards straightened from photos whose corners are rounder than the standard outline, mirror reflects leftover background into small star shapes at the bleed corners. *Ignore edge* (`--inset`) of a few px works around it.

## 04 — Card outline representations ([04-outline.md](04-outline.md))

- The "not now" items of section 3 (curve editing with Bézier handles and rounded corners, using guides for the browser output warp, a mesh warp) are merged into the 02 items above. The guides now drive the browser output ([09-curved-edges.md](09-curved-edges.md)); curve editing and the mesh warp remain.
- Investigate image10 (from the outcome notes): the detected left side (upper half) includes background; the measured outline shows it.

## 05 — Regression guard and corner anchor ([05-corner-anchor.md](05-corner-anchor.md))

- image01 (top-loader): the bottom's middle and BR end still sit 4–6 px out, on the loader's inner line. The BR corner gives no clear arc to anchor on. Main idea (the user's original intent for corner-based detection): choose the line by the corners. A sleeve, top-loader or frame adds parallel lines outside the card, and they can be stronger than the card edge. The rounded corners belong to the card, so the card's edge joins its corner arcs smoothly, while a line further out meets them with an offset or a break. Score each candidate line of a side (refine's `max` / `outer` / `near` peaks, or every strong parallel line) by how well it continues into the visible arcs at both ends, and take the line that joins them. This changes which line is fitted; the corner anchor only bends a side's end afterwards. Other ideas: prefer the `near` rule when `outer` wins only a near-tie, or let an anchored corner pull the whole side, not only its end. Measured on image01 (2026-12-18): the photo is 800 × 800 px with the card about 544 px wide. BL is clear: its corner sits 4 px inside the fitted bottom, and the loader line meets it about 11 px too low, so the corner check would reject that line there. BR is not: the dark blue card meets a brownish background of similar brightness. Its arc scores about 0.6–0.85 (tolerant template, out of 1) whether the corner is placed on the loader line or on the card's visible rim about 11 px higher. Along the bottom, every line candidate that follows the card (BL −4 → BR −12) is weaker than the loader lines (edge support 1.4 vs 2.0–2.6). So the idea needs a sharper photo, or a top-loader photo with clear corners at both ends, to be tested. On image01 it would not move BR.
- image15: the left side's upper two thirds follow a blurred blue object behind the card (`outer` peak rule). Ideas: reject an `outer` peak whose edge is much blurrier than the card's other sides, or check that the strip it adds looks like the card.
- image08: `--align auto` rotates by −0.59° to level the print, which shows background at TR and on the upper left. With `--align edges` the print measures −0.33°, but the same card in image09 gives +0.13°, so the skew comes from image08's outline, not from the print. `--align edges` removes the background, but the lower-left side then looks slightly distorted. Postponed; until then pass `--align edges` by hand if needed. Then record image08 in `data/regression.jsonl`.

## 06 — Measuring grid in the picker ([06-measure-grid.md](06-measure-grid.md))

- The ruler numbers along the top of the image can sit under the measure panel at the top left.

* information on the measure lines (e.g., distance) are centered, for high zoom levels, those information might be out of the visible canvas

## 07 — Occlusion mask ([07-occlusion.md](07-occlusion.md))

- Use the mask during detection: drop refinement samples and corner checks under an occluder, and let a side's fit ignore the stretch a finger covers. The mask is diagnostic only so far.
- Clear acrylic stands: found from their edges since 07b (image01, image13); image14's small hooks only with `--edge-model` (07c). Without the model, ideas for image14: a veil (lighter, less saturated) over the strip between two crossings; the stand's legs below the card.
- `--edge-model` speed: TEED takes about 0.5 s on the four strips around the outline (corners are run twice; strips could be cut to the sides' middle parts, or run at half resolution). Its effect was measured on 10 occluders only: watch for edge shapes on new photos (the flank rule `EDGE_FAR_OUT` separates real hooks, 23 px or more out, from art breaking through the frame, 13–17 px, by a small margin).
- image13 with `--edge-model`: the lip strip reaches about 8 px higher than the stand's front plate.
- Segmenters as refiners (07c): MobileSAM, prompted with a point inside a found region and negative points on the clean card nearby, grew image14's hooks to their full area (33 % → 85 %) and changed nothing else; +1.1 s. Worth another look with more clear-stand photos. On their own (box prompt: occluded = card minus segment) segmenters are unreliable: they treat a card's border as an object of its own (image03, image16).
- A "possible" level in the mask (grey) for candidates the keep rule rejects: measured in 07c, it adds recall only without the edge model, and marks holo cards (image05, 06, 10) and image25. Reconsider with more examples.
- Not tried: MediaPipe hands (fingers are found by colour; the palm detector needs a visible palm), transparent-object segmentation (Trans10K-style models: too heavy).
- The wide canvas for the colour crossings: more background around the card for the outside GrabCut (the edge crossings did not need it; see 07b in the plan).
- Objects lying entirely inside the card (a coin, a sticker): not found, since nothing crosses the outline. Needs examples first; likely many false positives on card art.
- Occlusion in the output: flag or inpaint the covered pixels of the card image (the mask `<name>_occlusion.png` is already aligned with it), or hand it to the bleed tool as pixels to ignore.
- Synthetic occluders: irregular shapes (fingers as curved blobs, stand legs, a second card, coins), and stand bars that reach further below the card (now they often end a few pixels below its edge, so nothing crosses the outline there). Changing the renderer changes the corner benchmark's scenes, so do it with a new baseline.
- A picker legend for the occlusion layer: region names and sizes, like the candidates legend.
- A glare or lighting quality map of the card image (not an occlusion, and not part of the detection): where highlights clip, where light is uneven. Related: the `glare` warning fires on 8 of the 9 official `2M6P_*` scans. These are digital renders without real glare, so the warning reacts to bright artwork (foil, gold). Skip the lighting checks for official / flat digital renders, or tell bright print from clipped light.
- Observed on the new official scans (`2M6P_*`, flat, all extracted correctly): the layout classification finds no text on the BREAK card (`2M6P_Classic_EN_9-2x`, text rotated by 90°, labelled `art_only`) and only part of it on the connected-art card (`2M6P_Classic_EN_20-2x`, horizontal and vertical text). A stamp detector (the 30th-anniversary Pikachu stamp) is a later idea.

## 11 — Visibility groups in the picker ([11-visibility.md](11-visibility.md))

- Edge lines as faint dotted lines, as a third state between shown and hidden (the prompt's idea; hidden completely was chosen for now).
- Keep the checklist in localStorage across page reloads (now it is kept only for the next image).
- Add to the nearest edge: a click adds its point (edge point or bend guide) to the edge whose line is nearest the click, instead of the active edge. Only once every edge has 2 points, so all four lines exist; until then the active edge and its automatic advance stay as they are. Bend guides profit most, since they are placed along one edge's curve.
- A warning for an edge point far off its line (e.g. image08's left edge, 35 px out, which tilts the line and moves the corner), beyond the residual label shown on click.

## 12 — Corner points and arc guides by hand ([12-corner-kinds.md](12-corner-kinds.md))

- With *Add: Corner*, a click on an unpinned corner's marker (the crossing of the edge lines) opens its menu instead of pinning there; *Pin here* in that menu, or a drag, pins it. Only *Arc guide* lets clicks pass the markers.
- An arc guide placed by hand is taken as it is. It could snap to the 45° point of the corner's rounded edge (strongest gradient along the diagonal), like the snap-to-edge idea under *02*.

## 13 — Detection in the browser ([13-port-eval.md](13-port-eval.md))

- Speed of the pipeline in every runtime (plan 13, phase 5c): `np.intp` in `candidates.sample` done in plan 14 (float32 measured and dropped), vectorised `line_quads` done in plan 23; still open: scoring many candidates per call instead of thousands of small NumPy calls; guarded by `scripts/regression.py check`.
- Speed of the JS path: a smaller grabCut input, then threads via `coi-serviceworker`, before more of our own WebAssembly.
- Java, if needed: JEP for reuse (native CPython beside the JVM), or a port on bytedeco OpenCV with the same guards.

## 10 — Picks as CLI input, comparison ([10-picks-cli.md](10-picks-cli.md))

- `benchmark.py` / `regression.py` taking the whole outline (bend, corners) from these comparisons, not only the corners.
- The picker reading `compare.jsonl` / the diff mask as a layer.
- `data/regression.jsonl` as an input format (its bend has no card size).
- Reference outlines made from the photo itself (not adopted from the pipeline), so known errors such as image01's bottom right show in `--compare`.

## 14 — Faster `candidates.sample` ([14-sample-speed.md](14-sample-speed.md))

- Not in scope (the user chose intp and float32 only): scoring many candidates per call in `score_quad` instead of thousands of small NumPy calls; `complete_side` (2,309 `ratio_at` calls per photo).

## 15 — One `src/` and one `tests/` ([15-src-layout.md](15-src-layout.md))

- further outputs (Pages vs. bridge, a library like the lab's) become Vite modes or extra configs; `lab/port-eval` could become an npm workspace of the root `package.json`.

## 16 — Build system for the web apps ([16-build.md](16-build.md))

- the type check of `tests/web/`. On 2026-12-22 it gave 27 errors without strict (fixture data as `number[]` instead of `[number, number]`, state literals with `mode: string`), 182 with strict (mostly "possibly null" after an assert). So probably a separate config with `strict: false` for the tests.
- Shared types as hand-written `.d.ts` files (types only, the browser never loads them, so no transpiling), if the JSDoc for the picker state, `Bend` or `Pixels` gets heavy. `.ts` sources are not planned: the backend serves `src/web/` unbuilt, and browsers do not run TypeScript.
- ~~`npm run dev` starts in static mode when the backend is not running yet (Vite's proxy answers 502); reload after starting `card-straightener picker`.~~

## 17 — Detection in the browser ([17-pyodide.md](17-pyodide.md))

- `imageio.from_pixels` drops an alpha channel that is opaque everywhere (a decoded JPEG has none), while `load_image` keeps the alpha of an opaque RGBA PNG file. Results are the same on the regression set; align the two if a difference ever shows up (e.g. `warnings` about transparency on flat scans).
- Pyodide start-up: a memory snapshot would cut the 3–4 s, once Pyodide makes it public API.
- Detection in the browser per photo is 5–10 s (with depth ~+5 s); the pipeline speed items under *13* help here most.
- Text recognition (OCR rec/cls) is not offered in the browser (`ModelFile.browser`): the layout notes need only the detector. Titles (`card-straightener title`) stay a CLI feature.
- `about.json` of the bridge has no build date; the version comes from the installed metadata (`uv sync` after a version bump).
- Firefox and Safari: depth and text detection should work (no JSPI needed), TEED reports "not used"; only Chromium is in the e2e checks.

---

## 18 — Edges tab in the picker ([18-edge-grid.md](18-edge-grid.md))

- The placements not chosen (mockups in the plan): the edge grid instead of the photo (a *Photo | Edge grid* view switch with the full ring), two columns (photo and ring side by side), and a *Card-aligned* mode of the measuring grid drawn on the photo (lines parallel to each side, numbered by the distance from the outline).
- All four sides at once (the full ring of `edge_grid.jpg`) in a wider panel or a pop-out window.
- Keep the chosen side and window in localStorage across reloads.
- Measure inside a tile (two clicks: a distance in output px), ~~or copy the readout with `C` as the measuring panel does~~.
- Animation or grid border around selected (or all) tiles in input photo.
- A 4 corners tiles only mode (besides T/L/R/B)

## 19 — Shared images in the installed app ([19-share-target.md](19-share-target.md))

- Desktop "Open with" for image files: `file_handlers` in the manifest and `window.launchQueue` (desktop Chromium only).
- iOS/iPadOS: no share target for web apps in Safari; revisit if WebKit adds it.
- HEIC/HEIF photos: the share sheet offers the app (`image/*`), but Chrome cannot decode them, so the library says only that this browser cannot read it. Cheap: recognise them (`image/heic`, `image/heif`, `.heic`, `.heif`) and say why, with the hint to share as JPEG. Fuller: decode them in the browser with a WebAssembly HEIF decoder (libheif, a few MB, loaded only for such a file, its license in About).

## 20 — Several cards in one photo ([20-multi-card.md](20-multi-card.md))

- Per-card reference quads in `data/annotations.jsonl` (a `card` index) and the corner error per card in the benchmark; the evaluation counts cards only so far.
- ~~Click-to-select a card on the picker's canvas (clicks add points there; the selection is in the info panel).~~
- `candidates.overlap` uses `cv2.intersectConvexConvex`, which returns 0 for overlapping quads whose sides nearly coincide (OpenCV 5.1, found on image03 in phase 2). `prefer_single_card` relies on it (`overlap ≥ 0.85`), so a pair could be missed; switching it to `cards.overlap` may change primary results, so measure with `regression.py check` first.
- Grid completion (phase 3, skipped): proposals at the grid positions of found cards (shift by the neighbour step, the 4th corner of an L of three cards), accepted with relaxed gates since they are implied by other cards; measured on foto11 (score 0.43, weakest side 0.51), see the plan. A local re-detection per region (~3 s) did not help. Needs more grid photos.
- foto01 (cards in top-loaders in a stand): the primary card is a landscape rectangle around two top-loaders, and the second listed card is a top-loader outline, not the card.
- A learned multi-card detector; cards partly hidden by another card (stacks, fans) as extra cards; video/live multi-card scanning.

## 22 — Several annotated cards per photo ([22-multi-annotations.md](22-multi-annotations.md))

- Browse and restore the history (`annotations.history.jsonl`) in the picker; today it is only a file.
- The per-card corner error in `scripts/cards.py` (it counts cards only); needs the multi-card photos annotated card by card.
- ~~The static (browser-only) picker has no saved annotations, so no *Saved cards*; picks there stay one set per photo (*Save: JSON*).~~
- ~~`upsert_annotation` rewrites the whole file on every save; fine for hundreds of records, not for many thousands.~~

## 23 — Cards in frames, screenshots and stands ([23-framed-cards.md](23-framed-cards.md))

- foto03 (card in a Reddit image box) and foto10 (card in a slab bag's window): the card inside has no precise, card-shaped candidate; its top and bottom edges are weak in the grey image, the foreground and the Lab a*/b* channels. A full-resolution second detection inside the frame found foto10's card (IoU 0.99) but cost ~2 s per photo and did nothing for foto03 (measured in phase 3b, not kept). Maybe: complete a strong inner candidate's weak sides from the card ratio and its corners, or edge evidence along the expected side.
- foto01 card 4 (15 %) and foto08 card 3 (11 %): found, but rough; their best candidates are 0.81 / 0.85 IoU.
- A learned card detector; a higher work resolution for all photos (the trace showed it is not the cause here).
~~- Screenshots as a recognised input kind (status bar, UI detection).~~ (?)
- ~~New annotations of further photos.~~ (?)


## 25 — Every skip reaches every card; per-card scores in the ablation ([25-ablation-cards.md](25-ablation-cards.md))

- The depth map (`full+depth`) hurts the real photos now (3.05 → 5.96 %): foto01 loses cards 1 and 2 (card 1 4.3 → 100 %, card 2 9.7 → 65 %) and foto07 jumps 0.6 → 76 %; but it fixes foto03 (25.1 → 0.5 %), the card in a Reddit image box. Worth a look: why depth helps there (the image box's edges?) and whether that signal can be used without the model, or depth only as a tie-breaker.

## 26 — Full-image scans ([26-full-image-scans.md](26-full-image-scans.md))

- The pipeline's outline of a flat scan is 0 … width, but in the picker, where whole numbers are pixel centres, the image border is −0.5 … width − 0.5 (used by *Image edges*). An adopted flat scan is therefore half a pixel off the border. Not visible in practice; changing it would touch the flat output of every scan.
- Scans with a white border on white corners are not recognised as flat (`--flat yes` or *Image edges* help).

---

## 27 — Debug images and layers for the steps that have none ([27-step-layers.md](27-step-layers.md))

Seen in the new pictures, not looked into further:

- image28: the right side sits on an inner line. The snap finds the edge 23 px outside, but rejects it because it "runs on past the corners" (a busy background there); the corner anchor then moves only the BR end, and TR is dropped because its best shift lies at the edge of the search window. The outline ends up bent instead of moved.
- `glare_frac` counts the square corners outside the card's rounded outline (image22: white background there) and white print (its moon). Leaving out the corner pockets would be simple.
- foto01, card 4: levelling turns the top side by +0.86° because it is weakly supported, then the alignment rotates the whole card by −0.90°. Whether both together are better than either alone has not been checked.
- Not worth a picture: the flat check and the pose (a yes/no and a few numbers).

## 28 — Preview icons in the menus ([28-menu-icons.md](28-menu-icons.md))

- Thumbnails of the images in the picker's image list (now: an icon in the headings *Photos* and *Official scans*). Needs small versions from the backend (cached, with the photo's rotation applied), loaded only for the visible rows, so that a long list stays fast.

---

## 30 — Line art from cards ([30-lineart.md](30-lineart.md))

- A print page (A4 / Letter, orientation, margins), printed directly or saved as PDF.
- Generative models (ControlNet and similar) that redraw the art or complete hidden parts, as Gemini did in the user's example.
- Filling the gaps under printed text, unless simple inpainting turns out good enough (phase 1).
- Naming the Pokémon. Photos as input: straighten them first.
- Art window as a layer of the picker and as a download (*Save: art only*), with correction by hand; collect the corrected windows to improve the layout templates (`art.py`, [lab/layouts](../../lab/layouts/README.md)).
- Card frames, border styles and icons from the local collection: plan 34 ([34-frames-icons.md](34-frames-icons.md)).
- Use the layout templates or a classifier trained on the local card collection in the picker as well (era, kind of card, right way up, is it a card at all); see [lab/layouts](../../lab/layouts/README.md).

* show loading spinner for later steps in Setp images (top right corner) when reprocessing after parameter change
* allow processing only of the current step/layer for quicker iteration when testing parameters without running the following layers; allow to incrementally update steps when processing continues
* left/right stepper fo got through layers with side panel closed (so image canvas is larger), at bottom right of canvas (similar to minimap stylistically, `[<][Step N][>]`)

## 35 — Edit mode for the boxes ([35-info-edit.md](35-info-edit.md))

- Correcting values (type, stage, stamp names), and naming an added stamp.
- Snapping to edges; different border widths per side; removing kept test data from the page.

## 34 — Card frames, borders and icons ([34-frames-icons.md](34-frames-icons.md))

- XY *Evolutions* (`xy12`) imitates the first sets but is recognised as XY, so the places of its texts are wrong (`xy12/52`, `xy12/104`; `xy12/2` has no HP box). It needs an era of its own: an average print, a table of places, and templates of its icons.
- HP on full art, where a digit is joined with a line of the artwork: the box is too small or covers the lower half (`sm10/222`, `sm11/152`, `smp/SM69`; on `sm9/162` it starts a few px too far right).
- `sma/SV58`: the row with the name is placed about 4 px too low, as the place of the energy type is found that much too low.
- Set codes: larger samples of T, K, W, R and 3, which still come from a similar free font. The user may take a few sharper pictures of real cards (idea of 2026-12-27): most useful are close-ups of codes with C, G, T, K, W, R and 3 (SCR, CRI, MEG, TWM, OBF, DRI), to check the letters drawn by hand and to replace those of the free font in `lab/icons/codes.py`.
- Set codes in the other languages ("SVP DE"; the Simplified Chinese ones are in `data/cardlists/` as pictures of 126 x 72 px): `lab/icons/codes.py` can set any letters, but measures width and place on cut-outs, and those are only in English so far.
- *Play! Pokémon Prize Packs*: cut-outs of their coloured stamps. No source with pictures so far; a scan or photo of a few of these cards would do.
- Empty frames: small leftovers in the header, such as white spots beside the type on *Darkness* (Mega Evolution, white HP on black) and grey specks beside the type of Sword & Shield (*Fire*, *Darkness*); a white piece of the line below the HP on Sun & Moon. *Base* and *e-Card* have few cards and show smears: around the header, the line below the window and the bottom edge, most on *Water*.
- LEGEND and BREAK cards: the places of the texts. For now they only give a warning.
- Wrong images in the collection: 154 Japanese cards have the image of an English card, as the ids of their sets differ only in upper and lower case. Left out here ([common.py](../../lab/collection/common.py)); the grouping project uses the same images and should know.

## 33 — Layout guideline ([33-layout-guideline.md](33-layout-guideline.md))

- Differences between the apps without a clear reason: the key of the view (`V` in line art, `C` in print bleed), the text on the picture during work (not in the picker), and messages that cover the floating panel on a phone.

## 32 — Web app cleanup and shared components ([32-webapp-cleanup.md](32-webapp-cleanup.md))

- Align small differences between the picker's `viewer.js` and `ui/stage.js`: pinch threshold and refit on resize in the picker, drag distance per pointer type in the stage. The viewers stay separate: the picker's mouse buttons, pixel-centre coordinates and point editing differ too much.
- A light theme. The colours are tokens in `ui/base.css`, but icons and canvas drawings have fixed ones.
- The remaining *Known gaps* in [../ui-style-guide.md](../ui-style-guide.md#known-gaps): contrast of two status colours, reduced motion, toasts over the edges panel.

## 31 — Pen palettes ([31-pen-palettes.md](31-pen-palettes.md))

- Palettes as CSV; editing colours in the page.
- Ticks of the pens somebody owns, shared between devices.
- Mixing or layering pens to reach colours that no pen has.
- Measure real pens from a photographed swatch sheet (the pipeline can straighten it).
- More brands: needs a table or a picture of the colours.

## Spontaneous ideas

- using outline points create simple SVG in format of the original photo where the outline is the path; additional features could be adding each of the signals/layers from the pipeline as separate SVG groups (which could be controlled via javascript, -> visibility); image could be embed or relative import; either as python CLI extract card result or in webapp as download
- debug grid as 2D with rows according to steps described in the pipeline overview SVG; but it would also make it more difficult to just merge multiple grids from different images together.
- gradient field as heatmap?
- next level: "in-browser workflow management", storage of uploaded photos, their annotations; history and bulk upload/download; handover to different tools (e.g., picker -> bleed)
- parity check between webapp and python pipeline?
- web vm like https://progrium.github.io/minipg/ via https://progrium.github.io/hyper9/ ?

## card info webapp

In plan 34 ([34-frames-icons.md](34-frames-icons.md)), phases 4 and 7.

- the border, stamp, set logo stuff as its own web app
- Input is a card image, and it uses the known features to show where the art window is (also for extraction) and information which set/stamp it is
- Outputs: card art window/...; set/logo location; border type; card type; ...
- **Official identity of a card** (idea of 2026-12-27): match the picture (image hash), narrowed down by the recognised era, type and stage, against the known card images of TCGdex, or malie.io where those are sharper. Then show set, number and name, and link to TCGdex and maybe other websites. To clarify first: what may be published (hashes, no pictures), the size of the index for the static page, reprints with the same art (only the set symbol and number differ), cards in other languages. Addition of 2026-12-29: the answer should be a confidence and the next candidates, as in other card apps, and work on straightened photos, not only on scans; sources TCGdex, malie.io, tcgmikmoe.
- **Custom cards** (idea of 2026-12-29): tell whether a card is official or custom, by no close match among the known cards (previous point) or by missing or odd features. Some custom cards are official ones painted over (often energy cards), so the category of the card underneath can be right although the art is not. The thresholds need tuning: glare and a wrong outline also weaken the match, so compare with official cards in photos (`foto02`, `07`–`11`), not only with scans.
- **Read the values** (idea of 2026-12-27): turn each piece of the card into text or a value, such as *Fighting ×2* for the weakness, *2* for the retreat cost, *050/185* and *Amazing Rare* for the number. In steps, from easy to hard: (1) energy symbols in weakness, resistance and retreat, with the templates that `icons.py` has for the type, and how many there are; the regulation letter, from the cut-outs (the rarity symbol is done, except the Japanese letters since Black & White (C, U, R, RR, RRR, SR, HR, UR, AR, SAR, S, SSR, CHR, CSR, K, ACE …), see [card-info.md](../card-info.md#rarity-symbol). What the symbols mean, by era and language: [Elite Fourum](https://www.elitefourum.com/t/the-different-rarity-symbols-in-pokemon-card-sets-explained/46673), [Bulbapedia](https://bulbapedia.bulbagarden.net/wiki/Rarity_(TCG)), and for the Japanese letters with large pictures [Samurai Sword Tokyo](https://samuraiswordtokyo.com/de/blogs/news/japanese-pokemon-card-rarities-explained)). (2) Digits: HP, number, damage, ×2, −30, with digit templates per era or the optional OCR model of the detection. (3) Free text: name, attacks, illustrator, Pokédex text; needs an OCR model for all languages, as an optional download. TCGdex metadata is the ground truth for all of it, and number with set code also gives the official identity.
- **Art beyond the window** (idea of 2026-12-27): an extended art window for cards whose picture reaches over the frame (e.g. SWSH Raikou *Amazing Rare*, ex and V cards), as a mask instead of a rectangle. To try: compare the card with the empty frame of its kind, as what differs outside the window and touches it belongs to the art (the frames are only local, so the page would need edge averages of them); or the subject separation of the line art page. Texts and icons over the art have to be left out, their places are known. Output: a transparent PNG.
- **Simplified Chinese cards** (`data/tcgmikmoe`, a local copy with images and data of 105 sets, made by the user; may have a few errors): not used yet. Places of the texts, set symbols and codes in that language, and names for the metadata check. The website itself excludes Claude in its robots.txt, so only this copy is used.
- **Catalogue as a page of the site** (idea of 2026-12-27, not planned yet): the cut-outs of `out/catalogue/`, which is only local so far. Proposal: a local script exports the small cut-outs (at most 256 px, WebP, about 1.2 MB) with an index of their sources to `src/web/public/catalogue/`, committed to git as the Pages build has no collection; loaded as needed, not for offline use. Without empty frames (closest to a template for fake cards) and vector files (partly from the official PDFs). Other sites (pkmncards, Limitless, TCG Collector, tcg.mik.moe) show pictures with a notice like the one in *About*; that is transparency, not a permission. To change then: *About* says that the site contains no card pictures, and the notice should name the sources and exclude the pictures from any code licence. Deleted pictures stay in the git history; a repository of their own would avoid that.
- **Quality check of the metadata** (idea of 2026-12-27): run the extraction over all TCGdex cards and compare it with their metadata (type, stage, rule mark, era or series, trainer, stamps). A report of the differences for manual review: the card with the places in question highlighted, beside it a table with both values. A difference can be a mistake of the metadata, of the image (see the 154 wrong ones in [lab/collection/README.md](../../lab/collection/README.md)) or of the recognition, so sort by similarity and leave out what is known. About 24,000 small images at 0.1 s are about 40 min in one process.

* check robustness against "picker" perspective corrected cards?
  - help with validating in "picker"/extract pipeline processing using known layouts/icons/...
  - First measurement (2026-12-29, 75 synthetic scenes with known truth, 51 annotated cards): with the true corners `info` gives the era, category and layout of the scan in 73, 73 and 75 of 75 scenes. A layout is found on all 53 scenes detected within 1 %, but on 8 of 16 that are 2 % off or more (true corners: 16 of 16). Real photos: 18 of 27 good outlines, 2 of 18 bad ones; for 8 of the 18 bad ones the layout matches the annotated outline better, for none worse. So a found layout speaks for an outline, a missing one says little (custom art, glare), and comparing a few candidate outlines of the same photo is more promising than a fixed threshold. `era` nearly always answers, also on bad outlines (another era than with the annotated outline in 13 of 18), so it is no sign of a good one.

## 38 — QR code of the address ([38-qr-code.md](38-qr-code.md))

- The backend in a subfolder of a domain (`https://example.org/cards/`): the apps call `/api/…` at the root. The bridge client has a `base` for it already; it would have to come from the address of the page.
- Another port or address of the backend for static pages: a field in the picker's *No backend* dialog instead of the fixed `http://127.0.0.1:8765/`, and `npm run dev` with a port from an environment variable.
- The backend could print its LAN address (and the QR code) when it is started with `--host 0.0.0.0`. Under WSL2 it only knows its internal address.

## other project ideas - likely out of scope here?

- gather all official pokemon images
  - train a classifier for card detection
    - card detection should preferably also work with half of the card missing (e.g. on card shows often crowded and cards are layered on top of each othe), either horizontally or vertically
    - lots of card scanners out there, some open-source, some closed-source, investigate approaches
      - static/live images (videos)
      - single, multi card detection
  - cluster/group similar cards
    - either cards that have almost the exact art but differ in that they have stamps or different set icons, or some really minor modification --> goal is the detection of reprints
    - cards with similar style
      - cards from same artist (--> gold standard is the artist mentioned on the card, usually)
      - cards with a theme: cartoony, clay doll, knit doll, 3d render, ...
      - different types like groups of pokemon, cameo, evolutions
  - use it to detect card quality
    - occlusion detection
    - card modifications: stickers, drawings
    - card condition: creases, bends, rips
    - image quality: glares, blurs, ...

* card style guide per series, set, category and rarity: layout regions and colours, for synthetic card images and for detecting and locating cards (also with less than half visible). Noted on 2026-12-24; the full note lives in `~/privat/pkmn/cards-database-grouper/docs/ideas.md`, section "Card style guide", where the card images and metadata are.
  - also for more realistic test images?
