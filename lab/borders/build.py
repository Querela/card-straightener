"""Border profiles from the card collection.

  uv run lab/borders/build.py        # -> src/card_straightener/borders.npz, out/borders/borders.jpg
  uv run lab/borders/build.py test   # on the cards that were not used -> out/borders/none.jpg

The colours of all cards are computed once (about 40 s) and kept in out/borders/sides.npz.
"""

from __future__ import annotations

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from card_straightener import borders
from card_straightener.debug import titled

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import ROOT, Card, cards, load

OUT = ROOT / "out" / "borders"
GROUPS = 60  # to start with; similar ones are joined
SMALLEST = 12  # cards of the used half
SAME = 14.0
MEMBER = 0.8  # agreement of the cards a profile is made from
# Lab colours of the kinds, read from the groups on the contact sheet. A group whose sides have other colours is
# art over the border, or a border that is cut through.
KINDS = {"yellow": [(231, 120, 190), (215, 126, 211), (218, 120, 196), (226, 122, 216)], "silver": [(196, 128, 127), (220, 128, 127)],
         "pale gold": [(234, 126, 150)], "gold": [(190, 131, 194), (204, 128, 190)], "grey": [(136, 128, 127)], "dark grey": [(75, 129, 129)],
         "blue": [(131, 123, 87), (95, 132, 87)], "pink": [(118, 190, 120)]}
CLOSE = 22.0


def one(path: Path) -> np.ndarray:
    cv2.setNumThreads(1)
    return borders.sides(load(path)).round().astype(np.uint8)


def all_sides(found: list[Card]) -> np.ndarray:
    file = OUT / "sides.npz"
    uids = np.array([c.uid for c in found])
    if file.exists():
        with np.load(file) as d:
            if np.array_equal(d["uids"], uids):
                return d["sides"]
    with ProcessPoolExecutor(3) as pool:
        out = np.stack(list(pool.map(one, [c.low for c in found], chunksize=100)))
    np.savez(file, sides=out, uids=uids)
    return out


def used(found: list[Card]) -> np.ndarray:
    """Every other card of each set."""
    n: Counter = Counter()
    out = []
    for c in found:
        n[c.uid.rsplit("/", 1)[0]] += 1
        out.append(n[c.uid.rsplit("/", 1)[0]] % 2 == 1)
    return np.array(out)


def kind_of(center: np.ndarray) -> str | None:
    """The kind whose colour at least three sides have; the nearest one if several fit."""
    middle = np.median(center.reshape(4, -1, 3), axis=1)
    off = {kind: np.abs(middle[:, None] - np.array(colors)).max(2).min(1) for kind, colors in KINDS.items()}
    fits = {kind: np.sort(o)[:3].sum() for kind, o in off.items() if (o < CLOSE).sum() >= 3}
    return min(fits, key=lambda k: fits[k]) if fits else None


def build(found: list[Card], x: np.ndarray) -> None:
    """Flow:
      1. Group the profiles of the used half, take each group's median and join equal ones.
      2. Name them by colour; the others are not kept.
      3. The anniversary cards are not in the collection: they add profiles of gold from the examples.
    """
    # 1. Groups.
    mine = np.flatnonzero(used(found))
    cv2.setRNGSeed(1)
    _, label, _ = cv2.kmeans(x[mine].reshape(len(mine), -1), GROUPS, None, (3, 40, 0.5), 2, cv2.KMEANS_PP_CENTERS)
    centers = []
    for k in np.argsort(-np.bincount(label.ravel(), minlength=GROUPS)):
        c = np.median(x[mine[label.ravel() == k]], axis=0)
        near = borders.agreement(x[mine], c[None].repeat(len(mine), 0)) >= MEMBER
        if near.sum() < SMALLEST:
            continue
        c = np.median(x[mine[near]], axis=0)
        if not any((np.abs(c - o).max(1) < SAME / 2).mean() > 0.9 for o in centers):
            centers.append(c)

    # 2. Names.
    kinds, kept, tiles = [], [], []
    for c in centers:
        alike = borders.agreement(x[mine], c[None].repeat(len(mine), 0))
        members = mine[alike >= MEMBER]
        kind = kind_of(c)
        series = Counter(found[i].series for i in members).most_common(5)
        print(f"{kind or '-':10} {len(members):5}", *(f"{s} {n}" for s, n in series))
        show = members[np.linspace(0, len(members) - 1, 5).astype(int)]
        tiles.append(titled(cv2.resize(np.hstack([load(found[i].low) for i in show]), None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA),
                            f"{kind}: {len(members)} " + " ".join(s for s, _ in series)))
        if kind:
            kinds.append(kind)
            kept.append(c)

    # 3. The anniversary border: its gradient runs one way or the other.
    for p in sorted((ROOT / "examples").glob("2M6P_Classic_EN_*-2x.png")):
        c = borders.profile(borders.sides(cv2.imread(str(p))))
        gold = kind_of(c) in ("gold", "yellow")
        new = gold and not any(k == "gold" and borders.agreement(c, o[None])[0] >= MEMBER for k, o in zip(kinds, kept))
        print("anniversary", p.stem, "a new profile" if new else "known" if gold else "art over the border")
        if new:
            kinds.append("gold")
            kept.append(c)
    np.savez_compressed(borders.DATA, kinds=np.array(kinds), profiles=np.stack(kept).round().astype(np.uint8))
    tiles += [np.zeros_like(tiles[0])] * (len(tiles) % 2)
    cv2.imwrite(str(OUT / "borders.jpg"), np.vstack([np.hstack(tiles[i:i + 2]) for i in range(0, len(tiles), 2)]))


def test(found: list[Card], around: np.ndarray) -> None:
    rest = np.flatnonzero(~used(found))
    all_found = [borders.find(around[i].astype(np.float32)) for i in rest]
    got = np.array([b.kind if b else "-" for b in all_found])
    names = [*dict.fromkeys(borders.known()[0]), "-"]
    print(f"{'':6}", *(f"{n:>9.9}" for n in names), "   width")
    for s in dict.fromkeys(c.series for c in found):
        i = np.flatnonzero([found[j].series == s for j in rest])
        widths = [all_found[j].width for j in i if all_found[j]]
        print(f"{s:6}", *(f"{(got[i] == n).sum() or '':>9}" for n in names), f"   {np.median(widths) if widths else 0:.3f}")
    regular = np.array([found[i].meta.get("rarity") in ("Common", "Uncommon") for i in rest])
    print(f"common and uncommon cards without a border: {(got[regular] == '-').mean():.1%}")
    none = rest[(got == "-") & regular]
    show = none[np.random.default_rng(0).permutation(len(none))[:60]]
    tiles = [titled(cv2.resize(load(found[i].low), None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA), found[i].uid.split("/", 1)[1]) for i in show]
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 12)
    cv2.imwrite(str(OUT / "none.jpg"), np.vstack([np.hstack(tiles[i:i + 12]) for i in range(0, len(tiles), 12)]))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    found = cards()
    around = all_sides(found)
    if "test" in sys.argv[1:]:
        test(found, around)
    else:
        build(found, np.stack([borders.profile(a) for a in around.astype(np.float32)]))


if __name__ == "__main__":
    main()
