"""Rarity symbols: how large the drawn shapes are in each era, and how often `rarity.find` is right (plan 35).

  uv run lab/icons/rarity.py test    # `info.inspect` on random cards, small and large images (about 1.5 min)
  uv run lab/icons/rarity.py new     # the same on the sharp images of malie.io, for all symbols since Scarlet & Violet (about 1 min)
  uv run lab/icons/rarity.py sizes   # -> the sizes for PLACES in rarity.py, from half of the cards, and the errors on the others (about 2 min)

What a card has is taken from its metadata, which has errors: some sets print no symbol although TCGdex names a rarity.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # three processes with one thread each
import cv2
import numpy as np

from card_straightener import fields, rarity
from card_straightener.icons import Matcher
from card_straightener.info import inspect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import Card, cards, loosened
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "layouts"))
from eras import era

GRID = np.arange(3.6, 8.01, 0.2)  # px of fields.SIZE
MARGIN = 0.05  # a larger lead is not better
MOST = {"test": 6, "sizes": 20}  # cards per era, rarity and size of the image
MALIE = Path(__file__).resolve().parents[2] / "out" / "collection" / "malie"
EACH = 30  # cards per symbol in `new`
NEW = {  # what malie.io calls the symbols; "" none of those looked for
    "SOLID_CIRCLE": "Common", "SOLID_DIAMOND": "Uncommon", "SOLID_STAR": "Rare", "TWO_BLACK_STARS": "Double rare", "TWO_SILVER_STARS": "Ultra Rare",
    "GOLD_STAR": "Illustration rare", "TWO_GOLD_STARS": "Special illustration rare", "THREE_GOLD_STARS": "Hyper rare", "PINK_STAR": "ACE SPEC Rare",
    "SHINY_STAR": "Shiny rare", "TWO_SHINY_STARS": "Shiny Ultra Rare", "BLACK_WHITE_STARS": "Black White Rare", "PINK_GREEN_STARS": "Mega Attack Rare",
    "FOUR_POINT_STAR": "Mega Hyper Rare", "PIKACHU": "Pikachu Rare", "PURPLE_STAR": "Futuristic Rare", "TEAL_STAR": "Futuristic Rare", "RGB_RING": "RGB Rare",
    "BLACK_STAR_PROMO": "",
}
NO_SYMBOL = {"si1", "dv1", "bwp", "ru1"}  # sets without one


def truth(c: Card) -> str | None:
    """The name that `rarity.find` should give; "" no symbol, None: cannot be told."""
    kind = str(c.meta.get("rarity"))
    if c.lang != "en" or kind == "None":
        return None
    if kind == "Promo" or c.set["id"] in NO_SYMBOL:
        return ""
    if kind in ("Common", "Uncommon", rarity.AMAZING):
        return kind
    if era(c) == "sv":
        return kind if kind in NEW.values() else None
    return "Rare"


def chosen(most: int, seed: int) -> list[tuple[Card, str]]:
    """Random cards of each era and rarity, with which of their images."""
    groups = defaultdict(list)
    for c in cards():
        if era(c) and truth(c) is not None:
            for size in ("low", "high"):
                if getattr(c, size):
                    groups[era(c), truth(c), size].append((c, size))
    rng = np.random.default_rng(seed)
    return [g[i] for g in groups.values() for i in rng.permutation(len(g))[:most]]


def answer(job: tuple[Card, str]) -> tuple[str, str, str, str, str | None]:
    """(era, size, uid, what it is, the answer; "?" for a place without a name)."""
    cv2.setNumThreads(1)
    c, size = job
    info = inspect(loosened(c, cv2.imread(str(getattr(c, size)))))
    got = info.icons["rarity"].name if "rarity" in info.icons else "?" if "rarity" in info.fields else None
    return str(era(c)), size, c.uid, truth(c) or "", got


def test(jobs: list[tuple[Card, str]]) -> None:
    with ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(answer, jobs, chunksize=8))
    for size in ("high", "low"):
        some = [r for r in rows if r[1] == size]
        have, without = [r for r in some if r[3]], [r for r in some if not r[3]]
        named = [r for r in have if r[4] not in (None, "?")]
        wrong = [r for r in named if r[4] != r[3]]
        print(f"{size}: {len(have)} cards, answered {len(named) / len(have):.1%}, of these wrong {len(wrong) / len(named):.2%}, "
              f"on {len(without)} without a symbol {sum(r[4] is not None for r in without)}")
        print("   answered per era:", {e: f"{np.mean([r[4] not in (None, '?') for r in have if r[0] == e]):.0%}" for e in rarity.PLACES if any(r[0] == e for r in have)})
        print("   wrong:", [(r[2].split("/", 1)[1], r[3], r[4]) for r in wrong])


def both(job: tuple[Path, str]) -> tuple[str, str | None, str | None]:
    """(what it is, the answer on the image, and on a small one); "?" for a place without a name."""
    cv2.setNumThreads(1)
    img = cv2.imread(str(job[0]), cv2.IMREAD_UNCHANGED)
    img = np.where(img[..., 3:] > 127, img[..., :3], 128).astype(np.uint8)  # the corners are transparent
    out = []
    for card in (img, cv2.resize(img, (245, 342), interpolation=cv2.INTER_AREA)):
        info = inspect(card)
        out.append(info.icons["rarity"].name if "rarity" in info.icons else "?" if "rarity" in info.fields else None)
    return job[1], *out


def new() -> None:
    groups = defaultdict(set)
    for file in (MALIE / "lists").glob("*.json"):
        for c in json.loads(file.read_text()):
            path = MALIE / c.get("images", {}).get("tcgl", {}).get("png", {}).get("front", "-").split("/tcgl/")[-1]
            if (symbol := (c.get("rarity") or {}).get("icon")) and path.is_file():
                groups[NEW[symbol]].add(path)
    rng = np.random.default_rng(5)
    todo = [(sorted(g)[i], name) for name, g in groups.items() for i in rng.permutation(len(g))[:EACH]]
    with ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(both, todo, chunksize=4))
    for name in groups:
        some = [r[1:] for r in rows if r[0] == name]
        print(f"{name or 'none of them':26}{len(some):3}", *(f"{size}: right {sum(r[k] == (name or None) for r in some):2}, others {dict(Counter(r[k] for r in some if r[k] != (name or None)))}  "
                                                          for k, size in enumerate(("large", "small"))))


def patch(job: tuple[Card, str]) -> tuple[str, str, int, np.ndarray] | None:
    """(era, size, shape, the card around its symbol), if the symbol is where it is expected."""
    cv2.setNumThreads(1)
    c, size = job
    img = loosened(c, cv2.imread(str(getattr(c, size))))
    found = fields.recognise(img)
    if found is None or found.name != era(c) or found.category == "Sideways" or truth(c) not in rarity.NAMES.values():
        return None
    flat = rarity.flattened(img, fields.fit(img, found))
    got = rarity.look(flat, found, img.shape[1] >= rarity.SHARP)
    if got is None:
        return None
    x, y = (round((got[2][k] + got[2][k + 2] - 1) / 2) for k in (0, 1))
    far = rarity.HALF + 1
    flat = cv2.copyMakeBorder(flat, 0, far, 0, far, cv2.BORDER_REPLICATE)
    return found.name, size, list(rarity.NAMES.values()).index(truth(c) or ""), flat[y - far:y + far + 1, x - far:x + far + 1]


def sizes(jobs: list[tuple[Card, str]]) -> None:
    """For each era the three sizes with which each shape is ahead of the others most clearly, on large and small images."""
    with ProcessPoolExecutor(3) as pool:
        found = [p for p in pool.map(patch, jobs, chunksize=8) if p]
    matchers = {size: Matcher(np.stack([rarity.drawing(s, r, blur) for s in rarity.SHAPES for r in GRID])) for size, blur in zip(("high", "low"), rarity.BLUR)}
    for name in rarity.PLACES:
        data = {}
        for size, m in matchers.items():
            some = [(s, p) for e, z, s, p in found if (e, z) == (name, size)]
            if len(some) > 1:
                scores = np.stack([np.max([np.abs(m.scores(p[..., k])) for k in range(3)], axis=0).max((1, 2)) for _, p in some])
                data[size] = np.array([s for s, _ in some]), scores.reshape(len(some), 3, len(GRID))

        def leads(size: str, combo: tuple[int, ...], part: int) -> np.ndarray:
            shapes, scores = (a[part::2] for a in data[size])  # noqa: B023 - used at once
            own = np.arange(len(shapes))
            at = scores[:, np.arange(3), list(combo)].copy()
            mine = at[own, shapes].copy()
            at[own, shapes] = -1
            return mine - at.max(1)

        best = max(product(range(3, len(GRID) - 3), repeat=3), key=lambda c: sum(np.minimum(leads(z, c, 0), MARGIN).mean() - 0.1 * (leads(z, c, 0) < 0).mean() for z in data))
        print(f'"{name}": {tuple(round(float(GRID[i]), 1) for i in best)}', {z: f"{len(leads(z, best, 1))} others, wrong {(leads(z, best, 1) < 0).mean():.1%}" for z in data}, flush=True)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "test"
    if what == "new":
        sys.exit(new())
    todo = chosen(MOST[what], seed=21)
    print(len(todo), "images", dict(Counter(size for _, size in todo)), flush=True)
    {"test": test, "sizes": sizes}[what](todo)
