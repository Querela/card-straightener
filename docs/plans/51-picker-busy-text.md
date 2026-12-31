# Plan 51: the picker says on the picture what it is working on

Prompt: [51-prompt.md](51-prompt.md). Status: **done** (2026-12-31, version 0.26.0), branch `plan/51-picker-busy-text`. What came out differently: [Outcome](#outcome).

**Resume here:** all phases done; only the merge is open.

**Progress**

- [x] Phase 0: plan stored
- [x] Phase 1: the label, shared by all apps
- [x] Phase 2: steps from the pipeline, in the browser
- [x] Phase 3: steps from the backend
- [x] Phase 4: line art names its models with the backend, too (added by the user at the end)
- [x] Phase 5: docs, version, full verification (phase 4 in the plan below)

## Context

Line art, print bleed and card info write *Drawing…*, *Computing…* or *Loading: 37 %* in the top right corner of the picture while they work. The picker shows only the small ring around the connection dot, which is easy to miss. Plan 33 noted the difference and it is still in `todo.md`. The picker gets the same label, **including the step that is running** (added after the user's comment).

**Is the step possible? Yes, without refactoring.** Line art gets its steps from the models: the browser worker reports each model that starts. In the detection most of the time is spent between the models, in the pipeline itself, so the pipeline has to report its steps. Its functions already have numbered steps, so this is one optional callback with a call at a few of them. Line art names its steps only in the browser; with the backend it says *Drawing…*. For the picker both are planned, since the backend is the normal way to work.

Number 51, because 50 is reserved for the setting presets.

## Behaviour

| State | Label |
| --- | --- |
| Downloading into the browser | `Loading: 37 %` |
| Downloaded, starting | `Starting…` |
| Running, step not known (yet) | `Detecting…` |
| Step `depth` (optional model) | `Estimating near and far…` (as in line art) |
| Step `cards`: signals, candidates, card finder, list of cards | `Looking for the card…` |
| Step `outline`: refinement, bend, border, alignment | `Finding the exact edges…` |
| Step `corners`: corner anchor, output, corner check, analysis | `Checking the corners…` |
| Step `text` (optional model) | `Finding printed text…` (as in line art) |
| Step `occlusion` (optional) | `Looking for covered parts…` |
| Idle | hidden |

- **Few steps on purpose.** The recorded runs take about 4 s in total (median), the single functions 0.2 to 0.9 s. Grouped like this, the three steps that always run take roughly 1 to 2 s each and can be read. Choosing another card of the same photo starts at `outline`.
- **Place:** top right, as in the other apps. While the live preview is on (*Aid: Preview*), that corner is taken, so the label is at the **bottom right**. Beside the preview it would cover the edges panel on a phone.
- It lies over the picture and moves nothing. Clicks go through it, so points can be placed as usual.
- The ring, the tooltip and the screen reader text stay as they are; the steps are not read out.
- It also shows without an open picture, when the detection is loaded from the menu.

## Branch and commits

Branch `plan/51-picker-busy-text` from `main`, in the main working directory (no worktree). One commit per phase, each with green tests; the plan's *Progress* list and *Resume here* line are updated in the same commit.

| Commit | Content |
| --- | --- |
| Phase 0 | The plan and its prompt in `docs/plans/`, the README row (*in progress*) |
| Phase 1 | The label with *Loading…*, *Starting…*, *Detecting…*, and its checks in `e2e_picker.py`; useful on its own |
| Phase 2 | Steps from the pipeline, shown for the detection in the browser, with tests |
| Phase 3 | Steps from the backend, with tests |
| Phase 4 | Style guide, todo, version, outcome, after the full verification |

At the end the user decides how to bring it into `main` (merge it themselves, squash, or `--no-ff`). No merge or push before that. `docs/plans/todo-new-and-unsorted.md` is the user's own uncommitted file and stays out of the commits.

## Phase 1: the label

1. **`src/web/picker.html`**: `<p class="viewer__busy" data-role="busy" hidden></p>` in the viewer, after the `mini-preview` section (the CSS rule below needs that order).
2. **`src/web/picker/ui.js`**: `detectBusy()` also returns the short text (`label`), from a table of step names → texts. The toolbar's `update()`, which already calls it, sets text and `hidden`; the element is passed in from `app.js`.
3. **`src/web/picker/picker.js`**: `detect.step: string` in the state (`''` = not known). `detect()` in `app.js` sets it to `''` at the start and at the end.
4. **`src/web/ui/components.css`**: `pointer-events: none` on the shared `.viewer__busy`. This applies to all apps: today the label swallows clicks in its corner.
5. **`src/web/picker/picker.css`**: `.mini-preview--visible ~ .viewer__busy { top: auto; bottom: var(--space-3); }`

## Phase 2: steps from the pipeline, in the browser

1. **`src/card_straightener/pipeline.py`**: an optional last parameter `on_step: Callable[[str], None] | None = None` for `detect`, `extract` and `finish`, called where a step of the table starts. Without it nothing changes; the results never depend on it. No field in `Options`, which holds settings and is copied.
2. **`src/card_straightener/browser.py`**: `run` and `select` take the callback and pass it on.
3. **`src/web/detect/engine.js`, `worker.js`, `client.js`**: `detect` and `select` get `onStep`, posted as `{type: 'step', name}` like `modelRuns` today. The engine itself reports `depth`, `cards` (card finder) and `text`, because it runs these models outside the pipeline. Messages from the worker arrive while Python is still computing.
4. **`src/web/picker/detection.js`**: `onStep` → `setDetect { step }`, ignored when nothing is running.

## Phase 3: steps from the backend

`/api/detect` answers once, at the end, so the page asks for the step meanwhile. Requests already run in threads of their own.

1. **`src/card_straightener/cli/webapp.py`**: `Bridge.result` passes a callback that stores path and step, cleared in a `finally`. New route `GET /api/step?path=` → `{"step": "outline"}`, or `""` if this picture is not being worked on. It must not take the detection's lock.
2. **`src/web/lib/storage.js`**: `step(path)`. **`src/web/picker/app.js`**: while a backend detection runs, ask every 300 ms, the next time only after the last answer; stop at the end. An error (an older backend without this route) ends the asking silently, and the label stays at *Detecting…*. It must not count as a lost connection.

## Phase 4: docs and version

- `docs/ui-style-guide.md`: *Long work* and *Where does a control go?* mention the label (all apps), where it goes if the corner is taken, and that steps shorter than about a second are grouped; one feedback row; date and version.
- `docs/plans/todo.md`: remove the solved item; add a `small` one: line art with the backend could name its steps the same way.
- `docs/plans/51-picker-busy-text.md`: the outcome; its row in `docs/plans/README.md`: done.
- Version 0.25.0 → 0.26.0 (feature): `pyproject.toml`, `src/card_straightener/__init__.py`, `uv.lock`, `lab/training/uv.lock`, then `uv sync`.

## Tests

- **`tests/python/test_webapp_bridge.py`, `test_browser.py`**: the steps arrive in order; `extract` starts at `outline`; `/api/step` answers during a detection and is empty afterwards, also after an error.
- **`tests/e2e/e2e_picker.py`**, in the block with `busy_as(...)`, which sets the state directly: the texts for loading, running and one step; hidden when idle; label and preview do not overlap.
- **`tests/e2e/e2e_detect.py`**: its observers also record the label's texts, for the browser (at least *Loading…* and *Finding the exact edges…* seen) and for the backend (at least one step seen). Wait for conditions, no fixed sleeps.

## Verification

1. While working and before each phase commit: `uv run scripts/run_tests.py --since HEAD`
2. Rebuild the browser bundle, which contains the Python package: `uv run scripts/build_offline.py`
3. In the browser: `uv run --group e2e tests/e2e/e2e_picker.py --synthetic --skip-reconnect`, then `uv run --group e2e scripts/run_tests.py e2e_detect`.
4. Screenshots at 1280 px and phone width, with and without the preview: the label covers neither the edges panel nor the minimap. If it covers the panel at some width, use the bottom right there too.
5. `uv run scripts/regression.py check` (about 2 min), already before the commit of phase 2, because `pipeline.py` changes: the results must be identical.
6. Before the last commit: `uv run scripts/run_tests.py`

## Outcome

Built as planned, with these differences:

- **The label is shared by all apps** (the user's question during phase 1). Before, only its look was shared: each app worked out text and visibility itself. Now `updateBusyLabel` in [ui/components.js](../../src/web/ui/components.js) does it, the rule for its place is in [ui/components.css](../../src/web/ui/components.css), and the gallery has a section *Busy label*.
- **Bottom right also without the preview, in windows up to 1250 px and on phones.** The picker's edges panel reaches into the top right corner there. The rule is the same in all apps, so the label moved in line art, print bleed and card info as well.
- *Finding printed text…* is only reported if the model is there; without it the step takes no time.

The steps shown for a synthetic photo, in order: *Detecting…*, *Looking for the card…*, *Finding the exact edges…*, *Checking the corners…* (in the browser and with the backend), and *Finding printed text…* with the backend, which has the model. The regression check gave the same outlines as before.

**Line art with the backend** was first noted as a later item and then added on the user's request. It now names the running model, as it did in the browser. `models.listen` hears every model that starts, so the steps of the line art did not have to change. `/api/step` answers for both apps, and `followSteps` in [lib/storage.js](../../src/web/lib/storage.js) asks for both. The times in the texts ("about 20 s, once") are those of the browser and are left out with the backend.
