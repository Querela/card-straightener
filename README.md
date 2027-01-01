# Card Straightener

Extract a Pokémon card from a photo and turn it into a flat, scan-like image: perspective, tilt, rotation and slight bending are corrected. Everything runs on-device (OpenCV; optional small ONNX models stored in `.models/`).

It is a [uv](https://docs.astral.sh/uv/) project: `uv run card-straightener …` installs the dependencies (pinned in `uv.lock`) into `.venv/` on the first run. Title OCR needs the `ocr` extra once: `uv sync --extra ocr`.

Documentation:
- How `src/`, `lab/`, the data files and the models belong together, and what to make again after a change: [docs/modules.md](docs/modules.md)
- How the extraction works: [docs/extraction-methods.md](docs/extraction-methods.md) (overview, how the steps and the picker fit together), [docs/approach.md](docs/approach.md) (every step in detail)
- how the card outline is described by points, curves and a mesh: [docs/outline.md](docs/outline.md)
- what covers the card (occlusion mask): [docs/occlusion.md](docs/occlusion.md)
- line art: [docs/lineart.md](docs/lineart.md) (use), [docs/lineart-methods.md](docs/lineart-methods.md) (how colours, lines, planes, tones and the rest are made)
- running the detection in the browser or in Java (Pyodide, a JS port, WebAssembly): [docs/porting.md](docs/porting.md).
- conventions, the feedback behind them and how to reuse them in other web apps: [docs/ui-style-guide.md](docs/ui-style-guide.md) (interface), [docs/code-style-guide.md](docs/code-style-guide.md) (code).
- publishing the trained models and the card list: [docs/publishing-models.md](docs/publishing-models.md); training and updating them: [lab/training/README.md](lab/training/README.md).
- Claude implementation plans, in order: [docs/plans/](docs/plans/README.md).

## Quick start

```bash
# extract every image in a folder (official reference scans listed in links.jsonl are skipped)
uv run card-straightener extract examples --links examples/links.jsonl --skip-official -o out/cards

# one image, 20 px margin, transparent background and rounded corners (PNG)
uv run card-straightener extract examples/image03.avif --margin 20 --transparent

# official cards only: the known card designs help to find the outline (not for custom or painted cards)
uv run card-straightener extract my-photos --official

# with the debug grid (one row of intermediate steps per image, plus out/debug/overview.jpg)
uv run card-straightener extract examples --skip-official --links examples/links.jsonl --debug
```

Optional models (checksums are verified):

```bash
# title OCR + layout classification (~16 MB)
uv run card-straightener models ocr

# depth map: extra outline evidence with --depth (~27 MB, ~0.7 s per image), planes of the composition in line art
uv run card-straightener models depth

# card finder for --card-model (~5.7 MB, ~0.3 s per image)
uv run card-straightener models finder

# card info: which card it is, for info --identity (~17 MB together)
uv run card-straightener models identity print

# TEED edge detector for --edge-model (~0.25 MB, ~0.5 s per image)
uv run card-straightener models edges
# line art: main subject (5 MB), objects at marked points (14 MB), drawn figures (176 MB, briefly needs 1 GB of memory)
uv run card-straightener models subject click figure
# line art: smooth enlargement of small scans (3 MB), another line source (9 MB)
uv run card-straightener models upscale drawing
```

## Commands

`uv run card-straightener <command>` (or `card-straightener <command>` in the activated `.venv`, or `python -m card_straightener <command>`):

| Command | Purpose |
| --- | --- |
| `extract` | Detect, rectify and export cards; warnings, `manifest.jsonl`, debug grids. |
| `webapp` | Serve the web apps (`src/web/`: corner picker, print bleed, line art, card info), with detection hints, debug layers and saving to `data/annotations.jsonl` for the picker, and checked boxes of the card info page to `data/info-boxes.jsonl` (`--info-boxes`). Called `picker` before 0.9.0. |
| `bleed` | Add a print bleed to flat card images: squared corners and generated image beyond the cut line ([docs/bleed.md](docs/bleed.md)). |
| `art` | Cut the art out of flat card images; the art window comes from the recognised card layout ([lab/layouts](lab/layouts/README.md)). |
| `lineart` | Turn flat card images into line art to colour in, with presets and single settings; also a picture in flat colours with the lines (`--colors-image`), the card layout as flat areas (`--layout-image`), colour by numbers with a legend (`--numbers`; `--painted` colours it in, `--no-numbered` leaves the numbers out, `--join-colors` gives both larger areas that follow the drawing), the picture in a few greys (`--tones-image`), light and shadow (`--light-image`), planes, basic shapes and main lines of the art (`--composition`), and the drawing, the colours and the numbers as SVG (`--svg`). `--remove-stamps` fills the set logos and the anniversary Pikachu of promo cards; `--mark` adds a cameo to the subject or removes any other object. Details: [docs/lineart.md](docs/lineart.md). |
| `title` | OCR of title, HP, collector number and illustrator from extracted cards. |
| `models` | Download the optional ONNX models into `.models/`. |
| `find-images` | Find (and download) listing images from eBay pages, other pages or saved HTML. |
| `feedback` | Record your verdict on a result (`add`, `list`) and re-check rated images after code changes (`check`). |
| `synth` | Render synthetic photos from official scans with ground-truth corners (and occluder masks). |

Developer scripts, run with `uv run scripts/<name>.py`:

| Script | Purpose |
| --- | --- |
| `scripts/info_boxes.py` | Compare what `info` recognises with the boxes checked on the card info page (`check`). |
| `scripts/official.py` | Is the design of official cards recognised after `extract`? Compares `info` with TCGdex on private photos ([lab/miror](lab/miror/README.md)). |
| `scripts/regression.py` | Store the outline of results you confirmed as good (`record`) and fail when a code change moves any of them (`check`). |
| `scripts/cards.py` | Card count per example photo against the tags in `examples/links.jsonl` (`multiple` + `number`, else 1): extra cards on single-card photos (must stay 0) and cards found on multi-card photos, compared with the previous run (`data/cards/`). |
| `scripts/benchmark.py` | Corner accuracy on synthetic scenes and annotated photos, compared with the previous run; `--occlusion` also scores the occlusion mask (synthetic masks, and real photos against the hand-painted `examples/<stem>.occlusion.png` / `.cards.png`). Real photos are also scored per annotated card (every found card paired with an annotation by overlap; missed and extra cards counted, plan 23); `--recall` prints whether each annotated card's outline was among the candidates at all (best IoU, rank, score), `--recall-images DIR` draws it. |
| `scripts/ablation.py` | Contribution and cost of each pipeline step: error, edge residual and time with each step switched off, plus every annotated card of the real photos (found share, per-card error; [plan 25](docs/plans/25-ablation-cards.md)) and the masked pass as a variant ([docs/ablation.md](docs/ablation.md)). |
| `scripts/run_tests.py` | Run the lint (`ruff check`, configured in `pyproject.toml`), the test suites, the types of the web code and the list of unused code, side by side as far as memory allows. `--changed` or `--since REF`: only what the changes can affect; `--browser`: with the browser checks; `--resume`: what the last run left open; `--list`: only show it. Options of pytest (`-k bleed`) run the Python tests in one process instead. The parts and the rules for `--changed` are in `scripts/test_parts.py`. |
| `scripts/measure_tests.py` | Measure what each part of the tests needs (time, processor, memory, threads) into `tests/resources.json` (`measure [names]`, about 13 minutes for all; Linux only) and list it (`show --by memory_mb`). Tells `run_tests.py` which parts may run side by side on a small computer. |

Every command and script has `--help` with examples.

## Main options of `card-straightener extract`

- `--width 750` output card width; the height follows 63:88 (750 × 1048).
- `--margin N` add N px around the card, filled with the photo's surroundings (or transparent with `--transparent`).
- `--transparent` PNG with alpha outside the card's rounded corners.
- `--dewarp auto|on|off` correct bent card edges (auto: only noticeable, well-supported bends).
- `--align auto|edges|content` level the card outline (`edges`) or the printed layout (`content`, for cards whose print is not square to the cut, common on metal or proxy cards); `auto` levels the layout only when it is clearly and consistently skewed.
- `--rotate 0|90|180|270` rotate the result (e.g. landscape cards).
- `--flat auto|yes|no` treat the input as an already-cropped scan (auto: card ratio and transparent or uniformly filled corners; a white border on white corners is not recognised, use `yes`).
- `--ratio-tolerance 0.04` warn when the measured ratio deviates more than this from 63:88.
- `--depth` use a depth map as extra outline evidence (helps a dark border on a dark background; needs the depth model, adds ~0.7 s).
- `--debug`, `--debug-dir`, `--json`. The debug grid starts with a *fit check*: the photo with the extracted card area whitened (70 %) and the rest tinted red, so missed card border or included background stands out. Tile 1c and `outline_points.jpg` show the outline as key points, the measured edge thinned by Douglas–Peucker, Bézier segments and a triangle mesh ([docs/outline.md](docs/outline.md)); where the measured edge leaves the outline, the detection is worth a look. `edge_grid.jpg` zooms into the de-bent card at the corners and at ¼, ½ and ¾ of each side, with a numbered 5 px grid relative to the output outline (+ = outward). Use it to report where the real edge is, e.g. "BR: bottom −12, right −2". The picker's *Edges* tab shows the same tiles live. With several cards (or `--masked-pass always`), `cards.jpg` shows the cards in their colours, the area masked for each card filled, and labels saying where each card was found (strict pass or masked round) and in which rounds it was masked, with the rounds summed up at the top; the picker's *cards* layer is the same drawing. `steps.jpg` shows the steps that adjust the outline on the straightened card, each as the step saw it and with the reason when it changed nothing: border snap (with the edge strength across each side as plots), levelling by the print, corner anchor, plus the clipped highlights (glare) and why the candidate was chosen over others.
- `--stress` add a bend-stress heat map to the debug grid (how far each part of the card is displaced by bending; implies `--debug`).
- `--occlusion` mark what covers the card (fingers, stands, another card): writes `<name>_occlusion.png` if something is found (white = covered, aligned with the card image), an `occluded` note with the regions in the manifest, and with `--debug` tile 1d and `occlusion.png` (photo coordinates). Diagnostic only; better with `--depth`. Clear acrylic stands are found from their edges where their hooks and lip show ([docs/occlusion.md](docs/occlusion.md)).
- `--edge-model` (implies `--occlusion`) checks the occlusion's edge crossings with a learned edge detector (TEED, ~0.5 s) and then also keeps small edge shapes such as a stand's hooks; clear stands are in practice found only with it.
- `--card-model`: a small network finds the cards in the photo (needs the model `finder`, adds ~0.3 s). It helps where the edges mislead: overlapping cards, cards in frames, sleeves or binder pages. An outline of ours that is about the same is kept, and the edges of a new one are still searched in the photo ([docs/approach.md](docs/approach.md), section 1). Works for custom cards too, and together with `--official`.
- `--official`: for photos of official cards only. Compares the outline with the known card designs and chooses or moves it where the print fits clearly better, about 1 to 2 s per card ([docs/approach.md](docs/approach.md), section 1). Useful for glare, sleeves, cards on top of others and photos cut close to the card. Without it nothing changes.
- Several cards in one photo ([docs/plans/20-multi-card.md](docs/plans/20-multi-card.md)): the cards are numbered by rank, 1 is the one extracted by default (the best outlined card), then by score; the warning `multiple_cards` says how many were found. `--card N` extracts card N instead, `--at X,Y` the card at that point (photo px; also cards the list leaves out, e.g. partly hidden ones), `--cards all|N` every card or the first N (card 1 as `<name>.<ext>`, others as `<name>-<rank>.<ext>`, one manifest row each with `card` and the `cards` list). `--single` is the forced single card mode: no card list and no warning; card 1 is the same either way. `--masked-pass auto|always|off` ([plan 21](docs/plans/21-masked-pass.md)): with two or more cards found, the found cards are masked out and the candidates generated again, accepted with looser gates (auto, the default); `always` does it after one card too (~0.3–1 s), `off` never.
- `--picks FILE` render given outlines instead of detecting them, `--compare FILE` compare the detection with reference outlines, `--results FILE` take the detected side of the comparison from an earlier manifest; see [Given outlines and comparison](#given-outlines-and-comparison).

## Given outlines and comparison

`card-straightener extract` reads card outlines from a picker download (*Save: JSON*, one JSON object), a JSON array, or JSON Lines such as `data/annotations.jsonl` and an earlier run's `manifest.jsonl`. Each record gives the quad and, if present, the bend (`bend`) and the corner radius (`radius_ratio`); manifests record both since plan 10. Images are matched by content (sha256), path or a unique file name; without image inputs, the records' own paths are used. A photo can have several cards ([plan 22](docs/plans/22-multi-annotations.md)): each record carries its `card` (annotations: a number local to the photo, in saving order; manifests: the pipeline's rank; none means card 1). When a card has several records (manifests are appended to), the last one counts. `--picks` renders every card of a photo (card 1 as `<name>.<ext>`, the others as `<name>-<card>.<ext>`); `--compare` compares each detected card (with `--cards all`: every one) with the reference card it overlaps most, and `compare.jsonl` names both (`card`, `reference_card`). `scripts/benchmark.py` and `scripts/ablation.py` score the detected card against the reference card it overlaps most; both also score every annotated card (see the scripts table).

```bash
# render a hand-picked outline, without detection (all output options work: --width, --margin, --transparent, --debug)
uv run card-straightener extract --picks image10_corners.json
# re-render an earlier run at another size, without detecting again
uv run card-straightener extract --picks out/manifest.jsonl --width 1500 -o out/large
# compare the detection with the reference annotations
uv run card-straightener extract examples --compare data/annotations.jsonl
# the same comparison for an earlier run, in seconds (nothing is detected)
uv run card-straightener extract --compare data/annotations.jsonl --results out/manifest.jsonl
```

- **`--picks`**: the given outline replaces detection, border snap, alignment and the corner anchor; the bend is rescaled to `--width`. The manifest's `detector` is `given`, and an info warning names the record. If the record was made on an image of another size (e.g. a photo whose EXIF rotation the browser applied differently), the image fails with both sizes named. The corner order already holds any earlier rotation; `--rotate` adds to it.
- **`--compare`**: per image, one line on stderr and one row in `OUTPUT/compare.jsonl`: the corner distances in px after the best relabelling (`corners_px`, `corners_max_px`) and `corner_error` (as in `benchmark.py`), the outline deviation both ways (`outline_max_px`, `outline_mean_px`, and where: `at`, `at_xy`), the IoU of the filled outlines, and the area only in the detected outline (`only_pipeline_px`/`_pct`, background taken in) or only in the reference (`only_reference_px`/`_pct`, card cut off). A closing summary gives the median and the worst image. With a fresh run, the manifest row gets the same metrics under `compare`. Only images with a reference are processed.
- **Diff mask** `OUTPUT/<name>_diff.png`, in photo coordinates: 255 = only in the detected outline, 128 = only in the reference, 0 = in both or neither.
- **Overlay** `DEBUG_DIR/<name>/compare.jpg`: the dimmed photo, red where only the detected outline covers it, cyan where only the reference does, both outlines, and enlarged crops of the 4 corners and of the point of largest deviation.
- A plain-quad reference (no bend) against a bent detection shows the bend as the difference: on the current annotations, image10 differs by 22 px at the bottom right although its corners agree within 4 px.

## Manual corner picker (`src/web/`)

A browser tool for marking a card by hand when the detector fails, or for creating and correcting reference corners. 

Click twice on each edge of the card (top, right, bottom, left); each edge becomes an extended line, and the corners are where the lines meet, so rounded or hidden corners do not matter.

Design: [docs/plans/02-picker.md](docs/plans/02-picker.md).

```bash
# http://127.0.0.1:8765 (home screen; the picker is picker.html), images from examples/
uv run card-straightener webapp

# also reachable from a phone in the same network
uv run card-straightener webapp --host 0.0.0.0

# keep pictures opened in the browser (needed to annotate them)
uv run card-straightener webapp --uploads data/uploads

# add the occlusion mask as a layer (on top of fit)
uv run card-straightener webapp --occlusion --depth --edge-model

# find the cards with the small network (as extract --card-model)
uv run card-straightener webapp --card-model

# several cards: also look again after one found card (as extract --masked-pass; default auto)
uv run card-straightener webapp --masked-pass always

# another folder, only the pictures named in a text file, and the corners saved apart from the reference set
uv run card-straightener webapp my-photos --only list.txt --annotations my-photos/annotations.jsonl
```

The pages also work without the backend, in **static mode**: on GitHub Pages, from `npm run preview`, or from any static web server (they are ES modules, so they need http(s); opening a page from disk does not work). Picking, the output and downloads work, the backend-only parts (annotations, the image list) are hidden, and the status chip says *static (no backend)*, or *in browser* when the site has the detection in the browser (below); a click on it explains this. When a backend is running at the default address, the note offers to open the picker there and hands the current points over. From a page on this computer (localhost) it looks for that backend on its own; from a website only after the click, since the browser may ask for permission to reach the local network.

The build of [GitHub Pages](.github/workflows/pages.yml) is an **installable app** (PWA): the browser offers to install it (picker, print bleed, line art and card info, as shortcuts of one app), and all pages then work offline. A new version installs in the background and is offered in a toast that names it (*Reload* / *Later*); picks are autosaved, so the reload loses nothing. The same build installed once more, as can happen right after a release, brings no message. On Android (Chrome, Edge, Samsung Internet) the installed app is also a **share target**: *Share* photos in the gallery or camera app → *Card straightener*, also offline ([docs/plans/19-share-target.md](docs/plans/19-share-target.md)). One picture asks which app opens it, without keeping it; several can be added to the [library](#library-srcweblibraryhtml). JSON that the apps saved can be shared with its picture, or alone if the picture is in the library. It needs the app installed through the browser's *Install app*; an existing installation picks up the share target when Chrome updates it (up to a day) or at once after reinstalling. iOS/iPadOS and Firefox have no share target for web apps. HEIC/HEIF photos (saved by some phones) can be shared but do not open: Chrome cannot decode them; most gallery apps share a JPEG instead, otherwise set the camera to JPEG. The unbuilt pages (the backend) never install anything. The site also has the [component gallery](https://querela.github.io/card-straightener/components.html) for developers; no app links to it, and it needs a connection.

**Detection in the browser** ([docs/plans/17-pyodide.md](docs/plans/17-pyodide.md)): the same Python pipeline runs in the page, in a worker with [Pyodide](https://pyodide.org), NumPy and our own OpenCV 5.1 build, and gives the same hint as the backend (corners identical on the test scenes). Installing the app downloads none of it. The site ships all of it, models included, and loads nothing from other hosts: the GitHub Pages build fetches the models once, each fixed by commit and checksum, keeps them in its cache and copies them into the site with their licenses next to them. In the browser the detection runs when asked: *Detect* (next to the status chip, only when the detection runs in the browser; highlighted while the open picture has no current result: none yet, failed, or the optional models or the occlusion layer changed since), or *Hint* and *Adopt* when they need one. On a static page, the first of these asks first: what happens, the size (about 19 MB, once; kept by the browser, so it works offline afterwards; a few seconds to start, then about 5–10 s per photo), and which optional models to add. With the backend, the browser is not loaded unless asked: when the backend does not answer, *Hint* offers *Try again* or *Detect in this browser*, and the status chip's ▾ switches where the detection runs (*On the backend* / *In this browser*; choosing the browser loads it at once, after the same question). On a static page the ▾ also offers *Load the detection in this browser*, so it can be loaded before any picture is open. Once it was downloaded, it starts by itself in idle time on the next visit, so the first detection does not wait for the start-up. The ▾ › *Optional models…* (only while the detection runs in the browser: the backend uses its own models, `card-straightener models`) lists the models with what each does, its size and license: *Depth* (Depth Anything V2 Small, 27 MB: depth evidence for the outline), *Card finder* (QuadDet, 5.7 MB: finds cards that the edges miss or outline wrongly; these two can change the outline), *Text detection* (PP-OCRv4 via RapidOCR, 4.8 MB: layout notes) and *Edge detector* (TEED, 0.3 MB: learned edges for the occlusion layer; Chromium only, it needs JavaScript Promise Integration); they run with onnxruntime-web (15 MB, downloaded with the first model). Each can be downloaded, downloaded again (after an interrupted download or an update) or removed, and switched off; the detection always runs, with whatever models are there, and a model that fails to run is reported and skipped. The Layers and Info tabs say which models a result used. While the pipeline runs (on the backend or here), a spinner shows between the status chip and Hint, a progress ring while the browser detection downloads; clicking them again meanwhile only says so (Adopt is not run twice).

The right end of the status bar shows the version and the commit (a link to it) and a GitHub link to the repository (`[project.urls] Repository` in `pyproject.toml`; `CS_REPOSITORY_URL` overrides it at build time, empty: no link). The version and the `i` button next to `?` (Help) open *About*: the build, the notice that this is an unofficial fan project and who owns the cards, and every third-party part with its source and license (`src/web/public/third-party.json`, texts in `public/licenses/`).

**QR code of the address** ([docs/plans/38-qr-code.md](docs/plans/38-qr-code.md)): the button at the bottom right of the home screen shows the address as a QR code, to open the apps on another device. It is the address in the browser, so it is right for a LAN address, a domain of your own or behind reverse proxies without configuring anything. On `localhost`, which no other device can open, it is the public address instead: `[project.urls] Homepage` in `pyproject.toml`, overridden by `CS_PUBLIC_URL` (when building, or when starting the backend; empty: none).

**Behind a reverse proxy:** start the backend with `--host 0.0.0.0`, or let the proxy send `Host: 127.0.0.1`. While it listens only on `127.0.0.1` it refuses API requests for other host names, and the apps then behave as if there were no backend. It has no login: anyone who reaches it can see the pictures and change annotations, so the proxy should ask for one. The backend needs a (sub)domain of its own, as the apps call `/api/` at its root; the static build also works in a subfolder.

Web development (Node 22.12 or newer; see [docs/plans/16-build.md](docs/plans/16-build.md)):

```bash
# once: TypeScript, Vite, the PWA plugin
npm ci

# type check of src/web/ (tsc --checkJs over the JSDoc types)
npm run check
# node tests of tests/web/
npm test

# http://localhost:5173 with live reload; /api goes to a running card-straightener webapp
npm run dev

# dist/offline/: the detection in the browser (Pyodide, our OpenCV wheel, onnxruntime-web, models); --no-models
uv run scripts/build_offline.py
# dist/web/: what GitHub Pages serves (hashed assets, manifest, service worker), with dist/offline/ and about.json
npm run build
# serve dist/web/ (static mode)
npm run preview

# regenerate the app icons in src/web/public/ from favicon.svg
npm run icons
```

The workflow builds and publishes `dist/web/` on every push to `main` that changes the web apps, the package, the scripts, the tests or the build files (or manually via *Run workflow*): it builds our OpenCV wheel for Pyodide when its recipe changed (`scripts/pyodide/build_opencv.sh`, about 15 minutes, otherwise from the cache), the browser bundle, the site, and runs the type check, the node tests, pytest and the end-to-end checks of the installable app and the detection in the browser first. [ci.yml](.github/workflows/ci.yml) runs pytest, ruff, the web checks and the end-to-end checks of the corner picker and the bleed page on every pull request and on `main`, separately from this build, and lists unused code as warnings. One-time setup: in the repository settings under *Pages*, set *Source* to *GitHub Actions*.

The OpenCV wheel locally: `scripts/pyodide/build_opencv.sh` (Emscripten and pyodide-build are set up on the first run; `OPENCV_JOBS`, `EMSDK_DIR`), into `dist/pyodide-build/dist/`, where `build_offline.py` finds it. `npm run dev` and the backend serve `dist/offline/` too, so the browser detection works there once it is built; the backend zips the package from the current source on the fly. `uv run scripts/pyodide/smoke.py [--models depth,ocr,edges] [--regression]` compares the browser's engine (in Node) with CPython.

Web interface:

- **Points**: tap or click to add a point to the active edge (the next edge becomes active after two points; keys `1`–`4` or the edges panel choose one; while a ▾ list or a point's menu is open, a click only closes it). The edges panel floats at the top left of the image (drag it by its grip ⠿): *Add* first (key `B`: what a click adds: an *Edge point* by default or a *Bend guide* to the active edge, or a *Corner* pin or an *Arc guide* at the corner nearest to the click), then four buttons that follow it (Top, Right, Bottom, Left with their count of edge points or bend guides; for the corner kinds Top left … Bottom left with 0 or 1), *Image edges* (all four edges on the image border, for a scan that fills the image; it replaces points, pins and guides) and Clear. The panel follows the selection: clicking or dragging a point makes its edge or corner active, except that a finished edge does not take over while you add the first two points per edge. After a corner gets its pin or arc guide the next open corner becomes active, and a click at a corner that has one only selects it (drag it, or delete it first); keys `1`–`4` choose the edge or the corner. It shows and hides with the points (the eye) and is hidden in measure mode, where nothing is edited. The points of the active edge have a white ring. Drag a point to move it (a loupe magnifies), drop it on the trash to delete it, or tap it for a menu (delete, move to another edge). Arrow keys nudge the selection by 1 px (`Shift`: 0.1 px) and close its menu. Undo/redo with `Ctrl+Z` / `Ctrl+Y`; the buttons' tooltips name the step, and their ▾ lists the history to jump several steps or to either end. Arrow-key nudges of one point within a second count as one step.
- **Helpers** for an edge that is hard to see, e.g. under another card: the last button of the edges panel (key `S`; only with *Add: Edge point*) opens a panel below it. All of it is for the active edge and only a view: nothing is saved with the card. *Expected side* draws a dashed line where the edge should be, from the points on the other three edges and the size of a real card (63 × 88 mm). *Corner angles* shows the angles at its two corners and their difference to 90°, *Parallels* the lines through its points that are parallel to the opposite edge, with the angle between the two. Points snap within 10 px on the screen: the first one of an edge to the expected side, further ones to the parallel through those that are there; hold `Ctrl` (Mac: `Cmd`) to place freely. So two clicks near the dashed line are enough. All this is exact for a card that is only turned and approximate for a tilted one; the label then says so. If a small piece of the hidden edge can be seen, put the first point there and let the second one snap: this does not depend on the card's size, which pictures often do not keep exactly.
- **Corners**: drag a corner to pin it by hand, or click with *Add: Corner* (four pins make a quad without any edge points); the distance to the intersection of the edge lines is shown. *Add: Arc guide* places a point on a rounded corner by hand (it sets the corner radius of the transparent output, like the arc guides of *Adopt ▾ Outline*); drag it to move it, tap it for its menu or drop it on the trash to delete it. Both kinds go to the corner nearest to the click: of the picked card, else of a detected card if the click is close to its corner; only without either does the active corner in the panel decide. While *Add* is *Arc guide*, the corner markers do not catch clicks, so it can be placed right next to a corner. `L` switches between one fitted line per edge and lines through neighbouring points (shows bent edges and outliers). With 3 or more points on an edge, each point shows its distance to the fitted line in image px (`+` outside, `−` inside the card).
- **Help**: the `?` button (or key) shows a legend of everything drawn on the image, the gestures and the keys. A tap on `Alt` shows the keys on the buttons themselves, until the next key or click.
- **View**: drag with the right (or middle) mouse button, swipe the trackpad, drag a finger, or use the minimap to pan (a left drag on the background does nothing, so a slightly moved click does not pan; the right button only pans, a left click opens a point's menu); mouse wheel, pinch or the zoom factor below the minimap to zoom; `F` fits the image.
- **Visibility**: the eye (key `H`) hides or shows all points and lines, to look at the photo or the layers alone. Its ▾ is a checklist that shows or hides *Edge points* (with the corners), *Edge lines*, *Bend guides* (with the arc guides) and *Bend curves* (the fitted bent edges with the corner arcs: the outline the output uses) and the *Detected outline* (the pipeline's measured edge from *Adopt ▾ Outline*, drawn dashed: a fixed reference that does not follow your edits) on their own, for example to move bend guides without the edge lines on top. The checklist is kept while the eye hides everything, and for the next image; the eye with a dashed strike shows that something is hidden, the status bar and the eye's tooltip say what. Hidden points cannot be dragged. Unticking *Edge points* (with the bend guides shown) switches the edges panel's *Add* to *Bend guide* (from *Corner*: to *Arc guide*), so clicks add guides; ticking them, or unticking the bend guides, switches it back to *Edge point* (or *Corner*). With both unticked, ticking one of them switches *Add* to that kind. A click that adds a hidden kind shows it again.
- **Layers tab** (also in static mode, without the backend): the photo is the first row, with an opacity slider; fade it out to see the lines and guides better. *Lines* sets the width of all drawn lines (edge lines, bend curves, corner arcs, outlines, the hint; 0.5×–4×, ↺ back to 1×), for example thinner when zoomed in; the points keep their size. Both are kept for the next image. The pipeline's debug layers below them come with the detection, from the backend or from the browser, in the order of the pipeline: *Signals*, *Outline* (candidates, *decisions*: which outlines the chosen one replaced and by which rule, cards, refined), *Adjustments* (*border snap*, *align*, *corner anchor*: outline before in yellow, after in green, and the reason when nothing moved) and *Masks* (fit, glare, occlusion).
- **Edges tab** (also without the backend): the straightened card's edges as zoomed tiles, like `edge_grid.jpg` from `--debug`, updated with the points. One side at a time (*Top*, *Right*, *Bottom*, *Left*): its two corners and its ¼, ½ and ¾ points. Numbers are output pixels at the Output tab's card width (with its bend and corner radius): yellow the distance from the output outline (red; + = outward), white the position along the side from the tile's centre. The readout gives the pixel under the pointer in the words of `edge_grid.jpg` (`top 25% from left: -6 at +20`, `BR: bottom -12, right -2`); `C` copies it. A click on a tile keeps its value in the field, to select it or copy it with *Copy*, and zooms the photo to that spot. *Window* (±20, ±30, ±40, ±60, ±80 px) sets how much a tile shows; grid and label spacing follow the tile size.
- **Measuring** (in all apps, see [Measuring](#measuring-in-all-apps) for the others; the ruler button next to the eye shows or hides a panel, which opens below the edges panel; drag it by its grip ⠿; `G` and `M` open it too): the readout shows the photo pixel under the pointer and its signed distance to the card outline with the nearest side (`bottom −8.2 px`; + outward, − inside). The reference is the adopted outline, else your quad, else the detection. `Grid` (key `G`) draws lines along the photo axes through pixel centres, numbered every few lines; *Auto* picks the spacing from the zoom (the current spacing is shown), *Auto (fine)* is denser, and fixed spacings from 1 to 100 px are listed. `Measure` (key `M`) turns clicks into measure points; its ▾ chooses the kind: *Point* (one point: its coordinate and offset to the outline), *Distance* (the default: two points, their distance, dx, dy, angle and each point's offset; a third click starts over) or *Polygon* (any number of points, closed automatically: perimeter and area). Holding `Shift` keeps the next point horizontal or vertical to the last one (whichever is nearer to the mouse). A right click or `Backspace` removes the last point (a right drag still pans), `Esc` clears all, a second `Esc` leaves the mode; on touch screens the panel's *Remove last* and *Clear* do the same. `Copy` puts the measurement as text on the clipboard, or with its ▾ *JSON* only the points as `[[x, y], …]`; `C` copies the position under the pointer, for exact feedback. `Loupe` (key `Z`) makes the magnifier that appears while dragging a point follow the mouse, so points and measure points can be placed precisely while zoomed out. `Crosshair` (key `X`) draws dashed lines horizontally and vertically through the pointer across the whole view while measuring, to line the next point up with landmarks of the photo; with `Shift` they follow the constrained point. Measurements are not saved.
- **Curved edges**: the edge lines stay straight and give the corners; bend guides (from *Adopt ▾ Outline*, or any point turned into one with ○ in its menu) bend the edge between them. The fitted curve is drawn in the edge colour, the info panel gives the largest bend per edge, and the output is straightened (*Straighten bends* in the Output tab, on by default; the mini preview follows it). Arc guides set the default corner radius of the transparent output. The corner JSON and annotations then also hold `bend` (in the form of `warp.Bend`) and `radius_ratio`. Details: [docs/outline.md](docs/outline.md#curved-edges-in-the-picker-plan-09).
- **Status bar**: the line at the bottom of the page names what a click, the keys and the mouse do at the moment (editing, hovering or dragging a point, each measure kind), with touch wording on phones; its right end shows the version, the commit and the GitHub link (see above).
- **Aid** (key `A` cycles, ▾ lists all): darken the photo outside the card, or the card itself (its border against the background stands out), each with or without a small live preview of the straightened card.
- **Backend** (with `card-straightener webapp`): an image list of the served folders (merged), grouped into *Photos* and *Official scans* (flagged `"official": true` in the folder's `links.jsonl`, as for `card-straightener extract --links`), with filters for the kind and the annotation state at its top (kept between visits); the Info panel links an image's source from the same file (`url`: the image, `page`: where it was found). Also: the detected outline as a hint (`Adopt` turns it into 2 points per edge to correct; its ▾ is a checklist that switches these *Corners* and the *Outline* on and off independently: the outline adds the detected outline as guides: a thin line, a small square on each rounded corner (the info panel shows its radius) and a few dots where an edge curves (the info panel shows the bend). Guides show where the real edge runs but are not used for the lines, and never touch your points; tap a bend guide to use it as a point or to remove all guides. Bend guides bend their edge: its fitted curve is drawn in the edge colour and the output straightens it, see *Curved edges* above), the pipeline's intermediate steps as map-style layers with opacity, grouped into *Signals* (edges, lines, foreground, contours, depth), *Outline* (candidates, cards, refined) and *Masks* (fit, occlusion) and drawn bottom to top in list order, with the photo itself as the first layer (on and opaque by default; lower its opacity to see the other layers on their own), detection warnings, and `Annotate` to save the corners to `data/annotations.jsonl` (with the picked points; its ▾ *Annotate with note…* asks for the record's `note` first, e.g. what is unusual about the picture, while the button itself keeps the note saved before). Pictures opened in the browser (file, drop, paste) are uploaded to the backend and processed like the listed ones; they are kept only while the server runs, unless it was started with `--uploads DIR`, which is also needed to annotate them; their annotations go to `annotations.jsonl` in that folder, so `data/annotations.jsonl` (the benchmark's reference set) only holds the served images. The dot and the underline of this button group show the connection; it retries quickly after a loss, then every 5 minutes, and a click on the dot checks immediately.
- **Official cards only** (plan 43): a switch in the Info tab, off by default and kept in the browser. The detection then compares the outline with the known designs of official cards and corrects it where that is clear, as `extract --official`; the layer *known print* shows the design on the card. Leave it off for custom or painted cards.
- **Several cards** (plan 20): when the detection finds more than one card, the Info tab shows a *Cards* row under the `multiple_cards` warning: one button per card (*Card 1 (primary)*, *Card 2*, …); choosing one shows that card as the hint, and *Adopt* and the debug layers use it (points adopted from the card shown before stay, but *Adopt ▾* no longer ticks them, so choosing *Corners* or *Outline* adopts the new card) (no new detection: the backend keeps it, the browser re-runs only the steps after it). *Show other cards* draws the other cards as dashed outlines labelled *Card N* (off by default). *Show main card* (on by default) can hide the shown card's hint, whose side lines reach out over the other cards. The Info tab also lists the photo's tags from `links.jsonl` under its source (*multiple* with its card count; bridge only). *Look for other cards* off is the single card mode (kept in the browser; the panel then says so and offers the switch again). Annotations: see *Saved cards* below.
- **Saved cards** ([plan 22](docs/plans/22-multi-annotations.md), backend only): several cards of one photo can be annotated. The picker edits one card at a time: the Info tab lists the photo's saved cards (*Card N*, points, date, note) with *Edit* (loads its picks; *Annotate* then replaces that card), *Remove* (moved to `annotations.history.jsonl`) and *New card* (clears the points; *Annotate* then adds a card). A new outline that overlaps a saved card by more than half asks first: *Replace card N* or *Save as new card*; *Annotate ▾ Annotate as new card* never asks. The other saved cards are drawn as dotted outlines labelled *Saved card N* (the eye's checklist: *Saved cards*). Reopening a photo offers each saved card and the last unsaved picks of each card (autosaved per card in the browser); the image list says *annotated (N cards)*. A detected card can be annotated by choosing it in the *Cards* row, *Adopt*, then *Annotate*: *Adopt* switches to the saved card the outline overlaps, or to a new card, and *Annotate* never replaces a saved card the outline does not overlap (it adds a card instead). The two numberings are matched one to one by outline overlap (more than half, the best pair first; [plan 24](docs/plans/24-card-matching.md)): each *Cards* button says *saved card N* or *not saved* (the cards still to annotate), each saved card *detected as card N* or *not detected*.
- **Output**: `Save: PNG` downloads the straightened card, its ▾ also offers the corners plus points as JSON (`quad` in the TL, TR, BR, BL order of `data/annotations.jsonl`, the edge `points` and `pinned` corners; with guides also `guides.bend` (bend points per edge) and `guides.arc` (a point per rounded corner), plus the fitted `bend` as `{size, profiles}`, the form `warp.Bend.from_json` reads, when an edge is bent, and `radius_ratio`, the corner radius over the card width, when there are arc guides; the curve fields are written even with *Straighten bends* off, and `Annotate` stores the same fields; `card-straightener extract --picks` renders such a file, see [Given outlines and comparison](#given-outlines-and-comparison)); the last choice stays the button's default. To restore the points later, drop that JSON on the image (or drop image and JSON together, or pick it with `Open…`): with points already placed you can replace them or add the imported ones (one undo step), and a warning appears when the file's image hash or size differs from the open picture. Rows of `data/annotations.jsonl` work too (matched by hash, else by file name; a quad without points becomes 2 points per edge). In the Output panel, *Resolution* defaults to *Original*, the card's own resolution in the photo, so nothing is upscaled; the dpi presets (96–600) size the card for printing at its real 63 mm width, and the PNG records that dpi. *Card width* sets the width directly (the height follows 63:88), *Margin* adds that many pixels of the photo around the card on every side (negative: crops into it), and *Transparent* makes the margin transparent and rounds the corners (*Corner radius* 0–200 % of a standard card's ~3 mm; 0 % is square; with arc guides it defaults to their radius). ↺ goes back to the original resolution or no margin. The panel shows the image size and dpi and warns when the card is upscaled; `P` or the arrow on the panel hides it.
- **Same output as `card-straightener extract`?** The geometry matches to well under a pixel when you take over both the corners and the outline: *Adopt* places 2 points per edge on the pipeline's final quad (after border snap, content alignment and rotation), so the lines cross exactly at its corners, and *Adopt ▾ Outline* adds the bend guides and arc guides, from which the picker refits the bend (on image05 and image10, bent by up to 23 px, within 0.4 px of the pipeline's warp) and takes the corner radius. *Adopt* alone gives the quad only, without the bend. The image itself still differs in three ways:
  - **Card width**: the pipeline defaults to 750 px, the picker to *Original* (the card's own resolution in the photo); set *Card width* to 750 (or pass the same `--width`) to compare.
  - **Resampling**: the pipeline samples bicubically and blurs the photo first when it shrinks a large card by more than 1.5×; the picker samples bilinearly without that blur, so its pixels are slightly softer when enlarging and can alias when shrinking.
  - **Transparency**: both cut the rounded corners and make pixels outside the photo transparent; for flat scans with an alpha channel the pipeline also keeps the source's alpha, the picker samples it with the colours (similar, not identical). The radius is rounded to whole % of the standard radius.
- Picks are autosaved in the browser per image content (SHA-256), so reopening the same photo under any name offers to restore them.

## Print bleed (`card-straightener bleed`, `src/web/bleed.html`)

Print shops want image beyond the cut line, because cutting is never exact.

Both tools take a flat card (official scan, `card-straightener extract` output, a download from the picker), square its rounded corners and add a bleed generated from the card itself.

Details, the methods compared and sources: [docs/bleed.md](docs/bleed.md).  
Design and decisions: [docs/plans/03-bleed.md](docs/plans/03-bleed.md).

```bash
# 1/8 in, automatic method -> out/bleed/
uv run card-straightener bleed examples/SM8_EN_149.png

# resample to 300 dpi first, 3 mm on every side
uv run card-straightener bleed out/cards --dpi 300 --bleed 3mm

# out/bleed/grid.jpg: every method side by side
uv run card-straightener bleed examples --grid
```

- **Amount** (`--bleed`): `px`, `mm`, `in`, `pt` or `%` of the card width, fractions allowed (`1/8in`), 1–4 values in CSS order (top right bottom left), or a preset (`mpc` = 1/8 in, `3mm`). Physical units use the resolution at which the card is 63 mm wide, or `--dpi`; the output PNG records that dpi.
- **Methods** (`--method`): `auto` (default: colour for plain borders, else mirror), `replicate`, `mirror`, `color` (`--color-mode uniform|sides|along`), `smear`, `inpaint`.
- **Card edge**: `--corners auto|alpha|round|none` decides which pixels are card content; `--inset N` regenerates the outer N px (white scan edge, cut line) instead of extending them; `--band` sets how deep the border is sampled for colours.
- `--guides` also writes the result with cut line and safe area drawn on.

`src/web/bleed.html` does the same in the browser, without the backend (static mode, also offline in the installed app): open, drop or paste a card, choose the amount (presets, unit, per side), method, card edge and resolution, see the cut line and safe area, compare all methods side by side (`V`), and save the PNG with its dpi, or the settings as JSON to use them again (*Save: ▾*). Its output is pixel-identical to the CLI (except inpaint, which is close).

## Card info (`card-straightener info`)

Tells what a flat card shows: art window, printed border, the title bar of Trainer and Energy cards with the kind that is printed in it or beside the name (Item, Supporter, Stadium …), energy type, stage, rule mark (V, ex, GX …), portrait of the trainer, badges (TAG TEAM, Ancient, Future …), 1st edition and known stamps (set logos of prerelease cards, the anniversary Pikachu, Pokémon League, Pokémon Card Gym, Play! Pokémon, World Championships, Battle Road, Winner, Prerelease, snowflakes, Pokémon Center, GameStop, EB Games, McDonald's), rarity symbol, the era of the design, and where name, HP, attacks, weakness, illustrator, number and the other texts are printed (their places; they are not read). What is not recognised is left out; the set is never told, as its symbol is too small. The page *Card info* (`src/web/info.html`) shows the same: each value beside the piece of the card it comes from, or as labels around the card; a click shows one value alone, the eyes hide single boxes or groups. It saves the art window as PNG and the values as JSON. With *Edit*, wrong boxes can be moved, resized or removed and missing ones added, with undo and a preview of the selected box; both files then use the corrected boxes, and with the backend they can be kept as test data for the recognition. How it works: [docs/card-info.md](docs/card-info.md). How often the answers are right: [borders](lab/borders/README.md), [icons](lab/icons/README.md).

```bash
# one line per image
uv run card-straightener info examples/ME02_EN_42.png
# JSON with places and similarities, and the cards with the found places drawn on them -> out/info/
uv run card-straightener info examples --json --check
```

## Line art (`card-straightener lineart`, `src/web/lineart.html`)

Turns a flat card into a black-and-white drawing to print and colour in, as PNG or SVG, also as flat colours with the lines and as colour by numbers. Outputs, steps, models and limits: [docs/lineart.md](docs/lineart.md); how each picture is made: [docs/lineart-methods.md](docs/lineart-methods.md).

```bash
# balanced preset -> out/lineart/
uv run card-straightener lineart examples/SM9_EN_53.png

# only the art
uv run card-straightener lineart examples/ME02_EN_42.png --window art

# the presets side by side -> out/lineart/grid.jpg
uv run card-straightener lineart examples --grid

# few lines, colour by numbers with names in the legend, everything also as SVG
uv run card-straightener lineart card.png --preset simple --numbers --color-names --svg

# colour by numbers that names your pens (file format: docs/lineart.md)
uv run card-straightener lineart card.png --numbers --pens data/pens/my-pens.json

# how that will look when it is finished, with the pens below as a palette
uv run card-straightener lineart card.png --numbers --pens data/pens/my-pens.json --painted --no-numbered

# the composition of the art: planes, basic shapes and main lines
uv run card-straightener lineart card.png --composition

# colour by numbers in 4 greys, with hints where light and shadow go
uv run card-straightener lineart card.png --numbers --tones-as-colors --light-on-numbers
```

The page does the same with sliders: the steps are shown beside the picture, a click on a step shows it, a click in the picture adds an object to the subject or removes it, *Save: Settings* keeps all of it as JSON to use again, and instead of the full card only the art window or a frame of one's own can be drawn. It draws on the backend, or in the browser with Pyodide after a question (about 19 MB, shared with the picker).

Its second mode, *Analysis* (`A`), is for looking at a card before you draw or colour it: the card layout as flat areas, tones, planes, basic shapes and main lines, colour statistics, and a pipette that names the closest pens. Guides such as thirds and the golden spiral can be laid over the picture in both modes.

## Library (`src/web/library.html`)

Keeps photos and scans in the browser, with a note, a star and everything that was made from them, one row per original. Pictures are *New*, *In progress* (opened or marked) or *Finished* (something was made from them); the `⋮` of a project overrides that. The home screen and the app switcher say how many are waiting. Nothing is uploaded, and every app works without it.

Projects can have **tags**, and so can single pictures, for example one card of a photo. The tag button on a project, or *Add tag* in the details, finds the tags that you have or makes a new one. A click on a tag shows only what has it. In the search, `#gift` does the same, several tags are combined, `-#gift` leaves a tag out, and other words search the names, notes and tags. *Show: Without tags* and *Order: Tags A–Z* help to sort. *Tags…* (`T`) lists all of them, to rename, colour, describe, merge or remove them. For common words the app suggests a colour and a description from a word list of its own.

*Open in* in the details opens a picture in an app. There, *Continue in ▾* (before *Save:*) keeps the result with its picture in the library and goes on with it in another app, comes back to the library, or stays. If it is kept already and was changed since, it is updated or kept as a new version. Only the newest version is ever replaced, and only if nothing was made from it and the work did not start from an earlier one. The library shows the newest in front of a stack of the earlier ones, with their numbers, and *View: Originals* folds every project into its original, with a count of what was made; the message offers *Undo*. Opening and saving files in an app keeps nothing in the library. Each card of a photo is a branch of its own with its points: the corner picker offers them when the photo is opened again, and opens a straightened card as its photo, to change the outline. The library marks a card whose points changed since.

A result keeps the settings that it was made with: opened in the app that made it, it brings back its source with them, and *Undo* brings back yours. If that app would draw it differently today, or with other models, the page says so.

JSON that the apps saved can be added with its picture or later (*Add…*, drop, share). It is attached to the picture with the same content, else the same file name, and the app loads it when the picture is opened there; if it may belong to another picture, the app asks first. Every app also takes its own JSON directly.

The library belongs to one browser and one address (another port or the LAN address has its own), and the browser may clear it when the disk gets full. *Backup ▾* saves everything, or one project, as a ZIP file with the pictures and the JSON of the apps in folders, and loads it again, also in another browser or at another address. Loading replaces nothing: a picture that is there stays, the newer points count, and the others are a choice in the corner picker. Pictures whose original was removed go back below it when it returns. Each folder of a backup is complete by itself, so projects can be deleted from it or put together by hand. A full backup also has the tags with their colours, the presets and your own palettes of pens, and *Save presets and palettes* saves only those. What is stored and the format of the backup: [docs/library.md](docs/library.md).

## Presets in all apps

The sliders at the right end of the toolbar (`R`) keep the settings under a name and a description, in line art, print bleed and the corner picker (detection switches and *Output* tab), in card info only what is shown. A row unfolds to what the preset changes from the defaults. *Apply* takes everything, its `▾` only the changed settings, so that presets can be combined, or only the settings or the view; each says how many values it changes now. *Reset all* goes back to the defaults. Points, marks, frames set by hand and corrections are never touched. Presets can be saved as a file and dropped into any app, and stay in the browser. Format: [docs/library.md](docs/library.md#presets).

## Measuring in all apps

Print bleed, line art and card info have the picker's ruler button and measuring panel, with the same controls and keys (`G` grid, `M` measure, `Z` loupe, `X` crosshair, `C` copy the position; see *Measuring* under the corner picker). As the card lies flat there, lengths and areas are also given in mm, from the card's width of 63 mm (`A→B 118.0 px = 9.9 mm`); copied JSON has px only. While *Measure* is on, a click only measures; a left drag still moves the picture.

| App | Coordinates | Distance to |
| --- | --- | --- |
| Print bleed | px of the result, 0 at the card's corner, so negative in the bleed | the cut line |
| Card info | px of the opened file | the selected box, else the edge of the card |
| Line art | px of the opened file, in every step; *Side by side* shows points and grid on both pictures | the edge of the card |

In print bleed's *Compare methods* there is no single picture to measure on, so the button is greyed out.

## Tests of the web apps

Tests: `npm run check` (types) and `npm test` (`node --test` on `tests/web/`: geometry, model, back-off, hashing), the pytest suite (layers, bridge), and the browser end-to-end checks `uv run --group e2e tests/e2e/e2e_picker.py`, `uv run --group e2e tests/e2e/e2e_bleed.py`, `uv run --group e2e tests/e2e/e2e_lineart.py`, `uv run --group e2e tests/e2e/e2e_info.py`, `uv run --group e2e tests/e2e/e2e_library.py` and `uv run --group e2e tests/e2e/e2e_home.py` (needs `uv run --group e2e playwright install --only-shell chromium` once; the picker's section `keys` also runs in Firefox if that is installed). They use the example photos, or with `--synthetic` photos made on the spot (as in CI); `e2e_picker.py --sections bridge measuring` runs only some parts, so several can run in parallel. Their static mode sections serve `src/web/`; with `E2E_WEB_ROOT=dist/web` they test the build. `tests/e2e/e2e_pwa.py` checks the installable build (after `npm run build`): manifest, offline, the update toast, the share target (a shared picture opening in the picker, also offline). `tests/e2e/e2e_detect.py` (after `build_offline.py` and `npm run build`) checks the detection in the browser: the prompt, parity with CPython with and without depth, layers, downloading, removing and broken models, offline, the switch between backend and browser, the fallback when the backend stops, and the status bar and About on both pages.

## Warnings

Each result carries warnings (printed, and stored in `manifest.jsonl` and `analysis.json`), for example `ratio` (non-standard card ratio), `cutoff` (lists the corners/edges outside the photo), `multiple_cards` (other cards in the photo: how many, and which one was extracted), `card_in_frame` (the card inside a card-shaped frame such as a page's image box was taken, not the frame), `border_snap` (a side was moved from the inner border line onto the card edge), `corner_anchor` (a side's end was moved onto a clearly visible rounded corner), `corner_hidden` / `corner_off` (corner evaluator), `occluded_edge` (stand, finger), `curved_edge`, `heavy_tilt`, `glare`, `uneven_light`, `blurry`, `content_skew`, `extra_content`, and the layout classes `art_only` (painted / art-only custom card) and `nonstandard_layout`. The full list is documented in `src/card_straightener/analysis.py`.

## Tracking quality over time

- `data/annotations.jsonl`: checked reference corners for real photos, one record per card (`card`: 1, 2, … within a photo). Replaced and removed records go to `data/annotations.history.jsonl` (with `replaced_at` and `reason`); a removed card's number is not used again. `card-straightener feedback add <image> <rating> --corners … --card N` corrects card N (default 1).
- `data/pens/*.json`: palettes of pens for colour by numbers; the project ships Ohuhu Kahuku 120, your own files here stay out of git (see [docs/lineart.md](docs/lineart.md#pens)).
- `data/feedback.jsonl`: your verdicts (`good`/`ok`/`bad` with notes), with a snapshot of the result and the git commit.
- `data/benchmarks/*.json`: one file per benchmark run with a label; each run is compared image by image with the previous one.
- `data/cards/*.json`: one file per `scripts/cards.py` run (card counts per photo).
- `data/info-boxes.jsonl`: checked places on flat cards, from *Keep as test data* on the card info page, one record per picture, found again by its SHA-256 ([docs/card-info.md](docs/card-info.md#test-data)). Replaced records go to `data/info-boxes.history.jsonl`.
- `data/regression.jsonl`: the final outlines of results confirmed as good (84 points along the output crop, in photo coordinates, plus quad, bend and corner radius). `regression.py check` exits with an error when any outline moves by more than 2 px or 0.15 % of the card diagonal.

Record a result once you have checked it (add `--depth` if it needs the depth model; recording again replaces the entry):

```bash
uv run scripts/regression.py record --note "why it is good" examples/image05.jpg
uv run scripts/regression.py record --depth examples/image26.webp
```

Typical loop after a code change:

```bash
# while working: only the tests that the changes since the last commit can affect
uv run scripts/run_tests.py --since HEAD

# ruff, Python tests, web tests and types; lists unused code at the end
uv run scripts/run_tests.py

# confirmed results must not move (about 2 min)
uv run scripts/regression.py check

# no false extra cards on single-card photos (about 1.5 min)
uv run scripts/cards.py --label "what changed"

# once
uv run card-straightener synth --links examples/links.jsonl -n 4 -o out/synthetic
uv run scripts/benchmark.py --synthetic out/synthetic --label "what changed"
uv run card-straightener feedback check
```

## Code conventions

Long or complicated functions stay in one piece when their steps belong together, but say what the steps are. This applies from about 50 lines, and to shorter functions with several stages or non-obvious maths:

- The docstring lists the steps under `Flow:` (numbered, one line each), unless the module docstring already does; then it refers to that list.
- In the body, a `# N. ...` comment with the same number starts each step. If the code runs in another order than the list, the docstring says why.
- Flat code without a real sequence (option parsing, request handlers, a series of panels) gets section comments without numbers.
- An empty line goes above step, section and block comments, except directly after a docstring or the line that opens a block. A short remark on the next line needs none.
- Comments give the reason or the meaning of a step, not a repetition of the code.

Unused code does not stay without a reason. `uv run scripts/unused.py` lists it (also at the end of `scripts/run_tests.py`, and as warnings in CI); this is a recommendation and never fails. Remove a finding, or keep it with a comment on its line or directly above it that says why, with the date and the context (plan, issue, experiment); it is then no longer listed (`--all` shows it):

```python
# unused (2026-12-25, plan 27): the limit is recorded for a debug image that is not drawn yet
```

Examples of documented steps: `snap_to_border` in `pipeline.py`, `edge_chains` in `occlusion.py`.

These are the agreed rules. The wider defaults, with the reasons behind them, are in the [code style guide](docs/code-style-guide.md) and the [UI style guide](docs/ui-style-guide.md).

## Layout

```
src/card_straightener/   library (imageio, art, stamps, signals, candidates, refine, geometry, warp, pipeline,
                         analysis, layout, ocr, depth, steps, debug, layers, synth, sources, feedback, models)
src/card_straightener/lineart/  line art from flat cards: options, step chain, text, flat colours, lines, drawing
src/card_straightener/cli/  the card-straightener command, one module per subcommand
src/web/                 web apps: home screen (index.html), corner picker (picker.html), print bleed (bleed.html), line art (lineart.html), card info (info.html), library (library.html);
                         ES modules with JSDoc types, run unbuilt by the backend, built by Vite
  ui/                    the look and the controls of all apps: base.css, components.css, components.js, icons.js, stage.js (movable picture), measure.js (measuring tools), presets.js (window with the named settings), handover.js (between apps and library)
  gallery/               components.html, for developers: the layout of an app and every shared component to try out (in the build, but not linked and not offline)
  lib/                   shared and pure: geometry, bend, warp, bleed, measure, keyhints, minimap, wheel, storage (bridge client), records (saved JSON), presets (named settings), palettes (own pens), library (kept pictures), tags and tag-words (their tags), maker (what made a picture), backup and zip (its backup file), share (shared files), update, about, qr (QR code encoder)
  home/                  the home screen: a card for each app, what each can do (features: texts and drawings, features-panel), and the QR code of the address
  picker/                the picker: app (composition), ui, viewer, layers, picker (model), detection (source, models)
  detect/                detection in the browser: worker, client, engine (Pyodide + onnxruntime-web), offline (cache), models (dialog), setup (which models are set up, for the backup)
  bleed/                 the print bleed page: app (composition), settings (model), panel, icons
  lineart/               the line art page: app (composition), settings (model), engine (backend or browser), stage, panel, icons
  info/                  the card info page: app (composition), values and edits (model), labels (their places), engine, stage, panel, icons
  library/               the library page: app (composition), rows, details, tags (chips, and the lists to add and search them), tag-window, arrival (shared files), backup, texts, icons
  public/                favicons and app icons, third-party.json and licenses/, share-target-sw.js (served at the root, unchanged)
tests/python/            pytest suite (synthetic scenes, no network)
tests/web/               node tests of src/web/ (npm test)
tests/e2e/               browser end-to-end checks (Playwright): e2e_picker.py, e2e_bleed.py, e2e_lineart.py, e2e_info.py, e2e_library.py, e2e_pwa.py, e2e_detect.py, e2e_gallery.py, e2e_home.py
tests/fixtures/          shared fixtures: written by the Python tests, read by the web tests
scripts/                 developer tools (benchmark, regression, ablation, doc figures, tests), build_offline.py
  pyodide/               our OpenCV wheel for Pyodide (recipe, build_opencv.sh) and the browser parity check (smoke)
lab/                     makes the data files and models of the package, and experiments; overview: docs/modules.md
                         (the tests of port-eval run only on request: uv run pytest lab/port-eval/tests)
package.json             web side: npm run check / test / dev / build / preview / icons
vite.config.mjs          the build (src/web/ -> dist/web/) with the PWA (manifest, service worker)
jsconfig.json            the type check of src/web/; pwa-assets.config.mjs: the app icons
dist/web/                the built site (not committed; GitHub Pages builds its own)
dist/offline/            the detection in the browser, from scripts/build_offline.py (not committed)
.github/workflows/       ci.yml (tests, e2e), pages.yml (wheel, bundle, site, e2e, deploy)
data/                    annotations, feedback, benchmark history (tracked)
examples/                example photos (not committed) and links.jsonl
.models/                 optional ONNX models (not committed)
```
