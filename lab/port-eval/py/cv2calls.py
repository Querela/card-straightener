#!/usr/bin/env python3
"""Plan 13, phase 5b: which cv2 calls the pipeline makes per photo, how often, on how much data.

Decides whether a `cv2` stand-in over opencv.js (one copy per array per call through Pyodide's JS
bridge) is affordable, and which small, frequent calls would be better done without OpenCV.

    uv run python lab/port-eval/py/cv2calls.py [--stage slice|full] [image07 ...]

In Pyodide: node lab/port-eval/bench/pyodide-cv2calls.mjs [--stage ...] (same output, suffix -pyodide).

Inputs: out/port-eval/python/<stem>/{work,source}.png (baseline.py). Prints a table per function
(calls per photo, arrays in/out in KB per photo, CPython time per photo) and writes
out/port-eval/cv2calls-<stage>.json.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import portlab  # noqa: E402

import card_straightener  # noqa: E402

PKG = Path(card_straightener.__file__).parent
OUT = Path(os.environ.get("PORT_EVAL_OUT") or Path(__file__).resolve().parents[3] / "out" / "port-eval")
stats: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)


def nbytes(value) -> int:
    if isinstance(value, np.ndarray):
        return value.nbytes
    if isinstance(value, (list, tuple)):
        return sum(nbytes(v) for v in value)
    return 0


def wrap(name: str, fn):
    def counted(*args, **kwargs):
        t = time.perf_counter()
        result = fn(*args, **kwargs)
        s = stats[name]
        s["calls"] += 1
        s["seconds"] += time.perf_counter() - t
        s["bytes_in"] += nbytes(args) + nbytes(tuple(kwargs.values()))
        s["bytes_out"] += nbytes(result)
        s["small_calls"] += nbytes(args) < 4096  # point lists, contours, tiny masks
        return result
    return counted


def install() -> None:
    """Wrap every cv2 function called in src/card_straightener (classes such as Subdiv2D included)."""
    names = set()
    for f in PKG.glob("*.py"):
        names |= set(re.findall(r"cv2\.([A-Za-z_][A-Za-z0-9_]*)\(", f.read_text()))
    for name in sorted(names):
        fn = getattr(cv2, name, None)
        if callable(fn) and not isinstance(fn, type):
            setattr(cv2, name, wrap(name, fn))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=("slice", "full"), default="full")
    ap.add_argument("stems", nargs="*")
    args = ap.parse_args()
    stems = args.stems or sorted(p.name for p in (OUT / "python").iterdir() if (p / "work.png").exists())
    install()
    t_start = time.perf_counter()
    for stem in stems:
        if args.stage == "slice":
            portlab.run_slice(cv2.imread(str(OUT / "python" / stem / "work.png")))
        else:
            rgb = cv2.cvtColor(cv2.imread(str(OUT / "python" / stem / "source.png"), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
            portlab.run_full(rgb, stem)
    n = len(stems)
    rows = sorted(stats.items(), key=lambda kv: -kv[1]["calls"])
    runtime = "Pyodide" if sys.platform == "emscripten" else "CPython"
    print(f"cv2 calls per photo ({args.stage}, {n} photos, {runtime} {sys.version.split()[0]}, OpenCV {cv2.__version__})")
    print(f"{'function':28} {'calls':>8} {'small':>8} {'KB in':>9} {'KB out':>9} {'ms':>8}")
    for name, s in rows:
        print(f"{name:28} {s['calls'] / n:8.1f} {s['small_calls'] / n:8.1f} {s['bytes_in'] / n / 1e3:9.0f} "
              f"{s['bytes_out'] / n / 1e3:9.0f} {s['seconds'] / n * 1e3:8.1f}")
    tot = collections.Counter()
    for _, s in rows:
        tot.update(s)
    print(f"{'total':28} {tot['calls'] / n:8.1f} {tot['small_calls'] / n:8.1f} {tot['bytes_in'] / n / 1e3:9.0f} "
          f"{tot['bytes_out'] / n / 1e3:9.0f} {tot['seconds'] / n * 1e3:8.1f}")
    total_s = time.perf_counter() - t_start
    print(f"wall time per photo {total_s / n:.2f} s; cv2 share {tot['seconds'] / total_s:.0%}")
    suffix = "-pyodide" if runtime == "Pyodide" else ""
    (OUT / f"cv2calls-{args.stage}{suffix}.json").write_text(json.dumps(
        {"photos": n, "runtime": runtime, "opencv": cv2.__version__, "wall_s_per_photo": total_s / n, "per_function": {k: dict(v) for k, v in rows}}, indent=1) + "\n")


if __name__ == "__main__":
    main()
