"""Marks that the card metadata does not tell, found by their likeness to a few known cards: the badges TAG TEAM, Ancient,
Future, Single, Rapid and Fusion Strike, Delta Species, and the 1st edition stamp.

  uv run lab/icons/marks.py   # -> src/card_straightener/icons.npz (kinds team, badge, edition, delta), out/icons/marks.png (about 1 min)

A drawing is averaged from the known cards, then from all cards of the series that are like it, three times. It is made
from every other card; the numbers printed are from the rest.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from build import ERAS, OUT, average, coarse

from card_straightener import icons
from card_straightener.debug import titled

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import ROOT, Card, cards, loosened

MALIE = ROOT / "out" / "collection" / "malie"
OTHERS = 900  # cards per series beside the known ones, for time
TESTED = 400  # cards per kind and series
LIKE = 0.6  # agreement from which a card has the mark
OLD = ("base", "gym", "neo", "lc")
WITHOUT = {"base4", "lc", "basep"}  # sets that never had the 1st edition stamp
# kind, name, series, size of the drawing, where it is in the region of the kind, known cards, on trainer cards (second region)
Known = Callable[[Card], bool]
MARKS: list[tuple[str, str, tuple[str, ...], tuple[int, int], tuple[int, int], Known, bool]] = [
    ("team", "TAG TEAM", ("sm",), (72, 24), (8, 4), lambda c: c.meta.get("suffix") == "TAG TEAM-GX" and "&" in c.name, False),
    ("badge", "Single Strike", ("swsh",), (72, 24), (8, 7), lambda c: "Single Strike" in c.name and c.meta["category"] == "Pokemon", False),
    ("badge", "Rapid Strike", ("swsh",), (72, 24), (8, 7), lambda c: "Rapid Strike" in c.name and c.meta["category"] == "Pokemon", False),
    ("badge", "Fusion Strike", ("swsh",), (72, 24), (8, 7), lambda c: c.set["id"] == "swsh8" and c.name in ("Mew V", "Genesect V", "Hoopa V", "Mew VMAX"), False),
    ("edition", "1st Edition", OLD, (24, 22), (4, 1), lambda c: c.set["id"] in ("gym1", "gym2"), False),
    ("edition", "1st Edition", OLD, (24, 22), (7, 5), lambda c: c.set["id"] in ("gym1", "gym2"), True),
    ("delta", "Delta Species", ("ex",), (44, 14), (6, 6), lambda c: "δ" in c.name, False),
]
KINDS = list(dict.fromkeys(m[0] for m in MARKS))
TAGGED = {"Ancient": "ANCIENT", "Future": "FUTURE"}  # malie.io says it: name -> tag


def region(path: Path, card: Card | None, kind: str, second: bool = False) -> np.ndarray:
    """The edges of a card at the place of the kind."""
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    img = loosened(card, img) if card else img
    x, y, w, h = icons.KINDS[kind].second if second and icons.KINDS[kind].second else icons.KINDS[kind].region
    return icons.edge_map(cv2.resize(img, icons.SIZE, interpolation=cv2.INTER_AREA))[y:y + h, x:x + w]


def lacks(kind: str, c: Card) -> bool:
    """Is it known that a card does not have the mark?"""
    return c.set["id"] in WITHOUT if kind == "edition" else kind == "delta" and "δ" not in c.name


def drawing(stack: np.ndarray, known: np.ndarray, without: np.ndarray, size: tuple[int, int], at: tuple[int, int]) -> np.ndarray:
    """The mark from the known cards and then from all that are like it, only where it differs from the cards `without`: the
    frame is on all of them."""
    rows = np.flatnonzero(known)
    t = np.zeros(0)
    (w, h), (x, y) = size, at
    plain = np.median(stack[without][:, y:y + h, x:x + w], axis=0) if without.any() else np.zeros((h, w))
    for _ in range(3):
        t, _ = average(stack[rows[:: max(1, len(rows) // 60)]], size, at)
        t = t * (cv2.dilate((np.abs(t.astype(np.float32) - plain) > 12).astype(np.uint8), np.ones((3, 3), np.uint8)) if without.any() else 1)
        rows = np.flatnonzero([icons.Matcher(t[None].astype(np.float32)).scores(s)[0].max() > LIKE for s in stack])
    return coarse(t)


def main() -> None:
    cv2.setNumThreads(1)
    rng = np.random.default_rng(1)
    everything = [c for c in cards() if c.lang == "en" and c.low]
    made: dict[str, list[tuple[str, str, np.ndarray]]] = {k: [] for k in KINDS}
    rest: dict[str, list[tuple[str, np.ndarray, str]]] = {k: [] for k in KINDS}  # kind -> (series, edges, uid) of the test cards

    def add(kind: str, name: str, series: tuple[str, ...], era: str, stack: np.ndarray, known: np.ndarray, size: tuple[int, int], at: tuple[int, int],
            without: np.ndarray | None = None) -> None:
        made[kind].append((name, era, drawing(stack[::2], known[::2], (np.zeros(len(stack), bool) if without is None else without)[::2], size, at)))
        print(f"{name}: {known.sum()} known cards of {len(stack)}")

    with ThreadPoolExecutor(2) as pool:
        loaded: dict[tuple, tuple[list[Card], np.ndarray]] = {}
        for kind, name, series, size, at, fits, trainer in MARKS:
            if (kind, series, trainer) not in loaded:
                found = [c for c in everything if c.series in series and c.meta["category"] == ("Trainer" if trainer else "Pokemon")]
                known = [any(m[5](c) for m in MARKS if m[2] == series) for c in found]
                found = [found[i] for i in sorted({*np.flatnonzero(known)[:200], *rng.choice(len(found), min(OTHERS, len(found)), replace=False)})]
                loaded[kind, series, trainer] = found, np.stack(list(pool.map(lambda c, k=kind, t=trainer: region(c.low, c, k, t), found)))
                rest[kind] += [(c.series, e, c.uid) for c, e in list(zip(*loaded[kind, series, trainer]))[1::2][:: max(1, len(found) // 2 // TESTED)]]
            found, stack = loaded[kind, series, trainer]
            add(kind, name, series, "base gym neo" if kind == "edition" else series[0], stack, np.array([fits(c) for c in found]), size, at,
                np.array([lacks(kind, c) for c in found]))
        listed = [m for f in sorted((MALIE / "lists").glob("sv*.json")) for m in json.loads(f.read_text())]
        files = [(MALIE / m.get("images", {}).get("tcgl", {}).get("png", {}).get("front", "-").split("/tcgl/")[-1], set(m.get("tags") or ())) for m in listed if m["card_type"] == "POKEMON"]
        files = [(p, t) for p, t in files if p.exists()]
        files = [f for i, f in enumerate(files) if f[1] & set(TAGGED.values()) or i % 4 == 0]
        stack = np.stack(list(pool.map(lambda f: region(f[0], None, "badge"), files)))
        rest["badge"] += [("sv", e, f"{p.stem} {' '.join(n for n, t in TAGGED.items() if t in tags)}") for (p, tags), e in list(zip(files, stack))[1::2]]
        for name, tag in TAGGED.items():
            add("badge", name, ("sv",), "sv", stack, np.array([tag in t for _, t in files]), (72, 24), (8, 5))

    # Into the file, and what the test cards give.
    saved = dict(np.load(icons.DATA))
    for kind, drawings in made.items():
        saved |= {f"{kind}-names": np.array([n for n, _, _ in drawings]), f"{kind}-eras": np.array([e for _, e, _ in drawings]),
                  f"{kind}-edges": np.stack([t for _, _, t in drawings]), f"{kind}-tints": np.zeros((len(drawings), 2), np.int16)}
    np.savez_compressed(icons.DATA, **saved)
    icons.known.cache_clear()
    tiles = []
    for kind, tests in rest.items():
        got = [(icons.compare(kind, icons.known(kind, ERAS[series]), e, None), uid) for series, e, uid in tests]
        for name, _, t in made[kind]:
            scores = np.array([g[1] for g, _ in got if g[0] == name])
            print(f"{kind} {name}: agreement of the test cards in steps of 0.1 from 0:", np.histogram(scores, bins=np.linspace(0, 1, 11))[0])
            tiles.append(titled(cv2.resize(cv2.cvtColor(np.pad(t * 4, ((0, 28 - t.shape[0]), (0, 72 - t.shape[1]))), cv2.COLOR_GRAY2BGR), None, fx=3, fy=3), name))
        sure = icons.KINDS[kind].sure
        near = sorted(((round(g[1], 2), g[0], uid.split("/", 2)[-1]) for g, uid in got), key=lambda g: abs(g[0] - sure))
        print("  nearest to the limit:", near[:14])
        if kind == "delta":
            true = {c.uid for c in everything if "δ" in c.name}
            print("  with δ:", sum(u in true for _, u in got), "found", sum(g[1] >= sure and u in true for g, u in got), "on others", [u for g, u in got if g[1] >= sure and u not in true][:8])
        if kind == "edition":
            for text, group in (("sets without", True), ("other sets", False)):
                scores = [g[1] for g, uid in got if (uid.split("/")[-2] in WITHOUT) == group]
                print(f"  {text}:", np.histogram(scores, bins=np.linspace(-0.2, 1, 13))[0])
        if kind == "badge":
            tagged = [(g, uid) for g, uid in got if " " in uid]
            print("  malie.io: tagged", sum(uid.split(" ", 1)[1] != "" for _, uid in tagged), "found", sum(g[1] >= sure and g[0] == uid.split(" ", 1)[1] for g, uid in tagged),
                  "wrong", [(g[0], round(g[1], 2), uid) for g, uid in tagged if g[1] >= sure and g[0] != uid.split(" ", 1)[1]][:8])
    cv2.imwrite(str(OUT / "marks.png"), np.hstack(tiles))


if __name__ == "__main__":
    main()
