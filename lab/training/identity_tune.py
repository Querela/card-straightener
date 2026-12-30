"""The recognition of card info (`identity.py`, without torch) on the Miror cards: how often it is right, with which weights, and what the limits do.

    lab/training/.venv/bin/python lab/training/identity_tune.py [tune|test] [--grid]      # under 1 min; the networks' outputs are kept

Exact printing: western cards only, as the list names the western counterpart of Asian ones. Those count as right with the
same art and, separately, with a printing in the language of the photo.
"""

import sys
import time
from collections import Counter

import cv2
import numpy as np
import onnxruntime as ort
from export_identity import MODELS
from gallery import OUT, art, listed
from identity_eval import WEST, queries
from quaddet_eval import CC

from card_straightener import identity
from card_straightener.identity import Known, decide


def outputs(qs: list[dict], part: str) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    file = OUT / f"identity-outputs-{part}.npz"
    if not file.exists() or "--again" in sys.argv:
        files = (MODELS / "art-8bit.onnx", MODELS / "number.onnx", CC / "model" / "models" / "language-classifier.onnx")
        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        nets = [ort.InferenceSession(str(f), so) for f in files]
        found: list[list[np.ndarray]] = [[], [], []]
        for q in qs:
            card = cv2.imread(str(q["image"]))
            for net, make, out in zip(nets, (identity.art_input, identity.number_input, identity.language_input), found):
                out.append(net.run(None, {net.get_inputs()[0].name: make(card)})[0])
        np.savez(file, *found)
    with np.load(file) as z:
        return list(zip(*(z[k] for k in z.files)))


def remember_fits() -> None:
    """How well the strips show a text does not depend on the weights, so it is calculated once per photo and text."""
    kept: dict[int, dict[str, float]] = {}
    calculate = identity.fit

    def fit(letters: np.ndarray, texts: list[str]) -> np.ndarray:
        of = kept.setdefault(hash(letters.tobytes()), {})
        new = [t for t in texts if t not in of]
        of.update(zip(new, calculate(letters, new).tolist()))
        return np.array([of[t] for t in texts])

    identity.fit = fit


def measure(known: Known, uids: list[str], qs: list[dict], outs: list, show: bool = False) -> Counter:
    n: Counter = Counter()
    for q, o in zip(qs, outs):
        found = decide(known, *o)
        best, west = uids[found.best.card.row], q["lang"] in WEST
        kind = "western" if west else "Asian"
        right = {"art": art(best) == art(q["uid"]), "language": found.language == q["lang"] or q["lang"] == "zh" and (found.language or "").startswith("zh")}
        right["printing"] = best == q["uid"] if west else right["art"] and found.language in known.languages(found.best.card.row)
        n[kind] += 1
        for k, ok in right.items():
            n[f"{kind} {k}"] += ok
            n[f"{kind} {k} sure"] += found.sure[k]
            n[f"{kind} {k} sure but wrong"] += found.sure[k] and not ok
        n[f"{kind} hint custom"] += bool(found.reasons)
        if show and (not right["art"] or west and not right["printing"] or found.reasons):
            print(f"  {q['file']:24} {q['lang']:3} {q['uid']:20} -> {best:24} {found.best.likeness or 0:.2f} number {found.number} {found.language} {[k for k, v in found.sure.items() if v]} {found.reasons}")
    return n


def text(n: Counter) -> str:
    out = []
    for kind in ("western", "Asian"):
        out.append(f"{kind} {n[kind]}: " + ", ".join(f"{k} {n[f'{kind} {k}']} (sure {n[f'{kind} {k} sure']}, wrong of these {n[f'{kind} {k} sure but wrong']})" for k in ("art", "printing", "language"))
                   + f", hint custom {n[f'{kind} hint custom']}")
    return "\n".join(out)


def main() -> None:
    part = "test" if "test" in sys.argv else "tune"
    qs = [q for q in queries() if q["half"] == part]
    outs = outputs(qs, part)
    known, uids = Known((MODELS / "known-cards.npz").read_bytes()), listed()
    t = time.perf_counter()
    decide(known, *outs[0])
    print(f"{1000 * (time.perf_counter() - t):.0f} ms to decide")
    remember_fits()
    print(text(measure(known, uids, qs, outs, show=True)), flush=True)
    # Without the art of the card in the list: how many get no hint?
    n: Counter = Counter()
    for q, o in zip(qs, outs):
        rows = np.flatnonzero(np.isin(known.rows, [i for i, u in enumerate(uids) if art(u) == art(q["uid"])]))
        kept, known.vectors[rows] = known.vectors[rows].copy(), 0
        found = decide(known, *o)
        known.vectors[rows] = kept
        n["taken for official"] += found.suggestion == "official"
        n["hint custom"] += found.suggestion == "custom"
        n["printing sure"] += found.sure["printing"]
    print("art taken out of the list:", dict(n), "of", len(qs))
    if "--grid" in sys.argv:
        for name, values in (("NUMBER_WEIGHT", (.005, .01, .02, .03)), ("LANGUAGE_WEIGHT", (0, .01, .02, .03, .05)), ("NO_PICTURE", (.4, .5, .55, .6, .7)), ("ARTS", (3, 5, 10))):
            before = getattr(identity, name)
            for v in values:
                setattr(identity, name, v)
                m = measure(known, uids, qs, outs)
                print(f"{name} {v}: western printing {m['western printing']}, art {m['western art']}; Asian printing in the language {m['Asian printing']}, art {m['Asian art']}")
            setattr(identity, name, before)


if __name__ == "__main__":
    main()
