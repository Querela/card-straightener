# Plan 18: card-aligned edge grid in the picker (side panel tab "Edges")

Prompt: [18-prompt.md](18-prompt.md). Status: **done**. Branch: `plan/18-edge-grid`.

## Progress

- [x] 0. Branch `plan/18-edge-grid`, plan stored (this file, the prompt, README row)
- [x] 1. Tile geometry as pure functions, with unit tests
- [x] 2. The *Edges* tab: rendering, side switch, readout, click to locate, wired into the app
- [x] 3. e2e checks, help, docs, todo, outcome, then ask how to merge

**Resume here:** all phases done; only the merge is open (ask: squash / `--no-ff` / the user merges). Phase 1 done: `src/web/picker/edgegrid.js` (pure: `spot`, `tileWindow`, `sideTiles`, `tileReadout`, `gridSteps`, `cardOutline`, `cardMapper`, `tilePixels`, `roundEven` for Python's rounding of the ¾ points; and the panel factory), `samplePixel` in `src/web/lib/warp.js` (used by `rectify`), `tests/web/edgegrid.test.js` (8 tests). Deviation from the design: the tiles are about 150 CSS px, not 400 px as in `edge_grid.jpg`, so *Zoom* became *Window* (±20, ±40, ±80 px) and the grid and label steps follow the tile size (`gridSteps`: lines ≥ 5 CSS px apart, labels ≥ 24; at ±40 the grid is 5 px and labels every 20) instead of a *Grid* select. Checks: node 82, check green. Phase 2 done: the tab in `index.html` (side buttons, *Window*, size, readout, 5 tile figures and the legend as the sixth cell), block `edge-grid-panel` in `style.css`, wiring in `app.js` (`edgeGrid` beside `preview`; `update` with the preview on points/pinned/arcs/image, `setVisible` from the side panel's tab callback, `onLocate` → `viewer.zoomTo(max(scale, 4), p)`; `edgeGrid` and `side` on `CS.app`). `createPreviewPanel` got `settings()`: it syncs the width (Original follows the quad) and the radius from the arc guides without rendering, because the Output tab is hidden while Edges is open, and its width only followed the quad when it rendered. No announcement of Output option changes was needed (the options can only change while Edges is hidden; the tab reads them on every draw). The panel counts its draws (`renders`) for the e2e. `tests/e2e/e2e_picker.py` section `edge_grid` (10 checks, static mode: empty text, 5 tiles of the top side, every tile drawn, size in the Output tab's width, Right switches, readout format, click zooms to the side's middle (6.4 px off at scale 4), Window ±80, follows a moved point, no drawing with the panel hidden). Checks: node 82, check, `e2e_picker.py --skip-reconnect` 227/227.

## Context

The todo item from 06 asks for a card-aligned grid like `edge_grid.jpg` (`--debug`, `edge_grid_image` in `src/card_straightener/debug.py`): zoomed crops of the de-bent card at the corners and at ¼, ½ and ¾ of each side, with a 5 px grid numbered by the distance from the output outline (+ = outward). So far it exists only as a static debug image from the CLI. In the picker it updates with the points, so feedback like "BR: bottom −12, right −2" can be read off while the outline is adjusted.

Four placements were drawn as mockups with real crops of image07 (a private design canvas): a side panel tab, a view switch that replaces the photo, two columns (photo | grid), and a card-aligned mode of the measuring grid drawn on the photo. Chosen: **the side panel tab**. The photo keeps its full size, it is the cheapest to build, and the tab fits beside Output, Info and Layers. Its cost: one side at a time, tiles about 150 px wide in the 340 px panel, and the Output preview is hidden while the tab is open.

## Design

The tab, from top to bottom:

- Side buttons *Top*, *Right*, *Bottom*, *Left* (written out, in the edge colours of the edges panel; the active one bordered in its colour).
- *Zoom* (×3, ×5, ×8; default ×5) and *Grid* (1, 5, 10 px; default 5) selects, and the card width the numbers refer to ("card 750 px": the Output tab's width).
- A readout: the pointer over a tile as "top ¼: −6 across, +20 along" (across = distance from the outline, + = outward; along = from the tile's centre, as `edge_grid.jpg`). For a corner tile: "TL: top −3, left +1".
- A 2-column grid of 5 tiles with captions: the side's two corners and its ¼, ½, ¾ points (top and bottom left to right, left and right top to bottom; captions as `edge_grid.jpg`: "top 25% from left", "TL"). The sixth cell holds a short legend (yellow, white, red, click to locate).
- Click on a tile: the viewer centres the photo on the photo point under the pointer and zooms in (`viewer.centerOn`, `viewer.zoomTo`).
- Without 4 edges, or with a non-convex quad: the empty text of the Output tab ("Place 2 points on every edge …").

Tile contents, ported from `edge_grid_image`:

- Coordinates are output pixels of the de-bent card at the Output tab's card width `w` (height `h` from 63:88), the same space the Output tab renders; offset 0 is the outline.
- Side tile at fraction f ∈ {¼, ½, ¾}: a window ±40 px across the side and ±40 px along it, centred on the side point. Corner tile: 40 px out and 60 px in on both axes, at a smaller zoom (×4 at the default ×5, as `edge_grid.jpg`), so the arc shows turning into both sides.
- Pixels: for each output pixel of a tile, `sourceMapper(quad, [w, h], 0, bend)` (`src/web/lib/bend.js`) gives the photo point, sampled bilinearly as in `rectify` (`src/web/lib/warp.js`; factor the inner sampling out into a shared helper so both use it). Only the tiles' pixels are mapped, not the whole card (5 tiles × 80² px). Drawn upscaled nearest-neighbour, so pixels stay visible.
- Overlay: grid lines every *Grid* px (every 10 px stronger), yellow numbers every 10 across, white numbers along, the red output outline with its rounded corners (radius from the Output tab: `radiusRatio`, arc guides included), cyan offset-0 lines of both sides in the corner tiles.
- Bend: the tiles follow the Output tab's *Straighten bends* (de-bent when on), like the output.

## Code

- `src/web/picker/edgegrid.js` (new):
  - Pure part, exported for tests: `tileWindows(side, size, opts)` (the 5 tiles of a side: label, window in card px, zoom, which axes are "across"), `tileLabel(tile, x, y)` (a pointer in tile px → the readout text), `outlinePath(tile, size, radius)` (the rounded outline in tile px), `gridLines(tile, step)`.
  - `createEdgeGridPanel(root, store, env)` with env `{getSource, getBend, getOptions, onLocate}`: `getOptions` gives the Output tab's `{width, radiusRatio, debend}`; `onLocate(photoPoint)` lets `app.js` move the viewer. `update()` re-renders debounced (as `createPreviewPanel.schedule`), `setVisible(on)` stops work while hidden.
- `src/web/lib/warp.js`: the bilinear sample of one photo point as a helper (`samplePixel` or similar), used by `rectify` and the tiles.
- `src/web/index.html`: a fourth tab button *Edges* and `<section class="side-panel__section edge-grid-panel" data-tab="edges" hidden>` with the static parts (side buttons, selects, readout, tile grid).
- `src/web/picker/app.js`: create the panel next to `preview`; on `points`/`pinned`/`arcs`/`image` change and on Output option changes, `edgeGrid.update()` (only while `side.current === 'edges'`, as `info` and `layers` in `updateUI`); `onLocate` → `viewer.centerOn` + `viewer.zoomTo`.
- `src/web/picker/ui.js`: `createPreviewPanel` exposes its options (`options()` already exists; export it on the returned object, next to `bend()`), and announces option changes so the tab follows them.
- `src/web/style.css`: block `edge-grid-panel` (BEM, as the other panels).
- Help dialog: a line for the *Edges* tab.

## Phases

1. Geometry: `edgegrid.js` pure part and the `warp.js` sample helper; `tests/web/edgegrid.test.js` (windows and labels of each side and corner; a synthetic quad and image whose card edge is drawn 6 px inside the outline: the across label at that edge reads −6; the sample helper gives `rectify`'s pixels). `npm test`, `npm run check` green.
2. The tab: HTML, CSS, `createEdgeGridPanel`, wiring in `app.js`, debounced updates, click to locate, readout. Check by hand on image07 (adopt the detection, width 750) against `out/debug/image07/edge_grid.jpg`: the same features at the same numbers.
3. `tests/e2e/e2e_picker.py`: open an image, place 8 points, open *Edges*: 5 tile canvases drawn, the side buttons switch tiles, a click on a tile moves the viewer, hiding the side panel stops rendering. Help line, `docs/approach.md` (picker part) and `README.md`, todo (remove the 06 item; a `## 18` section with the variants not chosen and other later ideas), outcome section here, README row done. Then ask how to merge (squash / `--no-ff` / the user merges).

## Verification

- `npm run check`, `npm test` (with the new `tests/web/edgegrid.test.js`).
- By hand: image07 in the picker, the detection adopted, card width 750: the tiles match `out/debug/image07/edge_grid.jpg`. Drag a point: the tiles update after release. Click a tile: the viewer jumps there. Hide the side panel (P): no rendering.
- `tests/e2e/e2e_picker.py` with the new checks; the other e2e scripts unchanged.

## Later (in todo.md, section 18)

- The variants not chosen: the edge grid instead of the photo (view switch), two columns, a card-aligned mode of the measuring grid on the photo.
- All four sides at once (the full ring) in a wider panel or a pop-out.

## Outcome

The *Edges* tab works as designed, with these differences:

- *Zoom* and *Grid* became *Window* (±20, ±30, ±40, ±60, ±80 px; ±30 and ±60 added after review). The tiles are about 150 CSS px wide in the 340 px panel, not 400 px as in `edge_grid.jpg`, so a fixed zoom made no sense; instead the window sets how much of the card a tile shows, and the grid and label steps follow the tile's size (`gridSteps`: lines at least 5 CSS px apart, labels at least 24). At the default ±40 px the grid is every 5 px and the labels every 20 (`edge_grid.jpg`: every 10). Tried after review and dropped: *Zoom* (×2 to ×8) and *Grid* selects, with the tiles reflowing into one column from ×4. From ×4 on, a tile at the panel's width shows only about ±30 px, too little to show a corner's arc in full, so *Window* stayed.
- The readout uses the words and ASCII signs of `edge_grid.jpg` (`top 25% from left: -6 at +20`, `BR: bottom -12, right -2`), so it can be pasted as feedback; values are whole output pixels (the pixel under the pointer).
- `createPreviewPanel` did not need to announce option changes: they can only change while the Edges tab is hidden, and the tab reads them on every draw. It got `settings()` instead, which syncs the width (*Original* follows the quad) and the radius from the arc guides without rendering, because the Output tab only did that when it rendered.
- The tiles' windows round the ¼ and ¾ points half to even, as Python's `round`, so they sit on the same pixels as in `edge_grid.jpg` (562 vs 563 for ¾ of 750).
- Added after review: the tiles have a crosshair cursor (the loupe cursor hid the exact spot). The readout could not be copied, since moving to the field changed it: a click on a tile now keeps its value in the field (shown with an accent border once the pointer leaves the tiles), a *Copy* button copies the value under the pointer or the kept one, and `C` copies the value under the pointer while pointing at a tile (elsewhere it still copies the photo position). On small screens the tiles scroll; the head (side buttons, *Window*, readout and *Copy*) stays at the top (`position: sticky`), so the readout stays in view.
- Not done: a hand check against `edge_grid.jpg` at width 750 with the detection adopted. The e2e uses the annotated quad at the *Original* width (586 px for image07); the screenshot shows the outline and the card's edge as in `edge_grid.jpg`.

Checks at the end: `npm run check` green, `npm test` 82 (8 new in `tests/web/edgegrid.test.js`), `e2e_picker.py --skip-reconnect` 227/227 (14 in the section `edge_grid` after the review changes).
