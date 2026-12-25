"""Are the stamps found, and none on cards without one? All cards of stamps.py and about 1,450 random others.

  uv run lab/stamps/check.py   (about 40 s, 5 processes)
"""

from __future__ import annotations

import random
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np
from stamps import COLLECTION, GROUPS, PIKACHU, load

from card_straightener import stamps

NAMES = [name for name, _, _ in stamps.known()]


def scores(file: Path) -> list[float]:
    cv2.setNumThreads(1)
    edges = stamps.edge_map(load(file))
    return [float(stamps.agreement(edges, stamp).max()) for _, stamp, _ in stamps.known()]


def main() -> None:
    cards = {COLLECTION / f: "Pikachu" if name in PIKACHU else name for name, files in GROUPS.items() for f in files}
    pictures = sorted((COLLECTION / "cache/images/en").glob("*/*/*.low.webp"))
    others = [p for p in random.Random(1).sample(pictures, 1500) if p.parent.name not in ("swshp", "svp", "cel25")]
    with Pool(5) as pool:
        stamped, plain = np.array(pool.map(scores, cards, 5)), np.array(pool.map(scores, others, 20))
    right = [NAMES[s.argmax()] == name and s.max() >= stamps.SURE for s, name in zip(stamped, cards.values())]
    print(f"{sum(right)} of {len(cards)} stamps found, lowest agreement {stamped.max(1).min():.2f}")
    top = plain.max(1)
    print(f"{int((top >= stamps.SURE).sum())} of {len(others)} other cards with a stamp, highest agreement {top.max():.2f}")


if __name__ == "__main__":
    main()
