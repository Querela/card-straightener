# Plan 08: measure modes (point, distance, polygon) and a hint status bar in the picker (web/)

Prompt: [08-prompt.md](08-prompt.md). Result: the measure panel and the status bar, described in the README (*Measuring*, *Status bar*) and the picker's help. Earlier measuring plan: [06-measure-grid.md](06-measure-grid.md).

## Context

The picker's measure tool (plan 06) only measures two points (`measure.a`/`measure.b`: the 1st click sets A, the 2nd sets B, the 3rd starts over). The todo item under `## 06` in `docs/plans/todo.md` asks for:
- a choice between three modes: **Point** (one point, its coordinate), **Distance** (two points, the default) and **Polygon** (N points, closed automatically);
- Copy copies the points;
- a way to remove points, mainly for polygons.

Decided with the user:
- **Right click** (released without dragging) in measure mode removes the last point in every mode. A right drag still pans and cancels the removal.
- **Touch:** no gesture stands in for the right click. A *Remove last* button in the measure panel does the same, next to *Clear*.
- **Polygon:** clicks keep adding points until the polygon is cleared (Esc, a Clear button, or right clicks). A double click does not start a new polygon.
- **Mode UI:** a split combo button `Measure: Distance ▾`. The main part turns measuring on or off, and ▾ chooses Point, Distance or Polygon (choosing also turns measuring on).
- **Copy:** a split combo button `Copy: Text ▾` with the formats *Text* (default, readable) and *JSON* (only the points).

Added on review (same round): a **status bar** at the bottom with context hints, e.g. Esc clears the measure points, right click removes the last one (section 4).

Like plan 06, measurements are view only: not saved, not in undo, cleared on the next image.

## 1. Model (`web/picker.js`, `web/geometry.js`)

- **State:** `measure: {on: boolean, mode: 'point' | 'distance' | 'polygon', points: Point[]}`, which replaces `a`/`b`. `MEASURE_MODES` is exported. `mode` defaults to `'distance'` and is kept on `loadImage` and when the panel is hidden, like `grid`. The points are cleared in both cases, as today.
- **Reducer** (none of these in `UNDOABLE`):
  - `setMeasureMode {on?, mode?}`: a new mode clears the points; `on` defaults to toggle. If `mode` is given without `on`, it turns measuring on.
  - `measurePoint {x, y}`:
    - *point*: `[p]`;
    - *distance*: append, or start over with `[p]` when two points already exist;
    - *polygon*: always append.
  - `removeMeasurePoint`: drops the last point; nothing happens when there are none.
  - `clearMeasure`: `points: []`.
- **`geometry.js`:** `polygonArea(poly)` (shoelace, absolute value) and `pathLength(pts, closed)`, unit tested.
- **`measureText(s, pointer, pointerFirst)`** gets one format per mode. Point names: A/B for distance, P1…Pn for polygon.
  - point: `image01.webp  (512.3, 803.0) bottom −8.2 px [outline]`. This is the same as the pointer text.
  - distance: unchanged (`A … · B … · distance … (dx, dy, angle)`). With only A, it gives `A (…)`, as today.
  - polygon: `image01.webp  polygon 4 points · P1 (…) top +1.2 px [outline] · P2 … · perimeter 812.4 px · area 40210 px²`. Fewer than 3 points: no area, and the perimeter is the open length.
  - pointer fallback: unchanged.
- **New `measureJSON(s, pointer, pointerFirst)`:** `[[x, y], …]` with values rounded to 0.1 (the pointer alone gives `[[x, y]]`). It returns `''` when there is nothing to copy.

## 2. Viewer (`web/viewer.js`)

- **`drawMeasure`** draws from `points` and the mode:
  - *point*: a crosshair with its offset label;
  - *distance*: as today. The live dashed line runs from A to the pointer while only A is set;
  - *polygon*: a closed path with a light translucent fill (yellow at about 12 %) and crosshairs labelled `1…n`. While measuring, dashed live lines run from the last point to the pointer and from the pointer back to the first point. The perimeter and area are shown at the centroid once there are 3 or more points. Per-point offsets are left out, to avoid clutter; the copied text has them.
- **Right click:** in `onUp`, a gesture with `button === 2` that is still `pending` (it never became a pan) dispatches `removeMeasurePoint` in measure mode. Panning sets `mode = 'pan'` first, so a right drag removes nothing.
- The live-line redraw conditions (`pointermove`, `pointerleave`) are changed from `a && !b` to "a live line is drawn" (distance with 1 point, or polygon with at least 1 point).

## 3. Panel and keys (`web/ui.js`, `web/index.html`, `web/app.js`, `web/style.css`)

- **Measure:** `<button data-action="measure-toggle">` is replaced by a `combo-button` (`data-combo="measure"`, `split: true`) with the options `MEASURES`: *Point*, *Distance*, *Polygon*. Each has a title.
  - The main part dispatches `setMeasureMode {}` (toggle).
  - A menu choice dispatches `setMeasureMode {mode}`.
  - `render` calls `measure.set(s.measure.mode)` and adds an active modifier while measuring. This needs a new `combo-button--active` (or a main-button) modifier in `style.css`, matching `measure-panel__button--active`.
- **Copy:** a split `combo-button` (`data-combo="copy"`) with *Text* and *JSON*. The main part copies in the chosen format; a menu choice switches the format and copies. The format lives in the combo button, not in the store.
- **Remove last** (`data-action="measure-remove-last"`) and **Clear** (`data-action="measure-clear"`) buttons: shown in measure mode while there are points, on every device. On touch screens they are the only way to remove points, since there is no right click and no extra touch gesture (user decision).
- **Readout:** while hovering it shows the pointer, as today. Otherwise:
  - point: its coordinate;
  - distance: `A→B …`;
  - polygon: `n points · perimeter … px · area … px²`.

  The prompts follow the mode: *Click a point*, *Click the first point*, *Click the second point*, *Click to add points*. The right-click hint is in the status bar.
- **Keys (`app.js`):**
  - `M` toggles measuring, as today;
  - `Backspace`/`Delete` in measure mode remove the last point (nothing can be selected while measuring);
  - `Esc` first clears the points, then leaves measure mode (`points.length` instead of `a`);
  - `C` copies the pointer text, as today.
- **`copyMeasure(pointer, pointerFirst, format)`** picks `measureText` or `measureJSON`. The toast text is updated.
- **Help** (`UI.helpHTML`, both lists) and the `index.html` titles describe the modes, right click, Backspace and the copy formats.

## 4. Status bar with hints (user request, same round)

A thin one-line bar at the bottom of the page shows hints for what you can do right now: what a click does, the keys, and how to undo or clear.
- **Placement:** a `<footer class="status-bar" data-role="status">` after `.app__main` in `index.html`. The body is already a flex column, so the bar takes height from the viewer and does not cover the minimap or the trash zone.
- **Look:** small muted text with `<kbd>` keys, and an ellipsis when the line is too long (no wrap). The bottom padding includes `env(safe-area-inset-bottom)`. It has its own BEM block with a banner section in `style.css`.
- **Content:** a pure function `statusHint(state, context)` in `picker.js`, next to `measureText`. It goes there because `ui.js` is DOM-bound and not loaded by the node tests. It returns `{text, kbd}` segments, and `UI.createStatusBar` renders them (`<kbd>` escaped through `esc`). It returns short segments that are joined with ` · `. `context` is `{hover: 'point' | 'corner' | null, dragging: boolean, touch: boolean}`. The hints, first match wins:
  - no image: *Open an image (Open…, drop or paste) to start*;
  - dragging a point or corner: *Drop on the trash to delete · Esc… (only if it exists)*. No new behaviour is added; only the existing drop-on-trash is described;
  - measure mode, by mode:
    - Point: *Click to place the point · right click removes it · C copies the position under the pointer · M ends measuring*;
    - Distance: *Click the first / second point (a third click starts over) · right click removes the last point · Esc clears · M ends measuring*;
    - Polygon: *Click to add points · right click or Backspace removes the last · Esc clears all · Copy (▾ JSON) copies the points*.

    The Esc part changes to *Esc leaves measuring* when there are no points;
  - points hidden (eye): *Points are hidden: H shows them*;
  - hovering a point or corner: *Drag to move · click for its menu · drag onto the trash to delete*;
  - editing (default): *Click adds a point to the <Top> edge · 1–4 choose the edge · right drag pans · wheel zooms · ? help*.
- **Wiring:**
  - `app.js` creates the bar (`UI.createStatusBar(root)`) and re-renders it from `store.subscribe` and from the viewer's hover and drag changes.
  - The viewer reports the hover kind through a new `env.onHover(kind | null)`, called only when the kind changes; `hitTest` already runs on every `pointermove`. The start and end of a drag go through the same callback (`'drag'`).
  - Hover stays out of the store, as for the pointer readout.
- **Phones:** the same bar. The wording says "click", which also reads fine for taps. When the last pointer was touch (`context.touch`), the right-button, wheel and key hints are swapped for touch ones: *Remove last* / *Clear* in the panel instead of right click / Backspace / Esc, *drag pans · pinch zooms* instead of right drag / wheel.
- **Tests:**
  - `statusHint` is unit tested for each branch in `picker.test.js`;
  - e2e checks: the bar is visible; its text changes when measure mode turns on and when the mode switches to Polygon; it does not overlap the minimap.

## 5. Tests

- `web/tests/picker.test.js`:
  - the measure test is rewritten for `points`, covering all three modes, `removeMeasurePoint`, a mode change clearing the points, the mode kept on `loadImage`, and nothing in the history;
  - `polygonArea`/`pathLength`;
  - `measureText` in polygon and point mode, and `measureJSON`.
- `tests/e2e_picker.py` (*measuring* section):
  - existing checks that read `m["a"]` are moved to `points`;
  - new checks:
    - choose Polygon from ▾ and click 4 corners of a known rectangle: the readout shows the expected area and perimeter, and no edge point is added;
    - a right click removes the last point, and a right drag pans without removing one;
    - *Remove last* and *Clear* show only while there are points, and they work (also in the phone layout, by tap);
    - Point mode keeps a single point;
    - Copy with *JSON* puts a parsable array of the clicked points on the clipboard;
    - the panel still stays clear of the minimap and the preview at the laptop and phone sizes.

## 6. Docs

- Plan record: `docs/plans/08-measure-modes.md` (this plan plus its outcome) and `docs/plans/08-prompt.md` (the request and the answers), listed in `docs/plans/README.md`.
- Remove the "Measure" button item from `## 06` in `docs/plans/todo.md`.
- Update the README picker section (*Measuring*, plus one line on the status bar).

## Files

- **Changed:**
  - `web/picker.js`, `web/geometry.js`, `web/viewer.js`, `web/ui.js`, `web/app.js`, `web/index.html`, `web/style.css` (including the new `status-bar` block);
  - `web/tests/picker.test.js`, `tests/e2e_picker.py`;
  - `README.md`, `docs/plans/README.md`, `docs/plans/todo.md`.
- **New:** `docs/plans/08-measure-modes.md`, `docs/plans/08-prompt.md`.
- No Python pipeline changes.

## Verification

- `node --test web/tests/`
- `NO_PROXY=127.0.0.1,localhost uv run tests/e2e_picker.py --skip-reconnect`, then the full `uv run scripts/run_tests.py`
- By hand in the picker on image15, for each mode: draw a polygon around the card and check the fill, labels and area; remove points with right clicks while panning with a right drag in between; Copy as Text and as JSON; check that the panel fits one row at 1280 px; watch the status bar change while hovering points, dragging, switching measure modes, and at phone size.

## Outcome: deviations from the plan (2026-12-19)

- **Combo button main part:** a split combo button ran the shown option when its main part was clicked. The measure combo needs a toggle there instead, so `createComboButton` got an `onMain` option. The main part turns measuring on or off, and the list still chooses the kind.
- **Focus after a combo pick (bug fix):** after an option was chosen from a ▾ list, the focus stayed on the hidden menu item. Its keydown handler then swallowed `Esc`, so the app never saw it. The browser test found this: after choosing Distance from the list, `Esc` did not leave measure mode. A pick now returns the focus to the ▾ toggle (as `Esc` in the menu already did), and a hidden menu ignores keys. This applies to all combo buttons.
- **Status hint context:** the viewer reports `{hover, dragging, trash, touch}` through one callback (`env.onHintContext`), called only when something changes, instead of a hover-only `onHover`. `trash` tells a point or pinned corner, which can be dropped on the trash, from an unpinned corner, which gets pinned; the drag hint differs between the two. Dragging also names `Ctrl+Z` to take the drag back.
- **Readout prompts:** without the pointer over the photo, the readout shows the measurement or a prompt for the chosen kind. The right-click hint is only in the status bar.
- **Shift axis lock (user request, after the first build):** holding `Shift` while placing the next distance or polygon point keeps it on the horizontal or the vertical through the last point, whichever is nearer to the mouse (`constrainMeasure` in `picker.js`). The live line, the readout and the hover loupe show the locked point, and the status bar names the key. The choice of Shift follows the common convention for drawing tools (Photoshop, Illustrator, Figma). Ctrl was ruled out: Ctrl+click is a right click on macOS, and Ctrl+wheel zooms.
- **Status bar flicker (bug fix, user report):** a hint with keys (`<kbd>`) made the bar 1 px taller than a hint without. Hovering a point swaps the hint, so the viewer resized by 1 px, and the canvas was cleared and redrawn, which flickered. The shift could also toggle the hover again. The bar now has a fixed height.

Tests:
- `web/tests/picker.test.js`: 5 new or rewritten tests (measure kinds, `constrainMeasure`, `polygonArea`/`pathLength`, `measureText`/`measureJSON` per kind, `statusHint`); 53 in all.
- `tests/e2e_picker.py`: 175 checks in all. New checks: the status bar for editing and measuring, clear of the minimap, and at a fixed height while a point is hovered; Shift keeps a polygon point vertical to the last one; Polygon from ▾ with area and perimeter of a known rectangle; Remove last and Clear shown only with points; Copy ▾ JSON; a right drag pans without removing a point; right click, `Backspace` and Remove last each remove one point; Point mode; on the phone, tap measuring with Remove last and Clear and the touch wording of the status bar. The `--shots` option also saves `15_polygon.png`.
