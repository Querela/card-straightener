#!/usr/bin/env python3
"""Plan 13, phase 5c: where the full pipeline spends its time, by function (cProfile, own time).

Runs in CPython and in Pyodide (bench/pyodide-profile.mjs), so the two can be compared: which NumPy
operations (and our functions) fall furthest behind in wasm.

    uv run python lab/port-eval/py/profile_full.py [--top 40] [image07 ...]

Writes out/port-eval/profile-full-<runtime>.json: own and cumulative seconds per function and
photo, and prints the top functions by own time.
"""

from __future__ import annotations

import argparse
import cProfile
import json
import os
import pstats
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent))
import portlab  # noqa: E402

OUT = Path(os.environ.get("PORT_EVAL_OUT") or Path(__file__).resolve().parents[3] / "out" / "port-eval")


def label(func: tuple[str, int, str]) -> str:
    """'numpy: <method 'astype'...>', 'card_straightener/signals.py:compute_signals', ..."""
    path, line, name = func
    if path == "~":
        return name  # built-ins and C methods, e.g. <method 'astype' of 'numpy.ndarray' objects>
    p = Path(path)
    for root in ("card_straightener", "numpy", "cv2"):
        if root in p.parts:
            return f"{'/'.join(p.parts[p.parts.index(root):])}:{name}"
    return f"{p.name}:{name}"


def profile(images: dict, top: int = 40) -> None:
    """images: stem -> RGB uint8 array (the runner decodes them: Pyodide's cv2 may lack imgcodecs)."""
    stems = list(images)
    prof = cProfile.Profile()
    for stem in stems:
        prof.enable()
        portlab.run_full(images[stem], stem)
        prof.disable()
    st = pstats.Stats(prof)
    n = len(stems)
    rows = []
    for func, (_cc, nc, tt, ct, _callers) in st.stats.items():  # type: ignore[attr-defined]
        rows.append({"function": label(func), "calls": nc / n, "own_s": tt / n, "cum_s": ct / n})
    rows.sort(key=lambda r: -r["own_s"])
    total = sum(r["own_s"] for r in rows)
    runtime = "pyodide" if sys.platform == "emscripten" else "cpython"
    print(f"profile per photo ({runtime}, {n} photos): {total:.2f} s own time in total")
    for r in rows[:top]:
        print(f"{r['own_s']:8.3f} s {100 * r['own_s'] / total:5.1f}% {r['calls']:9.1f}  {r['function'][:110]}")
    (OUT / f"profile-full-{runtime}.json").write_text(json.dumps({"photos": n, "total_s": total, "rows": rows}) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("stems", nargs="*")
    args = ap.parse_args()
    stems = args.stems or sorted(p.name for p in (OUT / "python").iterdir() if (p / "source.png").exists())
    images = {s: cv2.cvtColor(cv2.imread(str(OUT / "python" / s / "source.png"), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
              for s in stems}
    profile(images, args.top)


if __name__ == "__main__":
    main()
