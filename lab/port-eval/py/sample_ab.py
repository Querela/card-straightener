#!/usr/bin/env python3
"""Plan 14: the full pipeline with one `sample` variant against another, interleaved in one process.

Sequential runs on this machine vary by 10–15% from run to run, more than a change to `sample` is
worth end to end; alternating the variants photo by photo (A B, then B A) in one process cancels
most of that drift. The variants come from sample_bench.py and are patched into every module that
uses `sample` (candidates, refine, corners, pipeline).

    uv run python lab/port-eval/py/sample_ab.py [--a int64] [--b package] [--rounds 3] [image07 ...]
    PYODIDE_BUNDLE=pyodide-cv51 node lab/port-eval/bench/pyodide-sample-ab.mjs [same options]

Prints per photo the median seconds of each variant, then the sums and the median paired ratio B/A.
"""

from __future__ import annotations

import argparse
import os
import platform
import statistics
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent))
import portlab  # noqa: E402
import sample_bench  # noqa: E402
from card_straightener import candidates, corners, pipeline, refine  # noqa: E402

OUT = Path(os.environ.get("PORT_EVAL_OUT") or Path(__file__).resolve().parents[3] / "out" / "port-eval")
USERS = (candidates, refine, corners, pipeline)


def use(fn) -> None:
    for m in USERS:
        m.sample = fn


def ab(images: dict, a: str = "int64", b: str = "package", rounds: int = 3) -> None:
    fa, fb = sample_bench.VARIANTS[a], sample_bench.VARIANTS[b]
    original = candidates.sample
    times: dict[str, dict[str, list[float]]] = {a: {}, b: {}}
    try:
        for rnd in range(rounds):
            for stem, rgb in images.items():
                order = ((a, fa), (b, fb)) if rnd % 2 == 0 else ((b, fb), (a, fa))
                for name, fn in order:
                    use(fn)
                    t = time.perf_counter()
                    portlab.run_full(rgb, stem)
                    times[name].setdefault(stem, []).append(time.perf_counter() - t)
    finally:
        use(original)
    print(f"{platform.python_implementation()} {sys.version.split()[0]} {sys.platform}: full pipeline, "
          f"median of {rounds} interleaved rounds, A = {a}, B = {b}")
    print(f"| image | {a} s | {b} s | B/A |\n| --- | ---: | ---: | ---: |")
    ratios = []
    for stem in images:
        ma, mb = statistics.median(times[a][stem]), statistics.median(times[b][stem])
        ratios.append(mb / ma)
        print(f"| {stem} | {ma:.3f} | {mb:.3f} | {mb / ma:.3f} |")
    sa = sum(statistics.median(v) for v in times[a].values())
    sb = sum(statistics.median(v) for v in times[b].values())
    print(f"sum {sa:.2f} s vs. {sb:.2f} s ({sb / sa - 1:+.1%}); median paired ratio {statistics.median(ratios):.3f}")


def parse(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="int64", choices=sample_bench.VARIANTS)
    ap.add_argument("--b", default="package", choices=sample_bench.VARIANTS)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("stems", nargs="*")
    args = ap.parse_args(argv)
    args.stems = args.stems or sorted(p.name for p in (OUT / "python").iterdir() if (p / "source.png").exists())
    return args


def main(argv=None) -> None:
    args = parse(argv)
    images = {s: cv2.cvtColor(cv2.imread(str(OUT / "python" / s / "source.png"), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
              for s in args.stems}
    ab(images, args.a, args.b, args.rounds)


if __name__ == "__main__":
    main()
