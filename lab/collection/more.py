"""Which cards to load in large next, for the icons: those of which fewer than MOST large images are there.

  uv run lab/collection/more.py   # -> out/collection/more.txt, for `pkmn-cards images fetch --list` (README.md)
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "icons"))
from build import FULL, mark, truth
from common import ROOT, cards

MOST = 12  # large images per icon and series
MODERN = {"sv", "me"}  # English ones come from malie.io, sharper

ACE_SPEC = {"Computer Search", "Dowsing Machine", "Gold Potion", "Life Dew", "Master Ball", "Rock Guard", "Scoop Up Cyclone", "Scramble Switch",
            "Crystal Edge", "Crystal Wall", "G Booster", "G Scope", "Victory Piece"}  # of Black & White, whose rarity does not say it
# Kinds of cards with a mark of their own.
SPECIAL = {
    "TAG TEAM": lambda c: c.meta.get("suffix") == "TAG TEAM-GX",
    "Prism Star": lambda c: "◇" in c.name,
    "BREAK": lambda c: "BREAK" in c.name,
    "LEGEND": lambda c: "LEGEND" in c.name,
    "ACE SPEC": lambda c: c.meta.get("rarity") == "ACE SPEC Rare",
    "ACE SPEC BW": lambda c: c.series == "bw" and c.name in ACE_SPEC,
    "Radiant": lambda c: c.meta.get("rarity") == "Radiant Rare",
    "Amazing Rare": lambda c: c.meta.get("rarity") == "Amazing Rare",
    "Star": lambda c: c.series in ("ex", "pop") and c.name.endswith((" Star", "★")),
    "Rapid Strike": lambda c: "Rapid Strike" in c.name,
    "Single Strike": lambda c: "Single Strike" in c.name,
    "Plasma": lambda c: c.series == "bw" and "Plasma" in c.name,
}


def main() -> None:
    groups = defaultdict(list)
    for c in cards():
        for name, fits in SPECIAL.items():
            if c.lang == "en" and fits(c):
                groups["special", name].append(c)
        rarity = c.meta.get("rarity") or ""
        if (c.series in MODERN and c.lang == "en") or c.lang not in ("en", "ja") or rarity in FULL or c.series == "tcgp":
            continue
        if c.meta["category"] == "Energy" and c.type == "Normal":
            groups["energy", c.series, c.name].append(c)  # the large symbol
        for kind in ("type", "stage", "rule", "leader"):
            if (name := truth(kind, c)) and (kind != "type" or not mark(c)):
                groups[kind, c.series, name].append(c)
    chosen: dict[str, None] = {}
    for found in groups.values():
        there = sum(bool(c.high) or c.uid in chosen for c in found)
        left = [c for c in found if not c.high and c.uid not in chosen]
        n = min(max(MOST - there, 0), len(left))
        for i in np.unique(np.linspace(0, len(left) - 1, n).astype(int)) if n else ():
            chosen[left[i].uid] = None
    file = ROOT / "out" / "collection" / "more.txt"
    file.write_text("\n".join(chosen))
    print(len(chosen), "cards ->", file.relative_to(ROOT))


if __name__ == "__main__":
    main()
