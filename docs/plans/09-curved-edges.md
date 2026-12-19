# Plan 09: curved edges in the picker (bend fit, display, de-bent output)

Prompt: [09-prompt.md](09-prompt.md). Status: **done** (2026-12-19).

## Progress

- [x] 0. Plan stored (this file, the prompt, README row, todo pointer)
- [x] 1. Python: `fit_bend` / `arc_radius` split out of `rebuild`, cubic cap, `Bend.to_json` / `from_json`, parity fixture writer
- [x] 2. `web/bend.js` + `web/tests/bend.test.js` against the fixture
- [x] 3. Model: `deriveBend`, `demotePoint`
- [x] 4. Output: `rectify` with the bend, *Straighten bends*, radius from arc guides, mini preview, export and bridge save
- [x] 5. Display: fitted curves, info panel, menu item, help, e2e checks
- [x] 6. Docs and outcome notes

All phases are done; the outcome is at the end.

## Context

The picker's output is homography-only (`W.rectify` in `web/warp.js`), so a bulging or curled card stays bent in the browser output, while the Python pipeline removes it with `warp.Bend` (a cubic profile per side, blended as a Coons patch in `warp.output_maps`). Plan 04 added outline guides (bend guides = `sample: true` edge points, arc guides = `state.arcs`), saved but "hints only". The two todo items under *02* (*Curved edges* and *Output warp with a bend in the browser*) close that gap. The straight edge lines keep defining the quad and the corners ("straight end segments for the corners"). The bend guides add each side's profile relative to that quad, and the output warps with it.

Answers from planning:
- **Bend source**: adopted guides, and the user's own. An edge point's menu gets *Use as bend guide*, the reverse of promote, so it also works offline without the bridge.
- **Output**: de-bent automatically when there is a bend. A *Straighten bends* checkbox (on by default) turns it off. The mini preview follows it.
- **Extras, all four**: fitted curve display, bend in the JSON export, arc radius → output corner radius, and a Python parity fixture.

## Work order: resumable across sessions

The work may not finish this week because of usage limits, so the plan is stored first and the work is split into phases. Each phase leaves the tests green and is committed on its own.

0. **Store the plan before any code**:
   - write `docs/plans/09-curved-edges.md` (this plan) with a **Progress** checklist at the top, one box per phase below. It also gets a *Resume here* line naming the next step and any loose ends;
   - write `docs/plans/09-prompt.md`;
   - add row 09 to `docs/plans/README.md` with "in progress";
   - in `docs/plans/todo.md`, mark the two *02* items "in progress: [09-curved-edges.md](09-curved-edges.md)";
   - commit ("Plan 09: curved edges in the picker").
1. Python refactor plus `Bend` JSON (section 1), and the parity fixture writer (section 6, Python half). Commit.
2. `web/bend.js` plus `web/tests/bend.test.js` against the fixture (section 2). Commit. This is the pure core: from here on the rest is wiring.
3. Model: `deriveBend` and `demotePoint`, with node tests (section 3). Commit.
4. Output: `rectify` with the bend, the *Straighten bends* toggle, the radius from arc guides, the mini preview and the export, with the bridge save (section 4). Commit.
5. Display: the fitted curves, the info panel, the menu item and the help (section 5), plus the e2e checks. Commit.
6. Docs and closing (section 7): the outcome notes and the measured numbers in `09-curved-edges.md`, the README row set to done, and the todo items removed. Commit.

After each phase, tick its box in the Progress checklist and update *Resume here* in the same commit. A later session then starts from `docs/plans/09-curved-edges.md` alone. If a session ends mid-phase, its uncommitted state is described in *Resume here* (committed as WIP only if the tests pass).

## 1. Python: factor out what JS ports (`src/card_straightener/outline.py`, `warp.py`)

- Split `rebuild` into reusable parts, with no behaviour change (the 15 outline tests stay green):
  - `fit_bend(quad, size, bend_points: dict[side, (N, 2) photo pts]) -> Bend`: the profile fit plus the two along-side refinement rounds now inside `rebuild`;
  - `arc_radius(quad, size, bend, corner_points: dict[corner, (x, y)]) -> float | None`: the fixed-point un-bend, then d / (1 − 1/√2), averaged.
  - `rebuild` calls both.
- `fit_profile`: cap the degree at 3 (`np.polyfit(t, p, min(len(t) - 1, 3))`). Manual guides can make 5 or more points per side, and `Bend` is documented as at most cubic.
- `warp.Bend`: add `to_json(size)` and `from_json(d, size)`. Format: `{"size": [w, h], "profiles": [[c3, c2, c1, c0] × 4]}`. Coefficients are highest power first (np.polyval), in rectified px of `size`, sides clockwise (top TL→TR, right, bottom, left). `from_json` rescales to another card size: top and bottom by h'/h, left and right by w'/w, because a profile moves its side along the normal. This is what "export a bend to `warp.Bend`" means.

## 2. JS port: new `web/bend.js` (pure, node-loadable like `geometry.js`)

- `polyval`, and `fitProfile(t, p)`: a port of `fit_profile`. For 1 point a bulge, for 2 points a bulge plus a lean (a 2×2 normal-equation solve), for 3 or more a least-squares polyfit of degree min(k − 1, 3), using `G.solve` on the Vandermonde normal equations.
- `bendOffset(bend, u, v)`: the Coons blend of `warp.bend_offset`, with u and v clipped to [0, 1].
- `fitBend(quad, size, guides)`: a port of `fit_bend`. Guides are mapped to card space with `G.homography(quad, rect)`, then `sideCoords` (t, outward offset), `fitProfile`, and the two refinement rounds. Sides without guides get `[0]`.
- `arcRadius(quad, size, bend, arcs)`: a port of `arc_radius`.
- `toPhoto(quad, size, bend, pts)` and `outline(quad, size, bend, radius)`: the bent, rounded outline as a polygon (port of `OutlineModel.to_photo` / `polygon`). It returns one piece per side, plus the arcs, so the viewer can colour each side.
- `scaleBend(bend, from, to)`: the JS twin of `from_json`'s rescaling.
- `index.html` loads it before `picker.js`; the node tests `require` it, as with `geometry.js`.

The fit uses a reference card size of `cardSize(W.nativeWidth(quad))`, so profile values are about photo px. The output rescales the bend to its own width with `scaleBend`.

## 3. Model (`web/picker.js`)

- **`deriveBend(s)`**, memoised on `points`, `pinned` and `arcs` (separately from `derive`, whose memo stays as it is). It returns `{size, bend, active, maxAbs[4] (photo px), radius (card px | null), radiusRatio, outline}`, or null without a convex quad. A side's profile counts only if at least 1 bend guide exists. Sanity check: a side whose fit moves the edge by more than 15 % of the side length is dropped, with a `rejected` flag for the info panel, so that one stray guide cannot fold the output.
- **New action `demotePoint`**: an edge point becomes a bend guide (`sample: true`). It is undoable, with the label "use as bend guide" in `describe`. The edge keeps its line only while it has 2 main points. The menu item stays available below that; the line then simply disappears, as with delete.
- `CS.picker` exports `deriveBend`.

## 4. Output (`web/warp.js`, `web/ui.js`, `web/index.html`, `web/app.js`)

- **`W.rectify(src, quad, opts)`** gets `opts.bend` (`{size, profiles}`) in its own size. Inside the pixel loop: u = (x − m) / w and v = (y − m) / h, then `(x, y) += bendOffset`, then H. This is the same order as `output_maps`. The rounded alpha stays in output space, which is correct, since the output card is de-bent.
- **Output panel**:
  - a *Straighten bends* checkbox (`name="debend"`, checked). It is shown only when `deriveBend(s).active`, with the hint "bend up to n px: top, left".
  - `options()` adds `bend` (rescaled to the output width) when the box is checked.
- **Corner radius from arc guides**: when arc guides exist, the radius field's default (`defaultValue` and ↺) becomes the arc-guide radius as a % of the standard (`radiusRatio / CORNER_RADIUS_RATIO`, rounded to 1 %). The hint says "= n px · m mm, from arc guides". A value the user typed is kept.
- **Mini preview**: `createMiniPreview` gets a `getBend()` callback, wired in `app.js` to the output panel's checkbox and `deriveBend`.
- **Export**: `cornerRecord` adds `bend: Bend.to_json` form (`{size, profiles}`, rounded to 4 significant digits) and `radius_ratio` when active. The bridge save (`scripts/serve_picker.py` `save` / `save_guides`) passes `bend` through into `data/annotations.jsonl`, and the Python reader ignores the field where it is not used.

## 5. Display (`web/viewer.js`, `web/ui.js`)

- **Fitted line mode**: for each side with an active bend, the fitted curve between its corner arcs (from `deriveBend(s).outline`) is drawn in the edge colour, thin and solid, over the straight extended line, which stays because it gives the corners. The arcs are drawn in a neutral colour when arc guides exist. The bridge's 1b line (grey) stays as it is.
- **Info panel**:
  - the per-edge "bend ±x px" now comes from the fitted profile (largest displacement, in photo px);
  - a *rejected* note appears when the sanity check dropped a side;
  - "arc r ≈ n px" is unchanged.
- **Point menu**: *Use as bend guide* for main points, next to the existing ● (use as point) for guides.
- **Help legend**: the bent-edge curve, *Use as bend guide*, *Straighten bends*. The status bar is unchanged.

## 6. Parity fixture (`tests/test_outline.py` → `web/tests/bend-fixtures.json`)

- This follows the `tests/test_bleed.py` pattern: `UPDATE_BEND_FIXTURES=1` rewrites the file, and otherwise the test asserts that it is not stale.
- Cases:
  - a bulge on one side;
  - a curl plus a leaning bulge on two sides;
  - manual-style guides, 5 on one side (the cubic cap);
  - all sides straight.
- Each case has a quad, a size, guides (from `key_points` plus a few hand-made ones), and the expected values: profiles from `fit_bend`, the radius from `arc_radius`, and `output_maps` (mx, my) at about 20 pixels, margin included, with and without the bend.
- `web/tests/bend.test.js`: profiles within 1e-6 px, radius within 1e-6, maps within 1e-4 px, and the `scaleBend` round-trip.
- Python test: `Bend.from_json(to_json(...))` rescales correctly (`output_maps` at width 750 vs 1500 agree after scaling).

## 7. Docs (the plan files themselves are written in phase 0)

- `docs/outline.md` § *What the picker uses*: guides now drive the output. It covers the fit, the toggle, the radius and the export format, and replaces "hints only".
- `docs/plans/02-picker.md`: an implementation note pointing to 09.
- `docs/plans/README.md`: row 09.
- `docs/plans/todo.md`: remove the two items, with a pointer to 09 under *02*. Keep *Curve editing in the picker* and the mesh warp. Plan 09's out-of-scope list goes in as a new *09* section:
  - arc guides added or moved by hand;
  - Python CLI input of a picker record with a bend.
- `README.md`, where it describes picker output.

## Critical files

- New: `web/bend.js`, `web/tests/bend.test.js`, `web/tests/bend-fixtures.json`, `docs/plans/09-curved-edges.md`, `docs/plans/09-prompt.md`.
- Changed:
  - Python: `src/card_straightener/outline.py`, `src/card_straightener/warp.py`, `scripts/serve_picker.py`;
  - web: `web/{picker,warp,ui,viewer,app}.js`, `web/index.html`;
  - tests: `tests/test_outline.py`, `tests/test_picker_bridge.py`, `web/tests/picker.test.js`, `tests/e2e_picker.py`;
  - docs as in section 7.

## Verification

- `node --test web/tests/`:
  - bend parity;
  - `demotePoint` with undo;
  - `deriveBend` memo and sanity rejection;
  - `rectify` with a zero bend equals the one without;
  - `cornerRecord` contains `bend` only when active.
- `uv run scripts/run_tests.py` with `NO_PROXY=127.0.0.1,localhost`: the outline tests are unchanged, the fixture is not stale, and the bridge save keeps `bend`.
- `tests/e2e_picker.py`:
  - on a bent example (image05 or image10, through the bridge), Adopt corners + outline shows the curve;
  - the output differs with *Straighten bends* on vs off;
  - the export has `bend`;
  - demote → undo restores the point.
- **Manual end-to-end check**: for image05 and image10, the picker's de-bent PNG (Adopt corners + outline, original width) against `uv run scripts/extract_card.py` output of the same image. Edge positions should agree within about 1 px; compare with the measuring tool or a quick diff script in the scratchpad. Record the numbers in the plan's outcome notes.

## Outcome: deviations from the plan (2026-12-19)

- **As planned**: `outline.fit_bend` / `arc_radius` (split out of `rebuild`, same results), `fit_profile` capped at a cubic, `Bend.to_json` / `from_json`, `web/bend.js`, `P.deriveBend` / `demotePoint`, `rectify` with the bend, *Straighten bends*, the radius from the arc guides, the mini preview, the export and the bridge save, the curves in the viewer, the menu item, the info panel and the help.
- **`deriveBend`** also returns `peak` (the signed largest bend per side, for the info panel's `+` / `−`). `bend.js` got `nativeSize` and `sideScale`, so `picker.js` does not depend on `warp.js` (which loads after it).
- **Export**: coefficients are rounded to 6 significant digits, not 4 (cubic coefficients cancel, so 4 digits could move an edge by a few hundredths of a px). `bend` and `radius_ratio` are exported whenever an edge is bent or arc guides exist, also with *Straighten bends* off: they describe the card, and the box only chooses the output. The bridge checks the form (`serve_picker.save_bend`) and drops malformed values instead of refusing the save.
- **Corner radius** field: now up to 200 %, since measured corners can be rounder than the standard. On image07 the arc guides give 4.70 %, so the field stays at 100 %.
- **Tests**: `warp.js` now has node tests too (`rectify` and `bendRecord`, with a small `ImageData` stand-in) in `web/tests/bend.test.js`, next to the parity tests on `web/tests/bend-fixtures.json` (5 cases with 1–5 guides per side; profiles within 1e-6 px, maps within 1e-3 px). The point menu now has 7 items, and the e2e check counts them.
- **Measured** (the manual check, done as a script instead of comparing PNGs): on image05 (pipeline bend up to 22 photo px) and image10 (up to 23 px), the output map from the JS fit of the bridge's guides lies within 0.34 / 0.39 px max (0.10 / 0.11 px mean) of the pipeline's `output_maps` with its own bend. Without the bend the two differ by up to 21 / 23 px. The radius ratio agrees within 0.0002.

Tests: pytest (102, all pass, including `tests/test_outline.py` with the fixture and `tests/test_picker_bridge.py` with `save_bend`), `node --test web/tests/` (63), `tests/e2e_picker.py` (181 checks).
