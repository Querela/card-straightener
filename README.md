# Card Straightener

Turns photos of trading cards (made for Pokémon) into flat, scan-like images, and makes more out of them: print bleed, line art to colour in, and what a card shows. It comes in two forms that share the same code:

- a **Python command line tool** for folders of pictures and for scripts,
- **web apps** for single cards and for work by hand, [online](https://querela.github.io/card-straightener/), installable on phone and computer (PWA), or served by the command line tool.

It is for people who photograph, print, colour in or catalogue their cards. Everything runs on your own device, with classic image processing (OpenCV) and a few small optional models. An unofficial fan project.

### Documentation

| I want to know | Page |
| --- | --- |
| **Use** | |
| options of `extract`, several cards, given outlines, warnings, models | [docs/cli.md](docs/cli.md) |
| how the web apps run, store and exchange data; backend, offline, sharing | [docs/webapp.md](docs/webapp.md) |
| trying the commands on Google Colab; models on an NVIDIA GPU | [docs/online-demo.md](docs/online-demo.md) |
| line art: outputs, steps, settings | [docs/lineart.md](docs/lineart.md) |
| print bleed: methods, units | [docs/bleed.md](docs/bleed.md) |
| library: what is stored, format of backup and presets | [docs/library.md](docs/library.md) |
| **How it works** | |
| from the photo to the flat card: overview, every step | [docs/extraction-methods.md](docs/extraction-methods.md), [docs/approach.md](docs/approach.md) |
| the outline as points, curves and mesh; what covers a card | [docs/outline.md](docs/outline.md), [docs/occlusion.md](docs/occlusion.md) |
| how card info recognises a card; how line art is made | [docs/card-info.md](docs/card-info.md), [docs/lineart-methods.md](docs/lineart-methods.md) |
| what each step contributes | [docs/ablation.md](docs/ablation.md) |
| **Data and models** | |
| how code, data files, models and `lab/` depend on each other, and what to make again after a change | [docs/modules.md](docs/modules.md) |
| training and updating the models; publishing them | [lab/training](lab/training/README.md), [docs/publishing-models.md](docs/publishing-models.md) |
| **Development** | |
| web build, CI, browser checks, evaluation files, folders | [docs/development.md](docs/development.md) |
| conventions, and the feedback behind them | [docs/code-style-guide.md](docs/code-style-guide.md), [docs/ui-style-guide.md](docs/ui-style-guide.md) |
| running the detection outside Python | [docs/porting.md](docs/porting.md) |
| why something was built this way; open ideas | [docs/plans/](docs/plans/README.md), [todo.md](docs/plans/todo.md) |

## Quick start

Without installing anything: open the [web apps](https://querela.github.io/card-straightener/), or try the commands in a [notebook on Google Colab](https://colab.research.google.com/github/Querela/card-straightener/blob/main/notebooks/colab-demo.ipynb) (a [demo](docs/online-demo.md), needs a Google account).

For the command line you need [uv](https://docs.astral.sh/uv/); the first run installs the rest into `.venv/`.

```bash
# every photo in a folder -> out/cards/
uv run card-straightener extract my-photos -o out/cards

# one photo, 20 px margin, transparent background and rounded corners, with pictures of the steps
uv run card-straightener extract photo.jpg --margin 20 --transparent --debug

# faster, without comparing outlines with the known card designs
uv run card-straightener extract my-photos --no-check

# the web apps on http://127.0.0.1:8765, with the pictures of a folder
uv run card-straightener webapp my-photos
```

The example photos (`examples/`) are not in git. Some options need a [model](docs/cli.md#optional-models), which is downloaded once: the most useful one, for overlapping cards and binder pages, with `uv run card-straightener models finder`.

## Commands and scripts

`uv run card-straightener <command>`, or without `uv run` in the activated `.venv`; each has `--help` with examples.

| Command | Purpose |
| --- | --- |
| `extract` | Find cards in photos and write them flat, with [warnings](docs/cli.md#warnings) and a `manifest.jsonl` ([options](docs/cli.md#extract)) |
| `webapp` | Serve the web apps, with the Python code as their backend ([options](docs/webapp.md#the-backend)) |
| `bleed` | Add a print bleed to flat cards ([methods](docs/bleed.md)) |
| `lineart` | Line art, colour by numbers, tones, composition, as PNG and SVG ([outputs](docs/lineart.md#outputs)) |
| `info` | What a flat card shows: era, type, border, stamps, places of the texts; with `--identity` which card it is ([how](docs/card-info.md)) |
| `art` | Cut the art out of flat cards |
| `title` | Read title, HP, number and illustrator (needs `uv sync --extra ocr` and the model `ocr`) |
| `models` | List or download the optional models |
| `find-images` | Find and download the pictures of listings (eBay and others) |
| `feedback` | Record verdicts on results, and check them again after a change |
| `synth` | Made-up photos with known corners, for tests |

<details>
<summary>Scripts for development: <code>uv run scripts/&lt;name&gt;.py</code></summary>

| Script | Purpose |
| --- | --- |
| `run_tests` | Lint, tests, types, unused code, side by side; on request the browser checks |
| `test_parts`, `measure_tests` | What `run_tests` can run and which files affect it; how much time and memory each part needs |
| `unused` | List unused code |
| `regression` | Confirmed outlines must not move |
| `benchmark` | Error of the corners on made-up and annotated photos, compared with the last run |
| `cards` | Number of cards found per photo |
| `ablation` | What each step contributes and costs |
| `official` | Is the design of official cards recognised after `extract`? (private photos) |
| `info_boxes` | Card info compared with checked places |
| `build_offline` | The detection for the browser (`pyodide/`: our OpenCV build for it) |
| `quantize` | The smaller copy of a line art model for the browser |
| `doc_figures` | The figures in `docs/img/` |

</details>

## Command line and web apps

They work alone or together. Detection, card info and line art are the same Python code in both: on the command line, behind the web apps as their backend, or inside the browser (Pyodide), which downloads it once after you agree. The rest of the web apps is JavaScript. Where both have the same function, such as the bleed, shared test cases keep them in step.

| | Command line | Web apps |
| --- | --- | --- |
| Good for | many pictures, scripts, comparisons, debug pictures | one card, seeing each setting at once, correcting by hand |
| Only here | reading texts (`title`), finding pictures, `--compare`, all commands for the evaluation | marking corners, colour analysis, correcting card info, comparing with the official card, library |
| Needs | Python (uv) | a browser. Offline: install the website, and load the detection once |
| Models | `.models/`, by `models` | the same in the browser, chosen there; with the backend those of `.models/` |

What they exchange:

- Corners marked in the **corner picker** (*Save: JSON*) → [`extract --picks`](docs/cli.md#given-outlines-instead-of-detection---picks). The picker takes them back, and also rows of `annotations.jsonl`.
- Flat cards from `extract` → every web app except the picker, and back into `bleed`, `lineart`, `info`.
- With the backend, *Annotate* in the picker and *Keep as test data* in card info write the reference data for the [evaluation](#evaluation).

## Data, models and workflows

- **The package works without models and without a connection.** What it knows about cards (layouts, borders, eras, icons, stamps) is in small data files of averages and weights, never card pictures. `extract` and the picker also check outlines with it, so nothing has to be downloaded for that.
- **Optional models** add more: a card finder (also gives the check more outlines to compare), depth, reading text, which card it is, the subject for line art. They come from a [release](docs/publishing-models.md) of this project or from their authors.
- **`lab/` makes the data files and trains the own models** from the pictures and metadata of [card-data](https://github.com/Querela/card-data). The package needs neither of them to run.
- **Usual workflows** (a new stamp, a new set, a new era, better extraction) and the order in which things are made again: [docs/modules.md](docs/modules.md#workflows).

## Development

### Setup

uv for Python; for the web apps also Node 22.12 or newer and `npm ci` once.

### Conventions

Two [rules are binding](docs/code-style-guide.md#agreed-rules): long functions document their steps (`Flow:` in the docstring, numbered comments), and unused code is removed or has a note that says why it stays. Beyond that, the [code](docs/code-style-guide.md) and [UI](docs/ui-style-guide.md) style guides are defaults with their reasons.

### Tests and lint

```bash
# while working: only what the changes since the last commit can affect
uv run scripts/run_tests.py --since HEAD
# before finishing: lint (ruff), Python tests, web tests, types, unused code
uv run scripts/run_tests.py
# browser checks that fit the changes since main (Chromium needed once)
uv run --group e2e scripts/run_tests.py --changed --browser
```

After a change to the pipeline also the checks under [Evaluation](#evaluation). Single browser checks, and how to install Chromium: [docs/development.md](docs/development.md#tests).

### Build

Only for the website; the backend serves the sources.

```bash
# live reload on http://localhost:5173
npm run dev
# the detection for the browser, then the website in dist/web/
uv run scripts/build_offline.py && npm run build
```

`main` is published to GitHub Pages by CI ([details](docs/development.md#ci)).

## Evaluation

How good the detection is, is measured against checked data in `data/` ([files](docs/development.md#evaluation-data)). Most of it needs the example photos, which are not in git. Scripts are run with `uv run`.

| Question | Reference | Command |
| --- | --- | --- |
| Did a confirmed result move? | `regression.jsonl` | `scripts/regression.py check` (about 2 min) |
| Are the corners more exact? | `annotations.jsonl`, made-up photos | `scripts/benchmark.py --synthetic out/synthetic --label "…"` |
| Are all cards of a photo found, and no false ones? | tags in `examples/links.jsonl` | `scripts/cards.py --label "…"` (about 1.5 min) |
| Are rated results still as good? | `feedback.jsonl` | `card-straightener feedback check` |
| What does a step contribute? | as the benchmark | `scripts/ablation.py` |
| Is card info right? | `info-boxes.jsonl` | `scripts/info_boxes.py check` |
| How far is one result from a reference? | any outlines | [`extract --compare`](docs/cli.md#comparing-with-reference-outlines---compare) |

After a change to the pipeline: `regression.py check` always, `cards.py` and `benchmark.py` if it can change what is found.

## Project layout

```
src/card_straightener/   the Python package: pipeline, card info, lineart/, cli/ (one module per command)
src/web/                 the web apps, one folder each, and what they share (ui/, lib/, detect/)
tests/                   python/, web/ (Node), e2e/ (browser), fixtures/ (shared by both languages)
scripts/                 tests, evaluation, builds
lab/                     makes data files and models; experiments
notebooks/               the demo for Google Colab
docs/                    documentation; plans/ with the plan and prompt of each larger change
data/                    reference data and history of the evaluation
examples/                photos (not in git) and where they come from (links.jsonl)
.models/, out/, dist/    models, results, builds (not in git)
```

Related project: [card-data](https://github.com/Querela/card-data), the catalogue of cards from several sources with their pictures. Only `lab/` reads it, through the link `data/collection`.
