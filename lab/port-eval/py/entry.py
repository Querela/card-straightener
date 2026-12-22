"""Pyodide entry of plan 13: pixels from JS -> portlab (slice or whole pipeline) -> JSON string.

Pillow is not loaded in the browser (the host decodes the image); imageio imports it only in
`load_image` since plan 17.
"""

from __future__ import annotations

import json
import time

t0 = time.perf_counter()
import numpy as np  # noqa: E402

import portlab  # noqa: E402

IMPORT_S = time.perf_counter() - t0


def detect(buffer, width: int, height: int, stage: str = "full", name: str = "pixels") -> str:
    """`buffer`: RGBA bytes (a JS Uint8ClampedArray/Uint8Array proxy or bytes) of width x height."""
    t = time.perf_counter()
    data = buffer.to_py() if hasattr(buffer, "to_py") else buffer
    rgba = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 4)
    rgb = rgba[..., :3]
    copy_s = time.perf_counter() - t
    if stage == "slice":
        work = portlab.loaded_from_rgb(rgb).work
        out = portlab.run_slice(work)
    else:
        t = time.perf_counter()
        out = portlab.run_full(rgb, name)
        out["timings"]["wall"] = time.perf_counter() - t
    out.setdefault("timings", {})["to_numpy"] = copy_s
    return json.dumps(out)
