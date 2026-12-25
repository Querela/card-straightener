"""Lines of a picture. Every source is a map of line strength (float32, 0..1, about 0.3 for a clear
line); the detail settings say which strength is drawn. Line maps are uint8 0/1 with 1 px lines."""

from __future__ import annotations

import cv2
import numpy as np

from .. import edge_model, models

EDGE_FLOOR = 0.44  # TEED's output never goes below this (see edge_model.edge_probability)
EDGE_GAIN = 0.75
CLEAR_CHANGE = 24  # Lab units over the width of the blur: a clear outline
DRAWING_GAIN = 1.9
INK_GAIN = 1.7
BORDER_GAIN = 1 / 66  # a colour difference of 20 in Lab is a clear line

# detail 0, 50, 100 -> (strength that starts a line, strength that continues it, shortest line in px),
# chosen by eye (lab/lineart-eval/mix.py, `card-straightener lineart --grid`)
SUBJECT = ((0.55, 0.30, 50), (0.30, 0.14, 30), (0.20, 0.09, 20))
BACKGROUND = ((0.75, 0.45, 160), (0.55, 0.28, 80), (0.30, 0.14, 30))


def ellipse(size: float) -> np.ndarray:
    n = max(1, round(size))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))


# ---------------------------------------------------------------------------- sources


def edge_strength(img: np.ndarray, blur: float) -> np.ndarray:
    """Learned edges (TEED), weighted by how strong the change of colour is when the picture is
    blurred by `blur` px. TEED alone says "edge" with nearly the same value for an outline and for
    texture, so the detail setting would have nothing to choose by. ModelFailed if the model cannot run."""
    p = np.clip((edge_model.edge_probability(img) - EDGE_FLOOR) / (1 - EDGE_FLOOR), 0, 1)
    lab = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32), (0, 0), blur)
    dx, dy = (cv2.Sobel(lab, cv2.CV_32F, *d, ksize=3, scale=1 / 8) for d in ((1, 0), (0, 1)))
    change = np.sqrt((dx * dx + dy * dy).sum(2)) * blur
    return p * np.clip(np.sqrt(change / CLEAR_CHANGE), 0.3, 1.3) * EDGE_GAIN


def drawing_strength(img: np.ndarray) -> np.ndarray:
    """Lines of a learned illustrator (Informative Drawings, anime style). ModelFailed if the model cannot run."""
    h, w = img.shape[:2]
    x = cv2.copyMakeBorder(img, 0, -h % 8, 0, -w % 8, cv2.BORDER_REPLICATE)[..., ::-1].transpose(2, 0, 1)[None]
    return (1 - models.run("drawing", 0, x.astype(np.float32) / 255)[0, 0, :h, :w]) * DRAWING_GAIN


def ink_strength(img: np.ndarray, width: float) -> np.ndarray:
    """Dark drawn lines up to about `width` px: how much darker than both sides. A source of its own,
    because an edge detector marks both sides of a drawn line, which gives double lines."""
    light = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[..., 0], (0, 0), 1)
    return cv2.morphologyEx(light, cv2.MORPH_BLACKHAT, ellipse(width)).astype(np.float32) / 255 * INK_GAIN


def border_strength(areas: np.ndarray, flat: np.ndarray) -> np.ndarray:
    """Borders between flat areas, as strong as the difference of the two colours."""
    lab = cv2.cvtColor(flat, cv2.COLOR_BGR2LAB).astype(np.float32)
    out = np.zeros(areas.shape, np.float32)
    out[:, 1:] = np.linalg.norm(lab[:, 1:] - lab[:, :-1], axis=2) * (areas[:, 1:] != areas[:, :-1])
    out[1:] = np.maximum(out[1:], np.linalg.norm(lab[1:] - lab[:-1], axis=2) * (areas[1:] != areas[:-1]))
    return np.minimum(out * BORDER_GAIN, 1)


# ---------------------------------------------------------------------------- from strength to lines

# weights of the 8 neighbours (clockwise from the top), so filter2D gives a code 0..255 per pixel
NEIGHBOURS = np.array([[128, 1, 2], [64, 0, 4], [32, 16, 8]], np.float32)


def _thin_table(second: bool) -> np.ndarray:
    """Zhang-Suen: which neighbour codes let a pixel go in the first or second half of a round."""
    t = np.zeros(256, np.uint8)
    for code in range(256):
        p = [(code >> i) & 1 for i in range(8)]
        n, e, s, w = p[0], p[2], p[4], p[6]
        turns = sum(p[i] == 0 and p[(i + 1) % 8] == 1 for i in range(8))
        side = (n * e * w == 0 and n * s * w == 0) if second else (n * e * s == 0 and e * s * w == 0)
        t[code] = 2 <= sum(p) <= 6 and turns == 1 and side
    return t


THIN = (_thin_table(False), _thin_table(True))


def thin(mask: np.ndarray) -> np.ndarray:
    """Zhang-Suen thinning to 1 px lines (OpenCV has it only in the contrib module ximgproc)."""
    m = np.pad((mask > 0).astype(np.uint8), 1)
    while True:
        before = m
        for table in THIN:
            m = m - (cv2.LUT(cv2.filter2D(m, cv2.CV_8U, NEIGHBOURS, borderType=cv2.BORDER_CONSTANT), table) & m)
        if np.array_equal(before, m):
            return m[1:-1, 1:-1]


def hysteresis(strength: np.ndarray, high: float, low: float) -> np.ndarray:
    """Pixels above `low` in a connected piece that reaches `high`."""
    n, lab = cv2.connectedComponents((strength > low).astype(np.uint8), connectivity=8)
    keep = np.zeros(n, np.uint8)
    keep[np.unique(lab[strength > high])] = 1
    keep[0] = 0
    return keep[lab]


def drop_short(lines: np.ndarray, length: float) -> np.ndarray:
    n, lab, stats, _ = cv2.connectedComponentsWithStats(lines, connectivity=8)
    keep = (stats[:, cv2.CC_STAT_AREA] >= length).astype(np.uint8)
    keep[0] = 0
    return keep[lab]


def levels(table: tuple[tuple[float, float, float], ...], detail: float) -> tuple[float, float, float]:
    """The values for a detail between 0 and 100; in equal ratios, as strength is seen that way."""
    out = [np.exp(np.interp(detail, (0, 50, 100), np.log(column))) for column in zip(*table)]
    return float(out[0]), float(out[1]), float(out[2])


def trace(strength: np.ndarray, table: tuple[tuple[float, float, float], ...], detail: float, shortest: float) -> np.ndarray:
    """The lines of one source at one detail; `shortest` scales the shortest line."""
    high, low, length = levels(table, detail)
    return drop_short(thin(hysteresis(strength, high, low)), length * shortest)


def join(sources: list[np.ndarray], near: float, shortest: float) -> np.ndarray:
    """All line maps by priority: a later line within `near` px of an earlier one is the same line
    seen twice and is left out; so are leftovers below `shortest` px."""
    out = sources[0].copy()
    for s in sources[1:]:
        out |= drop_short(s & (1 - cv2.dilate(out, ellipse(near))), shortest)
    return out


def close_gaps(lines: np.ndarray, reach: float) -> np.ndarray:
    """Join each loose line end to the nearest other line within `reach` px, so areas close."""
    r = round(reach)
    if r < 2:
        return lines
    out = lines.copy()
    count = cv2.filter2D(lines, cv2.CV_8U, np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], np.float32), borderType=cv2.BORDER_CONSTANT)
    for y, x in np.argwhere((lines > 0) & (count == 1)):
        y0, x0 = max(0, y - r), max(0, x - r)
        part = lines[y0:y + r + 1, x0:x + r + 1]
        _, lab = cv2.connectedComponents(part, connectivity=8)
        other = np.argwhere((part > 0) & (lab != lab[y - y0, x - x0]))
        if not len(other):
            continue
        d = ((other - (y - y0, x - x0)) ** 2).sum(1)
        if d.min() <= r * r:
            yy, xx = other[d.argmin()]
            cv2.line(out, (int(x), int(y)), (int(xx + x0), int(yy + y0)), 1, 1)
    return out
