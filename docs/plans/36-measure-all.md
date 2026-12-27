# Plan 36: measuring tools for print bleed, line art and card info

Status: done (2026-12-27, version 0.12.0). Branch `plan/36-measure-all` from `main` (84358e7, version 0.11.0), in the main working directory.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Shared measuring code; the picker uses it, unchanged for the user
- [x] 2. Pointer hooks in `ui/stage.js`, the measuring controller, mm; print bleed
- [x] 3. Card info
- [x] 4. Line art
- [x] 5. Gallery, help, docs, version, outcome; ask how to merge

**Resume here:** all phases are done; only the merge is open.

## Context

The picker has a ruler button in the toolbar that opens a floating measuring panel: pointer position with distance to the card outline, grid, measuring a point / distance / polygon, loupe, guide lines, copy as text or JSON. The user finds this useful for the other apps too and wants all of it there: the button and the panel.

The code is tied to the picker today: state in its store (`picker/picker.js`), drawing in its canvas (`picker/viewer.js`), panel in `picker/ui.js`, markup in `picker.html`. The other three apps share `ui/stage.js`. An app may not import from another app, so the measuring code moves to `lib/` and `ui/`, and all four apps use one copy.

Decided with the user: the same keys in all apps; px and mm on flat cards; work in the main directory.

## How it works for the user

**Ruler button** as the first entry of the *View* group in all apps, disabled without a picture. It shows and hides the same panel, top left, movable by `⠿`, with the same controls as in the picker. Hiding it ends measuring. Panel, grid, loupe and guide lines stay for the next card; the points are cleared (as in the picker). Measuring is not part of undo.

**While *Measure* is on**, a click only measures: no mark in line art, no choosing or editing of a box in card info, no dragging of the art frame. A left drag still moves the picture, as these apps do. A right click removes the last point, `Shift` keeps to one direction, and `Esc` clears the points first, then ends measuring, before it does anything else in the app. The status bar shows the picker's hints, with "drag" instead of "right drag".

| Key | Everywhere | Moved to make room |
| --- | --- | --- |
| `G` | next grid, opens the panel | print bleed *Guides*: now `L` (lines) |
| `M` | measuring on / off, opens the panel | |
| `Z`, `X` | loupe, guide lines | |
| `C` | copy the position under the pointer | print bleed *View*: now `V` as in line art; line art *Click*: now `K` |
| `Backspace`, `Del` | last measure point off, while measuring | |

**Units:** px of the card, and mm from the card's width of 63 mm: `A→B 118.0 px = 9.9 mm`, also for perimeter, area (mm²) and the distance to the edge, in the readout, on the picture and in the copied text. JSON stays px only. The picker stays px only.

**What is measured:**

| App | Coordinates | Distance to |
| --- | --- | --- |
| Print bleed | px of the result, 0 at the card's corner, so that they do not change with the width of the bleed (negative in the bleed). With another resolution the points are converted. | the cut line, with its rounded corners |
| Card info | px of the opened file | the selected box if there is one, else the edge of the card |
| Line art | px of the opened file, also when the drawing is enlarged, so that steps can be compared. *Side by side* shows points and grid on both pictures at the same place of the card. | the edge of the card |

In print bleed's *Compare methods* there is no single picture: the button is disabled and the panel hidden, and it comes back with *Result*.

**One rename, also in the picker:** the panel's *Guides* button becomes **Crosshair** (key stays `X`), because print bleed already has *Guides* in its toolbar with another meaning, and the style guide wants one name per concept.

## Implementation

**`lib/measure.js`** (new, pure, no DOM), moved out of `picker/picker.js` and made independent of its state:
- modes and grid values; the state `{grid, show, loupe, cross, on, mode, points}` and its steps (toggle, mode, point, remove last, clear)
- `measureLive`, `constrainMeasure`, `measureText`, `measureJSON`, the panel's readout text, and the measuring part of `statusHint`
- they take a *reference* `{name, offset(p), mmPerPx}` instead of the picker's state; without `mmPerPx` the texts are exactly today's

It uses what `lib/geometry.js` has already: `gridSteps`, `polygonOffset`, `nearestSide`, `polygonArea`, `pathLength`. `CARD_W_MM` comes from `lib/bleed.js`.

**`ui/measure.js`** (new, a canvas helper beside `ui/stage.js`):
- moved from `picker/viewer.js`: `drawGrid` (with an area instead of W and H, so that it can start below 0), `drawMeasure`, `drawCrossGuides`, `outlinedText`, `crispLine`, `snapView`
- `createMeasuring(…)`, the controller for the three apps: holds the state, connects panel, stage and loupe, and handles its keys (`onKey(e)` returns true if it used the key). The app supplies the *sheets* (where the card lies in the stage; line art side by side has two), the reference, and `onChange`.

**`ui/components.js`, `ui/components.css`, `ui/icons.js`:** `createMeasurePanel` from `picker/ui.js`, which now writes its own markup, so that the four pages have only an empty `<section class="measure-panel">`; the block's styles from `picker.css`; the menu icons `measure` and `copy`, and the ruler icon. The picker's phone rule that leaves room for its preview stays in `picker.css`.

**`ui/stage.js`** gets optional hooks: pointer position while hovering (with `Shift`), and right click without a drag. The apps' own `onClick`, `grab` and `cursor` step aside while measuring; the cursor is then a crosshair. The loupe draws the stage's `paint` and `over`, so boxes and cut lines are seen in it. Pixel centres stay at whole numbers, as in the picker (half a pixel of offset to the stage).

**Picker:** its store keeps its state and action names and calls the shared functions; `offsetToOutline` stays there as its reference. Nothing changes except the *Crosshair* label.

**Per app:**
- *bleed*: button, section, keys, status bar, help; `compute()` converts the points when the resolution changes
- *info*: `Esc`, `Del` and the arrow keys go to measuring first; hovering marks no box while measuring; the preview of the selected box and the panel both start at the top left, so the preview goes below the panel (like the picker's `stackPanels`)
- *lineart*: the mark chips let clicks through while measuring; `place` / `locate` of `lineart/stage.js` give the sheets

Panel and preview stay clear of the minimap, also on a phone, where the panel wraps.

## Phases

0. Branch; this plan as `docs/plans/36-measure-all.md` with `36-prompt.md`, a row in `docs/plans/README.md` (in progress), a heading in `todo.md`.
1. Move the code; the picker runs on it. The existing tests of the picker are the proof that nothing changed: only their imports and the *Crosshair* label may be edited.
2. Stage hooks, controller and mm, with print bleed as the first app, since it has the simplest picture.
3. Card info. 4. Line art.
5. Section in `gallery/sections.js`; help dialogs; README; `docs/ui-style-guide.md`: layout areas, the table of differences (no longer only the picker has floating panels), common keys, the known gap about `V` / `C` removed, feedback row, date; `docs/code-style-guide.md` (structure); version 0.12.0 in `pyproject.toml`, `__init__.py`, `uv.lock`; outcome. Then ask how to merge (default: the user merges).

Each phase ends with passing checks and its own commit.

## Verification

- **Unit** (`tests/web/measure.test.js`): modes, live line, `Shift`, texts with and without mm, a grid with a negative start, converting points. `structure.test.js` checks imports, toolbar order and gallery; add that every app has the ruler button and no key is used twice within an app.
- **End to end**, a `measuring` part in `e2e_bleed.py`, `e2e_info.py` and `e2e_lineart.py`: open the panel by button and by `G` / `M`; a distance with known px and mm; the readout; copy text and JSON; right click, `Shift`, `Esc` twice; a click while measuring makes no mark and chooses no box; the moved keys (`V`, `L`, `K`); phone layout without overlaps. Specific ones: points stay on the card when the bleed changes, both pictures of *Side by side* show the points, selected box as reference.
- New checks once with `slow_frames.py`, and once in a clone without `.models/`, as in CI.
- Commands: `uv run scripts/run_tests.py`, `npm run check`, `e2e_picker.py --synthetic --skip-reconnect`, the three app checks with `--synthetic`, `e2e_gallery.py`. One at a time, because of the memory limit. `regression.py` is not needed: the pipeline does not change.
- Screenshots of all three apps at 1280 px (does the toolbar still fit?), phone width and 125 % scale, looked at by eye.

## Not included

- mm in the picker, and measuring in print bleed's compare view.
- Saving measurements, or drawing them into the saved files.

## Outcome

Built as planned, with these differences:

- Phases 2 to 4 are one commit, as the three apps were finished and checked together.
- In all apps, also the picker, the buttons of the panel come first and the readout last (feedback after the first look). With mm the readout is long, and in front it pushed the buttons onto a second line. It has a fixed width, so new numbers do not move it. Lines that wrap start below the first button, and a number stays with its unit. The edges panel of the picker got the same indent, button height and gaps.
- *Edit* in card info ends measuring, as both decide what a click does.
- `tests/e2e/measuring.py` has the checks that are the same for all three apps; each app's script adds its own.
- The readout of the idle panel says "Move over the picture" instead of "photo", also in the picker, and the titles of the grid spacings say only "pixel".
