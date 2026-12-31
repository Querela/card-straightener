# Plan 49: shading, and an analysis mode in line art

Prompt: [49-prompt.md](49-prompt.md). Status: **done** (2026-12-31, version 0.25.0), branch `plan/49-shading-analysis`. What came of it: [Outcome](#outcome).

**Resume here:** nothing left; what was put off is in [todo.md](todo.md#line-art-and-pens).

## Progress

- [x] 0 Branch, plan stored
- [x] 1 Mockup (1a) and trials (1b), then the user chooses
- [x] 2 Steps with ids, *Picture as shown*, mode switch, `view` in the records
- [x] 3 Shading
- [x] 4 Statistics and pipette
- [x] 5 Card layout
- [x] 6 Composition
- [x] 7 Guides
- [x] 8 Docs, version, outcome

## Context

Line art gives lines, flat colours and colour by numbers. The user also wants pictures that help to understand and colour a card: brightness in a few tones, hints where light and shadow go, the composition (planes, basic shapes, main lines, guides), the card's layout as flat areas, colour statistics like in photo software, and a colour pipette. What affects later steps belongs between the present steps; what is only looked at gets a work mode of its own. All of it can be saved.

## Decisions

| Question | Decision |
| --- | --- |
| Own app, or modes? | **Two work modes in the line art page: *Line art* (what is there today) and *Analysis*.** Both use the same open card, text removal, subject and colours, so that part is neither computed nor set twice. A separate app would repeat that chain. |
| What goes where? | Rule: it feeds a later step → a step of *Line art*. It is only looked at or saved → *Analysis*. So shading is a step in between, and composition, card layout, statistics and pipette are analysis. |
| Brightness map or black-and-white conversion? | Nearly the same thing. We use perceived lightness (Lab L), as plain grey values misjudge saturated colours. The difference comes afterwards: smoothing, a few tones, no small areas. Without tones it is simply the black-and-white picture. |
| Foreground / background | An optional depth model; which one, the trials decide (see [Depth models](#depth-models)). The starting point is Depth Anything V2 Small (27 MB, already used by the picker). Without it: the subject in front, the rest by brightness, and a note says so. |
| Vanishing lines | Main lines are detected; the trials found no convincing vanishing point. Guides are chosen by hand. |
| Settings: shared or separate per mode? | **What is true for the card is shared, what is a matter of taste is separate.** See [Settings in two modes](#settings-in-two-modes). |
| Is the mode kept in the library? | **Yes**, with each kept picture. See [Library and settings files](#library-and-settings-files). |
| Way of work | Main directory, branch `plan/49-shading-analysis`. First mockups of the page and trial pictures, then the user chooses. |

## What the user gets

A switch in the toolbar, `[Line art | Analysis]`. It changes the step strip, the side panel and what a click does. Card, zoom and the list of undo steps stay, and the page remembers the mode for the next visit. The switch is a new shared component (`createModeSwitch`), also shown in the component gallery (`components.html`), so other apps can use it.

### Mode *Line art*

**Steps:** 1 Card · 2 Text · 3 Subject · 4 Colours · 5 Lines · **6 Shading** · 7 Result · 8 Colour by numbers. Keys `1` to `8`.

**6 Shading** comes after the lines, because the base areas need what the lines enclose. It has two pictures, both also in the *View* menu:

- **Tones:** the picture in 2 to 8 greys, or continuous (the last position of the slider, *smooth*). *Greys from* (added after the user's look at phase 3, 2026-12-30): lightness, strong colours brighter, red, green or blue filter. Settings: number of tones, smallest area.
- **Light and shadow:** where an area is clearly lighter or darker than its own base colour. Optional: only computed when it is shown or used. Settings: strength; *On the colours:* calm ones from the lines, or as drawn, the flat colours. Built so that this changes only what lies below: the areas of light and shadow always come from what the lines enclose, as that was better on every trial card; *Show it as* light and dark areas or as hints (dots for light, hatching for shadow).

Later steps can use them; all of it is off by default, so present drawings stay the same:

- *Use the tones as colours*: *Colours and lines* and colour by numbers in greys.
- *Show light and shadow* (steps 7 and 8, a switch each): areas or hints on *Colours and lines*; on the numbers page, hints where to use a white pen or a second layer.

### Mode *Analysis*

**The strip shows pictures to choose from**, not steps in an order. Keys `1` to `6`.

| Picture | Shows | Settings |
| --- | --- | --- |
| Card | the card as it is, for pipette and statistics | *Part of the card*, the same setting as in step 1: full card, art window, or a frame set by hand if the window is recognised wrongly |
| Card layout | border, art, texts, icons and stamps as flat areas, one colour per kind | names on / off |
| Tones | the same kind of picture as in step 6, with settings of its own | number of tones, smallest area; *Use in line art* |
| Planes | 3 to 5 simplified areas, light = far, dark = near, the subject as a silhouette | number of planes, simplify |
| Basic shapes | ellipse, box or triangle, whichever fits the subject and the large areas best | simplify; *Shapes from*: planes (few, default) or lines (more parts); *Polygons* (off) |
| Main lines | the longest lines of the drawing and the borders of the planes | number (8), smoothness, shortest line |

**Sliders as in the other mode:** every picture works at once with sensible defaults, and its settings are sliders and choices in the same style (label, value, `↺` back to the default, help, undo). The tab *Settings* has one foldable group per picture, all below each other, as in *Line art*; a click on a picture of the strip opens its group and scrolls to it. Beside it are the tabs *Statistics* and *Colours* (the pipette). For *Planes* these are:

| Setting | Default | Effect |
| --- | --- | --- |
| Number of planes | 4 | 2 to 6 |
| Simplify | 50 % | 0: the exact outlines, 100: a few large shapes |
| Smallest area | from the trials | smaller areas join a neighbour |
| Depth or brightness | from the trials | what sorts the areas: only depth, only brightness, or a mix; without the model only brightness |
| Subject apart | on | the subject is always one silhouette of its own |

Wrong planes can be corrected through the subject marks of step 3. Moving a single area to another plane by hand is left for later. The final defaults are chosen in the trials.

#### Settings in two modes

| Settings | Between the modes | Why |
| --- | --- | --- |
| Part of the card, text removal, subject and its marks (steps 1 to 3) | shared | They say what is on the card. Correcting the subject twice would be a nuisance. |
| Tones | separate, with a button | Trying things in *Analysis* must not change a drawing unnoticed. |
| Colours, light and shadow, lines, widths, numbers | only *Line art* | *Planes* and *Basic shapes* use fixed colour settings and their own *Smallest area*, so step 4 does not change them. |
| Planes, shapes, main lines, pipette, statistics, guides | only *Analysis*; guides are drawn over the pictures of both modes | |

To reuse a good value there is a button beside *Tones*: ***Use in line art*** in *Analysis*, ***Take from Analysis*** in step 6. It copies the values once, is one undo step, and only shows while the values differ. Undoing a change that was made in the other mode switches to that mode, so one sees what changed.

**Pipette:** a click picks the colour at that place. The combo button *Click ▾* in the toolbar (`K`), the same as in *Line art*, has *Pick a colour* and *Off* here; with *Off* there is no loupe, and a click only chooses markers. The choice is kept for the next visit.

**The frame comes before the pipette** (user, 2026-12-30): while the part of the card is being set, the pipette is off, so that placing or dragging the frame never picks a colour.

- This is the case while the picture *Card* and the tab *Settings* are shown and the part is *set by hand* or *the art window*, whose frame can be dragged too. Choosing *set by hand* leads there.
- Meanwhile the frame has its handles, there is no loupe, a click picks nothing, *Click* is greyed out and says why, and the status bar says *Drag the frame*.
- The tabs *Colours* and *Statistics*, or another picture, end it: the frame stays as a thin line without handles, and the pipette works again as chosen in *Click*. So colours can also be picked with a frame set by hand.


- A loupe beside the pointer shows the enlarged pixels and the sampled area. On a touch screen it sits above the finger while dragging.
- A slider sets the sampled area, from 1 px to a large circle. Its colour is the average, mixed as light, so print dots and noise do not make it too dark. If the area holds clearly different colours, the panel says so and shows them, because the average is then a colour that is not there.
- The colour comes from the opened card, not from the simplified picture on the stage; a switch changes that.
- The tab *Colours* shows hex, RGB, HSL and lightness, the colour's name, and an enlarged preview of the sampled area with its circle.
- *Compare with*: a palette of pens, colour names, or nothing. It is the same list as the legend of colour by numbers (`paletteOptions`), with *load a palette…*, and the same window behind *Show the palette…*, whose ticks (pens that somebody has) count here too. The choice is separate from the legend's, as it is a matter of taste. With one, the five closest are listed with a match in per cent: 100 − 5 × the colour difference (CIEDE2000), so 100 % is the same, 55 % the limit from which the legend calls a pen a poor match, 0 % a difference of 20 or more. The number of the difference is in the tooltip.
- *Same colour on the picture*: darkens everything else, with a slider for the tolerance and the share of the card.
- Markers on the picture all have the same size. The chosen one, and one under the pointer, also show the sampled area as a dotted circle; hovering shows number, colour, size and closest pen. *Click on a marker*: selects it, or picks a new colour, to sample close to another one.

**Strip of picked colours:** at the top of *Statistics* and *Colours*, fixed while scrolling, and only there from two colours on. A click or the arrow keys choose one, and hovering shows it for a moment, in the diagrams and on the picture. So one can go through all colours without changing the tab. A pick while *Statistics* is open stays there. In *Statistics* a second click on the chosen colour, in the strip or on its marker, takes the choice away, and with it all marks in the diagrams.

**Statistics:** brightness histogram with the shares of dark / middle / light, red / green / blue curves, hues as a ring, main colours. Their list has headings: *on the card* (the colour with its hex code), *closest pen* or *closest name* (its colour, name and match; left out if *Compare with* is *nothing*), and *share*. Pointing at a main colour, or a click to keep it, darkens everything on the card that was not counted for it, and marks it in the diagrams above, like a picked colour. Only one colour is chosen at a time: a main colour takes the place of a picked one and the other way round, and pointing only shows it for a moment; the picked colours stay faintly marked meanwhile. This needs no tolerance; the slider stays with *Same colour on the picture* in the tab *Colours*. For the full card or the drawn part. **Transparency:** if the picture has any, a line says how much of it is clear and how much partly clear, as the corners of many scans are. Clear pixels do not count in the diagrams, partly clear ones by their share; without transparency the line is left out. The chosen colour is marked strongly in all diagrams, the others faintly. Each main colour has the numbers of the picked colours that are closest to it.

**Fringes and specks:** edges are smoothed and pictures compressed, so many colours also appear as thin lines around lettering and shapes, which misleads. *Leave out fringes* (on by default) and *Smallest area* clean what is highlighted on the card, for the main colours and for *Same colour on the picture*: first the parts thinner than 2 px go, also where they hang on a larger piece, then connected pieces below the smallest area (12 px on a scan of 245 px width). A line says how much is shown and how much was left out. The diagrams and shares still count every pixel. The share in the list and the highlighted pixels must come from the same count (the mockup estimates the shares from every seventh pixel, so 8.2 % and 8.8 % differ there). On small scans the outlines of large lettering are 2 px thick and stay until the smallest area is raised. Compared on three cards (2026-12-30): the area alone keeps long lines of 1 px, and 3 px takes away real shapes. The limits have to grow with the size of the picture, see [below](#limits-for-fringes-on-scans-of-different-size). Tolerance is something else, namely how similar a colour has to be, and stays with the picked colours.

#### Limits for fringes on scans of different size

The mockup has fixed limits in px of the card, chosen on scans of 245 px width. The app needs limits that mean the same on every scan (agreed with the user, 2026-12-30). Statistics and highlighting use the card as opened, not the working size of line art, so they do not get this for free.

| Limit | Rule | Why |
| --- | --- | --- |
| *Smallest area* | a share of the picture, default about 0.014 % (12 px at 245 px width, about 108 px at 734 px). The slider sets the share and shows the px of the open card beside it | the same slider value then means the same on every scan |
| Thickness | at least 2 px, growing more slowly than the picture; the rule comes from the test below | smoothed edges are often 1 to 2 px wide at any resolution, while enlarged or blurry scans have wider ones. In full proportion it would be 6 px at 734 px width and could take away fine details that only a large scan shows |

**Test before the defaults are fixed:**

- Cards: three or more large scans (the 660 px ones in `examples/`, and cards straightened from photos at about 1000 to 1500 px width), each also reduced to 245 px, so the same card is compared at two sizes. Also a small scan enlarged to 734 px, and one saved with strong JPEG compression.
- Compare no growth, slow growth (for example with the square root of the width) and full proportion, for the main colours, on a contact sheet in `lab/lineart-eval/`. Judge by eye: fringes gone, eyes, thin lettering and outlines kept.
- Measure: the share left out per main colour should be similar for both sizes of the same card.
- Unit tests in `color-stats`: a drawn picture with a shape, a fringe and a speck, at 245 and 734 px width, keeps the shape and loses the other two in both; the default at 245 px stays 2 px and 12 px.
- Then update the section *Fringes and specks* in [lineart-methods.md](../lineart-methods.md).

**As built** (2026-12-30), where it differs from the above:

- The slider of the sampled area reaches a quarter of the card's width, in growing steps, because a fixed 61 px is large on a small scan and small on a large one.
- For a dark colour the rest of the card goes light instead of dark: highlighted black could not be told from darkened pixels.
- The slider of the sampled area is for the chosen colour, or for the next ones if none is chosen; `Shift` + wheel is for the next ones, and over the marker of the chosen colour for that one. First both changed the chosen colour, too, which was confusing (user, 2026-12-30). A second click or *Deselect* chooses none.
- *Statistics* also lists the picked colours in rows like the main colours: pointing at one highlights it on the card, a click keeps it (user, 2026-12-30). A colour that was just picked is not highlighted, as the darkened card would be in the way of the next pick.
- Removing picked colours can be undone in the message, as they are no part of the undo steps.
- The red, green and blue curves also differ in lightness and line style, as red and green of the same lightness look alike to many people.
- *Card layout* is in `skeleton.py` (`LineartResult.skeleton`), with small print apart from the other texts. It always shows the full card. Its settings are *Names* (`study_names`) and the hidden kinds (`study_hidden`): pointing at a kind in the legend highlights it, a click hides it (user, 2026-12-30).
- The undo list has an icon per kind of control (slider, switch on and off, list), not one for all settings, and *remove a mark* no longer has the plus of adding one. Compared in `lab/lineart-eval/undo_icons.mjs`.
- *Composition* works on what the drawing has already computed, cut to the art window, so only the depth model comes on top (about 1.3 s on the backend, the pictures 1 s). Its flat colours and lines have the defaults of the drawing, whatever is set there. Full art cards are cut to the inside of the border, and what the card layout knows as text or icons is left out.
- The strip of *Analysis* shows the composition too, so the depth model runs when that mode is opened, not only with the first of its pictures; empty pictures in the strip looked broken.
- *Basic shapes* has *Smallest shape* instead of *Simplify*, as the shapes are simple already. The drawing's record does not name the depth model, only that of *Analysis*.
- The colour names and the CIEDE2000 distance have copies in JavaScript (`lib/color-names.js`, `lib/color-stats.js`); `tests/fixtures/colors.json` and two Python tests keep them equal.
- Fringes: the thickness grows with the square root of the width, see [lineart-methods.md](../lineart-methods.md#fringes-and-specks).

**Guides** over any picture: thirds, golden spiral, diagonals, triangle, centre cross. One combo button *Mirror ▾* turns them: a click takes the next of *Off*, *Left–right*, *Top–bottom* and *Both*, `▾` lists them. It only offers what changes the chosen guide: all four for the spiral, *Off* and *Top–bottom* for the triangle (its tip is in the middle). For thirds, diagonals, the cross and without a guide it is greyed out. They refer to the art window or the chosen frame.

**As built** (2026-12-31): the guides are in a checklist behind the eye, several at once, instead of a button of their own, as `H` hides all that lies over the picture. *Mirror* is not there without a guide; it turns only the guide switched on last, and each keeps its own mirroring, so that they can be combined (user, 2026-12-31). The guides and their mirroring are also restored for another card. Other saved pictures than *Picture as shown* have none. 18 guides instead of 5, in three groups, after four overviews of composition from the user; what these show besides is a mirrored guide (V, harmonious triangles) or has no fixed lines (focal mass, negative space).

### Saving, in both modes

An entry for each new picture (PNG; card layout also SVG), and ***Picture as shown***: whatever is on the stage, with own layers and guides. Today only the result, *Colours and lines* and the numbers can be saved. In *Analysis* also the statistics as JSON, and the picked colours:

- **Picked colours, PNG:** a colour card with number, colour, hex, name, the preview of the sampled area, and the closest colour of the palette with its match if one is chosen.
- **Picked colours, JSON:** the same as data, together with the settings. Open or drop the file and the colours are back on their card. For another card they are left out, as they belong to places on the picture.
- **Library:** the library keeps pictures, so it gets the colour card, as a kind of its own (*picked colours*) with its own versions. Opening it in line art opens the card in *Analysis*, tab *Colours*, with all picks.

### Library and settings files

At present a kept result has its settings and a `kind` (drawing, colours, numbers), but nothing about a mode.

- **Library:** the new pictures become kinds of their own (tones, light and shadow, card layout, planes, shapes, main lines, picked colours), so each has its own versions beside the drawing. The kind says the mode: a kept *Planes* opens in *Analysis* with *Planes* on the stage, a drawing in *Line art*. Results kept before this have no new kind and open in *Line art*.
- **What else is kept:** the settings of both modes, and in a new part `view` of the record the mode, the shown picture, the guides, the picked colours and the size of the sampled area. The guides belong to the comparison with the kept version, because they change the picture; the picked colours do so only for the kind *picked colours*. Leaving the page asks first if there are picked colours that are not kept.
- **Settings file** (*Save: Settings*): the same content. For the same card everything is restored. For another card only the settings and guides are, and the mode stays as it is; the picked colours are left out like the marks, with the same message as today.
- **Pictures with own layers** (*Picture as shown*) are only saved as a file, not kept in the library, since they cannot be made again from the settings.

## Depth models

Are there models for paintings? Yes, but none found is both made for art and small and free enough to ship (searched 2026-12-30; sizes and licences partly from third parties, to be checked before use).

| Model | Made for | Size, licence | Verdict |
| --- | --- | --- | --- |
| [Depth Anything V2 Small](https://arxiv.org/pdf/2406.09414) | general pictures | 27 MB (8 bit), Apache-2.0 | **chosen**: best of the three tried, already here, runs in the browser |
| Depth Anything 3 Small | general pictures | 105 MB | tried, worse; files stay in `.models/` for now |
| [MoGe-2 ViT-S](https://huggingface.co/microsoft/moge-2-vits-normal) | general pictures; also gives surface directions, which might help light and shadow | 141 MB, 44 MB with 8 bits (both exported here with `export_moge.py`, as the authors have withdrawn their ONNX file); code MIT, weights CC BY-NC-SA 4.0 | tried, worse, slow, much memory; not included. The licence alone would not rule it out: it could be an optional download, marked as non-commercial |
| [layer-mapping](https://github.com/saranunt-0/layer-mapping) | landscapes and Impressionist paintings, on top of Depth Anything V2 Small | Apache-2.0, a proof of concept | look at it: try only if trained weights are published |
| [Illustrator's Depth](https://arxiv.org/abs/2511.17454) | illustrations: the order of the layers instead of distance, exactly what *Planes* needs | over 2 GB, research only (Adobe) | not usable: size and licence. Its idea counts: we need an order, not distances |
| [See-through](https://github.com/shitagaki-lab/see-through), its [depth model](https://huggingface.co/layerdifforg/seethroughv0.0.1_marigold) | layers of anime characters | diffusion model, 10 to 16 GB graphics memory for the whole tool, OpenRAIL++ | too large for this computer and the browser |
| [Comics Domain](https://arxiv.org/abs/2110.03575) | comics (2022) | code published, weights unclear | older basis (MiDaS); not tried |

Measured with `depth_compare.py` on the six cards. *In front*: how often a pixel of the subject is nearer than one of the surroundings (0.5 = guessing). It depends on our subject masks, which are not perfect.

| Model | File | Time per card | Extra peak memory | In front, mean |
| --- | --- | --- | --- | --- |
| Depth Anything V2 Small, 8 bit | 27 MB | 1.0 s | 167 MB | **0.75** |
| Depth Anything 3 Small | 105 MB | 1.9 s | 515 MB | 0.54 |
| MoGe-2 Small | 141 MB | 4.5 s | 1421 MB | 0.66 |
| MoGe-2 Small, 8 bit | 44 MB | 7.3 s | 678 MB | 0.64 |

**Rule for models** (user, 2026-12-30): models of about 150 MB may be tried, but are used only if clearly better, and then made smaller first (8 bits or similar). Otherwise their results are recorded here and they stay out of the normal release. What counts for now is the Python pipeline on a computer with less than 5 GB of memory and the offline build on GitHub Pages. A release with large models, or with models for a graphics card, may come later.

A small model trained here is possible later (goes to `todo.md`).

## Findings of the trials

Judged by eye on six cards, all scans of 245 px width. Scripts in [lab/lineart-eval/](../../lab/lineart-eval/): `depth_models.py`, `export_moge.py`, `depth_compare.py`, `study_cards.py`, `shading.py`, `composition.py`, `study_mockup.py`; the pictures go to `out/lineart-eval/` (not in git, they show card art).

| Part | Finding | Proposal |
| --- | --- | --- |
| Depth model | Depth Anything V2 Small sets the figure apart on 5 of 6 cards. Depth Anything 3 Small is blurred or wrong on most. MoGe-2 sees most cards as flat pictures; its surface directions are nearly empty except on SM8_EN_206, so they do not help light and shadow | keep V2 Small (the user agrees), no new download |
| Tones | 4 adapted steps read best. Even steps make dark cards nearly black (HGSS4). With 3, light subjects merge with a light background (ME02) | adapted, default 4 |
| Light and shadow | Adds little on today's flat colours, as these already contain the shading. Clear on base colours whose shading was joined away | show it on base colours; optional (user) |
| Its base areas | From the colours alone, tree trunks become white and eyes grey. With what the lines enclose they keep their colour | **shading comes after the lines:** 4 Colours, 5 Lines, 6 Shading, 7 Result, 8 Colour by numbers |
| Planes | Useful with a clear scene (ME02, EX6). A mix with 60 % depth is better than depth or brightness alone. The bushes in front of ME02 are recognised only in part | mix, 4 planes |
| Basic shapes | From the planes: good for the subject and compact areas, arbitrary for large backgrounds. From the lines: more parts, good on ME02 (head and body) and SM8, arbitrary on EX6, HGSS4 and TG17. Polygons fit angular things (tail, ears) but often look like splinters | from the planes by default; from the lines and polygons as settings; no shapes for large backgrounds |
| Main lines | The first try lacked the borders of the planes through a mistake in the script (it used an OpenCV module that is not installed and skipped them silently). With them: closed outlines of subject, glow and trees. 8 smooth lines are calm, 20 less smooth ones show more | keep, with sliders to adjust by eye (user) |
| Vanishing point | No convincing one: one card passed the threshold, with only 10 straight lines | only the guides, no automatic point, unless better pictures turn up |
| Full art cards | The boxes for text disturb planes, shapes and lines | leave the zones of the text boxes out |

## Choices after the mockup

Answers of the user (2026-12-30):

| Question | Choice |
| --- | --- |
| Arrangement | **B**: tabs *Settings*, *Statistics*, *Colours*; a floating pipette is difficult on a phone. The link between pipette and diagrams must not need a change of tabs, hence the strip of picked colours |
| Main lines | keep them for now: they hint at what the pipeline sees |
| Light and shadow | optional everywhere. Both bases are liked, today's flat colours and those from the lines, and so are the hints (dots and hatching), so all are settings |
| Wishes from art programs | nothing conclusive yet, may come later |

New wishes, included above and in the second mockup: closest colours of a palette in per cent, also for the main colours; preview of the sampled area; the same colour highlighted with a tolerance; details on the markers; settings in foldable groups; the picked colours beside the main colours. Overriding a wrongly recognised art window exists already (step 1, *set by hand*) and is shared with *Analysis*. After the second mockup: the strip only from two colours on, deselecting a colour in *Statistics*, mirroring on both axes, with one combo button and only where it changes something.

## Implementation

**Python**, in `src/card_straightener/`:

- `lineart/shading.py`, new. `tones()`: Lab L, `flatten.smooth`, levels, `flatten.merge_small`. `light()`: base areas from the flat colours joined with `planes.follow` at a low weight of lightness (a new parameter) and the subject as border; then the difference in lightness to the base. It needs the lines as well (`planes.planes`), so it comes after them; with the base *flat colours* it does not, but the order stays.
- `lineart/composition.py`, new. Depth from `depth.estimate_depth`, in the art window only (as `Lineart._subject_on_card` does, since the frame misleads the models); median depth per area, grouped into planes, outlines simplified. Shapes by best overlap. Main lines from `vector.trace_lines` and the borders of the planes.
- `skeleton.py`, new, next to `info.py`: the layout picture and SVG from `inspect(card).record()` and `boxes.boxes()`. Unknown cards show what is found, with a note.
- `lineart/options.py` (settings, limits), `steps.py` (cached steps; `run(…, composition=True)` like `colors`, because a model can only be requested during a run in the browser), `pictures.py` (names, SVG), `browser.py`.
- `models.py`: `depth` also for `lineart`, or the model that wins the trials. `scripts/build_offline.py`: its description there.
- `cli/lineart.py`: `--tones-image`, `--light-image`, `--composition`, `--layout-image` and the settings; new pictures in `--debug`. `cli/webapp.py`: the `composition` flag.

These functions take plain pictures and masks and know nothing about the page, so other apps can use them later.

**Web**, in `src/web/`:

- `lineart/settings.js`: steps get an `id`, which replaces the fixed numbers 6 and 7 in `app.js`, `panel.js` and `stepAfterChange`. Open groups are stored by `id`, old numbers are converted. Settings files use names and stay valid. The tones of *Analysis* are options of their own (`study_tones`, `study_tone_area`) with a cached step of their own, so switching modes computes nothing again.
- `lib/settings-record.js`, `lib/records.js`, `lib/library.js`, `lib/backup.js`: the new part `view`, each field checked when it is read; `handOn` and `openFile` in `app.js` use the kind. `docs/library.md` describes it. The format of the backup stays 2, as older versions drop unknown fields (to be confirmed by a test).
- `ui/components.js`, `ui/components.css`: `createModeSwitch`, with a section in `gallery/sections.js` (a test demands it) and an entry in the UI style guide on when a mode is right and when an app or a view. Works with keyboard and on a phone.
- `lineart/analysis/`, new: `mode.js` (strip, panel, what is shown), `pipette.js` (loupe, list), `charts.js`. So `app.js` only switches between the modes and does not grow much. Only what the shown picture needs is computed; the depth model runs when a composition picture is first opened.
- `lib/color-stats.js` (histograms, main colours, average of a circle) and `lineart/guides.js` (geometry): pure, tested without a browser. `stage.js` draws guides and markers. Closest pen and colour name use the same data as the legend; the CIEDE2000 distance gets a small port with a parity test against `pens.py`.
- Statistics and pipette read the opened picture in the page, so they work before anything is computed and without a backend. The art window becomes available once the layout is known.
- `detect/engine.js`, `detect/worker.js`, `detect/client.js`, `lib/storage.js`: pass the new flag on. New icons in `lineart/icons.js`; the shading pictures also in the *Layers* tab.

## Phases

Each ends with green tests, a commit, updated *Progress* and *Resume here* lines, and its section of [lineart-methods.md](../lineart-methods.md) brought from *trial* to *built* with the values that the app really uses.

0. Branch; store this plan as `docs/plans/49-shading-analysis.md` with `49-prompt.md` and a README row.
1. **Mockups and trials**, nothing in the app yet.
   - **1a. Clickable mockup** (one HTML page, with the components of the apps and a real card): the mode switch, the strip of *Analysis*, two or three arrangements of statistics and pipette (one tab with everything / separate tabs / pipette as a floating panel like the measuring one), and a loupe that works. The user's findings from art programs go in here.
   - **1b. Contact sheets** in `lab/lineart-eval/` for EX6_EN_63, HGSS4_EN_63, SM9_EN_53, ME02_EN_42, SWSH9_EN_TG17 and SM8_EN_206: tones (even or adapted steps, 3 / 4 / 6), light and shadow (base from flat colours or from the planes of the lines), composition without depth, with Depth Anything V2 Small, Depth Anything 3 Small and MoGe-2 ViT-S, shapes and main lines, the hints on a numbers page.
   - **Stop: the user chooses.** The plan is updated; what does not work is dropped or goes to `todo.md`.
2. Steps with ids, *Picture as shown*, the mode switch with *Card* as the first picture of *Analysis*, the part `view` in the records.
3. Shading: tones, light and shadow, their use in steps 7 and 8, CLI.
4. Statistics and pipette, with the [limits for fringes](#limits-for-fringes-on-scans-of-different-size) checked on small and large scans.
5. Card layout.
6. Composition with the depth model, on the backend and in the browser.
7. Guides.
8. Docs (`docs/lineart.md`, README, UI style guide with the modes, help text per mode), `todo.md`, minor version, outcome section. Then ask how to merge.

After phases 3 and 4 the most useful parts are done, and the work can pause there.

## Not included

Now in [todo.md](todo.md#line-art-and-pens): hatching of shadows in the line drawing, thinner lines for distant planes, pipette and statistics in other apps, the layout picture in `info`, comparing two cards, moving single areas to another plane by hand, a depth model of our own for drawings, a release with large models or models for a graphics card.

## Risks

- The two general depth models may misread flat drawings; no source found tests them on such pictures, so only phase 1 can tell. Fallback: subject and brightness, and the slider between depth and brightness.
- Light and shadow can confuse a pattern (stripes, spots) with shading. The strength slider helps, but does not solve it.
- Two modes make the page more complex. The mockup has to show that one always sees which mode is on and that marks and pipette do not get mixed up.

## Verification

- Python: tones on a synthetic gradient (number of levels, order, no small areas); light on a shaded ball; planes on layers with a known depth and a faked model; layout boxes against `inspect`. Default options give a bit-identical drawing to before (`test_lineart.py`).
- Parity of the settings (`test_lineart_page.py`), and the run that stops for `depth` (`test_lineart_browser.py`).
- Web: `color-stats` (known pictures, average of a circle at the border of the card, mixed areas), `guides`, `stepAfterChange`, conversion of stored groups.
- `e2e_gallery.py`: the mode switch.
- `e2e_library.py` and the unit tests of records and backup: a kept *Planes* opens in *Analysis* and a drawing in *Line art*, also after a backup and restore; old records open as before; wrong values in `view` are dropped.
- `e2e_lineart.py`: switching modes keeps card and shared settings, tones stay separate until the button copies them, undo across modes, every new view, saving each file and *Picture as shown*, keys, pipette (exact colour of a synthetic card, size slider, list, touch), that a click in *Analysis* sets no mark, that clicking and dragging pick no colour while the frame is being set and do again in the tab *Colours*, where dragging does not move the frame, guides, phone layout; also in a clean clone without `.models/`.
- While working `uv run scripts/run_tests.py --since HEAD`, at the end the complete run; `--resume --wait 2h` if memory is short.
- By eye: the six cards in the page, on the backend and once in the browser.

## Outcome

Line art has a second mode, *Analysis*, and a new step *Shading*. With default settings the drawings are the same as before, bit by bit.

| Part | Result |
| --- | --- |
| Shading | Tones and light and shadow, on request also as colours and hints in colour by numbers |
| Statistics and pipette | Computed in the page alone, without a backend; picked colours are kept in the library and as a colour card |
| Card layout | Flat areas by kind, which can be highlighted and hidden |
| Composition | Planes, basic shapes, main lines. Good with a clear subject in a clear scene; the subject has to be found well |
| Depth model | Depth Anything V2 Small, which the picker already had. The larger ones were not better on drawings |
| Guides | 18, over every picture, several at once, each mirrored for itself |

**Learned:**

- A model made for photos often takes a drawing for flat. For planes the order of the areas counts, and the subject gives most of it.
- Automatic composition gives suggestions. That is why everything has sliders with a sensible start, and the guides do not claim to fit.
- Limits in px meant something else on every scan. Those of the statistics and the composition now grow with the picture.

How to use it: [lineart.md](../lineart.md). How the pictures are made: [lineart-methods.md](../lineart-methods.md). Next: named presets for the settings, planned as plan 50 ([todo.md](todo.md#all-apps)).
