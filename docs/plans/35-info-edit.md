# Plan 35: edit mode for the boxes of the card info page

Status: done, not merged yet. Branch `plan/35-info-edit` from `main` (33555be, version 0.10.0), in the main working directory.

## Progress

- [x] 0. Branch, plan stored
- [x] 1. Model: corrections, tests
- [x] 2. Editing the art window: mode, handles, undo, saving
- [x] 3. Every other entry, adding missing ones, the list
- [x] 4. Test data: backend, button, comparison script
- [x] 5. Docs, version, outcome; ask how to merge

**Resume here:** nothing left but the merge.

## Context

The card info page shows where everything on a card is printed, but a wrong box cannot be corrected, so *Save: Art window* cuts a wrong picture and the JSON holds wrong places. The idea of 2026-12-27 in `todo.md` asks for an edit mode with undo, reset and marks for changed boxes, and suggests keeping the corrections as test data for the recognition.

Decided with the user: an *Edit* button (key `E`); any missing entry can be added; corrections can be kept as test data through the backend; work in the main directory.

## How it works for the user

**Looking** stays as it is. **Edit** in the toolbar (after *Labels*, accent while on) changes what a click on the picture does:

- A click on a box or a row selects it: handles at sides and corners, nothing fades out. Of boxes in each other the smallest one is taken, as now.
- Only the selected box can be dragged: inside moves it, a side or corner resizes it. A drag anywhere else moves the picture, so nothing is shifted by accident.
- Keys held during a drag, as in drawing programs. They can be pressed or released at any time during it, and the status bar names them:

| Drag | `Shift` | `Ctrl` (`Cmd` on a Mac) |
| --- | --- | --- |
| Inside (move) | only horizontally or vertically, whichever is further, as in the picker's measuring | – |
| Side | – (it has only one direction) | the opposite side moves as well, mirrored: the middle stays |
| Corner | only the width or only the height changes, whichever is further | all four sides move, mirrored around the middle |

- `Delete` or `Backspace`, or *Remove* in the side panel, removes the selected box: nothing is printed there. Its row stays in the list, struck through, with `↺` to bring it back.
- A magnifier shows while dragging. Arrow keys move by 1 px of the picture, with `Shift` 0.1 px, acting on what was grabbed or clicked last (whole box, side or corner; that handle is filled); with `Ctrl` a side or corner is mirrored here too. `Esc` first drops the selection, then leaves the mode.
- The **border** is one width in the record, so dragging any side changes the width all around; it cannot be moved, and `Shift` and `Ctrl` change nothing.
- While a box is selected, its original place is a dashed line, if it differs.

**Changed boxes** have a `✎` instead of the similarity dot in the list (*Corrected by hand*) and in their label, in both modes. The art window's size in the list follows.

**Side panel**, a section *Corrections* above the values, visible in edit mode or when something is corrected:

- the number of corrected boxes, *Reset all*, and *Reset* for the selected one; each changed row also has `↺` in edit mode;
- *Add…*: a menu with everything the card has no box for (art window, border, icons, a further stamp, texts). The new box appears in the middle of the visible part of the card, selected. Resetting or removing an added box takes it away completely. Values of added entries are *unknown*, as nothing is read;
- *Keep as test data* (phase 4).

**Undo and redo** (shared buttons, `Ctrl+Z` / `Ctrl+Y`) work in both modes. One drag, or arrow keys within a second, is one step (*move Name*, *resize Art window*, *add Stamp*, *remove HP*, *reset all*).

**Nothing is lost:** corrections are kept in the browser per picture (SHA-256 of the file, the last 50) and come back when it is opened again, with a message. So opening another card needs no question. Examining the same card again keeps them.

**Saving:** *Art window* uses the corrected or added window. After removing the window there is none to save, and the message says so. *Values* has the corrected boxes in their usual places and leaves out removed ones, plus `"edited": {"layout": {"from": [box], "to": [box]}}` (`from` null: added, `to` null: removed). Without corrections the file is the same as today.

## Implementation

**Model**, `src/web/info/edits.js` (new, no DOM). The state is only `{key: box}`, null for a removed one; everything shown is derived from `applyEdits(record, edits, ratio)`, which gives a corrected copy of the record, so `entries()`, the pieces, the labels and both saves follow without special cases.

- `Entry` in `values.js` gets a `key`: its `id`, but `stamp`, `stamp:2` … for stamps, which share an id for the eyes. Also `edited` and `original`.
- The keys are given before anything is removed, so that removing the first stamp does not turn the second one into the first.
- Functions: `applyEdits`, `editedOf` (for the JSON), `missing` (for *Add…*), `dragBox(box, part, dx, dy, {lock, mirror})` with limits (inside the card, smallest size, border as one width; mirrored, both sides stop together), `startBox`.
- Unknown and full art need care: an added window on a full art card keeps its kind; an unknown stage has its place in `fields`; added icons have `name: null`.

**Page**

- `stage.js`: `selected`, handles, `grab` and `cursor` through the existing `grab` hook of `createPanZoom`; the grab distances and side detection follow `lineart/stage.js` (8 px mouse, 22 px touch). On tiny boxes the inner grab area shrinks to a third of the box, so that it can still be moved. A selected box shows even if its eye is off.
- `ui/stage.js`: a drag always computes from the box at its start and the whole distance, so that a key pressed or released on the way takes effect at once. For that `grab().move` also gets the state of the modifier keys, and is called again when one changes. Print bleed and line art ignore the new argument.
- `app.js`: the mode, `createHistory` from `lib/history.js` with keys and `close()` for grouping, `createHistoryButton`, the keys. The chosen and selected entries are remembered by `key`, as adding one shifts the indexes.
- `panel.js`: today it rebuilds when `entries` is another array. It then has to rebuild only when the list of keys changes, and otherwise update values, marks and pieces in place, so that no click or focus is lost.
- **Loupe:** the picker's is private in `picker/viewer.js`. Its shell (element, position, crosshair) moves to `ui/components.js` / `components.css` as `createLoupe(root, paint)`, with a section in the gallery; the picker uses it with its own `paint`.
- `icons.js`: icons for the *Add…* groups and the undo steps. `info.html`: undo and redo after the file name, *Edit* after *Labels*.

**Test data**

- `src/card_straightener/boxes.py` (new): `boxes(record, ratio)` gives `{key: box}` with the same keys as the page (a shared fixture in `tests/fixtures/` checks both languages), and saving one record per picture into `data/info-boxes.jsonl`, in git. Locking, replacing in one step and the history file reuse the helpers of `feedback.py`.
- **Keeping a card says that all its boxes are right**, not only the corrected ones; the button's tooltip and message say so. So it also works for a card without any correction, and removed boxes count as wrongly recognised. What was missed by both is possible, so boxes that later code finds in addition are listed, but not counted as mistakes, unless they had been removed by hand.
- A record: SHA-256, file name, size, all `boxes` as they are now, `recognised` (all boxes of the code at that time), `edited` (keys), version and commit, time. Only places are confirmed, not the values. Keeping the same card again replaces its record. No picture. The page uploads its cards, so there is no lasting path; the hash identifies them.
- `POST /api/info-boxes` `{path, name, boxes, edited}` in `cli/webapp.py`, with checks of keys, numbers and limits (4xx with a sentence); `--info-boxes FILE` so that tests never touch the real file. The backend runs `inspect` itself for `recognised`.
- The button is greyed out with the reason if there is no backend, and has no key, as it writes data.
- `scripts/info_boxes.py check [DIR…]`: finds the pictures by hash (default `examples/`), runs the recognition and prints per box the overlap (IoU) and the largest difference in px at 600 px width, then and now, also what is missing, was removed by hand but is found again, or is new, with a summary per kind; stamps are matched by overlap. Pictures that are not there are listed. It reports only and is not part of CI.

## Phases

Each one ends with passing tests, a ticked box, an updated *Resume here* and a commit on the branch.

0. Branch; this plan as `docs/plans/35-info-edit.md` with `35-prompt.md`, a row in `docs/plans/README.md` (in progress), the `todo.md` entry linked.
1. `edits.js`, the `key` in `values.js`, tests in `tests/web/info.test.js`.
2. The mode for the art window: button, handles, `Shift` and `Ctrl`, loupe, keys, undo, autosave, both saves; `e2e_info.py` section *edit*.
3. All entries, border, *Add…*, removing, the *Corrections* section, marks, reset; phone layout.
4. Test data: Python, route, button, script, tests.
5. Docs: help dialog, `docs/card-info.md`, README (page, new option, script), `ui-style-guide.md` (the two rows that say card info has no undo and is only for looking; the rule that only a selected box can be dragged), `todo.md`. Version 0.11.0 in `pyproject.toml`, `__init__.py` and `uv.lock`. Outcome, then ask how to merge.

## Not included (see [todo.md](todo.md))

- Correcting values (type, stage, stamp names), and naming an added stamp.
- Snapping to edges; different border widths per side; removing kept test data from the page.

## Verification

- `uv run scripts/run_tests.py` and `npm run check`. `structure.test.js` then requires undo and redo in every app.
- `uv run --group e2e tests/e2e/e2e_info.py --synthetic --sections backend`, once more with `slow_frames.py`, and without `--synthetic`. New checks: a click in edit mode selects without fading; drag of inside, side and corner at 125 % scale; a drag beside the box pans; `Shift` and `Ctrl` for each kind of drag, also pressed in the middle of it and at the edge of the card; arrow keys are one step; remove and bring back, also the first of two stamps; undo, redo, reset one and all; add an art window on full art and save it with the right pixels; the two stamps are edited separately; the border; the JSON with and without corrections; restored after a reload; the test data record, with and without corrections; touch and phone width; looking mode unchanged.
- `e2e_picker.py --synthetic --skip-reconnect` and `e2e_gallery.py`, because of the loupe. The static section and `e2e_pwa.py` on a fresh build. One heavy job at a time.
- By hand: screenshots at 1280 px and 390 px; correct a few boxes on `SM9_EN_53.png` and a full art card, then run `scripts/info_boxes.py check`.
- `regression.py` is not needed, as the detection pipeline does not change.

## Outcome

Built as planned, with these differences:

- Phases 2 and 3 are one commit, as the code is the same for every kind of box.
- The test data has no list `edited`: it follows from comparing `boxes` with `recognised`.
- On the static page, which never has a backend, *Keep as test data* is not shown at all; it is greyed out only while the backend does not answer.
- The magnifier shows the dragged side or corner, and for a moved box its corner next to the pointer, as its middle says nothing about its place.
- *Reset* for one box is in the *Corrections* section as well as in its row (`↺`), since the row can be scrolled out of sight.
- `e2e_info.py` has a section of its own, `edit`, so that it can run beside the others.

Added after the first use:

- The list of *Add* stays inside the window and names what has a box already.
- Kept test data comes back with the card if the browser has no corrections of its own. Before, *Reset all* and a reload showed the recognised boxes, although the kept ones were in the backend.
- A preview of the selected box at the top left.
- The rarity symbol is recognised ([card-info.md](../card-info.md#rarity-symbol)), so it is an entry like the others. The box of the number no longer includes it. At first the shiny, Mega Hyper, Black/White and 30th anniversary symbols had no name; with sharp images of them they are recognised too.
