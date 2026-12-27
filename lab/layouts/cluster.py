"""Group the collection by printed layout: cards of one layout share frame and label edges, the art differs.

  uv run lab/layouts/cluster.py   ->  out/layouts/clusters.npz, clusters.json, clusters.jpg

Flow:
  1. Sample cards of every metadata group (series, category, rarity, stage); their edge maps as vectors.
  2. Start with one mean per group and merge means that are nearly the same.
  3. Assign every card to its nearest mean and recompute, a few times: the metadata mixes layouts.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from card_straightener.debug import titled
from card_straightener.art import SIZE, edge_vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import COLLECTION, OUT, groups, load, named

PER_GROUP = 40
SAME = 0.86  # cosine similarity above which two means are one layout
SMALLEST = 12


def unit(x: np.ndarray) -> np.ndarray:
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-6)


def main() -> None:
    # 1. Vectors.
    paths, names = [], []
    for key, files in groups().items():
        step = max(1, len(files) // PER_GROUP)
        for p in files[::step][:PER_GROUP]:
            paths.append(p)
            names.append(key)
    with ThreadPoolExecutor(6) as pool:
        x = np.stack(list(pool.map(lambda p: edge_vector(load(p)).astype(np.float16), paths)))
    print(len(paths), "cards", x.shape, flush=True)

    # 2. Start means.
    index = {}
    for i, k in enumerate(names):
        index.setdefault(k, []).append(i)
    means = [(len(v), x[v].astype(np.float32).mean(0)) for v in index.values() if len(v) >= 5]
    means.sort(key=lambda m: -m[0])
    kept = []
    for _, m in means:
        if not kept or (unit(np.stack(kept)) @ unit(m)).max() < SAME:
            kept.append(m)
    c = unit(np.stack(kept))
    print(len(means), "groups,", len(c), "start means", flush=True)

    # 3. Refine.
    def assign(c: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        s = np.concatenate([x[i:i + 500].astype(np.float32) @ c.T for i in range(0, len(x), 500)])
        return s.argmax(1), s
    for _ in range(6):
        a, _ = assign(c)
        c = [x[a == k].astype(np.float32).mean(0) for k in range(len(c)) if (a == k).sum() >= SMALLEST]
        merged = []
        for m in c:
            if not merged or (unit(np.stack(merged)) @ unit(m)).max() < SAME:
                merged.append(m)
        c = unit(np.stack(merged))
    a, s = assign(c)
    best = np.sort(s, axis=1)
    print(len(c), "layouts; similarity 5/50 %:", np.percentile(best[:, -1], [5, 50]).round(2), flush=True)
    order = np.argsort(-np.bincount(a, minlength=len(c)))
    c, a = c[order], np.argsort(order)[a]

    np.savez_compressed(OUT / "clusters.npz", means=c)
    info, tiles = [], []
    for k in range(len(c)):
        i = np.flatnonzero(a == k)
        top = Counter(" ".join(str(v) for v in names[j]) for j in i).most_common(3)
        info.append({"cards": [str(paths[j].relative_to(COLLECTION)) for j in i], "groups": top})
        m = c[k].reshape(2, SIZE[1], SIZE[0]).max(0)
        m = cv2.resize(np.clip(m / np.percentile(m, 99.5) * 255, 0, 255).astype(np.uint8), (245, 337))
        close = i[np.argsort(-s[i, k])[[0, len(i) // 2, -1]]]
        tiles.append(titled(np.hstack([cv2.cvtColor(m, cv2.COLOR_GRAY2BGR), *[load(paths[j]) for j in close]]), f"{k}: {len(i)}  {top[0][0]}"))
    # Too few cards to form a group of their own: Pokémon Prism Star have black pieces beside the art.
    prism = [str(p.relative_to(COLLECTION)) for p in named("◇")]
    info.append({"cards": prism, "groups": [("Prism Star", len(prism))]})
    (OUT / "clusters.json").write_text(json.dumps(info))
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 4)
    cv2.imwrite(str(OUT / "clusters.jpg"), np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)]), [cv2.IMWRITE_JPEG_QUALITY, 80])


main()
