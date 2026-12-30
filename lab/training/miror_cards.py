"""The Miror photos as straightened cards, 750 px wide, for the identity experiments (private, only in out/).

    lab/training/.venv/bin/python lab/training/miror_cards.py 0 2     # part 0 of 2

Outline: QuadDet, then our refinement close to it (without the known designs). -> out/training/miror/<file>.png
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from quaddet_eval import CC, Detector
from seeded_eval import wait_for_memory

from card_straightener.geometry import order_corners
from card_straightener.imageio import load_image, read_jsonl
from card_straightener.prints import CLOSE
from card_straightener.refine import GradientField, refine_quad

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "training" / "miror"
W, H = 750, 1047


def main() -> None:
    import torch

    torch.set_num_threads(2)
    cv2.setNumThreads(2)
    part, parts = int(sys.argv[1]), int(sys.argv[2])
    cfg = json.loads((CC / "model" / "pipeline.json").read_text())["detector"]
    det = Detector(CC / "model" / "models" / "detector.safetensors", cfg["model"], cfg["conf"])
    OUT.mkdir(parents=True, exist_ok=True)
    for i, row in enumerate(read_jsonl(ROOT / "examples_miror" / "truth.jsonl")):
        to = OUT / (Path(row["file"]).stem + ".png")
        if i % parts != part or to.exists():
            continue
        wait_for_memory(700)
        img = load_image(ROOT / "examples_miror" / row["file"]).bgr
        h, w = img.shape[:2]
        found = det(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        quad = np.array([[12, 12], [w - 12, 12], [w - 12, h - 12], [12, h - 12]], float)
        if found and cv2.contourArea(np.float32(found[0][1])) > 0.6 * w * h:
            quad = refine_quad(GradientField(img), order_corners(np.array(found[0][1], float)), (w, h), reach=CLOSE).quad
        else:
            print("plain crop:", row["file"], flush=True)
        m = cv2.getPerspectiveTransform(quad.astype(np.float32), np.float32([[0, 0], [W, 0], [W, H], [0, H]]))
        cv2.imwrite(str(to), cv2.warpPerspective(img, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))
    print("done", part, flush=True)


if __name__ == "__main__":
    main()
