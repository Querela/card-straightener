# The web apps: details

Every app explains its controls itself: `?` opens the help, a tap on `Alt` shows the keys on the buttons, and the status bar says what a click does at the moment. This page has what is not said there: how the apps run, what they store and exchange, and why some things behave as they do. How they should look and behave: [ui-style-guide.md](ui-style-guide.md).

| Page | App | How it works |
| --- | --- | --- |
| `index.html` | Home screen | |
| `picker.html` | Corner picker: mark a card in a photo, or correct the detection | [below](#corner-picker), [extraction-methods.md](extraction-methods.md) |
| `bleed.html` | Print bleed | [bleed.md](bleed.md) |
| `lineart.html` | Line art and analysis of the picture | [lineart.md](lineart.md) |
| `info.html` | Card info | [card-info.md](card-info.md) |
| `library.html` | Library: keeps pictures and what was made from them | [below](#library), [library.md](library.md) |

## Ways to run them

| | Website or installed app | `card-straightener webapp` |
| --- | --- | --- |
| Needs | a browser | Python on a computer; other devices in the network can use it |
| Detection, line art, card info | in the browser, after a question and a download | on the backend (faster), or in the browser |
| Print bleed, library | in the browser | in the browser |
| Offline | yes, once installed and, for detection, line art and card info, loaded once | while the backend runs |
| Pictures | stay in the browser | the picker, line art and card info send them to the backend; print bleed and library do not |
| List of pictures in a folder, annotations, test data | no | yes |

Without a backend, the pages run in **static mode**: any web server will do, but not opening the file from disk, as they are ES modules. The status chip says where the work is done, and its `▾` changes it. If a backend runs at the default address, the picker offers to go on there with the current points. Pages on localhost look for it by themselves; a website only after a click, since the browser may ask for permission to reach the local network.

### In the browser

The same Python code runs in a worker with [Pyodide](https://pyodide.org), NumPy and our own build of OpenCV, and gives the same result. It is about 19 MB, loaded once and only after a question; then it takes a few seconds to start and about 8 to 14 s per photo, 3 to 5 s less without *Check with known designs*. Later visits start it in idle time. Everything comes from the site itself, nothing from other hosts. The one exception is card info, if you allow it: data and pictures of official cards from TCGdex, and with a second switch pictures from malie.io.

*Optional models…* in the `▾` adds models one by one, each with its size and license. The check with the known designs needs none of them, as its data comes with the page's Python code; with the card finder it has more outlines to compare. The hint whether it is a known card comes only from the backend. They run with onnxruntime-web (15 MB, with the first model). A model that fails is reported and skipped. The edge detector needs Chromium (JavaScript Promise Integration). The backend uses its own models instead (`card-straightener models`).

### Installing and sharing

- The browser offers to install the website (PWA). A new version loads in the background, and a message offers to reload; points are saved by themselves, so nothing is lost. Pages from the backend cannot be installed.
- On Android (Chrome, Edge, Samsung Internet), photos can be shared to the installed app, also offline. With one picture it asks which app opens it, several can go to the library, and JSON of the apps can be shared with its picture. An existing installation learns this when Chrome updates it (up to a day), or at once when it is installed again.
- iOS and Firefox have no way to share to web apps. HEIC photos do not open, as browsers cannot decode them: set the camera to JPEG.

### The backend

```bash
# http://127.0.0.1:8765 with the pictures of examples/
uv run card-straightener webapp
# also for a phone in the same network
uv run card-straightener webapp --host 0.0.0.0
# keep pictures opened in the browser, which is needed to annotate them
uv run card-straightener webapp --uploads data/uploads
# more helpers for the detection, as in extract
uv run card-straightener webapp --card-model --occlusion --depth --edge-model
# another folder, only the pictures in a list, and annotations apart from the reference set
uv run card-straightener webapp my-photos --only list.txt --annotations my-photos/annotations.jsonl
```

- **Pictures opened in the browser** are deleted when the server stops, unless there is `--uploads`. Their annotations are kept beside them, so that `data/annotations.jsonl`, the reference of the benchmark, only has the served pictures.
- **Access:** there is no login. Who reaches it sees the pictures and can change annotations. While it listens only on `127.0.0.1`, it refuses requests for other host names, and the apps then behave as if there were no backend.
- **Reverse proxy:** let the proxy ask for a login and send `Host: 127.0.0.1`, so that the backend stays reachable only through it. With `--host 0.0.0.0` instead, a firewall has to close the port of the backend, or the login can be bypassed. It needs a (sub)domain of its own, as the apps call `/api/` at its root. The static build also works in a subfolder.
- **QR code** on the home screen: the address in the browser, or on `localhost`, which no other device can open, the public one (`[project.urls] Homepage`, or `CS_PUBLIC_URL`).

## In all four apps

The library has its own keys and saves presets only as part of a backup.

### Keep and reuse

- **Presets** (`R`) hold settings under a name, never points, marks or corrections. *Apply ▾* takes only the changed settings, so presets can be combined. In card info they only hold what is shown. As a file, a preset can be dropped into any app. Format: [library.md](library.md#presets).
- **JSON of the apps:** each app opens what it saved (points, settings, corrections), by *Open…* or by dropping it, also together with the picture. It warns if the file belongs to another picture.
- **Continue in ▾** keeps the result in the library and goes on with it in another app. Opening and saving files keeps nothing there.

### Measuring

The ruler is in all four apps for one reason: to say exactly where something is, for example "the bottom edge is 8 px too low at x = 412", as a feedback on a detection or for a test. That is why `C` copies the position under the pointer and *Copy* the measurement as text or JSON, and why grid lines run through the centres of pixels: whole numbers mean the same as in the Python pipeline. Measurements are not saved.

| App | Coordinates | Distance to |
| --- | --- | --- |
| Corner picker | px of the photo | the outline: adopted, else marked by hand, else detected (+ outward) |
| Print bleed | px of the result from the corner of the card, negative in the bleed | the cut line |
| Card info | px of the opened file | the selected box, else the edge of the card |
| Line art | px of the opened file, in every step | the edge of the card |

Where the card lies flat, lengths are also in mm, from its width of 63 mm; copied JSON has only px. In *Compare methods* of print bleed there is no single picture to measure on.

### Keys

Single letters, where possible the first one of the label, and the same in all four apps where the function is the same (`G` grid, `M` measure, `Z` loupe, `X` crosshair, `C` copy, `R` presets, `P` side panel, `F` fit, `?` help). What writes data or removes everything has no key. The rules are in the [style guide](ui-style-guide.md#behaviour).

## Corner picker

Two clicks on each side of the card make a line; the corners are where the lines meet, so rounded or hidden corners do not matter. What it computes from points, bend guides and arc guides: [outline.md](outline.md#what-the-picker-uses).

### The same result as `extract`?

*Adopt* takes the four corners of the detection, *Adopt ▾ Outline* also its bend and corner radius. With both, the geometry is the same to less than half a pixel. The pictures still differ:

| | `extract` | Corner picker |
| --- | --- | --- |
| Width | 750 px | *Original*: as large as the card is in the photo, so nothing is enlarged. Set *Card width* to compare |
| Resampling | bicubic, blurred first if a large card shrinks by more than 1.5× | bilinear without blur: slightly softer when enlarging, can alias when shrinking |
| Missing strip | black, or `--fill-missing` | transparent, or *Fill missing strip* (off by default): the same rule and limit, also for outlines placed by hand |
| Transparency | keeps the alpha of flat scans | samples it with the colours |

*Save: PNG* records the dpi at which the card is 63 mm wide. To render marked points with the quality of `extract`, save the JSON and use [`--picks`](cli.md#given-outlines-instead-of-detection---picks).

*Fill missing strip* (*Output* tab) continues the card into a strip that lies outside the photo, if that is at most 6 % of the card's width. The line says how much of the card is made up. *Save: PNG* and *Continue in* pass on the filled card; the *Edges* tab and the small preview show the photo as it is.

### What the JSON holds

| Field | Content |
| --- | --- |
| `quad` | The corners in the order top left, top right, bottom right, bottom left, in px of the photo |
| `points`, `pinned` | The points per edge, and corners set by hand |
| `guides.bend`, `guides.arc` | Guides for bent edges and rounded corners, if there are any |
| `bend` | If an edge is bent: the fitted bend as `{size, profiles}`, as `warp.Bend.from_json` reads it. Also there if *Straighten bends* is off |
| `radius_ratio` | With arc guides: the corner radius as a share of the card width |
| `sha256`, `size`, `name`, `path` | The photo. By the content, else the name, the file is matched with its picture; another content or size gives a warning |
| `output`, `maker` | The settings of the *Output* tab, and what made the file |

Annotations (`data/annotations.jsonl`) have the same fields for the outline. A record with only `quad` becomes two points per edge.

### Several cards, and saved cards

Two numberings exist side by side. **Detected cards** (*Cards* in the Info tab) are numbered by rank, as in [`extract`](cli.md#several-cards-in-one-photo). **Saved cards** (only with the backend) are numbered in the order in which they were annotated. They are matched by overlap of more than half, and each list names the partner in the other one.

To annotate all cards of a photo: choose one in *Cards*, *Adopt*, *Annotate*, and so on. *Annotate* never replaces a saved card that the outline does not overlap. Removed and replaced ones go to `annotations.history.jsonl`.

### What is kept where

- Points are saved by themselves in the browser, by the content of the photo, so the same photo under another name has them too.
- Pictures are marked as *official scans* in the image list by `"official": true` in the `links.jsonl` of their folder, which also gives the source (`url`, `page`).
- The switches *Check with known designs*, *Official cards only* and *Look for other cards* correspond to `--check`, `--official` and (when off) `--single`. With the check, a card finder in use proposes outlines instead of always winning. *Official cards only* takes precedence over the check.

## Library

It belongs to one browser and one address: another port, or the address in the network, has its own. The browser may clear it when the disk is full, so use *Backup*.

- **Versions:** only the newest version of a result is ever replaced, and only if nothing was made from it. Anything else becomes a new version.
- **Settings:** a result brings its source and its settings back when it is opened in its app, and *Undo* returns to yours. If the app would draw it differently today, or with other models, it says so.
- **JSON** is attached to the picture with the same content, else the same file name.
- **Loading a backup** replaces nothing. Each folder in it is complete by itself, so projects can be removed or combined by hand.

What is stored, and the format of the backup: [library.md](library.md).
