"""Card layout classification: does the rectified card look like a printed Pokemon card?

Printed cards (including most customs/proxies) carry many lines of text: name and HP at
the top, attacks, weakness/retreat bar, illustrator and set info. Painted or art-only
custom cards carry none. The PP-OCR text *detector* (no recognition needed) counts text
lines, which separates both groups cleanly on the example photos (0 vs. 10-33 lines).

Classes:

* ``standard``: many text lines including a title line in the top band,
* ``partial_text``: some text, but not the usual layout (customs, heavy glare, blur),
* ``art_only``: (almost) no printed text: painted / art-only custom card,
* ``unknown``: the optional OCR models are not installed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from . import models

DET_SIZE = (480, 672)  # width, height: multiples of 32 at the card ratio


@dataclass
class TextBox:
    x: float  # relative to card width/height, 0..1
    y: float
    w: float
    h: float


@dataclass
class Layout:
    label: str
    text_lines: int = 0
    title_lines: int = 0
    text_area: float = 0.0
    boxes: list[TextBox] = field(default_factory=list)

    def to_json(self) -> dict:
        return {"layout": self.label, "text_lines": self.text_lines, "title_lines": self.title_lines,
                "text_area": round(self.text_area, 4)}


def available() -> bool:
    return models.available("ocr")


def layout_input(card_bgr: np.ndarray) -> np.ndarray:
    """The text detector's input for a rectified card: float32 NCHW at DET_SIZE."""
    img = cv2.resize(card_bgr[..., :3], DET_SIZE, interpolation=cv2.INTER_AREA)
    x = (img.astype(np.float32) / 255.0 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    return x.transpose(2, 0, 1)[None].astype(np.float32)


def boxes_from_prob(prob: np.ndarray, threshold: float = 0.3) -> tuple[list[TextBox], float]:
    """Text line boxes (relative coordinates) and the text-covered area fraction from the
    detector's probability map (DET_SIZE)."""
    prob = np.asarray(prob, dtype=np.float32).reshape(DET_SIZE[1], DET_SIZE[0])
    mask = (prob > threshold).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    w, h = DET_SIZE
    boxes = []
    for i in range(1, n):
        x0, y0, bw, bh, area = stats[i]
        if area > 30 and bw > 1.5 * bh and bh > 4:  # line-shaped blobs only
            boxes.append(TextBox(x0 / w, y0 / h, bw / w, bh / h))
    return boxes, float(mask.mean())


def detect_text(card_bgr: np.ndarray, threshold: float = 0.3) -> tuple[list[TextBox], float]:
    """Text line boxes (relative coordinates) and the text-covered area fraction."""
    prob = models.run("ocr", 0, layout_input(card_bgr))[0, 0]
    return boxes_from_prob(prob, threshold)


def layout_from_prob(prob: np.ndarray) -> Layout:
    """The classification from the detector's probability map (the browser runs the model itself)."""
    return _classify(*boxes_from_prob(prob))


def _classify(boxes: list[TextBox], area: float) -> Layout:
    title = [b for b in boxes if b.y < 0.15]
    if len(boxes) <= 1:
        label = "art_only"
    elif len(boxes) >= 6 and title:
        label = "standard"
    else:
        label = "partial_text"
    return Layout(label, len(boxes), len(title), area, boxes)


def classify_layout(card_bgr: np.ndarray) -> Layout:
    """Raises `models.ModelFailed` if the model cannot run."""
    if not available():
        return Layout("unknown")
    return _classify(*detect_text(card_bgr))
