# Line art

Turns a flat card image (an official scan, or a card straightened by `card-straightener extract` or the corner picker) into a black-and-white drawing to print and colour in. It traces what the card shows; it does not invent what is hidden behind the text box, as an image generator would. Many official scans are only 245 px wide: enlarging makes their lines smooth but adds no detail, so larger scans look clearly better.

Tools: `card-straightener lineart` (batch, all presets side by side with `--grid`, every step with `--debug`) and the page `src/web/lineart.html`. Both run the same Python code, [src/card_straightener/lineart/](../src/card_straightener/lineart/); the page uses the backend (`card-straightener picker`), or Pyodide in the browser, also offline. Plan, comparisons and decisions: [plans/30-lineart.md](plans/30-lineart.md).

## Outputs

| Output | Command | *Save* on the page |
| --- | --- | --- |
| Drawing as PNG, twice the working size, 300 dpi | always | *PNG* |
| Drawing as paths (SVG) | `--svg` | *SVG* |
| Flat colours with the lines | `--colors-image` | *Colours PNG*, *Colours SVG* |
| Colour by numbers with a legend | `--numbers` | *Numbers PNG*, *Numbers SVG* |

In the SVG of colour by numbers the solution is included as the hidden group `colours`.

## Steps

The page shows the same six steps. Every step is cached, so a changed setting recomputes only what depends on it.

1. **Card.** The full card is drawn. A part of it is a choice: the art window, which comes from the recognised card layout ([lab/layouts](../lab/layouts/README.md); an unknown layout counts as full art), or a frame set by hand (`--window art`, `--window x0,y0,x1,y1`). Small scans are enlarged with a model. *Subject may leave the frame* (`--overflow`) is for cards whose subject reaches over the art window.
2. **Text.** Printed text is filled with the colours around it, only where the layout prints text, so lettering in the artwork stays. Known stamps ([lab/stamps](../lab/stamps/README.md)) and objects marked *Remove* are filled as well.
3. **Subject.** Two models find the main subject, also for the full card only in the art window, as they take the card's frame for a subject; without them, or on request, the whole picture is drawn alike. A click adds an object (a cameo) or takes one out. This is the dependable way for cameos: the models find what stands out, not Pokémon.
4. **Colours.** Smoothing, k-means in Lab, then small areas join the neighbour with the longest shared border, unless they stand out (eyes, mouths).
5. **Lines.** Four sources, each with its own strength: learned edges (the standard), the style of an illustrator, dark strokes of the artist, and borders of the flat colours. The last two are on by themselves only without a learned source. Each source is thinned to 1 px, short pieces are dropped, small gaps closed. Subject and background have their own detail.
6. **Result.** A width each for the outline of the subject, the lines inside it, and the background. *Only the subject* (`--subject-only`) leaves the background out.

**Presets:** *Simple* (few lines, large areas, 8 colours), *Balanced* (default, 14 colours), *Detailed* (nearly all lines, 22 colours). They change only the detail, the number of colours and the smallest area. Lengths are px at a working size of 1024 px and scale with it.

## Colour by numbers

The areas come from the flat colours, so they are always closed, and neighbours share one border. The number sits in the middle of the largest circle that fits. Nothing is filled in: an area too narrow for a number joins a neighbour, or gets its number beside it, with a line, if it stands out and is at least about 1 mm wide in print (pupils, mouths). A small striking colour (red eyes in a dark picture) keeps a number of its own.

*Colour names* (`--color-names`) writes a name beside each number, the nearest one of [a list of our own](../src/card_straightener/lineart/color_names.py). Codes of pen brands are not included: no table with known origin and a licence was found (see [the plan](plans/30-lineart.md)).

## Models

All are optional and under permissive licences; sources and checksums are in [models.py](../src/card_straightener/models.py).

| Model | For | Size | Without it |
| --- | --- | --- | --- |
| `edges` (TEED) | lines | 0.3 MB | dark strokes and colour borders: much busier |
| `ocr` (PP-OCRv4) | printed text | 5 MB | text is drawn like the rest |
| `subject` (U²-Net small) | subject | 5 MB | the whole picture is drawn alike |
| `upscale` (Real-ESRGAN) | small scans | 3 MB | lines follow the pixels |
| `figure` (ISNet anime) | subject, more dependable | 176 MB, in the browser 44 MB with 8 bits | only `subject` |
| `click` (SlimSAM) | marked objects | 14 MB | no marks |
| `drawing` (Informative Drawings) | drawn style | 9 MB | that source is missing |

The 8-bit models give slightly different results on different computers, as rounding depends on the processor: 95–97 % of the ink was equal between Python and the browser with `click`.

With all models the backend needs about 0.6 GB of memory, briefly 1 GB.

## Limits

- Text printed over the art leaves gaps in the lines.
- Glossy and textured cards need *Simple*, or a lower background detail.
- `--overflow` finds the subject outside the window on some cards only; elsewhere a mark helps.
- Not included: a print page (A4 / Letter) and photos as input. More ideas: [plans/todo.md](plans/todo.md).
