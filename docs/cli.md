# Command line: details

What the options do beyond `uv run card-straightener <command> --help`, which lists all of them with examples. The overview of the commands is in the [README](../README.md#commands-and-scripts).

| Command | Details |
| --- | --- |
| `extract` | this page |
| `bleed` | [bleed.md](bleed.md) |
| `info` | [card-info.md](card-info.md) |
| `lineart` | [lineart.md](lineart.md) |
| `webapp` | [webapp.md](webapp.md#the-backend) |
| `title` | needs `uv sync --extra ocr` and the model `ocr` |
| `synth`, `feedback` | [development.md](development.md#evaluation-data) |

## extract

It writes one flat card per photo, a row per card in `manifest.jsonl`, and [warnings](#warnings). The manifest is continued, not written anew: after a second run into the same folder it has the rows of both. How it works: [extraction-methods.md](extraction-methods.md).

### Which options for which photo

| Photo | Options | Cost |
| --- | --- | --- |
| Official cards with glare, in sleeves, on top of others, or cut close to the card | `--official`: if the check is not enough: always lets the known card designs choose the edges. Not for custom or painted cards | 1 to 2 s per card |
| Any photo, custom cards too | nothing: `--check` is on. It compares several outlines and takes another one only if the card then looks clearly more like a known design; also completes a card that is cut off on one side. Overlapping cards need the model `finder` as well (`uv run card-straightener models finder`). `--no-check` is faster | 1 to 8 s per photo |
| A card that is cut off a little | `--fill-missing`: continues the border into the missing strip instead of leaving it black. In the picker: *Fill missing strip* in the *Output* tab | |
| Overlapping cards, frames, binder pages | `--card-model`, if the check is not enough: always takes the outlines of a small network that finds cards, with the edges searched in the photo. Also for custom cards, also together with `--official` | 0.3 s |
| Dark border on a dark background | `--depth`: a depth map as extra evidence | 0.7 s |
| Print that is not square to the cut (metal, proxy cards) | `--align content`; `auto` levels the print only if it is clearly skewed | |
| A scan that is cropped already | found by itself, except a white border on white corners: `--flat yes` | |
| Something covers the card | `--occlusion`, see [below](#what-covers-the-card) | |

The last column counts with the model in place; `--card-model`, `--depth` and `--edge-model` need [one each](#optional-models).

### Output

- `--width 750`: the height follows 63:88 (750 × 1048). `--margin N` adds surroundings of the photo, `--transparent` makes them and the rounded corners transparent (PNG).
- `--dewarp auto` corrects bent edges only if the bend is noticeable and well supported.
- `--rotate` turns the result clockwise, for example for cards printed sideways.

### Debug pictures

`--debug` writes a grid with one row of steps per photo to `out/debug/` (all rows together: `overview.jpg`), and more files per photo:

| File | Shows |
| --- | --- |
| Grid, tile 1b | *Fit check*: the extracted area whitened, the rest tinted red, so that missed border or included background stands out |
| Grid, tile 1c, and `outline_points.jpg` | The outline as points, measured edge, curves and mesh ([outline.md](outline.md)). Where the measured edge leaves the outline, look closer |
| `edge_grid.jpg` | The corners, and each side at ¼, ½ and ¾, enlarged, with a grid of 5 px from the outline (+ = outward). Use it to report where the real edge is: "BR: bottom −12, right −2". The *Edges* tab of the corner picker shows the same live |
| `steps.jpg` | The steps that move the outline, each as the step saw it and with the reason if it changed nothing |
| `cards.jpg` | With several cards, or `--masked-pass always`: where each one was found, and what was masked in which round |

`--stress` adds a map of how far bending moves each part of the card.

### Several cards in one photo

The cards are numbered: 1 is the one that is extracted by default (the best outline), the others follow by score. The warning `multiple_cards` says how many there are.

| Option | Extracts |
| --- | --- |
| `--card N` | card N |
| `--at X,Y` | the card at this point in px of the photo, also one that the list leaves out, such as a partly hidden one |
| `--cards all`, `--cards N` | every card, or the first N: `<name>.<ext>`, `<name>-2.<ext>` …, with one row each in the manifest |
| `--single` | card 1, without looking for others and without the warning |

With two or more cards found, the search runs again with these masked out and weaker limits (`--masked-pass auto`). `always` does it after one card too (0.3 to 1 s), `off` never.

### What covers the card

`--occlusion` marks fingers, stands and other cards: `<name>_occlusion.png` (white = covered, aligned with the card image), a note `occluded` in the manifest, and with `--debug` the same in the photo. It only reports and changes nothing in the card image. It is better with `--depth`. `--edge-model` checks the edges with a learned detector; in practice, clear stands are found only with it. Details: [occlusion.md](occlusion.md).

### Given outlines instead of detection: `--picks`

```bash
# render what was marked in the corner picker
uv run card-straightener extract --picks image10_corners.json
# an earlier run in another size, without detecting again
uv run card-straightener extract --picks out/manifest.jsonl --width 1500 -o out/large
```

- **Files:** *Save: JSON* of the corner picker, a JSON array, or JSON Lines such as `data/annotations.jsonl` and `manifest.jsonl`. Used are the four corners and, if present, the bend and the corner radius.
- **Which picture:** found by content (SHA-256), path, or a file name that occurs once. Without images as arguments, the paths in the records are used; for a photo that was opened in the browser from elsewhere, give it as an argument.
- **Several records:** each has its `card`; none means card 1. Of several records for one card the last one counts.
- The outline replaces detection and every adjustment, and the manifest then says `"detector": "given"`; all options for the output still work. The corners already contain an earlier rotation, `--rotate` adds to it.
- If the record was made on a picture of another size, for example because a browser applied the EXIF rotation differently, the image fails and both sizes are named.

### Comparing with reference outlines: `--compare`

```bash
# detect, and compare with the reference
uv run card-straightener extract examples --compare data/annotations.jsonl
# the same for an earlier run, in seconds
uv run card-straightener extract --compare data/annotations.jsonl --results out/manifest.jsonl
```

Only images with a reference are processed. Each detected card is compared with the reference card that it overlaps most.

| Result | Content |
| --- | --- |
| `OUTPUT/compare.jsonl`, and a line on stderr | `corners_px`, `corners_max_px` (after the best relabelling) and `corner_error` as in the benchmark; `outline_max_px`, `outline_mean_px`, and where; overlap (IoU); `only_pipeline_px`, `_pct` (background taken in) and `only_reference_px`, `_pct` (card cut off); `card` and `reference_card`. At the end the median and the worst image. A new run also writes them under `compare` in the manifest |
| `OUTPUT/<name>_diff.png` | 255 = only in the detected outline, 128 = only in the reference |
| `DEBUG_DIR/<name>/compare.jpg` | The same over the photo, with the corners and the largest deviation enlarged |

A reference without a bend shows the bend of the card as a difference, even if the corners agree.

## Warnings

Every result has its warnings, printed and in `manifest.jsonl` (with `--debug` also in `analysis.json`). They are hints from heuristics, not errors. The most common ones:

| Code | Meaning |
| --- | --- |
| `ratio` | The shape differs from 63:88 by more than `--ratio-tolerance`: wrong outline, or no card |
| `cutoff` | The card leaves the photo; names the corners and edges |
| `multiple_cards` | There are other cards in the photo: how many, and which one was taken |
| `card_in_frame` | The card lay in a larger card-shaped frame, such as the image box of a page. The card was taken, not the frame |
| `border_snap` | A side lay on the inner border line and was moved onto the edge of the card |
| `corner_anchor` | The end of a side was moved onto a clearly visible rounded corner |
| `checked` | Another outline than the normal one was taken, with the similarity of both |
| `check_limited`, `check_unavailable` | The check ran without the card finder, or not at all, as the design data is missing or damaged. The message says what to do |
| `known_card`, `maybe_custom` | With the check and the model `identity`: the known card that it looks like, or that none does. A hint only: new sets are not in the list either |
| `filled`, `not_filled` | With `--fill-missing`: what was made up, or why nothing was |
| `known_print` | With `--official`: the outline was chosen or moved to fit a known design |
| `corner_hidden`, `corner_off`, `occluded_edge`, `occluded` | Something covers the card, or the outline does not fit there |
| `curved_edge`, `heavy_tilt`, `content_skew` | The card is bent, seen at a steep angle, or printed askew |
| `glare`, `uneven_light`, `blurry` | Problems of the photo |
| `art_only`, `nonstandard_layout` | A painted or custom card (needs the model `ocr`) |

The list of the analysis is at the top of [analysis.py](../src/card_straightener/analysis.py). [pipeline.py](../src/card_straightener/pipeline.py) adds a few notes on how the result was made: `content_aligned`, `given`, `finder`, `edge_model`, `model_failed`.

## Other commands

```bash
# bleed of 1/8 in, method chosen per card -> out/bleed/; 3 mm at 300 dpi; every method side by side
uv run card-straightener bleed examples/SM8_EN_149.png
uv run card-straightener bleed out/cards --dpi 300 --bleed 3mm
uv run card-straightener bleed examples --grid

# what a card shows; as JSON; with the places drawn on it -> out/info/; which card it is (needs two models)
uv run card-straightener info examples/ME02_EN_42.png
uv run card-straightener info examples --json > cards.jsonl
uv run card-straightener info examples --check
uv run card-straightener info scans --identity

# line art -> out/lineart/; the presets side by side; few lines, by numbers with colour names, also as SVG
uv run card-straightener lineart examples/SM9_EN_53.png
uv run card-straightener lineart examples --grid
uv run card-straightener lineart card.png --preset simple --numbers --color-names --svg
# by numbers with the names of your pens; how it looks when it is finished; planes, shapes and main lines
uv run card-straightener lineart card.png --numbers --pens data/pens/my-pens.json
uv run card-straightener lineart card.png --numbers --pens data/pens/my-pens.json --painted --no-numbered
uv run card-straightener lineart card.png --composition
```

`info` tells where texts are printed, but does not read them, and never names the set by its symbol, which is too small. With `--identity`, the set follows from the card.

## Optional models

`uv run card-straightener models` lists all with size and state, `models <name> …` downloads them into `.models/` and verifies the checksums. No other command downloads models; without one, its option says what is missing.

| For | Models |
| --- | --- |
| `extract` | `finder` (more outlines for the [check](#what-the-check-needs); `--card-model`), `identity` (hint: known or perhaps custom card), `depth` (`--depth`), `edges` (`--edge-model`), `ocr` (layout warnings, `title`) |
| `info --identity` | `identity`, `print` |
| `lineart` | `subject` (main subject), `click` (objects at marked points), `figure` (drawn figures, 176 MB, briefly needs more than 1 GB of memory), `edges`, `drawing` (sources of lines), `upscale` (small scans), `depth` (planes), `ocr` |

They run on the CPU. With an NVIDIA GPU and `onnxruntime-gpu`, `CS_DEVICE=cuda` runs most of them there, which helps mainly `lineart`: [online-demo.md](online-demo.md#models-on-an-nvidia-gpu).

Where they come from: [modules.md](modules.md#models).

### What the check needs

| Part | Where from | Without it |
| --- | --- | --- |
| Designs of the known cards: 105 averages in `layouts.npz` and `eras.npz`, no card pictures | part of the package, nothing to download | the normal outline is used, warning `check_unavailable`: install the package again. The same with `--official` |
| Model `finder` (5.7 MB) | `uv run card-straightener models finder` | the check still runs, with fewer outlines to compare; overlapping cards and frames profit most from it. Note `check_limited` |
| Model `identity` (5.6 MB) | `uv run card-straightener models identity` | no hint `known_card` or `maybe_custom`; outlines are the same |

`extract` never stops because one of them is missing.
