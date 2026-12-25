# Plan 30: line art and colouring pages from cards (`lineart`)

Prompt: [30-prompt.md](30-prompt.md). Status: **done** (2026-12-25), not merged yet. Branch `plan/30-lineart` from `main`, in the main working directory.

## Progress

- [x] 0. Branch, plan stored
- [x] 1. Comparison of methods and models on real cards, layout mockup. **Stop: the user chooses**
- [x] 2. Library core (flatten, lines, clean-up) and CLI
- [x] 3. Art window, printed text, subject and cameos
- [x] 4. SVG and colour by numbers
- [x] 5. Browser engine and backend route
- [x] 6. The page `lineart.html`
- [x] 6b. Legend of colour by numbers: colour names, pens of a brand (asked for on 2026-12-25)
- [x] 7. End-to-end checks, installable app, docs, version, outcome; ask how to merge

**Resume here:** nothing left but the merge.

## Context

The user wants to turn a flat card image (like the bleed tool, so no photo) into a black-and-white drawing to print and colour in, with adjustable steps, good defaults and sliders. The reference is a Gemini image made from `examples/SM9_EN_53.png`: bold outline around the subject, thinner lines inside it, thin background lines, closed areas.

Decisions made by the user:

| Question | Decision |
| --- | --- |
| Engine | Python only: one implementation for the CLI, the backend and the page (Pyodide) |
| Models | Small optional ones. Large ones only in the CLI, unless quantizing makes them small enough for the static site |
| Default content | Art only; whole card and subject only are settings. **Changed on 2026-12-25 after trying the page:** the full card; the art window is a choice |
| Outputs | PNG, SVG and colour by numbers. No print page layout for now |
| Look (after phase 1) | *Balanced* is the default. The user liked it best without a drawing model or with TEED, in a few cases *Detailed* with *anime*. So TEED is the standard line source, *anime* an optional addition |
| Models in the browser (after phase 1) | TEED, u2netp, upscaler; optional: *anime* (9 MB), SlimSAM (14 MB), ISNet with 8 bits (44 MB) |
| Layout (after phase 1) | Side panel with the four quick sliders first, then one foldable group per step. The steps as a vertical strip between picture and panel, foldable, on desktop. On a phone the steps are a tab of the panel (mockup D, confirmed) |

**What to expect:** the Gemini image is a new drawing. It invents what the card does not show (Gengar's feet and arms behind the text box, a full moon). This tool only traces what is there. Many official scans are 245 px wide, so their art is about 220 px wide; upscaling makes lines smoother but adds no detail. The 660 px cards will look clearly better.

## Processing

A package `src/card_straightener/lineart/`: `__init__.py` (public functions), `options.py` (settings, presets), `steps.py` (step chain with cache), `layout.py`, `subject.py`, `flatten.py`, `lines.py`, `vector.py`, `render.py`. For the browser, `bundle.package_zip` has to pack subpackages too (today only top-level files; `cli/` stays out), with a check in `test_picker_bridge.py`.

**Result of phase 1:** no new module, as nothing in the comparison needed one (not asked separately; `ximgproc` itself was not tested). The options were:

**OpenCV modules: a choice, not a limit.** We build the browser wheel ourselves (`scripts/pyodide/`), at present with `core, imgproc, geometry` only, to keep it at 2.9 MB.

| Module | What it would give | Effort | Plan |
| --- | --- | --- | --- |
| none new | Thinning written with `filter2D` and a lookup table: tried on two cards, about 50–60 ms at 1000 px (native) | none | **Start with this** |
| `photo` | Inpainting (fill the gaps under printed text), edge-preserving filters. Already in the native package | One entry in `BUILD_LIST`, rebuild of about 11–15 min, larger wheel | Add it if phase 1 shows a visible gain; try natively first |
| `ximgproc` | Ready-made thinning, guided filter, superpixels, structured edges | Contrib build (`ENABLE_CONTRIB=1`, other source package), and the native dependency changes to `opencv-contrib-python-headless` (5.1.0.95 exists) | Only if phase 1 shows a clear need |

A new wheel also reaches the picker's detection, so after a rebuild `smoke.py --regression` has to pass, and wheel size before and after is recorded.

| Step | Default approach | Main settings |
| --- | --- | --- |
| 1. Enlarge | Art to about 1400 px on the long side: Lanczos, or the anime upscaler | working size, upscaler |
| 2. Art window | Long axis-parallel edges scored against known layouts; without a supported window: full art. Printed text from the existing text detector (`layout.detect_text`) | window (automatic, full art, by hand), content, text: leave white or keep |
| 3. Subject | Mask from a subject model, else GrabCut. Each click adds or removes an object (cameo). *Breaks out of the window* = subject continues across the window's edge | model, clicks, include cameos |
| 4. Flatten | Repeated bilateral filter, k-means in Lab, smoothed labels, small areas merged into the neighbour with the longest shared border. Separate strengths for subject and background | colours, smoothing, smallest area |
| 5. Lines | Three sources, mixed by weight: borders of the flat colours, dark drawn lines, learned lines | weight per source, detail for subject and for background |
| 6. Clean up | Threshold with hysteresis, thinning, short pieces removed, small gaps closed | shortest line, gap |
| 7. Draw | Widths by role: outline of the subject, inner lines, background | three widths, solid black areas or outline only |

- **Dark drawn lines are their own source** because Canny marks both sides of a drawn outline and gives double lines. Cards like Dark Tyranitar and N already have outlines; those need their centre line.
- **Colour assignment uses a lookup cube** instead of distances per pixel: measured 30–70 ms instead of 1.2–1.4 s at 1000 px.
- **Every step is cached by its input and settings**, so a slider recomputes only what follows. Presets: *Simple*, *Balanced*, *Detailed*.
- **Speed so far** (this computer, native, 1000 px wide): smoothing, flattening and region search together about 0.3–0.4 s; TEED 1.2–1.9 s, but only once per picture. Pyodide took about 1.7 times as long as native in plan 13. So while a slider moves, the page computes at half size, and in full after release. Phase 1 measures this in the browser.
- **SVG:** thinned lines become paths (Douglas–Peucker, then Bézier fitting; check what `outline.py` already offers), grouped as subject outline, subject, background. Own code, as Potrace is GPL.
- **Colour by numbers:** areas come from the flat colours, so they are always closed. Shared borders are traced once, so neighbours fit exactly. The number sits at the point furthest from the area's edge; areas too small for it are merged. A legend lists number and colour.

**Added in phase 2, after feedback on the contact sheets** ("maybe also some text detection to try to mask/blend it better", "flat colours already have some nice renderings even if some details, e.g. Mimikyu smile, Mewtwo eyes got lost. Some edge detection + posterization?"):

- Printed text is filled in before all other steps: only strokes in the letters' own colour and their printed outline, not the whole box, so a pattern behind the text stays where it can.
- Small flat areas stay if their colour stands out from every neighbour (setting *small details*).
- A further output, *flat colours with lines* (`--colors-image`): the posterized picture with the drawing on top. The page gets it as a view and as a choice under *Save*.
- *Subject* (phase 3): the mask is where either u2netp or ISNet is sure. The background has its own, stricter detail and thinner lines. A line gets the outline's width only if it runs along the subject's border; before, texture crossing the border made the outline bumpy.
- *SVG* (phase 4): `LineartResult.svg()`, with or without the flat colours; lines are 0.5 px wider than set, as `draw` makes them. The PNG and the SVG have the same printed size.
- *Colour by numbers* (phase 4): `LineartResult.numbers()`. Areas too small for a number are not merged but printed in their colour, so eyes and mouths stay; strips at the picture's edge join their neighbour. The page shows only the borders of the areas. The same page with the black drawing on top looked good as well and could become a choice.
- *Models in the browser* (phase 5): Python stops at a missing model answer, the worker runs the model and starts the line art again; the steps already done are cached. So it works without JSPI, in every browser. `scripts/pyodide/smoke_lineart.py` compares with CPython: identical lines, except for clicks (SlimSAM's 8-bit weights, 95 to 97 % of the ink).
- *Time in the browser* (phase 5, in Node, one thread, on this computer): first drawing of a card 5 to 8 s; later changes 1 to 1.6 s including the flat colours; first click 10 s, *anime* 18 s, ISNet 13 s, each once per picture. Memory 0.8 GB, with the large models up to 1.6 GB.
- *Marks* (phase 3): a point says that the object there is subject, background or to be removed. The size SlimSAM trusts most was right for 5 of 6 points on the example cards (three cameos and figures, two stamps); a hat at the card's edge needed *medium*. 
- *Upscaler* (phase 3): used by itself when a scan has to be enlarged at least twice (the 245 px scans); lines get smooth. The subject is still searched on the plainly enlarged picture, which gave the better mask on 5 of 6 small cards.
- *Drawing* (phase 3): the *anime* model as a line source of its own, `--drawing 100`, off by default; it comes before the edges when lines are joined.
- *Overflow* (phase 3): `--overflow`, off by default, draws the subject also where it leaves the art window; the background ends at a thin frame. The window decides what the subject is, and only what continues it outside counts. A mask along more than 40 % of the window's edge is the frame and is ignored. Tried on Pokémon LV.X: found by itself for Gengar and Drapion, not for Shaymin, Garchomp and Tangrowth. There a mark helps (Shaymin); on Charizard and Infernape a mark also took parts of the frame, so a size has to be given.
- *Known stamps* (phase 3, idea of the user): `--remove-stamps`, off by default, fills 21 set logos of promo cards and the anniversary Pikachu wherever they are on the card. Their shapes were prepared from the card collection and TCGdex's logo files and are part of the package (44 kB); see [lab/stamps](../../lab/stamps/README.md). A mark (`remove`) takes out any other stamp.
- TEED gives nearly the same value for outlines and texture, so its strength is weighted with the colour change at a coarser scale. Without this, *Simple* and *Detailed* looked almost the same.

**Added in phase 3, after feedback** (the user pointed out Mega Attack Rares, whose attack name is part of the artwork, and offered a local collection of card images):

- The art window and the zones with printed text come from **layout templates** ([lab/layouts](../../lab/layouts/README.md)): averages of the frame edges of 83 layouts, each window then moved to the frame line of the card itself, 0.4 MB in the package, no model, no access to the collection at run time (offline in Pyodide too).
- Finding the art is useful by itself (user), so it is a module of its own, `art.py`, with the command `card-straightener art`; the line art uses it. Possible next uses are noted in [todo.md](todo.md).
- Text is filled only where the layout prints text and up to a normal size; lettering in the artwork stays (`--artwork-text` fills it as well).
- Text filling is a slider (`text_fill`, 0 = keep the text, 100 = fill it completely), because a filled patch is not always nicer than the text.
- **Stamps** (30th anniversary Pikachu, Pokémon GO logo): removing them becomes an option, off by default for the same reason. With clicks: an object can be marked as *remove* instead of *subject*.
- Look: *Balanced* stays the default; the user finds a mix of *Balanced* and *Simple* best. With the subject mask the background can go towards *Simple*.

## Models to compare in phase 1

All optional, permissive licences; pinned with SHA-256 in `models.MODELS`.

| Purpose | Candidate | Size |
| --- | --- | --- |
| Lines | [Informative Drawings](https://huggingface.co/ipsilondev/informative-drawings-onnx) anime and contour (MIT) | 9 MB each |
| Lines | TEED (already used) | 0.3 MB |
| Lines | [Manga line extraction](https://huggingface.co/hironow/MangaLineExtraction-ONNX) (MIT) | 86 MB: CLI, or quantized |
| Subject | [u2netp](https://huggingface.co/nfa04/u2netp-onnx) (Apache-2.0) | 5 MB |
| Subject | [ISNet anime](https://huggingface.co/skytnt/anime-seg) (Apache-2.0) | 176 MB: CLI; int8 about 42 MB according to [one project](https://github.com/ai15271942878-glitch/Pixel-art/pull/4), to be verified |
| Click to select | [SlimSAM, low memory](https://huggingface.co/vikasghodke/quietchip-slimsam-lowmem-onnx) (Apache-2.0) | 14 MB |
| Enlarge | [realesr-animevideov3](https://huggingface.co/Tomoali/realesr-animevideov3-onnx) (BSD-3), fixed 256 px tiles | 2.5 MB |

Limit for the static site: about 45 MB per model (depth has 27 MB). A model we quantize ourselves is built by a script from the pinned original, so it stays reproducible. Automatic cameo detection is the least certain part: the models find salient objects, not Pokémon. Clicking is the dependable way; automatic suggestions stay only if phase 1 shows that they work.

## Phases

**0. Setup.** `git switch -c plan/30-lineart` from `main` (0f45eb1, version 0.6.0, with plan 29 merged). No worktree: the user dropped it after plan 29 was merged. Store the plan, the prompt, the README row and the `todo.md` entries; commit. The Gemini image is `examples/lineart-gemini-SM9_EN_53.png` (PNG files there are ignored by git, so it exists only locally).

**1. Comparison** in `lab/lineart-eval/`. Downloads about 310 MB from Hugging Face, once, one after the other, cached.
- About 10 cards: the user's examples (`2M6P_Classic_EN_6`, `_12`, `_21`, `SM8_EN_206`, `SM9_EN_53`) plus hard ones (`2M6P_EN_151`, `SVP_EN_75`, a trainer, an old layout).
- Contact sheets: line sources alone and mixed, subject masks, upscaling, art windows. Sheets stay local, since they show card art.
- Filters of `photo` and `ximgproc` against our own steps, natively (the contrib package only in a temporary environment), to decide about the OpenCV build.
- Time in Pyodide and per model in onnxruntime-web, memory, quantized against original.
- Two or three mockups of the page.
- **Stop:** the user picks the look (defaults), the models, the layout, and whether the OpenCV build gets more modules.

**2.–4. Library and CLI.** `card-straightener lineart INPUT… -o out/lineart` with `--preset`, `--content`, one option per setting, `--svg`, `--numbers`, `--grid` (presets side by side, as in `bleed --grid`) and `--debug` (one picture per step). Follows [cli/bleed.py](../../src/card_straightener/cli/bleed.py); registered in `cli/__init__.py`. PNG with its dpi through `imageio.save_image`.

**5. Browser and backend.**
- [browser.py](../../src/card_straightener/browser.py): calls for line art (prepare, model inputs, run with settings, layer). Results are layers as RGBA plus the SVG text.
- [detect/engine.js](../../src/web/detect/engine.js), `worker.js`, `client.js`: the new messages. `runModel` handles one float input and the first output only; SlimSAM needs several. An outdated request is dropped instead of queued.
- `MODELS` gets a field for what a model is used for, so the picker does not offer line-art models and the other way round (`scripts/build_offline.py`, manifest).
- The download question and *Optional models…* live in `picker/detection.js`; the shared part moves to `detect/`, without changing the picker.
- `POST /api/lineart` in [cli/picker.py](../../src/card_straightener/cli/picker.py) with checked settings, using the same functions. With the backend the page needs no download and can use the large models.

**6. The page** `src/web/lineart.html`, `src/web/lineart/` (small store, settings, stage, layers, `app.js`), in the style of picker and bleed. Following mockup D (`lab/lineart-eval/mockup.py`):
- Toolbar: *Open…*, view (Result, Original, Side by side), zoom, undo and redo, *Save: PNG ▾* (SVG, colour by numbers, flat colours with lines).
- Canvas: result with pan and zoom, art window with handles, clicks for subject and cameos.
- Side panel, tab *Settings*: presets, quick sliders (subject detail, background detail, line width, card below), then one foldable group per step, sliders with value and `↺`.
- Strip of steps between picture and panel (desktop): a click shows the step's picture and opens its settings; folded it shows only the numbers. Below 800 px it is the panel's tab *Steps*. Opening a section does not change the picture. Changing a setting keeps the picture if it depends on that setting; otherwise the preview switches to the setting's own step (quick sliders: to the result), so a change is always visible. Which step depends on which setting comes from the step chain, not from the order: with learned edges the lines do not depend on the flat colours.
- Side panel, tab *Layers*: card, flat colours, subject, each line source, result, each with an opacity slider as in the picker. Opacity is applied in the page, so it is immediate.
- On a static page the first use asks before the download of about 19 MB, as the picker does. If the picker already loaded it, nothing is downloaded.
- Keys with the hints on the buttons (`Alt`, plan 29): the drawing part of `picker/keyhints.js` moves to `lib/` and gets the table of keys as an argument; each page keeps its own table.
- Links between the three pages where they exist today, `vite.config.js` input, app shortcut, icon.

**Result of phase 6.** Deviations and findings:

- No half-size preview while a slider moves: a change takes about 1 s, and an outdated request is dropped.
- No links between the pages, as there are none today; the page is an app shortcut like the others.
- The backend was killed for lack of memory in the end-to-end check: onnxruntime kept each model's working memory (1.7 GB at rest, 2.3 GB at the peak). It is now given back after each run (0.55 and 1.0 GB, 0.1–0.4 s more per run), for all models, so the picker's detection needs less as well. `regression.py check`: unchanged.
- `e2e_lineart.py` needs about 1 min per section; do not run its sections in parallel on a computer with 6 GB.

**7. Finish.** Reference doc `docs/lineart.md` with sources, README, style guides where a convention changes, About list and license texts, version 0.7.0 (`pyproject.toml`, `__init__.py`, `uv.lock`), outcome section. Then ask how to merge (default: the user merges).

**6b. Names in the legend** (user, 2026-12-25: "can we also optionally support known color names and/or use certain brands (like Ohuhu, Acrylic markers) and their matching color number/name/code?"). Both are the nearest entry of a list, measured in Lab. Colour names: a small list of our own. Brands: one table per product line (code, name, colour value); find out first which lists exist, how reliable they are and whether they may be redistributed, and show the user the result before adding one. To consider: reduce the picture to the pens somebody owns, instead of naming the colours afterwards.

Result of 6b:

- Names: [color_names.py](../../src/card_straightener/lineart/color_names.py), a list of our own; setting *Colour names* (`--color-names`), off by default. Two colours share a name only if no other fits.
- Palette: a small striking colour now keeps an entry of its own (red eyes with 8 colours), as k-means goes by area.
- Brands, looked up on 2026-12-25, **nothing added, the user decides**: Ohuhu publishes codes and names of its alcohol markers ([colour codes index](https://ohuhu.com/pages/color-codes-index)), as PDF files whose content is not checked yet (the site only lets browsers in, so they have to be downloaded by hand; whether they hold usable colour values is open); not all series are there, according to the user the Nahuku series is missing; the alcohol lines were recoded in 2025, so old and new pens of one colour carry different codes. Tables with colour values are made by third parties ([Coloring Bunny](https://coloringbunny.com/ohuhu-marker-list/), 481 rows, "Colors are approximate"; [Color and Create Lab](https://www.colorandcreatelab.com/ohuhu-classic-to-new-codes), 320 rows): neither says how the values were obtained, neither has a licence. For Posca only numbers and names in shop listings, no values. Proposal: ship no brand data; let the user load a list of the pens they own (code, name, colour), which then names the legend or limits the palette. The user's idea (2026-12-25), for a plan of its own: choose a palette, stored on the backend as metadata and a table from colour value to code; map the card's colours to the nearest pens; warn about or highlight areas without a good match within a threshold.

## Out of scope

In [todo.md](todo.md), section 30.

## Verification

- `tests/python/test_lineart.py`, synthetic cards: a drawn outline gives one line and not two; the art window is found; full art is recognised; areas are closed, cover everything and each has one number; the SVG parses and its lines match the PNG; same input and settings give the same output; a changed late setting does not recompute early steps; everything works without any model.
- `tests/web/lineart.test.js`: settings, presets, undo, outdated results.
- `tests/e2e/e2e_lineart.py --synthetic`, with the backend and in static mode: open a card, move a slider, click a cameo, save PNG and SVG, phone width; added to `ci.yml`. `e2e_pwa.py`: the page opens offline.
- Same picture and settings in CPython and Pyodide: compared in `scripts/pyodide/smoke.py`.
- The picker must not change: `run_tests.py`, `npm run check`, `e2e_picker.py`, `e2e_detect.py`, `e2e_bleed.py`; `regression.py check` (about 2 min), because `models.py` and `browser.py` change. Independent checks run in parallel where memory allows (5 GB in total here).
- By eye: contact sheet of all flat example cards after phases 2, 3 and 4; one page printed by the user.

## Outcome

- `card-straightener lineart`, `card-straightener art` and the page `lineart.html` (version 0.7.0). Reference: [docs/lineart.md](../lineart.md).
- One Python implementation for the command, the backend and the browser. With the small models both draw the same (100 % of the ink), with `click` 95–97 %, because of 8-bit rounding.
- No new OpenCV module was needed.
- Checks: 245 Python tests, 111 web tests, `e2e_lineart.py` 53 with the backend and 11 on the static build, `e2e_picker.py` 328, `e2e_detect.py` 79, `e2e_bleed.py` 17, `e2e_pwa.py` 21, `regression.py check` unchanged, `smoke.py` and `smoke_lineart.py`.
- Weak points: gaps where text covers the art; the subject outside the art window is found by itself on some cards only; cameos need a click.
- Not done: a printed page looked at by the user; the workflows with the new steps have not run on GitHub yet; pen brands (6b) wait for a decision.

**After the user tried the page** (2026-12-25):

- The picture was off centre with a scaled display (125 %): the canvas had no CSS size, so clicks were off as well. All checks had run at 100 %; the page's end-to-end check now runs at 125 %.
- The view stays where the user moved it when the step changes.
- The full card is the default (`window`: none, `"art"`, or a frame); `content` is gone, *Only the subject* is a setting of its own. On the full card the subject is still searched in the art window, at the size that window has when drawn alone; otherwise the mask missed half of it on 2 of 6 cards.
- Undo and redo with symbols and history, and the minimap, are the picker's, moved to shared code. Swipes on a trackpad and two fingers on a screen move the picture. A mouse wheel at 125 % is no longer taken for a trackpad swipe, in the picker as well.
- Colour by numbers has no filled parts any more: small areas that stand out have their number beside them, narrower ones than about 1 mm in print join a neighbour.
