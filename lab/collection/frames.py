"""Which cards to load in large next, for the empty frames: the most typical ones of each kind in the catalogue that
has fewer than ENOUGH large images. Their frames were made from the small images, with smears in the lower rows.

  uv run lab/collection/frames.py [SERIES …]   # -> out/collection/frames.txt, for `pkmn-cards images fetch --list` (README.md)
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "lab" / name) for name in ("icons", "layouts", "collection")]
import frame  # noqa: E402
from catalogue import wanted  # noqa: E402

MOST = 30  # large images per kind: enough for a clean median, with a few left out that look different


def main() -> None:
    chosen: dict[str, None] = {}
    kinds = 0
    for kind in wanted():
        if sys.argv[1:] and kind[1] not in sys.argv[1:]:
            continue
        found = [c for k, group in frame.kinds().items() if k[:5] == kind[:5] and k[5] in ("Common", "Uncommon") for c in group]
        chosen_images = frame.files(found)
        if chosen_images and chosen_images[0][1] == chosen_images[0][0].high:
            continue
        kinds += 1
        names: Counter[str] = Counter()
        there = sum(bool(c.high) for c in found)
        for _, card in frame.best([c for c in found if c.low], len(found)):
            name = card.name.split()[0]
            names[name] += 1
            if not card.high and names[name] <= frame.SAME_NAME and there < MOST:
                chosen[card.uid] = None
                there += 1
        print(" ".join(kind), there)
    file = ROOT / "out" / "collection" / "frames.txt"
    file.write_text("\n".join(chosen))
    print(kinds, "kinds,", len(chosen), "cards ->", file.relative_to(ROOT))


if __name__ == "__main__":
    main()
