# The local card collection

Used by the experiments on [layouts](../layouts/README.md), [stamps](../stamps/README.md), borders and icons (plans [30](../../docs/plans/30-lineart.md) and [34](../../docs/plans/34-frames-icons.md)). It is a separate local project, `cards-database-grouper`, with the metadata of about 42,800 cards from TCGdex and images of 26,700 of them (245 px wide, some also 600 px). Nothing in the package needs it.

```bash
# link it (or set CARD_COLLECTION to its folder); the link is ignored by git
ln -s ../../cards-database-grouper data/collection
```

`common.py` reads it: `cards()` gives each card with its metadata and image files.

**Wrong images:** 154 Japanese cards have the image of an English card, because the ids of their sets differ only in upper and lower case (`SM10` and `sm10`, also SM12, SV10 and neo4). `cards()` leaves them out. Before that they had spoiled the templates of the GX mark.

**Some scans are cut tighter:** about 14 of 600 px are missing on every side in Sun & Moon 1 to 7 and the promos of Black & White and Sun & Moon, while the other sets of these series have the whole border (9 instead of 4 px of 244). `loosened()` in `common.py` moves their print to the usual place. The series from EX to HeartGold & SoulSilver are all cut like that, so they agree among themselves.

## Download

`fetch.py` is made from the downloader of that project, without its search for unlisted images, and keeps its strategy:

```bash
# large images (600 x 825 px, about 330 kB) of the cards in a list, about 1.4 s each
uv run lab/collection/fetch.py cards out/layouts/typical.txt
# 318 set symbols and English set logos -> out/collection/, about 8 min
uv run lab/collection/fetch.py symbols
# against a server on this computer, on request
uv run pytest lab/collection/tests
```

- **Sources:** `https://assets.tcgdex.net/{lang}/{series}/{set}/{card}/{quality}.{format}`, set logos `/{lang}/{series}/{set}/logo.{format}`, symbols `/univ/{series}/{set}/symbol.{format}`. Only what `datas.json` lists is asked for.
- **What TCGdex asks for** (checked 2026-12-23 by the grouping project): no published rate limit, but "please be considerate", and for larger needs "cache responses locally rather than fetching the same data repeatedly" ([FAQ](https://tcgdex.dev/faq)). The [terms](https://www.tcgdex.net/terms-and-conditions) say nothing about automated downloads.
- **So:** one connection, at least 1 s pause after a large image and 1.5 s after a symbol; on 429 and 5xx it waits, longer each time or as long as `Retry-After` says; any other error stops it. Each file is loaded once. A second call waits until the first is done.
- **Where:** card images go into the collection's own cache with a row in its `manifest.sqlite`, so that project sees them too. Existing files and their rows are never changed.
- **Which ones next:** `more.py` lists the cards of which an icon still lacks large images (1,404 on 2026-12-26, 0.46 GB), `frames.py` those of the kinds in the catalogue whose empty frame was made from small images (108 kinds, 2,568 cards on 2026-12-27, 0.85 GB).
- **Resume:** files are written in one step; stop and start again at any time.

## malie.io

Sharper images (733 x 1024 px, transparent corners) with metadata of the English sets since Scarlet & Violet, 30th Celebration included, which TCGdex has no images of. `malie.py` loads a selection:

```bash
# what the selection holds and how much space it takes
uv run lab/collection/malie.py cards --dry-run
# load it -> out/collection/malie/
uv run lab/collection/malie.py cards
```

- **Rules contradict each other** (checked 2026-12-26): the site offers its data "for easier scraping" and asks for a credit, but the `robots.txt` of its image server excludes all automated access. Decision of the user: targeted loading is fine, not everything, at most 2 GB for now. The script stops at that limit. On 2026-12-27 the user raised the limit for all images that plan 34 loads, from both sources together, to 5 GB.
- **Size:** all 5,317 English pictures would be about 3.2 GB (0.6 MB each). The selection is 1,767 pictures, about 1 GB: up to 5 cards per kind of frame (1 for full art), 8 per trainer, 24 per new rarity symbol, and all of 30th Celebration.
- **Rate:** one connection, 1.5 s pause after each file, backing off as above; each file is loaded once.
- **Where:** `out/collection/malie/`, not the shared collection, whose manifest only knows TCGdex.
- **Credit:** malie.io, to be named in the About list if something made from its images is published.

The images are the publisher's: for private use, never in git or in the package.
