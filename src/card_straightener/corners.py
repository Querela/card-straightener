"""Corner evaluator: does each corner of the result look like a real, rounded card corner?

Works on the rectified card plus context (de-bent, `margin` px around the card), so every
corner is seen in the same local frame, without the rest of the photo. Per corner:

- arc: edge evidence along the rounded outline at the expected position (quarter circle
  plus the start of both straight sides); the radius is searched (custom cards are not
  always cut like official ones, which use CORNER_RADIUS_RATIO * width);
- shift: where that template fits best within +-2 % of the width (a large shift means the
  real corner is elsewhere: inner frame, curled or chipped corner);
- pocket: the small area between the arc and the sharp corner must look like the outside
  (background), not like the card. An inner frame line (art box, inner border) has card
  material there, so a low pocket score flags a quad that sits inside the real outline;
- visible: fraction of the corner patch that lies inside the photo.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from . import CORNER_RADIUS_RATIO
from .candidates import sample
from .refine import GradientField
from .signals import EDGE_UNIT

CORNER_NAMES = ("TL", "TR", "BR", "BL")
RADII = (0.03, 0.04, CORNER_RADIUS_RATIO, 0.055, 0.065, 0.08)  # corner radius / card width
# Outward directions (sx, sy) of each corner in image coordinates.
CORNER_SIGNS = ((-1, -1), (1, -1), (1, 1), (-1, 1))


@dataclass
class CornerCheck:
    name: str
    arc: float  # edge support of the rounded template at the expected position (0..1)
    best_arc: float  # support at the best shift
    shift: tuple[float, float]  # best template shift in px (x, y), outward positive
    pocket: float  # 1 = the pocket looks like the outside, 0 = like the card
    visible: float  # fraction of the corner patch inside the photo
    radius: float = CORNER_RADIUS_RATIO  # best-fitting corner radius at the expected position (/ width)
    verdict: str = ""
    template: dict = field(default_factory=dict, repr=False)  # points for drawing

    def to_json(self) -> dict:
        return {"arc": round(self.arc, 2), "best_arc": round(self.best_arc, 2),
                "shift": [round(self.shift[0], 1), round(self.shift[1], 1)],
                "pocket": round(self.pocket, 2), "visible": round(self.visible, 2),
                "radius": round(self.radius, 3), "verdict": self.verdict}


def _template(corner: np.ndarray, sx: int, sy: int, r: float) -> tuple[np.ndarray, np.ndarray]:
    """Points and outward normals of the rounded outline near one corner."""
    # The arc's centre lies r inside the sharp corner on both axes; the quarter circle is the part
    # facing the corner (the outward signs pick the quadrant). Its radial direction is the normal.
    centre = corner - r * np.array([sx, sy], float)
    phi = np.linspace(0, np.pi / 2, 24)
    radial = np.stack([sx * np.cos(phi), sy * np.sin(phi)], 1)
    arc = centre + r * radial
    t = np.linspace(r, 2.5 * r, 12)  # straight sides from where the arc ends to 2.5 radii from the corner
    horiz = np.stack([corner[0] - sx * t, np.full_like(t, corner[1])], 1)  # along the top/bottom side
    vert = np.stack([np.full_like(t, corner[0]), corner[1] - sy * t], 1)  # along the left/right side
    pts = np.concatenate([arc, horiz, vert])
    normals = np.concatenate([radial, np.tile([0.0, sy], (len(t), 1)), np.tile([float(sx), 0.0], (len(t), 1))])
    return pts, normals


def _support(field_: GradientField, pts: np.ndarray, normals: np.ndarray, shifts: np.ndarray) -> np.ndarray:
    """Edge support of the template for every shift (S, 2) -> (S,)."""
    s = field_.scale
    offs = np.arange(-2.0, 2.5, 1.0)
    tang = np.stack([-normals[:, 1], normals[:, 0]], 1)  # tangent = normal turned by 90 degrees
    # Broadcast to (shifts S, template points P, offsets O across the outline, xy), in field coordinates.
    p = (pts[None, :, None, :] + shifts[:, None, None, :] + offs[None, None, :, None] * normals[None, :, None, :]) * s
    g = sample(field_.g, p[..., 0], p[..., 1])  # (S, P, O, 2)
    across = np.abs(g[..., 0] * normals[None, :, None, 0] + g[..., 1] * normals[None, :, None, 1])
    along = np.abs(g[..., 0] * tang[None, :, None, 0] + g[..., 1] * tang[None, :, None, 1])
    # Count only gradients across the outline, best within +-2 px; mean over the template points.
    val = np.where(across > along, across, 0.0).max(axis=2)
    return np.clip(val / EDGE_UNIT, 0, 1).mean(axis=1)


def _search(field_: GradientField, pts: np.ndarray, normals: np.ndarray, shifts: np.ndarray,
            pen: np.ndarray) -> np.ndarray:
    """Coarse-to-fine support search: every second shift, then the neighbours of the best
    one. Shifts that were not evaluated get support 0 (they never win)."""
    sup = np.zeros(len(shifts))
    coarse = np.all(np.mod(shifts, 2) == 0, axis=1)  # even x and y: a grid with 2 px spacing
    sup[coarse] = _support(field_, pts, normals, shifts[coarse])
    best = shifts[coarse][int(np.argmax(sup[coarse] - pen[coarse]))]
    near = np.all(np.abs(shifts - best) <= 1, axis=1) & ~coarse
    sup[near] = _support(field_, pts, normals, shifts[near])
    return sup


def evaluate_corners(rectified: np.ndarray, coverage: np.ndarray, size: tuple[int, int],
                     margin: int) -> list[CornerCheck]:
    """Check the four corners of the card rectangle in a rectified canvas with context."""
    w, h = size
    field_ = GradientField(rectified)
    lab = cv2.cvtColor(rectified, cv2.COLOR_BGR2Lab).astype(np.float32)
    cov = coverage.astype(np.float32) / 255.0
    reach = max(3, round(0.02 * w))
    grid = np.arange(-reach, reach + 1, 1.0)
    shifts = np.stack(np.meshgrid(grid, grid), -1).reshape(-1, 2)  # all integer (dx, dy) in +-reach px
    corners = np.array([[margin, margin], [margin + w, margin], [margin + w, margin + h], [margin, margin + h]], float)
    out = []
    zero = int(np.argmin(np.abs(shifts).sum(1)))  # index of the shift (0, 0)
    for name, c, (sx, sy) in zip(CORNER_NAMES, corners, CORNER_SIGNS):
        # Custom cards are not always cut with the official radius: search it too.
        fits = []
        for ratio in RADII:
            pts, normals = _template(c, sx, sy, ratio * w)
            # prefer small shifts and the official radius on ties
            pen = 0.002 * np.abs(shifts).sum(1) + 0.3 * abs(ratio - CORNER_RADIUS_RATIO)
            sup = _search(field_, pts, normals, shifts, pen)
            fits.append((ratio, pts, sup, pen))
        # Radius: the best fit at the expected position (no shift). Best overall: any radius and shift.
        ratio0, pts0, sup0, _ = max(fits, key=lambda f: f[2][zero] - 0.3 * abs(f[0] - CORNER_RADIUS_RATIO))
        k_best, i_best = max(((k, int(np.argmax(f[2] - f[3]))) for k, f in enumerate(fits)),
                             key=lambda ki: fits[ki[0]][2][ki[1]] - fits[ki[0]][3][ki[1]])
        best_sup = float(fits[k_best][2][i_best])
        shift = shifts[i_best] * np.array([sx, sy])  # outward positive
        r = ratio0 * w
        pts = pts0

        def colour(points: np.ndarray) -> tuple[np.ndarray, float]:
            v = sample(cov, points[:, 0], points[:, 1])
            return sample(lab, points[:, 0], points[:, 1]).mean(0), float(v.mean())

        # Reference colours 4-9 px inside / outside both straight sides, two radii from the corner,
        # and the pocket: a grid near the sharp corner, kept where it lies outside the arc.
        k = np.linspace(4, 9, 4)
        inside = np.concatenate([np.stack([c[0] - sx * 2 * r + 0 * k, c[1] - sy * k], 1),
                                 np.stack([c[0] - sx * k, c[1] - sy * 2 * r + 0 * k], 1)])
        outside = np.concatenate([np.stack([c[0] - sx * 2 * r + 0 * k, c[1] + sy * k], 1),
                                  np.stack([c[0] + sx * k, c[1] - sy * 2 * r + 0 * k], 1)])
        a = np.linspace(1.0, 0.3 * r, 6)
        aa, bb = np.meshgrid(a, a)
        pocket_pts = np.stack([c[0] - sx * aa.ravel(), c[1] - sy * bb.ravel()], 1)
        centre = c - r * np.array([sx, sy])
        pocket_pts = pocket_pts[np.linalg.norm(pocket_pts - centre, axis=1) > r + 2]
        col_in, _ = colour(inside)
        col_out, _ = colour(outside)
        col_pocket, vis_pocket = colour(pocket_pts) if len(pocket_pts) else (col_out, 1.0)
        d_in, d_out = float(np.linalg.norm(col_pocket - col_in)), float(np.linalg.norm(col_pocket - col_out))
        pocket = d_in / (d_in + d_out + 1e-6)  # 1 = pocket colour equals the outside, 0 = the card

        # Visibility: photo coverage of a 1.5 r square at the corner, inside the card.
        patch = np.stack(np.meshgrid(np.linspace(0, 1.5 * r, 8), np.linspace(0, 1.5 * r, 8)), -1).reshape(-1, 2)
        visible = float(sample(cov, c[0] - sx * patch[:, 0], c[1] - sy * patch[:, 1]).mean())

        check = CornerCheck(name, float(sup0[zero]), best_sup, (float(shift[0]), float(shift[1])),
                            pocket, min(visible, vis_pocket), radius=float(ratio0),
                            template={"points": pts, "best": fits[k_best][1] + shifts[i_best]})
        check.verdict = verdict(check, w, reach)
        out.append(check)
    return out


def verdict(c: CornerCheck, width: int, reach: float) -> str:
    """Short label: ok, cut (outside the photo), hidden (no outline: finger, stand, glare),
    off (the rounded outline fits clearly better elsewhere: curled or chipped corner, or a
    slightly wrong side). A best fit at the edge of the search window is not trusted: it
    usually locks onto an inner line. The pocket score is reported but not used here (dark
    backgrounds and black card borders make it unreliable)."""
    if c.visible < 0.9:
        return "cut"
    if c.arc < 0.3 and c.best_arc < 0.4:
        return "hidden"
    interior = max(abs(c.shift[0]), abs(c.shift[1])) < reach - 0.5
    far = max(abs(c.shift[0]), abs(c.shift[1])) > 0.005 * width
    if far and interior and c.best_arc >= 0.8 and c.best_arc > c.arc + 0.2:
        return "off"
    return "ok"


def card_radius(checks: list[CornerCheck]) -> float | None:
    """Corner radius (/ width) of the card if at least three clear corners agree, else None."""
    good = sorted(c.radius for c in checks if c.verdict == "ok" and c.arc >= 0.7)
    if len(good) < 3:
        return None
    mid = good[len(good) // 2]  # median of the good radii (upper middle for an even count)
    agree = [g for g in good if abs(g - mid) <= 0.0101]
    return float(np.median(agree)) if len(agree) >= 3 else None
