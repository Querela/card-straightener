#!/usr/bin/env python3
"""Plan 14 (evaluation, not integrated): line_quads with every pair and every quad at once.

candidates.line_quads loops over all pairs of major lines and all pairs of pairs (itertools), a
few hundred thousand small Python and NumPy steps per photo. This version builds the same
combinations as index arrays and filters them with masks. It is kept here for measurement only:
the looped version stays in the package because it is easier to read and to change.

Compares both on the working images of out/port-eval/python/<stem>/work.png (same quads in the
same order, and the time), in CPython and in Pyodide:

    uv run python lab/port-eval/py/line_quads_vec.py
    PYODIDE_BUNDLE=pyodide-cv51 node lab/port-eval/bench/pyodide-line-quads.mjs
"""

from __future__ import annotations

import platform
import sys
import time
from pathlib import Path

import numpy as np

from card_straightener.candidates import line_quads
from card_straightener.geometry import order_corners
from card_straightener.signals import MajorLine, compute_signals

NEXT = [1, 2, 3, 0]


def angle_diffs(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """geometry.angle_diff for arrays."""
    d = np.abs(a - b) % 180.0
    return np.minimum(d, 180.0 - d)


def intersect_many(l1: np.ndarray, l2: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """geometry.intersect for arrays of lines (..., 3): the points (..., 2) and where they exist."""
    a0, a1, a2 = l1[..., 0], l1[..., 1], l1[..., 2]
    b0, b1, b2 = l2[..., 0], l2[..., 1], l2[..., 2]
    z = a0 * b1 - a1 * b0
    ok = np.abs(z) >= 1e-9
    z = np.where(ok, z, 1.0)  # no division by ~0; those quads are dropped anyway
    return np.stack([(a1 * b2 - a2 * b1) / z, (a2 * b0 - a0 * b2) / z], axis=-1), ok


def line_quads_vec(lines: list[MajorLine], shape: tuple[int, int], max_lines: int = 32,
                   limit: int = 600) -> list[tuple[np.ndarray, str]]:
    """Intersect two pairs of near-parallel major lines (every combination at once)."""
    h, w = shape
    min_dim = min(h, w)
    use = [m for m in lines if m.coverage > 0.04 * min_dim][:max_lines]
    if len(use) < 4:
        return []
    line = np.array([m.line for m in use])  # (n, 3), normalised: dot with (x, y, 1) is the distance
    ang = np.array([m.angle for m in use])
    cov = np.array([m.coverage for m in use])
    mid = np.array([(m.p0 + m.p1) / 2 for m in use])

    # Pairs a < b (in itertools.combinations order): near-parallel, and not the same edge.
    a, b = np.triu_indices(len(use), 1)
    dist = np.abs(line[b, 0] * mid[a, 0] + line[b, 1] * mid[a, 1] + line[b, 2])
    keep = (angle_diffs(ang[a], ang[b]) <= 20) & (dist >= 0.12 * min_dim)
    a, b = a[keep], b[keep]
    # Mean direction of the pair (angles wrap at 180, where averaging fails: take one of them).
    pair_ang = np.where(np.abs(ang[a] - ang[b]) < 90, (ang[a] + ang[b]) / 2, ang[a])

    # Two pairs make a quad: four different lines, directions at least 50° apart.
    i, j = np.triu_indices(len(a), 1)
    a1, b1, a2, b2 = a[i], b[i], a[j], b[j]
    keep = ((a1 != a2) & (a1 != b2) & (b1 != a2) & (b1 != b2)
            & (angle_diffs(pair_ang[i], pair_ang[j]) >= 50))
    a1, b1, a2, b2 = a1[keep], b1[keep], a2[keep], b2[keep]

    # quad_from_lines(top=a1, right=a2, bottom=b1, left=b2): corners top×left, top×right, bottom×right, bottom×left.
    quad, ok = intersect_many(line[np.stack([a1, a1, b1, b1], 1)], line[np.stack([b2, a2, a2, b2], 1)])  # (m, 4, 2)
    ok = ok.all(1) & np.isfinite(quad).all((1, 2))
    # _valid_quad: convex, large enough, not far outside the image.
    d1 = quad[:, NEXT] - quad
    d2 = d1[:, NEXT]
    turn = d1[..., 0] * d2[..., 1] - d1[..., 1] * d2[..., 0]
    ok &= (turn > 0).all(1) | (turn < 0).all(1)
    x, y = quad[..., 0], quad[..., 1]
    area = 0.5 * np.abs((x * y[:, NEXT]).sum(1) - (y * x[:, NEXT]).sum(1))
    pad = 0.15 * max(w, h)
    ok &= (area >= 0.03 * w * h) & (x.min(1) > -pad) & (y.min(1) > -pad) & (x.max(1) < w + pad) & (y.max(1) < h + pad)

    # Cheap pre-score: how much of the perimeter the line support covers, times the size.
    perimeter = np.sqrt((d1 ** 2).sum(-1)).sum(1)
    cover = (cov[a1] + cov[b1] + cov[a2] + cov[b2]) / perimeter
    score = np.minimum(cover, 1.0) * np.sqrt(area)
    idx = np.flatnonzero(ok)
    best = idx[np.argsort(-score[idx], kind="stable")[:limit]]  # stable, like list.sort
    return [(order_corners(quad[k]), "lines") for k in best]


def compare(images: dict) -> None:
    """images: stem -> working image (BGR uint8); prints per photo and in total."""
    print(f"{platform.python_implementation()} {sys.version.split()[0]} {sys.platform}, numpy {np.__version__}")
    t_old = t_new = 0.0
    worst, n_quads, n_same = 0.0, 0, 0
    for stem, bgr in images.items():
        sig = compute_signals(bgr)
        shape = sig.mag.shape
        for _ in range(3):  # warm-up, then the last round counts
            t = time.perf_counter()
            old = line_quads(sig.lines, shape)
            t1 = time.perf_counter()
            new = line_quads_vec(sig.lines, shape)
            t2 = time.perf_counter()
        t_old += t1 - t
        t_new += t2 - t1
        same = len(old) == len(new) and all(np.array_equal(p, q) for (p, _), (q, _) in zip(old, new))
        n_same += same
        if len(old) == len(new):
            worst = max([worst] + [float(np.abs(p - q).max()) for (p, _), (q, _) in zip(old, new)])
        n_quads += len(old)
        print(f"{stem}: {len(sig.lines)} lines, {len(old)} quads, identical {same}, "
              f"{1e3 * (t1 - t):.1f} -> {1e3 * (t2 - t1):.1f} ms")
    n = len(images)
    print(f"{n_same}/{n} identical (worst corner difference {worst:.2e} px), {n_quads} quads; "
          f"per photo {1e3 * t_old / n:.0f} -> {1e3 * t_new / n:.0f} ms ({t_old / t_new:.1f}x)")


def main() -> None:
    import cv2  # not needed in Pyodide, whose runner decodes the PNGs

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3] / "out" / "port-eval" / "python"
    stems = sorted(p.name for p in out.iterdir() if (p / "work.png").exists())
    compare({s: cv2.imread(str(out / s / "work.png"), cv2.IMREAD_COLOR) for s in stems})

if __name__ == "__main__":
    main()
