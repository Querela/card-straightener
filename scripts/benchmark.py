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

Real photos per card (plan 23): every card of the photo's card list is extracted and paired one to
one with the annotated cards by IoU (>= 0.3). `real/<photo>` stays the primary card scored against
the annotation it overlaps most (comparable with earlier runs); `real/<photo>#<card>` is each
annotated card (annotation card id) with the error of the found card paired with it, or missed.
Extra cards (found, paired with no annotation) are counted on photos whose cards are all
annotated (as many records as the `links.jsonl` number; 1 for photos not tagged `multiple`).
Candidate recall: for each annotated card the best IoU among all ranked candidates, that
candidate's rank and its score relative to the winner: a low IoU means the card's outline was
never proposed (generation), a good IoU at a low rank means it lost the ranking.

  uv run scripts/benchmark.py --recall --no-save
  uv run scripts/benchmark.py --recall-images out/recall --no-save   # winner, best candidate, reference
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import few_threads  # before NumPy

import cv2
import numpy as np

from card_straightener.feedback import git_commit
from card_straightener.debug import put_text
from card_straightener.imageio import annotation_path, iter_images, load_image, official_names, read_jsonl
from card_straightener.picks import best_quad, iou, pair_cards
from card_straightener.pipeline import DetectionError, Options, corner_error, detect, finish, process

ROOT = Path(__file__).resolve().parents[1]

BENCH_DIR = ROOT / "data" / "benchmarks"


def items(args) -> list[tuple[str, Path, np.ndarray, Path | None]]:
    """(key, image, true quad, occluder mask or None) per test item. Real photos: the quads of all
    annotated cards, (k, 4, 2) for several; their card ids in `card_ids(args)`."""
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


def card_ids(annotations: Path) -> dict[str, list[int]]:
    """The annotation card ids per photo name, in file order (the order of `items`' quads)."""
    out: dict[str, list[int]] = {}
    if annotations and annotations.exists():
        for row in read_jsonl(annotations):
            if (ROOT / row["path"]).exists():
                out.setdefault(Path(row["path"]).name, []).append(int(row.get("card", 1)))
    return out


def expected_counts(links: Path | None) -> dict[str, int]:
    """Cards per photo from the links tags: `number` for photos tagged `multiple`, else 1."""
    out: dict[str, int] = {}
    if links and links.exists():
        for row in read_jsonl(links):
            if row.get("name"):
                out[row["name"]] = int(row.get("number", 1)) if "multiple" in row.get("tags", []) else 1
    return out


def fingerprint(quad: np.ndarray) -> str:
    return hashlib.sha1(np.round(np.asarray(quad, float), 1).tobytes()).hexdigest()[:10]


def recall(det, refs: list[np.ndarray]) -> list[dict]:
    """Per reference card: the best IoU among the ranked candidates (photo space), its rank (1 =
    the winner) and its score relative to the winner's."""
    if not det.candidates:
        return [{"iou": 0.0, "rank": None, "rel_score": None} for _ in refs]
    quads = [det.image.to_original(np.asarray(c.quad, np.float64)) for c in det.candidates]
    top = det.candidates[0].score or 1.0
    out = []
    for ref in refs:
        scores = [iou(q, ref) for q in quads]
        k = int(np.argmax(scores))
        out.append({"iou": round(float(scores[k]), 3), "rank": k + 1, "rel_score": round(det.candidates[k].score / top, 3)})
    return out


def recall_image(path: Path, det, results: list, refs: list[np.ndarray], rec: list[dict], out_dir: Path) -> None:
    """The photo with the found cards (red, the primary thicker), each reference (green) and the best
    candidate for it (yellow, dashed look by thin lines), scaled to 1400 px."""
    img = det.image.bgr.copy()
    s = 1400 / max(img.shape[:2])
    img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    poly = lambda q, col, t: cv2.polylines(img, [np.round(np.asarray(q) * s).astype(np.int32)], True, col, t, cv2.LINE_AA)  # noqa: E731
    for i, r in enumerate(results):
        poly(r.quad, (0, 0, 255), 4 if i == 0 else 2)
    quads = [det.image.to_original(np.asarray(c.quad, np.float64)) for c in det.candidates]
    for ref, rc in zip(refs, rec):
        poly(ref, (0, 200, 0), 2)
        if rc["rank"]:
            q = quads[rc["rank"] - 1]
            poly(q, (0, 220, 255), 1)
            x, y = (np.asarray(q) * s).min(axis=0)
            put_text(img, f"#{rc['rank']} IoU {rc['iou']:.2f}", (int(x) + 4, int(y) + 18), (0, 220, 255), 0.5)
    put_text(img, f"{path.name}: found (red), reference (green), best candidate (yellow)", (8, 22), (255, 255, 255), 0.6)
    out_dir.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_dir / f"{path.stem}_recall.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 88])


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


def score_cards(path: Path, det, found: list, refs: list[np.ndarray], ids: list[int], expected: int | None, args) -> dict:
    """Pair the found cards with the annotated cards of one photo (plan 23): per annotated card id an
    entry {error, found_rank, pair_iou, truth, recall} or {error: None, missed: True, ...}; extra
    found cards when every card of the photo is annotated (else None)."""
    pairs = pair_cards([r.quad for r in found], refs)
    rec = recall(det, refs)
    cards = {}
    for j, (cid, ref) in enumerate(zip(ids, refs)):
        hit = next(((i, v) for i, jj, v in pairs if jj == j), None)
        entry = {"truth": fingerprint(ref), "recall": rec[j]}
        if hit is None:
            entry.update(error=None, missed=True)
        else:
            i, v = hit
            entry.update(error=round(corner_error(found[i].quad, ref), 5), found_rank=i + 1, pair_iou=round(v, 3))
        cards[cid] = entry
    complete = expected is not None and len(refs) >= expected
    if args.recall_images:
        recall_image(path, det, found, refs, rec, args.recall_images)
    return {"cards": cards, "found": len(found), "extra": len(found) - len(pairs) if complete else None}


def print_cards(cards_found: dict, show_recall: bool) -> None:
    """The per-card table (and the candidate recall)."""
    print("\nper annotated card" + ("  (recall: best candidate IoU, its rank, score / winner)" if show_recall else ""))
    for name, info in cards_found.items():
        for cid, e in info["cards"].items():
            if e.get("missed"):
                res = "  missed"
            else:
                res = f"{e['error']:7.2%}  found card {e['found_rank']} (IoU {e['pair_iou']:.2f})"
            rc = e["recall"]
            extra = (f"   recall IoU {rc['iou']:.2f} rank {rc['rank']} score {rc['rel_score']:.2f}"
                     if show_recall and rc["rank"] else "")
            print(f"  {name}#{cid:<3d} {res}{extra}")
        if info["extra"]:
            print(f"  {name}: {info['extra']} extra card(s) found")


def main() -> int:
    """Run the benchmark.

    Flow:
    1. Choose the items: scenes and photos with ground truth, for the occlusion score also others.
    2. Run the pipeline on each and score it.
    3. Summaries per group of items and over the annotated cards.
    4. Print them.
    5. Compare with an earlier run.
    6. Save the record.
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--synthetic", type=Path, help="directory with truth.jsonl")
    p.add_argument("--annotations", type=Path, default=ROOT / "data" / "annotations.jsonl")
    p.add_argument("--label", default="", help="short description of the change being measured")
    p.add_argument("--no-save", action="store_true")
    p.add_argument("--compare", type=Path, help="benchmark file to compare with (default: latest)")
    p.add_argument("--occlusion", action="store_true",
                   help="also score the occlusion mask (synthetic scenes and the real photos in --examples)")
    p.add_argument("--edge-model", action="store_true", help="occlusion with the learned edge detector (implies --occlusion)")
    p.add_argument("--official", action="store_true", help="use the known designs of official cards (extract --official)")
    p.add_argument("--card-model", action="store_true", help="find cards with the learned network (extract --card-model)")
    p.add_argument("--depth", action="store_true", help="use the depth model (outline evidence and occlusion)")
    p.add_argument("--examples", type=Path, default=ROOT / "examples", help="real photos for the occlusion score")
    p.add_argument("--links", type=Path, default=ROOT / "examples" / "links.jsonl",
                   help="links JSONL; official scans are left out of the occlusion score")
    p.add_argument("--recall", action="store_true", help="print the candidate recall per annotated card")
    p.add_argument("--recall-images", type=Path, help="write <photo>_recall.jpg (found, reference, best candidate) here")
    few_threads.add_option(p)
    args = p.parse_args()

    # 1. What to run: the scenes and photos with ground truth, for the occlusion score also other photos.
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

    # 2. Run the pipeline on each item and score it: outline, cards of the photo, occlusion mask.
    results = {}
    occ_scores: list[tuple[bool, dict[str, float]]] = []  # synthetic: (scene has an occluder, scores)
    real_occ: dict[str, dict[str, float]] = {}  # real photos: name -> scores
    ids = card_ids(args.annotations)
    expected = expected_counts(args.links)
    cards_found = {}  # real photo name -> per-card info (plan 23)
    for key, path, truth, occluder in todo:
        opts = Options(dewarp="off", align="edges", classify=False, depth=args.depth,
                       occlusion=occlusion, edge_model=args.edge_model, official=args.official,
                       finder=args.card_model)
        try:
            if key.startswith("real/"):
                # every card of the list (the primary first: the same result as `process`)
                det = detect(load_image(path, opts.work_size), opts)
                found = [finish(det, k.candidate, k.rank) for k in det.cards] if det.cards else [finish(det, None, 1)]
                r = found[0]
                refs = list(truth) if truth.ndim == 3 else [truth]
                cards_found[path.name] = score_cards(path, det, found, refs, ids.get(path.name, [1] * len(refs)),
                                                     expected.get(path.name), args)
            else:
                r = process(path, opts)
        except DetectionError:
            print(f"   fail  {key}")
            if truth is not None:
                results[key] = {"error": 1.0, "warnings": ["failed"], "time": 0.0, "truth": fingerprint(truth)}
                if key.startswith("real/"):
                    refs = list(truth) if truth.ndim == 3 else [truth]
                    for cid, ref in zip(ids.get(path.name, [1] * len(refs)), refs):
                        results[f"{key}#{cid}"] = {"error": None, "missed": True, "truth": fingerprint(ref)}
            continue
        fp = fingerprint(truth) if truth is not None else None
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

    # 3. Summaries: one per group of items, and one over the annotated cards.
    for name, info in cards_found.items():
        for cid, entry in info["cards"].items():
            results[f"real/{name}#{cid}"] = entry
    groups = {}
    for prefix in ("synthetic", "real"):
        errs = [v["error"] for k, v in results.items() if k.startswith(prefix) and "#" not in k]
        if errs:
            groups[prefix] = summarize(errs)
    per_card = {k: v for k, v in results.items() if "#" in k}
    if per_card:
        errs = [v["error"] for v in per_card.values() if v["error"] is not None]
        groups["cards"] = {**(summarize(errs) if errs else {"n": 0}), "annotated": len(per_card),
                           "missed": sum(1 for v in per_card.values() if v.get("missed")),
                           "extra": sum(i["extra"] or 0 for i in cards_found.values()),
                           "extra_photos": sum(1 for i in cards_found.values() if i["extra"] is not None)}
    record = {"date": dt.datetime.now().isoformat(timespec="seconds"), "commit": git_commit(), "label": args.label,
              "summary": groups, "results": results}

    # 4. Print them; the occlusion scores also go into the record.
    if cards_found:
        print_cards(cards_found, args.recall)
    print()
    for name, s in groups.items():
        line = (f"{name:10s} n={s['n']:3d} mean={s['mean']:.2%} median={s['median']:.2%} "
                f"ok@1%={s['ok@1%']:.0%} ok@2%={s['ok@2%']:.0%} ok@5%={s['ok@5%']:.0%}") if s["n"] else f"{name:10s} n=  0"
        if name == "cards":
            line += (f"  (per annotated card: {s['annotated']} annotated, {s['missed']} missed, "
                     f"{s['extra']} extra on {s['extra_photos']} fully annotated photos)")
        print(line)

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

    # 5. Compare with an earlier run, item by item where the ground truth is the same.
    previous = args.compare or (sorted(BENCH_DIR.glob("*.json"))[-1] if BENCH_DIR.exists() and any(BENCH_DIR.glob("*.json")) else None)
    if previous:
        old = json.loads(previous.read_text())
        print(f"\ncompared with {previous.name} ({old.get('label', '')}):")
        both = [k for k in results if k in old["results"]]
        same = sum(1 for k in both if old["results"][k].get("truth") == results[k]["truth"])
        print(f"  {same}/{len(both)} items in both runs have identical ground truth ({len(results) - len(both)} new)")
        for name, s in groups.items():
            o = old["summary"].get(name)
            if o and o.get("n") and s.get("n"):
                extra = (f"   missed {o['missed']} -> {s['missed']}   extra {o['extra']} -> {s['extra']}"
                         if name == "cards" else "")
                print(f"  {name:10s} mean {o['mean']:.2%} -> {s['mean']:.2%}   ok@2% {o['ok@2%']:.0%} -> {s['ok@2%']:.0%}{extra}")
        for k, v in results.items():
            ov = old["results"].get(k)
            if not ov or ov.get("truth") != v["truth"]:
                continue
            if (ov.get("error") is None) != (v.get("error") is None):
                print(f"  {'found' if v.get('error') is not None else 'MISSED':6s} {k}")
                continue
            if v.get("error") is not None and abs(ov["error"] - v["error"]) > 0.005:
                tag = "better" if v["error"] < ov["error"] else "WORSE"
                print(f"  {tag:6s} {k}: {ov['error']:.2%} -> {v['error']:.2%}")

    # 6. Save the record.
    if not args.no_save:
        BENCH_DIR.mkdir(parents=True, exist_ok=True)
        out = BENCH_DIR / f"{dt.datetime.now():%Y%m%d-%H%M%S}.json"
        out.write_text(json.dumps(record, indent=1))
        print(f"\nsaved {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
