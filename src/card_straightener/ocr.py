from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np


def title_region(image: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    # Pokemon names occupy the upper band; this avoids OCRing attacks and flavor text.
    return image[
        int(height * 0.075) : int(height * 0.205),
        int(width * 0.08) : int(width * 0.88),
    ]


def extract_title_metadata(path: str | Path, reader: Any) -> dict[str, object]:
    path = Path(path)
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not read image: {path}")

    crop = title_region(image)
    upscale = max(1, 1600 // max(1, crop.shape[1]))
    if upscale > 1:
        crop = cv2.resize(crop, None, fx=upscale, fy=upscale, interpolation=cv2.INTER_CUBIC)

    detections = reader.readtext(crop, detail=1, paragraph=False)
    candidates: list[tuple[str, float, float]] = []
    for _, text, confidence in detections:
        cleaned = " ".join(text.strip().split())
        if cleaned:
            candidates.append((cleaned, float(confidence), float(len(cleaned))))

    if candidates:
        title, confidence, _ = max(candidates, key=lambda item: (item[1], item[2]))
    else:
        title = ""
        confidence = 0.0

    return {
        "source": str(path),
        "title": title,
        "confidence": confidence,
        "title_region": [0.075, 0.205, 0.08, 0.88],
        "ocr_engine": "easyocr",
    }
