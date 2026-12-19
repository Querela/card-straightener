"""Registry of optional on-device models, stored under the project's `.models/` folder.

Nothing is downloaded implicitly: run `scripts/download_models.py <name>` once. Every file
is verified by SHA-256 after download.
"""

from __future__ import annotations

import hashlib
import shutil
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import MODELS_DIR

HF = "https://huggingface.co"


@dataclass(frozen=True)
class ModelFile:
    url: str
    path: str  # relative to MODELS_DIR
    sha256: str | None
    size_mb: float


MODELS: dict[str, dict] = {
    "depth": {
        "description": "Depth Anything V2 Small (quantized ONNX, Apache-2.0): relative depth map for the debug grid",
        "files": [ModelFile(f"{HF}/onnx-community/depth-anything-v2-small/resolve/main/onnx/model_quantized.onnx",
                            "depth/depth-anything-v2-small-q8.onnx",
                            "fcf51f1b230362b28690bb9d1809bf0431f29cad20534e3f589bd7285547f20d", 26.7)],
    },
    "edges": {
        "description": "TEED edge detector (ONNX export of xavysp/TEED, MIT, 58k parameters): filters the occlusion's edge crossings",
        "files": [ModelFile(f"{HF}/Shaboomi/teed-onnx/resolve/21b62020eba372c54ef1d9c07f9a3eb8adc364ab/teed.onnx",
                            "edges/teed.onnx",
                            "b81f5787d21a6021a3608f9db2e0bbb5d8c1df0ed0938abd9522128f3dba1f98", 0.25)],
    },
    "ocr": {
        "description": "PP-OCRv4 detection/recognition + angle classifier (ONNX, Apache-2.0) for RapidOCR",
        "files": [
            ModelFile(f"{HF}/SWHL/RapidOCR/resolve/main/PP-OCRv4/ch_PP-OCRv4_det_infer.onnx",
                      "ocr/ch_PP-OCRv4_det_infer.onnx",
                      "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9", 4.5),
            ModelFile(f"{HF}/SWHL/RapidOCR/resolve/main/PP-OCRv4/ch_PP-OCRv4_rec_infer.onnx",
                      "ocr/ch_PP-OCRv4_rec_infer.onnx",
                      "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b", 10.4),
            ModelFile(f"{HF}/SWHL/RapidOCR/resolve/main/PP-OCRv1/ch_ppocr_mobile_v2.0_cls_infer.onnx",
                      "ocr/ch_ppocr_mobile_v2.0_cls_infer.onnx",
                      "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c", 0.6),
        ],
    },
}


def model_path(name: str, index: int = 0) -> Path:
    return MODELS_DIR / MODELS[name]["files"][index].path


def is_installed(name: str) -> bool:
    return all((MODELS_DIR / f.path).exists() for f in MODELS[name]["files"])


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(name: str, force: bool = False, log=print) -> list[Path]:
    """Download all files of a registered model into `.models/` and verify checksums."""
    paths = []
    for f in MODELS[name]["files"]:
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
