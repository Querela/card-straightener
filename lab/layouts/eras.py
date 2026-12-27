"""The model that tells the era and the kind (Pokémon, Trainer, Energy, sideways) of a card from its edges.

  uv run lab/layouts/eras.py   # -> src/card_straightener/eras.npz, and how well it does on cards that were not used (about 1 min)

Linear, one weight per place and answer, fitted by least squares; every kind counts the same, however many cards it has.
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from card_straightener.art import edge_vector
from card_straightener.fields import DATA, features

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import Card, cards, loosened

ERAS = {"base": "base", "gym": "base", "lc": "base", "neo": "neo", "ecard": "ecard", "ex": "ex", "dp": "dp", "pl": "dp", "hgss": "hgss", "col": "hgss",
        "bw": "bw", "xy": "bw", "sm": "sm", "SM": "sm", "swsh": "swsh", "S": "swsh", "sv": "sv", "SV": "sv", "me": "sv"}
DOTTED = {"ex1", "ex2", "ex3", "np"}  # sets with a dot code at the lower edge
MOST = 700  # cards per era and kind; every fourth is kept for the test
MEAN = 150  # cards for the average edges
EVEN = 0.03  # how much large weights are held back


def era(c: Card) -> str | None:
    name = ERAS.get(c.series)
    return "ex-e" if name == "ex" and c.uid.split("/")[-2] in DOTTED else name


def main() -> None:
    cv2.setNumThreads(1)
    groups = defaultdict(list)
    for c in cards():
        if c.low and (name := era(c)):
            sideways = "BREAK" in c.name or "LEGEND" in c.name or c.meta.get("stage") == "BREAK"
            groups[name, "Sideways" if sideways else c.meta["category"]].append(c)
    rng = np.random.default_rng(1)
    chosen = []
    for key, found in groups.items():
        rng.shuffle(found)
        chosen += [(c, key, i % 4 == 0) for i, c in enumerate(found[:MOST])]
    with ThreadPoolExecutor(2) as pool:
        x = np.stack(list(pool.map(lambda j: features(loosened(j[0], cv2.imread(str(j[0].low)))), chosen))).astype(np.float32)
    test = np.array([j[2] for j in chosen])
    mean = np.rint(x[~test].mean(0) * 255).astype(np.uint8)
    x -= mean.astype(np.float32) / 255
    data = {"mean": mean}

    # The average edges per era and kind, on which `fields.fit` lays a card.
    for (name, category), found in groups.items():
        if category not in ("Pokemon", "Trainer"):
            continue
        with ThreadPoolExecutor(2) as pool:
            v = np.mean(list(pool.map(lambda c: edge_vector(loosened(c, cv2.imread(str(c.low)))), found[:MEAN])), axis=0)
        data[f"mean-{name}-{category}"] = np.rint((v - v.min()) / (v.max() - v.min()) * 31).astype(np.uint8)
    for part, name in enumerate(("era", "category")):
        truth = np.array([j[1][part] for j in chosen])
        names = sorted(set(truth))
        many = Counter(truth[~test])
        weight = np.array([many[t] for t in truth[~test]], np.float32) ** -0.5
        a = x[~test] * weight[:, None]
        goal = (np.stack([truth[~test] == n for n in names], 1) * 2 - 1).astype(np.float32) * weight[:, None]
        weights = np.linalg.solve(a.T @ a + EVEN * np.eye(x.shape[1]), a.T @ goal)
        scale = np.abs(weights).max() / 127
        whole = np.rint(weights / scale).astype(np.int8)
        data |= {f"{name}-names": np.array(names), f"{name}-weights": whole, f"{name}-scale": np.float32(scale)}
        score = x[test] @ (whole * scale)
        order = np.sort(score, axis=1)
        lead, right = order[:, -1] - order[:, -2], np.array(names)[score.argmax(1)] == truth[test]
        for sure in (0.0, 0.1, 0.2, 0.3):
            print(f"{name}, lead {sure}: answered {(lead >= sure).mean():.1%}, wrong {(~right[lead >= sure]).mean():.2%} of {len(right)}")
        wrong = Counter(zip(truth[test][~right], np.array(names)[score.argmax(1)][~right]))
        print("  taken for another:", ", ".join(f"{a} for {b} {n}" for (a, b), n in wrong.most_common(8)))
    np.savez_compressed(DATA, **data)
    print(f"{DATA.name}: {DATA.stat().st_size / 1000:.0f} kB")


if __name__ == "__main__":
    main()
