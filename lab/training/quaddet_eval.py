"""Yardstick: the open card detector QuadDet (CardCorpus, Apache-2.0) on our annotated photos.

    lab/training/.venv/bin/python lab/training/quaddet_eval.py

Reads the model and its reference code from out/cardcorpus (see README.md). Per annotated card: the found card with the
largest overlap, its IoU and corner error (largest corner distance / card diagonal, as scripts/benchmark.py). The raw
output of the network, before any of our refinement. Result: out/training/quaddet.json.
"""

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch

from card_straightener.imageio import load_image, read_jsonl
from card_straightener.picks import iou, pair_cards
from card_straightener.pipeline import corner_error

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "out" / "cardcorpus"
sys.path.insert(0, str(CC / "code" / "scanner"))
from cardcorpus_scanner.detector import Detector, containment  # noqa: E402

SETS = {"examples": "data/annotations.jsonl", "normal": "examples_official/annotations.jsonl", "miror": "examples_miror/annotations.jsonl"}


def references(name: str) -> dict[str, list[np.ndarray]]:
    out = defaultdict(list)
    for row in read_jsonl(ROOT / SETS[name]):
        if (ROOT / row["path"]).exists():
            out[row["path"]].append(np.array(row["quad"], float))
    return dict(out)


def aligned_error(quad: np.ndarray, ref: np.ndarray) -> float:
    """The corner error in the best of the four turns: which corner comes first is not the detector's task."""
    return min(corner_error(np.roll(quad, k, axis=0), ref) for k in range(4))


def main() -> None:
    torch.set_num_threads(3)
    cfg = json.loads((CC / "model" / "pipeline.json").read_text())["detector"]
    det = Detector(CC / "model" / "models" / "detector.safetensors", cfg["model"], cfg["conf"])
    out = {}
    for name in SETS:
        errors, ious, missed, extra, times = [], [], 0, 0, []
        for rel, refs in references(name).items():
            img = cv2.cvtColor(load_image(ROOT / rel).bgr, cv2.COLOR_BGR2RGB)
            t = time.perf_counter()
            found = containment(det(img), img.shape[1], img.shape[0], cfg["contain"])
            times.append(time.perf_counter() - t)
            quads = [np.array(q, float) for _, q in found]
            pairs = {j: (i, v) for i, j, v in pair_cards(quads, refs)}
            extra += len(quads) - len(pairs)
            for j, ref in enumerate(refs):
                best = max((iou(q, ref) for q in quads), default=0.0)
                e = aligned_error(quads[pairs[j][0]], ref) if j in pairs else None
                out[f"{Path(rel).name}#{j + 1}"] = {"set": name, "iou": round(best, 3), "error": e and round(e, 4),
                                                    "score": round(found[pairs[j][0]][0], 3) if j in pairs else None}
                ious.append(best)
                errors.append(e) if e is not None else None
                missed += e is None
        e = np.array(errors)
        print(f"{name:9} cards {len(ious):3} missed {missed:2} unpaired found {extra:2} | error mean {e.mean():.2%} median {np.median(e):.2%} "
              f"<1% {(e < .01).sum()} <2% {(e < .02).sum()} >5% {(e > .05).sum()} | IoU>=.9 {np.mean(np.array(ious) >= .9):.0%} | {np.mean(times):.2f} s")
    (ROOT / "out" / "training" / "quaddet.json").write_text(json.dumps(out, indent=1))
    for k, v in out.items():
        if v["error"] is None or v["error"] > .04:
            print(k, v)


if __name__ == "__main__":
    main()
