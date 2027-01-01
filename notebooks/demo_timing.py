"""Time the detection and the line art of one photo, for the demo notebook: how much of it are the models, and do they
give the same result on the GPU? One process per device, since the device is fixed once a model is loaded.

  uv run notebooks/demo_timing.py out/demo/photo.jpg                   # on the CPU -> out/demo/timing-cpu.json
  CS_DEVICE=cuda uv run --no-sync notebooks/demo_timing.py out/demo/photo.jpg
  uv run notebooks/demo_timing.py --compare                            # both as a Markdown table
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np

from card_straightener import models
from card_straightener.imageio import load_image
from card_straightener.lineart import Lineart, LineartOptions
from card_straightener.pipeline import Options, detect, extract

TASKS = ("detection", "line art")


def timed(task: Callable[[], Any], runs: int) -> tuple[dict[str, float], Any]:
    """Seconds of the first run (it also loads the models) and the median of `runs` later ones, whole and only the models."""
    model_s = 0.0
    answer = models._answer

    def measured(*args):
        nonlocal model_s
        t0 = time.perf_counter()
        try:
            return answer(*args)
        finally:
            model_s += time.perf_counter() - t0

    models._answer = measured
    try:
        rows = []
        for _ in range(1 + runs):
            model_s, t0 = 0.0, time.perf_counter()
            result = task()
            rows.append((time.perf_counter() - t0, model_s))
    finally:
        models._answer = answer
    later = [statistics.median(r[i] for r in rows[1:]) for i in (0, 1)]
    return {"first": rows[0][0], "later": later[0], "models": later[1]}, result


def measure(photo: Path, folder: Path, runs: int) -> None:
    has = models.is_installed
    options = Options(depth=has("depth"), occlusion=has("edges"), edge_model=has("edges"), finder=has("finder"))
    detection, result = timed(lambda: extract(detect(load_image(photo, options.work_size), options), 1, None), runs)
    card = result.output[:, :, :3]
    drawing, art = timed(lambda: Lineart(card).run(LineartOptions(), colors=True), runs)
    used = "cuda" if models.device() == "cuda" and models.cuda_ready() else "cpu"
    record = {"device": used, "times": dict(zip(TASKS, (detection, drawing), strict=True)),
              "quad": np.asarray(result.quad).tolist(), "failed": models.failures()}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"timing-{used}.json").write_text(json.dumps(record, indent=1))
    cv2.imwrite(str(folder / f"timing-{used}.png"), art.image)
    print(json.dumps(record["times"]))


def compare(folder: Path) -> str:
    """The table of both devices, and how far their results are apart."""
    records = [json.loads(f.read_text()) for device in models.DEVICES if (f := folder / f"timing-{device}.json").exists()]
    lines = ["| Task | Device | First run | Later runs | of it models |", "| --- | --- | --- | --- | --- |"]
    for task in TASKS:
        for r in records:
            t = r["times"][task]
            lines.append(f"| {task} | {r['device']} | {t['first']:.2f} s | {t['later']:.2f} s | {t['models']:.2f} s |")
    lines.append("")
    for r in records:
        lines += [f"- Model **{name}** failed on {r['device']}: {error}" for name, error in r["failed"].items()]
    if len(records) == 2:
        corners = np.linalg.norm(np.subtract(records[0]["quad"], records[1]["quad"]), axis=1).max()
        a, b = (cv2.imread(str(folder / f"timing-{r['device']}.png"), cv2.IMREAD_GRAYSCALE) for r in records)
        differ = f"{np.mean(cv2.absdiff(a, b) > 64):.2%} of the pixels" if a.shape == b.shape else "the size"
        lines.append(f"- Between the devices: card corners differ by up to {corners:.2f} px, the line art in {differ}.")
    else:
        lines.append("- Only one device was measured. For a comparison, choose a runtime with a GPU.")
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("photo", nargs="?", type=Path, default=Path("out/demo/photo.jpg"))
    p.add_argument("-o", "--output", type=Path, default=Path("out/demo"), help="directory (default out/demo)")
    p.add_argument("--runs", type=int, default=3, help="runs after the first one (default 3)")
    p.add_argument("--compare", action="store_true", help="print the table of what was measured before")
    args = p.parse_args()
    if args.compare:
        print(compare(args.output))
    else:
        measure(args.photo, args.output, args.runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
