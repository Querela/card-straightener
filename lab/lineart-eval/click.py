"""SlimSAM: the object under a click, for cameos and corrections. Its three masks per click, side by side.

  uv run lab/lineart-eval/click.py   ->  out/lineart-eval/click.jpg
"""

from __future__ import annotations

import time

import cv2
import numpy as np
from common import OUT, art, enlarge, session, sheet

# card -> clicks as shares of the art
CLICKS = {"SM9_EN_53": [(0.57, 0.19), (0.50, 0.42)], "SWSH9_EN_TG17": [(0.63, 0.47), (0.45, 0.42)], "SVP_EN_75": [(0.33, 0.33), (0.85, 0.22)],
          "2M6P_EN_151-2x": [(0.47, 0.40)], "2M6P_Classic_EN_3-2x": [(0.62, 0.45), (0.15, 0.62)], "2M6P_Classic_EN_12-2x": [(0.45, 0.45)]}
MEAN, STD = np.array([123.675, 116.28, 103.53]), np.array([58.395, 57.12, 57.375])

tiles = []
for name, clicks in CLICKS.items():
    img = enlarge(art(name), 1024)
    h, w = img.shape[:2]
    x = np.zeros((1024, 1024, 3), np.float32)
    x[:h, :w] = (img[..., ::-1] - MEAN) / STD
    t = time.time()
    emb, pos = session("slimsam-encoder.onnx").run(None, {"pixel_values": x.transpose(2, 0, 1)[None]})
    enc = time.time() - t
    for cx, cy in clicks:
        t = time.time()
        iou, masks = session("slimsam-decoder.onnx").run(None, {
            "input_points": np.array([[[[cx * w, cy * h]]]], np.float32), "input_labels": np.ones((1, 1, 1), np.int64),
            "image_embeddings": emb, "image_positional_embeddings": pos})
        dec = time.time() - t
        print(f"{name}: encoder {enc:.1f} s, click {dec * 1000:.0f} ms, scores {np.round(iou[0, 0], 2)}", flush=True)
        for i in range(3):
            m = cv2.resize(masks[0, 0, i], (1024, 1024), interpolation=cv2.INTER_LINEAR)[:h, :w, None] > 0
            v = np.where(m, img, (img * 0.25 + np.array([30, 0, 90])).astype(np.uint8))
            cv2.circle(v, (round(cx * w), round(cy * h)), 14, (0, 255, 0), -1)
            tiles.append((f"{name} {iou[0, 0, i]:.2f}", v))
sheet([tiles[i:i + 9] for i in range(0, len(tiles), 9)], OUT / "click.jpg", 330)
