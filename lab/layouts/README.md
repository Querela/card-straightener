# Printed card layouts from a card image collection

December 2026, phase 3 of [plan 30](../../docs/plans/30-lineart.md). Question: can a collection of card images tell where a card has its art and where it prints text, without training a model? Yes: cards of one layout share the edges of their frame and labels, while the art differs, so the average edge map of a layout shows the frame alone.

The collection is a separate local project (`~/privat/pkmn/cards-database-grouper`, images from TCGdex, 245 px wide, with metadata); set `CARD_COLLECTION` for another place. It is only read, and only needed to rebuild the templates. The result, [layouts.npz](../../src/card_straightener/layouts.npz) (0.4 MB), is part of the package and holds averages of edges, no card art, so the browser needs neither the collection nor a connection.

## Result

- 10,187 sampled cards (English and Japanese, Base Set to Mega Evolution) form 82 layouts, and 15 Pokémon Prism Star one more. Marked by eye in `zones.py`: which are full art, and the windows of Pokémon ex, V, VMAX and VSTAR, whose art runs over the frame.
- The template finds the kind of card, but as an average it is up to 2 % of the height off. So each side of the window then moves to the frame line of the card itself, at its steepest point. On the example cards that is within 1 to 2 px, also on images 245 px wide.
- Anniversary reprints have the old layout, slightly smaller, inside a new border. So the card is also compared without its outer 1, 2 and 3 %; at 2 % all of them match their original series (Lugia: similarity 0.39 to 0.53, Misty: 0.49 to 0.73).
- Test with 600 cards that were not used: 1 unknown, a V-UNION quarter, which has no normal layout. By eye: 45 windows at double size and 47 full-art cards, no wrong one. A first check at 245 px had missed the 2 % offset, so check at double size.
- About 40 ms per card (native).
- Large lettering in the artwork (Mega Attack Rares) is told from printed text by its size and by where the layout prints text.

## Scripts

```bash
# group the cards by layout, about 1:40 min -> out/layouts/clusters.jpg
uv run lab/layouts/cluster.py
# text zones, about 2 min, cached in out/layouts/text/ (delete it after a new grouping)
uv run lab/layouts/zones.py text
# art windows -> zones-*.jpg; check them, then update FULL and STRICT
uv run lab/layouts/zones.py
# write layouts.npz, and test it on other cards -> test-framed.jpg, test-full.jpg
uv run lab/layouts/build.py
uv run lab/layouts/build.py test
```

## Empty frames

`frame.py` makes the empty frame of one kind of card (series, energy type, stage, rarity) with a transparent art window, from the median of its cards, and puts your own picture into it (`--art`). Detected letters are left out of the median where the cards differ. Tried on five kinds: good with 30 or more cards; with 12 (Base Set) traces of the text remain; numbers that most cards share (the last 0 of the HP) stay. Large images (600 px) are used if there are at least 12. The frames are the publisher's design, so they stay in `out/`, for private use.

## Ideas for later

Better layouts from corrected windows: `card-straightener art --json` prints the window it found; windows corrected by hand (planned for the line art page) could be collected in the same form and compared with, or averaged into, the templates.

The same templates could tell the picker the era and kind of a card, or whether a detected quadrilateral is a card at all and the right way up. Not tried yet.
