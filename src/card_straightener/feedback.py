from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def read_feedback(path: str | Path) -> list[dict[str, object]]:
    path = Path(path)
    if not path.is_file():
        return []

    feedback: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            feedback.append(item)
    return feedback


def append_feedback(
    path: str | Path,
    *,
    source: str,
    output: str,
    rating: int,
    category: str = "",
    notes: str = "",
    detector: str = "",
    analysis_hash: str = "",
    quad: list[list[float]] | None = None,
) -> dict[str, object]:
    if rating < 1 or rating > 5:
        raise ValueError("Rating must be between 1 and 5")

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "output": output,
        "rating": rating,
        "category": category,
        "notes": notes,
        "detector": detector,
        "analysis_hash": analysis_hash,
        "quad": quad or [],
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def summarize_feedback(path: str | Path) -> dict[str, object]:
    feedback = read_feedback(path)
    ratings = Counter(int(item["rating"]) for item in feedback if "rating" in item)
    categories = Counter(str(item["category"]) for item in feedback if item.get("category"))
    detectors = Counter(str(item["detector"]) for item in feedback if item.get("detector"))
    values = [int(item["rating"]) for item in feedback if "rating" in item]
    return {
        "count": len(feedback),
        "average_rating": sum(values) / len(values) if values else 0.0,
        "ratings": dict(sorted(ratings.items())),
        "categories": dict(categories),
        "detectors": dict(detectors),
    }
