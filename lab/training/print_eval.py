"""Which printing is it? Picture (art) plus the number, read by asking "which of these few numbers is it" (western Miror cards).

    PYTHONPATH=out/cardcorpus/code/scanner lab/training/.venv/bin/python lab/training/print_eval.py [tune|test] [every Nth]   # about 1 min

The reader's 180 strips per card (6 places, 15 offsets, 2 scales; 2.7 s) are not needed: on 71 cards of the tune half, 6 strips
(3 places, no offsets) chose the same share of right cards (88.7 %), as only a few numbers are compared.
"""

import json
import re
import sys
import time
from collections import Counter, defaultdict
from functools import cache

import numpy as np
from gallery import art, cards
from identity_eval import WEST, queries
from PIL import Image


def printed(uid: str) -> list[str]:
    """How the number may be printed on the card."""
    c = cards()[uid]
    n, total = re.sub(r"\s", "", c["number"]).upper(), c["total"]
    if n.isdigit():
        i = int(n)
        return [f"{i}/{total}", f"{i:03}/{total:03}", f"{i:03}"] if total else [f"{i:03}", str(i)]
    out = [n]
    if m := re.fullmatch(r"(TG|GG|RC|SV|H)(\d+)", n):
        out += [f"{n}/{m[1]}{total}", *(f"{n}/{m[1]}{t}" for t in ({"TG": (30,), "GG": (70,), "RC": (25, 32), "SV": (94, 122), "H": (32,)}[m[1]]))]
    return out


def reader():
    from quaddet_eval import CC

    from cardcorpus_scanner.number_reader import Reader

    models = CC / "model" / "models"
    return Reader(models / "number-reader.safetensors", json.loads((models / "number-reader.json").read_text()), [])


def strip_scores(logits, texts: list[str], charset: str) -> np.ndarray:
    """Log-likelihood of every text on every strip (texts x strips), per letter it costs."""
    import torch

    lp = logits.log_softmax(-1).permute(1, 0, 2)
    t, v = lp.shape[:2]
    out = []
    for text in texts:
        target = torch.tensor([charset.index(c) + 1 for c in text])
        out.append((-torch.nn.functional.ctc_loss(lp, target.repeat(v, 1), torch.full((v,), t), torch.full((v,), len(target)), reduction="none")).numpy())
    return np.array(out)


def picture_scores(qs: list[dict], how: str) -> tuple[np.ndarray, np.ndarray]:
    """The art of each known picture, and the likeness of the photos to them (photos x pictures): by the "hash", or the mean of hash and
    own network ("both")."""
    from together import known, network, scores

    s = scores([q["image"] for q in qs], network())
    return np.array([art(u) for u in known()]), s["hash"] if how == "hash" else s["both"] / 2


@cache
def printings() -> dict[str, list[str]]:
    """Art -> all western cards with it."""
    out = defaultdict(list)
    for uid in cards():
        if uid.startswith("data/"):
            out[art(uid)].append(uid)
    return out


@cache
def by_number() -> dict[str, list[str]]:
    """Printed number with total -> the cards; only where it is on at most 30 of them."""
    out = defaultdict(list)
    for uid in cards():
        if uid.startswith("data/"):
            for t in printed(uid):
                if "/" in t:
                    out[t].append(uid)
    return {t: u for t, u in out.items() if len(u) <= 30}


def decide(best: dict[str, float], read: Counter, scores: dict[str, float]) -> dict[str, float]:
    """The printings with their marks. `best`: likeness of the arts, `read`: what the strips say freely, `scores`: how well the
    strips show each number.

    Candidates are the printings of the most similar arts, and the cards with a number that was read freely, which have no picture or
    one that does not look like the photo. The latter need a reading that at least two strips share, as they start without likeness."""
    out = {u: s + WEIGHT * max((scores.get(t, LEAST) for t in printed(u)), default=LEAST) for a, s in best.items() for u in printings()[a]}
    for text, votes in read.items():
        if votes >= 2:
            for u in by_number().get(text, []):
                known = art(u) in PICTURED
                out.setdefault(u, (0.0 if known else NO_PICTURE) + WEIGHT * max(scores.get(text, LEAST), LEAST))
    return out


HOW = "both"
WEIGHT = 0.01  # of the log-likelihood of the number, against the likeness of the picture (0 to 1)
LEAST = -25.0  # as if a number were not there at all
NO_PICTURE = 0.27  # likeness that a card without a picture starts with: what a photo reaches with a wrong art
ARTS = 5  # most similar arts whose printings are asked about
PICTURED: set[str] = set()


def run(part: str, step: int) -> None:
    """Six strips: the three most common places, two scales. What was read is kept, and the marks also tried with other settings."""
    global WEIGHT, NO_PICTURE
    import torch

    torch.set_num_threads(3)
    qs = [q for q in queries() if q["lang"] in WEST and q["half"] == part][::step]
    arts, likeness = picture_scores(qs, HOW)
    PICTURED.update(arts.tolist())
    r, spent = reader(), 0.0
    r.slots, r.GRID = r.slots[:3], {"box": ((0,), (0,), (0.92, 1.12))}
    count, wrong, by = Counter(), [], defaultdict(list)
    kept = []
    for i, q in enumerate(qs):
        best: dict[str, float] = {}
        for j in np.argsort(-likeness[i])[:60]:
            best.setdefault(str(arts[j]), float(likeness[i, j]))
        best = dict(list(best.items())[:ARTS])
        t = time.time()
        logits = r.strip_logits(Image.open(q["image"]).convert("RGB"))
        read = Counter(r._decode(row)[0] for row in logits)
        texts = sorted({t for a in best for u in printings()[a] for t in printed(u)} | {t for t in read if t in by_number()})
        texts = [t for t in texts if t and all(c in r.charset for c in t)]
        scores = dict(zip(texts, strip_scores(logits, texts, r.charset).max(1).tolist())) if texts else {}
        kept.append((best, read, scores))
        marks = decide(best, read, scores)
        spent += time.time() - t
        first, picture = max(marks, key=marks.get), next(iter(best))
        count["art right, picture only"] += picture == art(q["uid"])
        count["art right"] += art(first) == art(q["uid"])
        count["exact card right"] += first == q["uid"]
        by[q["lang"]].append(first == q["uid"])
        if first != q["uid"]:
            wrong.append(f"  {q['file']:24} {q['uid']:22} -> {first:22} likeness {best[picture]:.2f}, read {read.most_common(2)}")
    n = len(qs)
    print(f"{part}, {n} western cards: " + ", ".join(f"{k} {v / n:.1%}" for k, v in count.items()) + f"; {1000 * spent / n:.0f} ms for the number")
    print("  by language: " + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in by.items()))
    print("\n".join(wrong))
    if part == "tune":
        for WEIGHT in (.003, .005, .01, .02, .03, .05):
            row = []
            for NO_PICTURE in (.2, .27, .35, .45, .55):  # noqa: B007 - decide() reads it
                row.append(sum(max(m, key=m.get) == q["uid"] for q, k in zip(qs, kept) for m in [decide(*k)]))
            print(f"  weight {WEIGHT}: right with likeness .2 .27 .35 .45 .55 for cards without a picture: {row} of {n}")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "tune", int(sys.argv[2]) if len(sys.argv) > 2 else 1)
