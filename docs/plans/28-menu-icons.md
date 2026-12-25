# Plan 28: preview icons in the dropdown menus

Prompt: [28-prompt.md](28-prompt.md). Status: **done**. Branch: `plan/28-menu-icons` from `main`, main working directory.

## Progress

- [x] 0. Branch; store the plan (`docs/plans/28-menu-icons.md`, `28-prompt.md`, README row "in progress"), commit
- [x] 1. Mockup as a private page; decision: variant D (see the outcome)
- [x] 2. Icons in the menus, the image list's headings and the help; the detection menu's closing bug
- [x] 3. Undo / redo as a step of its own
- [x] 4. Style guide, version 0.5.0, outcome, todo; then ask how to merge ("I merge myself" first)

**Resume here:** done; the merge is up to the user.

## Context

The `▾` menus of the picker explain each entry in words only. Many entries change what is drawn on the photo, so a small drawing of the result says it faster (*Fade outside* or *Fade card*, *Edge point* or *Bend guide*). The help dialog already has such symbols under "On the image". It is open whether they still work at menu size, so a mockup comes first and nothing in the app changes before the decision.

Decisions (user's answers): the menus *Lines*, *Aid*, the eye, *Add*, *Adopt*, plus *Grid* and *Measure* in the measuring panel. The buttons themselves stay as they are. Not included: *Save*, *Copy*, *Annotate*, undo / redo, the image list and the detection menu, as their entries are actions, files or states with nothing to preview.

## Phase 1: mockup

One self-contained HTML page, built in the scratchpad (not in the repo) and published as a private artifact. It copies the real tokens, menu styles, labels and descriptions, so that it shows the real menus and not an approximation.

- All 7 menus open side by side, in the variants:
  - **Today:** text only, for comparison.
  - **A, compact:** 20 × 14 px, in line with the label.
  - **B, medium (my expectation):** about 30 × 20 px, left of label and description, centred over both lines.
  - **C, large:** about 40 × 28 px, same position, close to the help symbols.
- Hover, selected (`✓` plus tint) and checklist states work, because the check mark and the icon compete for the same space on the left.
- One full view at 1280 px with a menu open over a toolbar and a drawn card, to judge the whole.
- I check it with screenshots at 100 % and 125 % scale before showing it.

Then ask: A, B, C, changes to single icons, or scrap. If scrapped: record it in the plan's outcome and under "Tried and dropped" in the UI style guide, and skip phase 2 and the version bump.

### Icon drafts

Same drawing language as the canvas and `symbol()` in the help: edge colours from `--edge-*`, solid = the user's or the result, dashed = reference, hollow = secondary points. No text inside icons (unreadable at this size, and it would change the entries' text content).

| Menu | Entries |
| --- | --- |
| Lines | *Fitted*: one line past three scattered points. *Neighbours*: lines through each pair of points |
| Aid | A small card on a photo. *Off*: both plain. *Fade outside*: surroundings dark. *Fade card*: card dark. *Preview*: small card inset in the corner. The two combinations: both effects |
| Eye | *Edge points*: filled dots. *Edge lines*: straight crossing lines. *Bend guides*: hollow dots and a square. *Bend curves*: curved edge with a corner arc. *Detected outline*: dashed card. *Saved cards*: thin outlines of other cards |
| Add | *Edge point*: filled dot on a line. *Bend guide*: hollow dot on a curve. *Corner*: diamond where two lines meet. *Arc guide*: square on a rounded corner |
| Adopt | *Corners*: outline with 2 points per edge. *Outline*: dashed outline with guides |
| Grid | *Off*: empty frame. *Auto*, *Auto (fine)*: coarser and denser grid. The fixed steps: increasing spacing, so the px label stays the actual information |
| Measure | *Point*: crosshair. *Distance*: two ends with a line. *Polygon*: closed shape with a light fill; all in the measuring yellow |

The mockup also has to show whether the *Grid* steps and the two combined aids can be told apart. If not, they are simplified or left out.

## Phase 2: implementation

- **New `src/web/picker/icons.js`:** `menuIcon(menu, value)` returns the SVG string, or `''` for an unknown entry. Icons are `aria-hidden`, since the label already names the entry. The option lists in `picker.js` (`PLACE_KINDS`, `SHOW_GROUPS`) stay free of HTML, as that file is the model.
- **`src/web/picker/ui.js`:**
  - `createPopupMenu` → `setItems`: items get an optional `icon`. With one, the entry shows the icon beside a text column of label and description; without one the markup stays as today, so other menus do not change.
  - `createComboButton` and `createCheckButton`: optional `icon: (value) => string`, passed on to the items. Set for the 7 menus in `createToolbar`, `createEdgePanel` and `createMeasurePanel`.
- **`src/web/style.css`:** modifier `combo-button__option--icon` and element `combo-button__option-icon`, next to the existing option styles. The check mark keeps its column left of the icon. The 320 px maximum width is raised for these menus only if descriptions would wrap to more lines than now.
- The help's `symbol()` stays as it is: it has a different format, and some of its symbols contain text.

## Phase 3: checks and docs

- `tests/e2e/e2e_picker.py`: every entry of the 7 menus has an icon, *Save* has none, and an entry of a checklist still has its icon after it is switched (its items are rebuilt).
- [docs/ui-style-guide.md](../ui-style-guide.md): the *Icons* rule now allows previews in menus beside the text (never instead of it); a feedback row; the date.
- Version 0.4.2 → 0.5.0 (feature): `pyproject.toml`, `src/card_straightener/__init__.py`, `uv.lock`.
- Plan outcome with the chosen variant, README row "Done", leftovers to `docs/plans/todo.md`.

## Verification

```bash
uv run scripts/run_tests.py
npm run check
uv run --group e2e tests/e2e/e2e_picker.py --synthetic --skip-reconnect
```

Also open each of the 7 menus in the running picker and look at screenshots at 1280 px, at phone width and at 125 % scale: icons sharp, no menu cut off (*Grid* has 8 entries), check mark and icon not overlapping, keyboard navigation and `Esc` unchanged. The pipeline is not touched, so `scripts/regression.py` is not needed.

## Outcome

- **Mockup** (private page: https://claude.ai/artifact/AkvSGpFYvo8GvrRsbBvL9r): six versions with the real styles and texts. The user chose **D**: 21 × 14 px, the icon inside the name line, the description aligned with the icon's left edge. Menu size and line breaks stay as before. D2, with bolder and simpler drawings, lost details the user likes.
- **More menus than planned** (user's decision): also *Save*, *Copy*, *Annotate*, undo / redo and the detection menu; generic but familiar symbols help there too. *Grid* has none, as its steps look alike. The image list has icons in its headings only; thumbnails are in [todo.md](todo.md) (28).
- **Help:** the menu icons stand next to the entries' names in the text (`entry()` in `helpHTML`). The larger symbols under "On the image" are unchanged.
- **Built differently:** the menu is identified by its `data-combo`, so the components need no icon option. The icon goes into the existing label, so there is no second markup for entries, only the block `menu-icon`.
- **Undo / redo:** a history entry now also records what the step did (`Step` in `picker.js`: act, thing, edge), and `stepIcon` composes the icon from that: the thing in its edge's colour on the left, plus, minus or a target on the right. A drag or a nudge names the action it stands for (`of` in `checkpoint` and `relabel`).
- **Bug fixed on the way:** the detection menu stayed open when the menu of *Adopt* or *Annotate* was opened, because it treated its whole button group as its own button.
- **Checks:** `tests/web/icons.test.js` (every entry and every step has an icon, all different within a menu) and new checks in `e2e_picker.py`.
- **Added while finishing** (user's suggestion): the detection's busy indicator is now a ring around the connection dot instead of a spinner between the chip and *Hint*. The buttons after it no longer move when a detection starts or ends. The download's percentage moved from the chip's label into the ring and the tooltip, as the changing text moved the buttons as well.
- **Also added** (user's wish, from a second mockup: https://claude.ai/artifact/TwrtNT8oa3sip1yeZ34vm6): the help draws the buttons it names as small pictures of them, without changing the line height. Keys are key caps now, everywhere, so that they differ from the buttons.
