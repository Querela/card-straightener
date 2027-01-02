"""End-to-end card extraction: load -> signals -> candidates -> refine -> rectify -> analyse.

`process()` returns a `Result` holding every intermediate product (in original image
coordinates where applicable) so the CLI can save outputs and the debug grid can draw them.
"""

from __future__ import annotations

import dataclasses
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

import cv2
import numpy as np

from . import CARD_RATIO, CORNER_RADIUS_RATIO, __version__
from .bleed import peel_fill
from .analysis import Analysis, analyze, content_lines, lines_skew
from .candidates import Candidate, Decision, generate_candidates, sample
from .cards import CardHypothesis, MaskRound, card_at, find_cards, primary_card, with_finder_outlines, with_found
from .corners import Anchor, CornerCheck, card_radius, corner_anchors, evaluate_corners
from .geometry import Pose, estimate_focal_and_ratio, estimate_pose, ratio_deviation, side_lengths
from .imageio import LoadedImage, load_image
from . import art, check, cutoff, finder, identity, models, prints
from .finder import Found
from .layout import Layout, classify_layout
from .models import ModelFailed
from .occlusion import Occlusion, detect_occlusion
from .signals import EDGE_UNIT
from .outline import SIDES
from .refine import GradientField, Refinement, SideFit, fit_side, refine_quad
from .signals import Signals, compute_signals
from .steps import AlignRecord, AnchorRecord, CheckRecord, Frame, InnerLines, LevelRecord, SnapRecord, Steps
from .warp import Bend, card_rect, card_size, compose_output, homography, rectify, rotate_quad, rounded_alpha


FILL_MOST = 0.06  # share of the card's width that Options.fill_missing makes up


class DetectionError(RuntimeError):
    pass


# Hears the name of each step that starts, for a page that shows what is going on (plan 51): "depth", "cards",
# "outline", "corners", "text", "occlusion". Coarse on purpose: single functions are too short to be read. The results
# never depend on it.
OnStep = Callable[[str], object]


def _silent(_name: str) -> None:
    """Nobody listens to the steps."""


# Steps that Options.skip can switch off (ablation study, scripts/ablation.py).
STEPS = {
    "completion": "re-place a hidden side by the card ratio (candidate generation)",
    "inner_pass": "line quads from the lines inside the first winner (a card in a frame)",
    "promote_outer": "prefer a slightly larger candidate with the same shape (outer border)",
    "single_card": "pick one card from a side-by-side pair",
    "inner_card": "prefer a card-shaped candidate inside a card-shaped frame (image box, window)",
    "check": "compare several finished outlines with the known card designs",
    "cutoff": "complete the outline of a card that runs out of the photo (part of the check)",
    "refine": "snap the sides to straight edges at full resolution",
    "bend": "correct bulging and curled sides",
    "border_snap": "move sides out by one border width (border as a ruler)",
    "level": "level a weakly supported top/bottom side by the printed layout",
    "content_align": "rotate to level the printed layout",
    "corner_anchor": "move side ends onto clearly visible rounded corners (curled corner, top-loader edge)",
    "corners": "evaluate the rounded corners (card radius for the transparent cut-out)",
}


@dataclass(frozen=True)
class Given:
    """An outline taken from a record instead of detection (card-straightener extract --picks, see picks.py).

    quad: TL TR BR BL in photo pixels (EXIF applied); bend: warp.Bend.to_json form (any card
    size, rescaled to the output) or None; radius_ratio: corner radius / card width or None
    (then measured, else the standard); size: the image size the record was made on (checked).
    """

    quad: tuple
    bend: dict | None = None
    radius_ratio: float | None = None
    size: tuple[int, int] | None = None
    orientation: str | None = None
    origin: str = ""


@dataclass
class Options:
    width: int = 750  # output card width in px; height follows 63:88
    margin: int = 0  # px added on each side (photo surroundings, or transparent)
    transparent: bool = False  # alpha 0 outside the rounded card shape
    ratio_tolerance: float = 0.04  # relative deviation that triggers the ratio warning
    dewarp: str = "auto"  # auto | on | off: correct bulging (bent) card edges
    rotate: int = 0  # extra clockwise quarter turns of the output
    flat: str = "auto"  # auto | yes | no: treat the input as an already-flat scan
    depth: bool = False  # depth map as extra outline evidence (needs the optional model, ~1 s)
    align: str = "auto"  # edges | content | auto: level the outline, the printed layout, or the layout if clearly skewed
    occlusion: bool = False  # occlusion mask: what covers the card (fingers, stands); diagnostic only
    edge_model: bool = False  # occlusion: filter the edge crossings with a learned edge detector (optional model)
    classify: bool = True  # layout classification (needs the optional OCR models; skipped if missing)
    skip: frozenset[str] = frozenset()  # ablation: steps to switch off, see STEPS
    work_size: int = 1024  # long side of the detection working image
    given: Given | None = None  # outline from a record: no detection, steps 2-7 skipped (see Given)
    single: bool = False  # forced single card mode: no card list, no multiple_cards warning (the primary card is the same)
    card: int = 1  # which card to extract: rank in the card list (1 = primary)
    at: tuple[float, float] | None = None  # or the card at this point (photo px, EXIF applied)
    official: bool = False  # all cards are official ones: their known designs help to find the outline (prints.py)
    fill_missing: bool = False  # continue the card into a narrow strip that lies outside the photo (made-up pixels)
    check: bool = True  # compare several outlines with the known designs and keep the best (check.py)
    finder: bool = False  # learned card finder (needs the optional model, ~0.3 s): which cards there are, and where to start
    masked_pass: str = "auto"  # auto | always | off: look again with the found cards masked (auto: when >= 2 were found)


@dataclass
class Result:
    path: Path
    options: Options
    image: LoadedImage
    flat: bool
    signals: Signals | None
    candidates: list[Candidate]
    refinement: Refinement
    quad: np.ndarray  # final corners, original coordinates, TL TR BR BL
    pose: Pose
    bend: Bend
    bend_sides: list[SideFit]
    output: np.ndarray  # BGR or BGRA
    rectified_dbg: np.ndarray  # de-bent card with a small context margin
    dbg_margin: int
    analysis: Analysis
    depth_metrics: dict[str, float] = field(default_factory=dict)
    layout: Layout | None = None
    corners: list[CornerCheck] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    occlusion: Occlusion | None = None  # with Options.occlusion (not for flat inputs)
    cards: list[CardHypothesis] = field(default_factory=list)  # the cards in the photo, primary first (cards.py; empty: flat or given)
    card: int = 1  # rank of this result's card in `cards`
    mask_rounds: list[MaskRound] = field(default_factory=list)  # the masked pass's rounds (cards.py), if it ran
    steps: Steps = field(default_factory=Steps)  # what the outline adjustments measured and did (steps.py)
    found: list[Found] | None = None  # what the learned card finder saw (working coordinates), None: not used
    cut: int | None = None  # the side that was placed beyond the photo (top, right, bottom, left), cutoff.py
    filled: np.ndarray | None = None  # pixels of the output that Options.fill_missing made up

    @property
    def decisions(self) -> list[Decision]:
        """The rules that led to this card's candidate, oldest first, each with the candidate it
        replaced (which may itself come from a rule: a completed quad, then promoted)."""
        def chain(own: list[Decision]) -> list[Decision]:
            return [d for x in own for d in (*chain(x.before.decisions), x)]

        if not self.candidates:
            return []
        card = next((k for k in self.cards if k.rank == self.card), None)
        return chain([*(card.decisions if card else []), *self.candidates[0].decisions])

    @property
    def card_size(self) -> tuple[int, int]:
        return card_size(self.options.width)

    @property
    def radius_ratio(self) -> float:
        """Corner radius of the output over the card width (measured, else the standard)."""
        r = self.analysis.metrics.get("corner_radius")
        return float(r) if r is not None else CORNER_RADIUS_RATIO

    def to_json(self) -> dict[str, Any]:
        """Compact, JSON-serialisable record of the result (original coordinates)."""
        best = self.candidates[0] if self.candidates else None
        return {
            "source": str(self.path),
            "version": __version__,
            "source_size": list(self.image.size),
            "flat_input": self.flat,
            "quad": np.round(self.quad, 2).tolist(),
            "card_size": list(self.card_size),
            "margin": self.options.margin,
            **({"completed_side": SIDES[self.cut]} if self.cut is not None else {}),
            "transparent": self.options.transparent,
            "detector": best.source if best else ("given" if self.options.given is not None else "flat"),
            # largest displacement per side (px; top, right, bottom, left) removed by de-bending
            "bend_correction": [round(self.bend.max_abs(i), 2) for i in range(4)] if self.bend.active else None,
            # the bend itself (warp.Bend.to_json, card px of card_size) and the corner radius used,
            # so a manifest row can be rendered again or compared (card-straightener extract --picks / --compare)
            **({"bend": self.bend.to_json(self.card_size)} if self.bend.active else {}),
            "radius_ratio": round(self.radius_ratio, 5),
            # the cards in the photo (plan 20): rank 1 is this result's card; quads are the coarse candidates
            "card": self.card,
            "cards": ([k.to_json(self.image.to_original) for k in self.cards] if self.cards else
                      [{"rank": 1, "quad": np.round(self.quad, 2).tolist(), "score": None, "rel_score": 1.0,
                        "source": "given" if self.options.given is not None else "flat"}]),
            "mask_rounds": [m.to_json() for m in self.mask_rounds],  # the masked pass (plan 21), if it ran
            # what the outline adjustments did, or why not, and the rules that chose the candidate (plan 27)
            "steps": self.steps.to_json() | {"decisions": [d.rule for d in self.decisions]},
            "warnings": self.analysis.warnings,
            "metrics": self.analysis.metrics | ({"depth": self.depth_metrics} if self.depth_metrics else {}),
            "timings": {k: round(v, 3) for k, v in self.timings.items()},
        }


def card_shaped(image: LoadedImage, tolerance: float = 0.02) -> bool:
    w, h = image.size
    return abs((w / h) / CARD_RATIO - 1) <= tolerance


def looks_flat(image: LoadedImage) -> bool:
    """An already-cropped card scan: card aspect ratio and transparent or filled (rounded) corners.

    A photo can have the card's aspect ratio too, so an opaque image also needs filled corners.
    """
    if not card_shaped(image):
        return False
    if image.alpha is not None:
        return bool(image.alpha[0, 0] < 128 and image.alpha[-1, -1] < 128)
    return filled_corners(image.work)


def filled_corners(bgr: np.ndarray) -> bool:
    """Opaque digital card render: the four corner pockets outside the rounded corners share
    one flat fill colour, and that colour differs from the card border at the edge midpoints.

    A light border (silver on a white fill) differs only a little. It counts when the fill is
    very even and the pockets have the shape a rounded card corner leaves (`rounded_pockets`)."""
    h, w = bgr.shape[:2]
    p = max(2, round(0.006 * w))  # well inside the pocket left by the corner radius (0.047 w)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    corners = [lab[:p, :p], lab[:p, -p:], lab[-p:, -p:], lab[-p:, :p]]
    c = w // 2, h // 2
    q = max(p, round(0.012 * w))
    mids = [lab[p:p + q, c[0] - q:c[0] + q], lab[c[1] - q:c[1] + q, -p - q:-p],
            lab[-p - q:-p, c[0] - q:c[0] + q], lab[c[1] - q:c[1] + q, p:p + q]]
    cm = np.array([x.reshape(-1, 3).mean(0) for x in corners])
    mm = np.array([x.reshape(-1, 3).mean(0) for x in mids])
    fill = cm.mean(0)
    noise = max(float(x.reshape(-1, 3).std(0).max()) for x in corners)
    spread = float(np.linalg.norm(cm - fill, axis=1).max())
    contrast = float(np.linalg.norm(mm - fill, axis=1).min())
    if noise < 6 and spread < 10 and contrast > 20:
        return True
    return bool(noise < 2 and spread < 3 and contrast > 8 and rounded_pockets(lab, fill))


def rounded_pockets(lab: np.ndarray, fill: np.ndarray) -> bool:
    """Whether the fill colour ends where a rounded card corner starts, in all four corners.

    On the 45 degree diagonal an arc of radius r begins r * (1 - 1/sqrt(2)) from the corner (per
    axis), 0.0138 * width for the official radius; about 0.6 to 1.6 times that is accepted."""
    w = lab.shape[1]
    k = np.arange(round(0.03 * w))
    for corner in (lab, lab[:, ::-1], lab[::-1, ::-1], lab[::-1]):
        border = np.flatnonzero(np.linalg.norm(corner[k, k] - fill, axis=1) > 6)
        if not len(border) or not 0.008 <= border[0] / w <= 0.022:
            return False
    return True


def missing_parts(coverage: np.ndarray, size: tuple[int, int], margin: int,
                  min_frac: float = 0.002) -> tuple[float, list[str]]:
    """Which parts of the (rounded) card lie outside the photo: corners and edges.

    Returns the missing fraction of the card area and the names of parts missing more
    than `min_frac` of their area.
    """
    w, h = size
    card = rounded_alpha(size, 0)[...] > 127
    cov = coverage[margin:margin + h, margin:margin + w] > 127
    gone = card & ~cov
    if not gone.any():
        return 0.0, []
    cw, ch = round(0.15 * w), round(0.15 * w)
    xs = {"left": slice(0, cw), "": slice(cw, w - cw), "right": slice(w - cw, w)}
    ys = {"top": slice(0, ch), "": slice(ch, h - ch), "bottom": slice(h - ch, h)}
    parts = []
    for yn, ysl in ys.items():
        for xn, xsl in xs.items():
            region = card[ysl, xsl]
            if not (yn or xn) or not region.any():
                continue  # the centre is never reported on its own
            frac = gone[ysl, xsl].sum() / region.sum()
            if frac > min_frac:
                parts.append(f"{yn}-{xn} corner" if yn and xn else f"{yn or xn} edge")
    return float(gone.sum() / card.sum()), parts


def fill_missing(card: np.ndarray, coverage: np.ndarray, size: tuple[int, int], margin: int) -> np.ndarray | None:
    """Continue the card (in place) into what lies outside the photo, from the pixels next to it. Returns the mask of the
    made-up pixels; None: nothing is missing, or a wider strip than FILL_MOST, as that would be guessing."""
    w, h = size
    part = np.s_[margin:margin + h, margin:margin + w]
    missing = coverage[part] < 255
    depth = cv2.distanceTransform(cv2.copyMakeBorder(missing.astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1), cv2.DIST_C, 3)
    depth = np.where(missing, depth[1:-1, 1:-1], 0)
    if not missing.any() or depth.max() > FILL_MOST * w:
        return None
    known = cv2.erode((~missing).astype(np.uint8), np.ones((3, 3), np.uint8), borderValue=1).astype(bool)  # the photo's last pixels are mixed with black
    card[part] = peel_fill(card[part], known)
    out = np.zeros(coverage.shape, bool)
    out[part] = ~known
    return out


def measure_bend(rectified: np.ndarray, size: tuple[int, int], margin: int) -> list[SideFit]:
    """Fit each side of the rectified card to measure its residual shape (after the homography)."""
    field_ = GradientField(rectified)
    rect = card_rect(size, margin)
    zone = 0.08
    return [fit_side(field_, rect[i], rect[(i + 1) % 4], zone, 0.02 * size[0] + 3, name)
            for i, name in enumerate(("top", "right", "bottom", "left"))]


def side_profile(f: SideFit, rect: np.ndarray, i: int, width: int) -> np.ndarray | None:
    """Smooth outward displacement of side i's edge points from the card rectangle, as a
    cubic in t (quadratic when the points do not reach both ends). None if unreliable.

    Unlike the straight line fit, this follows a bulge and a curled corner; the cubic is
    extrapolated over the rounded-corner zone and must stay plausible there.
    """
    if not f.refined or f.support <= 0.6:
        return None
    p, q = rect[i], rect[(i + 1) % 4]
    d = (q - p) / np.linalg.norm(q - p)
    n = np.array([d[1], -d[0]])  # outward for the clockwise rectangle
    r = (f.points - p) @ n  # signed outward distance of each edge point from the rectangle side
    t = f.t
    inl = f.inlier.copy()
    if inl.sum() < 10:
        return None
    for _ in range(3):  # grow the inlier set along the curve (a curl leaves the straight-line inliers)
        # A cubic (curl towards one corner) needs evidence along the whole side; on a partly
        # hidden side (stand, finger) it oscillates into an S-shape, so use a plain bulge there.
        thirds = all(((t[inl] >= a) & (t[inl] < a + 1 / 3)).sum() >= 4 for a in (0.0, 1 / 3, 2 / 3))
        deg = 3 if f.support >= 0.85 and thirds and t[inl].min() < 0.25 and t[inl].max() > 0.75 else 2
        coef = np.polyfit(t[inl], r[inl], deg)  # r(t) ~ polynomial, highest power first (as Bend.profiles)
        res = r - np.polyval(coef, t)
        # Robust sigma: 1.4826 * median absolute residual equals the standard deviation for Gaussian
        # noise but ignores outliers. All valid points within the band become the next inliers.
        sigma = 1.4826 * float(np.median(np.abs(res[inl])))
        inl = f.valid & (np.abs(res) < float(np.clip(2.5 * sigma, 1.5, 4.0)))
        if inl.sum() < 10:
            return None
    # Largest displacement anywhere on the side (also at the ends, where there are no points).
    if np.abs(np.polyval(coef, np.linspace(0, 1, 41))).max() > 0.03 * width:
        return None  # implausible extrapolation
    return coef


def choose_bend(fits: list[SideFit], size: tuple[int, int], margin: int, mode: str) -> Bend:
    """Turn measured side shapes into a correction, keeping reliable and noticeable sides."""
    if mode == "off":
        return Bend()
    rect = card_rect(size, margin)
    profiles = []
    for i, f in enumerate(fits):
        coef = side_profile(f, rect, i, size[0])
        if coef is None:
            profiles.append((0.0,))
            continue
        # Keep a side only if its largest displacement is visible (> 0.25 % of the width) in
        # auto mode; mode "on" keeps any reliable profile.
        peak = float(np.abs(np.polyval(coef, np.linspace(0, 1, 41))).max())
        noticeable = peak > (0.0 if mode == "on" else 0.0025 * size[0])
        profiles.append(tuple(coef) if noticeable else (0.0,))
    return Bend(tuple(profiles))


def settle_bend(bgr: np.ndarray, quad: np.ndarray, size: tuple[int, int], margin: int, bend: Bend,
                iterations: int = 3) -> Bend:
    """Iterate the correction of the corrected sides until their edges are straight and on
    the card rectangle (one pass under-corrects: the line fit drops strongly bent parts)."""
    for _ in range(iterations):
        if not bend.active:
            break
        # Re-measure on the de-bent image: what remains is the error of the current correction.
        corrected, _ = rectify(bgr, quad, size, margin, bend)
        residual = choose_bend(measure_bend(corrected, size, margin), size, margin, "on")
        # Only refine sides that are already corrected (a straight side stays untouched), and stop
        # once the remaining correction is below half a pixel.
        step = Bend(tuple(r if bend.max_abs(i) > 0 else (0.0,) for i, r in enumerate(residual.profiles)))
        if max(step.max_abs(i) for i in range(4)) < 0.5:
            break
        bend = bend.plus(step)  # profiles are polynomials, so corrections add coefficient-wise
    return bend


def align_to_content(bgr: np.ndarray, quad: np.ndarray, size: tuple[int, int], bend: Bend,
                     max_angle: float = 3.0, strict: bool = False, record: AlignRecord | None = None) -> tuple[np.ndarray, float]:
    """Rotate the rectification so long inner horizontal lines (text bars, boxes) are level.

    Useful when the print is not square to the card cut (common on metal/proxy cards).
    Returns the adjusted source quad and the applied rotation in degrees. `strict` (used by
    align=auto) only rotates for a clear, consistent skew: enough lines, a small angle, and
    the same direction in the top and the bottom half of the card.
    """
    card, _ = rectify(bgr, quad, size, 0, bend)
    rec = record if record is not None else AlignRecord(Frame(quad, size, bend))
    lines = content_lines(card)
    rec.strict, rec.lines = strict, InnerLines(*lines) if lines else None
    rec.skew = skew = lines_skew(lines, card.shape[0])
    angle = skew.get("content_skew_deg", 0.0)
    if skew.get("content_lines", 0) < 3 or not 0.1 < abs(angle) < max_angle:
        rec.reason = (f"too few inner lines: {skew.get('content_lines', 0)} (3 needed)" if skew.get("content_lines", 0) < 3 else
                      "already level" if abs(angle) <= 0.1 else f"skew {angle:+.1f} deg is too large to be the print")
        return quad, 0.0
    if strict:
        top, bottom = skew.get("content_skew_top_deg"), skew.get("content_skew_bottom_deg")
        # A print rotation is uniform: top and bottom half must agree (a difference is a
        # keystone error of the outline, handled by level_weak_side).
        consistent = (top is not None and bottom is not None and top * angle > 0 and bottom * angle > 0
                      and min(abs(top), abs(bottom)) >= 0.15 and abs(top - bottom) <= 0.4)
        if skew["content_lines"] < 4 or not 0.3 <= abs(angle) <= 1.5 or not consistent:
            rec.reason = (f"too few inner lines: {skew['content_lines']} (auto: 4 needed)" if skew["content_lines"] < 4 else
                          f"skew {angle:+.2f} deg, outside 0.3 to 1.5 (auto)" if not 0.3 <= abs(angle) <= 1.5 else
                          "top and bottom half disagree (auto)")
            return quad, 0.0
    # Output pixel p samples the old rectified point R(angle) p (rotation about the centre).
    rect = card_rect(size, 0)
    c = rect.mean(axis=0)
    a = math.radians(angle)
    rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    rotated = (rect - c) @ rot.T + c
    inv = np.linalg.inv(homography(quad, size, 0))
    pts = np.column_stack([rotated, np.ones(4)]) @ inv.T
    rec.angle, rec.quad = angle, pts[:, :2] / pts[:, 2:3]
    return rec.quad, angle


def edge_profiles(rectified: np.ndarray, size: tuple[int, int], margin: int,
                  reach: tuple[float, float] = (-0.06, 0.08)) -> tuple[np.ndarray, list[np.ndarray]]:
    """Edge strength across each side of the rectified card (median over the side, corners
    skipped) for offsets from reach[0] (outside) to reach[1] (inside), in fractions of the width."""
    w, _ = size
    field_ = GradientField(rectified)
    rect = card_rect(size, margin)
    offs = np.arange(reach[0] * w, reach[1] * w, 1.0)
    t = np.linspace(0.15, 0.85, 60)
    out = []
    for i in range(4):
        p, q = rect[i], rect[(i + 1) % 4]
        d = (q - p) / np.linalg.norm(q - p)
        n = np.array([d[1], -d[0]])  # outward
        pts = (p + t[:, None] * (q - p))[:, None, :] - offs[None, :, None] * n
        g = sample(field_.g, pts[..., 0] * field_.scale, pts[..., 1] * field_.scale)
        across = np.abs(g[..., 0] * n[0] + g[..., 1] * n[1])
        along = np.abs(g[..., 0] * d[0] + g[..., 1] * d[1])
        out.append(np.median(np.clip(np.where(across > along, across, 0) / EDGE_UNIT, 0, 1), axis=0))
    return offs / w, out


def snap_to_border(bgr: np.ndarray, quad: np.ndarray, size: tuple[int, int], bend: Bend,
                   record: SnapRecord | None = None) -> tuple[np.ndarray, list[str]]:
    """Use the card's printed border as a ruler: move sides that sit on the inner border line.

    Most cards have a border of about the same width on every side, so a correctly placed
    side has a strong parallel line one border width inside it. When at least two sides show
    that line at a consistent width and another side does not, but has an edge about one
    border width outside, that side was fitted to the inner border line (the real card edge
    is weak there: holo foil on skin, grey on grey) and is moved out onto the real edge.

    Safeguards: the outer edge must stop at the card's corners (a sleeve, top-loader, stand or
    table edge runs on), and each move must keep the 63:88 ratio at least as good.

    Flow (offsets are fractions of the card width, positive = inside the card):
    1. Rectify with a wide margin and take an edge-strength profile across each side.
    2. Border width: the nearest strong peak 2-7 % inside each side; need two or more sides
       that agree (median of them).
    3. Proposals: a side without the border line at that width, but with an edge peak about
       one border width outside that does not run on past the corners.
    4. Try every combination of proposed moves and keep the largest one whose perspective-
       corrected ratio deviation stays within the limit (current + 0.2 %, at least 1.5 %);
       map the moved rectangle back to photo coordinates.

    `record`, if given, is filled with the profiles, peaks, proposals and the outcome.
    """
    rec = record if record is not None else SnapRecord(Frame(quad, size, bend))

    # 1. Edge profiles across the sides.
    wide = round(0.2 * size[0])  # room to look past the corners
    rectified, _ = rectify(bgr, quad, size, wide, bend)
    offs, profs = edge_profiles(rectified, size, wide)
    rec.offsets, rec.profiles = offs, profs

    def peaks(prof: np.ndarray, lo: float, hi: float, strength: float) -> list[float]:
        """Offsets in [lo, hi] where the profile has a local maximum of at least `strength`."""
        sel = (offs >= lo) & (offs <= hi)
        idx = [i for i in np.flatnonzero(sel) if 0 < i < len(prof) - 1
               and prof[i] >= max(prof[i - 1], prof[i + 1]) and prof[i] >= strength]
        return [float(offs[i]) for i in idx]

    # 2. Border width from the sides that show the inner border line.
    inner = [peaks(pr, 0.02, 0.07, 0.8) for pr in profs]
    rec.inner = inner
    widths = [min(p) for p in inner if p]
    if len(widths) < 2 or (len(widths) < 3 and max(widths) - min(widths) > 0.012):
        rec.reason = (f"border width unclear: {len(widths)} side{'' if len(widths) == 1 else 's'} with an inner line (2 needed)"
                      if len(widths) < 2 else "border width unclear: the two sides with an inner line disagree")
        return quad, []
    rec.border = border = float(np.median(widths))
    w = size[0]
    field_ = GradientField(rectified)
    rect = card_rect(size, wide)
    inv = np.linalg.inv(homography(quad, size, wide))
    img_size = (bgr.shape[1], bgr.shape[0])

    def runs_on(i: int, off: float) -> bool:
        """Edge evidence at this offset beyond both corners: a longer line, not the card."""
        p, q = rect[i], rect[(i + 1) % 4]
        length = float(np.linalg.norm(q - p))
        d = (q - p) / length
        n = np.array([d[1], -d[0]])  # outward normal
        # Short stretches just past both corners, sampled in a 5 px band across the offset.
        t = np.concatenate([np.linspace(-0.12, -0.05, 8), np.linspace(1.05, 1.12, 8)])
        base = p + t[:, None] * (q - p) - off * w * n
        pts = base[:, None, :] + np.arange(-2.0, 3.0)[None, :, None] * n
        g = sample(field_.g, pts[..., 0] * field_.scale, pts[..., 1] * field_.scale)
        across = np.abs(g[..., 0] * n[0] + g[..., 1] * n[1])
        along = np.abs(g[..., 0] * d[0] + g[..., 1] * d[1])
        # Count only gradients clearly across the side (an edge parallel to it), best in the band.
        v = np.clip(np.where(across > 2 * along, across, 0) / EDGE_UNIT, 0, 1).max(axis=1)
        return float(np.mean(v)) >= 0.5

    def to_photo(r_: np.ndarray) -> np.ndarray:
        # Rectified -> photo: homogeneous (x, y, 1) through the inverse homography, then divide by w.
        pts = np.column_stack([r_, np.ones(4)]) @ inv.T
        return pts[:, :2] / pts[:, 2:3]

    def ratio_dev(r_: np.ndarray) -> float:
        return abs(ratio_deviation(estimate_focal_and_ratio(to_photo(r_), img_size)[1]))

    # 3. Proposed moves: the outer edge about one border width outside (offset negative).
    proposals = {}  # side index -> outward offset (fraction of width)
    for i in range(4):
        if any(abs(x - border) <= 0.01 for x in inner[i]):
            continue  # this side shows the border line where expected
        rec.outer[i] = [(x, runs_on(i, x)) for x in peaks(profs[i], -border - 0.016, -border + 0.012, 0.5)]
        out = [x for x, longer in rec.outer[i] if not longer]
        if out:
            proposals[i] = max(out, key=lambda x: profs[i][np.argmin(np.abs(offs - x))])  # strongest peak
    rec.proposals = proposals
    if not proposals:
        off = [i for i in range(4) if not any(abs(x - border) <= 0.01 for x in inner[i])]
        rec.reason = ("every side shows the border line where expected" if not off else
                      "the edge outside runs on past the corners" if any(rec.outer[i] for i in off) else
                      "no edge one border width outside the other sides")
        return quad, []

    def apply(sides: tuple[int, ...]) -> np.ndarray:
        """Rectangle with the given sides moved outward (both end corners of each side)."""
        m = rect.copy()
        for i in sides:
            p, q = rect[i], rect[(i + 1) % 4]
            d = (q - p) / np.linalg.norm(q - p)
            n = np.array([d[1], -d[0]])
            for j in (i, (i + 1) % 4):
                m[j] = m[j] - proposals[i] * w * n
        return m

    # 4. Moves interact through the ratio (top alone makes the card taller, top + right keeps
    # it): take the largest combination that keeps the ratio at least as good.
    limit = max(0.015, ratio_dev(rect) + 0.002)
    rec.ratio_before, rec.ratio_limit = ratio_dev(rect), limit
    keys = sorted(proposals)
    combos = [tuple(k for b, k in enumerate(keys) if mask >> b & 1) for mask in range(1, 2 ** len(keys))]  # all subsets

    # max() prefers more moved sides, then the smaller ratio deviation.
    ok = [(len(c), -ratio_dev(apply(c)), c) for c in combos if ratio_dev(apply(c)) <= limit]
    if not ok:
        rec.reason = f"no move keeps the card ratio within {limit:.1%} of 63:88"
        return quad, []
    chosen = max(ok)[2]
    moved = apply(chosen)
    rec.chosen, rec.moved, rec.ratio_after = chosen, moved - wide, ratio_dev(moved)
    notes = [f"{('top', 'right', 'bottom', 'left')[i]} +{-proposals[i] * w:.0f}px" for i in chosen]
    return (to_photo(moved), notes) if notes else (quad, [])


def level_weak_side(bgr: np.ndarray, quad: np.ndarray, size: tuple[int, int], bend: Bend,
                    refinement: Refinement, record: LevelRecord | None = None) -> tuple[np.ndarray, str]:
    """Re-tilt a poorly supported top or bottom side using the printed layout.

    A side partly hidden by a stand or finger can be fitted slightly tilted. That is a
    keystone error: the print then looks level in one half of the card and tilted in the
    other. If one of top/bottom is weak and the other well supported, the weak side is
    turned about its midpoint (in the rectified card) until its half of the print is as
    level as the other half. Returns the adjusted quad and a note ("" if unchanged).

    Flow (each step may end it, with the reason in `record`):
    1. Exactly one of top/bottom must be weakly supported.
    2. The skew of the print in both halves must differ, but not by too much.
    3. Turn the weak side by that difference, both ways; keep the better one if it levels the print.
    """
    # 1. One weak side, one strong side.
    sup = {s.name: s.support for s in refinement.sides}
    rec = record if record is not None else LevelRecord(Frame(quad, size, bend))
    if not refinement.sides:
        rec.reason = "no side support measured"
        return quad, ""
    weak = min(("top", "bottom"), key=lambda n: sup.get(n, 1.0))
    strong = "bottom" if weak == "top" else "top"
    rec.weak, rec.strong, rec.support = weak, strong, (sup.get(weak, 1.0), sup.get(strong, 0.0))
    if sup.get(weak, 1.0) >= 0.9 or sup.get(strong, 0.0) < 0.9:
        rec.reason = "top and bottom are well supported" if sup.get(weak, 1.0) >= 0.9 else "top and bottom are both weak"
        return quad, ""

    # 2. Skew of the print in the top and bottom half.
    def skews(q: np.ndarray) -> tuple[float, float] | None:
        lines = content_lines(rectify(bgr, q, size, 0, bend)[0])
        if rec.lines is None and lines:  # the first call: the outline as it came in
            rec.lines = InnerLines(*lines)
        sk = lines_skew(lines, size[1])
        if sk.get("content_lines", 0) < 4 or "content_skew_top_deg" not in sk:
            return None
        return sk["content_skew_top_deg"], sk["content_skew_bottom_deg"]

    base = skews(quad)
    if base is None:
        rec.reason = "too few inner lines (4 needed, in both halves)"
        return quad, ""
    rec.before = base
    diff = (base[1] - base[0]) if weak == "bottom" else (base[0] - base[1])
    if not 0.3 <= abs(diff) <= 3.0:
        rec.reason = f"top and bottom skew differ by {abs(diff):.2f} deg (0.3 to 3 is levelled)"
        return quad, ""

    # 3. Turn the weak side about its midpoint in the rectified card, then map it back to the photo.
    rect = card_rect(size, 0)
    idx = (2, 3) if weak == "bottom" else (0, 1)
    inv = np.linalg.inv(homography(quad, size, 0))
    best = (abs(diff), quad, 0.0)
    for angle in (diff, -diff):  # sign convention of the skew vs the side: try both, keep the better
        moved = rect.copy()
        mid = rect[list(idx)].mean(axis=0)
        a = math.radians(angle)
        rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        moved[list(idx)] = (rect[list(idx)] - mid) @ rot.T + mid
        pts = np.column_stack([moved, np.ones(4)]) @ inv.T
        cand = pts[:, :2] / pts[:, 2:3]
        sk = skews(cand)
        if sk is not None and abs(sk[1] - sk[0]) < best[0] - 0.2:
            rec.after = sk
            best = (abs(sk[1] - sk[0]), cand, angle)
    if best[2] == 0.0:
        rec.reason = "turning the side does not level the print"
        return quad, ""
    rec.angle, rec.quad = best[2], best[1]
    return best[1], f"{weak} side turned {best[2]:+.2f} deg to level the print (side weakly supported)"


def anchor_to_corners(bgr: np.ndarray, quad: np.ndarray, size: tuple[int, int], margin: int, bend: Bend,
                      iterations: int = 3, record: AnchorRecord | None = None) -> tuple[Bend, list[Anchor]]:
    """Bend side ends onto the rounded corners where those are clearly visible elsewhere.

    `corners.corner_anchors` finds side ends that miss a clear rounded corner by a few px
    (a curled corner, or a side fitted to a top-loader edge next to the card). Each one adds
    a correction m * t^3 to its side's bend profile (t = 0 at the side's other end), so the
    end moves fully and the effect fades quickly along the side; the side's middle, which
    the edge fit measured, stays. Repeated on the corrected image until no anchor is left,
    because one pass moves the straight start of the side next to the corner only partly.
    Returns the bend and the anchors applied (summed per side end).
    """
    applied: dict[tuple[int, int], Anchor] = {}
    for k in range(iterations):
        rectified, coverage = rectify(bgr, quad, size, margin, bend)
        anchors = corner_anchors(rectified, coverage, size, margin,
                                 record=record.corners if record is not None and k == 0 else None)
        if not anchors:
            break
        profiles = [(0.0,)] * 4
        for a in anchors:
            # m t^3 reaches m at t = 1; for the side's start use m (1 - t)^3 = m (-t^3 + 3t^2 - 3t + 1).
            coef = np.array([1.0, 0.0, 0.0, 0.0]) if a.end == 1 else np.array([-1.0, 3.0, -3.0, 1.0])
            old = np.asarray(profiles[a.side], np.float64)
            profiles[a.side] = tuple(np.pad(old, (4 - len(old), 0)) + a.shift * coef)
            key = (a.side, a.end)
            prev = applied.get(key)
            applied[key] = Anchor(a.corner, a.side, a.end, a.shift + (prev.shift if prev else 0.0),
                                  max(a.gain, prev.gain if prev else 0.0))
        bend = bend.plus(Bend(tuple(profiles)))
    if record is not None:
        record.bend, record.anchors = bend, list(applied.values())
    return bend, list(applied.values())


def bend_and_snap(bgr: np.ndarray, quad: np.ndarray, size: tuple[int, int], margin: int, dewarp: str, snap: bool,
                  timings: dict[str, float]) -> tuple[np.ndarray, Bend, list[SideFit], list[str], SnapRecord | None]:
    """Measure and settle the bend of a quad's sides, then move sides that sit on the inner
    border line out to the card edge (`snap_to_border`) and measure the bend again if any
    moved. Returns (quad, bend, measured sides, notes of the moved sides, the snap's record)."""
    t = time.perf_counter()
    straight, _ = rectify(bgr, quad, size, margin)
    bend_sides = measure_bend(straight, size, margin)
    bend = settle_bend(bgr, quad, size, margin, choose_bend(bend_sides, size, margin, dewarp))
    timings["bend"] = timings.get("bend", 0.0) + time.perf_counter() - t
    t = time.perf_counter()
    notes: list[str] = []
    record = SnapRecord(Frame(quad, size, bend)) if snap else None
    if snap:
        quad, notes = snap_to_border(bgr, quad, size, bend, record)
    if notes:  # sides moved: measure the bend again for the new outline
        straight, _ = rectify(bgr, quad, size, margin)
        bend_sides = measure_bend(straight, size, margin)
        bend = settle_bend(bgr, quad, size, margin, choose_bend(bend_sides, size, margin, dewarp))
    timings["border_snap"] = timings.get("border_snap", 0.0) + time.perf_counter() - t
    return quad, bend, bend_sides, notes, record


def process(path: str | Path, options: Options | None = None) -> Result:
    """Load the photo at `path` and run `process_image` on it."""
    opts = options or Options()
    t0 = time.perf_counter()
    image = load_image(path, opts.work_size)
    return process_image(image, opts, load_s=time.perf_counter() - t0)


def apply_layout(analysis: Analysis, layout: Layout) -> None:
    """The layout classification's metrics and notes (also the browser's post-step, which runs
    the text detector itself)."""
    analysis.metrics["layout"] = layout.to_json()
    if layout.label == "art_only":
        analysis.warn("art_only", "no printed text: painted or art-only custom card", "info")
    elif layout.label == "partial_text":
        analysis.warn("nonstandard_layout", f"only {layout.text_lines} text lines / no title line found", "info")


def note_model_failures(analysis: Analysis) -> None:
    """An info note per optional model that failed to run (the steps ran without it)."""
    from . import models

    for name, err in models.failures().items():
        if not any(w["code"] == "model_failed" and w["message"].startswith(f"{name} ") for w in analysis.warnings):
            analysis.warn("model_failed", f"{name} model failed, ran without it ({err})", "info")


@dataclass
class Detection:
    """Steps 1-3 for one photo (`detect`): what every card extracted from it shares."""

    image: LoadedImage
    options: Options
    flat: bool
    signals: Signals | None
    candidates: list[Candidate]
    cards: list[CardHypothesis]  # primary first; empty for flat inputs and given outlines
    depth_map: np.ndarray | None
    timings: dict[str, float]
    detect_s: float  # time of steps 1-3, loading included
    mask_rounds: list[MaskRound] = field(default_factory=list)  # the masked pass's rounds, if it ran
    found: list[Found] | None = None  # what the learned card finder saw (working coordinates), None: not used
    _field: GradientField | None = None

    def field(self) -> GradientField:
        """The full-resolution gradient field for the refinement, built once per photo."""
        if self._field is None:
            self._field = GradientField(self.image.bgr)
        return self._field


def process_image(image: LoadedImage, options: Options | None = None, depth_map: np.ndarray | None = None,
                  load_s: float = 0.0) -> Result:
    """Find the card in a loaded image, straighten it and collect everything in a `Result`.

    `depth_map` (the work image's size, from `depth.depth_from_output`) is used as if the depth
    model had run here: the browser runs the model itself before this call. Without one, and
    with `options.depth`, the model runs here if it is available.

    Flow:
    1. Load the image (full resolution plus a smaller working copy for detection).
    2. Decide whether the input is already a flat card scan; then the whole image is the card.
    3. Otherwise compute edge/colour signals (optionally with a depth map) on the working copy
       and generate ranked candidate quads; the best one is refined to straight edges at full
       resolution. If nothing is found but the image has the card's shape, it is a tight crop (flat).
    4. Apply the requested quarter turns and estimate the pose (tilt, rotation, true ratio).
    5. Measure and settle the residual bend of the sides, then use the printed border as a
       ruler to move sides that sit on the inner border line (re-measuring the bend if so).
    6. Optionally level a weak top/bottom side and the printed layout (align=content/auto).
    7. Bend side ends onto clearly visible rounded corners (`anchor_to_corners`).
       Rectify: the debug image with context margin and the output card; check the rounded
       corners and cut the output to the measured corner radius (official one if unclear).
    8. Analyse the result (warnings, metrics), add the notes of the steps above, missing
       parts, layout classification and depth metrics.
    9. Optionally (occlusion=True) the occlusion mask: what covers the card. Diagnostic only.

    Which card: the primary one (rank 1), or with `options.card` / `options.at` another card of the
    photo (`select_card`); `process_cards` extracts several. The steps are `detect` (1-3, shared by
    all cards of a photo), `select_card` and `finish` (4-9, per card).

    With `options.given` the outline comes from a record (a picked or earlier outline): steps
    2, 3, 5, 6 and the corner anchor are skipped, the given quad, bend and radius are used as
    they are; quarter turns, the corner check, rectification and analysis run as usual.
    """
    det = detect(image, options, depth_map, load_s)
    seed, rank = select_card(det)
    return finish(det, seed, rank)


def process_cards(image: LoadedImage, options: Options | None = None, which: str | int = "all",
                  depth_map: np.ndarray | None = None, load_s: float = 0.0) -> list[Result]:
    """Several cards of one photo: the first `which` cards of the card list ("all": every card),
    primary first. Detection runs once; the first result equals `process_image`'s. Flat inputs and
    given outlines give one result."""
    det = detect(image, options, depth_map, load_s)
    if det.options.card != 1 or det.options.at is not None:
        raise ValueError("process_cards takes no card or at option (use process_image)")
    if not det.cards:
        return [finish(det, None, 1)]
    n = len(det.cards) if which == "all" else max(1, int(which))
    return [finish(det, k.candidate, k.rank) for k in det.cards[:n]]


def extract(det: Detection, card: int = 1, at: tuple[float, float] | None = None, on_step: OnStep = _silent) -> Result:
    """Another card of an earlier detection (the picker switching cards): `select_card` and
    `finish` with these choices, without detecting again. det.cards is shared, so a card found
    with `at` stays in the list."""
    d = dataclasses.replace(det, options=dataclasses.replace(det.options, card=card, at=at))
    seed, rank = select_card(d)
    return finish(d, seed, rank, on_step)


def select_card(det: Detection) -> tuple[int | None, int]:
    """The candidate to extract (index into det.candidates, None for flat/given) and its rank.

    options.card = N: the N-th card of the list. options.at = (x, y) (photo px): the listed card
    whose quad contains the point; else the best candidate containing the point that is card-shaped
    (looser gates than the card list: a hidden side may be completed) and does not span another
    listed card; it is added to the list. DetectionError if there is no such card.
    """
    opts = det.options
    if det.flat or opts.given is not None:
        if opts.card != 1 or opts.at is not None:
            raise DetectionError(f"{'flat input' if det.flat else 'given outline'}: there is one card only")
        return None, 1
    if opts.at is None:
        if not 1 <= opts.card <= len(det.cards):
            raise DetectionError(f"card {opts.card} asked for, {len(det.cards)} found"
                                 + (" (single card mode)" if opts.single else ""))
        k = det.cards[opts.card - 1]
        return k.candidate, k.rank
    point = det.image.to_work(np.asarray(opts.at, np.float64))
    k = card_at(det.cards, det.candidates, point, math.hypot(*det.image.work.shape[:2]))
    if k is None:
        raise DetectionError(f"no card at {opts.at[0]:g},{opts.at[1]:g}")
    if k not in det.cards:
        det.cards.append(k)
    return k.candidate, k.rank


def detect(image: LoadedImage, options: Options | None = None, depth_map: np.ndarray | None = None,
           load_s: float = 0.0, found: list[Found] | None = None, on_step: OnStep = _silent) -> Detection:
    """Steps 1-3 of `process_image`: flat or photo, depth, signals, ranked candidates, card list.
    `found`: the answer of the card finder if it ran elsewhere (the browser), as `depth_map`.
    `on_step` hears "depth" (only if the model runs here) and "cards"."""

    # 1. Loaded by the caller (`process`, or the browser from pixels). A given outline must fit the image.
    opts = options or Options()
    timings: dict[str, float] = {"load": load_s}
    t0 = time.perf_counter() - load_s
    path = image.path
    w, h = image.size
    given = opts.given
    if given is not None and given.size and tuple(given.size) != (w, h):
        how = f" (EXIF orientation applied by the {given.orientation})" if given.orientation else ""
        raise ValueError(f"{given.origin}: the outline was picked on a {given.size[0]}x{given.size[1]} image{how}, "
                         f"but {path} is {w}x{h}")

    # 2. Flat scan or photo? (A given outline is used as it is.)
    flat = given is None and (opts.flat == "yes" or (opts.flat == "auto" and looks_flat(image)))
    signals, candidates = None, []
    cards: list[CardHypothesis] = []
    mask_rounds: list[MaskRound] = []
    if flat or given is not None:
        depth_map = None
    elif depth_map is None and opts.depth:
        from . import depth as depth_mod

        if depth_mod.available():
            on_step("depth")
            t = time.perf_counter()
            try:
                depth_map = depth_mod.estimate_depth(image.work)
            except depth_mod.models.ModelFailed:
                depth_map = None  # noted below (model_failed)
            timings["depth"] = time.perf_counter() - t

    if not flat and given is None:
        on_step("cards")
    if flat or given is not None:
        found = None
    elif found is None and (opts.finder or checks(opts)) and finder.available():
        t = time.perf_counter()
        try:
            found = finder.find(image.work)
        except ModelFailed:
            found = None  # noted below (model_failed)
        timings["finder"] = time.perf_counter() - t

    # 3. Detection: signals -> candidates -> refined outline (in original image coordinates).
    if not flat and given is None:
        t = time.perf_counter()
        signals = compute_signals(image.work, depth_map)
        timings["signals"] = time.perf_counter() - t
        t = time.perf_counter()
        candidates = generate_candidates(signals, opts.skip)
        timings["candidates"] = time.perf_counter() - t
        official = opts.official and not prints.problem()
        if official:
            t = time.perf_counter()
            candidates = prints.prefer_known_print(candidates, image.work, signals)
            timings["known_print"] = time.perf_counter() - t
        t = time.perf_counter()
        h_w, w_w = signals.mag.shape
        # the masked pass appends its candidates to the list (after all others: the primary is unchanged)
        cards = (primary_card(candidates) if opts.single
                 else find_cards(candidates, math.hypot(w_w, h_w), signals, opts.masked_pass, mask_rounds, opts.skip))
        timings["cards"] = time.perf_counter() - t
        if official:
            t = time.perf_counter()
            prints.prefer_known_cards(cards, candidates, image.work, signals)
            timings["known_print"] += time.perf_counter() - t
        if found and opts.finder:
            cards = with_found(cards, candidates, signals, found)
        elif found and not prints.problem():
            cards = with_finder_outlines(cards, candidates, signals, found, lambda q: prints.similarity(image.work, q))
        if found:
            if opts.single:
                cards = cards[:1]
        if not candidates:
            if not card_shaped(image):
                raise DetectionError(f"no card-like quadrilateral found in {path}")
            flat = True  # nothing inside, but the whole image has the card's shape: a tight crop
    return Detection(image, opts, flat, signals, candidates, cards, depth_map, timings, time.perf_counter() - t0,
                     mask_rounds, found)


@dataclass
class Traced:
    """One outline of a card after the refinement (`refined`), then with the bend and the border snap (`bent`)."""

    refinement: Refinement
    quad: np.ndarray  # photo coordinates, turned by Options.rotate
    bend: Bend = field(default_factory=Bend)
    bend_sides: list[SideFit] = field(default_factory=list)
    border_notes: list[str] = field(default_factory=list)
    snap: SnapRecord | None = None
    referee_undone: str = ""  # the refinement's ratio fix, if the border snap explained the ratio instead
    candidate: Candidate | None = None  # where it started; None: flat or given
    cut: int | None = None  # the side placed beyond the photo (index in `quad`, cutoff.py)


def cut_by_print(start: Candidate) -> bool:
    """Whether it is a completed outline (cutoff.py) that the known designs have already placed."""
    return start.source.startswith("cut") and "print" in start.terms


def refined(det: Detection, start: Candidate, timings: dict[str, float], by_print: bool = False) -> Traced:
    """A coarse outline with its sides on straight edges at full resolution. `by_print`: the known designs choose among the
    edges of each side."""
    image, opts = det.image, det.options
    initial = image.to_original(start.quad)
    t = time.perf_counter()
    if "refine" in opts.skip:
        refinement = Refinement(initial, [], initial, True, "refinement skipped")
    elif start.source == "finder" or cut_by_print(start):  # no line inside the card: the edge is close, and further out is something else
        refinement = refine_quad(det.field(), initial, image.size, reach=prints.CLOSE)
    else:
        refinement = refine_quad(det.field(), initial, image.size)
    if by_print and "refine" not in opts.skip and not prints.problem():
        refinement = prints.refine_by_print(image.bgr, det.field(), initial, refinement)
    timings["refine"] = timings.get("refine", 0.0) + time.perf_counter() - t
    return Traced(refinement, rotate_quad(refinement.quad, opts.rotate), candidate=start)


def bent(det: Detection, outline: Traced, timings: dict[str, float], snapped: bool = True) -> Traced:
    """A refined outline with the bend of its sides and, unless not `snapped`, the border snap (step 5 of `process_image`).

    Flow:
      1. Residual bending, measured on a rectified copy with some context around the card, and the border as a ruler.
      2. If the refinement swapped sides to fix the card ratio, but the border snap explains the ratio: the unswapped fit.
    """
    # 1.
    opts, bgr, photo, size = det.options, det.image.bgr, det.image.size, card_size(det.options.width)
    margin = max(8, round(0.05 * size[0]))
    dewarp = "off" if "bend" in opts.skip else opts.dewarp
    snap = snapped and "border_snap" not in opts.skip and outline.cut is None  # the photo's border would be taken for the card's inner line
    refinement = outline.refinement
    quad, bend, bend_sides, notes, record = bend_and_snap(bgr, outline.quad, size, margin, dewarp, snap, timings)
    if outline.cut is not None:
        bend = Bend(tuple((0.0,) if i == outline.cut else p for i, p in enumerate(bend.profiles)))
    out = Traced(refinement, quad, bend, bend_sides, notes, record, candidate=outline.candidate, cut=outline.cut)

    # 2. The snapped alternative is the better outline when its ratio is fine.
    alt = refinement.alternative
    if alt is not None and snap:
        a_quad, a_bend, a_sides, a_notes, a_record = bend_and_snap(bgr, rotate_quad(alt.quad, opts.rotate), size, margin, dewarp, snap, timings)
        dev = ratio_deviation(estimate_focal_and_ratio(quad, photo)[1])
        a_dev = ratio_deviation(estimate_focal_and_ratio(a_quad, photo)[1])
        if a_notes and a_dev <= 0.015 and a_dev <= dev + 0.002 and a_record is not None:
            undone = refinement.note.rstrip("; ")
            alt.note = f"ratio referee undone, the border snap explains the ratio (it had: {undone})"
            a_record.note = f"replaces the refinement's ratio fix ({undone})"
            out = Traced(alt, a_quad, a_bend, a_sides, a_notes, a_record, undone, outline.candidate)

    # Report the bend of the rectified sides (more meaningful than the photo-space fit).
    for src, measured in zip(out.refinement.sides, out.bend_sides):
        src.bend = measured.bend
    return out


def checks(opts: Options) -> bool:
    """Whether the check compares outlines: `official` and `finder` already say which ones to trust."""
    return opts.check and not (opts.official or opts.finder) and "check" not in opts.skip


def note_check(analysis: Analysis, steps: Steps, opts: Options, det: Detection, no_detection: bool) -> None:
    """What the check did, and what it lacked: it never stops because something is missing."""
    if no_detection:
        return
    if (opts.official or checks(opts)) and (why := prints.problem()):
        analysis.warn("check_unavailable", f"outline not checked: {why}")
        return
    if (c := steps.check) is None:
        return
    if c.chosen:
        analysis.warn("checked", f"another outline ({c.tried[c.chosen].name}) looks more like a known card design and was taken "
                                 f"(similarity {c.tried[0].similarity:.2f} -> {c.tried[c.chosen].similarity:.2f})", "info")
    if det.found is None and not models.failures().get("finder"):
        analysis.warn("check_limited", "outline checked without the card finder, which helps with frames, sleeves and overlapping cards "
                                       "(uv run card-straightener models finder)", "info")


def note_known(analysis: Analysis, card: np.ndarray, timings: dict[str, float]) -> None:
    """A hint whether the card is a known official one or may be custom, if the model of `info` is installed. It changes nothing
    else: new sets and cards without a picture are not in the list either."""
    if not identity.available():
        return
    t = time.perf_counter()
    try:
        best = identity.by_picture(card)
    except (ModelFailed, OSError):
        return  # a failed model is noted below (model_failed)
    timings["known_card"] = time.perf_counter() - t
    if best is None or best.likeness is None:
        return
    name = f"{identity.name_of(best.card, None)}, {best.card.id}"
    analysis.metrics["known_card"] = {"id": best.card.id, "likeness": round(best.likeness, 3)}
    if best.likeness >= identity.ALIKE:
        analysis.warn("known_card", f"looks like a known card: {name} or a reprint (likeness {best.likeness:.2f})", "info")
    elif best.likeness < identity.UNLIKE:
        analysis.warn("maybe_custom", f"no known card looks like it: perhaps custom, or not in the list (closest: {name}, likeness {best.likeness:.2f})", "info")


def looks_known(bgr: np.ndarray, o: Traced, opts: Options) -> float:
    """How much the card under this outline looks like a known design."""
    size = card_size(opts.width)
    card, photo = rectify(bgr, o.quad, size, 0, o.bend)
    if o.cut is not None:
        seen = cv2.erode(cv2.resize(photo, art.SIZE, interpolation=cv2.INTER_AREA), np.ones((3, 3), np.uint8), borderValue=255) > 250
        if opts.rotate % 4:
            return 0.0  # a turned card that is cut off: not compared
        return float(prints.compared(art.edge_vector(card), seen).max())
    if opts.rotate % 4:  # the designs are upright, as the card was before the turn
        card = np.ascontiguousarray(np.rot90(card, opts.rotate % 4))
    h, w = card.shape[:2]
    return prints.similarity(card, np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32))


def bent_unspoiled(det: Detection, outline: Traced, timings: dict[str, float]) -> Traced:
    """`bent` for an outline of the check, without what makes the card clearly less like a known design: the border snap can take
    a line of the print for the card's edge, and a bend can be measured where there is none."""
    least = looks_known(det.image.bgr, outline, det.options) - check.GAIN
    out = bent(det, outline, timings)
    if looks_known(det.image.bgr, out, det.options) >= least:
        return out
    if out.border_notes:  # a side was snapped
        out = bent(det, outline, timings, snapped=False)
        if looks_known(det.image.bgr, out, det.options) >= least:
            return out
    return outline


def other_outlines(det: Detection, seed: int, timings: dict[str, float]) -> Iterator[tuple[str, Traced]]:
    """The outlines to compare with the normal one of a card, only refined and each made when it is asked for: from the
    learned finder, from the finder with the designs choosing the edges, from a search by the designs, as it takes long, and from three lines of the photo."""
    image, signals = det.image, det.signals
    card = next((k for k in det.cards if k.candidate == seed), None)
    if signals is not None and "cutoff" not in det.options.skip:
        t = time.perf_counter()
        own = [det.candidates[seed].quad, *([det.candidates[card.other].quad] if card is not None and card.other is not None else [])]
        near = own + [c.quad for c in prints.same_card(det.candidates[seed], det.candidates[:200], image.work, signals) if c.source != "crop"]
        cut = cutoff.best_completed(near, image.work, signals)
        timings["cutoff"] = timings.get("cutoff", 0.0) + time.perf_counter() - t
        if cut is not None:
            o = refined(det, cut[0], timings)
            o.cut = (cut[1] + det.options.rotate) % 4
            yield "cut", o
    if card is not None and card.other is not None:
        found = det.candidates[card.other]
        yield "finder", refined(det, found, timings)
        yield "finder+print", refined(det, found, timings, by_print=True)
    if signals is not None:
        t = time.perf_counter()
        others = [k.quad for k in det.cards if k is not card]
        start = prints.start_by_print(det.candidates[seed], card.rank if card is not None else 1, others, det.candidates, image.work, signals)
        timings["known_print"] = timings.get("known_print", 0.0) + time.perf_counter() - t
        yield "print", refined(det, start, timings, by_print=True)
        if "cutoff" not in det.options.skip:
            # last, as it is the boldest guess: three lines of the photo and its border
            t = time.perf_counter()
            cut = cutoff.best_from_lines(det.candidates[seed].quad, image.work, signals)
            timings["cutoff"] = timings.get("cutoff", 0.0) + time.perf_counter() - t
            if cut is not None:
                o = refined(det, cut[0], timings)
                o.cut = (cut[1] + det.options.rotate) % 4
                yield check.LINES, o


def finish(det: Detection, seed: int | None, rank: int = 1, on_step: OnStep = _silent) -> Result:
    """Steps 4-9 of `process_image` for one card: `seed` indexes det.candidates (None: flat or
    given). The seed goes first in the result's candidates, so the analysis describes that card.

    The refinement of the seed (the end of step 3) runs here too, since it is per card. Steps 5-7
    change the outline (`quad`, `bend`) in turn and record what they did in `steps`; from step 8
    on the outline is fixed. `on_step` hears "outline" (from the refinement on), "corners" (from step 7
    on) and, if they run, "text" and "occlusion"."""
    image, opts = det.image, det.options
    t_start = time.perf_counter()
    timings = dict(det.timings)
    path = image.path
    size = card_size(opts.width)
    w, h = image.size
    given = opts.given
    flat, signals, depth_map, cards = det.flat, det.signals, det.depth_map, det.cards
    candidates = det.candidates if not seed else [det.candidates[seed]] + [c for i, c in enumerate(det.candidates) if i != seed]

    if not flat and given is None:
        on_step("outline")

    # 3 (end) and 5. The outline: the given one, the whole image (flat), or the seed refined to straight edges, with the bend
    # and the border snap. With the check, several are made and the one most like a known design is kept.
    dbg_margin = max(8, round(0.05 * size[0]))
    steps = Steps()
    if given is not None:
        quad = np.asarray(given.quad, dtype=np.float64).reshape(4, 2)
        outline = Traced(Refinement(quad, [], quad, True, f"given: {given.origin}"), rotate_quad(quad, opts.rotate))
        if given.bend is not None and opts.dewarp != "off" and "bend" not in opts.skip:
            outline.bend = Bend.from_json(given.bend, size)  # rescaled to this output width
    elif flat:
        quad = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float64)
        outline = Traced(Refinement(quad, [], quad, True, "flat input"), rotate_quad(quad, opts.rotate))
    else:
        normal = bent(det, refined(det, candidates[0], timings, by_print=opts.official), timings)
        if checks(opts) and not prints.problem():
            t = time.perf_counter()
            steps.check = CheckRecord()
            outline = check.best_outline(normal, other_outlines(det, seed or 0, timings), lambda o: bent_unspoiled(det, o, timings),
                                         lambda o: looks_known(image.bgr, o, opts), steps.check)
            timings["check"] = time.perf_counter() - t
        else:
            outline = normal
        if outline is not normal and outline.candidate is not None:
            best = outline.candidate
            if best is not candidates[0]:
                best = dataclasses.replace(best, decisions=best.decisions or [Decision("checked", candidates[0], best.quad)])
                candidates = [best] + [c for c in candidates if c.quad is not best.quad]
        steps.snap = outline.snap
    refinement, quad, bend, bend_sides = outline.refinement, outline.quad, outline.bend, outline.bend_sides
    border_notes, referee_undone = outline.border_notes, outline.referee_undone

    # 4. The pose.
    pose = estimate_pose(quad, (w, h))

    # 6. Alignment by the printed layout.
    content_rotation = 0.0
    keystone_note = ""
    if opts.align in ("content", "auto") and not flat and given is None:
        t = time.perf_counter()
        if "level" not in opts.skip:
            steps.level = LevelRecord(Frame(quad, size, bend))
            quad, keystone_note = level_weak_side(image.bgr, quad, size, bend, refinement, steps.level)
        if "content_align" not in opts.skip:
            steps.align = AlignRecord(Frame(quad, size, bend))
            quad, content_rotation = align_to_content(image.bgr, quad, size, bend, strict=opts.align == "auto",
                                                      record=steps.align)
        pose = estimate_pose(quad, (w, h))
        timings["align"] = time.perf_counter() - t

    # 7. Side ends onto clearly visible rounded corners, then rectification, corner check and
    # final output (alpha cut-out if transparent).
    on_step("corners")
    anchors: list[Anchor] = []
    if not flat and given is None and "corner_anchor" not in opts.skip:
        t = time.perf_counter()
        steps.anchor = AnchorRecord(Frame(quad, size, bend))
        bend, anchors = anchor_to_corners(image.bgr, quad, size, dbg_margin, bend, record=steps.anchor)
        timings["corner_anchor"] = time.perf_counter() - t

    # Rectify twice: with context margin (corner check, analysis, debug images) and the output card.
    t = time.perf_counter()
    rectified_dbg, dbg_coverage = rectify(image.bgr, quad, size, dbg_margin, bend)
    card_img, coverage = rectify(image.bgr, quad, size, opts.margin, bend)
    timings["output"] = time.perf_counter() - t
    t = time.perf_counter()
    corner_checks = [] if flat or "corners" in opts.skip else evaluate_corners(rectified_dbg, dbg_coverage, size, dbg_margin)
    timings["corners"] = time.perf_counter() - t
    t = time.perf_counter()
    radius = card_radius(corner_checks)  # custom cards may be cut rounder or sharper
    if given is not None and given.radius_ratio is not None:
        radius = float(given.radius_ratio)
    shown, filled = coverage, None
    if opts.fill_missing and not flat:
        filled = fill_missing(card_img, coverage, size, opts.margin)
        if filled is not None:
            shown = np.where(filled, 255, coverage).astype(np.uint8)
    output = compose_output(card_img, shown, size, opts.margin, opts.transparent,
                            radius if radius is not None else CORNER_RADIUS_RATIO)
    if flat and image.alpha is not None and opts.transparent:
        output[..., 3] = np.minimum(output[..., 3], rectify(image.alpha, quad, size, opts.margin)[0])
    timings["output"] += time.perf_counter() - t

    # 8. Analysis: quality metrics and warnings, plus the notes collected above.
    t = time.perf_counter()
    m = opts.margin
    card_only = card_img[m:m + size[1], m:m + size[0]]
    analysis = analyze(image_size=(w, h), quad=quad, pose=pose, refinement=refinement, candidates=candidates,
                       card_bgr=card_only, rectified_dbg=rectified_dbg, dbg_margin=dbg_margin, card_size=size,
                       ratio_tolerance=opts.ratio_tolerance, bend_applied=bend.active, flat=flat)
    timings["analyze"] = time.perf_counter() - t
    if given is not None:
        # Given outline, no detection: confidence and side support do not apply.
        analysis.warnings = [x for x in analysis.warnings if x["code"] != "low_confidence"]
        analysis.metrics.pop("side_support", None)
        analysis.metrics["confidence"] = None
        analysis.warn("given", f"outline from {given.origin or 'a record'} (no detection)", "info")
        if given.radius_ratio is not None:
            analysis.metrics["corner_radius"] = radius

    if outline.cut is not None:  # the note on what is missing says more than that this side is not visible
        name = refinement.sides[(outline.cut - opts.rotate) % 4].name if refinement.sides else ""
        analysis.warnings = [x for x in analysis.warnings if not (x["code"] == "occluded_edge" and x["message"].startswith(f"{name} edge"))]

    # Notes of the steps above: what moved the outline (5-7) ...
    if border_notes:
        undone = f"; this explains the card ratio, so the refinement's ratio fix ({referee_undone}) was undone" if referee_undone else ""
        analysis.warn("border_snap", "moved onto the card edge outside the inner border line: " + ", ".join(border_notes) + undone, "info")
    if anchors:
        analysis.warn("corner_anchor", "side ends moved onto the rounded corners: "
                      + ", ".join(a.describe() for a in anchors), "info")
    if keystone_note:
        analysis.warn("content_aligned", keystone_note, "info")
    if content_rotation:
        analysis.metrics["content_rotation_deg"] = content_rotation
        analysis.warn("content_aligned", f"rotated {content_rotation:+.2f} deg to level the printed layout", "info")

    # ... the corner check ...
    if corner_checks:
        analysis.metrics["corners"] = {c.name: c.to_json() for c in corner_checks}
        analysis.metrics["corner_radius"] = radius  # None: official radius assumed
        hidden = [c.name for c in corner_checks if c.verdict == "hidden"]
        off = [f"{c.name} ({c.shift[0]:+.0f},{c.shift[1]:+.0f} px)" for c in corner_checks if c.verdict == "off"]
        if hidden:
            analysis.warn("corner_hidden", f"no rounded corner visible at {', '.join(hidden)} (finger, stand, glare?)", "info")
        if off:
            analysis.warn("corner_off", f"rounded corner fits better elsewhere at {', '.join(off)} (curled/chipped?)", "info")

    # ... and the choice of the card (several cards, a card inside a frame).
    if len(cards) > 1:
        analysis.warn("multiple_cards", f"{len(cards)} cards in the photo, extracted card {rank} "
                                        "(choose with --card / --at, all with --cards all; --single turns this off)")
    elif candidates and candidates[0].terms.get("split_from") is not None and not opts.single:
        analysis.warn("multiple_cards", "several cards side by side: extracted the best outlined one")
    if candidates and candidates[0].terms.get("demoted") is not None:
        analysis.warn("card_in_frame", "the card sits in a larger card-shaped frame (image box, window): "
                                       "took the card inside it", "info")
    if steps.check is None and candidates and candidates[0].terms.get("print_before") is not None:  # else the note "checked" says it
        analysis.warn("known_print", "the outline was chosen or moved so that the print fits a known card design "
                                     f"(similarity {candidates[0].terms['print_before']:.2f} -> {candidates[0].terms['print']:.2f})", "info")

    note_check(analysis, steps, opts, det, flat or given is not None)
    if opts.check and not flat and given is None:
        note_known(analysis, card_only, timings)
    if opts.finder and det.found is None and not flat and given is None and not models.failures().get("finder"):
        analysis.warn("finder", "card finder not available (uv run card-straightener models finder)", "info")

    # Parts of the card outside the photo.
    if not flat:
        missing, parts = missing_parts(coverage, size, opts.margin)
        analysis.metrics["missing_fraction"] = missing
        if parts:  # more specific than the frame-margin check in analyze()
            analysis.warnings = [x for x in analysis.warnings if x["code"] != "cutoff"]
            analysis.warn("cutoff", f"card not fully in the photo: {', '.join(parts)} missing "
                                    f"({missing:.1%} of the card, {'made up from what is next to it' if filled is not None else 'filled transparent' if opts.transparent else 'filled black'})"
                                    + (f"; the {SIDES[outline.cut]} side was placed beyond the photo" if outline.cut is not None else ""))
            if filled is not None:
                analysis.warn("filled", f"{filled.sum() / (size[0] * size[1]):.1%} of the card image is made up (--fill-missing)")
            elif opts.fill_missing:
                analysis.warn("not_filled", f"more than {FILL_MOST:.0%} of the width is missing: too much to make up", "info")

    # Layout classification (optional): reads the output card, may adjust the warnings.
    layout = None
    if opts.classify:
        if models.available("ocr"):
            on_step("text")
        t = time.perf_counter()
        try:
            layout = classify_layout(card_only)
        except ModelFailed:
            layout = Layout("unknown")  # noted below (model_failed)
        apply_layout(analysis, layout)
        timings["layout"] = time.perf_counter() - t

    # Depth metrics (only with a depth map).
    depth_info: dict[str, float] = {}
    if depth_map is not None:
        from . import depth as depth_mod

        depth_info = depth_mod.depth_metrics(depth_map, image.to_work(quad))

    # 9. Occlusion mask (diagnostic: it changes nothing above).
    occlusion = None
    if opts.occlusion and not flat:
        on_step("occlusion")
        t = time.perf_counter()
        occlusion = detect_occlusion(image.bgr, quad, bend, radius if radius is not None else CORNER_RADIUS_RATIO,
                                     size, opts.margin, depth_map, image.to_work(quad) if depth_map is not None else None,
                                     edge_model=opts.edge_model)
        analysis.metrics["occlusion"] = occlusion.to_json()
        if occlusion.regions:
            analysis.warn("occluded", occlusion.describe(), "info")
        if opts.edge_model and not occlusion.edge_model_used and not models.failures().get("edges"):
            analysis.warn("edge_model", "edge model not available (uv run card-straightener models edges)", "info")
        timings["occlusion"] = time.perf_counter() - t
    note_model_failures(analysis)
    timings["total"] = det.detect_s + time.perf_counter() - t_start
    return Result(Path(path), opts, image, flat, signals, candidates, refinement, quad, pose, bend, bend_sides,
                  output, rectified_dbg, dbg_margin, analysis, depth_info, layout, corner_checks, timings, occlusion, cards, rank,
                  det.mask_rounds, steps, det.found, outline.cut, filled)


def corner_error(quad: np.ndarray, truth: np.ndarray) -> float:
    """Max corner distance relative to the true card diagonal (rotation-invariant labelling)."""
    q, t = np.asarray(quad, float), np.asarray(truth, float)
    diag = math.hypot(*(t[2] - t[0]))
    best = min(np.linalg.norm(np.roll(q, k, axis=0) - t, axis=1).max() for k in range(4))
    return float(best / max(diag, 1e-9))


__all__ = ["Options", "Given", "STEPS", "Result", "DetectionError", "Detection", "process", "process_image", "process_cards",
           "detect", "select_card", "finish", "extract", "apply_layout", "corner_error", "side_lengths"]
