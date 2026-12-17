"""Geometry helpers: corner ordering, homogeneous lines, robust fits, aspect and pose.

Conventions: points are (x, y) in pixels, y down. Quads are float arrays of shape (4, 2)
ordered TL, TR, BR, BL (clockwise on screen). Lines are homogeneous (a, b, c) with
a^2 + b^2 = 1 so that a*x + b*y + c is the signed distance.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from . import CARD_RATIO


# --------------------------------------------------------------------------- corners

def order_corners(pts: np.ndarray, portrait: bool = True) -> np.ndarray:
    """Order 4 points TL, TR, BR, BL. With portrait=True the TL-TR side is a short side."""
    pts = np.asarray(pts, dtype=np.float64).reshape(4, 2)
    c = pts.mean(axis=0)
    ang = np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0])
    pts = pts[np.argsort(ang)]  # clockwise on screen (y down)
    start = int(np.argmin(pts.sum(axis=1)))
    pts = np.roll(pts, -start, axis=0)
    if portrait:
        horiz = side_lengths(pts)[[0, 2]].sum()
        vert = side_lengths(pts)[[1, 3]].sum()
        if horiz > vert:  # card lies sideways: treat the image-left side as the card top
            pts = np.roll(pts, 1, axis=0)
    return pts


_NEXT = [1, 2, 3, 0]  # index of the following corner (np.roll is slow for 4 points)
_PREV = [3, 0, 1, 2]


def side_lengths(quad: np.ndarray) -> np.ndarray:
    """Lengths of top, right, bottom, left sides."""
    q = np.asarray(quad, dtype=np.float64)
    return np.linalg.norm(q[_NEXT] - q, axis=1)


def quad_area(quad: np.ndarray) -> float:
    x, y = np.asarray(quad, dtype=np.float64).T
    return 0.5 * abs(float(np.dot(x, y[_NEXT]) - np.dot(y, x[_NEXT])))


def is_convex(quad: np.ndarray) -> bool:
    q = np.asarray(quad, dtype=np.float64)
    d1 = q[_NEXT] - q
    d2 = d1[_NEXT]
    cross = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    return bool(np.all(cross > 0) or np.all(cross < 0))


def corner_angles(quad: np.ndarray) -> np.ndarray:
    """Interior angles in degrees at TL, TR, BR, BL."""
    q = np.asarray(quad, dtype=np.float64)
    prev = q[_PREV] - q
    nxt = q[_NEXT] - q
    cos = (prev * nxt).sum(1) / (np.linalg.norm(prev, axis=1) * np.linalg.norm(nxt, axis=1) + 1e-9)
    return np.degrees(np.arccos(np.clip(cos, -1, 1)))


def sides(quad: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """(start, end) point pairs for top, right, bottom, left (clockwise)."""
    q = np.asarray(quad, dtype=np.float64)
    return [(q[i], q[(i + 1) % 4]) for i in range(4)]


# --------------------------------------------------------------------------- lines

def line_through(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    l = _cross3([p[0], p[1], 1.0], [q[0], q[1], 1.0])
    return l / (math.hypot(l[0], l[1]) + 1e-12)


def line_from_point_dir(p: np.ndarray, d: np.ndarray) -> np.ndarray:
    return line_through(p, np.asarray(p) + np.asarray(d))


def _cross3(a, b) -> np.ndarray:
    """Cross product of two 3-vectors (scalar math: np.cross is slow for single vectors)."""
    a0, a1, a2 = float(a[0]), float(a[1]), float(a[2])
    b0, b1, b2 = float(b[0]), float(b[1]), float(b[2])
    return np.array([a1 * b2 - a2 * b1, a2 * b0 - a0 * b2, a0 * b1 - a1 * b0])


def intersect(l1: np.ndarray, l2: np.ndarray) -> np.ndarray | None:
    a0, a1, a2 = float(l1[0]), float(l1[1]), float(l1[2])
    b0, b1, b2 = float(l2[0]), float(l2[1]), float(l2[2])
    z = a0 * b1 - a1 * b0
    if abs(z) < 1e-9:
        return None
    return np.array([(a1 * b2 - a2 * b1) / z, (a2 * b0 - a0 * b2) / z])


def line_angle(l: np.ndarray) -> float:
    """Direction angle of a line in [0, 180) degrees."""
    return math.degrees(math.atan2(-l[0], l[1])) % 180.0


def angle_diff(a: float, b: float) -> float:
    """Smallest difference between two undirected angles in degrees (0..90)."""
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def quad_from_lines(top, right, bottom, left) -> np.ndarray | None:
    pts = [intersect(top, left), intersect(top, right), intersect(bottom, right), intersect(bottom, left)]
    if any(p is None for p in pts):
        return None
    return np.array(pts, dtype=np.float64)


def fit_line_robust(points: np.ndarray, weights: np.ndarray | None = None, iters: int = 8,
                    c: float = 2.5) -> tuple[np.ndarray, np.ndarray]:
    """Total-least-squares line with Tukey biweight reweighting.

    Returns (line, residuals). `c` is the Tukey constant in units of the robust sigma.
    """
    pts = np.asarray(points, dtype=np.float64)
    w = np.ones(len(pts)) if weights is None else np.asarray(weights, dtype=np.float64).copy()
    line = np.array([0.0, 1.0, 0.0])
    for _ in range(iters):
        sw = w.sum()
        if sw <= 1e-9 or (w > 0).sum() < 2:
            break
        mean = (pts * w[:, None]).sum(0) / sw
        d = pts - mean
        cov = (d * w[:, None]).T @ d / sw
        evals, evecs = np.linalg.eigh(cov)
        n = evecs[:, 0]  # normal = smallest eigenvector
        line = np.array([n[0], n[1], -n @ mean])
        r = pts @ line[:2] + line[2]
        sigma = max(1.4826 * np.median(np.abs(r[w > 0])), 0.5)
        u = r / (c * sigma)
        tukey = np.where(np.abs(u) < 1, (1 - u ** 2) ** 2, 0.0)
        w = tukey if weights is None else tukey * np.asarray(weights)
    residuals = pts @ line[:2] + line[2]
    return line, residuals


# --------------------------------------------------------------------------- perspective

def default_focal(image_size: tuple[int, int]) -> float:
    """Assumed focal length (px) for phone photos: ~28 mm equivalent on the long side."""
    return 0.8 * max(image_size)


def estimate_focal_and_ratio(quad: np.ndarray, image_size: tuple[int, int]) -> tuple[float | None, float]:
    """Zhang & He (2007) whiteboard method: true width/height of the imaged rectangle.

    Uses the principal point at the image centre and estimates the focal length from
    the two vanishing points. Returns (focal or None, width/height ratio). If the focal
    length is not observable (sides almost parallel) the affine ratio is used.
    """
    w, h = image_size
    u0, v0 = w / 2.0, h / 2.0
    tl, tr, br, bl = np.asarray(quad, dtype=np.float64)
    m1, m2, m3, m4 = (np.array([p[0], p[1], 1.0]) for p in (tl, tr, bl, br))
    c14 = _cross3(m1, m4)
    k2 = np.dot(c14, m3) / np.dot(_cross3(m2, m4), m3)
    k3 = np.dot(c14, m2) / np.dot(_cross3(m3, m4), m2)
    n2 = k2 * m2 - m1
    n3 = k3 * m3 - m1
    focal = None
    if abs(n2[2] * n3[2]) > 1e-12:
        f2 = -((n2[0] * n3[0] - (n2[0] * n3[2] + n2[2] * n3[0]) * u0 + n2[2] * n3[2] * u0 ** 2)
               + (n2[1] * n3[1] - (n2[1] * n3[2] + n2[2] * n3[1]) * v0 + n2[2] * n3[2] * v0 ** 2)) / (n2[2] * n3[2])
        # The estimate is badly conditioned for mild perspective; only trust values close to
        # what a phone camera has (crops and zoom allow some range), else assume the default.
        f0 = default_focal(image_size)
        if f2 > 0 and 0.5 * f0 < math.sqrt(f2) < 2.0 * f0:
            focal = math.sqrt(f2)
    f = focal if focal is not None else default_focal(image_size)
    kinv = np.linalg.inv(np.array([[f, 0, u0], [0, f, v0], [0, 0, 1.0]]))
    a = kinv.T @ kinv
    ratio2 = (n2 @ a @ n2) / (n3 @ a @ n3)
    if not np.isfinite(ratio2) or ratio2 <= 0:
        lens = side_lengths(quad)
        return focal, float((lens[0] + lens[2]) / (lens[1] + lens[3]))
    return focal, float(math.sqrt(ratio2))


@dataclass
class Pose:
    focal: float  # px (estimated or assumed)
    focal_estimated: bool
    ratio: float  # true width/height of the card plane
    rotation_2d: float  # in-plane rotation of the card's vertical axis vs image vertical, degrees
    tilt_3d: float  # angle between card normal and camera axis, degrees
    tilt_axis: float  # direction of the tilt axis in the image, degrees


def estimate_pose(quad: np.ndarray, image_size: tuple[int, int]) -> Pose:
    """Rotation and 3D tilt of the card plane from its imaged quad."""
    from cv2 import getPerspectiveTransform

    focal, ratio = estimate_focal_and_ratio(quad, image_size)
    f = focal if focal is not None else default_focal(image_size)
    w, h = image_size
    k = np.array([[f, 0, w / 2.0], [0, f, h / 2.0], [0, 0, 1.0]])
    rect = np.array([[0, 0], [ratio, 0], [ratio, 1], [0, 1]], dtype=np.float32)
    hom = getPerspectiveTransform(rect, np.asarray(quad, dtype=np.float32)).astype(np.float64)
    m = np.linalg.inv(k) @ hom
    r1 = m[:, 0] / np.linalg.norm(m[:, 0])
    r2 = m[:, 1] / np.linalg.norm(m[:, 1])
    normal = np.cross(r1, r2)
    normal /= np.linalg.norm(normal)
    tilt = math.degrees(math.acos(min(1.0, abs(normal[2]))))
    tilt_axis = math.degrees(math.atan2(normal[1], normal[0])) % 180.0
    q = np.asarray(quad, dtype=np.float64)
    top_mid, bottom_mid = (q[0] + q[1]) / 2, (q[2] + q[3]) / 2
    v = bottom_mid - top_mid
    rot = math.degrees(math.atan2(-v[0], v[1]))  # 0 = upright, + = rotated counter-clockwise
    return Pose(f, focal is not None, ratio, rot, tilt, tilt_axis)


def ratio_deviation(ratio: float, target: float = CARD_RATIO) -> float:
    """Relative deviation of a width/height ratio from the standard card ratio."""
    return ratio / target - 1.0
