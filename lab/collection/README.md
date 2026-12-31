# The local card collection

Used by the experiments on [layouts](../layouts/README.md), [stamps](../stamps/README.md), borders and icons (plans [30](../../docs/plans/30-lineart.md) and [34](../../docs/plans/34-frames-icons.md)). It is a separate local project, `card-data` (until 2026-12-31 `cards-database-grouper`), with the metadata of about 42,800 cards from TCGdex and images of 26,700 of them (245 px wide, some also 600 px). Nothing in the package needs it.

```bash
# link it (or set CARD_COLLECTION to its folder); the link is ignored by git
ln -s ../../card-data data/collection
```

Pages and lists saved by hand are in its `extra-data/`: `webpages/`, `cardlists/` and the copy of tcg.mik.moe, `tcgmikmoe/`.

`common.py` reads its catalogue (`output/catalogue.sqlite`, tables explained in `src/pkmn_cards/catalogue/schema.sql` there): `cards()` gives each card with its metadata and image files, `records("tcgmikmoe")` or `records("malie")` the cards of another source. Corrections by hand are applied, and images known to be wrong are left out.

**Wrong images:** 154 Japanese cards had the image of an English card, because the ids of their sets differ only in upper and lower case (`SM10` and `sm10`, also SM12, SV10 and neo4). They had spoiled the templates of the GX mark. Since 2026-12-31 they belong to the English cards.

**Some scans are cut tighter:** about 14 of 600 px are missing on every side in Sun & Moon 1 to 7 and the promos of Black & White and Sun & Moon, while the other sets of these series have the whole border (9 instead of 4 px of 244). `loosened()` in `common.py` moves their print to the usual place. The series from EX to HeartGold & SoulSilver are all cut like that, so they agree among themselves.

## Download

The downloaders are in the card data project; their rules, rates and limits are in its `docs/images.md`. Ours, `fetch.py` and `malie.py`, went there on 2026-12-31 (plan [53](../../docs/plans/53-card-data.md)). The scripts here only choose which images an experiment needs:

```bash
# cards of which an icon still lacks large images -> out/collection/more.txt
uv run lab/collection/more.py
# kinds of cards whose empty frame was made from small images -> out/collection/frames.txt
uv run lab/collection/frames.py
cd data/collection
# large images (600 x 825 px, about 330 kB) of the cards in a list, about 1.4 s each; first with --dry-run
uv run pkmn-cards images fetch --list ../card-straightener/out/collection/more.txt --quality high --format png
# English cards that TCGdex has no picture of, from malie.io
uv run pkmn-cards malie fetch --missing
# then the images are known here, too
uv run pkmn-cards catalogue build
```

Images of malie.io (733 x 1024 px, transparent corners) are also below `out/collection/malie`, a link. On 2026-12-26 a selection was loaded for the frames and icons: up to 5 cards per kind of frame (1 for full art), 8 per trainer, 24 per new rarity symbol, and all of 30th Celebration. Credit malie.io in the About list if something made from its images is published.

The images are the publisher's: for private use, never in git or in the package.
