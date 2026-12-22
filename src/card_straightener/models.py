"""Registry of optional on-device models, stored under the project's `.models/` folder.

Nothing is downloaded implicitly: run `card-straightener models <name>` once. Every file
is verified by SHA-256 after download.

The models run through `run(name, index, x)`. Its default runner is onnxruntime (CPython); the
browser (Pyodide, `browser.py`) sets its own with `set_runner`, which calls onnxruntime-web.
Every model is optional on its own: a step whose model is missing or fails runs without it
(`available(name)` is false), so the pipeline never depends on a model.
"""

from __future__ import annotations

import hashlib
import shutil
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from . import MODELS_DIR

HF = "https://huggingface.co"


@dataclass(frozen=True)
class ModelFile:
    url: str
    path: str  # relative to MODELS_DIR
    sha256: str | None
    size_mb: float
    browser: bool = True  # offered for download in the browser (the title OCR's recognition is not)


MODELS: dict[str, dict] = {
    "depth": {
        "description": "Depth Anything V2 Small (quantized ONNX, Apache-2.0): relative depth map for the debug grid",
        "title": "Depth Anything V2 Small (int8 ONNX)",
        "homepage": f"{HF}/onnx-community/depth-anything-v2-small",
        "project": "https://github.com/DepthAnything/Depth-Anything-V2",
        "license": "Apache-2.0",
        "license_url": "https://github.com/DepthAnything/Depth-Anything-V2/blob/main/LICENSE",
        "paper": "https://arxiv.org/abs/2406.09414",
        "files": [ModelFile(f"{HF}/onnx-community/depth-anything-v2-small/resolve/main/onnx/model_quantized.onnx",
                            "depth/depth-anything-v2-small-q8.onnx",
                            "fcf51f1b230362b28690bb9d1809bf0431f29cad20534e3f589bd7285547f20d", 26.7)],
    },
    "edges": {
        "description": "TEED edge detector (ONNX export of xavysp/TEED, MIT, 58k parameters): filters the occlusion's edge crossings",
        "title": "TEED edge detector (ONNX export)",
        "homepage": f"{HF}/Shaboomi/teed-onnx",
        "project": "https://github.com/xavysp/TEED",
        "license": "MIT",
        "license_url": "https://github.com/xavysp/TEED/blob/main/LICENSE",
        "paper": "https://arxiv.org/abs/2308.06468",
        "files": [ModelFile(f"{HF}/Shaboomi/teed-onnx/resolve/21b62020eba372c54ef1d9c07f9a3eb8adc364ab/teed.onnx",
                            "edges/teed.onnx",
                            "b81f5787d21a6021a3608f9db2e0bbb5d8c1df0ed0938abd9522128f3dba1f98", 0.25)],
    },
    "ocr": {
        "description": "PP-OCRv4 detection/recognition + angle classifier (ONNX, Apache-2.0) for RapidOCR",
        "title": "PP-OCRv4 text detection (ONNX, RapidOCR)",
        "homepage": f"{HF}/SWHL/RapidOCR",
        "project": "https://github.com/PaddlePaddle/PaddleOCR",
        "license": "Apache-2.0",
        "license_url": "https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE",
        "paper": "https://arxiv.org/abs/2009.09941",
        "files": [
            ModelFile(f"{HF}/SWHL/RapidOCR/resolve/main/PP-OCRv4/ch_PP-OCRv4_det_infer.onnx",
                      "ocr/ch_PP-OCRv4_det_infer.onnx",
                      "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9", 4.5),
            ModelFile(f"{HF}/SWHL/RapidOCR/resolve/main/PP-OCRv4/ch_PP-OCRv4_rec_infer.onnx",
                      "ocr/ch_PP-OCRv4_rec_infer.onnx",
                      "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b", 10.4, browser=False),
            ModelFile(f"{HF}/SWHL/RapidOCR/resolve/main/PP-OCRv1/ch_ppocr_mobile_v2.0_cls_infer.onnx",
                      "ocr/ch_ppocr_mobile_v2.0_cls_infer.onnx",
                      "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c", 0.6, browser=False),
        ],
    },
}


def model_path(name: str, index: int = 0) -> Path:
    return MODELS_DIR / MODELS[name]["files"][index].path


def is_installed(name: str) -> bool:
    return all((MODELS_DIR / f.path).exists() for f in MODELS[name]["files"])


# ---------------------------------------------------------------------------- running a model

Runner = Callable[[str, int, np.ndarray], np.ndarray]
"""(model name, file index, float32 NCHW input) -> the model's first output."""

_runner: Runner | None = None  # None: onnxruntime with the files in .models/
_available: Callable[[str], bool] | None = None
_sessions: dict[tuple[str, int], object] = {}
_failed: dict[str, str] = {}  # model -> error, for this process (a broken file is not retried)


def set_runner(runner: Runner | None, available_fn: Callable[[str], bool] | None = None) -> None:
    """Run the models elsewhere (the browser: onnxruntime-web). `available_fn(name)` says which
    models that runner has; None restores onnxruntime. Forgets earlier failures."""
    global _runner, _available
    _runner, _available = runner, available_fn
    _sessions.clear()
    _failed.clear()


def _onnxruntime_ok() -> bool:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


def available(name: str) -> bool:
    """Can model `name` run now? Per model: a missing or failed one does not affect the others."""
    if name in _failed:
        return False
    if _runner is not None:
        return bool(_available(name)) if _available is not None else True
    return _onnxruntime_ok() and is_installed(name)


def failures() -> dict[str, str]:
    """Models that failed in this process (name -> error), e.g. a corrupt file."""
    return dict(_failed)


def mark_failed(name: str, error: str) -> None:
    """A model that failed outside `run` (the browser runs depth and text detection itself)."""
    _failed[name] = str(error)[:300]


class ModelFailed(RuntimeError):
    """The model could not run; the caller continues without it."""


def run(name: str, index: int, x: np.ndarray) -> np.ndarray:
    """Run file `index` of model `name` on `x` and return its first output. A failure marks the
    model as unavailable for this process and raises `ModelFailed`."""
    try:
        if _runner is not None:
            return np.asarray(_runner(name, index, x))
        sess = _sessions.get((name, index))
        if sess is None:
            import onnxruntime as ort

            so = ort.SessionOptions()
            so.log_severity_level = 3
            sess = ort.InferenceSession(str(model_path(name, index)), so, providers=["CPUExecutionProvider"])
            _sessions[(name, index)] = sess
        return sess.run(None, {sess.get_inputs()[0].name: x})[0]  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001  (any runtime error: a corrupt file, out of memory, ...)
        _failed[name] = f"{type(exc).__name__}: {exc}"[:300]
        raise ModelFailed(f"model {name} failed: {_failed[name]}") from exc


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(name: str, force: bool = False, log=print, browser_only: bool = False) -> list[Path]:
    """Download the files of a registered model into `.models/` and verify checksums
    (`browser_only`: only those the browser uses, see `ModelFile.browser`)."""
    paths = []
    for f in MODELS[name]["files"]:
        if browser_only and not f.browser:
            continue
        target = MODELS_DIR / f.path
        paths.append(target)
        if target.exists() and not force:
            log(f"ok      {target.relative_to(MODELS_DIR.parent)}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".part")
        log(f"fetch   {f.url} (~{f.size_mb:.0f} MB)")
        req = urllib.request.Request(f.url, headers={"User-Agent": "card-straightener"})
        with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
            shutil.copyfileobj(resp, out)
        digest = sha256_of(tmp)
        if f.sha256 and digest != f.sha256:
            tmp.unlink()
            raise ValueError(f"checksum mismatch for {f.path}: {digest}")
        tmp.replace(target)
        log(f"saved   {target.relative_to(MODELS_DIR.parent)} sha256={digest}")
    return paths
