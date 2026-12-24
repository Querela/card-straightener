"""Can Mirage's masks find the card? Scores its cached regions (infer.py --config objects) against
the annotated cards, alone and as an extra candidate source of the pipeline.

  uv run lab/mirage-eval/outline.py [--shard 0/4] [--depth]   # one JSON line per annotated photo
  uv run lab/mirage-eval/outline.py --report                  # the tables from those lines

Per annotated card:
- `mask`: best IoU of any region's polygon with the card, its name, score and rank by score;
- `quad`: corner error of the quad fitted to the region a detector would have to pick by itself
  (`picked`: the highest score × size among regions with a card-like side ratio) and of the best
  region (`oracle`, knows the answer);
- `base` / `with`: the pipeline's result without and with Mirage's quads (fitted and snapped to
  lines) added to the candidates, plus the best candidate IoU (generation).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

from card_straightener import candidates as C
from card_straightener import pipeline as P
from card_straightener.imageio import load_image, read_jsonl
from card_straightener.picks import iou, pair_cards

RAW, OUT = Path("out/mirage/raw/objects"), Path("out/mirage/outline")
RATIO = 63 / 88


def order(q: np.ndarray) -> np.ndarray:
    """TL TR BR BL (image orientation), clockwise."""
    c = q.mean(axis=0)
    q = q[np.argsort(np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0]))]
    return np.roll(q, -int(np.argmin(q.sum(axis=1))), axis=0)


def fit_quad(poly: np.ndarray) -> np.ndarray:
    """Four corners from a region outline: the hull reduced to 4 points, else its rotated box."""
    hull = cv2.convexHull(poly.astype(np.float32))
    per = cv2.arcLength(hull, True)
    for eps in np.linspace(0.01, 0.12, 23):
        a = cv2.approxPolyDP(hull, eps * per, True)
        if len(a) == 4:
            return order(a.reshape(4, 2).astype(float))
        if len(a) < 4:
            break
    return order(cv2.boxPoints(cv2.minAreaRect(hull)).astype(float))


def regions(name: str, size: tuple[int, int]) -> list[dict]:
    """The regions with their polygon (the largest part) and quad in photo pixels."""
    r = json.loads((RAW / f"{name}.json").read_text())
    if "error" in r:
        raise RuntimeError(f"{name}: {r['error']}")
    out = []
    for o in r.get("objects", []):
        m = o.get("mask") or []
        parts = m if m and isinstance(m[0], list) else [m]
        parts = [np.array(q, float).reshape(-1, 2) * np.array(size) / 1000 for q in parts if len(q) >= 8]
        if not parts:
            continue
        poly = max(parts, key=lambda q: cv2.contourArea(q.astype(np.float32)))
        out.append({"name": o.get("name", ""), "score": float(o.get("score", 0)), "poly": poly, "quad": fit_quad(poly)})
    return sorted(out, key=lambda o: -o["score"])


def mask_iou(poly: np.ndarray, quad: np.ndarray, size: tuple[int, int]) -> float:
    s = 800 / max(size)
    shape = (int(size[1] * s) + 1, int(size[0] * s) + 1)
    a, b = np.zeros(shape, np.uint8), np.zeros(shape, np.uint8)
    cv2.fillPoly(a, [np.round(poly * s).astype(np.int32)], 1)
    cv2.fillPoly(b, [np.round(quad * s).astype(np.int32)], 1)
    return float((a & b).sum() / max(1, (a | b).sum()))


def pick(regs: list[dict], size: tuple[int, int]) -> dict | None:
    """What a detector without the answer would take."""
    def value(o):
        q = o["quad"]
        w = (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) / 2
        h = (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / 2
        ratio = min(w, h) / max(w, h, 1)
        area = cv2.contourArea(q.astype(np.float32)) / (size[0] * size[1])
        return o["score"] * math.sqrt(area) if abs(ratio - RATIO) < 0.12 and area > 0.03 else 0
    best = max(regs, key=value, default=None)
    return best if best is not None and value(best) > 0 else None


_signals: dict[str, object] = {}  # the last photo's signals: the same for both variants


def shared_signals(name: str):
    compute = P.compute_signals

    def cached(work, depth_map=None):
        if name not in _signals:
            _signals.clear()
            _signals[name] = compute(work, depth_map)
        return _signals[name]
    return compute, cached


def run(path: Path, refs: list[np.ndarray], opts: P.Options, extra: list[np.ndarray] | None) -> dict:
    """Detection as in scripts/benchmark.py; `extra` quads (work pixels) join the contour quads."""
    image = load_image(path, opts.work_size)
    orig = C.contour_quads
    if extra:
        work = [(image.to_work(q), "mirage") for q in extra]
        # the first call is the photo's own candidate generation (the masked pass passes `contours`)
        C.contour_quads = lambda sig, contours=None: orig(sig, contours) + (work if contours is None else [])
    compute, P.compute_signals = shared_signals(path.name)
    try:
        det = P.detect(image, opts)
        found = [P.finish(det, k.candidate, k.rank) for k in det.cards] if det.cards else [P.finish(det, None, 1)]
    finally:
        C.contour_quads = orig
        P.compute_signals = compute
    quads = [det.image.to_original(np.asarray(c.quad, float)) for c in det.candidates]
    pairs = {j: i for i, j, _ in pair_cards([r.quad for r in found], refs)}
    prim = max(refs, key=lambda r: iou(found[0].quad, r))
    return {"primary": P.corner_error(found[0].quad, prim), "source": det.candidates[0].source if det.candidates else "", "found": len(found),
            "cards": [P.corner_error(found[pairs[j]].quad, r) if j in pairs else None for j, r in enumerate(refs)],
            "recall": [max((iou(q, r) for q in quads), default=0.0) for r in refs]}


def report(rows: list[dict]) -> None:
    pct = lambda v: "missed" if v is None else f"{v:.1%}"  # noqa: E731
    print("| card | mask IoU | name | score (rank) | picked quad | best quad | recall base → with | error base → with |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    cards = [(r, j) for r in rows for j in range(len(r["mask"]))]
    for r, j in cards:
        m = r["mask"][j]
        print(f"| {r['name']}#{j + 1} | {m['iou']:.2f} | {m['name']} | {m['score']:.2f} ({m['rank']}) | {pct(r['picked'][j])} "
              f"| {pct(m['quad_error'])} | {r['base']['recall'][j]:.2f} → {r['with']['recall'][j]:.2f} "
              f"| {pct(r['base']['cards'][j])} → {pct(r['with']['cards'][j])} |")
    ious = np.array([r["mask"][j]["iou"] for r, j in cards])
    qe = np.array([1.0 if (e := r["mask"][j]["quad_error"]) is None else e for r, j in cards])
    single = [r for r in rows if len(r["mask"]) == 1]
    picked = np.array([1.0 if r["picked"][0] is None else r["picked"][0] for r in single])
    print(f"\n{len(cards)} cards on {len(rows)} photos. Mask IoU median {np.median(ious):.2f}, >= 0.9: {(ious >= .9).sum()}, "
          f">= 0.8: {(ious >= .8).sum()}, < 0.5: {(ious < .5).sum()}. Best quad: median error {np.median(qe):.1%}, "
          f"<= 2%: {(qe <= .02).sum()}, <= 5%: {(qe <= .05).sum()}. "
          f"Picked quad, {len(single)} single-card photos: median {np.median(picked):.1%}, <= 5%: {(picked <= .05).sum()}")
    for k in ("base", "with"):
        e = np.array([r[k]["primary"] for r in rows])
        c = [r[k]["cards"][j] for r, j in cards]
        rec = np.array([r[k]["recall"][j] for r, j in cards])
        print(f"{k:>5}: primary mean {e.mean():.2%} median {np.median(e):.2%}; cards missed {sum(x is None for x in c)}, "
              f"mean of found {np.mean([x for x in c if x is not None]):.2%}; candidate recall mean {rec.mean():.3f}, min {rec.min():.2f}")
    moved = [r["name"] for r in rows if abs(r["base"]["primary"] - r["with"]["primary"]) > 1e-3]
    print("primary changed on:", ", ".join(moved) or "none")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--shard", default="0/1")
    p.add_argument("--depth", action="store_true", help="the pipeline with the depth model")
    p.add_argument("--report", action="store_true")
    a = p.parse_args()
    out = OUT / ("depth" if a.depth else "plain")
    if a.report:
        report([json.loads(f.read_text()) for f in sorted(out.glob("*.json"))])
        return 0
    out.mkdir(parents=True, exist_ok=True)
    photos: dict[str, list] = {}
    for row in read_jsonl("data/annotations.jsonl"):
        photos.setdefault(row["path"], []).append(np.array(row["quad"], float))
    k, n = map(int, a.shard.split("/"))
    cv2.setNumThreads(3)
    opts = P.Options(dewarp="off", align="edges", classify=False, depth=a.depth)
    for rel in sorted(photos)[k::n]:
        path, refs = Path(rel), photos[rel]
        if (out / f"{path.name}.json").exists():
            continue
        size = load_image(path).size
        regs = regions(path.name, size)
        chosen = pick(regs, size)
        masks = []
        for ref in refs:
            if not regs:  # nothing found in the photo: a complete miss
                masks.append({"iou": 0.0, "name": "(nothing)", "score": 0.0, "rank": 0, "quad_error": None})
                continue
            v = [mask_iou(o["poly"], ref, size) for o in regs]
            i = int(np.argmax(v))
            masks.append({"iou": v[i], "name": regs[i]["name"], "score": regs[i]["score"], "rank": i + 1,
                          "quad_error": P.corner_error(regs[i]["quad"], ref)})
        extra = [o["quad"] for o in regs]
        row = {"name": path.name, "regions": len(regs), "mask": masks,
               "picked": [P.corner_error(chosen["quad"], r) if chosen else None for r in refs],
               "base": run(path, refs, opts, None), "with": run(path, refs, opts, extra)}
        (out / f"{path.name}.json").write_text(json.dumps(row, default=float))
        print(path.name, f"{row['base']['primary']:.2%} -> {row['with']['primary']:.2%}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
