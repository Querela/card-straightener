"""Title / metadata OCR on rectified cards (RapidOCR with PP-OCR ONNX models from `.models/ocr`).

Strategy: OCR only the top band (name, HP, stage) and the bottom band (illustrator,
collector number). The title is the tallest word group in the top band that is not
a known label (BASIC, STAGE, HP, ...); suffixes like ex / GX / V / VMAX on the same
line are appended.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from .models import is_installed, model_path

LABELS = {"basic", "basig", "basis", "stage", "stage1", "stage2", "hp", "tagteam", "tag", "team", "evolves",
          "from", "ability", "trainer", "item", "supporter", "stadium", "energy", "restored", "mega"}
SUFFIXES = {"ex", "gx", "v", "vmax", "vstar", "lv.x", "break", "prime", "star", "δ"}
TOP_BAND, BOTTOM_BAND = 0.16, 0.12


@dataclass
class Word:
    text: str
    score: float
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def height(self) -> float:
        return self.y1 - self.y0


def make_engine():
    """RapidOCR using the project-local models (run card-straightener models ocr first)."""
    from rapidocr_onnxruntime import RapidOCR

    if not is_installed("ocr"):
        raise FileNotFoundError("OCR models missing: uv run card-straightener models ocr")
    return RapidOCR(det_model_path=str(model_path("ocr", 0)), rec_model_path=str(model_path("ocr", 1)),
                    cls_model_path=str(model_path("ocr", 2)))


def read_words(engine, img: np.ndarray, y_offset: int = 0) -> list[Word]:
    res, _ = engine(img)
    words = []
    for box, text, score in res or []:
        b = np.array(box, dtype=float)
        words.append(Word(" ".join(str(text).split()), float(score), b[:, 0].min(), b[:, 1].min() + y_offset,
                          b[:, 0].max(), b[:, 1].max() + y_offset))
    return words


def enhance(img: np.ndarray) -> np.ndarray:
    """Local contrast boost for holo/foil title bars."""
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2Lab)
    lab[..., 0] = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_Lab2BGR)


def is_label(text: str) -> bool:
    t = re.sub(r"[^a-z0-9.]", "", text.lower())
    return t in LABELS or t.isdigit() or len(t) < 2


def pick_title(words: list[Word], width: int) -> tuple[str, float]:
    cands = [w for w in words if not is_label(w.text) and w.text.lower() not in SUFFIXES
             and re.search(r"[A-Za-z]", w.text) and w.x0 < 0.8 * width and w.score > 0.5]
    if not cands:
        return "", 0.0
    title = max(cands, key=lambda w: w.height * (0.5 + w.score))
    parts = [title]
    # Append same-line suffix words (ex, GX, V, ...) right of the title.
    for w in sorted(words, key=lambda w: w.x0):
        same_line = abs((w.y0 + w.y1) / 2 - (title.y0 + title.y1) / 2) < 0.6 * title.height
        if w is not title and same_line and w.x0 > title.x1 - 5 and w.text.lower() in SUFFIXES:
            parts.append(w)
    return " ".join(p.text for p in parts), float(np.mean([p.score for p in parts]))


def parse_hp(words: list[Word], width: int) -> int | None:
    text = " ".join(w.text for w in words)
    def plausible(v: int) -> bool:  # HP is a multiple of 10 up to ~340
        return 10 <= v <= 400 and v % 10 == 0

    m = re.search(r"HP\s*(\d{2,3})", text, re.I)
    if m and plausible(int(m.group(1))):
        return int(m.group(1))
    nums = [w for w in words if re.fullmatch(r"\d{2,3}", w.text) and w.x0 > 0.6 * width and plausible(int(w.text))]
    return int(max(nums, key=lambda w: w.height).text) if nums else None


def parse_bottom(words: list[Word]) -> dict[str, Any]:
    text = " ".join(w.text for w in words)
    out: dict[str, Any] = {}
    if m := re.search(r"(\d{1,3})\s*/\s*(\d{1,3})", text):
        out["number"] = f"{int(m.group(1))}/{int(m.group(2))}"
    elif m := re.search(r"\b((?:SVP|SWSH|SMP?|SV|XY|BW)\s?\d{1,3}|[A-Z]{2,4}\s?\d{2,3})\b", text):
        out["number"] = m.group(1)
    for w in words:  # the illustrator is the rest of the OCR word that starts with "Illus."
        if m := re.match(r"[Il1|]l?lus\.?\s*(.+)", w.text):
            out["illustrator"] = m.group(1).strip()
            break
    return out


def extract_metadata(card_bgr: np.ndarray, engine, full_text: bool = False) -> dict[str, Any]:
    """OCR metadata of a rectified card image (BGR, portrait)."""
    h, w = card_bgr.shape[:2]
    scale = 750 / w
    img = cv2.resize(card_bgr[..., :3], (750, round(h * scale)), interpolation=cv2.INTER_CUBIC)
    h = img.shape[0]
    top_h, bot_y = int(h * TOP_BAND), int(h * (1 - BOTTOM_BAND))
    top = read_words(engine, img[:top_h])
    title, conf = pick_title(top, 750)
    if not title:  # foil title bars: retry with boosted local contrast
        top = read_words(engine, enhance(img[:top_h]))
        title, conf = pick_title(top, 750)
    bottom = read_words(engine, img[bot_y:], bot_y)
    meta: dict[str, Any] = {"title": title, "title_confidence": round(conf, 3), "hp": parse_hp(top, 750)}
    meta.update(parse_bottom(bottom))
    meta["top_text"] = [w.text for w in top]
    meta["bottom_text"] = [w.text for w in bottom]
    if full_text:
        meta["text"] = [w.text for w in read_words(engine, img)]
    return meta
