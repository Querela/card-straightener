"""Pyodide entry of plan 13: pixels from JS -> portlab (slice or whole pipeline) -> JSON string.

Pillow is not loaded in the browser (the host decodes the image), so a stub stands in for the
one top-level `from PIL import Image, ImageOps` in imageio; nothing on this path calls it.
"""

from __future__ import annotations

import json
import sys
import time
import types

if "PIL" not in sys.modules:
    try:
        import PIL  # noqa: F401  (CPython: the real one)
    except ImportError:
        pil = types.ModuleType("PIL")
        pil.Image = types.ModuleType("PIL.Image")  # type: ignore[attr-defined]
        pil.ImageOps = types.ModuleType("PIL.ImageOps")  # type: ignore[attr-defined]
        sys.modules.update({"PIL": pil, "PIL.Image": pil.Image, "PIL.ImageOps": pil.ImageOps})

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
