"""QuadDet as ONNX, for `src/card_straightener/finder.py`, compared with torch, and timed.

    PYTHONPATH=out/cardcorpus/code/scanner lab/training/.venv/bin/python lab/training/export_finder.py

Also writes the recipe `src/card_straightener/quaddet-recipe.json.gz`: the ONNX file without the weights, which are byte for byte
those of the authors' file. So `models.download` makes the same ONNX file from the original, without torch (`models.assemble`).
"""

import base64
import gzip
import hashlib
import json
import struct
import time

import cv2
import numpy as np
import onnxruntime as ort
import torch
from quaddet_eval import CC, ROOT, Detector
from cardcorpus_scanner.detector import export_tensor, fit_canvas  # noqa: I001

from card_straightener.imageio import load_image
from card_straightener.models import assemble

OUT = ROOT / "out" / "training" / "models"
WEIGHTS = CC / "model" / "models" / "detector.safetensors"
RECIPE = ROOT / "src" / "card_straightener" / "quaddet-recipe.json.gz"
LEAST = 64  # bytes; shorter weights are written into the recipe itself


class Net(torch.nn.Module):
    """RGB 0..1 (1, 3, H, W) -> (1, 15, H/4, W/4): `export_tensor` of the reference code."""

    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, x):
        return export_tensor(*self.model(x))


def recipe(onnx: bytes, weights: bytes) -> list:
    """`onnx` as parts in order: a text (base64) is written as it is, a pair (start, length) is taken from `weights`."""
    n = struct.unpack("<Q", weights[:8])[0]
    header = json.loads(weights[8:8 + n])
    places = []
    for name, t in header.items():
        if name == "__metadata__":
            continue
        a, b = (v + 8 + n for v in t["data_offsets"])
        if b - a < LEAST:
            continue
        at = onnx.find(weights[a:b])
        if at < 0:
            print(f"   not found as it is: {name} {t['shape']}")
        else:
            places.append((at, a, b - a))
    out, done = [], 0
    for at, a, length in sorted(places):
        if at < done:  # the same numbers as another weight
            continue
        out += [base64.b64encode(onnx[done:at]).decode(), [a, length]]
        done = at + length
    return [*out, base64.b64encode(onnx[done:]).decode()]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((CC / "model" / "pipeline.json").read_text())["detector"]
    net = Net(Detector(WEIGHTS, cfg["model"], cfg["conf"]).model).eval()
    path = OUT / "quaddet.onnx"
    # PRESERVE: else the exporter folds the normalisation into the weights, which then are no longer those of the file.
    torch.onnx.export(net, (torch.zeros(1, 3, 960, 1280),), str(path), input_names=["image"], output_names=["cells"], opset_version=17,
                      dynamic_axes={"image": {2: "h", 3: "w"}, "cells": {2: "ch", 3: "cw"}}, dynamo=False,
                      training=torch.onnx.TrainingMode.PRESERVE, do_constant_folding=False)
    onnx, weights = path.read_bytes(), WEIGHTS.read_bytes()
    parts = recipe(onnx, weights)
    RECIPE.write_bytes(gzip.compress(json.dumps(parts).encode(), 9, mtime=0))
    again = assemble(RECIPE, weights)
    print(f"recipe {RECIPE.stat().st_size / 1e3:.0f} kB; assembled file the same: {again == onnx}; {len(onnx) / 1e6:.2f} MB, "
          f"sha256 {hashlib.sha256(again).hexdigest()}, of the weights {hashlib.sha256(weights).hexdigest()}")

    so = ort.SessionOptions()
    so.intra_op_num_threads = 4
    session = ort.InferenceSession(str(path), so)
    before = ROOT / ".models" / "finder" / "quaddet.onnx"
    old = ort.InferenceSession(str(before), so) if before.exists() else None
    img = cv2.cvtColor(load_image(ROOT / "examples" / "foto10.jpg").bgr, cv2.COLOR_BGR2RGB)
    canvas, _ = fit_canvas(img)
    for size in (1280, 1024, 640):
        f = size / 1280
        x = cv2.resize(canvas, (round(canvas.shape[1] * f) // 32 * 32, round(canvas.shape[0] * f) // 32 * 32), interpolation=cv2.INTER_AREA)
        x = x.transpose(2, 0, 1)[None].astype(np.float32) / 255
        t = time.perf_counter()
        y = session.run(None, {"image": x})[0]
        t = time.perf_counter() - t
        with torch.no_grad():
            z = net(torch.from_numpy(x)).numpy()
        other = f", to the file in .models/ {np.abs(y - old.run(None, {'image': x})[0]).max():.1e}" if old else ""
        print(f"{size}: {x.shape[2:]} {t:.2f} s, largest difference to torch {np.abs(y - z).max():.1e}{other}, best score {y[0, 0].max():.3f}")


if __name__ == "__main__":
    main()
