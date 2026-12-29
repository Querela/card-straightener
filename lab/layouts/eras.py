"""The model that tells the era and the kind (Pokémon, Trainer, Energy, sideways) of a card from its edges.

  # spot check with a few cards per class, nothing is saved (about 1 min)
  uv run lab/layouts/eras.py --few 60 --dry
  # all cards -> src/card_straightener/eras.npz, and how well it does on cards that were not used (about 5 min)
  uv run lab/layouts/eras.py
  # also compute the average prints again; `extract --official` and the places of the texts depend on them
  uv run lab/layouts/eras.py --averages

Linear, one weight per place and class, fitted by least squares. A class is an era and a kind together, as each era has
frames of its own; every class counts much the same, however many cards it has. Each card is also shown with another cut
and softer, as in a photo. The cards for the test are listed in eras-test.txt, so that they stay the same when the
collection grows.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from card_straightener.art import edge_vector
from card_straightener.fields import DATA, features
from card_straightener.prints import TIGHT, TIGHTER

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import OUT, Card, cards, loosened

ERAS = {"base": "base", "gym": "base", "lc": "base", "neo": "neo", "ecard": "ecard", "ex": "ex", "dp": "dp", "pl": "dp", "hgss": "hgss", "col": "hgss",
        "bw": "bw", "xy": "bw", "sm": "sm", "SM": "sm", "swsh": "swsh", "S": "swsh", "sv": "sv", "SV": "sv", "me": "sv"}
DOTTED = {"ex1", "ex2", "ex3", "np"}  # sets with a dot code at the lower edge
TEST = Path(__file__).with_name("eras-test.txt")  # uids of the cards that are only for the test
MOST = 525  # cards per class to learn from
MEAN = 150  # cards for the average edges
EVEN = 1.0  # how much large weights are held back
CUT = 0.02  # share of the width that a side is moved by at most, from where the edge of the real card is
VIEWS = ("scan", "cut", "cut", "soft", "soft", "cut soft", "cut soft")  # what is learned of each card


def era(c: Card) -> str | None:
    name = ERAS.get(c.series)
    return "ex-e" if name == "ex" and c.uid.split("/")[-2] in DOTTED else name


def groups() -> dict[tuple[str, str], list[Card]]:
    """All cards with an image by class."""
    found = defaultdict(list)
    for c in cards():
        if c.low and (name := era(c)):
            sideways = "BREAK" in c.name or "LEGEND" in c.name or c.meta.get("stage") == "BREAK"
            found[name, "Sideways" if sideways else c.meta["category"]].append(c)
    return found


def cut(img: np.ndarray, rng: np.random.Generator, tighter: float = 0) -> np.ndarray:
    """As if the outline of the card were a little off: each side further in or out, and slightly skewed.
    `tighter`: share of the width that is missing on each side of the scan."""
    h, w = img.shape[:2]
    a, b, c, d = (rng.uniform(-CUT, CUT, 4) - tighter) * w
    corners = np.array([[a, b], [w - c, b], [w - c, h - d], [a, h - d]]) + rng.normal(0, 0.003 * w, (4, 2))
    m = cv2.getPerspectiveTransform(corners.astype(np.float32), np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32))
    return cv2.warpPerspective(img, m, (w, h), borderMode=cv2.BORDER_REPLICATE)


def soft(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Like a photo in a sleeve: blurred, with less contrast, darker or lighter, with noise."""
    out = cv2.GaussianBlur(img, (0, 0), rng.uniform(0.4, 1.6)).astype(np.float32)
    mean = out.mean()
    out = (out - mean) * rng.uniform(0.4, 1) + mean * rng.uniform(0.6, 1.2)
    return np.clip(out + rng.normal(0, rng.uniform(0, 4), out.shape), 0, 255).astype(np.uint8)


def views(c: Card) -> np.ndarray:
    """What is learned of a card: the features of each of VIEWS. The changes are the same in every run."""
    rng = np.random.default_rng([ord(x) for x in c.uid])
    img = loosened(c, cv2.imread(str(c.low)))
    tighter = TIGHTER if (era(c) or "").split("-")[0] in TIGHT else 0
    out = []
    for view in VIEWS:
        v = cut(img, rng, tighter) if "cut" in view else img
        out.append(features(soft(v, rng) if "soft" in view else v))
    return np.array(out, np.float16)


def fit(x: np.ndarray, truth: np.ndarray, names: list[str], even: float = EVEN) -> dict[str, np.ndarray]:
    """The model from the features (cards x VIEWS x places) and the class of each card, as it is saved."""
    _, k, size = x.shape
    many = Counter(truth.tolist())
    each = np.array([many[t] for t in truth], np.float32) ** -0.5
    each = each[:, None]
    mean = np.mean([x[:, view].astype(np.float32).mean(0) for view in range(k)], axis=0)
    square, toward = np.zeros((size, size), np.float32), np.zeros((size, len(names)), np.float32)
    goal = (truth[:, None] == np.array(names)) * 2 - 1
    for view in range(k):
        a = (x[:, view].astype(np.float32) - mean) * each
        square += a.T @ a
        toward += a.T @ (goal * each).astype(np.float32)
    weights = np.linalg.solve(square + even * np.eye(size, dtype=np.float32), toward)
    scale = np.abs(weights).max() / 127
    return {"mean": mean.astype(np.float16), "names": np.array(names), "weights": np.rint(weights / scale).astype(np.int8), "scale": np.float32(scale)}


def report(model: dict[str, np.ndarray], x: np.ndarray, truth: np.ndarray) -> None:
    """How often era and kind are right on cards that were not used, and what is taken for what."""
    found = model["names"][((x - model["mean"]) @ (model["weights"] * model["scale"])).argmax(1)]
    pairs = [(a.split("/"), b.split("/")) for a, b in zip(found.tolist(), truth.tolist())]
    for part, name in enumerate(("era", "category")):
        wrong = Counter((a[part], b[part]) for a, b in pairs if a[part] != b[part])
        print(f"{name}: right on {1 - wrong.total() / len(pairs):.1%} of {len(pairs)}; taken for another:",
              ", ".join(f"{a} for {b} {n}" for (a, b), n in wrong.most_common(8)))


def main() -> None:
    """Flow:
      1. The cards per class; those of the test are left out.
      2. Their features, kept in out/layouts for the next run.
      3. The model, and the test.
      4. Saved with the average prints that are there, or with new ones.
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--few", type=int, default=MOST, help="cards per class to learn from")
    p.add_argument("--dry", action="store_true", help="only the test, nothing is saved")
    p.add_argument("--averages", action="store_true", help="also compute the average prints again")
    args = p.parse_args()

    # 1.
    cv2.setNumThreads(1)
    found = groups()
    test = set(TEST.read_text().splitlines())
    rng = np.random.default_rng(1)
    chosen = []
    for key, all_ in found.items():
        rng.shuffle(all_)
        chosen += [("/".join(key), c) for c in [c for c in all_ if c.uid not in test][:args.few]]
    tested = [("/".join(key), c) for key, all_ in found.items() for c in all_ if c.uid in test]

    # 2.
    x, truth = learned(chosen)
    with ThreadPoolExecutor(3) as pool:
        x_test = np.array(list(pool.map(lambda j: features(cv2.imread(str(j[1].low))), tested)))

    # 3.
    data = fit(x, truth, sorted(set(truth.tolist())))
    report(data, x_test, np.array([t for t, _ in tested]))
    if args.dry:
        return

    # 4. The average edges per era and kind, on which `fields.fit` lays a card.
    if args.averages:
        for (name, category), all_ in found.items():
            if category in ("Pokemon", "Trainer"):
                with ThreadPoolExecutor(2) as pool:
                    v = np.mean(list(pool.map(lambda c: edge_vector(loosened(c, cv2.imread(str(c.low)))), all_[:MEAN])), axis=0)
                data[f"mean-{name}-{category}"] = np.rint((v - v.min()) / (v.max() - v.min()) * 31).astype(np.uint8)
    else:
        with np.load(DATA) as d:
            data |= {n: d[n] for n in d.files if n.startswith("mean-")}
    np.savez_compressed(DATA, **data)
    print(f"{DATA.name}: {DATA.stat().st_size / 1000:.0f} kB")


def learned(chosen: list[tuple[str, Card]]) -> tuple[np.ndarray, np.ndarray]:
    """The features of the cards to learn from (cards x VIEWS x places) and their classes. Kept until the cards or the views change."""
    keep = OUT / "eras-features.npz"
    names = np.array([c.uid for _, c in chosen])
    truth = np.array([t for t, _ in chosen])
    key = f"{VIEWS} {CUT} {TIGHTER} {sorted(TIGHT)} around the real edge"
    if keep.exists():
        with np.load(keep) as d:
            if str(d["key"]) == key and np.array_equal(d["uids"], names):
                return d["x"], truth
    with ThreadPoolExecutor(3) as pool:
        x = np.array(list(pool.map(lambda j: views(j[1]), chosen)))
    keep.parent.mkdir(parents=True, exist_ok=True)
    np.savez(keep, x=x, uids=names, key=key)
    return x, truth


if __name__ == "__main__":
    main()
