"""Write the templates from clusters.json and zones.json, and test them on cards that were not used.

  uv run lab/layouts/build.py         ->  src/card_straightener/layouts.npz
  uv run lab/layouts/build.py test    ->  out/layouts/test-framed.jpg, test-full.jpg and the similarity of 600 other cards
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from card_straightener.debug import titled
from card_straightener.art import DATA, FULL_ART, edge_vector, recognise

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import COLLECTION, OUT, H, W, groups, load


def build() -> None:
    info, zones = (json.loads((OUT / f"{n}.json").read_text()) for n in ("clusters", "zones"))
    edges = []
    with ThreadPoolExecutor(6) as pool:
        for c in info:
            files = c["cards"][::max(1, len(c["cards"]) // 150)]
            m = np.mean(list(pool.map(lambda f: edge_vector(load(COLLECTION / f)), files)), axis=0)
            edges.append(np.rint((m - m.min()) / (m.max() - m.min()) * 31).astype(np.uint8))  # 32 levels compress well
    windows = np.array([z["window"] or [np.nan] * 4 for z in zones], np.float32)
    text = np.rint(np.array([z["text"] for z in zones]) * 100).astype(np.uint8)
    np.savez_compressed(DATA, edges=np.stack(edges), windows=windows, text=text)
    print(f"{len(edges)} layouts, {DATA.stat().st_size / 1000:.0f} kB")


def test() -> None:
    used = {f for c in json.loads((OUT / "clusters.json").read_text()) for f in c["cards"]}
    rest = [(k, p) for k, files in groups().items() for p in files if str(p.relative_to(COLLECTION)) not in used]
    rng = np.random.default_rng(3)
    picks = [rest[i] for i in rng.choice(len(rest), 600, replace=False)]
    start = time.perf_counter()
    found = [recognise(load(p)) for _, p in picks]
    print(f"{(time.perf_counter() - start) / len(picks) * 1000:.0f} ms per card")
    s = np.array([f.similarity if f else 0 for f in found])
    print(f"{len(rest)} other cards; of 600: {(s == 0).sum()} unknown, similarity 1/10/50 %: {np.percentile(s, [1, 10, 50]).round(2)}")
    # Framed cards only, at double size and only the upper part, or an offset of 2 % is not visible. A third are the
    # least similar ones. Below: the windows of the other kinds, small.
    framed = [i for i in range(600) if found[i] and found[i].window]
    other = [i for i in np.argsort(s) if i not in set(framed)]
    big = sorted(framed, key=lambda i: s[i])[:15] + framed[:30]
    for name, show, scale, part, columns in (("test-framed", big, 2, 0.6, 9), ("test-full", other[:48], 1, 1.0, 16)):
        tiles = []
        for i in show:
            img, f = cv2.resize(load(picks[i][1]), None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC), found[i]
            x0, y0, x1, y1 = (f and f.window) or FULL_ART
            color = (0, 0, 255) if f is None else (0, 255, 0) if f.window else (255, 0, 255)
            cv2.rectangle(img, (round(x0 * W * scale), round(y0 * H * scale)), (round(x1 * W * scale) - 1, round(y1 * H * scale) - 1), color, 1)
            tiles.append(titled(img[:round(part * H * scale)], f"{s[i]:.2f} {picks[i][0][1]} {str(picks[i][0][3])[:14]}"))
        tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % columns)
        cv2.imwrite(str(OUT / f"{name}.jpg"), np.vstack([np.hstack(tiles[j:j + columns]) for j in range(0, len(tiles), columns)]))


test() if sys.argv[1:] == ["test"] else build()
