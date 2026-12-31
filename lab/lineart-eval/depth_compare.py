"""More depth models on the cards of study_cards.py (plan 49), each in a process of its own, so that its peak memory counts.

In front: how often a random pixel of the subject is nearer than one of the surroundings (0.5 = guessing). The subject masks are those of
`lineart`, so they are not perfect, and it says nothing about the order within the background.
  uv run lab/lineart-eval/depth_compare.py   ->  out/lineart-eval/depth2.jpg
"""

from __future__ import annotations

import json
import resource
import subprocess
import sys
import time

import cv2
import numpy as np
import onnxruntime as ort
from common import OUT

from card_straightener import MODELS_DIR
from card_straightener.depth import depth_from_output, depth_input

NAMES = ("EX6_EN_63", "HGSS4_EN_63", "SM9_EN_53", "ME02_EN_42", "SWSH9_EN_TG17", "SM8_EN_206")
MODELS = {"v2": ("Depth Anything V2 Small, 8 bit", "depth/depth-anything-v2-small-q8.onnx"), "v3": ("Depth Anything 3 Small", "lineart/da3-small/model.onnx"),
          "moge": ("MoGe-2 Small", "lineart/moge2-small/model.onnx"), "moge8": ("MoGe-2 Small, 8 bit", "lineart/moge2-small/model-int8.onnx")}


def run(key: str) -> None:
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # noqa: E731
    arts = {n: np.load(OUT / "cards" / f"{n}.npz")["art"] for n in NAMES}
    before, so = peak(), ort.SessionOptions()
    so.intra_op_num_threads = 4
    so.enable_cpu_mem_arena = False
    s = ort.InferenceSession(str(MODELS_DIR / MODELS[key][1]), so, providers=["CPUExecutionProvider"])
    maps, t = {}, 0.0
    for n, img in arts.items():
        t0 = time.time()
        if key.startswith("moge"):
            f = 518 / min(img.shape[:2])
            x = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)[..., ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
            points, normal, *_ = s.run(None, {"image": x, "num_tokens": np.array(1800, np.int64)})
            maps[n + ":normal"] = cv2.resize(((normal[0] * [1, -1, -1] + 1) * 127.5).clip(0, 255).astype(np.uint8), img.shape[1::-1])
            raw = 1 / np.maximum(points[0, ..., 2], 1e-3)
        else:
            x = depth_input(img, 504 if key == "v3" else 392)
            raw = np.squeeze(s.run(None, {s.get_inputs()[0].name: x[None] if key == "v3" else x})[0])
            raw = 1 / np.maximum(raw, 1e-6) if key == "v3" else raw
        t += time.time() - t0
        maps[n] = (depth_from_output(raw, img.shape[1::-1]) * 255).astype(np.uint8)
    np.savez(OUT / "depth" / f"compare-{key}.npz", **maps)
    print(json.dumps({"seconds": t / len(arts), "memory": peak() - before}))


def in_front(depth: np.ndarray, subject: np.ndarray) -> float:
    inside, outside = (np.bincount(depth[subject == k], minlength=256) / (subject == k).sum() for k in (1, 0))
    return float((inside * (np.cumsum(outside) - outside / 2)).sum())


def main() -> None:
    from study_cards import load, sheet, tile
    (OUT / "depth").mkdir(exist_ok=True)
    cards, maps = {n: load(n) for n in NAMES}, {}
    for key, (title, path) in MODELS.items():
        r = json.loads(subprocess.run([sys.executable, __file__, key], capture_output=True, text=True, check=True).stdout.splitlines()[-1])
        with np.load(OUT / "depth" / f"compare-{key}.npz") as d:
            maps[key] = {k: d[k] for k in d.files}
        front = [in_front(maps[key][n], cards[n]["subject"]) for n in NAMES]
        size = sum(f.stat().st_size for f in (MODELS_DIR / path).parent.glob((MODELS_DIR / path).name + "*")) / 1e6
        print(f"{title:32} {size:4.0f} MB  {r['seconds']:.1f} s  +{r['memory']:4.0f} MB memory  in front {np.mean(front):.2f}  {' '.join(f'{v:.2f}' for v in front)}", flush=True)
    sheet("depth2.jpg", [[tile(cards[n]["art"], n)] + [tile(cv2.applyColorMap(maps[k][n], cv2.COLORMAP_INFERNO), MODELS[k][0]) for k in MODELS]
                         + [tile(maps["moge8"][n + ":normal"], "surface directions (MoGe-2, 8 bit)")] for n in NAMES])


if __name__ == "__main__":
    run(sys.argv[1]) if len(sys.argv) > 1 else main()
