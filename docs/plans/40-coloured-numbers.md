# Plan 40: colour by numbers, coloured in and without numbers

Prompt: [40-prompt.md](40-prompt.md). Status: done (2026-12-28, version 0.16.0). Branch `plan/40-coloured-numbers` from `main` (daa7315, version 0.15.0), in the main working directory. Phase commits; at the end I ask how to merge.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Python: drawing, options, command line, tests
- [x] 2. Page: two settings, notes, tests, browser check
- [x] 3. Docs, version 0.16.0, outcome; ask how to merge

**Resume here:** all phases are done; only the merge is open.

## Context

*7. Colour by numbers* in the line art page only gives the empty page to paint. There is no way to see how it will look with the chosen pens. Two independent switches add that: colour the areas in with the pens of the legend, and leave the numbers out. Together they give a preview with a palette below it; without colours but also without numbers, a plain page with a palette.

Decided with the user:

- Without numbers, a legend entry keeps its colour boxes and the pen's code (or colour name); only the running number goes. Entries that then look identical are listed once. With *Card's colour beside the pen's* on, two entries of one pen stay if their card colours differ.
- Borders in the coloured picture look like print under ink: a darker tone of the colour, not a grey line on top.

## What changes for the user

Step 7, directly below *Colour by numbers* and above *Legend*; both are kept for the next visit and need no palette:

| Setting | Default | Effect |
| --- | --- | --- |
| *Colour it in* | off | Areas in the colour that the legend shows for painting: the pen's; without pens the flat colour of the card |
| *Show the numbers* | on | Off: no numbers, no lines to small areas, no running number in the legend |

- Save (PNG, SVG), *Continue in* and the picture in the strip follow what is shown. File names do not change.
- The stripes over poor matches stay a setting of their own (*Mark poor matches in the picture*), also over the colours, and are still never saved.
- Command line: `--painted` and `--no-numbered`, both with `--numbers`.

## Implementation

### 1. Python

[options.py](../../src/card_straightener/lineart/options.py): `painted: bool = False`, `numbered: bool = True` in the *Colour by numbers* block. `from_json` handles booleans already. They must **not** go into the cache key of the `numbers` step in [steps.py](../../src/card_straightener/lineart/steps.py): areas and places do not depend on them, so switching only draws again.

[numbers.py](../../src/card_straightener/lineart/numbers.py):

- `picture`, `svg`: keyword arguments `painted=False, numbered=True`; `poor` and `_legend`: `numbered=True`. `poor` needs it because the legend's columns, and so the height of the page, depend on it.
- `_paint(n, legend)`: the colour per palette entry, `legend.boxes[:, -1]` (the pen is always the last box), else `n.palette`.
- `_legend` without numbers: drop entries with the same text and boxes as an earlier one before computing columns and height, no room for the number, `number` empty.
- `picture`, painted: fill by `paint[n.color][n.areas]`, enlarged as in `render.over_colors` (nearest + median blur against pixel steps), the white page with its borders multiplied onto it. The legend is not affected.
- Numbers and leaders on colour: dark or white by the lightness of the colour **at the number's place**, as the number of a small area stands in its neighbour; the dot at the end of a leader by its own area. Uncoloured output keeps its grey.
- `svg`, painted: the group `colours` is visible, the borders get `mix-blend-mode: multiply` (programs without it show the plain grey line). Not painted: the group stays hidden, but also uses `_paint`. This is a small change of existing files: with pens in *to name the colours* the solution now shows the pens instead of the card's colours.

[pictures.py](../../src/card_straightener/lineart/pictures.py) (`picture` for `numbers` and `poor`, `svg`) and [cli/lineart.py](../../src/card_straightener/cli/lineart.py) pass the options on. Backend and Pyodide both go through `pictures.py`, so neither needs a change.

### 2. Page

- [settings.js](../../src/web/lineart/settings.js): both in `DEFAULTS`; two `check` fields of step 7 after `numbers`; `toOptions` sends them only when `numbers` is on, so the plain drawing's settings do not differ. Storing, settings files and undo work from `FIELDS`/`ALL`.
- [panel.js](../../src/web/lineart/panel.js): `numbersGroup` takes the first three rows of step 7 before the legend; the "off" logic for step 7 applies already.
- [palettes.js](../../src/web/lineart/palettes.js): `legendNotes(legend, numbered)` names poor matches by pen code only and leaves out "the same pen for: 1 and 3"; `paletteHTML` marks used pens with ✓ instead of numbers that are not on the page.
- [app.js](../../src/web/lineart/app.js): pass `numbered` to both; the entry in the help.

### 3. Docs

[docs/lineart.md](../lineart.md) (*Outputs*, *Colour by numbers*), README (option list), `docs/plans/README.md`, `todo.md` if something is left. Version 0.16.0 in `pyproject.toml`, `__init__.py`, `uv.lock`, then `uv sync`. Read both style guides before the code. No new layer or debug image: the picture itself is the visualisation.

## Verification

- `tests/python/test_lineart.py`: defaults give the same pixels as before; painted areas have the pen's colour in both ways of using pens, and the flat colour without pens; without numbers no texts in `numbers` and no leaders, identical entries once, different card colours kept; `picture` and `poor` have the same size in all four combinations; switching reuses the cached `numbers` step; SVG group visible or hidden.
- `tests/web/lineart.test.js`: `toOptions`, stored settings, notes with and without numbers. `test_lineart_page.py` compares the defaults by itself.
- `tests/e2e/e2e_lineart.py`, section `numbers`: tick both, wait for the drawing, saved PNG has the pens' colours, saved SVG no running numbers, both settings kept after a reload. Also run it in a clean clone without `.models/`, as CI has none.
- Look at rendered examples (all four combinations, dark card, Ohuhu palette, a small area with a leader), PNG and SVG in the browser.
- `uv run scripts/run_tests.py`, `npm run check`. The regression check of the detection is not needed.

## Outcome

Built as planned. What the plan did not say:

- The filling is `render.over_colors`, which also makes *Colours and lines*: it multiplies the page with its borders onto the colours.
- With the numbers off, the entry *numbers only* of the *Legend* list is called *colours only*.
- `OUTPUT.lineart` in `lib/maker.js` stays: with the default settings the visible page is the same as before (the reference picture agrees). Only the hidden solution in the SVG has other colours, when pens name the colours.
- On two example cards at the default size, the first page takes about 10 s, switching colours or numbers about 0.3 s, as the areas are reused.
