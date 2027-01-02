# Development: details

Setup, the usual commands and the loop after a change are in the [README](../README.md#development). How the modules, data files and models depend on each other: [modules.md](modules.md). Conventions: [code-style-guide.md](code-style-guide.md), [ui-style-guide.md](ui-style-guide.md).

## Web apps

The backend serves `src/web/` as it is, without a build. The build (Vite) is for the website: hashed files, manifest, service worker.

| Command | Does |
| --- | --- |
| `npm ci` | Once: TypeScript, Vite, the PWA plugin (Node 22.12 or newer) |
| `npm run dev` | <http://localhost:5173> with live reload; `/api` goes to a running `card-straightener webapp` |
| `npm run check`, `npm test` | Types (`tsc` over the JSDoc types); node tests in `tests/web/` |
| `uv run scripts/build_offline.py` | `dist/offline/`: Pyodide, our OpenCV wheel, onnxruntime-web, models (`--no-models` without them). The dev server and the backend serve it too, so the detection in the browser then works there. The backend adds the Python package from the current source at each load, so a change in Python needs no new bundle |
| `npm run build`, `npm run preview` | `dist/web/`: the website, with `dist/offline/` in it; serve it |
| `npm run icons` | The app icons from `favicon.svg` |

Version, commit and links in the status bar come from `pyproject.toml` (`[project.urls]`). `CS_REPOSITORY_URL` and `CS_PUBLIC_URL` override them, empty means none. Third-party parts are listed in `src/web/public/third-party.json`, their licenses in `public/licenses/`.

`components.html` is the gallery of the shared controls, with an example of the layout of an app ([online](https://querela.github.io/card-straightener/components.html)). No app links to it.

### The OpenCV wheel for Pyodide

`scripts/pyodide/build_opencv.sh` builds it into `dist/pyodide-build/dist/`, where `build_offline.py` finds it. The first run sets up Emscripten and pyodide-build (`OPENCV_JOBS`, `EMSDK_DIR`). `uv run scripts/pyodide/smoke.py [--models depth,ocr,edges] [--regression]` compares the code in the browser's engine, run in Node, with normal Python. Background: [porting.md](porting.md).

## CI

| Workflow | When | Does |
| --- | --- | --- |
| [ci.yml](../.github/workflows/ci.yml) | pull requests, `main` | pytest, ruff, types, node tests, browser checks of every page with made-up photos; lists unused code as warnings |
| [pages.yml](../.github/workflows/pages.yml) | `main`, if something of the website changed, or by hand | OpenCV wheel (about 15 minutes if its recipe changed, else cached), bundle, tests, build, checks of the installable app, and of the detection and line art in the browser, then publishes `dist/web/` |

Once per repository: *Settings* › *Pages* › *Source*: *GitHub Actions*.

## Tests

`scripts/run_tests.py` runs everything side by side as far as memory allows; what it starts and how it chooses: [code-style-guide.md](code-style-guide.md#tests). The browser checks need Chromium once:

```bash
uv run --group e2e playwright install --only-shell chromium
# by name, or all that fit the changes since main
uv run --group e2e scripts/run_tests.py e2e_library
uv run --group e2e scripts/run_tests.py --changed --browser
# one directly; --synthetic: with photos made on the spot instead of examples/
uv run --group e2e tests/e2e/e2e_picker.py --synthetic --sections bridge measuring
```

| Check in `tests/e2e/` | Covers |
| --- | --- |
| `e2e_picker`, `e2e_bleed`, `e2e_lineart`, `e2e_info`, `e2e_library`, `e2e_home`, `e2e_gallery` | One page each. The section `static` of line art and card info (Python in the browser) needs `build_offline.py` and `npm run build`, and is skipped without them. The picker's section `keys` also runs in Firefox, if that is installed |
| `e2e_pwa` | The installable app: offline, update, sharing. Needs `npm run build` |
| `e2e_detect` | The detection in the browser: same result as Python, models, offline, change to the backend and back. Needs `build_offline.py` and `npm run build` |

`E2E_WEB_ROOT=dist/web` lets the checks of the static mode use the build instead of `src/web/`. The tests of `lab/port-eval` run only on request: `uv run pytest lab/port-eval/tests`.

## Evaluation data

All in `data/`, in git unless noted. Which script uses which file: [README](../README.md#evaluation).

| File | Content |
| --- | --- |
| `annotations.jsonl` | Checked corners of real photos, a record per card (`card`: 1, 2 … in the photo). What was replaced or removed goes to `annotations.history.jsonl` with time and reason; a number is not used again |
| `regression.jsonl` | Outlines that the user confirmed: 60 points each, corners, bend, radius. A check fails if one moves by more than 2 px or 0.15 % of the card's diagonal |
| `feedback.jsonl` | Verdicts (`good`, `ok`, `bad`) with notes, the result at that time and the commit |
| `benchmarks/`, `cards/` | One file per run with its label; each run is compared with the one before |
| `ablations/` | One file per run; each variant is compared with the full pipeline of the same run |
| `info-boxes.jsonl` | Checked places on flat cards, from *Keep as test data* in card info ([card-info.md](card-info.md#test-data)). Replaced ones go to `info-boxes.history.jsonl` |
| `pens/` | Palettes of pens; only the one that the project ships is in git ([lineart.md](lineart.md#pens)) |
| `collection` | Link to the card-data project, not in git |

```bash
# keep a result that you have checked (--depth if it needs the depth model); again: replaces it
uv run scripts/regression.py record --note "why it is good" examples/image05.jpg
# a verdict, with corrected corners (TL TR BR BL); --card N for another card of the photo
uv run card-straightener feedback add examples/image09.jpg bad --corners 238,76 967,91 961,1130 225,1128
# made-up photos with known corners, once
uv run card-straightener synth --links examples/links.jsonl -n 4 -o out/synthetic
```

`regression.py`, `outline_ways.py`, `benchmark.py`, `cards.py` and `ablation.py` use one thread for OpenBLAS (`scripts/few_threads.py`): the same results with a fifth of the processor time. For a complete check, run them once with `--threads default`, as users have it.

The benchmark scores the detected card against the annotated card that it overlaps most, and also every annotated card of a photo by itself. `--occlusion` scores the occlusion mask, `--recall` tells whether the right outline was among the candidates at all.

## Folders of `src/web/`

ES modules with JSDoc types. An app imports only from itself and the shared folders ([rules](code-style-guide.md#structure)).

| Folder | Content |
| --- | --- |
| `ui/` | Look and controls of all apps: `base.css`, `components.css`, `components.js`, `icons.js`, `stage.js` (movable picture), `measure.js`, `presets.js` (window of the presets), `handover.js` (between apps and library) |
| `lib/` | Shared code without a page: geometry, `bend`, `warp`, `bleed`, `measure`, `storage` (calls to the backend), `records` (saved JSON), `presets`, `palettes`, `library`, `tags`, `maker` (what made a picture), `backup`, `zip`, `share`, `update`, `about`, `qr` … |
| `detect/` | Python in the browser: worker, client, engine (Pyodide, onnxruntime-web), offline cache, dialog of the models |
| `home/` | Home screen: a card for each app, what each can do (`features.js`), QR code |
| `picker/`, `bleed/`, `lineart/`, `info/`, `library/` | One page each: `app.js` puts it together, the others are its model, its panels and its icons |
| `gallery/` | `components.html` and the template of a new app |
| `public/` | Served unchanged at the root: icons, licenses, the service worker part for sharing |

The modules of the Python package: [modules.md](modules.md#the-modules-of-the-package-by-task).
