"""Are the stamps found, and none on cards without one? All cards of stamps.py, more with the same stamps that it did not use,
and 3,000 random others of all languages and categories. These also in the shape of a straightened card, which is a little taller.

  uv run lab/stamps/check.py   (about 1.5 min, 4 processes)
"""

from __future__ import annotations

import random
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np
from stamps import COLLECTION, GROUPS, LETTERED, MORE, PIKACHU, PLACED, load

from card_straightener import stamps

NAMES = [name for name, _, _ in stamps.known()]
LIMITS = np.array([stamps.limits()[name] for name in NAMES])
TALL = 88 / 63  # height / width of a card, as extract makes it


cv2.setNumThreads(1)  # before the processes are started, which would wait for the threads forever


def scores(file: Path) -> list[float]:
    card = cv2.imread(str(file))
    if abs(card.shape[0] / card.shape[1] - TALL) > 0.01:  # a catalogue picture
        card = cv2.resize(load(file), (stamps.WIDTH, round(stamps.WIDTH * TALL)), interpolation=cv2.INTER_CUBIC)
    seen = stamps.views(card)
    return [stamps.best(seen, stamp, limit)[0] for (_, stamp, _), limit in zip(stamps.known(), LIMITS)]


def main() -> None:
    cards = {COLLECTION / f: "Pikachu" if name in PIKACHU else name for name, files in GROUPS.items() for f in files}
    cards |= {COLLECTION / f: name for name, p in (PLACED | LETTERED).items() for f in p.files}
    unused = {COLLECTION / f: name for name, files in MORE.items() for f in files}
    pictures = sorted((COLLECTION / "cache/images").glob("*/*/*/*.low.webp"))
    others = [p for p in random.Random(1).sample(pictures, 3100) if p.parent.name not in ("swshp", "svp", "cel25") and p not in cards and p not in unused]
    with Pool(4) as pool:
        used, new, plain = (np.array(pool.map(scores, files, 5)) for files in (cards, unused, others))
    for what, values, names in (("used for the shapes", used, cards.values()), ("not used", new, unused.values())):
        found = defaultdict(list)
        for s, name in zip(values, names):
            found[name].append(max(float(v) for v, n in zip(s, NAMES) if n == name))
        print(f"{what}: {sum(v >= stamps.limits()[name] for name, f in found.items() for v in f)} of {len(values)} stamps found; lowest agreement per stamp:")
        print("  " + ", ".join(f"{name} {min(f):.2f} ({len(f)})" for name, f in found.items()))
    wrong = (plain >= LIMITS).any(1)
    print(f"{int(wrong.sum())} of {len(others)} other cards with a stamp; highest agreement per stamp:")
    print("  " + ", ".join(f"{name} {plain[:, [i for i, n in enumerate(NAMES) if n == name]].max():.2f}" for name in dict.fromkeys(NAMES)))
    for i in np.flatnonzero(wrong):
        k = int((plain[i] - LIMITS).argmax())
        print("  ", others[i], NAMES[k], f"{plain[i, k]:.2f}")


if __name__ == "__main__":
    main()
