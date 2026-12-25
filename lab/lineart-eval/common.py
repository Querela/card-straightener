"""Shared by the comparison scripts of plan 30: the cards, the models and the classic line art steps.

This is the first draft of the steps; the kept ones move to src/card_straightener/lineart/.
Images are BGR uint8, line maps are uint8 0/1 at the working size, label maps are int32.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

from card_straightener import MODELS_DIR
from card_straightener.edge_model import edge_probability
from card_straightener.imageio import load_image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "lineart-eval"
SIDE = 1400  # long side of the art at the working size
FULL = (0.035, 0.03, 0.965, 0.97)
# name -> art window by hand (x0, y0, x1, y1 as shares of the card), so the lines are judged apart from the window detection
CARDS = {
    "2M6P_Classic_EN_6-2x": (0.093, 0.107, 0.913, 0.465),   # drawn outlines, black shadows
    "2M6P_Classic_EN_12-2x": (0.083, 0.099, 0.925, 0.472),  # coloured outlines, the art leaves the window
    "2M6P_Classic_EN_21-2x": FULL,                          # trainer, full art, drawn outlines
    "2M6P_Classic_EN_3-2x": (0.093, 0.107, 0.913, 0.465),   # painted, busy grass
    "2M6P_EN_151-2x": FULL,                                 # airbrushed subject on a dense pattern
    "SM8_EN_206": FULL,                                     # 245 px, flat background
    "SM9_EN_53": FULL,                                      # 245 px, the user's reference
    "SVP_EN_75": FULL,                                      # 245 px, painting with a person
    "EX6_EN_63": (0.09, 0.105, 0.91, 0.462),                # 245 px, old layout
    "SWSH9_EN_TG17": FULL,                                  # 245 px, Pokémon and trainer
}


def art(name: str) -> np.ndarray:
    """The art of a card at its own resolution; transparent corners become white."""
    im = load_image(ROOT / "examples" / f"{name}.png")
    h, w = im.bgr.shape[:2]
    x0, y0, x1, y1 = CARDS[name]
    return im.bgr[round(y0 * h):round(y1 * h), round(x0 * w):round(x1 * w)].copy()


def enlarge(img: np.ndarray, side: int = SIDE) -> np.ndarray:
    s = side / max(img.shape[:2])
    return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4 if s > 1 else cv2.INTER_AREA)


# ---------------------------------------------------------------------------- models

_sessions: dict[str, ort.InferenceSession] = {}


def session(name: str) -> ort.InferenceSession:
    if name not in _sessions:
        so = ort.SessionOptions()
        so.log_severity_level = 3
        so.enable_cpu_mem_arena = so.enable_mem_pattern = False  # returns memory between runs (5 GB computer)
        _sessions[name] = ort.InferenceSession(str(MODELS_DIR / "lineart" / name), so, providers=["CPUExecutionProvider"])
    return _sessions[name]


def run(name: str, x: np.ndarray) -> np.ndarray:
    s = session(name)
    return s.run(None, {s.get_inputs()[0].name: x.astype(np.float32)})[0]


def padded(img: np.ndarray, m: int) -> np.ndarray:
    h, w = img.shape[:2]
    return cv2.copyMakeBorder(img, 0, -h % m, 0, -w % m, cv2.BORDER_REPLICATE)


def informative(img: np.ndarray, style: str) -> np.ndarray:
    """Line strength 0..1 of Informative Drawings."""
    h, w = img.shape[:2]
    x = padded(img, 8)[..., ::-1].transpose(2, 0, 1)[None] / 255.0
    return 1 - run(f"informative-{style}.onnx", x)[0, 0, :h, :w]


def manga(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    x = padded(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 16)[None, None]
    return 1 - run("manga-line-fp16.onnx", x)[0, 0, :h, :w] / 255.0


def teed(img: np.ndarray) -> np.ndarray:
    return np.clip((edge_probability(img) - 0.44) / 0.56, 0, 1)


def upscale4(img: np.ndarray, tile: int = 256, overlap: int = 16) -> np.ndarray:
    """Real-ESRGAN animevideov3 (x4) in overlapping tiles of the model's fixed input size."""
    h, w = img.shape[:2]
    p = overlap
    src = cv2.copyMakeBorder(img, p, p + tile, p, p + tile, cv2.BORDER_REPLICATE)
    out = np.zeros((h * 4, w * 4, 3), np.uint8)
    step = tile - 2 * p
    for y in range(0, h, step):
        for x in range(0, w, step):
            t = src[y:y + tile, x:x + tile][..., ::-1].transpose(2, 0, 1)[None] / 255.0
            r = np.clip(run("animevideov3-256.onnx", t)[0].transpose(1, 2, 0)[..., ::-1] * 255 + 0.5, 0, 255).astype(np.uint8)
            r = r[p * 4:-p * 4, p * 4:-p * 4]
            hh, ww = min(step, h - y) * 4, min(step, w - x) * 4
            out[y * 4:y * 4 + hh, x * 4:x * 4 + ww] = r[:hh, :ww]
    return out


# ---------------------------------------------------------------------------- classic steps

# weights of the 8 neighbours (clockwise from the top), so filter2D gives a code 0..255 per pixel
NEIGHBOURS = np.array([[128, 1, 2], [64, 0, 4], [32, 16, 8]], np.float32)


def _thin_table(step: int) -> np.ndarray:
    t = np.zeros(256, np.uint8)
    for code in range(256):
        p = [(code >> i) & 1 for i in range(8)]
        n, e, s, w = p[0], p[2], p[4], p[6]
        turns = sum(p[i] == 0 and p[(i + 1) % 8] == 1 for i in range(8))
        side = (n * e * s == 0 and e * s * w == 0) if step == 0 else (n * e * w == 0 and n * s * w == 0)
        t[code] = 2 <= sum(p) <= 6 and turns == 1 and side
    return t


THIN = [_thin_table(0), _thin_table(1)]


def thin(mask: np.ndarray) -> np.ndarray:
    """Zhang-Suen thinning to 1 px lines."""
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


def drop_short(lines: np.ndarray, length: int) -> np.ndarray:
    n, lab, stats, _ = cv2.connectedComponentsWithStats(lines, connectivity=8)
    keep = (stats[:, cv2.CC_STAT_AREA] >= length).astype(np.uint8)
    keep[0] = 0
    return keep[lab]


def ink_strength(img: np.ndarray, width: int = 13) -> np.ndarray:
    """Dark drawn lines up to about `width` px wide: how much darker than both sides (0..1)."""
    light = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[..., 0], (0, 0), 1)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (width, width))
    return cv2.morphologyEx(light, cv2.MORPH_BLACKHAT, k).astype(np.float32) / 255


def flatten(img: np.ndarray, colors: int = 14, smooth: int = 4, min_area: int = 500) -> tuple[np.ndarray, np.ndarray]:
    """(area number per pixel, flat picture): bilateral filter, k-means in Lab, small areas merged."""
    b = img
    for _ in range(smooth):
        b = cv2.bilateralFilter(b, 9, 35, 7)
    lab = cv2.cvtColor(b, cv2.COLOR_BGR2LAB)
    sample = lab[::4, ::4].reshape(-1, 3).astype(np.float32)
    cv2.setRNGSeed(1)
    _, _, centers = cv2.kmeans(sample, colors, None, (3, 30, 0.5), 2, cv2.KMEANS_PP_CENTERS)
    grid = np.stack(np.meshgrid(*[np.arange(32) * 8 + 4] * 3, indexing="ij"), -1).reshape(-1, 3).astype(np.float32)
    cube = ((grid[:, None] - centers[None]) ** 2).sum(-1).argmin(1).astype(np.uint8)
    q = (lab >> 3).astype(np.int32)
    label = cube[(q[..., 0] << 10) | (q[..., 1] << 5) | q[..., 2]]
    label = cv2.medianBlur(label, 9)
    areas = merge_small(label, lab, min_area)
    flat = np.stack([np.bincount(areas.ravel(), img[..., c].ravel()) for c in range(3)], 1) / np.bincount(areas.ravel())[:, None]
    return areas, flat[areas].astype(np.uint8)


def merge_small(label: np.ndarray, lab: np.ndarray, min_area: int) -> np.ndarray:
    """Connected areas of one label; those below `min_area` px join the neighbour with the longest shared border."""
    ids, n = np.zeros(label.shape, np.int32), 0
    for k in np.unique(label):
        c, cc = cv2.connectedComponents((label == k).astype(np.uint8), connectivity=4)
        ids[cc > 0] = cc[cc > 0] + n - 1
        n += c - 1
    size = np.bincount(ids.ravel(), minlength=n).astype(np.int64)

    # Shared border length of every pair of neighbouring areas.
    pairs = np.concatenate([np.stack([ids[:, 1:].ravel(), ids[:, :-1].ravel()]), np.stack([ids[1:].ravel(), ids[:-1].ravel()])], 1)
    pairs = np.sort(pairs[:, pairs[0] != pairs[1]], axis=0)
    codes, counts = np.unique(pairs[0].astype(np.int64) * n + pairs[1], return_counts=True)
    border: list[dict[int, int]] = [{} for _ in range(n)]
    for code, c in zip(codes.tolist(), counts.tolist()):
        a, b = divmod(code, n)
        border[a][b] = border[b][a] = c

    # Smallest first: an area that grew past the limit by merging stays.
    target = np.arange(n)
    for a in np.argsort(size, kind="stable").tolist():
        if size[a] >= min_area or not border[a]:
            continue
        b = max(border[a], key=lambda x: border[a][x])
        target[a] = b
        size[b] += size[a]
        for x, c in border[a].items():
            del border[x][a]
            if x != b:
                border[b][x] = border[x][b] = border[b].get(x, 0) + c
        border[a] = {}
    while True:
        nxt = target[target]
        if np.array_equal(nxt, target):
            break
        target = nxt
    return np.unique(target[ids], return_inverse=True)[1].reshape(ids.shape).astype(np.int32)


def borders(areas: np.ndarray) -> np.ndarray:
    """Border lines between areas, 1 px."""
    m = np.zeros(areas.shape, np.uint8)
    m[:, 1:] |= areas[:, 1:] != areas[:, :-1]
    m[1:] |= areas[1:] != areas[:-1]
    return thin(m)


def join(sources: list[np.ndarray], near: int = 11) -> np.ndarray:
    """All line maps in order of priority; a later line within `near` px of an earlier one is dropped (no double lines)."""
    out = sources[0].copy()
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (near, near))
    for s in sources[1:]:
        out |= drop_short(s & (1 - cv2.dilate(out, k)), 25)
    return out


def draw(lines: np.ndarray, width: int = 3) -> np.ndarray:
    """Black lines on white."""
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (width, width))
    return cv2.GaussianBlur(255 - 255 * cv2.dilate(lines, k), (0, 0), 0.7)


def sheet(rows: list[list[tuple[str, np.ndarray]]], path: Path, height: int = 520) -> None:
    """Rows of (title, picture), each `height` px high."""
    out = []
    for row in rows:
        cells = []
        for title, img in row:
            img = img if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
            s = height / img.shape[0]
            img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            head = np.full((26, img.shape[1], 3), 40, np.uint8)
            cv2.putText(head, title, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            cells += [np.vstack([head, img]), np.full((height + 26, 6, 3), 40, np.uint8)]
        out.append(np.hstack(cells))
    w = max(r.shape[1] for r in out)
    out = [cv2.copyMakeBorder(r, 0, 6, 0, w - r.shape[1], cv2.BORDER_CONSTANT, value=(40, 40, 40)) for r in out]
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.vstack(out), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print("wrote", path.relative_to(ROOT), flush=True)
