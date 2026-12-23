"""Measure corner accuracy and compare with the previous benchmark run.

Datasets: synthetic scenes (truth.jsonl from card-straightener synth) and hand-checked real
photos (data/annotations.jsonl). The error of an image is the largest corner distance
divided by the true card diagonal. Each run is saved to data/benchmarks/ (tracked in git)
and compared image-by-image with the previous run.

  uv run card-straightener synth -o out/synthetic
  uv run scripts/benchmark.py --synthetic out/synthetic --label "baseline"

With --occlusion, the occlusion mask is scored against true occluder masks: recall (covered card
pixels found), precision (found card pixels really covered), IoU, and the false area (found card
pixels relative to the card) on images without an occluder. Synthetic scenes bring their own
masks. Real photos: every non-official photo in --examples is scored; a hand-painted
<stem>.occlusion.png (photo space, any opaque pixel = occluder) marks what covers the card, and a
photo without one must have no occlusion. Photos with a <stem>.cards.png (two valid, overlapping
cards; either may be the one detected) are left out for now.
Scores are clipped to the card (reference corners from --annotations, else the detected outline).
They are printed and saved, not compared across runs.

  uv run scripts/benchmark.py --occlusion --depth --label "occlusion baseline"
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from card_straightener.feedback import git_commit
from card_straightener.imageio import annotation_path, iter_images, official_names, read_jsonl
from card_straightener.picks import best_quad
from card_straightener.pipeline import DetectionError, Options, corner_error, process

ROOT = Path(__file__).resolve().parents[1]

BENCH_DIR = ROOT / "data" / "benchmarks"


def items(args) -> list[tuple[str, Path, np.ndarray, Path | None]]:
    """(key, image, true quad, occluder mask or None) per test item."""
    out = []
    if args.synthetic:
        for row in read_jsonl(args.synthetic / "truth.jsonl"):
            occ = args.synthetic / row["occluder"] if row.get("occluder") else None
            out.append((f"synthetic/{row['name']}", args.synthetic / row["name"], np.array(row["quad"]), occ))
    if args.annotations and args.annotations.exists():
        # several cards of one photo (plan 22): their quads together, (k, 4, 2); the detected card is
        # scored against the one it overlaps most (picks.best_quad)
        photos: dict[str, list] = {}
        for row in read_jsonl(args.annotations):
            if (ROOT / row["path"]).exists():
                photos.setdefault(row["path"], []).append(row["quad"])
        for rel, quads in photos.items():
            path = ROOT / rel
            out.append((f"real/{path.name}", path, np.array(quads if len(quads) > 1 else quads[0], float), None))
    return out


def card_area(shape: tuple[int, ...], quad: np.ndarray) -> np.ndarray:
    card = np.zeros(shape[:2], np.uint8)
    cv2.fillConvexPoly(card, np.round(quad).astype(np.int32), 1)
    return card.astype(bool)


def real_truth(photo: Path, shape: tuple[int, ...]) -> np.ndarray | None:
    """True occluder pixels of a real photo from its hand-painted <stem>.occlusion.png (any opaque
    pixel), or None: a photo without one has nothing in front of the card."""
    occ = annotation_path(photo, "occlusion")
    if not occ.exists():
        return None
    a = cv2.imread(str(occ), cv2.IMREAD_UNCHANGED)
    if a is None or a.ndim != 3 or a.shape[2] != 4:
        raise ValueError(f"{occ}: expected an RGBA PNG")
    if a.shape[:2] != shape[:2]:
        raise ValueError(f"{occ}: size {a.shape[1]}x{a.shape[0]} differs from the photo {shape[1]}x{shape[0]}")
    true = a[..., 3] > 127
    return true if true.any() else None


def real_occlusion_scores(mask: np.ndarray, true: np.ndarray | None, quad: np.ndarray) -> dict[str, float]:
    """Like occlusion_scores, for real photos: everything counted inside the card only."""
    card = card_area(mask.shape, quad)
    found = (mask > 127) & card
    if true is None:
        return {"false_area": float(found.sum() / max(1, card.sum()))}
    true = true & card
    hit, union = float((found & true).sum()), float((found | true).sum())
    # Occluders inside the card are often tiny (a stand's hook tips): also count whole objects,
    # each found if at least a quarter of it is marked.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(true.astype(np.uint8), connectivity=8)
    objects = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= max(20, 2e-4 * card.sum())]
    seen = sum(1 for i in objects if found[labels == i].mean() >= 0.25)
    return {"recall": hit / max(1.0, float(true.sum())), "precision": hit / float(found.sum()) if found.any() else 1.0,
            "iou": hit / max(1.0, union), "covered": float(true.sum() / max(1, card.sum())),
            "objects": len(objects), "objects_found": seen}


def occlusion_scores(mask: np.ndarray, truth: Path | None, quad: np.ndarray) -> dict[str, float]:
    """Found vs. true covered pixels. Without an occluder: the found area relative to the card."""
    found = mask > 127
    if truth is None:
        card = np.zeros(mask.shape, np.uint8)
        cv2.fillConvexPoly(card, np.round(quad).astype(np.int32), 1)
        return {"false_area": float(found.sum() / max(1, card.sum()))}
    true = cv2.imread(str(truth), cv2.IMREAD_GRAYSCALE) > 127
    card = np.zeros(mask.shape, np.uint8)
    cv2.fillConvexPoly(card, np.round(quad).astype(np.int32), 1)
    found &= card.astype(bool)  # the truth covers card pixels only; the mask may go beyond the outline on purpose
    hit = float((found & true).sum())
    return {"recall": hit / max(1.0, float(true.sum())), "precision": hit / float(found.sum()) if found.any() else 1.0}


def summarize(errors: list[float]) -> dict[str, float]:
    e = np.array(errors)
    return {"n": int(len(e)), "mean": float(e.mean()), "median": float(np.median(e)),
            "ok@1%": float((e < 0.01).mean()), "ok@2%": float((e < 0.02).mean()), "ok@5%": float((e < 0.05).mean())}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--synthetic", type=Path, help="directory with truth.jsonl")
    p.add_argument("--annotations", type=Path, default=ROOT / "data" / "annotations.jsonl")
    p.add_argument("--label", default="", help="short description of the change being measured")
    p.add_argument("--no-save", action="store_true")
    p.add_argument("--compare", type=Path, help="benchmark file to compare with (default: latest)")
    p.add_argument("--occlusion", action="store_true",
                   help="also score the occlusion mask (synthetic scenes and the real photos in --examples)")
    p.add_argument("--edge-model", action="store_true", help="occlusion with the learned edge detector (implies --occlusion)")
    p.add_argument("--depth", action="store_true", help="use the depth model (outline evidence and occlusion)")
    p.add_argument("--examples", type=Path, default=ROOT / "examples", help="real photos for the occlusion score")
    p.add_argument("--links", type=Path, default=ROOT / "examples" / "links.jsonl",
                   help="links JSONL; official scans are left out of the occlusion score")
    args = p.parse_args()

    occlusion = args.occlusion or args.edge_model
    todo = items(args)
    if occlusion and args.examples:
        # Real photos without reference corners: occlusion only (no corner error).
        official = official_names(args.links) if args.links else set()
        have = {p.resolve() for _, p, _, _ in todo}
        for path in iter_images([args.examples]):
            if annotation_path(path, "cards").exists():
                print(f"         {path.name}: two overlapping cards, occlusion not scored")
            elif path.name not in official and path.resolve() not in have:
                todo.append((f"photo/{path.name}", path, None, None))
    if not todo:
        print("nothing to benchmark", file=sys.stderr)
        return 1
    results = {}
    occ_scores: list[tuple[bool, dict[str, float]]] = []  # synthetic: (scene has an occluder, scores)
    real_occ: dict[str, dict[str, float]] = {}  # real photos: name -> scores
    for key, path, truth, occluder in todo:
        try:
            r = process(path, Options(dewarp="off", align="edges", classify=False, depth=args.depth,
                                      occlusion=occlusion, edge_model=args.edge_model))
        except DetectionError:
            print(f"   fail  {key}")
            if truth is not None:
                results[key] = {"error": 1.0, "warnings": ["failed"], "time": 0.0,
                                "truth": hashlib.sha1(np.round(truth, 1).tobytes()).hexdigest()[:10]}
            continue
        fp = hashlib.sha1(np.round(truth, 1).tobytes()).hexdigest()[:10] if truth is not None else None
        truth = best_quad(r.quad, truth) if truth is not None else None  # the reference card it overlaps most
        if occlusion and r.occlusion is None and not key.startswith("synthetic"):
            print(f"         {path.name}: flat input, occlusion not scored")
        if r.occlusion is not None and not key.startswith("synthetic"):
            card = truth if truth is not None else r.quad
            sc = real_occlusion_scores(r.occlusion.photo_mask, real_truth(path, r.image.bgr.shape), card)
            real_occ[path.name] = sc
            print(f"         {path.name}: " + (f"recall {sc['recall']:.0%}  precision {sc['precision']:.0%}  IoU {sc['iou']:.0%}  "
                                              f"objects {sc['objects_found']}/{sc['objects']}  (covered {sc['covered']:.2%} of the card)"
                                              if "recall" in sc else f"false area {sc['false_area']:.2%}"))
        if truth is None:
            continue
        err = corner_error(r.quad, truth)
        codes = r.analysis.codes
        t = r.timings.get("total", 0.0)
        if r.occlusion is not None and key.startswith("synthetic"):
            occ_scores.append((occluder is not None, occlusion_scores(r.occlusion.photo_mask, occluder, truth)))
        # fp: fingerprint of the ground truth (all cards): only identical test items are compared across runs.
        results[key] = {"error": round(err, 5), "warnings": codes, "time": round(t, 2), "truth": fp}
        flag = "" if err < 0.02 else "  <-- off" if err < 0.05 else "  <-- WRONG"
        print(f"{err:7.2%}  {key}{flag}")

    groups = {}
    for prefix in ("synthetic", "real"):
        errs = [v["error"] for k, v in results.items() if k.startswith(prefix)]
        if errs:
            groups[prefix] = summarize(errs)
    record = {"date": dt.datetime.now().isoformat(timespec="seconds"), "commit": git_commit(), "label": args.label,
              "summary": groups, "results": results}

    print()
    for name, s in groups.items():
        print(f"{name:10s} n={s['n']:3d} mean={s['mean']:.2%} median={s['median']:.2%} "
              f"ok@1%={s['ok@1%']:.0%} ok@2%={s['ok@2%']:.0%} ok@5%={s['ok@5%']:.0%}")

    if real_occ:
        with_occ = {k: v for k, v in real_occ.items() if "recall" in v}
        without = {k: v["false_area"] for k, v in real_occ.items() if "false_area" in v}
        record["occlusion_real"] = real_occ
        if with_occ:
            print(f"occlusion  real n={len(with_occ)} with occluder: recall mean {np.mean([x['recall'] for x in with_occ.values()]):.0%}, "
                  f"precision mean {np.mean([x['precision'] for x in with_occ.values()]):.0%}, "
                  f"IoU mean {np.mean([x['iou'] for x in with_occ.values()]):.0%}, "
                  f"objects found {sum(x['objects_found'] for x in with_occ.values())}/{sum(x['objects'] for x in with_occ.values())}")
        if without:
            print(f"occlusion  real n={len(without)} without: false area mean {np.mean(list(without.values())):.2%}, "
                  f"photos with any {np.mean([x > 0 for x in without.values()]):.0%}"
                  + "".join(f"\n             {k}: {v:.2%}" for k, v in without.items() if v > 0))

    if occ_scores:
        with_occ = [sc for has, sc in occ_scores if has]
        without = [sc["false_area"] for has, sc in occ_scores if not has]
        record["occlusion"] = {"with": with_occ, "without": without}
        if with_occ:
            print(f"occlusion  n={len(with_occ)} with occluder: recall mean {np.mean([x['recall'] for x in with_occ]):.0%} "
                  f"(found >= 50%: {np.mean([x['recall'] >= 0.5 for x in with_occ]):.0%}), "
                  f"precision mean {np.mean([x['precision'] for x in with_occ]):.0%}")
        if without:
            print(f"occlusion  n={len(without)} without: false area mean {np.mean(without):.2%}, "
                  f"scenes with any {np.mean([x > 0 for x in without]):.0%}")

    previous = args.compare or (sorted(BENCH_DIR.glob("*.json"))[-1] if BENCH_DIR.exists() and any(BENCH_DIR.glob("*.json")) else None)
    if previous:
        old = json.loads(previous.read_text())
        print(f"\ncompared with {previous.name} ({old.get('label', '')}):")
        same = sum(1 for k, v in results.items() if old["results"].get(k, {}).get("truth") == v["truth"])
        print(f"  {same}/{len(results)} items have identical ground truth")
        for name, s in groups.items():
            o = old["summary"].get(name)
            if o:
                print(f"  {name:10s} mean {o['mean']:.2%} -> {s['mean']:.2%}   ok@2% {o['ok@2%']:.0%} -> {s['ok@2%']:.0%}")
        for k, v in results.items():
            ov = old["results"].get(k)
            if ov and ov.get("truth") == v["truth"] and abs(ov["error"] - v["error"]) > 0.005:
                tag = "better" if v["error"] < ov["error"] else "WORSE"
                print(f"  {tag:6s} {k}: {ov['error']:.2%} -> {v['error']:.2%}")
    if not args.no_save:
        BENCH_DIR.mkdir(parents=True, exist_ok=True)
        out = BENCH_DIR / f"{dt.datetime.now():%Y%m%d-%H%M%S}.json"
        out.write_text(json.dumps(record, indent=1))
        print(f"\nsaved {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
