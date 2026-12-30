"""Limits of the picture hash (Miror cards): an outline that is off, and cards whose art is not in the collection.

    lab/training/.venv/bin/python lab/training/hash_limits.py      # about 1 min
"""

from collections import Counter

import cv2
import numpy as np
from gallery import art, vectors
from identity_eval import ART_BOX, art_vectors, queries
from PIL import Image


def main() -> None:
    qs = queries()
    truth = np.array([art(q["uid"]) for q in qs])
    tune = np.array([q["half"] == "tune" for q in qs])
    small = [cv2.resize(cv2.imread(str(q["image"])), (300, 419), interpolation=cv2.INTER_AREA) for q in qs]
    (uids, full), (_, window) = vectors("phash16", "full"), vectors("phash16", "art")
    arts = np.array([art(u) for u in uids])
    known = np.isin(truth, arts)
    w, h = 300, 419
    box = (round(ART_BOX[0] * w), round(ART_BOX[1] * h), round(ART_BOX[2] * w), round(ART_BOX[3] * h))
    corners, diag, rng = np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.hypot(w, h), np.random.default_rng(44)
    for off in (0, .005, .01, .02, .03, .05):
        ims = []
        for im in small:
            # every corner off by `off` of the diagonal, in any direction
            a = rng.uniform(0, 2 * np.pi, 4)
            m = cv2.getPerspectiveTransform(corners + np.float32(off * diag * np.stack([np.cos(a), np.sin(a)], 1)), corners)
            ims.append(Image.fromarray(cv2.cvtColor(cv2.warpPerspective(im, m, (w, h), borderMode=cv2.BORDER_REPLICATE), cv2.COLOR_BGR2RGB)))
        s = (art_vectors(ims, "phash16") @ full.T + art_vectors([im.crop(box) for im in ims], "phash16") @ window.T) / 2
        best = s.argmax(1)
        right, score = arts[best] == truth, s.max(1)
        print(f"corners off {off:4.1%}: first right {right[known].mean():.1%} | score of right ones, lowest 5 %: {np.quantile(score[right], .05):.2f}, "
              f"of wrong or unknown ones, highest 5 %: {np.quantile(score[~right], .95):.2f}")
        if off == 0:
            for limit in np.arange(.2, .6, .05):
                yes = (score >= limit) & tune
                print(f"   limit {limit:.2f} (tune half): answers {yes.sum() / tune.sum():.0%}, of these right {right[yes].mean():.1%}")
    print("cards whose art has no picture, by set:", Counter(q["uid"].rsplit("/", 1)[0] for q, k in zip(qs, known) if not k).most_common(12))


if __name__ == "__main__":
    main()
