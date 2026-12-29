# Plan 42: aids for placing points on hidden card sides (mockup first)

Prompt: [42-prompt.md](42-prompt.md). Status: done (2026-12-29, version 0.18.0). Branch `plan/42-placement-aids` from `main` (9a6df27), in the main working directory. The annotation changes that were staged during planning have been committed by the user (9a6df27).

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Mockup built and checked
- [x] 2. Published as a private page (https://claude.ai/artifact/1KB1JHJhoWhQ6G7ixXg2qp). **Stop: the user chooses**
- [x] 3. Decisions recorded, plan for the picker written ([below](#building-it-into-the-picker))
- [x] 4. Model: calculations and state, node tests (approved by the user)
- [x] 5. Panel, drawing and snapping
- [x] 6. Browser checks, help and docs, version 0.18.0, outcome; ask how to merge

**Resume here:** all phases are done; only the merge is open.

## Context

In `image24.webp` the right side of the left card lies under the other card, so there is nothing to click on. The photo has no visible perspective, only rotation, so the hidden side can be worked out from the other three. The picker has no tool for that: it draws lines and measures, but shows no angles, expects nothing and does not snap.

This plan covers an **interactive mockup** of five aids. You try them on the real photo and choose; only then is the picker changed. No code in `src/web/` changes in this plan.

Decided with the user: interactive page, published as a private claude.ai page, branch in the main working directory. All aids are like measuring: valid while editing, never saved with the card.

## What the photo says

- Card 1 (right, saved) has the proportions 688 : 972 = 0.708; a real card has 63 : 88 = 0.716. The nominal size would put the hidden side roughly 5–8 px too far out. So the expected side needs a choice: *Real card* or *Same as saved card 1*.
- The top right corner of the left card is just visible in the gap between the cards. One visible point plus "parallel to the left side" is therefore a second, independent way to the same line, and a check of the first.

## The mockup

The page looks like the picker (dark, edge colours, floating panels) and opens with the left card's top, left and bottom sides placed and the right side empty. Points can be placed, dragged and nudged with the arrow keys; wheel zooms, right drag pans; undo and *Start again*. Each aid has its own switch, so it can be judged alone or combined.

| Aid | What it shows and does | Variants to compare |
| --- | --- | --- |
| **1. Expected side** | Once three sides are done: a dashed line in the colour of the missing side, at the distance given by the card's proportions. *Place 2 points* puts points on it. | Hint only / snap when near. Proportions: real card / saved card. Direction: parallel to the opposite side / at 90° to the neighbours |
| **2. Corner angles** | An arc and the value at each corner, live while dragging, with the difference to 90° | All corners / only those of the edited side |
| **3. Helper lines** | A finished distance measurement can be kept as a helper line; several are possible, each pinned (fixed) or unpinned (movable), and removable. Length or angle can be locked, then only the other changes, around the first point. Edge points snap to lines, their ends and crossings. | Angle relative to the photo / to a chosen side. Also: parallel to a side at a fixed distance |
| **4. Copy a side** | *Copy to the opposite side*: the points move as one group, with the distance shown; `Shift` keeps to the direction at 90° to the side. A click sets them down, `Esc` cancels. | Start on the original / at the expected distance |
| **5. Parallels** | While a side is edited: dashed lines through its points, parallel to the opposite side, with the angle between the two and the gap in px at the far end | Through both points / one through the middle / the wedge between them filled |

Rules for all of them:

- Snapping is off at the start and has one switch. `Ctrl` pauses it while held. What a point snapped to is named beside it (*parallel to left*, *expected side*, *helper line 2*). If several are near, a crossing wins, then the nearest line.
- Dashed lines are hints, solid ones the user's, as in the style guide. A deviation from 90° uses the attention colour, never the error colour, since it is normal in a tilted photo.
- The working name is **Helpers**, as *Aid* (toolbar) and *Guides* (bend and arc guides) are taken.

**Where the controls go**, switchable in the mockup:

- A: a second row in the measuring panel. My recommendation, as helper lines start from a measurement.
- B: *Helpers ▾*, a checklist in the edges panel.
- C: a floating panel of its own.

**Second scene, a tilted card:** the same picture with a computed perspective, where the true hidden side is known. It shows where the aids mislead: parallels and 90° no longer hold there. The page shows the error in px and tries a note on aid 1 such as *Top and bottom diverge by 2.1°: the expected side is only approximate*.

## Steps

0. **Store the plan.** Branch `plan/42-placement-aids` from `main`; `docs/plans/42-placement-aids.md` with *Progress* and *Resume here*, `42-prompt.md`, a row in `docs/plans/README.md` (in progress). (The annotation changes that were staged at that time are in 9a6df27.)
1. **Build** `lab/placement-aids/`: `mockup.html` (page and script) and `build.py`, which writes one self-contained file to `out/placement-mockup/index.html`: the photo cropped around both cards at full resolution, the tilted version, and the shared code. The example photo stays out of git.
2. **Check** it (below), commit, publish it as a private page and give you the link.
3. **Stop: you choose** which aids, which variants and which place for the controls, or drop the idea.
4. **Record** the decisions in the plan. Building them into the picker gets its own detailed phases, which I show you for approval first. If nothing is built, close the plan with the reasons. Then ask how to merge.

My working time for steps 0–2 is roughly 10–20 minutes, a rough guess from about 1,000 lines of page and script plus browser checks.

## Reuse

- [src/web/lib/geometry.js](../../src/web/lib/geometry.js): `fitLine`, `intersect`, `signedDistance`, `clipLine`, `homography`, `applyH`. Inlined by `build.py`, not copied by hand.
- [src/web/lib/measure.js](../../src/web/lib/measure.js): `constrained` (`Shift`) as the model for locked directions.
- [src/web/ui/base.css](../../src/web/ui/base.css) and [src/web/ui/components.css](../../src/web/ui/components.css) for the look; `drawMeasure` in [src/web/ui/measure.js](../../src/web/ui/measure.js) and `drawScene` in [src/web/picker/viewer.js](../../src/web/picker/viewer.js) as the drawing style.
- [lab/library/mockup.py](../../lab/library/mockup.py) as the pattern for a mockup script.

The new calculations (expected side, corner angle, snapping) are pure functions in one block of the mockup's script, so they can move to `src/web/lib/` later.

## Verification

- **Numbers:** hide the right side of card 1, whose four sides are saved, and predict it from the other three. With its own proportions the line should be within about 2 px, with 63 : 88 about 8 px off. For the left card, compare the expected side with the visible top right corner.
- **Tilted scene:** compare the shown error with the known side.
- **Browser** (Playwright, 1280 px wide, also at 125 % scale): switch on each aid and variant, drag a point, snap, pause with `Ctrl`, copy a side, pin and remove a helper line, undo. No console errors; I look at the screenshots.
- **Lint:** `uv run scripts/run_tests.py`, as `build.py` is new Python code. The picker's browser checks are not needed, as its code does not change.

## Findings from the mockup

- **The left card is an exact rectangle in the photo:** line fits give −5.01° (top), 84.99° (left) and −5.02° (bottom), and its proportions are 0.708, like card 1.
- **Expected side of the left card**, distance to the visible piece at the top right corner: 0.3 px with the proportions of saved card 1, 7.9 px with 63 × 88 mm.
- **Check with card 1**, whose right side is known: up to 1.1 px with its own proportions, 7.1 to 8.7 px with 63 × 88 mm.
- **Tilted scene** (computed, 24° and 20°), distance to the true side: 81 px with 63 × 88 mm, 127 px with the saved proportions, 1.2 px with *Saved card 1 as a ruler*. This third variant was added while building: the saved card's corners give the plane that both cards lie on, and lengths, angles and parallels are taken there. It needs a saved card that lies flat beside the hidden one.

Different from the plan: *Move side* was added (all points of one side together), *Keep as helper line* is always beside *Measure*, and the tools for helper lines fold away behind their button, as the panel covered too much of the photo.

## Decisions after the mockup

| Aid | Decision |
| --- | --- |
| Expected side | Build it, with snapping and a button that places two points. No switch for snapping: `Ctrl` overrides it. |
| Proportions | A real card only, 63 × 88 mm. A saved card as the reference would be confusing with several cards, or if not all of them lie flat. |
| Corner angles | Build them, only at the active side. |
| Parallels | Build them, through every point of the side. |
| Copy / move a side | Dropped: the pointer has to leave the panel first, so the line is always offset from it, and a placed copy cannot be picked up again. |
| Helper lines | Postponed: still confusing to operate. |
| Controls | A toggle button in the edges panel that opens a separate panel below it, not a menu. |

## Building it into the picker

### What it looks like

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ ⠿ Add: Edge point ▾ │ Top 2 │ Right 0 │ Bottom 2 │ Left 2 │ Image edges │ Clear │ Helpers │
└──────────────────────────────────────────────────────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────┐
│ ⠿ Expected side │ Corner angles │ Parallels │ Place 2 points   │
└────────────────────────────────────────────────────────────────┘
```

- *Helpers* (key `S`, which is free) opens and closes the panel. Closing it also switches the drawings and the snapping off, as the ruler button does for measuring. The three switches are on at first; they and the panel stay as they are for the next image. Nothing is saved with a card.
- The panel can be moved by its grip. It opens below the edges panel and the measuring panel below it. It is hidden together with the edges panel (points hidden, or while measuring).
- The helpers belong to edge points. With *Add: Bend guide*, *Corner* or *Arc guide* the button and the panel are hidden (the user's wish; first planned: greyed out).
- **Expected side:** the dashed line at the active side as soon as the other three have two points each. If the neighbours diverge by more than 1°, its label says *expected side (tilted card: approximate)*.
- **Place 2 points:** puts two points on that line, at ¼ and ¾. It replaces the edge points of that side, keeps its bend guides, is one undo step, and goes on to the next open side as after a click.
- **Corner angles** at the two ends of the active side, with the difference to 90°. **Parallels** through its points, with the angle and the difference in px. Both already react to the pointer when one point is placed, before the second click.

### Snapping

Within 10 px on the screen, while adding or dragging an edge point, with what it snapped to named beside it. `Ctrl` (`Cmd` on a Mac) switches it off while held. Arrow keys never snap. There is always only one target, so that it never jumps between two lines that are close together:

1. The side has no other point yet: the **expected side**.
2. It has one or more: the **parallel** to the opposite side through them. If the first point is on the expected side, this is the same line.

Each works only if its switch is on. Rule 2 goes beyond the request, which asked for snapping only on the expected side. The reason is image24: its cards are narrower than real ones (0.708 instead of 0.716), so with a real card's proportions the expected side is **7.9 px too far to the right**. The exact way there is to place the first point on the visible piece at the top right corner, zoomed in or with `Ctrl`, and let the second one snap to the parallel.

### Implementation

- **`src/web/picker/helpers.js`** (new, no DOM): `expectedSide(lines, edge)`, `sideAngles(...)`, `sideParallels(...)` and `snapPoint(state, edge, id, p, reach)`, from the mockup without its frames and variants. Uses `lib/geometry.js` and the lines of `derive`.
- **[picker.js](../../src/web/picker/picker.js):** `helpers: {on, expected, angles, parallels}` in the state, kept in `loadImage`; actions `setHelpers` and the undoable `placeExpected`; a status hint for `Ctrl`.
- **[viewer.js](../../src/web/picker/viewer.js):** drawing between the edge lines and the points, also in the magnifier but without texts; snapping of the hover position, the drag target and the click; `Ctrl` followed like `Shift` today. Points outside the photo are refused as before, also after snapping.
- **[ui.js](../../src/web/picker/ui.js), [picker.html](../../src/web/picker.html), [picker.css](../../src/web/picker/picker.css), [app.js](../../src/web/picker/app.js), [keyhints.js](../../src/web/picker/keyhints.js):** button, panel, `stackPanels` for three panels, key `S`.
- **Docs:** the help dialog, the README, the [UI guide](../ui-style-guide.md) (third floating panel, feedback table), version 0.18.0 in `pyproject.toml`, `__init__.py` and `uv.lock`.

### Checks

- **Node tests:** the expected side for each of the four sides, rotated, and null if a side is missing; angles and parallels on known quads; the one snapping target in both cases, its reach, `Ctrl`; *Place 2 points* with undo, bend guides kept; state kept for the next image, nothing in the saved picks.
- **Browser** (`e2e_picker.py`, a new part that also runs with the synthetic photos, and once with `slow_frames.py`): panel and key, snap on click and on drag, `Ctrl`, *Place 2 points* and undo, hidden while measuring, no overlap of the three panels at 1280 px and on a phone.
- `scripts/run_tests.py`, `npm run check`, all of `e2e_picker.py`. The regression check is not needed: the pipeline does not change.

## Outcome

Built as planned. In the real picker on image24, with the points of the left card's top, bottom and left edge from the line fits: one click on the visible piece at the top right (at 600 %, no `Ctrl` needed, as the expected side is far enough away there), and a second, rough click 11 px beside the line. The hidden corners are then at (811.5, 911.8) and (896.3, 1880.2), within 0.2 px of the values calculated for the mockup; at the second click the expected side was the nearer line, and the point still went to the parallel.

Different from the plan:

- *Place 2 points* was built and removed again at the user's wish: with the snapping, clicking twice is hardly more effort.
- *Helpers* and its panel are hidden, not greyed out, for the other kinds of points; they come back as they were.
- **Texts of lines stay in view** (noticed by the user, also for measuring): the text of a line stood at its middle, which can be far outside when zoomed in. It now stands at the part that is seen: `lineText` in `ui/measure.js` with `clipSegment` in `lib/geometry.js`, used by the helpers and by the measured distance in all apps.
- **Buttons of the edges panel** (the user's wish): *Top*, *Right*, *Bottom* and *Left* have their colour on the side they name, like the corner buttons, instead of always on the left. All colours are inset stripes now, so an active button has the accent border on all four sides.
- **Menu of a point** (bug found by the user, older than this plan): it stayed open, and in its old place, when the photo was panned or zoomed or the point dragged. It now closes as soon as the view or a point changes. On a touch screen the tap that opened it could also press one of its buttons (the browser's late click), mostly ✕; clicks that did not start on the menu are ignored now.
- The browser check *saved* started from the saved cards of image24 and failed since both of its cards were annotated (9a6df27). It now starts without them.

Later items: [todo.md](todo.md).
