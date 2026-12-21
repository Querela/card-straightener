# Plan 11: visibility groups in the picker (eye as split button)

Prompt: [11-prompt.md](11-prompt.md) (the todo item under *09*). Status: **done** (2026-12-21).

## Progress

- [x] 0. Branch `plan/11-visibility`, plan stored (this file, the prompt, README row, todo pointer)
- [x] 1. Model: `show` groups in the state, reducers, node tests
- [x] 2. Drawing and hit testing (viewer, minimap, status bar)
- [x] 3. Toolbar: eye as split button with a checklist that stays open; help; e2e checks
- [x] 4. Docs and outcome notes, then ask how to merge

All phases are done; the outcome is at the end. Only the merge into `main` is open.

## Context

Bend guides and their fitted curves are hard to edit, because the bolder straight edge lines and the main points of the same edge are drawn on top of them. Right now the eye button (H) can only hide or show everything at once. The fix is to make the parts of the drawing visible or hidden on their own.

Answers from planning:
- **Control**: the eye becomes a split button. A click or H still hides or shows everything. The ▾ opens a checklist with one entry per group. **The checklist state is kept while the eye hides and shows everything.**
- **Groups (4)**: *Edge points*, *Edge lines*, *Bend guides*, *Bend curves*.
- **Lines off** means not drawn at all. No faint dotted fallback.

## Groups

| Group | What it draws (now in `drawScene`, `web/viewer.js`) |
| --- | --- |
| Edge points | main edge points with their residual labels, corner markers (ring or diamond) with their labels, pinned-corner connectors with their distance |
| Edge lines | help lines (fitted or neighbours) and the quad outline |
| Bend guides | `sample` points (hollow dots, with the selected one's residual) and arc guides (squares) |
| Bend curves | fitted bent sides, corner arcs, and the detected outline (`s.outline`, thin) |

The mask (Aid) stays tied to the eye only. The hint is not affected.

## 1. Model (`web/picker.js`)

- State: `show: {points, lines, guides, curves}`, all `true` in `initialState`. It is kept on `loadImage`, the same way as `lineMode`. Add it to the state typedef.
- `setShow {group, on}`:
  - sets one group;
  - turning a group **on** while `showPicks` is false also sets `showPicks: true`, so the change can be seen;
  - turning a group off drops the selection if it belongs to that group (a main point or a corner for `points`, a sample point for `guides`).
- `setShowPicks`: unchanged. It never touches `show`, so the eye keeps the checklist state.
- A click that adds a main point (`addPoint`) while `show.points` is off turns `points` back on, so the new point can be seen.
- Export `SHOW_GROUPS` (value, label, title) for the UI and the help.
- Node tests in `web/tests/picker.test.js`:
  - `setShow` on and off;
  - the eye off and on keeps `show`;
  - turning a group on while everything is hidden shows everything again;
  - the selection is dropped;
  - `addPoint` shows the points again;
  - `show` is kept on `loadImage`.

## 2. Drawing and hit testing (`web/viewer.js`, `web/picker.js`)

- `drawScene`: wrap each block in its group's flag, as in the table above.
- `hitTest`: skip main points and corners when `!show.points`, and sample points when `!show.guides`. A hidden point can then be neither dragged nor opened in its menu.
- Minimap (`createMinimap`): the quad only with `lines`, the point dots only with `points`.
- Status bar hint (`P.statusHint`): when the eye is on and a group is off, add one segment, e.g. "Hidden: edge lines, bend curves (▾ next to the eye)".

## 3. Toolbar (`web/index.html`, `web/ui.js`, `web/app.js`, `web/style.css`)

- `index.html`: replace the eye `<button data-action="picks-toggle">` with `<div class="combo-button" data-combo="show">`. The two eye SVGs move into `ui.js`, or are kept as a template.
- `createCheckButton` gets two options:
  - `mainHTML`: icon content for the main part, using the `combo-button__main--icon` style;
  - `keepOpen`: picking an entry flips it and re-renders the items, and the menu stays open.
- To support that, `createPopupMenu` gets `keepOpen`. On a pick it then skips `open(false)`, calls `setItems(itemsOnOpen())` and focuses the same item again.
- Entries use `menuitemcheckbox` with `aria-checked`. The check mark comes from the existing `--selected` style.
- The main part keeps `data-action="picks-toggle"`, so the existing toolbar handler, `togglePicks` and H keep working. Its pressed/active state and title follow `showPicks`, as in `createToolbar.update` now. The title also names any hidden groups.
- Partial state: when the eye is on and some group is off, the ▾ gets a small marker (a modifier class) so the button shows that the view is filtered.
- `onToggle(group)` → `store.dispatch({type: 'setShow', group, on: !s.show[group]})`.
- Help legend (`helpHTML`): one line on the ▾ checklist.
- e2e (`tests/e2e_picker.py`, next to the current eye checks at about line 445):
  - unticking *Edge lines* in ▾ keeps the menu open and sets `show.lines` false;
  - H off and on keeps `show.lines` false;
  - with *Bend guides* off, a click on a guide's position does not open its menu;
  - ticking an entry while everything is hidden shows everything again;
  - the existing eye checks still pass (the selector stays `[data-action="picks-toggle"]`).

## 4. Docs and closing

- `docs/plans/11-visibility.md` outcome section; README row 11 set to done.
- `docs/plans/todo.md`: remove the item under *09* and replace it with a pointer to plan 11. Out-of-scope items go into a new *11* section. Candidates: faint dotted lines as a mode in between; saving the groups in localStorage.
- Update `README.md` and `docs/` wherever they describe the eye / H (to be found with grep).
- At the end, ask how to merge back to `main` (squash, `--no-ff`, or the user merges).

## Work order

Phase 0:
- create branch `plan/11-visibility` from `main`;
- write `docs/plans/11-visibility.md` (this plan) and `docs/plans/11-prompt.md` (the todo text);
- add README row 11 (in progress) and the todo pointer;
- commit.

**This session: phase 0 only, then stop and wait for the user** before starting phase 1.

Phases 1–4: one commit each, with the tests green. Each phase ticks its box and updates *Resume here*.

## Critical files

- `web/picker.js`: state, reducers, status hint, `SHOW_GROUPS`
- `web/viewer.js`: `drawScene`, `hitTest`, minimap
- `web/ui.js`: `createPopupMenu`, `createCheckButton`, `createToolbar`, `helpHTML`
- `web/index.html`, `web/style.css`, `web/app.js` (wiring the `onToggle`)
- tests: `web/tests/picker.test.js`, `tests/e2e_picker.py`

## Verification

- `node --test web/tests/`: the new reducer tests, and all existing ones still pass.
- `tests/e2e_picker.py` (the current way of running it, as in plan 09), with the new checks.
- Manual check:
  - open image05 through the bridge and use *Adopt* with corners and outline;
  - untick *Edge lines* and *Edge points*: only the bend guides and the curves are left, and a guide can be dragged without grabbing a main point;
  - H hides everything, and H again brings back the same filtered view.

## Outcome: deviations from the plan (2026-12-21)

- **As planned**: `P.SHOW_GROUPS` and `state.show` (kept by the eye and for the next image, not part of undo), `setShow`, `addPoint` showing the edge points again, `drawScene` / `hitTest` / minimap by group, the status bar segment "Hidden: … (▾ next to the eye)", the eye as a split button whose checklist stays open, the help and the README.
- **Toolbar**: `createCheckButton` got `mainHTML` (an icon), `mainAction` (the main part's `data-action`, so the toolbar's existing `picks-toggle` handler and H keep working unchanged) and `keepOpen`. `createPopupMenu` got `keepOpen`, and entries with a `check` field are `menuitemcheckbox` with `aria-checked` (Adopt ▾ uses them now too). The eye icons moved from `index.html` to `ui.js` (`EYE_ICONS`); their CSS rule now keys on `[aria-pressed="true"] >` instead of `.toolbar__button`.
- **States**: `combo-button--pressed` (all hidden, the accent fill of the former active eye) and `combo-button--filtered` (some group off: accent border, and the eye gets a dashed strike, a third icon `toolbar__icon--partial`; at first a dot before the ▾, which read like a stray character, so it was replaced after review). The eye's tooltip names the hidden groups.
- **Mask**: the Aid mask stays tied to the eye only. Pinned-corner connectors belong to *Edge points*.
- **Added after review**: with *Edge points* off and *Bend guides* on, a click adds a bend guide to the active edge (`P.addsGuide`; `addPoint` takes an optional `sample`, the status bar and the undo label say "bend guide"), instead of a point that turns the edge points back on. With both off, a click still adds a point of the edge line and shows the edge points.
- **Added after review (2)**: the edges panel got *Add* (a cycling combo, key `B`; `state.place`, `P.PLACE_KINDS`, `setPlace`) to choose what a click adds: *Edge point* (default) or *Bend guide*. It is linked to the checklist: unticking *Edge points* while the bend guides are shown switches it to *Bend guide*; ticking *Edge points*, or unticking *Bend guides*, switches it back. With both unticked, ticking *Bend guides* switches it to *Bend guide* (and *Edge points* to *Edge point*). Choosing a kind shows its group. `P.addsGuide` now reads `place`. Kept for the next image, like `show`.
- **Added after review (3)**: *Detected outline* is a fifth group, and the detected outline is drawn dashed. On image08 the thin detected outline and the picker's own corner arc (both white) looked like one outline drawn twice. The detected outline is a fixed reference from the pipeline; the fitted sides and arcs follow the points and guides. There, a stray third edge point on the left edge (35 px outside) tilted the left line and moved the BL corner 13 px, so the two drifted apart. *Bend curves* now means the fitted sides and corner arcs only.
- **Not done**: a faint dotted mode (the user chose hidden completely). It and the other later items are in [todo.md](todo.md#11--visibility-groups-in-the-picker-11-visibilitymd).

Tests: `node --test web/tests/` (68, 5 new), `tests/e2e_picker.py` (13 new checks; 193/193 with `--skip-reconnect`).
