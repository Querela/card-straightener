# Printed card layouts from a card image collection

December 2026, phase 3 of [plan 30](../../docs/plans/30-lineart.md). Question: can a collection of card images tell where a card has its art and where it prints text, without training a model? Yes: cards of one layout share the edges of their frame and labels, while the art differs, so the average edge map of a layout shows the frame alone.

The collection is a separate local project (images from TCGdex, 245 px wide, with metadata), see [lab/collection](../collection/README.md). It is only read, and only needed to rebuild the templates. The result, [layouts.npz](../../src/card_straightener/layouts.npz) (0.4 MB), is part of the package and holds averages of edges, no card art, so the browser needs neither the collection nor a connection.

## Result

- 10,187 sampled cards (English and Japanese, Base Set to Mega Evolution) form 82 layouts, and 15 Pokémon Prism Star one more. Marked by eye in `zones.py`: which are full art, and the windows of Pokémon ex, V, VMAX and VSTAR, whose art runs over the frame.
- The template finds the kind of card, but as an average it is up to 2 % of the height off. So each side of the window then moves to the frame line of the card itself, at its steepest point. On the example cards that is within 1 to 2 px, also on images 245 px wide.
- Anniversary reprints have the old layout, slightly smaller, inside a new border. So the card is also compared without its outer 1, 2 and 3 %; at 2 % all of them match their original series (Lugia: similarity 0.39 to 0.53, Misty: 0.49 to 0.73).
- Test with 600 cards that were not used: 1 unknown, a V-UNION quarter, which has no normal layout. By eye: 45 windows at double size and 47 full-art cards, no wrong one. A first check at 245 px had missed the 2 % offset, so check at double size.
- About 40 ms per card (native).
- **Also used by `extract`:** the average edges in `layouts.npz` and `eras.npz` (made by `eras.py --averages`) are the known designs with which outlines are checked ([approach.md](../../docs/approach.md)). After new averages, run `uv run scripts/regression.py check`.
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

`frame.py` makes the empty frame of one kind of card (series, energy type, stage, rarity) with a transparent art window, from the median of its cards, and puts your own picture into it (`--art`). How the text is taken out: see "Cleaner frames" below. Good with 30 or more cards; with 12 traces of the text remain. Large images (600 px) are used if there are at least 12. `typical.py` lists the most typical cards of the frequent kinds, to load their large images. The frames are the publisher's design, so they stay in `out/`, for private use.

## Own cards

`own.py` sets your own texts and picture on an empty frame: name, HP, attacks with their costs, abilities, weakness, retreat, the text of a trainer card and more, where cards of that kind print them. It makes the frame if it is not there. The energy symbols come from the cut-outs ([lab/icons](../icons/README.md)), the font is Cabin (OFL), a free one that is similar to the printed one. Long names get narrower letters, and much text gets smaller ones. The result, `out/own/<name>.png`, is 1200 × 1650 px, so *print bleed* can take it as it is.

```bash
uv run lab/layouts/own.py --series sv --type Grass --art picture.png --name Mossling --hp 60 --attack "GC | Long Nap | 30+ | Flip a coin." --weakness "R ×2" --retreat 1
```

- **For private use only.** The set code, the number and the copyright line of the original cards are taken out, and the card says that it is a custom one.
- Tried with Scarlet & Violet, Sword & Shield, Sun & Moon, Black & White and Base Set. Old sets have few cards of a kind (`--stage any` helps) and only small images, so their frames are blurred.
- Not included: rule marks (ex, V), set symbols, white letters for dark cards.

## Ideas for later

Better layouts from corrected windows: `card-straightener art --json` prints the window it found; windows corrected by hand (planned for the line art page) could be collected in the same form and compared with, or averaged into, the templates.

The same templates could tell the picker the era and kind of a card, or whether a detected quadrilateral is a card at all and the right way up. Not tried yet.

## Cleaner frames (plan 34, December 2026)

`frame.py` first took the median of the cards without the letters that a text detector found. The "0" of the HP and of the damage, the costs of the attacks and the names stayed as ghosts, as they are at the same place on every card, and labels were half erased, as the cards did not lie exactly on each other. Now:

- **Alignment:** each card is moved and scaled by up to 5 px so that the 40 clearest patches of the frame fit; scans that are cut tighter are corrected first ([lab/collection](../collection/README.md)). This alone makes labels such as *BASIC* and *weakness* sharp.
- **The real background instead of a blur** (feedback of the user, 2026-12-27): the places of the texts per era come from [fields.py](../../src/card_straightener/fields.py). In each of them, some cards have a letter at a pixel and others show what is behind it. What differs from the background is taken out per card, the background is made from the rest, and this is done three times. Where at least 60 % of the cards agree, nothing is taken out, so lines of the frame stay.
- **More cards for the same background:** other stages and rarities of the same series and energy type are added for the fields below the art, which are the same on them. Cards of another design are left out: the first EX sets print the lower rows 6 mm higher than the later ones, and the average of both was blurred.
- **Letters that all cards share** (HP and the "0" of its number, x2, the dot of the rarity) never show their background. They are found by their thin strokes and filled: thin holes with the piece of the same field whose surroundings fit best, like a clone stamp, thick ones smoothly.
- **Metal bars** change their colour only from row to row, so gaps are filled with the colour of the row.
- **Evolved Pokémon are a piece on the Basic frame** (idea of the user, 2026-12-27): `--stage Stage1` makes the frame of both, keeps only what differs near the stage label, the picture of the previous stage and the line "Evolves from", and lays that on the Basic frame. So kinds with few evolved cards get the good background of the Basic ones. The picture of the previous stage is a hole of its own, and labels that reach into the art window (HGSS, DP) stay.
- **At most two cards of one Pokémon:** DP has 28 Unown with the same grey oval, which stayed in the median.
- **Large and small images together** (`repaired`): of the series before Black & White a kind has only 20 to 30 large images, and behind its texts there are clouds. Where every one of these cards has a letter, a patch stayed that was too light. So there the text areas come from the frame of all small images wherever the two clearly differ; the rest stays sharp.
- **Without the 1st edition stamp** (`unstamped`): the images of Jungle to Neo Destiny all have it. Base Set and Base Set 2 have the same design and mostly no stamp, so its place comes from their cards of the same energy type, matched in colour to the frame above and below.
- **What reaches the left end of a field is no letter.** On Scarlet & Violet Metal the dark side of the header was taken for one and erased, which made a straight step of the curved edge.
- **Not one frame for all:** `--stage` and `--rarity` choose the kind, as a frame with a picture of the previous stage and one without are different designs.
- **Result**, looked at for ten kinds: Scarlet & Violet, Sword & Shield, Sun & Moon, Black & White and the trainer cards are empty and keep the texture of the background. Older ones, first made from 245 px images, now come from large ones as well (27 December 2026); Base Set still shows the edges of the fields at the bottom. A frame takes 4 to 9 s.

## Exact text as card minus frame (plan 34, December 2026)

`minus.py` subtracts the empty frame from a card, so only what is printed on it stays. Tested on ten cards each of three kinds against `lineart/text.letters`, which the line art uses: the letters were marked and filled, and the places of the texts compared with a second frame from other cards. Pixels in which the difference is still visible:

| Kind | Nothing removed | `letters()` | Card minus frame |
| --- | --- | --- | --- |
| Scarlet & Violet, grass (600 px) | 7.4 % | 5.2 % | 1.8 % |
| Sword & Shield, water (245 px) | 9.3 % | 4.6 % | 3.7 % |
| Black & White, fire (245 px) | 10.1 % | 4.9 % | 1.6 % |

- **Clearly better, but not where the line art needs it.** It also finds the costs, the damage and the energy types, which are no lines of text. But a frame has nothing to subtract over the artwork, and the line art removes text only there. On full art cards there is no frame at all. So it did not become an option of `card-straightener lineart`.
- It marks points of the background texture and a thin line around the art as well, as no card lies exactly on the frame. For an empty card, `frame.py` is the better way.
