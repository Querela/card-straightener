"""The pipeline in the browser (Pyodide, plan 17): the calls `src/web/detect/worker.js` makes.

The page decodes the picture (EXIF orientation applied) and sends its RGBA pixels. The models run
in onnxruntime-web, which is async, while the pipeline is sync, so the worker runs them around it:

1. `prepare(pixels, w, h, key)`: the loaded image, kept under `key` (the picture's sha256).
2. With the depth model: `depth_input(key)` -> the worker runs the model -> `run(..., depth=...)`.
3. `run(key, options)`: `pipeline.process_image`, the hint as JSON (as the bridge's /api/detect).
   `select(key, options)`: another card of that detection (options `card` or `at`), no new detection.
4. With the text detector: `layout_input(key)` -> the worker runs it -> `apply_layout(key, prob)`;
   without it `apply_layout(key, None)`, which records "unknown" as the CPython pipeline does.

TEED is called inside the occlusion step, so it can only run through `pyodide.ffi.run_sync`
(JavaScript Promise Integration). Where that is missing, the occlusion runs without it and the
usual note says so. Every model is optional; a failure is noted (`model_failed`), never fatal.

`info` tells what a flat card shows (the card info page, plan 34); it needs no model and keeps nothing. Which card it is
(plan 44): `identity_input` for each network -> the worker runs them -> `identity`. The list of cards is loaded once (`load_known`).

Arrays cross as (bytes, shape) pairs: float32 for model tensors, uint8 RGBA for layers.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from typing import Any

import numpy as np

from . import depth as depth_mod
from . import finder as finder_mod
from . import identity as identity_mod
from . import layout as layout_mod
from . import models
from .hints import detect_json, outline_json
from .imageio import LoadedImage, from_pixels
from .info import inspect
from .layers import render_layer
from .layout import Layout
from .pipeline import DetectionError, Options, Result, apply_layout as pipeline_apply_layout, note_model_failures
from .pipeline import Detection, OnStep, detect, extract

KEEP = 3  # pictures kept (loaded image and result), for outline and layers after the detection


class _Entry:
    def __init__(self, image: LoadedImage):
        self.image = image
        self.result: Result | None = None
        self.hint: dict[str, Any] | None = None
        self.detection: Detection | None = None  # steps 1-3 of the last run, for `select`


_entries: OrderedDict[str, _Entry] = OrderedDict()
_enabled: set[str] = set()  # models the page has complete and switched on


def _entry(key: str) -> _Entry:
    e = _entries.get(key)
    if e is None:
        raise KeyError(f"unknown picture {key[:12]}: prepare it first")
    _entries.move_to_end(key)
    return e


def _array(data: Any, shape: Any, dtype: Any = np.float32) -> np.ndarray:
    buf = data.to_py() if hasattr(data, "to_py") else data
    shp = shape.to_py() if hasattr(shape, "to_py") else shape
    return np.frombuffer(buf, dtype=dtype).reshape([int(s) for s in shp])


def _none(x: Any) -> bool:
    """None, or JS null / undefined (Pyodide passes null as `JsNull`)."""
    return x is None or type(x).__name__ in ("JsNull", "JsUndefined")


def _out(x: np.ndarray) -> tuple[bytes, list[int]]:
    return np.ascontiguousarray(x).tobytes(), list(x.shape)


# ---------------------------------------------------------------------------- models

def _can_run_sync() -> bool:
    try:
        from pyodide.ffi import can_run_sync  # type: ignore[import-not-found]
    except ImportError:
        return False
    return bool(can_run_sync())


def _run_edges(name: str, index: int, x: np.ndarray) -> np.ndarray:
    """The TEED call from inside the occlusion step: blocks on the worker's onnxruntime-web."""
    import js  # type: ignore[import-not-found]
    from pyodide.ffi import run_sync, to_js  # type: ignore[import-not-found]

    data, shape = _out(x.astype(np.float32))
    res = run_sync(js.csRunModel(name, index, to_js(data), to_js(shape)))
    return _array(res.data, res.dims)


def set_models(names: Any) -> dict[str, bool]:
    """The models the page has complete and switched on. Only TEED runs inside the pipeline (with
    JSPI); depth and text detection the worker runs itself. Returns what can run inside."""
    global _enabled
    _enabled = set(names.to_py() if hasattr(names, "to_py") else names)
    models.set_runner(_run_edges, lambda name: name == "edges" and name in _enabled and _can_run_sync())
    return {"edges": models.available("edges")}


def mark_failed(name: str, error: str) -> None:
    """A model the worker runs (depth, text detection) failed: noted in the next results."""
    models.mark_failed(name, error)


# ---------------------------------------------------------------------------- steps

def prepare(pixels: Any, width: int, height: int, key: str, name: str = "picture", work_size: int = 1024) -> None:
    rgba = _array(pixels, (height, width, 4), np.uint8)
    _entries[key] = _Entry(from_pixels(rgba, work_size, name))
    _entries.move_to_end(key)
    while len(_entries) > KEEP:
        _entries.popitem(last=False)


def depth_input(key: str) -> tuple[bytes, list[int]]:
    return _out(depth_mod.depth_input(_entry(key).image.work))


def finder_input(key: str) -> tuple[bytes, list[int]]:
    return _out(finder_mod.finder_input(_entry(key).image.work))


def _steps(on_step: Any) -> OnStep:
    """The page's callback for the steps; without one nobody hears them."""
    return (lambda _name: None) if _none(on_step) else on_step


def _choice(o: dict[str, Any]) -> tuple[int, tuple[float, float] | None]:
    at = o.get("at")
    return int(o.get("card") or 1), (float(at[0]), float(at[1])) if at else None


def _finish(e: _Entry, card: int, at: tuple[float, float] | None, depth_used: bool, on_step: Any) -> str:
    try:
        e.result = extract(e.detection, card, at, _steps(on_step))
    except DetectionError as exc:
        e.result, e.hint = None, {"error": str(exc), "layers": []}
        return json.dumps(e.hint)
    e.hint = detect_json(e.result, None)
    e.hint["models"] = _used(e.result, depth_used)
    return json.dumps(e.hint)


def select(key: str, options: str = "{}", on_step: Any = None) -> str:
    """Another card of the last detection of this picture; `options` JSON: card (rank) or at ([x, y],
    photo px). `on_step`: as for `run`. Returns the hint JSON (or {"error": ...}); the text detector runs after it as after `run`."""
    e = _entry(key)
    if e.detection is None:
        return json.dumps({"error": "no detection to choose a card from", "layers": []})
    card, at = _choice(json.loads(options or "{}"))
    return _finish(e, card, at, e.detection.depth_map is not None, on_step)


def run(key: str, options: str = "{}", depth: Any = None, depth_shape: Any = None, cells: Any = None, cells_shape: Any = None,
        on_step: Any = None) -> str:
    """The detection; `options` JSON: occlusion, edge_model, single, official, check (bool), card (rank) or at ([x, y]).
    `depth`: the depth model's output for `depth_input`, `cells`: the card finder's for `finder_input`. `on_step`: called with the name
    of each step that starts (see `pipeline.detect` and `finish`). Returns the hint JSON (or {"error": ...})."""
    e = _entry(key)
    o = json.loads(options or "{}")
    depth_map = None
    if not _none(depth):
        h, w = e.image.work.shape[:2]
        depth_map = depth_mod.depth_from_output(_array(depth, depth_shape)[0], (w, h))
    found = None if _none(cells) else finder_mod.found_from_output(_array(cells, cells_shape), e.image.work.shape[1::-1])
    check = bool(o.get("check", Options.check))  # decides card by card whether the card finder's outline is taken, `finder` always takes it
    opts = Options(depth=depth_map is not None, finder=found is not None and not check, check=check, classify=False, occlusion=bool(o.get("occlusion")),
                   edge_model=bool(o.get("occlusion") and o.get("edge_model")), single=bool(o.get("single")),
                   official=bool(o.get("official")))
    try:
        e.detection = detect(e.image, opts, depth_map=depth_map, found=found, on_step=_steps(on_step))
    except DetectionError as exc:
        e.detection, e.result, e.hint = None, None, {"error": str(exc), "layers": []}
        return json.dumps(e.hint)
    card, at = _choice(o)
    return _finish(e, card, at, depth_map is not None, on_step)


def layout_input(key: str) -> tuple[bytes, list[int]] | None:
    """The text detector's input for the straightened card, None without a result."""
    r = _entry(key).result
    if r is None:
        return None
    m, (w, h) = r.options.margin, r.card_size
    return _out(layout_mod.layout_input(r.output[m:m + h, m:m + w, :3]))


def apply_layout(key: str, prob: Any = None, shape: Any = None) -> str:
    """The text detector's output (None: not run) -> the layout notes; the hint JSON again."""
    e = _entry(key)
    r = e.result
    if r is None:
        return json.dumps(e.hint)
    layout = layout_mod.layout_from_prob(_array(prob, shape)) if not _none(prob) else Layout("unknown")
    r.layout = layout
    pipeline_apply_layout(r.analysis, layout)
    note_model_failures(r.analysis)
    e.hint = detect_json(r, None) | {"models": _used(r, r.signals is not None and r.signals.depth is not None) | {"ocr": not _none(prob)}}
    return json.dumps(e.hint)


def _used(r: Result, depth_used: bool) -> dict[str, bool]:
    return {"depth": depth_used, "finder": r.found is not None, "ocr": False, "edges": bool(r.occlusion is not None and r.occlusion.edge_model_used)}


def outline(key: str) -> str:
    r = _entry(key).result
    if r is None:
        return json.dumps({"error": "no detection"})
    return json.dumps(outline_json(r, None))


def layer(key: str, name: str) -> tuple[bytes, list[int]]:
    """A debug layer as RGBA pixels (h, w, 4); KeyError for an unknown or unavailable one."""
    r = _entry(key).result
    if r is None:
        raise KeyError(name)
    bgra = render_layer(r, name)
    rgba = bgra[..., [2, 1, 0, 3]] if bgra.shape[2] == 4 else np.dstack([bgra[..., ::-1], np.full(bgra.shape[:2], 255, np.uint8)])
    return _out(np.ascontiguousarray(rgba, dtype=np.uint8))


def info(pixels: Any, width: int, height: int) -> str:
    """What a flat card (RGBA pixels) shows and where: `CardInfo.record` as JSON."""
    return json.dumps(inspect(from_pixels(_array(pixels, (height, width, 4), np.uint8)).bgr).record())


_known: identity_mod.Known | None = None


def load_known(data: Any) -> None:
    """The list of known cards (file 1 of the model `identity`)."""
    global _known
    _known = identity_mod.Known(bytes(data.to_py() if hasattr(data, "to_py") else data))


def identity_input(kind: str, pixels: Any, width: int, height: int) -> tuple[bytes, list[int]]:
    """The input of a network for a flat card (RGBA pixels): "art", "number" or "language"."""
    make = {"art": identity_mod.art_input, "number": identity_mod.number_input, "language": identity_mod.language_input}[kind]
    return _out(make(from_pixels(_array(pixels, (height, width, 4), np.uint8)).bgr))


def identity(art: Any, number: Any = None, number_shape: Any = None, language: Any = None) -> str:
    """The networks' outputs -> which card it is: `Identity.record` as JSON. Without number and language only by the picture."""
    if _known is None:
        raise RuntimeError("load_known comes first")
    languages = None if _none(language) else _array(language, (len(identity_mod.LANGUAGES),))
    return json.dumps(identity_mod.decide(_known, _array(art, (identity_mod.VALUES,)), None if _none(number) else _array(number, number_shape), languages).record())


__all__ = ["set_models", "mark_failed", "prepare", "depth_input", "finder_input", "run", "select", "layout_input", "apply_layout", "outline", "layer", "info", "load_known", "identity_input", "identity"]
