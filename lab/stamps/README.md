# Stamp shapes

December 2026, phase 3 of [plan 30](../../docs/plans/30-lineart.md). Idea of the user: there are only a few stamps, mostly in the same area, so their masks can be prepared from the card images. The result, [stamps.npz](../../src/card_straightener/stamps.npz) (67 kB), holds a mask and an edge map for 21 set logos, the anniversary Pikachu (25 and 30) and 13 other stamps, no pictures. [stamps.py](../../src/card_straightener/stamps.py) finds them without the collection or a connection; the line art removes them with `--remove-stamps`.

- **Set logos.** The prerelease promos come in fours per set, with art of their own, so there is no plain print to compare with. But the four share nothing except the stamp and the frame: align their corners, keep what is the same, take away what cards of other sets have there too.
- **Exact outline.** The logo files of TCGdex (`https://assets.tcgdex.net/en/{series}/{set}/logo.png`) are the same drawings. Fitted to the stamp, their transparent background gives the outline, used for 20 of 21 sets (Scarlet & Violet exists only as `logo.webp`). Temporal Forces has no English logo file, so it keeps the shape found from the cards, without the light frame bar below it. The files are downloaded once, see [lab/collection](../collection/README.md).
- **Pikachu.** The digits differ, and the anniversary cards share a golden border behind the ear, so its shape comes from its colours on one sharp scan. It is also searched turned to both sides (Greninja BREAK).
- **Other stamps** (`PLACED`, [plan 54](../../docs/plans/54-structure-stamps.md)). Each starts from its place on one card, given by hand. That sample was compared with all 26,674 small images of the collection (3 min) and the finds were looked at. The metadata does not name them reliably: 57 cards show the *Pokémon League* stamp, most of them in ordinary sets, and one listed with *Worlds 2004* shows none.

  | Stamp | Made from | Other cards with it | Lowest agreement on these |
  | --- | --- | --- | --- |
  | Pokémon League | 16 | 41 | 0.76 |
  | Pokémon Card Gym (Japanese, Chinese and Thai print) | 7 | 21 | 0.76 |
  | World Championships (2018, 2022 to 2024; the year is not compared) | 4 | 7 | 0.79 |
  | Battle Road (`BW29` to `BW31`) | 3 | none | |
  | Play! Pokémon | 1 | none | |

- **Letters and icons only** (`LETTERED`). Winner, Prerelease, Battle Road, the snowflakes and the shops have no plate, so a rectangle would take the art around them along. They are cut out by the colour of their ink (gold, red, black, white), and the mask is filled around the icon. Most of their pictures were saved by the user by hand ([wanted.md](wanted.md)); `saved.py` straightens them first. Crooked ones are not used for the shape, only to try it.

  | Stamp | Made from | Lowest agreement | Highest elsewhere | Limit |
  | --- | --- | --- | --- | --- |
  | Winner | 4 | 0.65 | 0.35 | 0.43 |
  | Snowflake, white | 3 | 0.67 | 0.26 | 0.35 |
  | Snowflake, golden | 2 | 0.86 | 0.36 | 0.45 |
  | Prerelease | 3 | 0.58 | 0.35 | 0.42 |
  | Pokémon Center | 3 | 0.64 | 0.44 | 0.52 |
  | GameStop | 3 | 0.73 | 0.60 | 0.68 |
  | EB Games | 2 | 0.80 | 0.52 | 0.58 |
  | McDonald's | 2 | 0.82 | 0.58 | 0.65 |

  *Highest elsewhere* is from the 3,043 other cards of `check.py`; each limit is also at least 0.05 above the best of all 29,320 other small pictures of the collection. Cards that a shape was made from agree better than new ones: patterns from all but one of the cards found the left out one with only 0.22 to 0.34 (Prerelease) and 0.30 to 0.43 (Pokémon Center). So new cards with these stamps may be missed until more pictures are there.
- **Search.** Correlation of edge maps on the whole card at 245 px width, only inside the stamp. All 150 cards that the shapes were made from are found, 71 of 73 others with these stamps (missing: a crooked *EB Games* and a hardly visible McDonald's *M*), and nothing wrong on 3,043 random cards of all languages and categories: the three that `check.py` reports are energies of Black & White with a real *Pokémon League* stamp. The limit is 0.72, for stamps with thin letters lower (`limits`). On 622 straightened photos 29 stamps are found, all of them the anniversary Pikachu that is printed there. It takes about 100 ms.
- **Two heights.** A straightened card is 1.5 % taller than the catalogue pictures, which costs thin letters up to 0.1 of their agreement. So a stamp that comes close to its limit is compared in both shapes.

```bash
# pictures saved by hand -> straightened, out/stamps/saved/ (about 75 s; needed once, and after new pictures)
uv run lab/stamps/saved.py
# shapes -> src/card_straightener/stamps.npz, out/stamps/stamps.jpg (about 40 s)
uv run lab/stamps/stamps.py
# are they found, and nothing on other cards (about 2 min)
uv run lab/stamps/check.py
```

Not covered ([wanted.md](wanted.md) lists what is missing): stamps without a usable picture, such as Regional Championships, Professor Program or Staff. Left out: *Worlds 07* (`DP05`) and the first movie (`basep/2`), each on a single card. For these, `--mark remove:x,y` takes out the object at a point. Another set logo needs its cards in `GROUPS`, a stamp with a plate an entry in `PLACED`, one of letters an entry in `LETTERED`.
