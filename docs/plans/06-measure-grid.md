# Plan 06: measuring grid and measure tool for the picker (web/)

Prompt: [06-prompt.md](06-prompt.md). Result: the picker's measure panel, described in the README (*Measuring*) and the picker's help. Earlier picker plan: [02-picker.md](02-picker.md).

## Context

Giving exact feedback on a detection today needs `edge_grid.jpg` (`--debug`) and counting ticks in a static image. The picker shows the photo at any zoom, but has no scale and no way to read a coordinate or a distance. The todo item in `docs/plans/todo.md` (02 picker, "Measuring grid", from 05) asks for:
- a grid over the image whose spacing follows the zoom;
- the pointer's coordinate;
- the distance between two points.

Decided with the user:
- The grid runs along the **photo axes**.
- The tool shows four things:
  - the pointer coordinate;
  - the two-point distance;
  - the signed offset to the outline (+ = outward, with the side's name);
  - a copy-as-text action.
- Measurements are **view only**: not saved, not in undo, cleared with the next image.

## 1. Pure helpers (node-testable)

**`web/geometry.js`:**
- `gridSteps(scale, opts)` → `{minor, major}` in image px.
  - **Auto:** `minor` is the smallest of 1, 2, 5, 10, 20, 50… whose screen spacing (`minor · scale`) is at least 8 CSS px. *Fine* lowers that to 4 px.
  - **Fixed** spacing (1/5/10/50/100 px): `minor` is that value; lines closer than 4 CSS px on screen are not drawn.
  - **Major lines:** the next step of the form 1·10ᵏ or 5·10ᵏ that is at least 5 × minor. Only major lines get numbers.
  - **Where lines run:** at integer coordinates, i.e. through pixel centres, the same convention as the points and the pipeline. The help text says so.
- `polygonOffset(p, poly)` → `{d, i}`: distance to the nearest segment of a closed polygon, signed by inside/outside (inside negative, so + = outward), plus that segment's index. It reuses the point-to-segment maths in `geometry.js` if present.
- `nearestSide(p, quad)` → `'top' | 'right' | 'bottom' | 'left'`, for labelling an offset.

**`web/picker.js`:**
- **State:**
  - `grid: 'off' | 'auto' | 'fine' | '1' | '5' | '10' | '50' | '100'`. Kept when another image loads, like `mask`.
  - `measure: {on: boolean, a: Point | null, b: Point | null}`. Reset on `loadImage`.
- **Actions:** `setGrid`, `cycleGrid`, `setMeasureMode`, `measurePoint` (the 1st click sets a, the 2nd sets b, a 3rd starts over), `clearMeasure`. None of them is in `UNDOABLE`.
- **`offsetToOutline(state, p)`** → `{d, side, ref}` or null. The reference is the first available of:
  1. `outline`: the detected outline from *Adopt: outline*, with the side taken from the nearest side of `derive(s).quad`, else the hint's quad;
  2. `quad`: the picked quad;
  3. `hint`: the hint's quad.
- **`measureText(state, pointer)`**: the copy text, e.g. `image01.webp  A (512.3, 803.0) bottom −8.2 px [outline] · B (…) · distance 12.4 px (dx 3.0, dy −12.0, 104.0°)`. For the pointer alone: `image01.webp  (512.3, 803.0) bottom −8.2 px [outline]`.

## 2. Drawing and pointer (`web/viewer.js`)

- **`drawScene` draws the grid** after the image and layers, before the mask and picks, in screen space. Only lines inside the visible image area are drawn.
  - minor lines: thin, about 25 % white;
  - major lines: about 50 % white;
  - major numbers in rulers along the top and left edges of the canvas, with the same dark-outlined label style as the existing labels.
  - The grid also shows when picks are hidden (*H*): it measures the photo.
- **Measure overlay:**
  - points A and B as small crosshairs, with the line between them;
  - the distance label at the line's middle;
  - each point's offset to the outline next to it;
  - a live line from A to the pointer while only A is set.
- **Pointer:**
  - `pointermove` without a gesture reports the image point through a new `env.onPointer(p | null)`. It is kept local to the viewer, not in the store, so hovering does not re-render the app; `pointerleave` sends null.
  - **In measure mode:** `hitTest` returns null and a tap dispatches `measurePoint` instead of `addPoint`. Dragging still pans and pinch still zooms. The cursor is a crosshair.
- The loupe uses `drawScene`, so it shows the grid too. That is useful when dragging a point next to a grid line.

## 3. Measure panel (`web/ui.js`, `index.html`, `style.css`)

A new block `measure-panel` at the top left of the viewer:
- minimap: bottom left; mini preview: top right; trash zone: bottom centre;
- the panel moves down if the hidden-picks badge overlaps it.

It has one row:
- **the readout:** `x 512.3 · y 803.0 · bottom −8.2 px`. It shows the pointer while hovering, else the measurement;
- **`Grid ▾`:** a combo button (existing `createComboButton`) with *Off, Auto, Auto (fine), 1 px, 5 px, 10 px, 50 px, 100 px*. Its label shows the current step, e.g. "Grid 5 px";
- **`Measure`:** a toggle;
- **`Copy`:** copies `measureText` with the measurement, or with the last pointer position when there is none.

The panel follows the existing conventions:
- BEM block with its own banner section in `style.css`;
- `data-action` hooks, wired through `onAction` in `app.js`;
- labels written out in full, not abbreviated.

On phones the readout shows the last tap in measure mode, since there is no hover.

**Shortcuts** (`app.js`):
- **G:** next grid setting;
- **M:** measure mode on/off;
- **C:** copy the text for the pointer's current position. While hovering, the mouse does not have to move to a button.
- **Esc:** in measure mode it clears the measurement first, then leaves measure mode.

The help dialog (`UI.helpHTML`) gets the grid convention (lines through pixel centres, + = outward) and the keys.

## 4. Docs

- README picker section: a short paragraph on the grid and measuring.
- `docs/plans/06-measure-grid.md` (this plan plus its outcome and deviations) and `06-prompt.md` (the request). Listed in `docs/plans/README.md`.
- Remove the "Measuring grid" item from `docs/plans/todo.md`. Any later items go into a new `## 06` section, e.g. a card-aligned grid like `edge_grid.jpg`, which was not chosen now.

## Files

- **Changed:**
  - `web/geometry.js`, `web/picker.js`, `web/viewer.js`, `web/ui.js`, `web/app.js`, `web/index.html`, `web/style.css`;
  - `web/tests/picker.test.js`, `tests/e2e_picker.py`;
  - `README.md`, `docs/plans/README.md`, `docs/plans/todo.md`.
- **New:** `docs/plans/06-measure-grid.md`, `docs/plans/06-prompt.md`.
- No Python changes; the bridge is not involved.

## Verification

- **Model tests** (`node --test web/tests/`):
  - `gridSteps` at several scales, auto and fine, and a fixed spacing that is too dense;
  - `polygonOffset` signs and values on a square;
  - `nearestSide`;
  - the measure reducer: a, then b, then starting over; cleared on `loadImage`; grid kept; nothing pushed to the history;
  - `offsetToOutline` picks its reference in order (outline, quad, hint);
  - `measureText` format.
- **Browser test** (`uv run tests/e2e_picker.py --skip-reconnect`), new checks:
  - G turns the grid on, and the canvas pixels along a computed line change;
  - the Grid label follows the zoom (Auto: a larger step when zoomed out);
  - in measure mode two clicks give the expected distance in the readout, and no edge point is added;
  - the offset sign is − inside the quad and + outside;
  - Copy puts the text on the clipboard (grant clipboard permission);
  - the toolbar still fits one row at 1280 px, and the panel does not overlap the minimap or the mini preview at the laptop and phone sizes;
  - file:// mode works the same.
- Full `uv run scripts/run_tests.py` with `NO_PROXY=127.0.0.1,localhost`, and open the picker by hand on image15 to check the readability of the grid at several zoom levels.

## Outcome: deviations from the plan (2026-12-18)

- **Grid step display**: the combo button shows the chosen setting (*Grid: Auto*), and the step in use is shown next to it (`10 px`, or `zoom in` when a fixed step would be denser than 4 screen px), instead of in the button's label.
- **C and Copy**: `measureText` got a `pointerFirst` flag. `C` copies the position under the pointer even when a measurement exists; the `Copy` button copies the measurement, else the last pointer position.
- **Help**: the new keys made the help dialog taller than 1280 × 760. The user decided that the help may scroll vertically, as long as it does not scroll sideways and opens at the top; the browser check now tests exactly that. The keys list now puts several keys on each line. The help also said the minimap was at the bottom right; it is at the bottom left (fixed). The info panel's shortcut list got `G`, `M` and `C` too.
- **Phone layout**: the panel first overlapped the live preview at the top right. On narrow screens it now leaves 150 px free at the right, and the readout wraps.
- **Added after review (user request)**: a ruler button in the toolbar, between Undo/Redo and the eye, shows or hides the panel. It starts hidden, `G` and `M` open it, and hiding it ends measure mode. The panel has a grip (⠿) to drag it anywhere, like the live preview; both use one helper (`draggable` in `ui.js`).
- **Hover loupe (user request)**: the loupe that appears while dragging a point can also follow the mouse, so points and measure points can be placed precisely while zoomed out. It is a toggle (`Loupe` in the panel, key `Z`), off by default and kept for the next image. It reuses the drag loupe and also draws the measure overlay; a zoom with the wheel keeps it, and the readout, in step with the mouse.
- **Other picker changes in the same session (user requests)**:
  - **Mouse panning:** the right (or middle) button pans; a left drag on the background does nothing.
  - **No right-click menu:** a first version opened a point's menu when a right click was released; in Firefox the browser's own menu then appeared on top. A left click already opens the menu, so the right button now only pans, and `contextmenu` is suppressed on the whole viewer (canvas, loupe, menu, panels), not only on the canvas.
  - **Touch and pen:** a drag on the background still pans.
  - **Active edge:** its points get a white outer ring.
  - **Edges panel:** the Top/Right/Bottom/Left buttons and Clear moved from the toolbar into their own floating panel (block `edge-panel`) at the top left, with a grip, to free the toolbar for later functions. It follows the eye (hidden with the points and lines) and is hidden in measure mode; there the keys `1`–`4` do nothing and an open point menu closes, so measuring cannot edit. The measure panel opens just below it (`stackPanels` in `app.js`, also on resize when the panel wraps) until either panel is dragged (`draggable` marks it `data-moved`).
- **Known small issue**: the ruler numbers along the top of the image can sit under the panel at the top left; they repeat along the whole width.

Tests: `web/tests/picker.test.js` (4 new tests: grid steps, polygon offset, measure mode, offset reference and text; 48 in all), `tests/e2e_picker.py` (new section *measuring*: grid on with G, Auto step follows the zoom, offset sign inside/outside, C and Copy to the clipboard, two-point distance without new edge points, Esc twice, no overlap with the minimap and the preview on laptop and phone; 145 checks in all, with the panel toggle, the grip, the hover loupe, right-button panning and the edges panel: below-stacking, edge button, hidden with the eye and in measure mode, edge keys ignored while measuring).
