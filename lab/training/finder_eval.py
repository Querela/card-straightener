"""`finder.py` against the reference code, and the size of its input.

    lab/training/.venv/bin/python lab/training/finder_eval.py photo 1280      # or: work 1024 (the pipeline's small image)
"""

import sys
import time

import cv2
import numpy as np
from quaddet_eval import ROOT, SETS, aligned_error, references

from card_straightener import finder, models
from card_straightener.imageio import load_image
from card_straightener.picks import pair_cards

source, side = sys.argv[1], int(sys.argv[2])
cv2.setNumThreads(2)
errors, missed, extra, times = [], 0, 0, []
for name in SETS:
    for i, (rel, refs) in enumerate(references(name).items()):
        if name == "miror" and i % 3:
            continue
        image = load_image(ROOT / rel)
        bgr = image.bgr if source == "photo" else image.work
        f = image.bgr.shape[1] / bgr.shape[1]
        t = time.perf_counter()
        cells = models.run("finder", 0, finder.finder_input(bgr, side))
        found = finder.found_from_output(cells, (bgr.shape[1], bgr.shape[0]), side)
        times.append(time.perf_counter() - t)
        pairs = pair_cards([k.quad * f for k in found], refs)
        errors += [aligned_error(found[a].quad * f, refs[b]) for a, b, _ in pairs]
        missed += len(refs) - len(pairs)
        extra += len(found) - len(pairs)
e = np.array(errors)
print(f"{source} {side}: found {len(e)}, missed {missed}, extra {extra}, mean {e.mean():.2%}, median {np.median(e):.2%}, >5% {(e > .05).sum()}, {np.mean(times):.2f} s")
