# Modules: how `src/`, `lab/` and the data belong together

This page shows which part of the project needs which other one: what the package computes with, where its data files and models come from, and what has to be made again after a change. It does not explain the methods; these pages do:

| Page | Covers |
| --- | --- |
| [extraction-methods.md](extraction-methods.md) | from the photo to the flat card |
| [card-info.md](card-info.md) | what a flat card shows |
| [lineart-methods.md](lineart-methods.md) | line art and its analysis |
| [bleed.md](bleed.md), [library.md](library.md) | print bleed, library |

## The whole picture

Solid arrows are data, dashed ones are knowledge that a person carries over (a limit, a choice of model).

```mermaid
flowchart LR
  subgraph outside["Outside this repository"]
    collection[("card-data: pictures and metadata")]
    hub[("Models of others: Hugging Face")]
    photos[("Own photos: examples, Miror")]
  end
  subgraph lab["lab: makes and measures"]
    shapes["layouts, borders, icons, stamps"]
    training[training]
    trials["lineart-eval, port-eval, mirage-eval, tag-words"]
  end
  subgraph package["src: the package"]
    npz["Data files *.npz"]
    registry["models.py"]
    code[Python modules]
  end
  release[("Release models-N on GitHub")]
  cache[(".models/")]
  web["src/web: the pages"]
  scripts["scripts: benchmark, regression …"]

  collection --> shapes --> npz --> code
  collection --> training
  hub --> training --> release
  photos --> training
  hub --> cache
  release --> cache
  registry --> cache --> code
  trials -.-> registry
  trials -.-> code
  code --> web
  photos --> scripts
  code --> scripts
```

Three rules keep it simple:

- **The package never imports from `lab/`** and runs without the card collection and without a connection (only loading the optional models needs one). What the lab finds out reaches it as a small data file, as a model, or as a number in the code.
- **The lab imports the package.** A template has to be made with the same function that later compares it, so the edge maps exist only once, in `src/`. That is why a change there can outdate a data file ([below](#what-to-make-again-after-a-change)).
- **Data files hold averages, weights and masks, never card pictures.** Everything that shows cards stays in `out/`, which is not in git.

## The modules of the package by task

Modules further up use those further down. All paths are in [src/card_straightener/](../src/card_straightener/).

| Task | Modules |
| --- | --- |
| Commands | `cli/`: one module per subcommand; `cli/webapp.py` is also the backend of the pages |
| Calls for the pages | `hints` (the same answer from backend and browser), `layers` (debug layers), `browser` and `lineart/browser` (only in the browser), `bundle` (the package as zip for it) |
| **Photo → flat card** | `pipeline` runs: `signals` → `candidates` → `cards` → `refine` → `corners` → `warp` → `analysis`, `occlusion`. Helpers: `geometry`, `outline`, `steps` (records), `prints` (known designs, for `--official` and `--check`), `check` and `cutoff` (compare outlines, complete cut-off cards), `picks` (outlines from a file) |
| **Flat card → what it shows** | `info` runs: `art`, `borders`, `fields`, `icons`, `bars`, `rarity`, `stamps`. `identity` tells which card it is. `skeleton` draws the result as areas |
| **Flat card → drawing** | `lineart/steps` runs: `text`, `subject`, `click`, `upscale` → `flatten`, `lines` → `planes`, `numbers`, `shading`, `composition` → `render`, `vector`; with `options`, `pens` and `color_names`. The art window comes from `art`, the stamps from `stamps`, and where icons or the card layout are needed, `info` runs too |
| Missing strip of a card → made-up pixels | `pipeline.fill_missing`. The picker has the same rule in JavaScript ([fill.js](../src/web/lib/fill.js)); a shared fixture (`test_fill.py`) keeps both in step |
| Flat card → print with bleed | `bleed`. The page has the same calculation in JavaScript ([bleed.js](../src/web/lib/bleed.js)); shared test cases keep both in step |
| Models | `models` (list, download, run), one module per model: `finder`, `depth`, `edge_model`, `layout` (text detector), `ocr` |
| Records and test data | `feedback`, `boxes`, `synth` (made-up photos), `sources` (pictures from listings) |
| For all | `imageio`, `debug`, `about` |

Three links between the tasks are easy to miss:

- `extract` uses the **data of card info** for its check (on by default) and for `--official`: `prints` compares the card with the average designs in `eras.npz` and `layouts.npz`. New data there can thus change outlines as well: run `scripts/regression.py check`. The check also draws what `info` recognises, and asks `identity` whether it is a known card.
- `icons` and `bars` take their edge map from `stamps`; `fields` and `prints` take theirs from `art`.
- Line art uses `art`, `stamps` and `info` itself, so an art window or icon that is wrong in card info is also wrong in the drawing.

## Data files in the package

| File | Read by | Made by | From |
| --- | --- | --- | --- |
| `borders.npz` | `borders` | [lab/borders/build.py](../lab/borders/README.md) | small pictures |
| `layouts.npz` | `art`, `prints` (check of `extract`) | [lab/layouts](../lab/layouts/README.md): `cluster.py` → `zones.py text` → `zones.py` → `build.py` | small pictures, text detector (model `ocr`) |
| `eras.npz` | `fields`, `prints` (check of `extract`) | [lab/layouts/eras.py](../lab/layouts/README.md) (`--averages` also for the average designs) | small pictures with metadata |
| `icons.npz` | `icons` | [lab/icons](../lab/icons/README.md): `build.py`, then `marks.py` adds badges, 1st edition and Delta Species | small pictures with metadata |
| `bars.npz` | `bars` | [lab/icons/bars.py](../lab/icons/README.md) | small pictures with metadata, outlines in `bars.DESIGNS` |
| `stamps.npz` | `stamps` | [lab/stamps](../lab/stamps/README.md): `saved.py` → `stamps.py` | small pictures, set logos, pictures saved by hand |
| `quaddet-recipe.json.gz` | `models` | [lab/training/export_finder.py](../lab/training/README.md) | the detector of CardCorpus; holds no weights |

Small pictures are the scans of 245 px width in the collection, read through [lab/collection/common.py](../lab/collection/README.md).

Some knowledge is in the code instead, as tables that were measured by hand or with a lab script: the places of the texts (`fields.PLACES`), the outlines of the bars (`bars.DESIGNS`), the places and limits of the rarity symbols (`rarity`, measured with `lab/icons/rarity.py`), and the limits of the icons (`icons.KINDS`).

### How they depend on each other

```mermaid
flowchart LR
  pictures[("Small pictures, metadata")]
  saved[("Pictures saved by hand")]
  borders[borders.npz]
  layouts[layouts.npz]
  eras[eras.npz]
  icons[icons.npz]
  bars[bars.npz]
  stamps[stamps.npz]
  official["extract --official, --check"]
  frames["Empty frames, cut-outs, catalogue in out/"]

  pictures --> borders
  pictures --> layouts
  pictures --> eras
  pictures --> icons
  pictures --> bars
  pictures --> stamps
  borders -- "crops the scan" --> eras
  borders -- "crops the scan" --> icons
  borders -- "crops the scan" --> bars
  layouts --> official
  eras --> official
  saved --> official --> stamps
  layouts --> frames
  icons --> frames
```

*Crops the scan:* `loosened` in `common.py` looks for the printed border to tell scans that were cut too tightly. For the icons this concerns only `marks.py`.

## Models

All are optional and listed in [models.py](../src/card_straightener/models.py) with address, licence and checksum. `card-straightener models` loads them into `.models/`; for the browser, [build_offline.py](../scripts/build_offline.py) packs them.

| Name | Used in | For | Origin |
| --- | --- | --- | --- |
| `finder` | extract | finds cards (`finder`), outlines for the check | CardCorpus; the ONNX file is put together on your computer with the recipe |
| `depth` | extract, line art | depth map (`depth`) | others, unchanged |
| `edges` | extract, line art | edges of what covers the card (`occlusion`), lines (`lineart/lines`) | others, unchanged |
| `ocr` | extract, line art, `title` | where text is (`layout`), reading it (`ocr`) | others, unchanged |
| `identity` | info, extract | which art; list of known cards (`identity`); for extract only a hint, known or perhaps custom | **own:** trained in [lab/training](../lab/training/README.md) |
| `print` | info | number and language (`identity`) | CardCorpus; the number reader converted in `lab/training` |
| `subject`, `figure`, `click` | line art | what the subject is (`lineart/subject`, `lineart/click`) | others; `figure` gets a smaller copy for the browser from `scripts/quantize.py` |
| `drawing`, `upscale` | line art | lines, enlarging (`lineart/lines`, `lineart/upscale`) | others, unchanged |

### The own model and the list of cards

```mermaid
flowchart LR
  collection[("card-data: catalogue, pictures, art groups")] --> gallery[gallery.py]
  malie[("Pictures of malie.io in card-data")] --> missing[missing.py] --> gallery
  gallery --> train[art_train.py]
  fake["art_photo.py: made-up photos"] --> train
  train --> vectors[update.py vectors]
  gallery --> vectors
  vectors --> link["link.py: reprints"] --> gallery
  train --> export[export_identity.py] --> art["art-8bit.onnx"]
  reader[("Number reader of CardCorpus")] --> export --> number["number.onnx"]
  vectors --> known[export_known.py] --> list["known-cards.npz"]
  art --> release[update.py release]
  number --> release
  list --> release
  miror[("Miror photos")] --> test["identity_tune.py, together.py …"]
  art --> test
  list --> test
```

New sets need no training, only new vectors and a new list (`update.py vectors`, `link.py`, `export_known.py`): [steps](../lab/training/README.md#new-sets-and-languages-keeping-it-up-to-date). Publishing: [publishing-models.md](publishing-models.md).

## Folders in `lab/`

| Folder | Role | Result |
| --- | --- | --- |
| [collection](../lab/collection/README.md) | access to the card collection, lists of pictures worth loading | used by all others that need cards |
| [borders](../lab/borders/README.md), [layouts](../lab/layouts/README.md), [icons](../lab/icons/README.md), [stamps](../lab/stamps/README.md) | **make data files** of the package, and test them | the `.npz` files above; frames, cut-outs and a catalogue in `out/` |
| [training](../lab/training/README.md) | **makes models**, with an environment of its own (torch) | `identity`, `print`, the recipe of `finder`; limits for `cards` and `identity`. Tried and not built in: a network for the subject |
| [miror](../lab/miror/README.md) | truth for the private photos | `truth.jsonl` for `scripts/official.py` and the training |
| [lineart-eval](../lab/lineart-eval/README.md) | comparison of methods and models for line art | the choice; the first draft of the steps moved to `lineart/` |
| port-eval | how detection can run in the browser ([porting.md](porting.md)) | the choice of Pyodide; now `browser.py` and `scripts/pyodide/` |
| [mirage-eval](../lab/mirage-eval/README.md) | evaluation of one model | not used |
| [tag-words](../lab/tag-words/README.md) | trial of one small language model for the tags of the library | not used |
| [webgpu-eval](../lab/webgpu-eval/README.md) | trial page: the models in the browser on the GPU | parked ([porting.md](porting.md#gpu-in-the-browser-webgpu)) |
| library, placement-aids | mockups of pages | built since, in `src/web/` |

Within the lab, `icons` also uses `layouts` (names of the eras, frames), and nearly all use `collection/common.py`.

## Workflows

| I want to … | Way |
| --- | --- |
| straighten a photo | `extract`, or the picker with `hints` and `layers` → `pipeline`, with the designs in `layouts.npz` and `eras.npz` → models `finder`, `identity`, `depth`, `edges`, `ocr` |
| know what a card shows | `info` → the six `.npz` files → with the models `identity` and `print` also which card it is |
| make line art | `lineart` → `art`, `stamps`, `info` → models `edges`, `ocr`, `subject` … |
| recognise a new stamp | picture into card-data → `lab/stamps`: `saved.py`, entry in `stamps.py` and run it → `stamps.npz`, then `check.py` |
| recognise a new set | card-data loads it → `lab/training`: `gallery.py`, `update.py`, `link.py`, `export_known.py` → release → `models.py` |
| recognise a new era or frame | `fields.PLACES`, `bars.DESIGNS` → all data files again, in the order below |
| know whether extraction got better | photo with confirmed corners (`data/annotations.jsonl`) → `scripts/benchmark.py`, `scripts/ablation.py`; fixed results (`data/regression.jsonl`) → `scripts/regression.py` |
| know whether card info got better | boxes corrected in the page (`data/info-boxes.jsonl`) → `scripts/info_boxes.py`; Miror photos → `scripts/official.py`; the tests of each lab folder |

## What to make again after a change

| Changed | Make again |
| --- | --- |
| `stamps.edge_map` | `icons.npz`, `bars.npz`, `stamps.npz` |
| `art.edge_vector` or `art.edge_maps` | `layouts.npz`, `eras.npz` with `--averages` |
| `fields.features` | `eras.npz` |
| `borders.sides` or `borders.profile` | `borders.npz` |
| `borders.npz` | `eras.npz`, the part of `marks.py` in `icons.npz`, `bars.npz`, if scans are now cropped differently |
| an outline in `bars.DESIGNS` | `bars.npz` |
| `identity.art_input` | the network has to fit it: training, or at least a new measurement (`identity_tune.py`), and the list |
| pictures or metadata in card-data | nothing has to; the data files get better with more cards, the list of known cards gets new ones |

The order if everything is made again: `borders` → `layouts` → `eras` → `icons` (`build.py`, `marks.py`) → `bars` → `stamps`. Then the tests of the lab folders, `scripts/info_boxes.py` and `scripts/official.py`. Each folder's README has the commands and their times.
