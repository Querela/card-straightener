# Print bleed

Print shops cut cards from larger sheets, and the cut is never exact. *Bleed* is extra image beyond the cut line, so a cut that drifts shows a little more card instead of a sliver of white stock. A flat card image (an official scan, or a card straightened by `card-straightener extract` or the corner picker) ends exactly at the card edge and usually has transparent rounded corners, so it needs both: the corners squared and image added on every side.

Tools: `card-straightener bleed` (CLI, batch, comparison grid) and `src/web/bleed.html` (interactive, without the backend: GitHub Pages or any static server, offline once installed as an app). Plan and decisions: [plans/03-bleed.md](plans/03-bleed.md). Both use the same algorithms (`src/card_straightener/bleed.py`, `src/web/lib/bleed.js`) and produce identical pixels for every method except inpaint (see [Parity](#parity)).

## Conventions

- **Amount**: 1/8 inch (3.175 mm) per side is the de-facto standard for trading-card proxies. MakePlayingCards (MPC) expects 822 × 1122 px at 300 dpi for a poker-size card, which is the card plus 36 px of bleed on every side. Proxxied uses 1/8 in by default and recommends 300 dpi as the minimum, 600 dpi as good and 1200 dpi for final prints. Many European print shops ask for 3 mm. The default here is 1/8 in; presets: `mpc` (1/8 in) and `3mm`.
- **Do not double it**: when a service adds its own bleed (some MPC exporters do), send the card without bleed.
- **Safe area**: text and important art should stay as far inside the cut line as the bleed reaches outside it. The guides show this as a dashed line.

## Strategies

Common approaches in proxy tools (for example mpc-scryfall-upscayl, bleedy) and print software (for example Acrobat's preflight: stretch or mirror):

| Method | How | Good for | Weak spots |
| --- | --- | --- | --- |
| `replicate` | Stretch the outermost pixel row/column outward (corners: the corner pixel). | Plain borders, quick. | Any detail at the edge (lines, ornaments, holo texture) becomes visible streaks. |
| `mirror` | Reflect the border at the cut line (OpenCV `BORDER_REFLECT`). | Full-art and textured borders: texture continues without streaks. The usual choice for proxies. | Ornaments near the edge appear twice; a dark frame line just inside the edge is repeated outside. |
| `color` | Fill with the border colour, sampled from a band just inside the edge. `uniform`: one colour; `sides`: one per side; `along`: the median per position along the edge, smoothed, so a slow gradient continues. | Plain (yellow, silver, black) borders: the cleanest result. | Full-art cards: the art stops abruptly at the cut line. |
| `smear` | Continue the edge layer by layer, each pixel the mean of its already filled neighbours, so details soften with distance (`--smear-radius`: larger is softer). | Mixed borders where replicate streaks and mirror doubles. | Soft look; at large bleed close to replicate. |
| `inpaint` | OpenCV's Telea fast-marching inpainting of the bleed area. | Art with structure that should continue. | Slow on large cards (about 1 s at 300 dpi in the browser), smudgy at large bleed. |
| `auto` (default) | `color` (along the edge) when every side's border band is plain, else `mirror`. | Mixed batches. | A heuristic; check the grid or the compare view. |

`auto` calls a border plain when at least 90 % of the pixels in the sampled band of every side lie within 24 levels (per channel) of the along-the-edge colour profile at their position. If a band of 2 % of the width is not plain, one of 1 % is tried: the borders from EX to Platinum are hardly wider than 2 %, and mirrored bleed repeated a piece of the card there (plan 34: 91 of 612 cards tested changed; the metal pattern of HeartGold & SoulSilver still counts as not plain). A band set by hand is the only one tried. This accepts the slowly changing yellow of EX-era cards and rejects textured or ornamented borders. mpc-scryfall-upscayl uses the same split: colour bleed for uniform edges, mirror otherwise.

Learning-based outpainting would continue the art best, but needs a model and is out of scope.

## Model

1. **Known pixels**: the card's content. With transparency (`--corners alpha`) these are the pixels with alpha ≥ 250 (anti-aliased edge pixels are regenerated). Opaque images (`round`) use the standard rounded card outline: a pixel counts when its whole square lies inside the outline, with a corner radius of 4.7 % of the width. `none` keeps every pixel. `auto` picks alpha when the image has any transparency, else round.
2. **Inset** (`--inset`, *Ignore edge*): shrink the known area by this many px, to regenerate a white scan edge or a dark cut line instead of extending it. It also helps with cards straightened from photos whose corners are rounder than the standard outline: the background left in the corners would otherwise be mirrored into small star shapes at the bleed corners.
3. **Output**: the card plus bleed per side. Every unknown pixel (bleed, rounded corners, inset band) is generated; known pixels never change. The result is opaque with square corners.
4. **Band** (`--band`, *Sampled border*): how deep the border is sampled for colours and for the plain-border test (default 2 % of the card width; `auto` also tries 1 %).
5. For `replicate` and `mirror` the corners are squared first with the smear fill (radius 1), then the image is padded.

## Units and resolution

Lengths are `px`, `mm`, `in`, `pt` (1/72 in) or `%` (of the card width), and fractions work (`1/8in`). Give 1 to 4 values in CSS order (top right bottom left). Bleed is rounded to whole pixels.

Physical units need a resolution. A card's physical size is known, so by default the resolution is the one at which the image is exactly 63 mm wide (a 744 px wide card: 300 dpi). The dpi stored in the input file is ignored, because scans often carry a meaningless 72 or 96 dpi. `--dpi N` (*Resolution* on the page) resamples the card to its 63 mm width at N dpi first (744 px at 300 dpi), and `--width` resamples to a pixel width. The output records its dpi (PNG `pHYs`), so it prints at real size.

Example: a 245 px official scan has 98.8 dpi, so 1/8 in is 12 px. With `--dpi 300` the card becomes 744 × 1039 px and 1/8 in is 38 px (37.5 rounded up), so the result is 820 × 1115 px = 69.4 × 94.4 mm.

## Usage

```bash
uv run card-straightener bleed examples/SM8_EN_149.png                     # 1/8 in, auto -> out/bleed/SM8_EN_149.png
uv run card-straightener bleed out/cards --dpi 300 --bleed 3mm --method mirror
uv run card-straightener bleed card.png --bleed "2mm 3mm" --inset 2 --guides  # + card.guides.png with cut line and safe area
uv run card-straightener bleed examples --grid                             # out/bleed/grid.jpg: one row per card, one column per method
```

The page: open `bleed.html` on GitHub Pages, from `npm run preview`, or at `http://127.0.0.1:8765/bleed.html` when `card-straightener webapp` runs, then open, drop or paste a card. It works like the other two apps: the wheel or two fingers zoom, a drag moves, the minimap shows where you are, and `Alt` shows the keys on the buttons. *View: Compare methods* (`V`) shows every method with the current settings; click one to use it. *Guides* (`L`) shows the cut line and the safe area, never in the file. The ruler button measures on the result, in px and mm and with the distance to the cut line ([README](../README.md#measuring-in-all-apps)). Every setting can be undone, and `↺` takes a single one back to its default. Settings are remembered in the browser, and the sliders in the toolbar (`R`) keep them under a name ([presets](library.md#presets)). *Save: PNG* writes `<name>-bleed.png` with its dpi.

## Parity

The JS port follows the Python operation by operation: rounding is `floor(x + 0.5)`, medians take the lower middle element, and moving averages use the same cumulative sums. `replicate`, `mirror`, `color` and `smear` are identical to the pixel. `inpaint` is OpenCV's Telea in Python and a port of it in JS; they differ by about 0.4 levels on average. `tests/python/test_bleed.py` writes `tests/fixtures/bleed-fixtures.json` (a small synthetic card and the Python output per method), and `tests/web/bleed.test.js` checks the JS against it. After an intended change, regenerate the fixture with `UPDATE_BLEED_FIXTURES=1 uv run scripts/run_tests.py -k bleed`. `tests/e2e/e2e_bleed.py` checks the page in Chromium, including identical output on a real scan.

Resampling (`--dpi`, *Resolution*) is OpenCV area/cubic in Python and the browser's high-quality scaling on the page, so the outputs differ slightly there.

## Sources

- [Proxxied: 1200 DPI proxy cards, print resolution and bleed](https://proxxied.com/guides/1200-dpi-proxy-cards)
- [PipGlyph: how to print proxy MTG cards](https://www.pipglyph.com/articles/how-to-print-proxy-mtg-cards) (MPC 822 × 1122 px at 300 dpi)
- [mpc-scryfall-upscayl](https://github.com/PuneetSSandhu/mpc-scryfall-upscayl) (corner fill, colour bleed for uniform edges, mirror otherwise)
- [Inexorable Fate: MPC help](https://inexorablefate.com/help) (mirrored bleed with bleedy, 36 px at 300 dpi)
- A. Telea, *An Image Inpainting Technique Based on the Fast Marching Method*, Journal of Graphics Tools 9(1), 2004
