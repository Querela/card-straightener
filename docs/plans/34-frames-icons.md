# Plan 34: card frames, borders and icons, and a card info page

Prompt: [34-prompt.md](34-prompt.md). Status: **in progress**. Branch `plan/34-frames-icons` from `main` (0b3dfce, version 0.9.1), in the main working directory.

## Progress

- [x] 0. Branch, plan stored
- [x] 1. Collection linked, downloader copied; set symbols and logos, large images of about 30 kinds
- [x] 2. Border styles
- [x] 3. Icons: marks, energy type logos, trainer portraits, set symbols, stamps. **Stop: what is recognised well enough**
- [x] 4. `card-straightener info`
- [x] 5. Cleaner frames, exact text; use in line art and bleed
- [x] 6. Own cards and the browsable collection
- [x] 7. The page `info.html`. **Stop first: the user chooses a mockup**
- [x] 8. End-to-end checks, docs, version, outcome; ask how to merge

**Resume here:** all done, also the frames from large images (146 in `out/frames/all/`). Only the merge is open: the user decides how.

## Outcome

- **Collection** ([lab/collection](../../lab/collection/README.md)): the local card collection is linked, and a polite downloader loads single large images from TCGdex, and a few from malie.io, into its cache.
- **Package:** `borders.py` (printed border), `fields.py` (era, and where up to 18 texts are printed), `icons.py` (type, stage, rule mark, portrait, badge, edition), joined in `info.py`. How it works and how sure it is: [card-info.md](../card-info.md). The data files hold averages and weights, no pictures.
- **Command:** `card-straightener info IMAGE… [--json] [--check]`.
- **Page:** *Card info*, the fourth app: values beside their piece of the card, one entry alone, eyes, labels, line width; PNG of the art window and JSON; on the backend or in the browser. All apps now share the icons for PNG, SVG and JSON files.
- **Line art and bleed:** marks inside the art can be removed; *auto* of the bleed recognises narrow plain borders.
- **Lab, local only:** empty frames, own cards, cut-outs of icons, rarity symbols and set codes, and a catalogue to browse them.

Different from the plan:

- The **set is not recognised**: its symbol is about 10 px wide, and even on large images only a third was right. The page shows its place, and that of the regulation mark. The way to the official identity is the number and the picture itself (see [todo.md](todo.md#card-info-webapp)).
- **LEGEND and BREAK** cards only get a warning, as they are printed sideways.
- *Card minus frame* finds texts clearly better than the line art does, but only on the frame, where the line art removes nothing; so it stays in the lab ([numbers](../../lab/layouts/README.md)).
- Downloads grew from about 300 MB to about 2.8 GB, with the agreement of the user, for sharper frames of the older series.

## Context

Plan 30 left a first version of empty frames ([lab/layouts/frame.py](../../lab/layouts/frame.py)) and a todo entry: clean frames, border styles, icon cut-outs, large images of typical cards, exact text as card minus frame. The todo list also has a later "card info" app: a card image in; art window, set, stamp, border type and card type out.

Decisions of the user:

| Question | Decision |
| --- | --- |
| Scope | Lab, package and command, and the web app |
| Uses | Recognising cards; line art and bleed; a collection of assets; own cards. All four; the phases follow this order |
| Downloads | All symbols and logos (about 335 small files), and the 30 most typical cards of about 30 kinds in large; more in the background as needed |
| Downloader | Copied from the grouping project and committed here; that project's code stays as it is. Its folder is linked here, and new images go into its cache by its own rules |
| Place | Main working directory |

## What is known (measured 2026-12-26)

- 24,113 cards have a small image (245 px). Without the rarity there are 1,239 kinds, 236 of them with 30 or more cards; only 59 kinds have 12 or more large images. Rarity splits kinds that look the same, so group by the 83 known layouts and the energy type instead.
- Borders: Base, Gym, Neo, Legendary Collection and e-Card have one yellow on nearly every card. BW, XY and SWSH are plain on most cards; the exceptions are probably full art. **Silver is not one colour**: along a side it varies by about 33 levels, but the same way on 77 to 84 % of the cards (sv, me, S, SV). So a border is compared as a colour profile around the card, not as one colour. DP, HGSS and Call of Legends vary most, and may stay "unclear".
- TCGdex lists 175 set symbols (12 of them from TCG Pocket or other digital and special sets) and 160 English logos.
- **The least certain part:** a set symbol is only about 10 px wide on a 245 px card (energy type and portrait are larger, so easier), and Scarlet & Violet cards print a set code in letters instead. Phase 3 measures this before anything is built on it.

## What may be published

The repository and the page are public. As for `layouts.npz` and `stamps.npz`: the package gets only edge averages, masks and border colour profiles, never a picture of a frame, symbol, logo or portrait. Frames, cut-outs, own cards and the collection stay in `out/`, for private use, and are not offered on the static page.

## Phases

**0. Setup.** Branch; plan, prompt (`34-prompt.md`), README row and todo pointers stored and committed.

**1. Collection and downloads**, `lab/collection/`:
- `data/collection`: a symlink to `~/privat/pkmn/cards-database-grouper`, ignored by git. `lab/layouts/common.py` uses it by default; `CARD_COLLECTION` still overrides it. `common.py` moves here, as borders and icons need it too.
- Own copy of the needed part of the grouping project's downloader (`download.py`, the index of `assets.py`, the preferred language of `cards.py`), committed here and in this project's code style. Left out: probing of unlisted paths and the asset diff. HTTP with the standard library, as in `logos.py`, so no new dependency. The rules (sources, rates, what TCGdex's FAQ asks for) are copied into `lab/collection/README.md`. The grouping project's code is not changed.
- Same strategy and same place: files go through the symlink to `cache/images/{lang}/{series}/{set}/{card}.high.png`, with the same row in its `manifest.sqlite` (URL, sha1 of `datas.json`, ETag). So both projects see the images, and neither loads one twice. Written to `.part` first, then renamed; stopping and going on is safe. This adds files and rows there and never changes existing ones.
- Rates as there: large images 1 worker and at least 1 s pause, back off on 429 and 5xx, honour `Retry-After`, a generic User-Agent, only listed images.
- `fetch.py` takes a list of cards; `frame.py --best 30` writes it. First about 30 kinds: the frequent ones per era, energy types and trainers mixed; up to 900 files, about 300 MB, 15 to 25 min, in the background while phase 2 goes on with the small images.
- More is loaded in the background as later phases need it (trainer Pokémon, energy cards, stamped cards), always through one queue, so only one download runs at a time. Each batch is announced with number, size and time.
- Symbols and logos (about 335 files, 8 min at one every 1.5 s) go through the same queue; the fetch part of [lab/stamps/logos.py](../../lab/stamps/logos.py) then uses it as well.
- Second source, named by the user on 2026-12-26 for recent releases: the TCG Live exports of malie.io ([index](https://cdn.malie.io/file/malie-io/tcgl/export/index.json), [notes](https://malie.io/static/)), with metadata and large pictures per card. Look at its usage rules first.

**2. Border styles**, `lab/borders/`:
- Profile: median colour across the band between 1 and 3 % of the width, sampled at fixed places around the card (each side by itself, corners left out).
- Group cards by profile and by the band's width (first long edge from outside, as in `art.refine`). Names given by eye on a contact sheet: yellow, silver, grey, gold (anniversary), none / art over the border.
- Result `borders.npz` (a few kB) and `src/card_straightener/borders.py`: `recognise(card) -> Border(kind, width, similarity)`; `None` when unclear.
- Test on cards that were not used, per series; the numbers go into the README of the lab folder.

**3. Icons**, `lab/icons/`:
- Marks (V, VMAX, VSTAR, ex, GX, EX, Prism Star, stage): fixed places per layout, so the average edge map over many cards, with the metadata (`suffix`, `stage`) as ground truth.
- **Energy type logos**: all 11 types (grass, fire, water, lightning, psychic, fighting, darkness, metal, fairy, dragon, colourless), in each drawing they had over the eras. Small ones beside the HP, in attack costs, weakness, resistance and retreat; large ones on basic energy cards (about 170 cards), which give the sharpest shape. The type beside the HP is recognised by shape and colour together, as the shapes are small; ground truth is `types`. The costs of attacks move from card to card, so they are cut out but not promised as a recognised value.
- **Trainer portraits** on trainers' Pokémon: Journey Together (45 cards with a small image: N, Hop, Iono, Lillie), Destined Rivals (121: Team Rocket, Ethan, Cynthia, Arven, Misty, Marnie, Steven), Ascended Heroes (66), and the older Gym Heroes and Gym Challenge (186: Brock, Misty, Erika and others). A portrait stays the same over the cards of one trainer, so it is found like the set logos of the stamps, at a fixed place per layout. The trainer in the card's name is the ground truth. First look at which sets really print one, also Team Aqua and Team Magma (EX, Double Crisis), and at trainers with only a few cards. Large images of these cards are loaded for it.
- Set symbols: TCGdex's files give the shape, the cards of a set the place. Searched only at the places where the layout prints it, with `stamps.agreement`.
- Stamps: add groups with enough cards (Staff, snowflake, Poké Ball League and others), if the images show the stamp: the metadata lists variants that the picture often does not show. Check before building.
- Cut-outs as transparent PNG in `out/icons/`.
- Measured per kind on cards held out: found, wrong, not found; at 245 and 600 px, and on the example cards.
- **Stop:** show the user the numbers. An icon kind with more than about 2 % wrong answers is left out or shown as a guess. If set symbols fail at 245 px, they are offered only for larger images, and the printed number (`ocr.py`, optional models) is the alternative.

**4. Command and module.** `src/card_straightener/info.py`: `inspect(card) -> CardInfo` joins `art.recognise`, `borders`, `icons` and `stamps.find`; each value has its similarity and place, and unknown is a valid answer. `card-straightener info IMAGE… [--json] [--check]`, modelled on [cli/art.py](../../src/card_straightener/cli/art.py). `--check` draws all found places on the card (text through `debug.put_text`): this is the debug picture of the new steps.

**5. Frames and text.**
- Ghosts of HP and damage: numbers that most cards share survive the median. Take the pixels of the detected text out on all cards, whether they differ or not, unless the layout prints the same word on nearly all cards (*weakness*, *retreat*). Small print the same way, with the large images.
- Align each card to the median frame before stacking (shift and scale of a few px): the likely reason for the blurred small labels.
- *Card minus frame*: tested for cards with an art window, against `lineart/text.letters` on about 30 cards. It needs the frame itself, so it can only work locally, from `out/frames`. If it is clearly better, it becomes an option of the command line only; otherwise the result is recorded and nothing is added.
- Line art: `remove_stamps` also removes marks and symbols inside the art, as its own option, off by default like the stamps.
- Bleed: `auto` uses *colour* when the border is known and closed, also where `is_uniform` says no because of the silver gradient. First compared on example cards; the bleed also exists in JavaScript with shared fixtures, so it is only changed if the gain is visible, and then in both.

**6. Own cards and collection.** `frame.py --art … --name … --hp … --text …`: text set with a free font into the places where the layout prints it, icons from `out/icons`. `lab/icons/catalogue.py` writes `out/catalogue/index.html`: frames, borders, icons, energy types and portraits, filtered by era, type and kind, with links to the PNG files. Local only.

**7. The page** `src/web/info.html`, `src/web/info/`, copied from `gallery/layout.html` as the [UI guide](../ui-style-guide.md#a-new-app) says.
- **Stop first:** two or three mockups, wide and phone; the user chooses.
- Picture with the places drawn on it (art window, border, icons, stamps), each switched on and off; side panel with the values, how sure they are, and *unknown* where nothing fits. *Save:* art window as PNG, values as JSON.
- Engine: the same Python in the worker (`detect/engine.js`, a call `info` in `browser.py`) and `POST /api/info` in [cli/webapp.py](../../src/card_straightener/cli/webapp.py). No model is needed, so the first use only loads Pyodide.
- Entries in `vite.config.mjs` (input, shortcut), home screen, app menu, icon.
- Not in this plan: correcting the window by hand, handing the picture to another app.

**8. Finish.** `docs/card-info.md`, README, UI and code guide where a convention changes, About list (TCGdex as source), todo.md, version 0.10.0 (`pyproject.toml`, `__init__.py`, `uv.lock`), outcome. Then ask how to merge (default: the user merges).

Each phase ends with passing checks, its box ticked, *Resume here* updated and a commit.

## Reused

The grouping project's downloader (copied), `lab/layouts/common.py`, `frame.kinds`, `frame.best`, `art.recognise`, `art.edge_vector`, `art.steps`, `stamps.agreement`, `stamps.edge_map`, `lineart/text.letters` and `fill`, `debug.titled` and `put_text`, `bundle.package_zip` (packs new `.npz` files; to be confirmed by a test), `ui/stage.js` and `ui/components.js`.

## Verification

- `tests/python/test_borders.py`, `test_icons.py`, `test_info.py`: synthetic cards with a plain, a gradient and no border; an icon found at another scale; an unknown card gives no guess; the data files hold no pictures.
- Downloader, against a local test server, without the network: goes on after an interruption, skips what is there, waits on 429, and writes rows that the grouping project's `is_current` accepts. Run on request, like the lab's other tests.
- `tests/web/info.test.js`; `tests/e2e/e2e_info.py --synthetic`, with the backend and static, at phone width, once with `slow_frames.py`, in a clean clone without models, and in `ci.yml`. `e2e_pwa.py`: the page opens offline.
- CPython and Pyodide give the same values (`scripts/pyodide/smoke.py`).
- Nothing else changes: `run_tests.py`, `npm run check`, all existing e2e scripts, `regression.py check`.
- All of these run as often as usual. Independent ones (lint, Python tests, web tests, types; e2e scripts on their own ports) start together in one call, but only as many as memory allows: the computer has 5 GB, about 1 GB free at the time of planning, so the line art e2e check and `regression.py` each run alone.
- Lab scripts: about a minute each, by sampling cards, caching vectors in `out/` and using a thread pool. The full collection is only used where a sample gives no reliable number (rare icons, the final error rates).
- By eye: contact sheets of borders, icons and 10 frames before and after; `info --check` on all flat example cards.
