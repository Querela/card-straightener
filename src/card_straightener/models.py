"""Registry of optional on-device models, stored under the project's `.models/` folder.

Nothing is downloaded implicitly: run `card-straightener models <name>` once. Every file
is verified by SHA-256 after download.

The models run through `run(name, index, x)`. Its default runner is onnxruntime (CPython); the
browser (Pyodide, `browser.py`) sets its own with `set_runner`, which calls onnxruntime-web.
Every model is optional on its own: a step whose model is missing or fails runs without it
(`available(name)` is false), so the pipeline never depends on a model.

`CS_DEVICE=cuda` runs the models on an NVIDIA GPU where that helps (docs/online-demo.md). It is read only
for onnxruntime: with another runner, as in the browser, the variable has no effect.
"""

from __future__ import annotations

import base64
import gzip
import json
import os
import shutil
import sys
import urllib.request
from contextlib import contextmanager, redirect_stdout
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

import numpy as np

from . import MODELS_DIR
from .imageio import file_sha256

HF = "https://huggingface.co"
PROJECT = "https://github.com/Querela/card-straightener"
OWN = f"{PROJECT}/releases/download/models-2"  # what this project trained or converted itself; a new version gets a new release


@dataclass(frozen=True)
class ModelFile:
    url: str
    path: str  # relative to MODELS_DIR
    sha256: str | None
    size_mb: float
    browser: bool = True  # offered for download in the browser (the title OCR's recognition is not)
    quantized: str | None = None  # the browser gets this copy with 8-bit weights, made by scripts/quantize.py
    recipe: str | None = None  # the address has only the weights; the ONNX file is made with this file of the package (`assemble`)
    weights_sha256: str | None = None  # with a recipe: of the file at the address (`sha256` is that of the ONNX file)
    cpu_only: bool = False  # 8-bit weights: CUDA lacks some of their operators, so the data would go back and forth


MODELS: dict[str, dict] = {
    "depth": {
        "description": "Depth Anything V2 Small (quantized ONNX, Apache-2.0): relative depth map for the debug grid, and the planes of a picture in line art",
        "title": "Depth Anything V2 Small (int8 ONNX)",
        "uses": ("detection", "lineart"),
        "homepage": f"{HF}/onnx-community/depth-anything-v2-small",
        "project": "https://github.com/DepthAnything/Depth-Anything-V2",
        "license": "Apache-2.0",
        "license_url": "https://github.com/DepthAnything/Depth-Anything-V2/blob/main/LICENSE",
        "paper": "https://arxiv.org/abs/2406.09414",
        "files": [ModelFile(f"{HF}/onnx-community/depth-anything-v2-small/resolve/4472b7362082ad9968fee890ca0f1e5aca36b93d/onnx/model_quantized.onnx",
                            "depth/depth-anything-v2-small-q8.onnx",
                            "fcf51f1b230362b28690bb9d1809bf0431f29cad20534e3f589bd7285547f20d", 26.7, cpu_only=True)],
    },
    "edges": {
        "description": "TEED edge detector (ONNX export of xavysp/TEED, MIT, 58k parameters): filters the occlusion's edge crossings",
        "title": "TEED edge detector (ONNX export)",
        "uses": ("detection", "lineart"),
        "homepage": f"{HF}/Shaboomi/teed-onnx",
        "project": "https://github.com/xavysp/TEED",
        "license": "MIT",
        "license_url": "https://github.com/xavysp/TEED/blob/main/LICENSE",
        "paper": "https://arxiv.org/abs/2308.06468",
        "files": [ModelFile(f"{HF}/Shaboomi/teed-onnx/resolve/21b62020eba372c54ef1d9c07f9a3eb8adc364ab/teed.onnx",
                            "edges/teed.onnx",
                            "b81f5787d21a6021a3608f9db2e0bbb5d8c1df0ed0938abd9522128f3dba1f98", 0.25)],
    },
    "finder": {
        "description": "QuadDet (ONNX export, Apache-2.0): finds the cards in a photo and their corners",
        "title": "QuadDet card finder (ONNX export)",
        "uses": ("detection",),
        "homepage": f"{HF}/cardcorpus/pokemon-card-scanner",
        "project": "https://github.com/cardcorpus/pokemon-card-scanner",
        "license": "Apache-2.0",
        "license_url": "https://huggingface.co/cardcorpus/pokemon-card-scanner/blob/c2cd3ac13190eb1f5cba0c76a67510bcb017a968/LICENSE.md",
        "paper": None,
        # The authors publish the weights only. A fixed commit; the recipe is made by lab/training/export_finder.py.
        "files": [ModelFile(f"{HF}/cardcorpus/pokemon-card-scanner/resolve/c2cd3ac13190eb1f5cba0c76a67510bcb017a968/models/detector.safetensors",
                            "finder/quaddet.onnx",
                            "d8ff1c20dcad0ae84372f4f177f80a66ad3374f7a630f728ad01f6e3df5daedf", 5.7, recipe="quaddet-recipe.json.gz",
                            weights_sha256="68c9e9ead66dd2ad29f25cd7dfd81f58c71c3ec1939eac1b1151018afba807b9")],
    },
    "identity": {
        "description": "Which card it is: our own network for the picture (8-bit ONNX) and the list of known cards (TCGdex, malie.io)",
        "title": "Card recognition: picture and list of cards",
        "uses": ("info",),
        "homepage": PROJECT,
        "project": PROJECT,
        "license": "Apache-2.0",
        "license_url": "https://www.apache.org/licenses/LICENSE-2.0",
        "paper": None,
        # Made by lab/training: art_train.py, export_identity.py, export_known.py.
        "files": [ModelFile(f"{OWN}/art-8bit.onnx", "identity/art-8bit.onnx",
                            "49f49ba25fb3bb1662faaf4c81a1cbb698ae1ee41dbcd39e7c3cb313f7ff8b0f", 1.7, cpu_only=True),
                  ModelFile(f"{OWN}/known-cards.npz", "identity/known-cards.npz",
                            "89380e1b02ddfaa2f68dc2cbd2e88d52119071acf5d76dd4cec3509edfa9c785", 3.9)],
    },
    "print": {
        "description": "Number reader and language classifier of CardCorpus (ONNX, Apache-2.0): the exact printing of a card",
        "title": "Card recognition: number and language (CardCorpus, ONNX)",
        "uses": ("info",),
        "homepage": f"{HF}/cardcorpus/pokemon-card-scanner",
        "project": "https://github.com/cardcorpus/pokemon-card-scanner",
        "license": "Apache-2.0",
        "license_url": "https://huggingface.co/cardcorpus/pokemon-card-scanner/blob/c2cd3ac13190eb1f5cba0c76a67510bcb017a968/LICENSE.md",
        "paper": None,
        # The authors publish the number reader as weights only; converted by lab/training/export_identity.py.
        "files": [ModelFile(f"{OWN}/number.onnx", "print/number.onnx",
                            "23f204e05afa90b8972d33663542e3d3076f6995abac8c6caf239069d6278845", 4.2),
                  ModelFile(f"{HF}/cardcorpus/pokemon-card-scanner/resolve/c2cd3ac13190eb1f5cba0c76a67510bcb017a968/models/language-classifier.onnx",
                            "print/language-classifier.onnx",
                            "9c901261f4c42eaa1376c35d0c64afa7bbf43d91b4497f551ae30775c7062e0e", 7.4)],
    },
    "ocr": {
        "description": "PP-OCRv4 detection/recognition + angle classifier (ONNX, Apache-2.0) for RapidOCR",
        "title": "PP-OCRv4 text detection (ONNX, RapidOCR)",
        "uses": ("detection", "lineart"),
        "homepage": f"{HF}/SWHL/RapidOCR",
        "project": "https://github.com/PaddlePaddle/PaddleOCR",
        "license": "Apache-2.0",
        "license_url": "https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE",
        "paper": "https://arxiv.org/abs/2009.09941",
        "files": [
            ModelFile(f"{HF}/SWHL/RapidOCR/resolve/1cfba2e90fc938db55889873735088de210cc173/PP-OCRv4/ch_PP-OCRv4_det_infer.onnx",
                      "ocr/ch_PP-OCRv4_det_infer.onnx",
                      "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9", 4.5),
            ModelFile(f"{HF}/SWHL/RapidOCR/resolve/1cfba2e90fc938db55889873735088de210cc173/PP-OCRv4/ch_PP-OCRv4_rec_infer.onnx",
                      "ocr/ch_PP-OCRv4_rec_infer.onnx",
                      "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b", 10.4, browser=False),
            ModelFile(f"{HF}/SWHL/RapidOCR/resolve/1cfba2e90fc938db55889873735088de210cc173/PP-OCRv1/ch_ppocr_mobile_v2.0_cls_infer.onnx",
                      "ocr/ch_ppocr_mobile_v2.0_cls_infer.onnx",
                      "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c", 0.6, browser=False),
        ],
    },
    "subject": {
        "description": "U2-Net small (ONNX, Apache-2.0): finds the main object, for the line art",
        "title": "U²-Net small (ONNX)",
        "uses": ("lineart",),
        "homepage": f"{HF}/nfa04/u2netp-onnx",
        "project": "https://github.com/xuebinqin/U-2-Net",
        "license": "Apache-2.0",
        "license_url": "https://github.com/xuebinqin/U-2-Net/blob/master/LICENSE",
        "paper": "https://arxiv.org/abs/2005.09007",
        "files": [ModelFile(f"{HF}/nfa04/u2netp-onnx/resolve/8e72726f035efc3d1918c96b020d536f2b69ba0c/u2netp.onnx",
                            "lineart/u2netp.onnx",
                            "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8", 4.6)],
    },
    "click": {
        "description": "SlimSAM (ONNX, Apache-2.0): the object under a click, for the line art",
        "title": "SlimSAM, low memory (ONNX)",
        "uses": ("lineart",),
        "homepage": f"{HF}/vikasghodke/quietchip-slimsam-lowmem-onnx",
        "project": "https://github.com/czg1225/SlimSAM",
        "license": "Apache-2.0",
        "license_url": "https://github.com/czg1225/SlimSAM/blob/master/LICENSE",
        "paper": "https://arxiv.org/abs/2312.05284",
        "files": [ModelFile(f"{HF}/vikasghodke/quietchip-slimsam-lowmem-onnx/resolve/494e75775fcfad314f18e8b46a50dfc893cbe4da/onnx/vision_encoder_quantized.onnx",
                            "lineart/slimsam-encoder.onnx",
                            "75601d10da50c75568dc5fb27723fa633a8b1c3db4b3b8e828d8486e2a42ed32", 8.6, cpu_only=True),
                  ModelFile(f"{HF}/vikasghodke/quietchip-slimsam-lowmem-onnx/resolve/494e75775fcfad314f18e8b46a50dfc893cbe4da/onnx/prompt_encoder_mask_decoder_quantized.onnx",
                            "lineart/slimsam-decoder.onnx",
                            "cb90b279f549d2cab7fd6e20c38522438c65d84bdcca3d2a764cff7d857fdce2", 4.9, cpu_only=True)],
    },
    "drawing": {
        "description": "Informative Drawings, anime style (ONNX, MIT): clean, complete drawn lines, for the line art",
        "title": "Informative Drawings, anime style (ONNX)",
        "uses": ("lineart",),
        "homepage": f"{HF}/ipsilondev/informative-drawings-onnx",
        "project": "https://github.com/carolineec/informative-drawings",
        "license": "MIT",
        "license_url": "https://github.com/carolineec/informative-drawings/blob/main/LICENSE",
        "paper": "https://arxiv.org/abs/2203.12691",
        "files": [ModelFile(f"{HF}/ipsilondev/informative-drawings-onnx/resolve/8b82fc0163faed5e4e2c002c51cfa9cdaddee1cc/anime.onnx",
                            "lineart/informative-anime.onnx",
                            "d0317ccb8713dfa45dbbfc6f51c038aa4d94d5ae4dd568eb0cfb8c2f91e3bd1c", 8.6)],
    },
    "upscale": {
        "description": "Real-ESRGAN animevideov3 (ONNX, BSD-3-Clause): smooth enlargement of small scans, for the line art",
        "title": "Real-ESRGAN animevideov3 (ONNX)",
        "uses": ("lineart",),
        "homepage": f"{HF}/Tomoali/realesr-animevideov3-onnx",
        "project": "https://github.com/xinntao/Real-ESRGAN",
        "license": "BSD-3-Clause",
        "license_url": "https://github.com/xinntao/Real-ESRGAN/blob/master/LICENSE",
        "paper": "https://arxiv.org/abs/2107.10833",
        "files": [ModelFile(f"{HF}/Tomoali/realesr-animevideov3-onnx/resolve/903f497f80951d432ca187d50d4df7ccddf822bb/animevideov3_nchw_256x256_fp32.onnx",
                            "lineart/animevideov3-256.onnx",
                            "139f166bd2b955c7d4cd31ca2616eb97dacc4365c1c315d880735ce72a0663d9", 2.5)],
    },
    "figure": {
        "description": "ISNet anime segmentation (ONNX, Apache-2.0): finds drawn figures with limbs, for the line art; needs about 1.7 GB of memory",
        "title": "Anime segmentation, ISNet (ONNX)",
        "uses": ("lineart",),
        "homepage": f"{HF}/skytnt/anime-seg",
        "project": "https://github.com/SkyTNT/anime-segmentation",
        "license": "Apache-2.0",
        "license_url": "https://github.com/SkyTNT/anime-segmentation/blob/main/LICENSE",
        "paper": "https://arxiv.org/abs/2203.03041",
        "files": [ModelFile(f"{HF}/skytnt/anime-seg/resolve/493cb60893f47441b26ec4fb9a306bce9e342982/isnetis.onnx",
                            "lineart/isnet-anime.onnx",
                            "f15622d853e8260172812b657053460e20806f04b9e05147d49af7bed31a6e99", 176, quantized="lineart/isnet-anime-int8.onnx")],
    },
}
"""`uses`: the card detection, the line art, card info, or several; each page offers only its own models."""


def model_path(name: str, index: int = 0) -> Path:
    return MODELS_DIR / MODELS[name]["files"][index].path


def is_installed(name: str) -> bool:
    return all((MODELS_DIR / f.path).exists() for f in MODELS[name]["files"])


# ---------------------------------------------------------------------------- running a model

Runner = Callable[[str, int, Any], Any]
"""(model name, file index, input) -> the model's first output, or a list with all of them. The input
is a float32 NCHW array (`run`), or the arrays by name (`run_named`)."""

_runner: Runner | None = None  # None: onnxruntime with the files in .models/
_available: Callable[[str], bool] | None = None
_sessions: dict[tuple[str, int], object] = {}
_failed: dict[str, str] = {}  # model -> error, for this process (a broken file is not retried)


def set_runner(runner: Runner | None, available_fn: Callable[[str], bool] | None = None) -> None:
    """Run the models elsewhere (the browser: onnxruntime-web). `available_fn(name)` says which
    models that runner has; None restores onnxruntime. Forgets earlier failures."""
    global _runner, _available, _cuda
    _runner, _available = runner, available_fn
    _cuda = None
    _sessions.clear()
    _failed.clear()


def onnxruntime_ok() -> bool:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


DEVICES = ("cpu", "cuda")
# The smallest ONNX model, y = x for one number: onnxruntime tells only with a session whether CUDA starts.
_PROBE = bytes.fromhex("08083a370a100a017812017922084964656e746974791201675a0f0a0178120a0a08080112040a020801620f0a0179120a0a08080112040a0208014202100d")
_cuda: bool | None = None  # can onnxruntime use CUDA here? None: not tried yet


def device() -> str:
    """Where the models should run: `CS_DEVICE`, the CPU by default. ValueError for an unknown value."""
    name = os.environ.get("CS_DEVICE", "").strip().lower() or "cpu"
    if name not in DEVICES:
        raise ValueError(f"CS_DEVICE={name}: expected {' or '.join(DEVICES)}")
    return name


def cuda_ready() -> bool:
    """Can onnxruntime use CUDA? Tried once per process; if not, one message says why the CPU is used. On stderr, as
    stdout may be JSON. The libraries come from the packages of onnxruntime-gpu[cuda,cudnn]."""
    global _cuda
    if _cuda is None:
        try:
            import onnxruntime as ort
        except ImportError:
            ort = None
        if ort is None:
            problem = "onnxruntime is not installed"
        elif "CUDAExecutionProvider" not in ort.get_available_providers():
            problem = "this onnxruntime has no CUDA (it needs onnxruntime-gpu in place of onnxruntime)"
        else:
            with redirect_stdout(sys.stderr):  # it prints what it cannot load
                ort.preload_dlls()
            probe = ort.InferenceSession(_PROBE, providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
            works = "CUDAExecutionProvider" in probe.get_providers()  # onnxruntime falls back without an error
            problem = "" if works else "CUDA could not be started (no NVIDIA GPU, an old driver, or missing libraries)"
        if problem:
            print(f"CS_DEVICE=cuda: {problem}; the models run on the CPU", file=sys.stderr)
        _cuda = not problem
    return _cuda


def _open_session(name: str, index: int, where: str) -> Any:
    """The onnxruntime session of a model file, on the GPU if `where` is cuda and the file gains from it."""
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.log_severity_level = 3
    # Give the working memory back after each run. Kept, the line art's models held 1.7 GB and
    # needed 2.3 GB at the peak (now 0.55 and 1.0 GB, for 0.1-0.4 s more per run).
    # unused (2026-12-25, plan 30): read by onnxruntime
    so.enable_cpu_mem_arena = False
    # unused (2026-12-25, plan 30): read by onnxruntime
    so.enable_mem_pattern = False
    gpu = where == "cuda" and not MODELS[name]["files"][index].cpu_only and cuda_ready()
    providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if gpu else ["CPUExecutionProvider"]
    return ort.InferenceSession(str(model_path(name, index)), so, providers=providers)


def available(name: str) -> bool:
    """Can model `name` run now? Per model: a missing or failed one does not affect the others."""
    if name in _failed:
        return False
    if _runner is not None:
        return bool(_available(name)) if _available is not None else True
    return onnxruntime_ok() and is_installed(name)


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
    return _run(name, index, x)[0]


def run_named(name: str, index: int, inputs: dict[str, np.ndarray]) -> list[np.ndarray]:
    """Like `run`, for a model with several inputs or outputs."""
    return _run(name, index, inputs)


_watched: ContextVar[set[tuple[str, int]] | None] = ContextVar("watched", default=None)


@contextmanager
def watch() -> Iterator[set[tuple[str, int]]]:
    """The models that run inside, as (name, file index). Per thread, so another request does not count."""
    outer, inner = _watched.get(), set[tuple[str, int]]()
    token = _watched.set(inner)
    try:
        yield inner
    finally:
        _watched.reset(token)
        if outer is not None:
            outer |= inner


def note(used: Iterable[tuple[str, int]]) -> None:
    """Models whose answer is used again without running them count for `watch` too."""
    now = _watched.get()
    if now is not None:
        now.update(used)


_listener: ContextVar[Callable[[str], object] | None] = ContextVar("listener", default=None)


@contextmanager
def listen(on_run: Callable[[str], object]) -> Iterator[None]:
    """`on_run` hears the name of each model that starts inside, for a page that shows what is going on. Per thread, as `watch`."""
    token = _listener.set(on_run)
    try:
        yield
    finally:
        _listener.reset(token)


def _run(name: str, index: int, x: np.ndarray | dict[str, np.ndarray]) -> list[np.ndarray]:
    listener = _listener.get()
    if listener is not None:
        listener(name)
    out = _answer(name, index, x)
    note([(name, index)])
    return out


def _answer(name: str, index: int, x: np.ndarray | dict[str, np.ndarray]) -> list[np.ndarray]:
    where = "" if _runner is not None else device()  # outside the try: a mistyped CS_DEVICE is no failed model
    try:
        if _runner is not None:
            out = _runner(name, index, x)
            return [np.asarray(v) for v in (out if isinstance(out, list) else [out])]
        sess = _sessions.get((name, index))
        if sess is None:
            sess = _open_session(name, index, where)
            _sessions[(name, index)] = sess
        inputs = x if isinstance(x, dict) else {sess.get_inputs()[0].name: x}  # type: ignore[attr-defined]
        return sess.run(None, inputs)  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001  (any runtime error: a corrupt file, out of memory, ...)
        _failed[name] = f"{type(exc).__name__}: {exc}"[:300]
        raise ModelFailed(f"model {name} failed: {_failed[name]}") from exc


def assemble(recipe: Path, weights: bytes) -> bytes:
    """An ONNX file from its recipe (all of it but the weights) and the authors' file with the weights. The recipe is a list of
    parts in order: a text (base64) is written as it is, a pair (start, length) is that piece of `weights`."""
    parts = json.loads(gzip.decompress(recipe.read_bytes()))
    return b"".join(base64.b64decode(p) if isinstance(p, str) else weights[p[0]:p[0] + p[1]] for p in parts)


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
        if f.recipe:
            if file_sha256(tmp) != f.weights_sha256:
                tmp.unlink()
                raise ValueError(f"checksum mismatch for the weights of {f.path}")
            tmp.write_bytes(assemble(Path(__file__).parent / f.recipe, tmp.read_bytes()))
        digest = file_sha256(tmp)
        if f.sha256 and digest != f.sha256:
            tmp.unlink()
            raise ValueError(f"checksum mismatch for {f.path}: {digest}")
        tmp.replace(target)
        log(f"saved   {target.relative_to(MODELS_DIR.parent)} sha256={digest}")
    return paths
