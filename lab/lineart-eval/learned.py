"""Contact sheets of the learned line models, raw strength (dark = line), and their time.

One model per process, as they need up to 2 GB together:
  for m in teed anime contour manga; do uv run lab/lineart-eval/learned.py run $m; done
  uv run lab/lineart-eval/learned.py sheet        ->  out/lineart-eval/learned-*.jpg
Results are kept in out/lineart-eval/cache/ for the other scripts.
"""

from __future__ import annotations

import resource
import sys
import time

import cv2
import numpy as np
from common import CARDS, OUT, art, enlarge, informative, manga, sheet, teed

SIDE = 1024  # the models' usual size; larger pictures give finer, busier lines
MODELS = {"teed": teed, "anime": lambda x: informative(x, "anime"), "contour": lambda x: informative(x, "contour"), "manga": manga}
CACHE = OUT / "cache"


def main() -> None:
    if sys.argv[1] == "run":
        name = sys.argv[2]
        CACHE.mkdir(parents=True, exist_ok=True)
        times = []
        for card in CARDS:
            img = enlarge(art(card), SIDE)
            t = time.time()
            s = MODELS[name](img)
            times.append(time.time() - t)
            cv2.imwrite(str(CACHE / f"{card}-{name}.png"), np.clip(s * 255, 0, 255).astype(np.uint8))
        print(f"{name}: median {np.median(times):.1f} s, max {max(times):.1f} s, "
              f"peak {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.1f} GB", flush=True)
        return
    rows = []
    for card in CARDS:
        rows.append([(card, enlarge(art(card), SIDE))]
                    + [(m, 255 - cv2.imread(str(CACHE / f"{card}-{m}.png"), 0)) for m in MODELS])
    for tag, wide, h in (("wide", True, 330), ("tall", False, 560)):
        part = [r for r in rows if (r[0][1].shape[1] > r[0][1].shape[0]) == wide]
        for i in range(0, len(part), 3):
            sheet(part[i:i + 3], OUT / f"learned-{tag}-{i // 3 + 1}.jpg", h)


main()
