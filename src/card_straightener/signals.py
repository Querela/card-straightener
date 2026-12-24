"""Low-level detection signals computed on the working image.

Every signal is kept so the debug grid can show it:

* colour-aware gradients (Lab, strongest channel per pixel) and a Canny edge map built from them,
* LSD line segments, merged into long "major lines",
* a background colour model learnt from the image border -> foreground probability,
* a GrabCut segmentation seeded from that probability,
* contours and convex hulls of the edge and foreground masks.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from .geometry import angle_diff, line_angle

# Gradient magnitude (Lab units per pixel) that counts as a clearly visible edge.
EDGE_UNIT = 3.0
DEPTH_PLATEAU = 0.08  # depth step at a silhouette's boundary for it to count as an object


@dataclass
class MajorLine:
    """A long straight line supported by one or more collinear LSD segments."""

    line: np.ndarray  # homogeneous (a, b, c), unit normal
    p0: np.ndarray  # extent of the supporting segments along the line
    p1: np.ndarray
    support: float  # summed segment length (px)
    coverage: float  # length of the union of the segments projected on the line (px)
    source: str  # which image the segments came from ("gray", "fg")

    @property
    def angle(self) -> float:
        return line_angle(self.line)


@dataclass
class Signals:
    lab: np.ndarray  # float32 Lab of the working image
    gx: np.ndarray  # strongest-channel gradient, Lab units / px
    gy: np.ndarray
    mag: np.ndarray
    canny: np.ndarray  # uint8 0/255
    segments: np.ndarray  # (N, 4) x1 y1 x2 y2 from LSD (all sources)
    lines: list[MajorLine]
    bg_centers: np.ndarray  # Lab cluster centres of the border ring
    fg_prob: np.ndarray  # float32 0..1, probability of "not background"
    grabcut: np.ndarray  # uint8 0/255 foreground mask
    contours: list[dict] = field(default_factory=list)  # {"source", "contour", "hull"}
    depth: np.ndarray | None = None  # optional relative depth 0..1 (near = 1)
    depth_plateau: bool = False  # the depth map shows an object (else it is not used for scoring)

    @property
    def fields(self) -> np.ndarray:
        """gx, gy, fg_prob, L, a, b stacked (H, W, 6) for single-pass sampling (cached)."""
        if getattr(self, "_fields", None) is None:
            self._fields = np.dstack([self.gx, self.gy, self.fg_prob, self.lab]).astype(np.float32)
        return self._fields


# --------------------------------------------------------------------------- gradients

def lab_float(bgr: np.ndarray) -> np.ndarray:
    # Float input to cvtColor gives true Lab units (L 0..100), so EDGE_UNIT is a colour difference.
    return cv2.cvtColor(bgr.astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)


def color_gradients(lab: np.ndarray, sigma: float = 1.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per-pixel gradient of the Lab channel with the largest magnitude (units per px)."""
    blurred = cv2.GaussianBlur(lab, (0, 0), sigma)
    # The Scharr kernel's weights (3, 10, 3) over a 2 px difference sum to 32: divide to get units per px.
    gx = cv2.Scharr(blurred, cv2.CV_32F, 1, 0) / 32.0
    gy = cv2.Scharr(blurred, cv2.CV_32F, 0, 1) / 32.0
    mag2 = gx ** 2 + gy ** 2
    # Keep the channel with the strongest gradient per pixel (an edge may be a pure hue change).
    best = np.argmax(mag2, axis=2)[..., None]
    gx1 = np.take_along_axis(gx, best, 2)[..., 0]
    gy1 = np.take_along_axis(gy, best, 2)[..., 0]
    return gx1, gy1, np.sqrt(gx1 ** 2 + gy1 ** 2)


def canny_from_gradients(gx: np.ndarray, gy: np.ndarray, low: float = 1.2, high: float = 3.0) -> np.ndarray:
    """Canny with hysteresis on the colour gradients (thresholds in Lab units / px)."""
    s = 100.0  # cv2.Canny takes int16 derivatives: scale to keep two decimals
    dx = np.clip(gx * s, -32000, 32000).astype(np.int16)
    dy = np.clip(gy * s, -32000, 32000).astype(np.int16)
    return cv2.Canny(dx, dy, low * s, high * s, L2gradient=True)


# --------------------------------------------------------------------------- lines

def detect_segments(gray: np.ndarray, min_len: float) -> np.ndarray:
    lsd = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
    found = lsd.detect(gray)[0]
    if found is None:
        return np.zeros((0, 4), np.float32)
    seg = found.reshape(-1, 4)
    length = np.hypot(seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1])
    return seg[length >= min_len]


def merge_segments(segments: np.ndarray, diag: float, source: str,
                   max_angle: float = 2.0, max_dist_frac: float = 0.004) -> list[MajorLine]:
    """Greedy collinear clustering of segments (longest first) into major lines.

    Flow:
    1. Each segment joins the first cluster whose line it lies on (the line is then refitted), or
       starts a new one.
    2. Each cluster becomes a line with its extent, support (sum of the segment lengths) and
       coverage (length covered by segments, overlaps counted once).
    """
    if len(segments) == 0:
        return []

    # 1. Clusters, longest segment first.
    order = np.argsort(-np.hypot(segments[:, 2] - segments[:, 0], segments[:, 3] - segments[:, 1]))
    clusters: list[dict] = []
    max_dist = max(1.5, max_dist_frac * diag)
    for i in order:
        x1, y1, x2, y2 = segments[i].astype(np.float64)
        p, q = np.array([x1, y1]), np.array([x2, y2])
        seg_len = float(np.linalg.norm(q - p))
        # Line through both endpoints: cross product of the homogeneous points, scaled so that
        # line @ (x, y, 1) is the signed distance.
        seg_line = np.cross([x1, y1, 1.0], [x2, y2, 1.0])
        seg_line /= math.hypot(seg_line[0], seg_line[1])
        seg_angle = line_angle(seg_line)
        for c in clusters:
            if angle_diff(seg_angle, c["angle"]) > max_angle:
                continue
            l = c["line"]
            if abs(l @ [x1, y1, 1]) < max_dist and abs(l @ [x2, y2, 1]) < max_dist:  # both ends near the line
                c["pts"].extend([p, q])
                c["w"].extend([seg_len, seg_len])
                c["segs"].append((p, q))
                # Refit: total least squares over all endpoints, weighted by segment length. The
                # eigenvector of the smallest eigenvalue of the scatter matrix is the line normal.
                pts, w = np.array(c["pts"]), np.array(c["w"])
                mean = (pts * w[:, None]).sum(0) / w.sum()
                d = pts - mean
                _, evecs = np.linalg.eigh((d * w[:, None]).T @ d)
                n = evecs[:, 0]
                c["line"] = np.array([n[0], n[1], -n @ mean])  # c chosen so the line passes through the mean
                c["angle"] = line_angle(c["line"])
                break
        else:
            clusters.append({"line": seg_line, "angle": seg_angle, "pts": [p, q], "w": [seg_len, seg_len],
                             "segs": [(p, q)]})

    # 2. Clusters to lines.
    lines = []
    for c in clusters:
        l = c["line"]
        # 1D coordinates along the line: unit direction, and the line's point closest to (0, 0) as origin.
        direction = np.array([l[1], -l[0]])
        origin = -l[2] * l[:2]
        intervals = sorted(
            tuple(sorted(((a - origin) @ direction, (b - origin) @ direction))) for a, b in c["segs"]
        )

        # Length of the union of the (sorted) intervals: overlapping segments count once.
        coverage, cur_lo, cur_hi = 0.0, *intervals[0]
        for lo, hi in intervals[1:]:
            if lo > cur_hi:
                coverage += cur_hi - cur_lo
                cur_lo, cur_hi = lo, hi
            else:
                cur_hi = max(cur_hi, hi)
        coverage += cur_hi - cur_lo
        t0, t1 = intervals[0][0], max(i[1] for i in intervals)
        support = sum(float(np.linalg.norm(b - a)) for a, b in c["segs"])
        lines.append(MajorLine(l, origin + t0 * direction, origin + t1 * direction, support, coverage, source))
    lines.sort(key=lambda m: -m.coverage)
    return lines


# --------------------------------------------------------------------------- background model

def border_ring_mask(shape: tuple[int, int], frac: float = 0.03) -> np.ndarray:
    h, w = shape
    r = max(2, int(round(frac * min(h, w))))
    m = np.zeros((h, w), bool)
    m[:r, :] = m[-r:, :] = True
    m[:, :r] = m[:, -r:] = True
    return m


def background_probability(lab: np.ndarray, k: int = 5, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Learn background colours from the image border and score every pixel.

    Most photos show the card with some background around it, so the outer ring is a
    good background sample. Returns (fg_prob, centers): fg_prob is high where the colour
    is far from every border cluster.
    """
    h, w = lab.shape[:2]
    weights = np.array([0.5, 1.0, 1.0], np.float32)  # damp lightness so shading counts less
    feat = lab.reshape(-1, 3) * weights
    ring = border_ring_mask((h, w)).reshape(-1)
    samples = feat[ring]
    rng = np.random.default_rng(seed)
    if len(samples) > 20000:
        samples = samples[rng.choice(len(samples), 20000, replace=False)]
    k = min(k, len(samples))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    cv2.setRNGSeed(seed)
    _, labels, centers = cv2.kmeans(samples.astype(np.float32), k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    labels = labels.ravel()
    # Drop rare clusters: a card cut off by the frame must not become "background".
    share = np.bincount(labels, minlength=k) / len(labels)
    keep = share >= 0.04
    centers = centers[keep]
    d_samples = np.linalg.norm(samples[:, None, :] - centers[None], axis=2).min(1)
    spread = float(np.percentile(d_samples, 90))
    dist = np.full(feat.shape[0], np.inf, np.float32)
    for c in centers:
        dist = np.minimum(dist, np.linalg.norm(feat - c, axis=1))
    # Logistic in the distance to the nearest background colour: 0.5 at twice the background's
    # own spread (90th percentile of its samples), rising over `width`.
    t0, width = max(2.0 * spread, 8.0), max(0.4 * spread, 3.0)
    prob = 1.0 / (1.0 + np.exp(-(dist - t0) / width))
    prob = cv2.GaussianBlur(prob.reshape(h, w).astype(np.float32), (0, 0), 1.5)
    return prob, centers / weights  # centres back in plain Lab


def grabcut_mask(bgr: np.ndarray, fg_prob: np.ndarray, max_side: int = 420, iters: int = 4) -> np.ndarray:
    """GrabCut seeded with the border ring as background and confident fg_prob as foreground."""
    h, w = bgr.shape[:2]
    s = min(1.0, max_side / max(h, w))
    small = cv2.resize(bgr, (max(1, round(w * s)), max(1, round(h * s))), interpolation=cv2.INTER_AREA)
    prob = cv2.resize(fg_prob, small.shape[1::-1], interpolation=cv2.INTER_AREA)
    mask = np.full(small.shape[:2], cv2.GC_PR_BGD, np.uint8)
    mask[prob > 0.7] = cv2.GC_PR_FGD
    if not (mask == cv2.GC_PR_FGD).any():
        sh, sw = mask.shape
        mask[sh // 4: 3 * sh // 4, sw // 4: 3 * sw // 4] = cv2.GC_PR_FGD
    mask[border_ring_mask(mask.shape, 0.02)] = cv2.GC_BGD
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(small, mask, None, bgd, fgd, iters, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return (fg_prob > 0.5).astype(np.uint8) * 255
    fg = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8) * 255
    fg = cv2.resize(fg, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.where(fg > 127, 255, 0).astype(np.uint8)


# --------------------------------------------------------------------------- contours

def large_contours(mask: np.ndarray, source: str, min_area_frac: float = 0.03, limit: int = 4) -> list[dict]:
    """External contours above a size threshold, with their convex hulls."""
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area_min = min_area_frac * mask.shape[0] * mask.shape[1]
    out = []
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:limit]:
        if cv2.contourArea(c) < area_min:
            break
        out.append({"source": source, "contour": c.reshape(-1, 2).astype(np.float64),
                    "hull": cv2.convexHull(c).reshape(-1, 2).astype(np.float64)})
    return out


def depth_levels(depth: np.ndarray, k: int = 4) -> list[float]:
    """Posterize thresholds: Otsu plus the midpoints between k-means depth levels."""
    u8 = (np.clip(depth, 0, 1) * 255).astype(np.uint8)
    otsu, _ = cv2.threshold(u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    small = cv2.resize(depth, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA).reshape(-1, 1).astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1e-3)
    cv2.setRNGSeed(0)
    _, _, centers = cv2.kmeans(small, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    c = np.sort(centers.ravel())
    levels = [otsu / 255.0] + list((c[:-1] + c[1:]) / 2)  # thresholds between neighbouring k-means levels
    return sorted({round(float(x), 3) for x in levels})


def depth_contours(depth: np.ndarray) -> list[dict]:
    """Silhouettes of the posterized depth map: a card stands out as a flat near plateau,
    even where its colour matches the background (dark border on a dark table)."""
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    k = max(5, round(0.02 * max(depth.shape)))
    ring_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))
    out = []
    for j, level in enumerate(depth_levels(depth)):
        mask = cv2.morphologyEx(((depth > level) * 255).astype(np.uint8), cv2.MORPH_OPEN, kernel)
        for item in large_contours(mask, f"depth{j}", min_area_frac=0.05, limit=2):
            # Keep plateaus only: a threshold through a smooth slope (a table receding from
            # the camera) also gives a large region, but without a step at its boundary.
            region = np.zeros_like(mask)
            cv2.drawContours(region, [item["contour"].astype(np.int32)], -1, 255, -1)
            inner = cv2.erode(region, ring_kernel) > 0
            outer = (cv2.dilate(region, ring_kernel) > 0) & (region == 0)
            if inner.any() and outer.any():
                # Median depth in a band just inside the boundary vs. a band just outside it.
                near_in = float(np.median(depth[(cv2.dilate(inner.astype(np.uint8), ring_kernel) > 0) & ~inner & (region > 0)]))
                near_out = float(np.median(depth[outer]))
                if near_in - near_out >= DEPTH_PLATEAU:
                    out.append(item)
    return out


def compute_signals(work_bgr: np.ndarray, depth: np.ndarray | None = None) -> Signals:
    """Run every signal on the working image (depth: optional relative depth, same size)."""
    h, w = work_bgr.shape[:2]
    diag = math.hypot(w, h)
    lab = lab_float(work_bgr)
    gx, gy, mag = color_gradients(lab)
    canny = canny_from_gradients(gx, gy)

    fg_prob, centers = background_probability(lab)
    grab = grabcut_mask(work_bgr, fg_prob)

    # Line segments from the grey image and from the foreground probability (whose
    # boundary is the card outline when the background is uniform).
    gray = cv2.GaussianBlur(cv2.cvtColor(work_bgr, cv2.COLOR_BGR2GRAY), (0, 0), 1.0)
    min_len = 0.025 * diag
    seg_gray = detect_segments(gray, min_len)
    seg_fg = detect_segments((fg_prob * 255).astype(np.uint8), min_len)
    lines = merge_segments(seg_gray, diag, "gray") + merge_segments(seg_fg, diag, "fg")
    lines.sort(key=lambda m: -m.coverage)
    segments = np.vstack([seg_gray, seg_fg]) if len(seg_fg) else seg_gray

    closed = cv2.morphologyEx(canny, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    contours = (large_contours(closed, "edges")
                + large_contours(grab, "grabcut")
                + large_contours(((fg_prob > 0.5) * 255).astype(np.uint8), "fg"))
    plateaus = depth_contours(depth) if depth is not None else []
    return Signals(lab, gx, gy, mag, canny, segments, lines, centers, fg_prob, grab, contours + plateaus, depth,
                   bool(plateaus))
