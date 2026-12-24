"""Image loading/saving and small JSON helpers."""

from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator

import cv2
import numpy as np

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".bmp", ".tif", ".tiff"}
# Hand-made ground-truth masks next to a photo (<stem>.occlusion.png, <stem>.cards.png); not inputs.
ANNOTATION_KINDS = ("occlusion", "cards")


def is_annotation(path: Path) -> bool:
    """True for a ground-truth mask such as image04.occlusion.png."""
    return Path(path.stem).suffix.lstrip(".") in ANNOTATION_KINDS


def annotation_path(photo: Path, kind: str) -> Path:
    """Where the `kind` mask of `photo` lives: examples/image04.webp -> examples/image04.occlusion.png."""
    return photo.with_name(f"{photo.stem}.{kind}.png")


@dataclass
class LoadedImage:
    """Original pixels plus a downscaled working copy used for detection."""

    path: Path
    bgr: np.ndarray  # original resolution, 3 channels, EXIF-rotated
    alpha: np.ndarray | None  # original alpha channel, if any
    work: np.ndarray  # downscaled BGR used by all detection signals
    scale: float  # work = original * scale

    @property
    def size(self) -> tuple[int, int]:
        h, w = self.bgr.shape[:2]
        return w, h

    def to_original(self, pts: np.ndarray) -> np.ndarray:
        return np.asarray(pts, dtype=np.float64) / self.scale

    def to_work(self, pts: np.ndarray) -> np.ndarray:
        return np.asarray(pts, dtype=np.float64) * self.scale


def load_image(path: str | Path, work_size: int = 1024) -> LoadedImage:
    """Read an image honouring EXIF orientation; build a working copy (long side <= work_size)."""
    from PIL import Image, ImageOps  # here, not at the top: the browser (Pyodide) has no Pillow

    path = Path(path)
    with Image.open(path) as pil:
        pil = ImageOps.exif_transpose(pil)
        alpha = None
        if pil.mode in ("RGBA", "LA") or (pil.mode == "P" and "transparency" in pil.info):
            pil = pil.convert("RGBA")
            alpha = np.array(pil)[:, :, 3]
        rgb = np.array(pil.convert("RGB"))
    return _loaded(path, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), alpha, work_size)


def from_pixels(pixels: np.ndarray, work_size: int = 1024, name: str = "pixels") -> LoadedImage:
    """`load_image` for decoded pixels (RGB or RGBA, h x w x 3|4, orientation already applied),
    e.g. from the browser. An alpha channel that is opaque everywhere is dropped, as a decoded
    JPEG has none."""
    alpha = None
    if pixels.shape[2] == 4 and int(pixels[..., 3].min()) < 255:
        alpha = pixels[..., 3].copy()
    bgr = cv2.cvtColor(np.ascontiguousarray(pixels[..., :3]), cv2.COLOR_RGB2BGR)
    return _loaded(Path(name), bgr, alpha, work_size)


def _loaded(path: Path, bgr: np.ndarray, alpha: np.ndarray | None, work_size: int) -> LoadedImage:
    h, w = bgr.shape[:2]
    scale = min(1.0, work_size / max(h, w))
    work = bgr if scale == 1.0 else cv2.resize(bgr, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    return LoadedImage(path=path, bgr=bgr, alpha=alpha, work=work, scale=scale)


def save_image(path: str | Path, image: np.ndarray, jpeg_quality: int = 95, dpi: float | None = None) -> Path:
    """Save BGR/BGRA; BGRA is forced to PNG so transparency is never lost.

    With `dpi`, the file records that print resolution (PNG pHYs, JPEG density; via Pillow).
    """
    path = Path(path)
    if image.ndim == 3 and image.shape[2] == 4 and path.suffix.lower() not in {".png", ".webp", ".tif", ".tiff"}:
        path = path.with_suffix(".png")
    path.parent.mkdir(parents=True, exist_ok=True)
    if dpi:
        from PIL import Image

        code = cv2.COLOR_BGRA2RGBA if image.ndim == 3 and image.shape[2] == 4 else cv2.COLOR_BGR2RGB
        pil = Image.fromarray(cv2.cvtColor(image, code) if image.ndim == 3 else image)
        extra = {"quality": jpeg_quality} if path.suffix.lower() in {".jpg", ".jpeg"} else {}
        pil.save(path, dpi=(dpi, dpi), **extra)
        return path
    params = [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality] if path.suffix.lower() in {".jpg", ".jpeg"} else []
    if not cv2.imwrite(str(path), image, params):
        raise OSError(f"could not write {path}")
    return path


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class OutputNames:
    """File names (without extension) for the results of one run, a different one per input card:
    NAME, or NAME-CARD for a card other than 1. An input whose name is taken by another one (a.jpg
    and a.png in one folder) gets its extension added: a_png, then a_png_2."""

    def __init__(self) -> None:
        self._names: dict[tuple[Path, int], str] = {}
        self._bases: dict[Path, str] = {}  # all cards of a photo share the base where possible

    def __call__(self, path: Path, card: int = 1) -> str:
        key = (path.resolve(), card)
        if key not in self._names:
            suffix = "" if card == 1 else f"-{card}"
            known = [self._bases[key[0]]] if key[0] in self._bases else []
            longer = f"{path.stem}_{path.suffix.lstrip('.').lower()}"
            bases = itertools.chain(known, [path.stem, longer], (f"{longer}_{i}" for i in itertools.count(2)))
            used = set(self._names.values())
            base = next(b for b in bases if b + suffix not in used)
            self._names[key] = base + suffix
            self._bases.setdefault(key[0], base)
        return self._names[key]


def iter_images(inputs: Iterable[str | Path]) -> Iterator[Path]:
    """Expand files and directories (non-recursive) into sorted image paths; directories skip annotation masks."""
    for item in inputs:
        p = Path(item)
        if p.is_dir():
            yield from sorted(c for c in p.iterdir() if c.suffix.lower() in IMAGE_SUFFIXES and not is_annotation(c))
        elif p.exists():
            yield p
        else:
            raise FileNotFoundError(p)


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    """Read JSON lines; blank lines and '#' comments are skipped."""
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            rows.append(json.loads(line))
    return rows


def append_jsonl(path: str | Path, record: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=to_jsonable) + "\n")


def to_jsonable(value: Any) -> Any:
    """json.dumps default= hook for numpy values and paths."""
    if isinstance(value, np.ndarray):
        return np.round(value.astype(float), 3).tolist()
    if isinstance(value, (np.floating,)):
        return round(float(value), 5)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"not JSON serialisable: {type(value)}")


def official_names(links_jsonl: str | Path) -> set[str]:
    """File names flagged `"official": true` in a links JSONL (already flat scans)."""
    return {str(r.get("name")) for r in read_jsonl(links_jsonl) if r.get("official") is True}
