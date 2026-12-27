"""The boxes of a card that a person has checked, as test data for the recognition of `info.py` (plan 35).

The card info page sends them (*Keep as test data*): one record per picture in `data/info-boxes.jsonl`, with all boxes as
they are printed. The picture itself is not kept, only its SHA-256; `scripts/info_boxes.py` finds it again by that.
"""

from __future__ import annotations

import datetime as dt
import math
import re
from pathlib import Path
from typing import Any

from . import DATA_DIR, __version__
from .feedback import git_commit, replace_record
from .icons import ALL as KINDS
from .imageio import read_jsonl

INFO_BOXES_FILE = DATA_DIR / "info-boxes.jsonl"
Box = list[float]  # x0, y0, x1, y1 as shares of the card
KEY = re.compile(rf"layout|border|{'|'.join(KINDS)}|stamp(:[1-9]\d?)?|text:[a-z][a-z ]{{0,39}}")
OUTSIDE = 0.1  # share of the card that a box may reach over its edge
WIDTH = 600  # px of the card's width in which differences are given


def boxes(record: dict[str, Any], ratio: float) -> dict[str, Box]:
    """The places in `CardInfo.record` by the names that the page gives them (`originals` in src/web/info/edits.js).
    `ratio`: width by height of the picture."""
    out: dict[str, Box] = {}
    if record["layout"] and record["layout"]["window"]:
        out["layout"] = record["layout"]["window"]
    if border := record["border"]:
        w = border["width"]
        out["border"] = [w, w * ratio, 1 - w, 1 - w * ratio]
    out |= {kind: icon["box"] for kind, icon in record["icons"].items() if icon}
    # The place of a type, stage or rarity that was not recognised is among the texts.
    for kind in ("type", "stage", "rarity") if record["category"] in (None, "Pokemon") else ("rarity",):
        if kind not in out and kind in record["fields"]:
            out[kind] = record["fields"][kind]
    out |= {f"stamp:{i}" if i > 1 else "stamp": stamp["box"] for i, stamp in enumerate(record["stamps"], 1)}
    return out | {f"text:{name}": box for name, box in record["fields"].items() if name not in KINDS or name == "rule"}


def checked(found: Any) -> dict[str, Box]:
    """Boxes from a request; ValueError with a sentence if they are none."""
    if not isinstance(found, dict) or len(found) > 100:
        raise ValueError("boxes must be an object with at most 100 boxes")
    for key, box in found.items():
        if not KEY.fullmatch(key):
            raise ValueError(f"unknown box: {key[:40]}")
        if not (isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in box)):
            raise ValueError(f"{key}: a box is 4 finite numbers")
        if not (-OUTSIDE <= box[0] < box[2] <= 1 + OUTSIDE and -OUTSIDE <= box[1] < box[3] <= 1 + OUTSIDE):
            raise ValueError(f"{key}: a box is x0, y0, x1, y1 as shares of the card")
    return {key: [round(float(v), 5) for v in box] for key, box in found.items()}


def keep(sha256: str, name: str, size: tuple[int, int], right: dict[str, Box], recognised: dict[str, Box], path: Path = INFO_BOXES_FILE) -> dict[str, Any]:
    """Keep the boxes of a picture (width, height in `size`), in place of an earlier record of it, which goes to the history file."""
    record = {"sha256": sha256, "file": name, "size": list(size), "boxes": right,
              "recognised": {k: [round(v, 5) for v in b] for k, b in recognised.items()},
              "version": __version__, "commit": git_commit(), "saved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    replace_record(path, lambda r: r.get("sha256") == sha256, record)
    return record


def kept(sha256: str, path: Path = INFO_BOXES_FILE) -> dict[str, Any] | None:
    """The record of a picture, None if its boxes were not kept."""
    return next((r for r in read_jsonl(path) if r.get("sha256") == sha256), None)


def overlap(a: Box, b: Box) -> float:
    """Intersection over union."""
    both = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)


def compare(right: dict[str, Box], was: dict[str, Box], found: dict[str, Box], ratio: float) -> list[dict[str, Any]]:
    """Each kept or found box: its `key` and `state`, for found ones also `iou` and `px`, the largest difference of a side.

    `was`: recognised when the boxes were kept. States: `found`; `missing`: kept, but not found; `wrong`: found, although
    a person had removed it; `new`: found, but neither kept nor recognised then, which may be right.
    Stamps have no fixed order, so they are paired by their overlap; one that lies nowhere near is not the same.
    """
    pairs = {key: key for key in right if not key.startswith("stamp") and key in found}
    stamps = [(overlap(right[a], found[b]), a, b) for a in right for b in found if a.startswith("stamp") and b.startswith("stamp")]
    for share, a, b in sorted(stamps, reverse=True):
        if share > 0 and a not in pairs and b not in pairs.values():
            pairs[a] = b
    rows: list[dict[str, Any]] = []
    for key, box in right.items():
        if key not in pairs:
            rows.append({"key": key, "state": "missing"})
            continue
        other = found[pairs[key]]
        px = max(abs(a - b) * WIDTH / (ratio if i % 2 else 1) for i, (a, b) in enumerate(zip(box, other)))
        rows.append({"key": key, "state": "found", "iou": overlap(box, other), "px": px})
    for key in found.keys() - set(pairs.values()):
        if key.startswith("stamp"):
            removed = any(overlap(found[key], b) > 0 for k, b in was.items() if k.startswith("stamp"))
        else:
            removed = key in was
        rows.append({"key": key, "state": "wrong" if removed else "new"})
    return rows
