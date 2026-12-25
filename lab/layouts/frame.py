"""An empty card frame, made from many cards of one kind: names, attacks and art differ from card to
card, so the median of each pixel is the frame. Optionally with your own artwork behind it.

Needs the local card collection (see README.md). The frames are the publisher's design: for private
use, written to out/ and never part of the package or of git.

  uv run lab/layouts/frame.py --list
  uv run lab/layouts/frame.py --series sv --type Grass --stage Basic --rarity Common
  uv run lab/layouts/frame.py --series sv --type Grass --stage Basic --rarity Common --art picture.png
  uv run lab/layouts/frame.py --series swsh --type Supporter --rarity Uncommon --best 30

  ->  out/frames/<name>.png (art transparent), <name>-card.png (with --art)
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from common import COLLECTION, ROOT

from card_straightener import layout
from card_straightener.art import FULL_ART, edge_vector, recognise
from card_straightener.lineart.text import fill, letters

OUT = ROOT / "out" / "frames"
FIELDS = ("lang", "series", "category", "type", "stage", "rarity")
ENOUGH = 12  # cards; with fewer, text shines through
SHARED = 12  # mean difference (0..255) up to which a pixel is the same on all cards
MOST = 60  # cards, for memory: 60 images of 600 x 825 px are 90 MB


def kinds() -> dict[tuple[str, ...], list[Path]]:
    """FIELDS -> the cards' images without the ending."""
    out = defaultdict(list)
    with (COLLECTION / "output" / "cards.jsonl").open() as f:
        for line in f:
            d = json.loads(line)
            if d["_type"] != "card":
                continue
            c, s, lang = d["card"], d["set"], "en" if d["folder"] == "data" else "ja"
            base = COLLECTION / "cache/images" / lang / s["serie"]["id"] / s["id"] / str(d["localId"])
            kind = (c.get("types") or [c.get("trainerType") or c.get("energyType") or "-"])[0]
            out[(lang, s["serie"]["id"], c["category"], kind, c.get("stage") or "-", c.get("rarity") or "-")].append(base)
    return out


def files(bases: list[Path]) -> list[Path]:
    """The large images if there are enough of them, else the small ones."""
    high = [p for b in bases if (p := b.with_name(b.name + ".high.png")).exists()]
    return high if len(high) >= ENOUGH else [p for b in bases if (p := b.with_name(b.name + ".low.webp")).exists()]


def frame(paths: list[Path]) -> tuple[np.ndarray, tuple[float, float, float, float] | None, int]:
    """(BGRA frame with a transparent art, its window, cards used).

    Flow:
      1. Load the cards and drop those that look different (another layout, a stamp).
      2. The median of each pixel, without the printed letters where the cards differ.
      3. The window from the most typical card; without one (full art) everything becomes transparent
         that differs from card to card.
    """
    # 1. The cards.
    step = max(1, len(paths) // MOST)
    with ThreadPoolExecutor(6) as pool:
        cards = [c for c in pool.map(lambda p: cv2.imread(str(p), cv2.IMREAD_COLOR), paths[::step][:MOST]) if c is not None]
    h, w = np.median([c.shape[:2] for c in cards], axis=0).astype(int)
    cards = [c if c.shape[:2] == (h, w) else cv2.resize(c, (int(w), int(h)), interpolation=cv2.INTER_AREA) for c in cards]
    vectors = np.stack([edge_vector(c) for c in cards])
    alike = vectors @ np.median(vectors, axis=0)
    keep = np.argsort(-alike)[:max(ENOUGH, round(0.8 * len(cards)))]

    # 2. The median, in strips for memory, and how far the cards differ from it.
    stack = np.stack([cards[i] for i in keep])
    strips = [slice(y, y + 64) for y in range(0, h, 64)]
    image = np.concatenate([np.median(stack[:, r], axis=0) for r in strips]).astype(np.uint8)
    spread = np.concatenate([np.mean(np.abs(stack[:, r].astype(np.int16) - image[r]), axis=0) for r in strips]).max(2)

    # Names and attacks start at the same place on every card, so letters survive the median. Where the cards
    # differ, take the median without each card's letters; a label that all cards share stays.
    if layout.available():
        whole = (0.0, 0.0, 1.0, 1.0)
        ink = np.stack([letters(c, layout.detect_text(c)[0], whole, max(3, w / 90)) for c in stack]) > 0
        ys, xs = np.nonzero((spread > SHARED) & (ink.mean(0) > 0.1))
        values, hidden = stack[:, ys, xs].astype(np.int16), ink[:, ys, xs]
        values[hidden] = 999  # sorted to the end
        values.sort(axis=0)
        free = (~hidden).sum(0)
        image[ys, xs] = values[free // 2, np.arange(len(ys))].clip(0, 255)
        hole = np.zeros((h, w), np.uint8)
        hole[ys[free < 3], xs[free < 3]] = 1
        if hole.any():
            image = fill(image, hole)

    # 3. The art.
    windows = [f.window for i in keep[:15] if (f := recognise(cards[i])) and f.window]
    alpha = np.full((h, w), 255, np.uint8)
    window = None
    if len(windows) > min(15, len(keep)) / 2:
        a = np.median(windows, axis=0)
        window = (float(a[0]), float(a[1]), float(a[2]), float(a[3]))
        alpha[round(a[1] * h):round(a[3] * h), round(a[0] * w):round(a[2] * w)] = 0
    else:
        alpha = np.clip((40 - cv2.GaussianBlur(spread.astype(np.float32), (0, 0), 1)) * 20, 0, 255).astype(np.uint8)
    return np.dstack([image, alpha]), window, len(keep)


def best(bases: list[Path], count: int) -> list[tuple[float, Path, bool]]:
    """The most typical cards by their small images: (similarity to the average, card, large image there).
    These are the ones worth having in high resolution."""
    known = [b for b in bases if b.with_name(b.name + ".low.webp").exists()]
    vectors = np.stack([edge_vector(cv2.imread(str(b.with_name(b.name + ".low.webp")), cv2.IMREAD_COLOR)) for b in known])
    alike = vectors @ np.median(vectors, axis=0)
    return [(float(alike[i]), known[i], known[i].with_name(known[i].name + ".high.png").exists()) for i in np.argsort(-alike)[:count]]


def with_art(framed: np.ndarray, window: tuple[float, float, float, float], art: np.ndarray) -> np.ndarray:
    """The artwork fills the window, cut at the longer sides, under the frame."""
    h, w = framed.shape[:2]
    x0, y0, x1, y1 = (round(v * s) for v, s in zip(window, (w, h, w, h)))
    s = max((x1 - x0) / art.shape[1], (y1 - y0) / art.shape[0])
    big = cv2.resize(art, (max(x1 - x0, round(art.shape[1] * s)), max(y1 - y0, round(art.shape[0] * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    left, top = (big.shape[1] - (x1 - x0)) // 2, (big.shape[0] - (y1 - y0)) // 2
    below = np.full((h, w, 3), 255, np.uint8)
    below[y0:y1, x0:x1] = big[top:top + y1 - y0, left:left + x1 - x0]
    a = framed[..., 3:] / 255
    return np.rint(framed[..., :3] * a + below * (1 - a)).astype(np.uint8)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in FIELDS:
        p.add_argument(f"--{name}", default="en" if name == "lang" else None)
    p.add_argument("--list", action="store_true", help="show the kinds with enough cards; the other options narrow it down")
    p.add_argument("--art", type=Path, help="your own artwork")
    p.add_argument("--best", type=int, metavar="N", help="list the N most typical cards and whether their large image is there, instead of a frame")
    args = p.parse_args()
    wanted = [getattr(args, n) for n in FIELDS]
    found = {k: v for k, v in kinds().items() if all(a is None or a.lower() == b.lower() for a, b in zip(wanted, k))}
    if args.list:
        for k, v in sorted(found.items()):
            if len(f := files(v)) >= ENOUGH:
                print(f"{len(f):4} {'600' if f[0].suffix == '.png' else '245'} px  " + "  ".join(f"--{n} '{a}'" for n, a in zip(FIELDS, k)))
        return
    if args.best:
        ranked = best([b for v in found.values() for b in v], args.best)
        for similarity, base, there in ranked:
            print(f"{similarity:.2f}  {'have it' if there else 'missing'}  {base.relative_to(COLLECTION / 'cache/images')}")
        print(f"{sum(not t for _, _, t in ranked)} of {len(ranked)} large images are missing")
        return
    paths = files([b for v in found.values() for b in v])
    if len(paths) < ENOUGH:
        raise SystemExit(f"only {len(paths)} cards match, at least {ENOUGH} are needed; see --list")
    image, window, used = frame(paths)
    OUT.mkdir(parents=True, exist_ok=True)
    name = "-".join(a.replace(" ", "_") for a in wanted if a)
    cv2.imwrite(str(OUT / f"{name}.png"), image)
    print(f"wrote {(OUT / name).relative_to(ROOT)}.png  {image.shape[1]}x{image.shape[0]} px from {used} cards, {'art window' if window else 'full art'}")
    if args.art:
        art = cv2.imread(str(args.art), cv2.IMREAD_COLOR)
        if art is None:
            raise SystemExit(f"cannot read {args.art}")
        cv2.imwrite(str(OUT / f"{name}-card.png"), with_art(image, window or FULL_ART, art))


if __name__ == "__main__":
    main()
