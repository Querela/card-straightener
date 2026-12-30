"""Does a second outline help to recognise the art? Picture hash on the same photos, straightened in two ways:

- QuadDet, then our refinement (out/training/miror, miror_cards.py)
- `extract --official` (examples_miror/straight, scripts/official.py --keep; only as good as its version, see lab/miror/README.md)

    lab/training/.venv/bin/python lab/training/two_outlines.py [tune|test] [folder with the straightened cards]      # 40 s
"""

import sys
from pathlib import Path

import numpy as np
from gallery import ROOT, all_hashes, art
from identity_eval import ART_BOX, WEST, art_vectors, queries
from PIL import Image


def main(part: str = "tune", folder: str = str(ROOT / "examples_miror" / "straight")) -> None:
    (uids, full), (_, window) = all_hashes("full"), all_hashes("art")
    arts = np.array([art(u) for u in uids])
    qs = [q for q in queries() if q["half"] == part and art(q["uid"]) in set(arts)]
    truth, west = np.array([art(q["uid"]) for q in qs]), np.array([q["lang"] in WEST for q in qs])
    right, score = [], []
    for name, path in (("QuadDet + refinement", lambda q: q["image"]), ("extract --official", lambda q: Path(folder) / f"{Path(q['file']).stem}-official.png")):
        views = []
        for q in qs:
            card = Image.open(path(q)).convert("RGB")
            w, h = card.size
            views += [card.resize((300, 420)), card.crop(tuple(round(k * n) for k, n in zip(ART_BOX, (w, h, w, h))))]
        v = art_vectors(views, "phash16")
        s = (v[::2] @ full.T + v[1::2] @ window.T) / 2
        right.append(arts[s.argmax(1)] == truth)
        score.append(s.max(1))
        print(f"{name:22} {right[-1].mean():6.1%} (western {right[-1][west].mean():.1%}, Asian {right[-1][~west].mean():.1%}), {len(qs)} photos")
    best = np.where(score[0] >= score[1], *right)
    print(f"{'higher score of both':22} {best.mean():6.1%}, one of both right {(right[0] | right[1]).mean():.1%}; wrong: {[q['card'] for q, b in zip(qs, best) if not b]}")


if __name__ == "__main__":
    main(*sys.argv[1:])
