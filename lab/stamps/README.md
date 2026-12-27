# Stamp shapes

December 2026, phase 3 of [plan 30](../../docs/plans/30-lineart.md). Idea of the user: there are only a few stamps, mostly in the same area, so their masks can be prepared from the card images. The result, [stamps.npz](../../src/card_straightener/stamps.npz) (44 kB), holds a mask and an edge map for 21 set logos and the anniversary Pikachu (25 and 30), no pictures. [stamps.py](../../src/card_straightener/stamps.py) finds them without the collection or a connection; the line art removes them with `--remove-stamps`.

- **Set logos.** The prerelease promos come in fours per set, with art of their own, so there is no plain print to compare with. But the four share nothing except the stamp and the frame: align their corners, keep what is the same, take away what cards of other sets have there too.
- **Exact outline.** The logo files of TCGdex (`https://assets.tcgdex.net/en/{series}/{set}/logo.png`) are the same drawings. Fitted to the stamp, their transparent background gives the outline, used for 20 of 21 sets (Scarlet & Violet exists only as `logo.webp`). Temporal Forces has no English logo file, so it keeps the shape found from the cards, without the light frame bar below it. The files are downloaded once, see [lab/collection](../collection/README.md).
- **Pikachu.** The digits differ, and the anniversary cards share a golden border behind the ear, so its shape comes from its colours on one sharp scan. It is also searched turned to both sides (Greninja BREAK).
- **Search.** Correlation of edge maps on the whole card at 245 px width, only inside the stamp. All 97 stamped cards are found (lowest agreement 0.79), none of about 1,450 other cards comes above 0.62; the limit is 0.72. The stamped cards are those the shapes were made from, so new scans may score lower.

```bash
# shapes -> src/card_straightener/stamps.npz, out/stamps/stamps.jpg (about 35 s)
uv run lab/stamps/stamps.py
# are they found, and nothing on other cards (about 40 s)
uv run lab/stamps/check.py
```

Not covered: stamps of which the collection has only one or two pictures (Worlds, Winner, snowflake) or none (Mega Evolution promos, Staff, Pokémon Center). For these, `--mark remove:x,y` takes out the object at a point. Another set logo needs its cards in `GROUPS`.
