"""`icons.find` on large images (600 px), with the templates from the other half of the cards.

  uv run lab/icons/build.py half && uv run lab/icons/large.py   # about 1 min
"""

from __future__ import annotations

import json
import time

import cv2
import numpy as np
from build import ERAS, OUT, SIZES, correct, half, half_file, truth
from regions import regions

from card_straightener import icons

MOST = 700


def main() -> None:
    found, _ = regions()
    used = half(found)
    merged: dict[str, np.ndarray] = {}
    for kind in SIZES:
        merged |= dict(np.load(half_file(kind)))
    icons.DATA = OUT / "half.npz"
    icons.known.cache_clear()
    np.savez_compressed(icons.DATA, **merged)
    todo = [c for c, u in zip(found, used) if not u and c.high and c.high.exists()]
    todo = [todo[i] for i in np.random.default_rng(0).permutation(len(todo))[:MOST]]
    result = [(c, icons.find(cv2.imread(str(c.high)), ERAS.get(c.series))) for c in todo[:1]]  # loads the templates
    start = time.perf_counter()
    result += [(c, icons.find(cv2.imread(str(c.high)), ERAS.get(c.series))) for c in todo[1:]]
    print(f"{len(result)} cards, {(time.perf_counter() - start) / len(result) * 1000:.0f} ms each")
    for kind in SIZES:
        rows = [(c, truth(kind, c), f[kind].name if kind in f else None) for c, f in result]
        have, none = [r for r in rows if r[1]], [r for r in rows if r[1] == "" and icons.known(kind, ERAS.get(r[0].series))]
        got = [r for r in have if r[2]]
        wrong = [r for r in got if not correct(r[1], r[2])]
        print(f"{kind:8} {len(have):4} cards: answered {len(got) / max(len(have), 1):6.1%}, of these wrong {len(wrong) / max(len(got), 1):6.2%},"
              f" on {len(none)} cards without {sum(bool(r[2]) for r in none) / max(len(none), 1):6.2%}")
        print("   ", [(c.uid.split("/", 1)[1], t, n) for c, t, n in wrong][:8])
        (OUT / f"doubtful-large-{kind}.json").write_text(json.dumps([(c.uid, t, n) for c, t, n in wrong]))


if __name__ == "__main__":
    main()
