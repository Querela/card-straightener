# Border styles

December 2026, phase 2 of [plan 34](../../docs/plans/34-frames-icons.md). Question: how many printed borders are there, and can a card's border be told from its image? The result, [borders.npz](../../src/card_straightener/borders.npz) (3 kB), holds colour profiles and no pictures; [borders.py](../../src/card_straightener/borders.py) compares a card with them, about 5 ms per card.

- **Kinds:** yellow (Base Set to Sword & Shield, in several shades), silver (Scarlet & Violet, Mega Evolution, Japanese cards), pale gold (HeartGold & SoulSilver, Call of Legends), grey (Scarlet & Violet ultra rares, Sword & Shield full-art V, Pokémon-ex of the EX series), dark grey (full-art EX), gold (secret rares and the anniversary reprints, some with the very same gradient), blue (Team Plasma) and pink (ACE SPEC).
- **A profile, not a colour:** a silver border changes by about 30 of 255 levels along a side, the same way on every card. So the colour is compared at 12 places of each side, and 70 % of them have to agree. From 95 % on the border counts as closed; below, art runs over a part of it, as on many *ex* cards. With 80 % as the limit, holo cards of the EX and Diamond & Pearl series were missed; 70 % added 68 cards in a sample of 4,430, and the 48 of them looked at all have the right colour.
- **Only the outermost strip** (2 to 4 px of a 244 px card) is compared. Borders are 1.6 to 4 % of the width; further in, a thin one has already ended. If nothing fits, 1 to 3 px is tried.
- **Where art runs over the border** (Pokémon V, EX, most ex) no profile fits, and the answer is *no border*.
- **Test** on the half of the cards that was not used (about 13,300): 0.5 % of the common and uncommon cards, which all have a border, get none. The kinds agree with what the series have; there is no ground truth for the shade itself.
- **Anniversary cards** are not in the collection, so their profile comes from eight examples and is not tested on others. LEGEND and BREAK cards lie on their side there and are not recognised.

```bash
# profiles -> borders.npz, contact sheet out/borders/borders.jpg (about 10 s, the first time 45 s)
uv run lab/borders/build.py
# table for the other half of the cards, ordinary cards without a border -> out/borders/none.jpg
uv run lab/borders/build.py test
```
