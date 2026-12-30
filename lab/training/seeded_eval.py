"""Does a learned card finder help `extract`? QuadDet's outlines as the start of our refinement.

    lab/training/.venv/bin/python lab/training/seeded_eval.py examples normal      # 2 processes -> out/training/seeded.json
    lab/training/.venv/bin/python lab/training/seeded_eval.py --report

Per annotated card the corner error of: plain, official (what extract gives now, without and with --official), net (the
network alone), and our refinement started from it: seed (usual search range), close (edges near the outline only),
seed-official and close-official (with the known designs).
"""

import dataclasses
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "training" / "seeded.json"
WAYS = ("plain", "official", "net", "seed", "close", "seed-official", "close-official")


def memory_free() -> int:
    """MB that programs can still get."""
    return next(int(x.split()[1]) // 1024 for x in open("/proc/meminfo") if x.startswith("MemAvailable"))


def wait_for_memory(least: int = 900) -> None:
    while memory_free() < least:
        time.sleep(5)


_net = None


def net():
    global _net
    if _net is None:
        import cv2
        import torch

        torch.set_num_threads(2)
        cv2.setNumThreads(2)
        from quaddet_eval import CC, Detector

        cfg = json.loads((CC / "model" / "pipeline.json").read_text())["detector"]
        _net = Detector(CC / "model" / "models" / "detector.safetensors", cfg["model"], cfg["conf"]), cfg["contain"]
    return _net


def run(job: tuple[str, str, list]) -> dict:
    """All ways on one photo: card name -> way -> corner error, None if the card was not found."""
    import cv2
    from quaddet_eval import aligned_error, containment

    from card_straightener import pipeline, prints
    from card_straightener.candidates import score_quad
    from card_straightener.geometry import order_corners
    from card_straightener.imageio import load_image
    from card_straightener.picks import pair_cards
    from card_straightener.pipeline import DetectionError, Options, detect, finish

    wait_for_memory()
    detector, contain = net()
    name, rel, refs = job
    refs = [np.array(r) for r in refs]
    image = load_image(ROOT / rel)
    found = containment(detector(cv2.cvtColor(image.bgr, cv2.COLOR_BGR2RGB)), *image.size, contain)
    quads = [order_corners(np.array(q, float)) for _, q in found]
    results: dict[str, list[np.ndarray]] = {"net": quads}
    usual = pipeline.refine_quad
    for official in (False, True):
        tail = "-official" if official else ""
        opts = Options(dewarp="off", align="edges", classify=False, official=official)
        try:
            det = detect(image, opts)
        except DetectionError:
            continue
        results["official" if official else "plain"] = [finish(det, k.candidate, k.rank).quad for k in det.cards] or [finish(det, None).quad]
        if det.signals is None:
            continue
        first = len(det.candidates)
        det.candidates += [score_quad(image.to_work(q), det.signals, "learned") for q in quads]
        for way in ("seed", "close"):
            if way == "close":
                pipeline.refine_quad = lambda f, q, s, **k: usual(f, q, s, **(k | {"reach": prints.CLOSE}))
            try:
                results[way + tail] = [finish(dataclasses.replace(det, cards=[]), first + i).quad for i in range(len(quads))]
            finally:
                pipeline.refine_quad = usual
    key = lambda j: f"{name}/{Path(rel).name}#{j + 1}"  # noqa: E731  (image01 is in two sets)
    out = {key(j): {"set": name, "flat": "seed" not in results and bool(results.get("plain"))} for j in range(len(refs))}
    for way, qs in results.items():
        pairs = {j: i for i, j, _ in pair_cards(qs, refs)}
        for j, ref in enumerate(refs):
            out[key(j)][way] = round(float(aligned_error(qs[pairs[j]], ref)), 5) if j in pairs else None
    return out


def report() -> None:
    """A missed card counts as 100 % off, so that a way cannot look better by leaving out the hard ones. `x|y`: the way x where
    the network found the card, else y; that is what `extract` could do. Flat scans need no finder and keep their result."""
    data = json.loads(OUT.read_text())
    for v in data.values():
        for x, y in (("seed", "plain"), ("close", "plain"), ("seed-official", "official"), ("close-official", "official")):
            v[f"{x}|{y}"] = v.get(y) if v["flat"] or v.get(x) is None else v[x]
    for s in sorted({v["set"] for v in data.values()}):
        rows = {k: v for k, v in data.items() if v["set"] == s}
        print(f"\n{s}: {len(rows)} cards          found   mean  median   <0.5%   <1%   <2%   >5% or missed")
        for way in ("plain", "official", "net", "seed|plain", "close|plain", "seed-official|official", "close-official|official"):
            e = np.array([1.0 if v.get(way) is None else v[way] for v in rows.values()])
            print(f"  {way:23} {(e < 1).sum():5} {e.mean():8.2%} {np.median(e):7.2%} {(e < .005).sum():6} {(e < .01).sum():6} {(e < .02).sum():6} {(e > .05).sum():6}")
    print("\ncards where the ways differ by more than 1 point")
    show = lambda x: "missed" if x is None else f"{x:.1%}"  # noqa: E731
    print(f"{'':28}" + "".join(f"{w:>15}" for w in WAYS))
    for k, v in data.items():
        e = [1.0 if v.get(w) is None else v[w] for w in WAYS]
        if max(e) - min(e) > .01:
            print(f"{k:28}" + "".join(f"{show(v.get(w)):>15}" for w in WAYS))


def main() -> None:
    if "--report" not in sys.argv:
        from quaddet_eval import references

        jobs = [(s, rel, [r.tolist() for r in refs]) for s in sys.argv[1:] for rel, refs in references(s).items()]
        data = json.loads(OUT.read_text()) if OUT.exists() else {}
        jobs = [j for j in jobs if f"{j[0]}/{Path(j[1]).name}#1" not in data]  # delete the file to start again
        t = time.time()
        with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as pool:
            for i, r in enumerate(pool.map(run, jobs), 1):
                data |= r
                OUT.write_text(json.dumps(data, indent=1))
                print(f"{i}/{len(jobs)} {time.time() - t:.0f} s", flush=True)
    report()


if __name__ == "__main__":
    main()
