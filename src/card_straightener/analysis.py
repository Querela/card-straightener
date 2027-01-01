"""Measurements and warnings for an extracted card.

Everything here is a heuristic with a named warning code, so results can be filtered
and compared across runs:

==================  =============================================================
code                meaning
==================  =============================================================
ratio               detected card shape differs from 63:88 (wrong quad or non-card)
low_confidence      weak winner or close runner-up hypothesis
cutoff              card touches or leaves the image border (lists missing corners/edges)
multiple_cards      several cards side by side; the best outlined one was extracted
card_in_frame       the card sits in a larger card-shaped frame (image box, window), which was left out
known_print         with --official: the outline was chosen or moved so that the print fits a known design
checked             another outline looked clearly more like a known design and was taken (check.py)
check_limited       the card finder's model is not installed, so fewer outlines were compared
check_unavailable   the data of the known designs is missing or damaged
known_card          with the check and the model identity: the known card that it looks like (a hint)
maybe_custom        with the check and the model identity: no known card looks like it (a hint)
filled, not_filled  with --fill-missing: a strip outside the photo was made up, or why not
border_snap         a side sat on the inner border line and was moved onto the card edge
corner_anchor       a side's end was moved onto a clearly visible rounded corner (curled corner)
corner_hidden       corner evaluator (corners.py): no rounded corner outline visible (finger, stand)
corner_off          corner evaluator: the rounded outline fits clearly better a few px away
occluded_edge       a side has little edge evidence (stand, finger, sleeve, glare)
occluded            occlusion mask (occlusion.py, --occlusion): something covers part of the card
curved_edge         a side bulges: card is bent or the lens distorts
heavy_tilt          strong 3D perspective, resolution along one axis is poor
rotated             large in-plane rotation
no_background       almost no background around the card (pre-cropped image?)
extra_content       the quad likely includes background or misses part of the card
glare               many clipped highlights on the card
dark / bright       exposure problems
low_contrast        flat image
blurry              little fine detail
uneven_light        strong low-frequency illumination gradient
content_skew        long text bars / boxes inside the card are not horizontal
art_only            no printed text: painted / art-only custom card (layout.py)
nonstandard_layout  some text, but not the usual card layout (layout.py)
==================  =============================================================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from . import CARD_RATIO
from .geometry import Pose, ratio_deviation, side_lengths
from .refine import Refinement


@dataclass
class Analysis:
    metrics: dict[str, Any] = field(default_factory=dict)
    warnings: list[dict[str, str]] = field(default_factory=list)

    def warn(self, code: str, message: str, severity: str = "warn") -> None:
        self.warnings.append({"code": code, "severity": severity, "message": message})

    @property
    def codes(self) -> list[str]:
        return [w["code"] for w in self.warnings]


def analysis_size(card_bgr: np.ndarray) -> np.ndarray:
    """The card at the width the lighting is measured at (750 px)."""
    h, w = card_bgr.shape[:2]
    scale = 750.0 / w
    return cv2.resize(card_bgr, (750, round(h * scale)), interpolation=cv2.INTER_AREA) if abs(scale - 1) > 0.01 else card_bgr


def glare_mask(img: np.ndarray) -> np.ndarray:
    """Glare: near-white, low saturation pixels (specular reflections on foil/sleeves), as bool."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return (hsv[..., 2] >= 245) & (hsv[..., 1] < 40)


def lighting_metrics(card_bgr: np.ndarray) -> dict[str, float]:
    """Exposure, contrast, glare, sharpness and illumination evenness of the rectified card."""
    img = analysis_size(card_bgr)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2Lab)
    l = lab[..., 0].astype(np.float32) * (100.0 / 255.0)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())  # variance of the Laplacian: high = much fine detail
    low = cv2.GaussianBlur(l, (0, 0), img.shape[1] / 8)  # only the low-frequency illumination remains
    return {
        "brightness": float(l.mean()),
        "contrast": float(l.std()),
        "glare_frac": float(glare_mask(img).mean()),
        "shadow_frac": float((l < 5).mean()),
        "sharpness": sharp,
        "illumination_range": float((np.percentile(low, 95) - np.percentile(low, 5)) / max(l.mean(), 1.0)),
    }


def content_lines(card_bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """The long, roughly horizontal line segments inside the rectified card (text bars, boxes):
    ((N, 4) x0 y0 x1 y1, (N,) angles in degrees, 0 = horizontal). None without any segment."""
    h, w = card_bgr.shape[:2]
    gray = cv2.GaussianBlur(cv2.cvtColor(card_bgr, cv2.COLOR_BGR2GRAY), (0, 0), 1.0)
    found = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD).detect(gray)[0]
    if found is None:
        return None
    seg = found.reshape(-1, 4).astype(np.float64)
    dx, dy = seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1]
    length = np.hypot(dx, dy)
    ang = np.degrees(np.arctan2(dy, dx))
    ang = (ang + 90) % 180 - 90  # -90..90, 0 = horizontal
    ymid = (seg[:, 1] + seg[:, 3]) / 2
    xmid = (seg[:, 0] + seg[:, 2]) / 2
    keep = ((length > 0.2 * w) & (np.abs(ang) < 8) & (ymid > 0.04 * h) & (ymid < 0.96 * h)
            & (xmid > 0.1 * w) & (xmid < 0.9 * w))
    return seg[keep], ang[keep]


def content_skew(card_bgr: np.ndarray) -> dict[str, float]:
    """Angle of long horizontal structures inside the rectified card (`content_lines`).

    On a correctly rectified card these are exactly horizontal. A consistent angle means
    rotation/perspective error; a top/bottom difference means a keystone (tilt) error.
    """
    return lines_skew(content_lines(card_bgr), card_bgr.shape[0])


def lines_skew(lines: tuple[np.ndarray, np.ndarray] | None, h: int) -> dict[str, float]:
    """The skew of `content_lines` on a card of height h: their number, the mean angle (weighted by
    length) and that of the lines in the top and the bottom half."""
    if lines is None:
        return {}
    seg, a = lines
    if len(a) < 2:
        return {"content_lines": len(a)}
    l, y = np.hypot(seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1]), (seg[:, 1] + seg[:, 3]) / 2
    out = {"content_lines": len(a), "content_skew_deg": float(np.average(a, weights=l))}
    top, bottom = y < h / 2, y >= h / 2
    if top.any() and bottom.any():
        out["content_skew_top_deg"] = float(np.average(a[top], weights=l[top]))
        out["content_skew_bottom_deg"] = float(np.average(a[bottom], weights=l[bottom]))
    return out


def frame_margins(quad: np.ndarray, image_size: tuple[int, int]) -> dict[str, float]:
    """Distance from the card to the image border on each side, relative to the card size."""
    w, h = image_size
    q = np.asarray(quad)
    card = float(np.mean(side_lengths(q)))
    return {
        "top": float(q[:, 1].min() / card),
        "right": float((w - q[:, 0].max()) / card),
        "bottom": float((h - q[:, 1].max()) / card),
        "left": float(q[:, 0].min() / card),
    }


def boundary_contrast(rectified: np.ndarray, card_size: tuple[int, int], margin: int) -> dict[str, float]:
    """Colour difference between the card's outer band and the ring just outside it, per side.

    A real card edge separates card from background; if both look alike, the quad may sit
    inside the card (missing border) or outside it (extra background).
    """
    lab = cv2.cvtColor(rectified, cv2.COLOR_BGR2Lab).astype(np.float32)
    w, h = card_size
    m = margin
    b = max(2, int(0.015 * w))
    gap = max(1, int(0.004 * w))
    bands = {
        "top": (lab[m + gap:m + gap + b, m + b:m + w - b], lab[m - gap - b:m - gap, m + b:m + w - b]),
        "bottom": (lab[m + h - gap - b:m + h - gap, m + b:m + w - b], lab[m + h + gap:m + h + gap + b, m + b:m + w - b]),
        "left": (lab[m + b:m + h - b, m + gap:m + gap + b], lab[m + b:m + h - b, m - gap - b:m - gap]),
        "right": (lab[m + b:m + h - b, m + w - gap - b:m + w - gap], lab[m + b:m + h - b, m + w + gap:m + w + gap + b]),
    }
    out = {}
    for name, (inner, outer) in bands.items():
        if inner.size == 0 or outer.size == 0:
            out[name] = float("nan")
            continue
        axis = 0 if name in ("top", "bottom") else 1
        # Compare along the side (position by position), then take the median difference.
        di = np.median(inner, axis=axis)
        do = np.median(outer, axis=axis)
        out[name] = float(np.median(np.linalg.norm(di - do, axis=1)))
    return out


def analyze(*, image_size: tuple[int, int], quad: np.ndarray, pose: Pose, refinement: Refinement,
            candidates: list, card_bgr: np.ndarray, rectified_dbg: np.ndarray, dbg_margin: int,
            card_size: tuple[int, int], ratio_tolerance: float, bend_applied: bool,
            flat: bool = False) -> Analysis:
    """Collect metrics and warnings (codes in the module docstring) for the extracted card.

    Flow:
    1. Shape: perspective-corrected ratio vs 63:88, focal length, rotation and tilt.
    2. Confidence: winning candidate score, gap to the best clearly different runner-up and the
       weakest refined side support.
    3. Photo checks (skipped for flat scans): frame margins (cut-off, no background), occluded
       and bent sides, heavy tilt or rotation, and the colour contrast across each side.
    4. Card content: skew of long horizontal lines in the print.
    5. Lighting: glare, exposure, contrast, sharpness and uneven illumination.
    """
    # 1. Shape and pose.
    a = Analysis()
    dev = ratio_deviation(pose.ratio)
    a.metrics.update({
        "ratio": pose.ratio, "ratio_expected": CARD_RATIO, "ratio_deviation": dev,
        "focal_px": pose.focal, "focal_estimated": pose.focal_estimated,
        "rotation_2d_deg": pose.rotation_2d, "tilt_3d_deg": pose.tilt_3d,
    })
    if abs(dev) > ratio_tolerance:
        a.warn("ratio", f"card ratio {pose.ratio:.3f} deviates {dev:+.1%} from 63:88 ({CARD_RATIO:.3f})")

    # 2. Hypothesis confidence: winner score and gap to the best clearly different runner-up.
    best = candidates[0] if candidates else None
    if best is not None:
        # Candidate quads live in working coordinates: compare relative to the card size.
        tol = 0.05 * float(np.mean(side_lengths(best.quad)))
        runner = next((c for c in candidates[1:] if np.abs(c.quad - best.quad).max() > tol), None)
        gap = (best.score - runner.score) / max(best.score, 1e-9) if runner else 1.0
        a.metrics.update({"candidate_score": best.score, "candidate_source": best.source,
                          "candidate_gap": gap, "candidate_terms": best.terms})

    # Side support: the share of each side with a visible edge (none known without a refinement).
    support = [s.support for s in refinement.sides] if refinement.sides else [0, 0, 0, 0]
    a.metrics["side_support"] = dict(zip(("top", "right", "bottom", "left"), support))

    # Weakest side (x1.2, capped at 1) times the winner score relative to 0.5 (a solid score).
    conf = 1.0 if flat else float(np.clip(min(support) * 1.2, 0, 1) * np.clip((best.score if best else 0) / 0.5, 0, 1))
    a.metrics["confidence"] = conf
    if not flat and conf < 0.45:
        a.warn("low_confidence", f"detection confidence {conf:.2f}")
    if not refinement.accepted:
        a.warn("low_confidence", f"edge refinement rejected: {refinement.note}")

    # 3. Photo checks: framing, sides, pose and boundary contrast.
    if not flat:
        # Framing: distance of the card to the photo's borders.
        margins = frame_margins(quad, image_size)
        a.metrics["frame_margins"] = margins
        cut = [k for k, v in margins.items() if v < 0.002]
        if cut:
            a.warn("cutoff", f"card touches/leaves the image at: {', '.join(cut)}")
        elif all(v < 0.02 for v in margins.values()):
            a.warn("no_background", "almost no background around the card")

        # Sides: how much of each is visible, and the strongest bend.
        for s in refinement.sides:
            if s.support < 0.6:
                a.warn("occluded_edge", f"{s.name} edge only {s.support:.0%} visible (stand, finger, glare?)")
        bends = {s.name: s.bend for s in refinement.sides}
        a.metrics["bend"] = bends
        a.metrics["edge_rms_px"] = {s.name: s.rms for s in refinement.sides}
        worst = max(bends.items(), key=lambda kv: abs(kv[1])) if bends else ("", 0.0)
        if abs(worst[1]) > 0.004:
            a.warn("curved_edge", f"{worst[0]} edge bends {worst[1]:+.1%} of its length"
                   + (" (corrected)" if bend_applied else ""), "info" if bend_applied else "warn")

        # Pose: steep views and turned cards.
        if pose.tilt_3d > 35:
            a.warn("heavy_tilt", f"card plane tilted {pose.tilt_3d:.0f} deg towards the camera axis")
        if abs(pose.rotation_2d) > 20:
            a.warn("rotated", f"card rotated {pose.rotation_2d:+.0f} deg in the image", "info")

        # Colour contrast across each side; a side at the photo's border has no surroundings to compare.
        contrast = boundary_contrast(rectified_dbg, card_size, dbg_margin)
        a.metrics["boundary_contrast"] = contrast
        weak = [k for k, v in contrast.items() if np.isfinite(v) and v < 4.0
                and margins.get(k, 1) > 0.01]
        if weak:
            a.warn("extra_content", f"card and surroundings look alike at: {', '.join(weak)}")

    # 4. Printed layout skew.
    skew = content_skew(card_bgr)
    a.metrics["content"] = skew
    if "content_skew_deg" in skew and skew["content_lines"] >= 3 and abs(skew["content_skew_deg"]) > 0.6:
        a.warn("content_skew", f"inner horizontal lines tilted {skew['content_skew_deg']:+.1f} deg "
               f"over {skew['content_lines']} lines (rectification or bend error?)")

    # 5. Lighting.
    light = lighting_metrics(card_bgr)
    a.metrics["lighting"] = light
    if light["glare_frac"] > 0.03:
        a.warn("glare", f"{light['glare_frac']:.1%} of the card is clipped highlight")
    if light["brightness"] < 25:
        a.warn("dark", f"mean lightness {light['brightness']:.0f}/100")
    elif light["brightness"] > 85:
        a.warn("bright", f"mean lightness {light['brightness']:.0f}/100")
    if light["contrast"] < 10:
        a.warn("low_contrast", f"lightness std {light['contrast']:.1f}")
    if light["sharpness"] < 60:
        a.warn("blurry", f"Laplacian variance {light['sharpness']:.0f}")
    if light["illumination_range"] > 0.6:
        a.warn("uneven_light", f"illumination varies {light['illumination_range']:.0%} across the card")
    return a
