"""Mirage as a hint instead of a candidate source, and as an occluder finder (cached regions only).

  uv run lab/mirage-eval/hint.py --shard 0/3    # detection per annotated photo, one JSON each
  uv run lab/mirage-eval/hint.py --report       # re-ranking for several hint strengths
  uv run lab/mirage-eval/hint.py --occluders    # hand / stand regions against the painted masks

Re-ranking: score × (1 - s + s × IoU(candidate, region)), with the region a detector would pick
without the answer (`outline.pick`). Errors are of the winning candidate, before
refinement. Without a hint the order stays as it is.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import cv2
import numpy as np

from card_straightener import pipeline as P
from card_straightener.imageio import annotation_path, load_image, read_jsonl
from outline import mask_iou, pick, regions

OUT = Path("out/mirage/hint")
OCCLUDER = re.compile(r"hand|finger|thumb|arm|person|stand|holder|easel|hook|clip|spoon", re.I)


def photos() -> dict[str, list]:
    out: dict[str, list] = {}
    for row in read_jsonl("data/annotations.jsonl"):
        out.setdefault(row["path"], []).append(np.array(row["quad"], float))
    return out


def detect(shard: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    k, n = map(int, shard.split("/"))
    cv2.setNumThreads(3)
    for rel, refs in sorted(photos().items())[k::n]:
        dst = OUT / f"{Path(rel).name}.json"
        if dst.exists():
            continue
        image = load_image(rel)
        det = P.detect(image, P.Options(masked_pass="off", classify=False))
        cands = [(c.score, image.to_original(np.asarray(c.quad, float))) for c in det.candidates[:400]]
        region = pick(regions(Path(rel).name, image.size), image.size)
        dst.write_text(json.dumps({
            "name": Path(rel).name, "scores": [s for s, _ in cands],
            "errors": [min(P.corner_error(q, r) for r in refs) for _, q in cands],
            "hint": None if region is None else [mask_iou(region["poly"], q, image.size) for _, q in cands],
            "hint_name": region and region["name"]}))


def report() -> None:
    rows = [json.loads(f.read_text()) for f in sorted(OUT.glob("*.json"))]
    strengths = (0, 0.25, 0.5, 0.75, 1)
    print("| photo | region | " + " | ".join(f"s={s}" for s in strengths) + " |")
    print("| --- | --- |" + " --- |" * len(strengths))
    table = []
    for r in rows:
        sc, h = np.array(r["scores"]), np.array(r["hint"] if r["hint"] else [1.0] * len(r["scores"]))
        sc[0] = sc.max() * 1.0001  # the rules (promote_outer, ...) put a winner first without changing its score
        table.append([r["errors"][int(np.argmax(sc * (1 - s + s * h)))] if s else r["errors"][0] for s in strengths])
        print(f"| {r['name']} | {r['hint_name'] or '-'} | " + " | ".join(f"{e:.1%}" for e in table[-1]) + " |")
    t = np.array(table)
    print("| mean | | " + " | ".join(f"{v:.1%}" for v in t.mean(axis=0)) + " |")
    print("| worse / better than s=0 | | " + " | ".join(
        f"{(t[:, i] > t[:, 0] + .005).sum()} / {(t[:, i] < t[:, 0] - .005).sum()}" for i in range(len(strengths))) + " |")


def occluders() -> None:
    quads = {k: v[0] for k, v in photos().items() if len(v) == 1}
    for row in read_jsonl("data/regression.jsonl"):
        quads.setdefault(row["source"], np.array(row["quad"], float))
    print("| photo | painted (of card) | Mirage regions (score) | recall | precision / false area |")
    print("| --- | --- | --- | --- | --- |")
    for rel, quad in sorted(quads.items()):
        path = Path(rel)
        size = load_image(path).size
        blank = np.zeros((size[1], size[0]), np.uint8)
        card = cv2.fillConvexPoly(blank.copy(), np.round(quad).astype(np.int32), 1) > 0
        hits = [o for o in regions(path.name, size) if OCCLUDER.search(o["name"]) and o["score"] >= 0.25]
        found = blank.copy()
        for o in hits:
            cv2.fillPoly(found, [np.round(o["poly"]).astype(np.int32)], 1)
        found = (found > 0) & card
        occ = annotation_path(path, "occlusion")
        true = (cv2.imread(str(occ), cv2.IMREAD_UNCHANGED)[..., 3] > 127) & card if occ.exists() else None
        if true is None and not found.any():
            continue
        names = ", ".join(f"{o['name']} {o['score']:.2f}" for o in hits) or "none"
        if true is None:
            print(f"| {path.name} | - | {names} | - | false area {found.sum() / card.sum():.1%} |")
        else:
            tp = (found & true).sum()
            print(f"| {path.name} | {true.sum() / card.sum():.1%} | {names} | {tp / true.sum():.0%} "
                  f"| {tp / found.sum() if found.any() else float('nan'):.0%} |")


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--shard", default="0/1")
p.add_argument("--report", action="store_true")
p.add_argument("--occluders", action="store_true")
a = p.parse_args()
report() if a.report else occluders() if a.occluders else detect(a.shard)
