"""Card outlines from records: the picker's corner JSON, data/annotations.jsonl and the CLI's
manifest.jsonl, used as input instead of detection (`card-straightener extract --picks`) or as the
reference to compare a pipeline result with (`--compare`). See docs/plans/10-picks-cli.md.

Every format is normalised to a `Reference`: the quad (TL TR BR BL, photo pixels, EXIF
applied), optionally the bend in the form of `warp.Bend.to_json` and the corner radius ratio,
plus what identifies the photo (path, file name, sha256, size). A photo can have several cards
(plan 22): each reference has its card id (`card`, 1 when the record has none), and an image is
matched with all references of its cards; a detected card is compared with the reference it
overlaps most (`best_reference`).
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from . import CORNER_RADIUS_RATIO, PROJECT_ROOT


@dataclass
class Reference:
    """The card outline one record describes."""

    quad: np.ndarray  # (4, 2) photo coordinates, TL TR BR BL
    source: str | None = None  # image path as recorded (`path` or `source`)
    name: str | None = None  # file name (picker: `name`; else the path's)
    sha256: str | None = None
    size: tuple[int, int] | None = None  # image size the record was made on
    orientation: str | None = None  # picker: 'browser' (EXIF by the browser) or 'pipeline'
    bend: dict | None = None  # {size: [w, h], profiles: [[...] x 4]} (warp.Bend.to_json)
    radius_ratio: float | None = None  # corner radius / card width
    kind: str = "annotation"  # picker | annotation | manifest
    origin: str = ""  # file:line, for messages
    note: str = ""  # e.g. why the bend is missing
    card: int = 1  # card id within the photo (annotations: saving order; manifests: the pipeline's rank)
    raw: dict = field(default_factory=dict, repr=False)

    def given(self):
        """This outline as `pipeline.Given`, to render it without detection."""
        from .pipeline import Given

        return Given(quad=tuple(map(tuple, self.quad.tolist())), bend=self.bend, radius_ratio=self.radius_ratio,
                     size=self.size, orientation=self.orientation, origin=self.origin)


def _quad(value: Any) -> np.ndarray | None:
    try:
        q = np.asarray(value, np.float64)
    except (TypeError, ValueError):
        return None
    return q if q.shape == (4, 2) and np.isfinite(q).all() else None


def _bend(value: Any) -> dict | None:
    """A bend in the to_json form, checked; None if absent or malformed."""
    try:
        size = [int(v) for v in value["size"]]
        profiles = [[float(c) for c in p] for p in value["profiles"]]
    except (TypeError, KeyError, ValueError):
        return None
    if len(size) != 2 or min(size) <= 0 or len(profiles) != 4 or not all(profiles):
        return None
    if not np.isfinite(np.concatenate([np.asarray(p) for p in profiles])).all():
        return None
    return {"size": size, "profiles": profiles}


def reference(rec: dict, origin: str = "") -> Reference | None:
    """Normalise one record (picker JSON, annotation row or manifest row); None without a quad."""
    quad = _quad(rec.get("quad"))
    if quad is None:
        return None
    if "source_size" in rec or "card_size" in rec:
        kind = "manifest"
    elif "orientation" in rec or "created" in rec:
        kind = "picker"
    else:
        kind = "annotation"
    source = rec.get("path") or rec.get("source")
    size = rec.get("size") or rec.get("source_size")
    ratio = rec.get("radius_ratio")
    if ratio is None:
        ratio = (rec.get("metrics") or {}).get("corner_radius")
    bend = _bend(rec.get("bend")) if rec.get("bend") is not None else None
    note = ""
    if bend is None and rec.get("bend_correction"):
        note = "bent card, but this record has no bend profiles (older manifest): outline used without the bend"
    return Reference(
        quad=quad, source=str(source) if source else None,
        name=rec.get("name") or (Path(str(source)).name if source else None),
        sha256=rec.get("sha256"), size=tuple(int(v) for v in size[:2]) if size else None,
        orientation=rec.get("orientation"), bend=bend,
        radius_ratio=float(ratio) if isinstance(ratio, (int, float)) else None,
        kind=kind, origin=origin, note=note, card=_card(rec.get("card")), raw=rec)


def _card(value: Any) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 1 else 1


def parse_records(text: str) -> list[tuple[int, dict]]:
    """(line, record) pairs of one JSON object, a JSON array, or JSON Lines ('#' comments,
    blank lines skipped). Line numbers count from 1 (0 for a single object or an array)."""
    t = text.strip()
    if not t:
        return []
    try:
        value = json.loads(t)
    except json.JSONDecodeError:
        value = None
    if isinstance(value, dict):
        return [(0, value)]
    if isinstance(value, list):
        return [(0, v) for v in value if isinstance(v, dict)]
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line and not line.startswith("#"):
            v = json.loads(line)
            if isinstance(v, dict):
                out.append((i, v))
    return out


def image_of(ref: Reference) -> str:
    """What identifies a record's image."""
    return ref.sha256 or ref.source or ref.name or ref.origin


def image_key(ref: Reference) -> str:
    """What identifies a record's card, for the last-record-wins rule: the image and the card id."""
    return f"{image_of(ref)}#{ref.card}"


def load_records(path: str | Path, warn=None) -> list[Reference]:
    """All references in a record file. Records without a valid quad are skipped (with a
    message to `warn`, default stderr). For the same image the last record wins: manifests
    are appended to on every run, so the newest result counts."""
    path = Path(path)
    warn = warn or (lambda msg: print(msg, file=sys.stderr))
    by_image: dict[str, Reference] = {}
    for line, rec in parse_records(path.read_text(encoding="utf-8")):
        origin = f"{path}:{line}" if line else str(path)
        ref = reference(rec, origin)
        if ref is None:
            warn(f"skipped {origin}: no quad of 4 points")
            continue
        by_image.pop(image_key(ref), None)  # keep the order of the last occurrence
        by_image[image_key(ref)] = ref
    return list(by_image.values())


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve(ref: Reference, record_file: str | Path | None = None) -> Path | None:
    """The image file of a record: its path relative to the working directory, the record
    file's folder, or the project root (the first that exists)."""
    if not ref.source:
        return None
    p = Path(ref.source)
    if p.is_absolute() or p.is_file():  # absolute, or relative to the working directory: kept as given
        return p if p.is_file() else None
    for base in ([Path(record_file).resolve().parent] if record_file else []) + [PROJECT_ROOT]:
        if (base / p).is_file():
            return base / p
    return None


def match(refs: list[Reference], images: list[Path] | None, record_file: str | Path | None = None
          ) -> tuple[list[tuple[Path, Reference]], list[str]]:
    """Pair images with their references. Returns (pairs, messages about what did not match).

    With `images` (given on the command line): each image takes the reference with its sha256
    (only computed when a record has one), else the one whose path resolves to it, else the one
    with its file name (only if that name is unique among the references). Without `images`:
    every reference whose path resolves (see `resolve`).

    Each pair holds all references of the image (its cards, by card id)."""
    msgs: list[str] = []
    if images is None:
        grouped: dict[Path, list[Reference]] = {}
        for ref in refs:
            p = resolve(ref, record_file)
            if p is None:
                msgs.append(f"no image for {ref.origin} ({ref.source or ref.name or 'no path'})")
            else:
                grouped.setdefault(p, []).append(ref)
        return [(p, _by_card(rs)) for p, rs in grouped.items()], msgs
    by_sha: dict[str, list[Reference]] = {}
    by_path: dict[Path, list[Reference]] = {}
    names: dict[str, dict[str, list[Reference]]] = {}  # file name -> image -> its references
    for r in refs:
        if r.sha256:
            by_sha.setdefault(r.sha256, []).append(r)
        p = resolve(r, record_file)
        if p is not None:
            by_path.setdefault(p.resolve(), []).append(r)
        if r.name:
            names.setdefault(r.name, {}).setdefault(image_of(r), []).append(r)
    pairs = []
    for img in images:
        found: list[Reference] = []
        if by_sha:
            found = by_sha.get(file_sha256(img), [])
        found = found or by_path.get(Path(img).resolve(), [])
        if not found:
            same = names.get(Path(img).name, {})
            if len(same) == 1:
                found = next(iter(same.values()))
            elif len(same) > 1:
                msgs.append(f"{img}: {len(same)} records with this file name and none with its content or path")
                continue
        if not found:
            msgs.append(f"{img}: no record")
        else:
            pairs.append((Path(img), _by_card(found)))
    return pairs, msgs


def _by_card(refs: list[Reference]) -> list[Reference]:
    return sorted(refs, key=lambda r: r.card)


def iou(a: np.ndarray, b: np.ndarray) -> float:
    """Intersection over union of two convex quads (any corner order)."""
    from .cards import clip_convex, quad_signed_area

    a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
    part = clip_convex(a, b)
    inter = abs(quad_signed_area(part)) if len(part) >= 3 else 0.0
    union = abs(quad_signed_area(a)) + abs(quad_signed_area(b)) - inter
    return inter / union if union > 0 else 0.0


def best_reference(quad: np.ndarray, refs: list[Reference]) -> Reference:
    """The reference whose outline overlaps `quad` most (the first one on a tie)."""
    return max(refs, key=lambda r: iou(quad, r.quad))


def best_quad(quad: np.ndarray, quads) -> np.ndarray:
    """`best_reference` for plain quads: one (4, 2) quad, or the best of several (k, 4, 2)."""
    quads = np.asarray(quads, np.float64)
    if quads.ndim == 2:
        return quads
    return max(quads, key=lambda q: iou(quad, q))


def pair_cards(found, refs, min_iou: float = 0.3) -> list[tuple[int, int, float]]:
    """One-to-one pairs (found index, reference index, IoU) of the found cards and the reference
    cards of a photo: greedily by the highest IoU, each card at most once, pairs below `min_iou`
    left out (a missed reference, an extra found card)."""
    scores = sorted(((iou(f, r), i, j) for i, f in enumerate(found) for j, r in enumerate(refs)), reverse=True)
    used_f, used_r, out = set(), set(), []
    for v, i, j in scores:
        if v < min_iou:
            break
        if i not in used_f and j not in used_r:
            used_f.add(i)
            used_r.add(j)
            out.append((i, j, v))
    return out


# ---------------------------------------------------------------------------- comparison

PARTS = ("TL", "top", "TR", "right", "BR", "bottom", "BL", "left")
N_SIDE, N_ARC = 200, 16  # outline sampling (OutlineModel.polygon)
DIFF_PIPELINE, DIFF_REFERENCE = 255, 128  # values of the diff mask


def model_of(ref: Reference, size: tuple[int, int] = (750, 1048)):
    """The outline model of a record: quad, bend (rescaled to `size`) and corner radius
    (the record's, else the standard)."""
    from .outline import OutlineModel
    from .warp import Bend

    bend = Bend.from_json(ref.bend, size) if ref.bend else Bend()
    ratio = ref.radius_ratio if ref.radius_ratio is not None else CORNER_RADIUS_RATIO
    return OutlineModel(np.asarray(ref.quad, np.float64), size, bend, ratio * size[0])


def _part(i: int) -> str:
    """The side or corner of polygon vertex i (OutlineModel.polygon: each arc, then its side)."""
    per = N_ARC + N_SIDE - 2
    k, r = divmod(i % (4 * per), per)
    return PARTS[2 * k + (r >= N_ARC)]


def _distances(pts: np.ndarray, poly: np.ndarray) -> np.ndarray:
    contour = np.asarray(poly, np.float32).reshape(-1, 1, 2)
    return np.array([abs(cv2.pointPolygonTest(contour, (float(x), float(y)), True)) for x, y in pts])


def _fill(poly: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [np.round(np.asarray(poly) * 16).astype(np.int32)], 255, cv2.LINE_8, shift=4)  # 1/16 px
    return mask > 0


@dataclass
class Comparison:
    metrics: dict
    mask: np.ndarray  # photo-sized: DIFF_PIPELINE only in the pipeline outline, DIFF_REFERENCE only in the reference
    pipeline: np.ndarray  # outline polygons in photo coordinates
    reference: np.ndarray


def compare(pipe, ref, image_size: tuple[int, int]) -> Comparison:
    """How far the pipeline's outline (an OutlineModel) is from a reference outline.

    * corners: `corner_error` (max corner distance / the reference diagonal, rotation-invariant)
      and the distance of each reference corner to its pipeline corner (px);
    * outline: the largest and mean distance between the two outlines, both ways (px), and the
      reference's side or corner nearest to the largest one;
    * area: IoU of the filled outlines, and the area only the pipeline covers (background taken
      in) or only the reference covers (card cut off), in px and % of the reference area.
    """
    from .outline import deviation
    from .pipeline import corner_error

    w, h = image_size
    q, t = np.asarray(pipe.quad, float), np.asarray(ref.quad, float)
    k = min(range(4), key=lambda k: np.linalg.norm(np.roll(q, k, axis=0) - t, axis=1).max())
    corner_px = np.linalg.norm(np.roll(q, k, axis=0) - t, axis=1)
    P, R = pipe.polygon(N_SIDE, N_ARC), ref.polygon(N_SIDE, N_ARC)
    mx, mean = deviation(P, R)
    dp, dr = _distances(P, R), _distances(R, P)
    if dr.max() >= dp.max():
        i, at_xy = int(dr.argmax()), R[int(dr.argmax())]
    else:  # the pipeline point farthest out: name the part of the reference nearest to it
        at_xy = P[int(dp.argmax())]
        i = int(np.linalg.norm(R - at_xy, axis=1).argmin())
    in_p, in_r = _fill(P, (h, w)), _fill(R, (h, w))
    only_p, only_r = in_p & ~in_r, in_r & ~in_p
    area_r = max(int(in_r.sum()), 1)
    union = max(int((in_p | in_r).sum()), 1)
    mask = np.zeros((h, w), np.uint8)
    mask[only_p] = DIFF_PIPELINE
    mask[only_r] = DIFF_REFERENCE
    metrics = {
        "corner_error": round(corner_error(q, t), 5),
        "corners_px": {c: round(float(d), 2) for c, d in zip(("TL", "TR", "BR", "BL"), corner_px)},
        "corners_max_px": round(float(corner_px.max()), 2),
        "outline_max_px": round(mx, 2),
        "outline_mean_px": round(mean, 3),
        "at": _part(i),
        "at_xy": [round(float(at_xy[0]), 1), round(float(at_xy[1]), 1)],
        "iou": round(int((in_p & in_r).sum()) / union, 5),
        "only_pipeline_px": int(only_p.sum()),
        "only_reference_px": int(only_r.sum()),
        "only_pipeline_pct": round(100 * int(only_p.sum()) / area_r, 3),
        "only_reference_pct": round(100 * int(only_r.sum()) / area_r, 3),
    }
    return Comparison(metrics, mask, P, R)


def describe(m: dict) -> str:
    """One line for the console."""
    return (f"corners max {m['corners_max_px']:.1f} px ({m['corner_error']:.2%}), outline max {m['outline_max_px']:.1f} px "
            f"at {m['at']} (mean {m['outline_mean_px']:.2f}), IoU {m['iou']:.4f}, "
            f"only pipeline {m['only_pipeline_pct']:.2f} %, only reference {m['only_reference_pct']:.2f} %")


__all__ = ["pair_cards", "Reference", "reference", "parse_records", "load_records", "file_sha256", "resolve", "match",
           "Comparison", "model_of", "compare", "describe", "DIFF_PIPELINE", "DIFF_REFERENCE"]
