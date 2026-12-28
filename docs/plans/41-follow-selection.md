# Plan 41: the edges panel follows the selected point, corner clicks find their corner

Prompt: [41-prompt.md](41-prompt.md). Status: done (2026-12-28, version 0.17.0). Branch `plan/41-follow-selection` from `main` (938ed99, version 0.16.0), in the main working directory. The uncommitted changes in `data/annotations*.jsonl` stay as they are and are never committed.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Model and viewer: panel follows the selection, corner clicks go to the nearest corner; node tests
- [x] 2. Browser checks, help and docs, version 0.17.0, outcome; ask how to merge

**Resume here:** all phases are done; only the merge is open.

## Context

The floating edges panel only changes when you press a button or finish an edge. When you edit a point on another edge, the next click still goes to the old edge. With *Add: Arc guide*, a click goes to the preselected corner (usually Top left), even when it was made at another corner, so the guide is saved for the wrong corner. The panel should follow what is being edited, and the position of a click should decide the corner. The first annotation (2 points per edge, then the next open edge) must work as before.

Decided with the user:

- While edge points are being added and edges are still open, touching a finished edge does not move the panel.
- For corner kinds the position wins over the buttons; they only decide when no corners are known.
- *Corner* pins follow the same rule as arc guides.

## Behaviour

**Panel follows the selection** (click or drag of a point, or moving it to another edge from its menu):

| Selected | Panel |
| --- | --- |
| Edge point or bend guide | Its edge becomes active |
| The same, but *Add* is *Edge point*, its edge has 2 or more edge points and the active edge has fewer than 2 | Active edge stays (first annotation) |
| Corner or arc guide | Its corner becomes active |

*Add* itself does not change: selecting a bend guide while *Edge point* is chosen only changes the edge. Undo restores the active edge from before the edit, as now.

**Corner clicks** (*Corner* and *Arc guide*), first match wins:

1. The picked card has all four corners: the nearest one.
2. A detection exists: the nearest corner of any detected card, if it is within 10 % of that card's diagonal. Checking all cards avoids taking the wrong corner when cards lie side by side.
3. Otherwise the active button's corner, as now. Pinning four corners without points or a detection keeps its order.

After placing, the next open corner after the placed one becomes active. If the found corner already has its pin or arc guide, nothing is added or moved: it is selected instead, the panel shows it, and the status bar says "has its arc guide already: drag it", so the click is not silently lost.

## Implementation

### 1. Model and viewer

[picker.js](../../src/web/picker/picker.js):

- `followSelection(s, selection)`: returns the state with `activeEdge` or `activeCorner` set by the table above, using `mainCount` and `MIN_POINTS`. Used by `select` and `setPointEdge` in `reduce`. `addPoint` and `addCorner` keep their own advance.
- `cornerFor(s, p)`: the three steps above, with `derive(s).quad`, `s.hint.quad`, `s.hint.cards[].quad`, and `dist` / `quadDiagonal` from [geometry.js](../../src/web/lib/geometry.js). Hint quads are in TL TR BR BL order, as Adopt uses them.
- `addCorner` uses `cornerFor(s, a)` instead of `s.activeCorner`, and still returns the same state for a filled corner. The undo label in `createStore` uses it too, so it names the real corner.
- `statusHint`: when the corners are known, "Click adds the arc guide of the nearest corner" (or "pins the nearest corner"), and the "already" text only while the active corner is filled and selected or no corners are known. Without known corners the text stays as it is.

[viewer.js](../../src/web/picker/viewer.js), `onUp`: for a corner kind, a filled `cornerFor` corner dispatches `select` for its pin or arc guide, else `addCorner`.

Tests in [picker.test.js](../../tests/web/picker.test.js):

- the active edge follows a selected point and a bend guide, and a point moved to another edge;
- during a first annotation a finished edge does not take over, an open one does; with *Bend guide* it always follows;
- an arc guide clicked at the top right with Top left active lands on TR, undo label included, and the next open corner follows;
- the same from a detection only, with two cards side by side, and beyond the limit (falls back to the button);
- a filled corner stays unchanged. The existing "blocked" tests stay valid.

### 2. Browser checks, docs, version

- [e2e_picker.py](../../tests/e2e/e2e_picker.py): in `corner_kinds`, place arc guides starting at the top right without choosing a button, and click near a filled corner. In a section with placed points, drag a Left point and check that the panel shows Left and the next click adds there. Checks wait for conditions instead of reading once.
- Help text in [ui.js](../../src/web/picker/ui.js) (help list and keys 1–4), README *Points* and *Corners*, the arc guide paragraph in `docs/outline.md`. [ui-style-guide.md](../ui-style-guide.md): a short rule with a feedback row (a panel's active item follows the selection; a position on the image beats a preselected button), with its date.
- Version 0.17.0 in `pyproject.toml`, `__init__.py` and `uv.lock`; plan outcome and the row in `docs/plans/README.md`.
- No debug image or layer: the panel, the selection and the status bar already show what was chosen.

## Verification

```bash
# lint, Python tests, web tests, unused code
uv run scripts/run_tests.py
npm run check
uv run --group e2e tests/e2e/e2e_picker.py --synthetic --skip-reconnect
```

- Run the changed browser checks with `slow_frames.py` as well, and once in a clean clone without `.models/`.
- By hand in the picker: annotate a new card from scratch (unchanged flow), correct a Top point while Right is open, drag points on all sides afterwards, place arc guides starting at the top right.
- The pipeline is not touched, so `regression.py` is not needed.

At the end I ask how to bring the branch back into `main` (you merge yourself, squash, or `--no-ff`).

## Limits

- Before any corners are known (no points, no detection), an arc guide still goes to the active button's corner.
- A detection that is clearly off can suggest the wrong corner for a click within its 10 % radius; the panel and the undo label show which corner was used.

## Outcome

As planned: `followSelection` and `cornerFor` in [picker.js](../../src/web/picker/picker.js), and the click on a filled corner in [viewer.js](../../src/web/picker/viewer.js). Details that the plan left open:

- The status bar says "has its arc guide already" (or "is pinned already") only when that corner is filled and its pin or guide is selected; otherwise, with known corners, it names the nearest corner.
- Undoing a drag also takes the panel back to the edge that was active before it, as the active edge is part of the undo step.
- The browser checks for dragged points are in the `bridge` section, those for the corner clicks in `corners`.
