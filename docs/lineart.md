# Line art

Turns a flat card image (an official scan, or a card straightened by `card-straightener extract` or the corner picker) into a black-and-white drawing to print and colour in. It traces what the card shows; it does not invent what is hidden behind the text box, as an image generator would. Many official scans are only 245 px wide: enlarging makes their lines smooth but adds no detail, so larger scans look clearly better.

Tools: `card-straightener lineart` (batch, all presets side by side with `--grid`, every step with `--debug`) and the page `src/web/lineart.html`. Both run the same Python code, [src/card_straightener/lineart/](../src/card_straightener/lineart/); the page uses the backend (`card-straightener webapp`), or Pyodide in the browser, also offline. How each picture is made, step by step: [lineart-methods.md](lineart-methods.md). Plan, comparisons and decisions: [plans/30-lineart.md](plans/30-lineart.md).

## Outputs

| Output | Command | *Save* on the page |
| --- | --- | --- |
| Drawing as PNG, twice the working size, 300 dpi | always | *PNG* |
| Drawing as paths (SVG) | `--svg` | *SVG* |
| Flat colours with the lines | `--colors-image` | *Colours PNG*, *Colours SVG* |
| The picture in a few greys | `--tones-image` | *Tones PNG* |
| Light and shadow | `--light-image` | *Light and shadow PNG* |
| Card layout as flat areas | `--layout-image` | *Card layout PNG*, *Card layout SVG* |
| Planes, basic shapes and main lines | `--composition` (all three) | *Planes PNG*, *Basic shapes PNG*, *Main lines PNG* |
| Colour by numbers with a legend | `--numbers` | *Numbers PNG*, *Numbers SVG* |

In the SVG of colour by numbers the solution is included as the hidden group `colours`, in the colours that the legend gives for painting. *Colour it in* shows it.

*Save: Picture as shown* writes what the picture area shows as PNG, in the size of its largest picture: also *Side by side*, a single step, or your own choice of layers. It has the [guides](#guides), but no marks and no frame.

## Two modes

`[Line art | Analysis]` in the toolbar (`A`) switches between making a drawing and looking at the card. Both use the same card, and what is true for the card counts for both: the part of the card, the removed text and the subject. In *Analysis* the strip has pictures to choose from instead of steps, and a click on the picture picks a colour instead of setting a mark (see [Colours and statistics](#colours-and-statistics)). The pictures are the card itself, the [card layout](#card-layout), *Tones* with settings of their own (see [Shading](#shading)), and planes, basic shapes and main lines of the [composition](#composition). Undoing a change that was made in the other mode goes there. The page remembers the mode, and a settings file brings it back for the same card.

## Steps

The page shows these seven steps, and colour by numbers as an eighth that is off until you switch it on. Every step is cached, so a changed setting recomputes only what depends on it.

1. **Card.** The full card is drawn. A part of it is a choice: the art window, which comes from the recognised card layout ([lab/layouts](../lab/layouts/README.md); an unknown layout counts as full art), or a frame set by hand (`--window art`, `--window x0,y0,x1,y1`). Small scans are enlarged with a model. *Subject may leave the frame* (`--overflow`) is for cards whose subject reaches over the art window.
2. **Text.** Printed text is filled with the colours around it, only where the layout prints text, so lettering in the artwork stays. On request, icons and labels are filled too (`--remove-icons`, *Remove icons and labels*), which on full art cards would be drawn like a part of the picture: the stage, the energy types, the costs beside the attacks, the row with weakness, the rule box and the set. Their places come from `info.py`; only the costs are searched, as round discs at the left of the attacks. The bar behind a GX attack stays. Known stamps ([lab/stamps](../lab/stamps/README.md)) and objects marked *Remove* are filled as well.
3. **Subject.** Two models find the main subject, also for the full card only in the art window, as they take the card's frame for a subject; without them, or on request, the whole picture is drawn alike. A click adds an object (a cameo) or takes one out. This is the dependable way for cameos: the models find what stands out, not Pokémon.
4. **Colours.** Smoothing, k-means in Lab, then small areas join the neighbour with the longest shared border, unless they stand out (eyes, mouths).
5. **Lines.** Four sources, each with its own strength: learned edges (the standard), the style of an illustrator, dark strokes of the artist, and borders of the flat colours. The last two are on by themselves only without a learned source. Each source is thinned to 1 px, short pieces are dropped, small gaps closed. Subject and background have their own detail.
6. **Shading.** Two pictures: the card in a few greys, and where light and shadow lie, see [below](#shading). Neither changes the drawing.
7. **Result.** A width each for the outline of the subject, the lines inside it, and the background. *Only the subject* (`--subject-only`) leaves the background out.

**Clicks on the picture:** *Click* in the toolbar says what a click does: *Subject*, *Background* or *Remove* mark an object, *Off* does nothing, so that no accidental click starts the drawing again. The eye in the toolbar (`H`) hides the tags of the marks, which cover a part of the picture. Hidden marks still count and stay in the list of step 3, and the next mark you add shows them all again. Its `▾` hides only the marks, or lays [guides](#guides) over the picture. Both choices are kept for the next visit.

**Presets:** *Simple* (few lines, large areas, 8 colours), *Balanced* (default, 14 colours), *Detailed* (nearly all lines, 22 colours). They change only the detail, the number of colours and the smallest area. The sliders in the toolbar (`R`) list them together with presets of your own, which hold all settings and on request also what is shown ([library.md](library.md#presets)); marks and a frame set by hand are never in them. Lengths are px at a working size of 1024 px and scale with it.

## Shading

Step 6 has two pictures; *Picture* above its settings, or the *View* menu, chooses one. With *Light and shadow*, the tones only count, and can only be set, while *Use the tones as colours* puts them below it. How they are made: [Tones](lineart-methods.md#tones), [Light and shadow](lineart-methods.md#light-and-shadow).

| | Page | Command |
| --- | --- | --- |
| **Tones**: 2 to 8 greys (default 4) | *Tones* | `--tones N` |
| a black-and-white picture without steps | *Tones* all the way to the right: *smooth* | `--tones 0` |
| smaller areas join a neighbour | *Smallest area of a tone* | `--tone-area PX` |
| what makes a colour a light or a dark grey: *lightness* (default), *strong colours brighter*, or a *red*, *green* or *blue filter* | *Greys from* | `--tone-from lightness`, `strong`, `red`, `green`, `blue` |
| the greys instead of the flat colours, in *Colours and lines* and in colour by numbers | *Use the tones as colours* | `--tones-as-colors` |
| **Light and shadow**: how easily something counts as lighter or darker than its own colour | *Light and shadow* | `--light PERCENT` |
| what lies below: calm colours without their shading, or the flat colours of step 4 | *On the colours* | `--light-base lines`, `colors` |
| lighter and darker areas, or hints: dots for light, hatching for shadow | *Show them as* | `--light-look areas`, `hints` |
| also in *Colours and lines* | *Show on Colours and lines* | `--light-on-colors` |
| also on the page of colour by numbers, always as hints | *Show on Colour by numbers* | `--light-on-numbers` |

The hints say where a white pen can go (dots) and where a second layer of the same pen (hatching). They are coloured, so that they are not taken for lines to draw. A pattern, such as dark stripes, can count as shadow.

*Tones* in *Analysis* have the same three settings, but their own values, so trying them there changes no drawing. *Use in line art* there and *Take from Analysis* in step 6 copy them; the buttons show only while the two differ.

## Card layout

A picture of *Analysis* that shows where things are on the card, as flat areas with one colour per kind: border, art, text, small print, icons and stamps. *Names* writes on each area what it is (`--no-layout-names` leaves them out); areas that are too small have none. In the settings, point at a kind to highlight its areas, and click it to hide or show them (`--layout-hide stamp`, can be repeated); what is hidden is not saved either. The SVG has one rectangle per area, named by its `id`.

It always shows the full card, also if only a part is drawn. The places come from the recognition that [card info](card-info.md) uses, so it knows what that knows: on a card with an unknown design some or all areas are missing, and the picture says which. If the art is in the wrong place, set the part of the card by hand; the layout takes that frame as the art.

## Composition

Three pictures of *Analysis* that show how the art is built, as a help to start a sketch. How they are made: [lineart-methods.md](lineart-methods.md#planes-of-the-composition).

- **Planes:** a few flat areas one behind the other, light is far and dark is near. The subject is the nearest one (*Subject on its own*, `--no-plane-subject`). *Planes* sets how many (`--planes`), *Simplify* how calm their borders are, *Smallest area* what joins a neighbour. *Depth* says what sorts them: the distance that a model estimates, how dark they are, or a mix (`--plane-depth`).
- **Basic shapes:** the ellipse, box or triangle that fits the subject and each large area best. *Shapes from: the lines* (`--shape-from lines`) gives more parts, such as head and body, but also some that mean nothing. *Also polygons* (`--shape-polygons`) allows up to 7 corners.
- **Main lines:** the longest lines of the art, on the pale picture: how many at most (`--lines`), how smooth, and from which length.

They always show the art only: of the full card its art window, or without one what lies within the border. Printed text on full art cards is left out, and what it covers follows its surroundings. The settings of colours, lines and widths have no effect on them; the subject and its marks do.

What to expect: they are suggestions, not measurements. They are best with a clear subject in a clear scene. Where the subject is found wrongly, the planes are wrong too: mark it in step 3, or draw only the art window. A subject that fills the whole picture gives a single large shape; the lines are the better source then. The model was made for photos, and drawings often look flat to it.

## Guides

Lines of composition over the picture, in both modes and on every picture. The `▾` of the eye in the toolbar lists them, and several can be shown at once:

| Guide | Lines |
| --- | --- |
| *Thirds* | two each way, at a third and two thirds, with a small circle where they cross |
| *Golden section* | the same at 38 and 62 % |
| *Golden spiral* | from a corner to a point beside the middle |
| *Spiral section* | the pieces that the spiral runs through |
| *Diagonal*, *Both diagonals* | from corner to corner |
| *Golden triangles* | a diagonal, and a line at a right angle to it from each other corner. Mirrored: harmonious triangles |
| *Triangle* | a broad base and the tip in the middle. Mirrored top to bottom: a V |
| *Centre cross* | the middle |
| *Crossing lines* | two that meet beside the middle |
| *Radial* | rays from the middle, with the same angle between them |
| *S-curve* | a winding way through the picture |
| *L-shape* | something tall at the side on a broad ground |
| *C-shape*, *Circle* | round the middle, the C open to one side |
| *Tunnel* | a frame in a frame, joined at the corners |
| *Large and small*, *Two alike* | how two things balance each other |

They stand on the art window, on full art cards on what lies within the border, or on the frame you have set. They do not look at the picture, so whether one fits is for you to judge.

*Mirror* beside the eye turns the guide that you switched on last, and shows its icon. Every guide keeps its own mirroring, so mirrored and plain ones can be combined. To change an earlier one, switch it off and on again; if you switch the last one off, the one before takes over. A click takes the next of *Off*, *Left–right*, *Top–bottom* and *Both*, `▾` lists them. The button is only there while a guide is shown, and offers only what changes this one: for example all four for the spiral, *Off* and *Top–bottom* for the triangle, *Off* and *Left–right* for the S-curve. For the thirds and others that look the same it is greyed out.

`H` hides the guides together with the marks or the picked colours, for each mode on its own. The page remembers the guides for the next card, and a settings file and the library keep them, too. Of the saved pictures only *Picture as shown* has them.

## Colours and statistics

Two tabs of *Analysis*. Everything here is computed in the page from the opened card, so it also works before the drawing is there and without a backend. How: [lineart-methods.md](lineart-methods.md#statistics).

**Colours.** A click on the picture picks the colour there; on a touch screen a tap, or drag a finger, which moves the loupe. *Click ▾* (`K`) switches that off.

- *Sampled area* sets the circle whose average counts, from 1 px to a quarter of the card's width. If it holds clearly different colours, the page says so and names them. The slider is for the chosen colour, or for the next ones if none is chosen; a line below it says which. `Shift` + wheel over the picture sets it for the next ones, so you can try sizes with the loupe without changing a picked colour; over the marker of the chosen colour it changes that one, and the loupe shows it.
- The eye in the toolbar (`H`) hides the markers on the picture, and the guides with them; its `▾` hides the markers alone. Pointing at a colour in the panel still shows its marker, and picking another one shows all again.
- To choose none, click on the chosen marker or its number again, or on *Deselect*.
- The tab shows hex, RGB, HSL, lightness and name, the enlarged area, and the five closest colours of *Compare with*: colour names or a palette of pens. The match is in per cent: 100 % is the same colour, below 55 % is a poor match.
- *Highlight it* shows where on the card this colour is. The rest goes dark, or light if the colour itself is dark. *Tolerance* says how different a colour may look and still count.
- *Colour of: the shown picture* picks from *Tones* or *Card layout* instead of the card.
- While the frame of the part of the card can be dragged (*Card* with the tab *Settings*), a click picks nothing.

**Statistics.** Brightness with the shares of dark, middle and light, the values of red, green and blue, the hues, and up to eight main colours with their shares, for the full card or the drawn part. Clear pixels do not count. Point at a main colour to see it on the card and in the diagrams, click to keep it. The picked colours have rows of the same kind below, with a *Tolerance*, and their numbers beside the main colours can be clicked, too. From two on they are also at the top of both tabs, and `←` and `→` go through them.

*Leave out fringes* and *Smallest area* clean what is highlighted from thin edges and specks. The diagrams and shares count every pixel.

*Save* writes the picked colours as a colour card (PNG) or as JSON, and the statistics as JSON. The JSON of the colours also has the settings: open or drop it, and the colours are back on their card. *Continue in* keeps the colour card in the library while the tab *Colours* is open; opening it in line art brings the card back with all its colours.

## Join colours within the lines

A slider in step 7 (`--join-colors PERCENT`, default 0) for the two pictures that use the flat colours: *Colours and lines* and colour by numbers. It makes larger, flatter areas that fit the drawing. The lines stay as they are, and so does the picture of step 4. How it works ([planes.py](../src/card_straightener/lineart/planes.py), [plan 48](plans/48-follow-lines.md)):

1. The lines, and the subject's edge where no line runs, divide the picture into enclosed areas. Gaps up to about 14 px are bridged.
2. Within one, neighbouring colours join, the most similar first, up to a difference that grows with the setting. Lightness counts half, so shading goes first. An area takes the colour of its largest part.
3. In colour by numbers a border between two enclosed areas stays, also if both have the same number, so a dark body keeps its outline on a dark background.

To see them, switch on *Enclosed areas* in the *Layers* tab, or use `--debug`. Body and background in one colour there means that the outline is open.

50 is a good start, 75 for few areas to paint. Low values can give slightly more numbers than 0, because the lines cut areas before much is joined. High values lose details that no line encloses, and dark pictures can turn mostly black. If something runs into the background, mark it as *Subject* or raise the detail.

## Colour by numbers

The areas come from the flat colours, so they are always closed, and neighbours share one border. The number sits in the middle of the largest circle that fits. Nothing is filled in: an area too narrow for a number joins a neighbour, or gets its number beside it, with a line, if it stands out and is at least about 1 mm wide in print (pupils, mouths). A small striking colour (red eyes in a dark picture) keeps a number of its own.

In the page it is a section of its own (*8. Colour by numbers*), off at every visit, as it takes a few seconds per change; the palette and the other choices are kept. By default it is made from the flat colours only, so the number of numbers is set by *Colours* in step 4; subject, lines and widths have no influence.

*Join colours within the lines* in step 7 makes larger areas, see [above](#join-colours-within-the-lines). Subject and lines then change the numbers too; the widths still do not. With [*Use the tones as colours*](#shading) the numbers stand for greys, and *Tones* sets how many there are.

*Colour names* (`--color-names`) writes a name beside each number, the nearest one of [a list of our own](../src/card_straightener/lineart/color_names.py).

### Coloured in, and without numbers

Two switches in step 8 change how the page looks, not its areas, so they take no new computation. Both are kept for the next visit and also work without a palette; what is saved looks like the picture on the page.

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
- **Pens you do not have:** *Show the palette…* lists all pens with where the colours come from. A pen without its tick is not used. The ticks are kept in the browser. The library's backup saves them together with your own palettes.

The list has the palettes of the project (`data/pens/`) and, in a group of their own, those that this browser keeps: loaded from a file, or brought along by saved settings. The same palette from both places is listed once. Another one with the same name is marked *(in this browser)*.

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
| `depth` (Depth Anything V2 Small) | planes of the composition | 27 MB | only light and dark sort the planes |

The 8-bit models give slightly different results on different computers, as rounding depends on the processor: 95–97 % of the ink was equal between Python and the browser with `click`.

With all models the backend needs about 0.6 GB of memory, briefly 1 GB.

## Limits

- Text printed over the art leaves gaps in the lines.
- Glossy and textured cards need *Simple*, or a lower background detail.
- `--overflow` finds the subject outside the window on some cards only; elsewhere a mark helps.
- Not included: a print page (A4 / Letter) and photos as input. More ideas: [plans/todo.md](plans/todo.md).
