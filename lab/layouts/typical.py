"""The list of large images worth having: the most typical cards of the frequent kinds of every era.

  uv run lab/layouts/typical.py  ->  out/layouts/typical.txt, for `pkmn-cards images fetch --list` (lab/collection/README.md)
"""

from __future__ import annotations

from collections import Counter

from frame import ENOUGH, best
from common import ROOT, Card, cards

PER_KIND = 22
ORDINARY = {"Common", "Uncommon", "Rare", "Holo Rare", "Rare Holo", "None", None}  # with a regular frame
ERAS = ("base", "neo", "ecard", "ex", "dp", "hgss", "bw", "xy", "sm", "swsh", "sv", "me")
# Kinds with a frame of their own: series, field of the metadata, its value.
SPECIAL = (("sv", "rarity", "Double rare"), ("sv", "rarity", "Illustration rare"), ("swsh", "rarity", "Holo Rare V"), ("sm", "suffix", "GX"),
           ("xy", "suffix", "EX"))


def chosen(found: list[Card]) -> dict[str, list[Card]]:
    """Per era a basic Pokémon of an energy type that few eras before had, the evolutions of another type, and the
    most frequent kind of trainer; then the special kinds."""
    out, types = {}, Counter()
    for era in ERAS:
        regular = [c for c in found if c.series == era and c.folder == "data" and c.meta.get("rarity") in ORDINARY]
        pokemon = [c for c in regular if c.meta["category"] == "Pokemon" and not c.meta.get("suffix") and not c.trainer]
        for stage, wanted in (("Basic", ("Basic",)), ("evolved", ("Stage1", "Stage2"))):
            groups = {}
            for c in pokemon:
                if c.meta.get("stage") in wanted:
                    groups.setdefault(c.type, []).append(c)
            enough = {t: g for t, g in groups.items() if len(g) >= ENOUGH + 8}
            if enough:
                t = min(enough, key=lambda t: (types[t], -len(enough[t])))
                types[t] += 1
                out[f"{era} {t} {stage}"] = enough[t]
        groups = {}
        for c in regular:
            if c.meta["category"] == "Trainer":
                groups.setdefault(c.type, []).append(c)
        if groups:
            t = max(groups, key=lambda t: len(groups[t]))
            out[f"{era} {t}"] = groups[t]
    for era, field, value in SPECIAL:
        out[f"{era} {value}"] = [c for c in found if c.series == era and c.folder == "data" and c.meta.get(field) == value]
    return {k: v for k, v in out.items() if len(v) >= ENOUGH}


def main() -> None:
    uids, missing = [], 0
    for name, found in chosen(cards()).items():
        top = [c for _, c in best(found, PER_KIND)]
        new = [c for c in top if not c.high]
        uids += [c.uid for c in top]
        missing += len(new)
        print(f"{name:32} {len(found):4} cards, {len(new):2} of {len(top)} large images missing")
    file = ROOT / "out" / "layouts" / "typical.txt"
    file.write_text("\n".join(uids))
    print(f"{len(uids)} cards, {missing} to load -> {file.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
