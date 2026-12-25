"""Contact sheet of the subject models: mask over the picture (background darkened red).

  uv run lab/lineart-eval/subject.py run u2netp|isnet    one model per process
  uv run lab/lineart-eval/subject.py sheet               ->  out/lineart-eval/subject.jpg
"""

from __future__ import annotations

import resource
import sys
import time

import cv2
import numpy as np
from common import CARDS, OUT, art, enlarge, run, sheet

CACHE = OUT / "cache"


def u2netp(img: np.ndarray) -> np.ndarray:
    x = cv2.resize(img, (320, 320), interpolation=cv2.INTER_AREA)[..., ::-1] / 255.0
    x = (x / max(x.max(), 1e-6) - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    y = run("u2netp.onnx", x.transpose(2, 0, 1)[None])[0, 0]
    return cv2.resize((y - y.min()) / (y.max() - y.min()), img.shape[1::-1], interpolation=cv2.INTER_LINEAR)


def isnet(img: np.ndarray, model: str = "isnet-anime.onnx", side: int = 1024) -> np.ndarray:
    """skytnt/anime-seg: the picture centred on a black square, RGB 0..1."""
    h, w = img.shape[:2]
    s = side / max(h, w)
    small = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    hh, ww = small.shape[:2]
    y0, x0 = (side - hh) // 2, (side - ww) // 2
    x = np.zeros((side, side, 3), np.float32)
    x[y0:y0 + hh, x0:x0 + ww] = small[..., ::-1] / 255.0
    y = run(model, x.transpose(2, 0, 1)[None])[0, 0]
    return cv2.resize(y[y0:y0 + hh, x0:x0 + ww], (w, h), interpolation=cv2.INTER_LINEAR)


MODELS = {"u2netp": u2netp, "isnet": isnet, "isnet8": lambda x: isnet(x, "isnet-anime-int8.onnx")}


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "run":
        name, times = sys.argv[2], []
        for card in CARDS:
            img = enlarge(art(card), 1024)
            t = time.time()
            m = MODELS[name](img)
            times.append(time.time() - t)
            cv2.imwrite(str(CACHE / f"{card}-{name}.png"), np.clip(m * 255, 0, 255).astype(np.uint8))
        print(f"{name}: median {np.median(times):.1f} s, peak {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.1f} GB", flush=True)
        return
    rows, have = [], [m for m in MODELS if (CACHE / f"SM9_EN_53-{m}.png").exists()]
    for card in CARDS:
        img = enlarge(art(card), 1024)
        row = [(card, img)]
        for m in have:
            a = cv2.imread(str(CACHE / f"{card}-{m}.png"), 0)[..., None] / 255.0
            row.append((m, (img * a + (img * 0.25 + np.array([30, 0, 90])) * (1 - a)).astype(np.uint8)))
        rows.append(row)
    sheet([sum(rows[i:i + 2], []) for i in range(0, 10, 2)], OUT / "subject.jpg", 330)


main()
