"""Human feedback on extraction results, stored in git-tracked JSONL files.

* ``data/feedback.jsonl``: one verdict per line with a snapshot of the result it refers
  to (quad, warnings, key metrics, code version), so later runs can be compared with it.
* ``data/annotations.jsonl``: reference corners for real photos (benchmark ground truth).
  Corrected corners given with feedback are written here. A photo can have several cards
  (plan 22): each record has a `card` id local to the photo (1, 2, ... in saving order; a record
  without one is card 1). Replaced and removed records go to ``annotations.history.jsonl``.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import DATA_DIR, PROJECT_ROOT
from .imageio import append_jsonl, read_jsonl, to_jsonable

FEEDBACK_FILE = DATA_DIR / "feedback.jsonl"
ANNOTATIONS_FILE = DATA_DIR / "annotations.jsonl"
RATINGS = ("good", "ok", "bad")

# Held while an annotations file is read, changed and written (the picker's bridge answers requests in
# threads). Re-entrant, so a caller can check the file and change it in one step. Threads of one process only.
ANNOTATIONS_LOCK = threading.RLock()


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


def card_of(row: dict[str, Any]) -> int:
    """The card id of an annotation record (plan 22): 1 when it has none (records before plan 22)."""
    c = row.get("card", 1)
    return int(c) if isinstance(c, (int, float)) and not isinstance(c, bool) and c >= 1 else 1


def history_path(path: Path) -> Path:
    """Where replaced and removed records of an annotations file go: annotations.history.jsonl."""
    return path.with_name(f"{path.stem}.history.jsonl")


def annotations_of(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """The records of one photo (its `path` key), by card id."""
    return sorted((r for r in rows if r.get("path") == key), key=card_of)


def _read_lines(path: Path) -> list[tuple[str, dict[str, Any] | None]]:
    """The file's lines with their record (None for comments and blank lines)."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return [(ln, None if not ln.strip() or ln.lstrip().startswith("#") else json.loads(ln)) for ln in lines]


def _write_lines(path: Path, lines: list[str]) -> None:
    """Replace the file in one step (a temporary file next to it, then a rename): a reader, or an
    interrupted write, never sees half a file."""
    path = path.resolve()  # a symlink stays one
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".part")
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        if path.exists():
            shutil.copymode(path, tmp)
        else:
            tmp.chmod(0o644)  # mkstemp gives 0600
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _to_history(path: Path, records: list[dict[str, Any]], reason: str) -> None:
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for r in records:
        append_jsonl(history_path(path), r | {"replaced_at": now, "reason": reason})


def replace_record(path: Path, same: Callable[[dict[str, Any]], bool], record: dict[str, Any]) -> None:
    """Write `record` in place of the first one that is `same`, or at the end, keeping comment lines and the order of the
    file. The replaced records go to the history file."""
    with ANNOTATIONS_LOCK:
        text = json.dumps(record, ensure_ascii=False, default=to_jsonable)
        out, old = [], []
        for ln, r in _read_lines(path):
            if r is None or not same(r):
                out.append(ln)
                continue
            if not old:  # duplicates are dropped
                out.append(text)
            old.append(r)
        if not old:
            out.append(text)
        _to_history(path, old, "replaced")
        _write_lines(path, out)


def upsert_annotation(source: str | Path, quad: list[list[float]], note: str = "",
                      path: Path = ANNOTATIONS_FILE, checked_by: str = "user feedback",
                      extra: dict[str, Any] | None = None, card: int | None = 1) -> dict[str, Any]:
    """Replace card `card` of an image (or add it), or add a new card (`card=None`), keeping
    comment lines and the order of the file. The replaced record goes to the history file.

    A new card gets the next id of the photo, counting the history too, so an id is never
    reused after a removal. `extra` adds fields to the record (the web picker stores its edge
    points, pinned corners, the image's sha256 and a timestamp); readers that only need `quad`
    ignore them.
    """
    with ANNOTATIONS_LOCK:
        key = rel_path(source)
        if card is None:
            seen = [card_of(r) for _, r in _read_lines(path) if r is not None and r.get("path") == key]
            seen += [card_of(r) for r in read_jsonl(history_path(path)) if r.get("path") == key]
            card = max(seen, default=0) + 1
        record = {"path": key, "card": card, "quad": quad, "checked_by": checked_by, "note": note} | (extra or {})
        replace_record(path, lambda r: r.get("path") == key and card_of(r) == card, record)
        return record


def remove_annotation(source: str | Path, card: int, path: Path = ANNOTATIONS_FILE) -> dict[str, Any] | None:
    """Remove card `card` of an image; the record goes to the history file. None if there was none."""
    with ANNOTATIONS_LOCK:
        key = rel_path(source)
        lines = _read_lines(path)
        gone = [r for _, r in lines if r is not None and r.get("path") == key and card_of(r) == card]
        if not gone:
            return None
        _to_history(path, gone, "removed")
        _write_lines(path, [ln for ln, r in lines if not (r is not None and r.get("path") == key and card_of(r) == card)])
        return gone[0]


def load_feedback(path: Path = FEEDBACK_FILE) -> list[dict[str, Any]]:
    return read_jsonl(path)


def latest_by_source(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for e in entries:
        out[e["source"]] = e
    return out
