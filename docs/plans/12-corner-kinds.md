# Plan 12: corner points and arc guides by hand (Add kinds per corner)

Prompt: [12-prompt.md](12-prompt.md) (todo items under *09* and *11*). Status: **done** (2026-12-21).

## Progress

- [x] 0. Branch `plan/12-corner-kinds`, plan stored (this file, the prompt, README row, todo pointers)
- [x] 1. Model: place kinds corner and arc, `activeCorner`, `addCorner` / `setArc` / `removeArc`, hints, node tests
- [x] 2. Viewer: click, hit test, drag and trash for arc guides
- [x] 3. Edges panel (Add first, buttons per kind), menus, keys, help, e2e checks
- [x] 4. Docs and outcome notes, then ask how to merge

All phases are done; the outcome is at the end. Only the merge into `main` is open.

## Context

Arc guides (one point on each rounded corner, `state.arcs`) set the output's corner radius, but they come only from *Adopt ▾ Outline*, which needs the backend. Corners can be pinned only by dragging a corner marker, and a marker exists only once the edge lines cross. Two todo items close this gap: *09* "Arc guides added or moved by hand" and *11* "More kinds for the edges panel's *Add*: corner points, arc guides".

Answers from planning:
- **Edges panel restructured**: *Add ▾* moves to the front. The four buttons follow the chosen kind:
  - *Edge point*: Top / Right / Bottom / Left, with the count of edge points (as now);
  - *Bend guide*: the same edges, with the count of bend guides;
  - *Corner* and *Arc guide*: the buttons become the corners TL / TR / BR / BL, with a 0/1 count.
- **Active corner** that advances after each click, like the active edge.
- **Blocked**: a corner that already has its pin (or its arc guide) takes no second one from a click. It can still be dragged, or removed first.
- **Not done**: "Arc guides as a group of their own". They work together with the bend guides (the fitted curve is drawn per edge colour, the arcs in their own neutral colour), so the item is dropped from the todo.
- **Scope**: all phases this session, then ask how to merge.

## 1. Model (`web/picker.js`)

- `PlaceKind`: `'point' | 'guide' | 'corner' | 'arc'`. `PLACE_KINDS` gets *Corner* ("Pins a corner where you click: it replaces the crossing of the edge lines") and *Arc guide* ("A point on the rounded corner: sets the corner radius; never moves a corner"). `B` cycles through all four.
- Helpers:
  - `placesCorner(s)` (kind is corner or arc);
  - `PLACE_GROUP` (point, corner → `points`; guide, arc → `guides`);
  - `PLACE_PAIR` (point ↔ guide, corner ↔ arc), for the checklist link.
- State: `activeCorner: Corner` (`'TL'`). It is reset on `loadImage` and `clearPoints`, and goes into the undo snapshot next to `activeEdge`.
- `nextOpenCorner(s, kind, from)`: the next corner (order TL TR BR BL, starting after `from`) without a pin or arc guide, depending on the kind. Without one, it returns `from`.
- New actions (all undoable, with `describe` labels):
  - `addCorner {x, y}`: at `activeCorner`; a no-op when the corner is already filled. Corner kind → `pinned`, arc kind → `arcs`. It selects the corner or the arc, advances `activeCorner` to the next open one, and shows the group;
  - `setArc {name, x, y}`: for drags (transient);
  - `removeArc {name}`.
- Existing actions:
  - `pinCorner`: unchanged;
  - `setActiveCorner {name}`.
- Selection: a new kind `{kind: 'arc', name}`. `setShow` with guides off drops it; `removeGuides` and `clearPoints` drop it.
- `setPlace`:
  - shows the kind's group (`PLACE_GROUP`);
  - for a corner kind, it moves `activeCorner` to an open corner when the current one is filled.
- `setShow` linkage, generalised with `PLACE_PAIR`:
  - unticking *Edge points* while the guides are shown switches point → guide and corner → arc;
  - ticking them, or unticking *Bend guides*, switches back (guide → point, arc → corner);
  - with both off, ticking a group switches to that group's kind of the same family.
- `statusHint`:
  - corner kinds: "Click pins the TL corner" / "Click adds the arc guide of the TL corner";
  - when filled: "TL is pinned already: drag it, or choose another corner (1–4)";
  - `hover: 'arc'`: "Drag to move the arc guide · click for its menu";
  - the dragging text for an arc;
  - "1–4 choose the corner" in corner kinds.
- Node tests (`web/tests/picker.test.js`):
  - `addCorner` pins and advances;
  - a filled corner is blocked;
  - an arc is added, moved and removed;
  - undo restores `activeCorner`;
  - `setPlace` cycles through 4 kinds;
  - the `setShow` pair switching (corner ↔ arc);
  - `setShow` drops an arc selection;
  - `picks` / `fromPicks` round-trip of hand-made arcs (already covered by the format, but add one check).

## 2. Viewer (`web/viewer.js`)

- Click on empty photo: `placesCorner(s)` → dispatch `addCorner`, else `addPoint` (as now).
- `hitTest`: arc guides (when `show.guides`) as `{kind: 'arc', name, x, y}`. Edge points win first, then arcs and bend guides by distance, then corners.
- Drag:
  - an arc → `setArc` transient, undo label "move arc guide TL";
  - the trash → `removeArc`;
  - the selected arc square is drawn larger and filled, like a selected bend guide.
- Hover hint and cursor for arcs.

## 3. Edges panel, menus, keys (`web/index.html`, `web/ui.js`, `web/app.js`, `web/style.css`)

- `index.html`: the place combo comes first (after the grip). The four buttons get a neutral `data-action="slot"` with `data-slot="0..3"`; Clear stays last.
- `createEdgePanel.update`: by kind, it sets each button's:
  - label: *Top*… or *TL*… (title "Top left corner (1)");
  - count: main points, bend guides, pin 0/1 or arc 0/1;
  - `--active` (the active edge or corner);
  - `--done` (points ≥ 2; guides ≥ 1; corner filled);
  - colour modifier: the edge colour; for a corner, its two edges' colours split on the left border, e.g. a gradient border.
  - `edge-panel__combo--guide` becomes a modifier for every non-default kind.
- `app.js`:
  - the `slot` action dispatches `setActiveEdge` or `setActiveCorner`;
  - keys 1–4 do the same, by kind;
  - Del / Backspace on a selected arc → `removeArc`.
- Radial menu (`ui.js`), for an arc: delete (Del), remove all outline guides, close. The corner menu is unchanged.
- Help (`helpHTML`): the *Add* kinds and the corner buttons; the arc guide legend row says it can be placed by hand.
- `README.md`: the picker bullets on *Add*, the corners and the arc guides. `docs/outline.md`: the arc guides can be placed by hand.
- e2e (`tests/e2e_picker.py`):
  - *Add: Corner* relabels the buttons to TL…BL with 0 counts;
  - 4 clicks pin all 4 corners and give a quad without edge points;
  - a 5th click adds nothing;
  - *Arc guide*: a click adds TL's arc, the info panel shows "arc r", and the radius default follows;
  - dragging an arc moves it;
  - its menu deletes it;
  - unticking *Bend guides* in arc mode switches to *Corner*;
  - the existing *Add* / edge-panel checks are updated to the `slot` selectors.

## 4. Docs and closing

- Plan files: `docs/plans/12-corner-kinds.md` (this plan, with Progress and *Resume here*) and `docs/plans/12-prompt.md` (the two todo items and the answers). README row 12. Outcome notes at the end.
- `docs/plans/todo.md`:
  - replace the *09* arc item and the *11* "More kinds" item with "Done in 12" pointers;
  - delete "Arc guides as a group of their own";
  - later items go into a new *12* section.
- Ask how to merge (squash, `--no-ff`, or the user merges).

## Work order

- Phase 0: branch `plan/12-corner-kinds` from `main`; plan + prompt, README row (in progress), todo pointers; commit.
- Phases 1–3: one green commit each. Each phase ticks Progress and updates *Resume here*.
- Phase 4: docs and outcome; commit; ask about the merge.

## Critical files

- `web/picker.js`: kinds, state, reducers, hint, `describe`
- `web/viewer.js`: click, `hitTest`, drag, drawing of the selected arc
- `web/ui.js`: `createEdgePanel`, the radial menu, help
- `web/app.js`: actions, keys
- `web/index.html`, `web/style.css`
- tests: `web/tests/picker.test.js`, `tests/e2e_picker.py`

Reused as they are: `B.arcRadius` and `P.deriveBend` (the radius from the arcs), the info panel's "arc r", the output radius default, `picks` / `fromPicks` (the arcs are already saved), the trash, `createComboButton`.

## Verification

- `node --test web/tests/` (all existing tests pass, plus the new ones).
- `tests/e2e_picker.py --skip-reconnect` with the new checks.
- Manual check through the bridge:
  - on image07, place edge points, switch *Add* to *Arc guide* and click on the 4 rounded corners. The corner radius field's default changes ("from arc guides"), and the transparent preview's corners follow;
  - switch to *Corner* and pin a corner by clicking. The next click goes to the next open corner; once all are filled, clicks add nothing and the status bar says why.

## Outcome: deviations from the plan (2026-12-21)

- **As planned**: `PLACE_KINDS` with *Corner* and *Arc guide* (`B` cycles through four), `PLACE_GROUP` / `PLACE_PAIR`, `placesCorner`, `cornerFilled`, `nextOpenCorner`, `state.activeCorner` (in the undo snapshot), `addCorner` (blocked on a filled corner), `setArc`, `removeArc`, `setActiveCorner`, the `arc` selection, the checklist link by family (edge point ↔ bend guide, corner ↔ arc guide), the status bar texts, the edges panel with *Add* first and four `slot` buttons, the arc guide's radial menu (delete, remove all outline guides), help, README and `docs/outline.md`.
- **Corner labels written out**: *Top left* … *Bottom left* instead of TL … BL (the UI keeps written-out labels). Corner buttons show each of their two edges' colours on that edge's side: the left edge as the left border, the right edge, top and bottom as inset stripes (so the active state's accent border does not hide them).
- **Added**: while *Add* is *Arc guide*, `hitTest` skips the corner markers. An arc guide lies a few px inside its corner, so the click otherwise opened the corner's menu (found by the e2e check). Keys `1`–`4` and the arrow nudges also work on corners and arc guides; Del removes a selected arc guide. The dragging hint names what is dragged (point, corner or arc guide).
- **Kept as is**: the active corner does not move when the kind changes unless that corner is already filled, so after pinning all four (the last one BL), *Arc guide* starts at BL. The buttons show it.
- **Not done**: the later items are in [todo.md](todo.md#12--corner-points-and-arc-guides-by-hand-12-corner-kindsmd) (a click on an unpinned corner marker in *Corner* opens its menu; snapping a hand-placed arc guide to the corner's edge).
- **Follow-up after review**: the right corners show the right edge's colour on their right side.
- **Follow-up after review (2)**, asked for while reviewing the guides: the *Layers* tab is shown in file:// mode too (the photo row and the new row; the debug layers still need the backend), since fading the photo out makes the guides easier to see. The new *Lines* row sets the width of all drawn lines (`state.lineScale`, `P.LINE_SCALE` 0.5×–4× in steps of 0.25, ↺ back to 1×; kept for the next image, not undoable). It covers the edge lines, neighbour segments, quad, bend curves, corner arcs, pin connectors, the detected outline and the hint, and dashes grow with it. Point markers, labels and the measuring tool keep their size (the user chose width only).

Tests: `node --test web/tests/` (72, 4 new), `tests/e2e_picker.py --skip-reconnect` (210/210; the new `corner_kinds` section has 14 checks, the Layers tab in file:// mode 3).
