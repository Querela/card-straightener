"""When does the learned outline replace today's? Collects all outlines once, then compares rules without the pipeline.

    lab/training/.venv/bin/python lab/training/finder_rules.py collect      # 2 processes, about 25 min; goes on after a stop -> out/training/outlines.json
    lab/training/.venv/bin/python lab/training/finder_rules.py              # the rules; limits are set on "tune" only

Halves: those of plan 43 (examples_official/halves.txt, examples_miror/annotate.txt); the examples count as tune.
"""

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "training" / "outlines.json"


def collect(job: tuple[str, str, list]) -> tuple[str, dict]:
    import cv2
    from seeded_eval import wait_for_memory

    from card_straightener import finder, pipeline, prints
    from card_straightener.candidates import score_quad
    from card_straightener.imageio import load_image
    from card_straightener.pipeline import DetectionError, Options, detect, finish

    cv2.setNumThreads(2)
    wait_for_memory()
    name, rel, refs = job
    image, usual = load_image(ROOT / rel), pipeline.refine_quad
    found = finder.find(image.work)
    row = {"set": name, "refs": refs, "size": image.size, "scores": [f.score for f in found],
           "found": [image.to_original(f.quad).tolist() for f in found]}
    for official in (False, True):
        opts = Options(dewarp="off", align="edges", classify=False, official=official)
        out = row["official" if official else "plain"] = {}
        try:
            det = detect(image, opts)
        except DetectionError:
            out |= {"first": [], "final": [], "close": [], "flat": False}
            continue
        out["flat"] = det.signals is None or not det.cards
        out["first"] = [image.to_original(k.quad).tolist() for k in det.cards]
        out["final"] = [finish(det, k.candidate, k.rank).quad.tolist() for k in det.cards] or [finish(det, None).quad.tolist()]
        if out["flat"]:
            continue
        at = len(det.candidates)
        det.candidates += [score_quad(f.quad, det.signals, "learned") for f in found]
        det.cards = []  # only the close search: the wide one ("seed" in seeded_eval.py) had lost before
        pipeline.refine_quad = lambda f, q, s, **k: usual(f, q, s, **(k | {"reach": prints.CLOSE}))
        try:
            out["close"] = [finish(det, at + i).quad.tolist() for i in range(len(found))]
        finally:
            pipeline.refine_quad = usual
    return f"{name}/{Path(rel).name}", row


def halves() -> dict[str, str]:
    out = {}
    for s, f in (("normal", "examples_official/halves.txt"), ("miror", "examples_miror/annotate.txt")):
        for line in (ROOT / f).read_text().splitlines():
            if line and not line.startswith("#"):
                out[f"{s}/{line.split()[0]}"] = line.split()[1]
    return out


def apart(a: np.ndarray, b: np.ndarray) -> float:
    """Largest corner distance as a share of the diagonal of `b`, in the best of the four turns."""
    return min(float(np.linalg.norm(np.roll(a, k, 0) - b, axis=1).max()) for k in range(4)) / float(np.linalg.norm(b[2] - b[0]))


def by_rule(row: dict, mode: str, near: float, way: str, stage: str = "first") -> list[np.ndarray]:
    """The cards: per found card today's outline if one is within `near` of it, else the found one, refined; and today's
    cards where the network saw none."""
    from card_straightener.picks import iou

    r = row[mode]
    today = [np.array(q) for q in r["final"]]
    if r["flat"] or not row["found"]:
        return today
    start = [np.array(q) for q in r[stage]]
    out, used = [], set()
    for i, q in enumerate(row["found"]):
        q = np.array(q)
        d = [apart(s, q) for s in start]
        k = int(np.argmin(d)) if d else -1
        if d and d[k] <= near and k not in used:
            out.append(today[k])
            used.add(k)
        else:
            out.append(np.array(r[way][i]))
    # Today's cards at places where the network saw none.
    return out + [t for k, t in enumerate(today) if k not in used and all(iou(t, np.array(q)) < 0.1 for q in row["found"])]


def score(rows: dict, pick) -> tuple[np.ndarray, int]:
    from card_straightener.picks import pair_cards

    errors, extra = [], 0
    for row in rows.values():
        quads, refs = pick(row), [np.array(r) for r in row["refs"]]
        pairs = {b: a for a, b, _ in pair_cards(quads, refs)}
        errors += [apart(quads[pairs[j]], refs[j]) if j in pairs else 1.0 for j in range(len(refs))]
        extra += len(quads) - len(pairs)
    return np.array(errors), extra


def main() -> None:
    if "collect" in sys.argv:
        from quaddet_eval import references

        data, t = json.loads(OUT.read_text()) if OUT.exists() else {}, time.time()  # goes on where it was stopped
        jobs = [(s, rel, [q.tolist() for q in refs]) for s in ("examples", "normal", "miror") for rel, refs in references(s).items()
                if f"{s}/{Path(rel).name}" not in data]
        with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as pool:
            for i, done in enumerate(as_completed([pool.submit(collect, j) for j in jobs]), 1):
                key, row = done.result()
                data[key] = row
                OUT.with_suffix(".new").write_text(json.dumps(data))
                OUT.with_suffix(".new").replace(OUT)
                if i % 10 == 0:
                    print(f"{i}/{len(jobs)} {time.time() - t:.0f} s", flush=True)
    data, half = json.loads(OUT.read_text()), halves()
    final = "test" in sys.argv
    for s in ("examples", "normal", "miror"):
        rows = {k: v for k, v in data.items() if v["set"] == s and (half.get(k, "tune") == "test") == final}
        if not rows:
            continue
        for mode in ("plain", "official"):
            print(f"\n{s} {mode}, {'test' if final else 'tune'}: {sum(len(r['refs']) for r in rows.values())} cards      mean  median   <0.5%  <1%  <2%  >5%/missed  not annotated")
            ways = [("today", lambda r, m=mode: [np.array(q) for q in r[m]["final"]])]
            ways += [(f"{way} within {near:.1%}", lambda r, m=mode, n=near, w=way: by_rule(r, m, n, w))
                     for way in ("close",) for near in (0, .015, .02, .025, .03, .04, .06)]
            for label, pick in ways:
                e, extra = score(rows, pick)
                print(f"  {label:20} {e.mean():20.2%} {np.median(e):7.2%} {(e < .005).sum():6} {(e < .01).sum():5} {(e < .02).sum():4} {(e > .05).sum():8} {extra:8}")


if __name__ == "__main__":
    main()
