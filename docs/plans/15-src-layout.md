# Plan 15: one `src/` and one `tests/` for Python and web

Prompt: [15-prompt.md](15-prompt.md). Status: **done** (2026-12-22). Branch: `plan/15-src-layout`.

## Progress

- [x] 0. Branch `plan/15-src-layout`, plan stored (this file, the prompt, README row, todo section)
- [x] 1. Web app to `src/web/`, JS tests to `tests/web/`, fixtures to `tests/fixtures/`
- [x] 2. Python tests to `tests/python/`, e2e scripts to `tests/e2e/`
- [x] 3. Root `package.json`; the old-path wrappers in `scripts/` removed
- [x] 4. Docs, outcome, then ask how to merge

**Resume here:** the work runs in the git worktree `../card-straightener-plan15` (branch `plan/15-src-layout`; `dist/`, `out/`, `.models/` are symlinks into the main tree, the example photos copies (as symlinks, the picker bridge resolves them into the main tree, outside the project, and `e2e_picker.py` fails at the annotation dialog), `.gitignore` is a copy), so the main tree's uncommitted `todo.md` edits stay untouched. Baseline before the move: `uv run pytest` 112 passed, `node --test 'web/tests/*.test.js'` 73 passed. Phase 1 done (tests green; `bleed-fixtures.json` changed only in its note string). Phase 2 done: pytest 112, node 73, `e2e_bleed.py` 15/15, `e2e_picker.py` 219/219 (bridge served from `src/web/`); `scripts/run_tests.py` now also runs the web tests and works from any folder; the fixtures' `generated_by` / `note` strings name `tests/python/`. Phase 3 done: root `package.json` (`npm test`, 73 pass, also in the Pages workflow), the 8 wrappers removed (mentions in README, `cli/__init__.py`, the `annotations.jsonl` header now name `card-straightener <command>`). Phase 4 done: docs updated, outcome below. Only the merge is open.

## Context

The Python package lives in `src/card_straightener/` with its tests in `tests/`, the web apps in `web/` with their tests and fixtures in `web/tests/`. The two halves are closely linked: the Python tests write `bend-fixtures.json` and `bleed-fixtures.json`, the JS tests read them, and both test the same algorithms. A build step (likely Vite) and ES modules for the web apps are coming. This plan moves the files so that all source code is under `src/`, all tests under `tests/`, and a root `package.json` is ready for that build. No behaviour changes.

Decisions (planning questions):
- `tests/` split by kind: `python/`, `web/`, `e2e/`, and the shared `fixtures/`.
- `scripts/`: the 8 thin "old path" wrappers of the `card-straightener` CLI go, the 5 dev tools stay (`ablation`, `benchmark`, `doc_figures`, `regression`, `run_tests`).
- `src/web/` is moved flat now; its split into subfolders comes with the ES module / Vite step (target below, kept in [todo.md](todo.md)).
- A minimal root `package.json` now, without dependencies.

## Layout

```
package.json                  new: private, scripts.test only
pyproject.toml
src/card_straightener/        unchanged
src/web/                      ← web/* (flat, without tests/)
tests/
  fixtures/                   ← web/tests/{bend-fixtures,bleed-fixtures,fixtures}.json
                                 (fixtures.json → picker-fixtures.json: cv2 homographies for picker.test.js)
  python/                     ← tests/test_*.py
  web/                        ← web/tests/*.test.js
  e2e/                        ← tests/e2e_*.py
scripts/                      ablation, benchmark, doc_figures, regression, run_tests
lab/port-eval/                unchanged (own package.json, own tests)
```

Target for the later ES module / Vite plan (not done here): `src/web/{index.html, bleed.html, style.css}`, `lib/` (geometry, bend, warp, bleed, storage), `picker/` (app, ui, viewer, layers, picker), `bleed/` (bleed-app), `public/` (favicons). A root `vite.config.mjs` with `root: 'src/web'` and both pages as `rollupOptions.input` builds into `dist/web/`; further outputs (Pages vs. bridge, a library like the lab's) become Vite modes or extra configs; `lab/port-eval` could become an npm workspace.

## Phases

### 1. Web app and JS tests (`git mv` throughout)
- `web/*` without `tests/` → `src/web/`; `web/tests/*.test.js` → `tests/web/`; the three JSON files → `tests/fixtures/` (`fixtures.json` → `picker-fixtures.json`).
- JS tests: `require('../geometry.js')` → `require('../../src/web/geometry.js')` etc., fixtures from `../fixtures/`; header comments (`node --test tests/web/`).
- The Python tests writing fixtures: `BEND_FIXTURE` in `test_outline.py`, `FIXTURE` in `test_bleed.py`, their messages and `generated_by` / `note` strings; regenerate both once (`UPDATE_BEND_FIXTURES=1`, `UPDATE_BLEED_FIXTURES=1`) and check that only the path strings change.
- `cli/picker.py`: `WEB_DIR = ROOT / "src" / "web"`, docstrings.
- Comments citing `web/…` in `bleed.py`, `outline.py`, `warp.py` and the headers of `src/web/{bend,bleed,warp}.js`.
- `.github/workflows/pages.yml`: trigger paths `src/web/**`, `tests/web/**`, `tests/fixtures/**`, `package.json`; tests via the new path; `rsync -a src/web/ _site/`.

### 2. tests/ by kind
- `tests/test_*.py` → `tests/python/`, `tests/e2e_*.py` → `tests/e2e/`; `ROOT = …parents[1]` → `parents[2]`; the e2e pages from `ROOT / "src" / "web"`; the "Run:" lines.
- `pyproject.toml`: `testpaths = ["tests/python", "lab/port-eval/tests"]`, the e2e group comment.
- `scripts/run_tests.py`: `tests/python`, plus `node --test` on `tests/web/` when `node` is on the PATH.

### 3. package.json and scripts/
- Root `package.json`: private, `scripts.test` = `node --test 'tests/web/*.test.js'`; no `"type": "module"` yet (the files are CommonJS / classic scripts), no lockfile (no dependencies).
- Remove `scripts/{extract_card,serve_picker,bleed,feedback,find_images,make_synthetic,download_models,extract_title}.py`; mentions → `card-straightener <command>`.

### 4. Docs
- Paths in the living docs: README (with a short layout section), `docs/approach.md`, `bleed.md`, `outline.md`, `porting.md`, `lab/port-eval/research/*.md`, `lab/port-eval/py/portmap.py`.
- Plans 01–14 stay as written (records); one line in [README.md](README.md) says their paths are the old layout.
- [todo.md](todo.md): the ES module / Vite target layout; the 13 item on `web/` and the Vite build and the type-check items point to it.
- Outcome below, then ask how to merge (squash / `--no-ff` / user merges).

## Verification

- `uv run pytest` (tests/python and the lab tests) green, the fixture checks pass without the UPDATE flags.
- `npm test` green; `uv run scripts/run_tests.py` runs both suites.
- `uv run --group e2e tests/e2e/e2e_picker.py` and `tests/e2e/e2e_bleed.py` green (pages from `src/web/`).
- `card-straightener picker`: the page and the `/api/` bridge load.
- `git grep` for `web/` paths outside plans 01–14 and `.ai/` finds nothing stale.

## Outcome

Built as planned, in four commits after the plan. Differences and notes:
- `scripts/run_tests.py` passes the testpaths (`tests/python`, `lab/port-eval/tests`) explicitly. pytest uses `testpaths` only when it starts in the project, so before this change the script ran only `tests/` and skipped the lab tests. After pytest it runs `node --test` on `tests/web/` when node is on the PATH; pytest arguments such as `-k` filter only the Python side.
- The fixtures' provenance strings (`generated_by`, `note`) now name the new paths; nothing else in them changed.
- The `annotations.jsonl` header comment named `scripts/feedback.py` and now names `card-straightener feedback add`.
- Left as written: plans 01–14 (a line in [README.md](README.md) explains their old paths), and the research records in `lab/port-eval/research/`, which describe the repo as it was when they were written.
- Type checking now has a place: a `check` script in the root `package.json` ([todo.md](todo.md), section 15).
- Worktree pitfall: example photos symlinked into a worktree make the picker bridge resolve them into the main tree, outside the project, so `e2e_picker.py` fails at the annotation dialog. Copies work.
- Checks at the end: pytest 112 passed, `npm test` 73 passed, `e2e_bleed.py` 15/15, `e2e_picker.py` 219/219. `scripts/regression.py check` was not run: no pipeline code changed.
