"""Depth models on drawn cards (plan 49): which one tells near from far in the art?

Compares Depth Anything V2 Small (8 bit, the picker's) with Depth Anything 3 Small, on the art as `lineart` sees it: text filled,
small cards enlarged. MoGe-2, time and memory: depth_compare.py.
  prlimit --as=8000000000 uv run lab/lineart-eval/depth_models.py   ->  out/lineart-eval/depth.jpg, the maps in out/lineart-eval/depth/
"""

from __future__ import annotations

import time

import cv2
import numpy as np
import onnxruntime as ort
from common import OUT, ROOT

from card_straightener import MODELS_DIR
from card_straightener.debug import titled
from card_straightener.depth import depth_from_output, depth_input, estimate_depth
from card_straightener.imageio import load_image
from card_straightener.lineart import Lineart, LineartOptions

NAMES = ("EX6_EN_63", "HGSS4_EN_63", "SM9_EN_53", "ME02_EN_42", "SWSH9_EN_TG17", "SM8_EN_206")
DIR = OUT / "depth"


def art(name: str):
    """The line art of the art window of a card."""
    return Lineart(load_image(ROOT / "examples" / f"{name}.png").bgr).run(LineartOptions(window="art", remove_icons=True), colors=True)


def depth3(img: np.ndarray) -> np.ndarray:
    """Depth Anything 3 gives distances, so the reciprocal is near = large as with version 2."""
    x = depth_input(img, 504)
    s = ort.InferenceSession(str(MODELS_DIR / "lineart/da3-small/model.onnx"), providers=["CPUExecutionProvider"])
    names = [o.name for o in s.get_outputs()]
    need = s.get_inputs()[0]
    out = s.run(None, {need.name: x[None] if len(need.shape) == 5 else x})
    d = np.squeeze(out[next((i for i, n in enumerate(names) if "depth" in n), 0)])
    return depth_from_output(1 / np.maximum(d, 1e-6), img.shape[1::-1])


def colored(d: np.ndarray) -> np.ndarray:
    return cv2.applyColorMap((d * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in NAMES:
        r = art(name)
        t0 = time.time()
        v2 = estimate_depth(r.art)
        t1 = time.time()
        v3 = depth3(r.art)
        print(name, r.layout and r.layout.kind, r.art.shape, f"v2 {t1 - t0:.1f} s, v3 {time.time() - t1:.1f} s", flush=True)
        np.savez_compressed(DIR / f"{name}.npz", v2=v2.astype(np.float16), v3=v3.astype(np.float16))
        tiles = [(name, r.art), ("Depth Anything V2 Small, light = near", colored(v2)), ("Depth Anything 3 Small", colored(v3))]
        if r.subject is not None:
            tiles.append(("subject", np.where(r.subject[..., None] > 0, r.art, r.art // 4)))
        rows.append(np.hstack([titled(cv2.copyMakeBorder(cv2.resize(t, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), 0, 0, 0, max(0, 440 - round(t.shape[1] * f)), cv2.BORDER_CONSTANT, value=(40, 40, 40)), n)
                               for n, t in (tiles + [("no subject", r.art // 4)])[:4] for f in [min(440 / t.shape[1], 400 / t.shape[0])]]))
    cv2.imwrite(str(OUT / "depth.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])


if __name__ == "__main__":
    main()
