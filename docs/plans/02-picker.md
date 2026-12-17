# Plan: interactive edge/corner picker (web app + optional Python bridge)

## Context

[02-ideas.md](02-ideas.md) describes a manual tool for marking a card's corners when automatic detection fails or needs checking. Corners are often rounded, hidden or perspective-distorted, so the user places points *on the edges*. Each edge becomes an extended line, and the corners are where adjacent lines intersect. This is the same principle the Python pipeline uses (`refine.py`, `geometry.quad_from_lines`), now done by hand. The tool gives the user:

- a straightened card image when the detector fails,
- a quick way to create or correct reference corners in `data/annotations.jsonl` (benchmark ground truth), which today means typing `feedback.py add --corners x,y ...` by hand,
- a visual view of the pipeline's intermediate steps as switchable overlays on the photo (map-layer style), instead of the static debug grid.

Decisions so far: a standalone browser app that works offline, plus an optional local Python server that adds auto-detection hints, debug layers and saving to `data/`. v1 covers the core edge lines and the auto-detect hint. Snap-to-edge, curved edges and snap-to-grid come later.

## Layout

```
web/                         static app, plain JS, no build step, classic <script> tags (works from file://)
  index.html
  style.css                  base (custom properties, app shell) + one banner-separated section per BEM block
  geometry.js                pure math: line fit, intersection, homography (DLT), ordering, convexity   [node-testable]
  picker.js                  pure model: state shape, actions, derived lines/corners, undo/redo history, store   [node-testable]
  storage.js                 SHA-256, localStorage autosave/restore, bridge API client, connection status + back-off
  warp.js                    rectification into a canvas: full export, mini preview, PNG/JSON download
  viewer.js                  canvas render loop, view transform (pan/zoom), pointer/touch gestures, minimap + zoom factor, loupe, trash zone
  ui.js                      DOM components: toolbar, status chip, radial menu, info panel, preview panel, toast, dialog
  layers.js                  debug layer panel + overlay drawing (bridge only)
  app.js                     wiring: creates store and components, global keyboard shortcuts
  tests/                     node --test (geometry.js, picker.js, back-off from storage.js)
scripts/serve_picker.py      optional bridge (PEP 723, stdlib http.server + project libs)
src/card_straightener/layers.py   debug layers as transparent RGBA images in original coordinates
```

## Code conventions (web)

**File sections**: few files, with visual separators between the modules or blocks inside them.
- CSS: one section per BEM block, in the same order as in `ui.js`/`viewer.js`:
  ```css
  /* ==========================================================================
     Block: radial-menu — floating action menu around a selected point
     ========================================================================== */
  ```
- JS: one section per module, using the same banner style with `//` comments (`// ===… // Section: radial menu — … // ===…`). Inside a section, private helpers come first and the public API is registered last.

**CSS: BEM** (`block__element--modifier`)
- One block per UI component (section names in `ui.js`/`viewer.js` match the block names): `.toolbar`, `.toolbar__button`, `.toolbar__button--active`; `.status-chip--connected|--reconnecting|--offline`; `.radial-menu__item--delete`; `.trash-zone--hover`; `.layer-panel__row`, `.layer-panel__opacity`; `.mini-preview--collapsed`.
- States are modifiers (no `is-*` helper classes), and blocks are not nested in selectors (at most `.block__element`), so specificity stays flat.
- Theme values live in custom properties in the base section of `style.css` (`--edge-top`, `--edge-right`, `--edge-bottom`, `--edge-left`, `--color-ok/warn/off`, spacing). The canvas reads the edge colours from the same properties (`getComputedStyle`), so CSS and canvas drawing stay consistent.
- JS never selects by class. Hooks use `data-*` attributes (`data-action="undo"`, `data-edge="top"`), so styles can be renamed without breaking behaviour. Classes are only toggled to apply modifiers.

**JS structure**
- No ES modules or bundler (decided): Chromium browsers block module scripts on `file://` (CORS, `null` origin), and the page must open by double-click without a server. Instead, every file is an IIFE that registers itself on one namespace: `(function (CS) { 'use strict'; … CS.geometry = {…}; })(globalThis.CS ??= {});`. `geometry.js`, `picker.js` and `storage.js` also do `if (typeof module !== 'undefined') module.exports = …`, so `node --test` can `require` them. Their top level never touches the DOM or browser APIs; those are only used inside functions called at runtime. `index.html` loads the files in dependency order (geometry → picker → storage → warp → viewer → ui → layers → app).
- Layers, with dependencies only pointing downward: **pure** (`geometry.js`, `picker.js`: functions on plain data, all coordinates in image pixels, no DOM) ← **services** (`storage.js`, `warp.js`: side effects) ← **UI** (`viewer.js`, `ui.js`, `layers.js`) ← **app** (`app.js`: composition).
- Components share one pattern: `create(root, store) → {update(state), destroy()}`.
- **One-way data flow**: a single state object (points per edge, pinned corners, active edge, display modes, view transform, bridge status) lives in the store section of `picker.js`. UI events call `store.dispatch({type, …})`. The store applies the pure action and pushes undoable actions to the history; view-only changes such as pan/zoom are not undoable. Then it notifies subscribers. Components re-render from state and never change other components directly.
- Derived data (fitted lines, neighbour segments, corners, distances of pinned corners) is computed in `picker.js` from state, with memoisation by state identity, never stored.
- The canvas redraws in a `requestAnimationFrame` loop only when the state or view changed (a dirty flag). The mini preview is throttled the same way.
- Types: JSDoc annotations plus `// @ts-check` at the top of each file, so VS Code type-checks without a build step. Shared typedefs (`Point`, `Edge`, `Quad`, `State`) live in `picker.js`.
- Naming: camelCase functions and variables, `UPPER_SNAKE` constants.

## Web app (v1)

**Viewer** (`viewer.js`)
- The canvas draws the image in original pixel coordinates. Wheel zoom and drag-to-pan on desktop, pinch zoom and two-finger pan on touch (Pointer Events), plus a "fit" button.
- **Minimap** (own section in `viewer.js`, BEM block `.minimap`): a small overview of the whole image in a corner, with a rectangle that marks the visible area (`.minimap__viewport`). It also shows the current quad and points. Clicking or dragging on the minimap pans the view, and dragging the rectangle moves it. Next to it is the zoom factor (`.minimap__zoom`, e.g. "250 %", relative to image pixels). Clicking the factor cycles through fit / 100 % / 400 %. The minimap fades out when the whole image fits on screen, and it can be collapsed (`.minimap--collapsed`).
- **Loupe**: a magnified circle (e.g. 4×, crosshair) shows while placing or dragging a point. On touch it is offset above the finger so the finger does not hide the target. Arrow keys nudge the selected point by 1 px (0.1 px with Shift) for exact placement.

**Picker model** (`picker.js`; UI in `viewer.js` and the radial-menu section of `ui.js`)
- Points belong to one of four edge groups: top, right, bottom, left. New points go to the *active edge*, chosen with toolbar buttons or keys `1`–`4`. After the 2nd point on an edge the tool moves on to the next empty edge, so the common case (2 points × 4 edges) needs no extra clicks. Each edge has its own colour.
- Click or tap places a point, and dragging moves it. Undo/redo with Ctrl+Z / Ctrl+Y.
- **Deleting / point actions (no long-press)**:
  - *Trash zone*: while a point is being dragged, a trash-can target fades in at the bottom edge of the viewport. Dropping the point there deletes it, and the target highlights when the point is over it.
  - *Floating action menu* (Pinterest style): tapping a point without dragging selects it and opens a small radial menu of round buttons around it: delete, move to another edge (four coloured edge buttons), and for corners "unpin". Tapping elsewhere closes it. Desktop: the Delete key deletes the selected point, and right-click opens the same menu.
- **Help-line display mode** (toolbar toggle, key `L`):
  - *Fitted*: one total-least-squares line per edge through all its points (exact for 2 points), extended across the visible area. With ≥3 points the per-point residual is shown, so a stray point stands out.
  - *Neighbour segments*: an extended straight line through every pair of neighbouring points of the same edge (sorted along the edge). This shows bends and outliers as diverging lines, so the user can see which points really lie on one straight line.
  - Corners are always computed from the fitted lines, whatever the display mode.
- **Corners** = intersections of adjacent fitted edge lines (TL = top∩left, …), drawn with labels. The user can drag a corner to pin it as a manual override (shown by a pin icon; "unpin" returns it to the intersection). While a pinned corner is away from its intersection, a thin dashed connector to the intersection point is drawn, labelled with the distance in image px and as a % of the card diagonal. The label is also shown in the info panel, so a corner that was moved by accident stands out.
- A corner is ready once all four edges have ≥2 points (or the corner is pinned). The quad is ordered TL, TR, BR, BL and checked for convexity, with a warning if it is not convex.
- **Context aids** (a segmented control with *Off* / *Fade outside* / *Mini preview* / *Both*):
  - *Fade outside*: darken everything outside the current quad.
  - *Mini preview*: a small floating thumbnail (~160 px wide, in a corner, draggable, collapsible) of the card rectified from the current corners. It updates live *while* dragging, which is cheap at this size; this needs a sampling grid of ~160×224 per frame, throttled with `requestAnimationFrame`. A wrong corner shows up right away as a skewed border.

**Warp/export** (`warp.js`)
- Homography from the 4 corners to 750×1048 (63:88), with an 8×8 DLT solve in `geometry.js`. Inverse mapping with bilinear sampling into an offscreen canvas, shown in a side or bottom preview panel that updates on release (not on every move).
- Options: width, margin, rounded transparent corners (radius 4.7 % of the width, matching `CORNER_RADIUS_RATIO` in `src/card_straightener/__init__.py`). Download PNG.
- **Corner JSON** download: `{"name", "sha256", "size": [w,h], "quad": [[x,y]×4], "points": {"top": [[x,y],…], …}, "pinned": {...}}`. `quad` uses the same TL/TR/BR/BL convention as `data/annotations.jsonl`.

**Persistence** (`storage.js`)
- On load, compute the SHA-256 of the file bytes (`crypto.subtle`). The picker state (points per edge, pinned corners, timestamp) is autosaved to `localStorage` under that hash.
- When the same image is opened again (same hash, any filename): "Restore N points from <date>?" with Restore / Start fresh. With the bridge, the server-side record (below) is also checked and the newer one is offered.

**Auto-detect hint** (bridge only)
- Draws the detected quad and refined side lines as dashed ghost lines, and fades the outside area.
- "Adopt": places 2 points per edge at 25 %/75 % along each detected side, so the user only corrects them.
- Without the bridge, the bridge features are shown disabled with a tooltip ("backend not connected"), not hidden, so the user knows they exist.

**Bridge connection status** (`storage.js`, status chip in `ui.js`)
- A status chip in the toolbar shows ● connected (green) / ● reconnecting… (amber) / ● offline (grey), with the time of the last check.
- Polling: `/api/ping` on start. While connected, a light heartbeat every 30 s, and every API call also counts as a check. When a ping or call fails, the client retries quickly with back-off (about 1 s, 2 s, 5 s, 10 s, 20 s, so 5 tries), then switches to offline and pings only every 5 minutes. Pings pause while the tab is hidden, and the client checks right away when the tab becomes visible again.
- Manual check: clicking the chip, or using any disabled bridge feature (hint, layers, save), runs an immediate ping. When that succeeds, the requested action continues; otherwise a short toast says so.
- On reconnect, unsaved bridge actions are not queued. The user saves again; local state is safe in `localStorage` anyway.

**Debug layers** (bridge only, `layers.js`)
- A layer panel in map style: each layer has a checkbox and an opacity slider. Layers are drawn over the photo in the same coordinate system, so they pan and zoom together with it. Layers are fetched lazily on first enable.
- Layers (from `layers.py`): `edges` (Canny), `lines` (LSD segments + extended major lines), `refined` (refined side lines + edge samples inlier/outlier), `foreground` (fg-prob heat + GrabCut contour), `contours` (contours + hulls), `candidates` (top 6 quads, ranked colours, scores in the legend), `fit` (fit-check tint), `depth` (only if the model is present).
- Metrics and warnings from `Result.to_json()` appear in a collapsible info panel.

**Image coordinates**: the bridge serves images *as decoded by* `imageio.load_image` (EXIF orientation applied, re-encoded as PNG), so the corners match the pipeline's pixel coordinates exactly. In standalone mode the browser's EXIF handling (`image-orientation: from-image`) is used. The JSON records which one applied.

## Python bridge

`scripts/serve_picker.py [--port 8765] [dirs… default examples]` uses stdlib `http.server`, binds to 127.0.0.1 only and serves `web/` statically. Endpoints:
- `GET /api/ping`
- `GET /api/images` → images under the given dirs (`imageio.iter_images`) with sha256, size, and whether an annotation or saved picks exist. The UI shows this as a file list (plus a regular file-open/drop for any other image).
- `GET /api/image?path=` → oriented image (PNG). Paths are restricted to the served dirs.
- `GET /api/detect?path=` → runs `pipeline.process()` (cached per path in memory) → `{quad, sides, candidates, warnings, metrics, layers: [names]}`. If it raises `DetectionError` the reply is `{error}`, and the UI keeps working without a hint.
- `GET /api/layer?path=&name=` → RGBA PNG.
- `POST /api/save` `{path, sha256, quad, points, pinned, note}` → `feedback.upsert_annotation(...)`, plus `points`/`sha256` stored in the same record.

Changes in `src/card_straightener/feedback.py`: extend `upsert_annotation` with optional `checked_by` (default stays `"user feedback"`, the web tool passes `"manual (web picker)"`) and `extra: dict` (points, sha256). `benchmark.py` only reads `quad`, so the extra fields are harmless.

`src/card_straightener/layers.py`: new functions that render each layer onto a transparent BGRA canvas at original size, downscaled to a long side of 2048 if larger (the scale is returned, and the browser stretches the layer to the image size). Reuse the drawing logic from `debug.py`: `extend_line`, `card_outline`, `fit_overlay`, colour constants, and the per-tile drawing loops in `tile_lines`, `tile_background`, `tile_contours`, `tile_candidates` and `tile_corners`. Where a tile function both draws and composites, split out a `draw_*(canvas, r, scale)` helper that both the tile and the layer call, so the debug grid stays unchanged.

## Later (not v1, kept in 02-ideas.md order)

- Snap-to-edge: drag a corridor, points snap to the strongest gradient (needs a JS gradient pass or a bridge endpoint using `refine.fit_side`), then thin the points to a few distinctive ones while keeping the full set.
- Curved edges: a quadratic fit per edge for display and de-bending, but straight end segments for the corners. Export a bend to `warp.Bend`. The outline guides of `Adopt: outline` ([04-outline.md](04-outline.md), [../outline.md](../outline.md)) are the input this needs: bend guides are the key points of each side's bend profile, so `outline.fit_profile` / `rebuild` turn them back into a `Bend` (to port to JS). Still missing: the fit in the browser, its display, and the output warp with it (next item).
- Output warp with a bend in the browser: port `warp.output_maps` with `Bend` (Coons blend, then the inverse homography) to JS, recommended, since it is small and the picker already warps with a homography. Alternatives: Pyodide (has opencv-python and could run the pipeline code unchanged, but a large download) or OpenCV.js (fast remap, but the bend maps still need writing). A mesh warp (piecewise affine over the triangles of [../outline.md](../outline.md#triangle-mesh)) is a later option for strongly bent cards.
- Curve editing in the picker: drag Bézier handles and corner arcs (the 8-segment form of [../outline.md](../outline.md#bézier-segments)).
- Type checking for the web code: the files are `// @ts-check` with JSDoc, but nothing runs a checker yet. If the JS pipeline port brings a build step, add `tsc --checkJs --noEmit` to it.
- Snap to grid / snap to line intersections. Automatic corner detection from a sharp angle change.
- Offline auto-detect in the browser (OpenCV.js), and packaging as a PWA or mobile app.

## Verification

1. `node --test web/tests/` covers the pure code: model actions + undo/redo, the line fit, the intersection, the neighbour-segment ordering along an edge, the reconnect back-off schedule (a pure function of the failure count), the homography (compared against fixtures generated with `cv2.getPerspectiveTransform` and checked into `web/tests/fixtures.json`), corner ordering and convexity.
2. `uv run scripts/run_tests.py` adds Python tests for `layers.py` (each layer renders, has alpha and the right size), the `upsert_annotation` extras, and the bridge handlers (path restriction, save round-trip into a temp annotations file).
3. Manual check: run `uv run scripts/serve_picker.py examples` and open it in a desktop browser and on a phone (same LAN via a `--host` flag, off by default). Then:
   - load an annotated image and adopt the hint; the corners match `data/annotations.jsonl` within ~1 px;
   - place 8 points by hand on an image with rounded corners; the warped PNG looks like the pipeline output;
   - reload the same image under a different filename; you are offered a restore;
   - switch each debug layer on and off and change its opacity; the layers stay aligned while zooming;
   - zoom in; the minimap rectangle and the zoom factor follow, and dragging in the minimap pans the view;
   - delete a point via the trash zone and via the radial menu, on touch and on desktop;
   - toggle the help-line mode; three points on a bent edge show diverging neighbour lines;
   - pin a corner away from its intersection; the distance label appears and the mini preview updates while dragging;
   - stop the server: the chip turns amber and then grey after the retries; restart it, click the chip, and it is connected again;
   - save, then `uv run scripts/benchmark.py` picks up the new annotation.
4. Standalone: open `web/index.html` from `file://` with the server off. Load, pick and export still work, the bridge-only controls are shown disabled, and the chip says offline.
5. Add a short README section ("Manual corner picker") and a Scripts table row.

## Implementation notes (2026-12-17)

Where the implementation differs from the plan above, and why:

- **View transform** (pan/zoom) lives in `viewer.js`, not in the store. It changes at frame rate during gestures, and re-rendering every subscriber for it would be wasted work. The store holds picks, modes, hint, layers and bridge status.
- **Debug layers**: `debug.py` was not refactored into shared `draw_*` helpers. `layers.py` reuses its helpers (`extend_line`, `card_outline`, colours) and draws the layers itself, so the debug grid is untouched.
- **Minimap**: when the whole image is visible only the overview hides; the zoom factor stays visible, so the zoom presets are always reachable.
- **Wheel input**: trackpad two-finger swipes pan, trackpad pinch (ctrl+wheel) and mouse-wheel notches zoom. Mouse notches are recognised by line mode, size ≥ 50 px and wheelDelta multiples of 120; a running swipe stays a pan for 250 ms.
- **Unavailable bridge buttons** are styled with a modifier and a tooltip but are not `aria-disabled`, because clicking them still does something (an immediate connection check).
- **file:// pages** do not talk to the bridge at all (no CORS on the server); the chip says "no backend" and explains how to start it. Saving to annotations needs an image from the bridge list (a known path). A local file opened while connected is still matched to saved picks by its SHA-256 (`GET /api/picks`).
- **Hashing** falls back to a plain JS SHA-256 when `crypto.subtle` is missing (phones opening `http://<lan-ip>`, which is not a secure context).
- **Restore dialog** offers the local autosave and the saved annotation, newest first, and only once if both hold the same picks. Old annotations without points are restored as 2 points per side of their quad.
- **Server safety**: binds to 127.0.0.1 by default, checks the Host header (DNS rebinding), accepts saves only as `application/json`, and only serves images below the given folders.
- **Toolbar** (after feedback on a 1280 px laptop): the context aid and the help-line mode are *combo buttons* (a click cycles, ▾ lists all options with descriptions); PNG/JSON downloads are a *split button* (`Save: PNG`, ▾ picks another format, which becomes the default). The menus are `position: fixed` in `<body>`, because the toolbar scrolls horizontally on phones and would clip them. Between 801 and 1500 px the toolbar is tighter; it first wrapped to a second row when it did not fit, now it scrolls sideways like on phones (long combo labels such as *Lines: Neighbours* + *Aid: Fade outside + preview*). Combo lists taller than the window scroll. The connection status is no longer a separate chip but the first item of the backend button group, whose underline takes the status colour. The bridge save is labelled `Annotate` so it is not confused with `Save: PNG`. The side panel collapses to its tab strip (arrow on the panel, key `P`) instead of a toolbar button.
- **Uploads**: a picture opened in the browser while the backend runs is sent to `POST /api/upload` (raw bytes, `application/octet-stream`, name in `X-Filename`; max 64 MB; checked with Pillow) and then handled by path like a listed image (detect, layers). Uploads live in a temporary folder removed on exit, or in `--uploads DIR`, which is also listed and can be annotated; annotating a temporary upload is refused (409), because the annotation would point at a vanishing file. Annotations of kept uploads go to `<uploads>/annotations.jsonl`, so the reference set `data/annotations.jsonl` (used by the benchmark) stays limited to the served images; the bridge reads both. Images get a `serial` on load, so adding the server path does not refit the view.
- **file:// mode** hides the backend buttons and the Layers tab instead of showing them disabled; the status shows "file:// (no backend)". The page cannot use the bridge (no CORS), but a `no-cors` request to the default address tells whether one is listening; then the note offers to open the picker there. localStorage is per origin, so the current picks travel in the URL hash (`#transfer=…`) and are stored as that picture's autosave there.
- **Aid** is stored as two fields, `mask` (`off`/`outside`/`inside`) and `preview` (bool), instead of one enum; the combo lists their six combinations.
- **Residual sign**: `+` means the point lies outside its edge line (away from the card centre, the mean of the edges' point centroids), `−` inside, so the numbers read the same on every edge.
- **Undo/redo** are split buttons: ▾ lists the steps (the next one first) to jump several at once, or to the start / the end (`{type: 'undo', steps}`). Arrow-key nudges of the same point or corner less than a second apart share one step (a checkpoint, then transient moves; any other action ends the group).
- **Undo history** entries carry a label (`add point (top)`, `move point (left)`, `pin corner TL`, …) for the button tooltips; a drag that ends on the trash relabels its step as a delete.
- **Output resolution**: instead of a fixed 750 px default, the width follows the card's own resolution in the photo (the mean length of the top and bottom side, or of the side edges × 63:88, whichever is larger), so nothing is upscaled unless asked. Presets of 96/150/300/600 dpi size the card for print at its real 63 mm width; a typed width becomes *Custom*. Upscaling over the photo's resolution shows a warning (and a note on download). The PNG carries a `pHYs` chunk with the dpi, inserted after `IHDR`, because `canvas.toBlob` writes none.
- **Corner radius** of the transparent output is adjustable in % of the standard ratio (`CORNER_RADIUS_RATIO` 0.047 of the card width ≈ 3 mm); 0 % gives square corners.
- **Output margin** may be negative (crops into the card, down to a 2 px strip); the output size is `width + 2·margin` by `round(width·88/63) + 2·margin`.
- **Import** of corner JSON (the inverse of `Save: JSON`): dropped or opened files are told apart by extension/type; an image and a JSON in one drop open the image without the restore question, then import. `parseCornerFile` accepts one object, an array or JSON Lines (with `#` comments), `findRecord` picks the record by `sha256`, then by file name, then the only usable one, and `recordPicks` takes its points and pins or, for reference rows, 2 points per side of the `quad`. A hash or size mismatch is shown as a warning in the dialog; with existing picks it offers Replace / Add (`restorePicks` with `merge`: points appended, already pinned corners kept). The import is one undo step.
- **Help**: a dialog with a legend of the canvas symbols (drawn as small SVGs), the aids, gestures and keys; two columns on wide screens, closes on Esc, ✕ or a click outside.
- **Adopt** is a button with a checklist (`createCheckButton`), not a split button: the button adopts the corners; ▾ shows *Corners* and *Outline* with check marks and toggles each on its own. Corners on = 2 points per edge from the detected quad, marked `detected` (they replace the points; the guides stay); off removes the `detected` points, even moved ones, and keeps own and promoted points. Outline on/off only adds or removes the guides (`setGuides` / `removeGuides`, earlier `setSamples` / `removeSamples`), so moved points survive. A split button (first version) made *outline* re-adopt the corners, overwriting moved points, and a *Remove edge samples* entry read as a third mode while the check mark stayed on *outline*. The `detected` mark is not saved: after a reload, *Corners* is unchecked and checking it adopts again.
- **Outline guides** (Adopt ▾ *Outline*, since plan [04-outline.md](04-outline.md)): `/api/outline` now returns the 1b outline polygon, its model key points and the thinned measured outline (`outline.representations`), and the picker adds the outline as a thin display line, a bend guide (hollow dot, `sample: true`) per bend key point and an arc guide (hollow square, `state.arcs`) per rounded corner: 4–18 guides instead of up to 128 samples, and the corners are covered. Saved as `guides: {bend, arc}`; the older `samples` key is read as bend guides. Guides are hints only: the quad comes from the points and pins. Explained with figures in [../outline.md](../outline.md#what-the-picker-uses). The first version, superseded:
- **Edge samples** (first version of Adopt ▾ *Outline*): `GET /api/outline?path=` measured edge points along each side of the *final* quad (after the border snap) with `refine.fit_side` on a gradient field of up to 2400 px, keeping out of the rounded corners (6 % of each side), fitting a robust quadratic along each side (it follows a bend), dropping samples more than 2.5 σ (0.75–2 px) off it, and returning per side the means of the remaining samples in 32 equal stretches (single samples ripple by a few tenths of a pixel and some hit clutter 2–6 px off, e.g. the top of `image06.webp`); cached per path while the result is. In the picker they are points with `sample: true`: drawn as small hollow dots joined by a thin line, **not used for the line fit** (on the annotated examples a fit through them lands 0.5–1 px from the reference corners, but up to 5–12 px on hard photos, so including them could make the adopted corners worse). They get residuals (shown when selected; the info panel lists their range), do not count towards the 2 points per edge, and a tap opens their own menu (delete, use as a point, remove all). Saved as a separate `samples` key in JSON, autosave and annotations, so `points` keeps its meaning for older readers.
- **Image list**: the native `<select>` became an `image-picker` button with a `combo-button` menu: the open image is marked (✓ and accent background, which hovering does not move), annotated images have a green dot, each row shows the folder and annotation state, the list scrolls, and the button truncates long names (100 px at 801–1500 px, 190 px above).
- **Tests**: `node --test web/tests/` (24 in `picker.test.js`), `tests/test_picker_bridge.py` (layers, annotation extras, bridge API and HTTP, outline guides and their save format), and the browser check `tests/e2e_picker.py` (120 checks: bridge mode, uploads, file:// mode with JSON import, navigation, laptop width, phone layout, reconnect schedule).
