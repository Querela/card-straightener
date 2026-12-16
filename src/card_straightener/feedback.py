"""Human feedback on extraction results, stored in git-tracked JSONL files.

* ``data/feedback.jsonl``: one verdict per line with a snapshot of the result it refers
  to (quad, warnings, key metrics, code version), so later runs can be compared with it.
* ``data/annotations.jsonl``: reference corners for real photos (benchmark ground truth).
  Corrected corners given with feedback are written here.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path
from typing import Any

from . import DATA_DIR, PROJECT_ROOT
from .imageio import append_jsonl, read_jsonl, to_jsonable

FEEDBACK_FILE = DATA_DIR / "feedback.jsonl"
ANNOTATIONS_FILE = DATA_DIR / "annotations.jsonl"
RATINGS = ("good", "ok", "bad")


def git_commit() -> str:
    try:
        rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT,
                             capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "src"], cwd=PROJECT_ROOT,
                               capture_output=True, text=True).stdout.strip()
        return (rev or "unknown") + ("+dirty" if dirty else "")
    except OSError:
        return "unknown"


def rel_path(path: str | Path) -> str:
    p = Path(path).resolve()
    try:
        return str(p.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def snapshot(record: dict[str, Any]) -> dict[str, Any]:
    """The parts of a result record worth keeping next to a verdict."""
    m = record.get("metrics", {})
    return {
        "quad": record.get("quad"),
        "detector": record.get("detector"),
        "warnings": [w["code"] for w in record.get("warnings", [])],
        "ratio": m.get("ratio"),
        "confidence": m.get("confidence"),
        "layout": (m.get("layout") or {}).get("layout"),
        "version": record.get("version"),
    }


def add_feedback(source: str | Path, rating: str, record: dict[str, Any], notes: str = "",
                 tags: list[str] | None = None, path: Path = FEEDBACK_FILE) -> dict[str, Any]:
    if rating not in RATINGS:
        raise ValueError(f"rating must be one of {RATINGS}")
    entry = {
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "source": rel_path(source),
        "rating": rating,
        "tags": tags or [],
        "notes": notes,
        "commit": git_commit(),
        "result": snapshot(record),
    }
    append_jsonl(path, entry)
    return entry


def upsert_annotation(source: str | Path, quad: list[list[float]], note: str = "",
                      path: Path = ANNOTATIONS_FILE, checked_by: str = "user feedback",
                      extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Replace (or add) the reference corners of an image, keeping comment lines.

    `extra` adds fields to the record (the web picker stores its edge points, pinned
    corners, the image's sha256 and a timestamp); readers that only need `quad` ignore them.
    """
    key = rel_path(source)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    out = [ln for ln in lines if not ln.strip() or ln.lstrip().startswith("#")
           or json.loads(ln).get("path") != key]
    record = {"path": key, "quad": quad, "checked_by": checked_by, "note": note} | (extra or {})
    out.append(json.dumps(record, ensure_ascii=False, default=to_jsonable))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return record


def load_feedback(path: Path = FEEDBACK_FILE) -> list[dict[str, Any]]:
    return read_jsonl(path)


def latest_by_source(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for e in entries:
        out[e["source"]] = e
    return out
