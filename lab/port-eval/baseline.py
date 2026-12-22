#!/usr/bin/env python3
"""CPython baseline for plan 13: the inputs and reference outputs every port is compared with.

For each photo of data/regression.jsonl (or the given images), writes to out/port-eval/python/<stem>/:
  source.png  the decoded photo (EXIF applied), lossless: every runtime starts from these pixels
  work.png    the working image (long side 1024, INTER_AREA): the slice's input
  slice.json  signals + candidates (portlab.run_slice)
  full.json   the whole pipeline without OCR and depth (portlab.run_full)
and one row per image and stage to out/port-eval/results/cpython.jsonl.

  uv run python lab/port-eval/baseline.py                  # the regression photos (project env)
  uv run python lab/port-eval/baseline.py examples/image07.jpg --repeat 3
  uv run --with opencv-python-headless==4.11.0.86 python lab/port-eval/baseline.py --variant cpython-cv411
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent / "py"))  # portlab; card_straightener is installed

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

import portlab  # noqa: E402
from card_straightener.imageio import read_jsonl  # noqa: E402

OUT = ROOT / "out" / "port-eval"


def decode(path: Path) -> np.ndarray:
    """RGB or RGBA pixels with EXIF orientation applied (as imageio.load_image)."""
    with Image.open(path) as pil:
        pil = ImageOps.exif_transpose(pil)
        if pil.mode in ("RGBA", "LA") or (pil.mode == "P" and "transparency" in pil.info):
            return np.array(pil.convert("RGBA"))
        return np.array(pil.convert("RGB"))


def write_png(path: Path, rgb: np.ndarray) -> None:
    code = cv2.COLOR_RGBA2BGRA if rgb.shape[2] == 4 else cv2.COLOR_RGB2BGR
    cv2.imwrite(str(path), cv2.cvtColor(rgb, code))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="*", type=Path, help="default: the sources of data/regression.jsonl")
    ap.add_argument("--repeat", type=int, default=1, help="timed runs per image (the median is reported)")
    ap.add_argument("--variant", default="python",
                    help="output name; anything but 'python' writes only slice/full JSON (a comparison run, e.g. "
                         "`uv run --with opencv-python-headless==4.11.0.86 python ... --variant cpython-cv411`)")
    args = ap.parse_args()
    images = args.images or [ROOT / r["source"] for r in read_jsonl(ROOT / "data" / "regression.jsonl")]
    ref = args.variant == "python"
    results = OUT / "results" / ("cpython.jsonl" if ref else f"{args.variant}.jsonl")
    results.parent.mkdir(parents=True, exist_ok=True)
    results.write_text("")
    env = {"variant": "cpython" if ref else args.variant, "runtime": f"CPython {platform.python_version()}", "opencv": cv2.__version__,
           "numpy": np.__version__}
    for path in images:
        d = OUT / args.variant / path.stem
        d.mkdir(parents=True, exist_ok=True)
        rgb = decode(path)
        work = portlab.loaded_from_rgb(rgb).work
        if ref:
            write_png(d / "source.png", rgb)
            cv2.imwrite(str(d / "work.png"), work)
        slice_times, full_times = [], []
        for _ in range(args.repeat):
            sl = portlab.run_slice(work)
            slice_times.append(sl.pop("timings"))
            t = time.perf_counter()
            full = portlab.run_full(rgb, path.stem)
            full_times.append(time.perf_counter() - t)
        (d / "slice.json").write_text(json.dumps(sl) + "\n")
        (d / "full.json").write_text(json.dumps(full) + "\n")
        row = env | {"image": path.stem, "size": list(rgb.shape[1::-1]),
                     "signals_s": statistics.median(t["signals"] for t in slice_times),
                     "candidates_s": statistics.median(t["candidates"] for t in slice_times),
                     "full_s": statistics.median(full_times), "full_timings": full["timings"],
                     "top": sl["candidates"][0]["quad"] if sl["candidates"] else None, "quad": full["quad"]}
        with results.open("a") as fh:
            fh.write(json.dumps(row) + "\n")
        print(f"{path.stem:10s} slice {row['signals_s'] + row['candidates_s']:6.2f} s   full {row['full_s']:6.2f} s")


if __name__ == "__main__":
    main()
