# Line art

Turns a flat card image (an official scan, or a card straightened by `card-straightener extract` or the corner picker) into a black-and-white drawing to print and colour in. It traces what the card shows; it does not invent what is hidden behind the text box, as an image generator would. Many official scans are only 245 px wide: enlarging makes their lines smooth but adds no detail, so larger scans look clearly better.

Tools: `card-straightener lineart` (batch, all presets side by side with `--grid`, every step with `--debug`) and the page `src/web/lineart.html`. Both run the same Python code, [src/card_straightener/lineart/](../src/card_straightener/lineart/); the page uses the backend (`card-straightener webapp`), or Pyodide in the browser, also offline. Plan, comparisons and decisions: [plans/30-lineart.md](plans/30-lineart.md).

## Outputs

| Output | Command | *Save* on the page |
| --- | --- | --- |
| Drawing as PNG, twice the working size, 300 dpi | always | *PNG* |
| Drawing as paths (SVG) | `--svg` | *SVG* |
| Flat colours with the lines | `--colors-image` | *Colours PNG*, *Colours SVG* |
| Colour by numbers with a legend | `--numbers` | *Numbers PNG*, *Numbers SVG* |

In the SVG of colour by numbers the solution is included as the hidden group `colours`, in the colours that the legend gives for painting. *Colour it in* shows it.

## Steps

The page shows the same six steps, and colour by numbers as a seventh that is off until you switch it on. Every step is cached, so a changed setting recomputes only what depends on it.

1. **Card.** The full card is drawn. A part of it is a choice: the art window, which comes from the recognised card layout ([lab/layouts](../lab/layouts/README.md); an unknown layout counts as full art), or a frame set by hand (`--window art`, `--window x0,y0,x1,y1`). Small scans are enlarged with a model. *Subject may leave the frame* (`--overflow`) is for cards whose subject reaches over the art window.
2. **Text.** Printed text is filled with the colours around it, only where the layout prints text, so lettering in the artwork stays. On request, icons and labels are filled too (`--remove-icons`, *Remove icons and labels*), which on full art cards would be drawn like a part of the picture: the stage, the energy types, the costs beside the attacks, the row with weakness, the rule box and the set. Their places come from `info.py`; only the costs are searched, as round discs at the left of the attacks. The bar behind a GX attack stays. Known stamps ([lab/stamps](../lab/stamps/README.md)) and objects marked *Remove* are filled as well.
3. **Subject.** Two models find the main subject, also for the full card only in the art window, as they take the card's frame for a subject; without them, or on request, the whole picture is drawn alike. A click adds an object (a cameo) or takes one out. This is the dependable way for cameos: the models find what stands out, not Pokémon.
4. **Colours.** Smoothing, k-means in Lab, then small areas join the neighbour with the longest shared border, unless they stand out (eyes, mouths).
5. **Lines.** Four sources, each with its own strength: learned edges (the standard), the style of an illustrator, dark strokes of the artist, and borders of the flat colours. The last two are on by themselves only without a learned source. Each source is thinned to 1 px, short pieces are dropped, small gaps closed. Subject and background have their own detail.
6. **Result.** A width each for the outline of the subject, the lines inside it, and the background. *Only the subject* (`--subject-only`) leaves the background out.

**Clicks on the picture:** *Click* in the toolbar says what a click does: *Subject*, *Background* or *Remove* mark an object, *Off* does nothing, so that no accidental click starts the drawing again. The eye in the toolbar (`H`) hides the tags of the marks, which cover a part of the picture. Hidden marks still count and stay in the list of step 3, and the next mark you add shows them all again. Both choices are kept for the next visit.

**Presets:** *Simple* (few lines, large areas, 8 colours), *Balanced* (default, 14 colours), *Detailed* (nearly all lines, 22 colours). They change only the detail, the number of colours and the smallest area. Lengths are px at a working size of 1024 px and scale with it.

## Join colours within the lines

A slider in step 6 (`--join-colors PERCENT`, default 0) for the two pictures that use the flat colours: *Colours and lines* and colour by numbers. It makes larger, flatter areas that fit the drawing. The lines stay as they are, and so does the picture of step 4. How it works ([planes.py](../src/card_straightener/lineart/planes.py), [plan 48](plans/48-follow-lines.md)):

1. The lines, and the subject's edge where no line runs, divide the picture into planes. Gaps up to about 14 px are bridged.
2. Within a plane, neighbouring colours join, the most similar first, up to a difference that grows with the setting. Lightness counts half, so shading goes first. An area takes the colour of its largest part.
3. In colour by numbers a border between two planes stays, also if both have the same number, so a dark body keeps its outline on a dark background.

To see the planes, switch on *Planes* in the *Layers* tab, or use `--debug`. Body and background in one colour there means that the outline is open.

50 is a good start, 75 for few areas to paint. Low values can give slightly more numbers than 0, because the lines cut areas before much is joined. High values lose details that no line encloses, and dark pictures can turn mostly black. If something runs into the background, mark it as *Subject* or raise the detail.

## Colour by numbers

The areas come from the flat colours, so they are always closed, and neighbours share one border. The number sits in the middle of the largest circle that fits. Nothing is filled in: an area too narrow for a number joins a neighbour, or gets its number beside it, with a line, if it stands out and is at least about 1 mm wide in print (pupils, mouths). A small striking colour (red eyes in a dark picture) keeps a number of its own.

In the page it is a section of its own (*7. Colour by numbers*), off at every visit, as it takes a few seconds per change; the palette and the other choices are kept. By default it is made from the flat colours only, so the number of numbers is set by *Colours* in step 4; subject, lines and widths have no influence.

*Join colours within the lines* in step 6 makes larger areas, see [above](#join-colours-within-the-lines). Subject and lines then change the numbers too; the widths still do not.

*Colour names* (`--color-names`) writes a name beside each number, the nearest one of [a list of our own](../src/card_straightener/lineart/color_names.py).

### Coloured in, and without numbers

Two switches in step 7 change how the page looks, not its areas, so they take no new computation. Both are kept for the next visit and also work without a palette; what is saved looks like the picture on the page.

| Page | Command | Effect |
| --- | --- | --- |
| *Colour it in* | `--painted` | A preview of the finished page: every area has the colour that the legend gives for painting it, the pen's or, without pens, the card's. The borders show through like print under ink, as a darker tone of the colour. Numbers are dark or white, whichever can be read. |
| *Show the numbers* off | `--no-numbered` | No numbers in the areas and the legend. The legend stays as a palette with the codes or names; entries that would look the same are listed once. With *Card's colour beside the pen's* a pen can still appear more than once, as the card's colours differ. |

The colours are those of the screen. Real pens differ from them, and a program that cannot blend (`mix-blend-mode`) shows the borders of the coloured SVG in plain grey.

### Pens

With a palette of pens (`--pens FILE`, in the page under *Legend*) the legend says which pen to take. There are two ways:

| | Page: *Use the pens* | Command |
| --- | --- | --- |
| The areas and colours of the card stay, the legend names the closest pen; two numbers can share one | *to name the colours* (default) | `--pens FILE` |
| Only the colours of the pens are used; neighbouring areas with the same pen become one | *to paint only with them* | `--pens FILE --pens-only` |

- **Closest** means the smallest CIEDE2000 difference ([pens.py](../src/card_straightener/lineart/pens.py)). Plain distances in Lab gave worse pens for yellows, purples and dark blues.
- **Poor matches:** from a difference of 9 on (*Poor match from*, `--poor-match`) the legend shows a `?` behind the code, the page lays stripes over these areas (never saved) and lists them. 1 is just visible; from about 10 on two colours no longer look alike.
- **Two colours per entry:** left the card's, right the pen's; can be switched off (`--no-compare-pens`). The boxes are open to the white paper, because a dark line all around changes how a colour looks.
- **Pens you do not have:** *Show the palette…* lists all pens with where the colours come from. A pen without its tick is not used. The ticks are kept in the browser.

**Palette files** are JSON; only `name` and `colors` with `code` and `hex` are required:

```json
{"name": "My pens", "brand": "…", "series": "…", "kind": "acrylic", "source": "where the colours come from", "url": "https://…",
 "colors": [{"code": "B1", "hex": "2878c8", "name": "sea blue"}]}
```

The backend offers every file in `data/pens/` (another folder: `card-straightener webapp --pens DIR`), the page loads one with *Legend: load a palette…* and keeps it in the browser. The project ships one palette, **Ohuhu Kahuku 120**, also in the static page; other files in `data/pens/` stay out of git. Ohuhu is not involved: the codes and colours were read from the product picture of the set, not from an official table, so they are approximate, and paper, light and layers change them further: try a pen first.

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
