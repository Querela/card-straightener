"""Records of the steps that adjust the outline on the rectified card (plan 27).

Border snap, levelling, the alignment by the printed layout and the corner anchor each measure
something on the rectified card and then move the outline, or leave it. A record keeps what the
step saw, what it did and, when nothing moved, why. The records are for the debug pictures
(`layers.py`, `debug.steps_image`) and a compact manifest entry; no step reads them.

Every record holds the `Frame` its step worked in: later steps change the quad and the bend, so
card coordinates only mean something together with the outline of that moment. Card coordinates
are output pixels without margin: x in [0, w], y in [0, h].
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import CORNER_RADIUS_RATIO
from .outline import SIDES, OutlineModel
from .warp import Bend, bend_offset, rectify


@dataclass
class Frame:
    """The outline a step started from: the rectified card it looked at is `picture(bgr, margin)`."""

    quad: np.ndarray  # photo coordinates, TL TR BR BL
    size: tuple[int, int]  # card size in output pixels (w, h)
    bend: Bend = field(default_factory=Bend)

    def model(self, radius_ratio: float = CORNER_RADIUS_RATIO) -> OutlineModel:
        return OutlineModel(np.asarray(self.quad, np.float64), self.size, self.bend, radius_ratio * self.size[0])

    def to_photo(self, pts: np.ndarray) -> np.ndarray:
        """Card coordinates -> photo, as the rectification samples them (bend included)."""
        return self.model().to_photo(pts)

    def to_card(self, pts: np.ndarray) -> np.ndarray:
        """Photo -> card coordinates, the inverse of `to_photo` (the bend by fixed-point iteration:
        it is a few px and changes slowly, so three rounds are far below a pixel)."""
        target = self.model().to_card(pts)
        if not self.bend.active:
            return target
        w, h = self.size
        p = target
        for _ in range(3):
            p = target - np.stack(bend_offset(self.bend, p[:, 0] / w, p[:, 1] / h), 1)
        return p

    def picture(self, bgr: np.ndarray, margin: int) -> np.ndarray:
        return rectify(bgr, self.quad, self.size, margin, self.bend)[0]


@dataclass
class InnerLines:
    """The long, roughly horizontal lines inside the card (`analysis.content_lines`)."""

    segments: np.ndarray  # (N, 4): x0 y0 x1 y1, card coordinates
    angles: np.ndarray  # (N,) degrees, 0 = horizontal


@dataclass
class SnapRecord:
    """`pipeline.snap_to_border`. Offsets are fractions of the card width, positive = inside."""

    frame: Frame
    offsets: np.ndarray = field(default_factory=lambda: np.zeros(0))
    profiles: list[np.ndarray] = field(default_factory=list)  # edge strength (0..1) per side
    inner: list[list[float]] = field(default_factory=lambda: [[] for _ in range(4)])  # inner line peaks per side
    border: float | None = None  # the border width the sides agree on
    outer: list[list[tuple[float, bool]]] = field(default_factory=lambda: [[] for _ in range(4)])
    # ^ peaks about one border width outside, per side: (offset, runs on past the corners: rejected)
    proposals: dict[int, float] = field(default_factory=dict)  # side -> offset it could move to
    chosen: tuple[int, ...] = ()  # the sides that were moved
    ratio_before: float | None = None  # |deviation| from 63:88
    ratio_after: float | None = None
    ratio_limit: float | None = None  # largest |deviation| a move may have
    moved: np.ndarray | None = None  # the moved rectangle, card coordinates
    reason: str = ""  # why nothing moved
    note: str = ""  # e.g. the refinement's ratio fix undone

    def outer_edges(self, i: int, apart: float = 4.0) -> list[tuple[float, bool, bool]]:
        """The edges outside side i for drawing: (offset, runs on, moved here). A wide edge gives
        several peaks next to each other: only one per `apart` px is kept, the used one first."""
        used = self.proposals.get(i) if i in self.chosen else None
        kept: list[tuple[float, bool, bool]] = []
        for off, longer in sorted(self.outer[i], key=lambda e: (e[0] != used, e[1])):
            if all(abs(off - k[0]) * self.frame.size[0] >= apart for k in kept):
                kept.append((off, longer, off == used))
        return kept

    def to_json(self) -> dict[str, Any]:
        w = self.frame.size[0]
        return {"border": None if self.border is None else round(self.border, 4),
                "proposed": {SIDES[i]: round(-o * w, 1) for i, o in sorted(self.proposals.items())},
                "moved": [SIDES[i] for i in self.chosen], "reason": self.reason}


@dataclass
class LevelRecord:
    """`pipeline.level_weak_side`: a weak top or bottom side turned to level its half of the print."""

    frame: Frame
    weak: str = ""  # the side with less support, and the one it is compared with
    strong: str = ""
    support: tuple[float, float] | None = None  # (weak, strong)
    lines: InnerLines | None = None
    before: tuple[float, float] | None = None  # skew (top, bottom) in degrees
    after: tuple[float, float] | None = None
    angle: float = 0.0
    quad: np.ndarray | None = None  # the outline after the step (photo), when it was turned
    reason: str = ""

    def to_json(self) -> dict[str, Any]:
        return {"weak": self.weak, "angle": round(float(self.angle), 3), "reason": self.reason}


@dataclass
class AlignRecord:
    """`pipeline.align_to_content`: the outline rotated until the printed layout is level."""

    frame: Frame
    strict: bool = False  # align=auto: only a clear, consistent skew
    lines: InnerLines | None = None
    skew: dict[str, float] = field(default_factory=dict)  # as `analysis.content_skew`
    angle: float = 0.0  # rotation applied, degrees
    quad: np.ndarray | None = None
    reason: str = ""

    def to_json(self) -> dict[str, Any]:
        return {"angle": round(float(self.angle), 3), "reason": self.reason}


@dataclass
class CornerFit:
    """The best position of the rounded corner template at one corner (`corners.corner_anchors`)."""

    name: str
    points: np.ndarray | None = None  # the template there, card coordinates (None: not looked at)
    shift: tuple[float, float] = (0.0, 0.0)  # px (x, y), outward positive
    arc: float = 0.0  # support of the arc and of the weaker straight part (0..3 each)
    lines: float = 0.0
    gain: float = 0.0  # score gained over the outline's own corner
    moved: list[str] = field(default_factory=list)  # the sides whose end this corner moves
    reason: str = ""  # why it moves none


@dataclass
class AnchorRecord:
    """`pipeline.anchor_to_corners`; `corners`: what the first round saw (later ones only finish the move)."""

    frame: Frame
    corners: list[CornerFit] = field(default_factory=list)
    anchors: list[Any] = field(default_factory=list)  # corners.Anchor, summed over the rounds
    bend: Bend | None = None  # after the step

    def to_json(self) -> dict[str, Any]:
        return {"moved": [a.describe() for a in self.anchors],
                "corners": {c.name: c.reason or "moved" for c in self.corners}}


@dataclass
class Tried:
    """One outline that the check compared."""

    name: str  # normal | cut | finder | finder+print | print | cut (lines)
    outline: Any  # pipeline.Traced
    similarity: float  # with the most similar known design


@dataclass
class CheckRecord:
    """`check.best_outline`: the outlines compared with the known designs."""

    tried: list[Tried] = field(default_factory=list)  # the normal one first
    chosen: int = 0  # index in `tried`
    reason: str = ""  # why the normal one stayed

    def to_json(self) -> dict[str, Any]:
        return {"similarity": {t.name: round(t.similarity, 3) for t in self.tried},
                "chosen": self.tried[self.chosen].name if self.tried else None, "reason": self.reason}


@dataclass
class Steps:
    """The records of one result; None: the step did not run (flat or given outline, switched off)."""

    check: CheckRecord | None = None
    snap: SnapRecord | None = None
    level: LevelRecord | None = None
    align: AlignRecord | None = None
    anchor: AnchorRecord | None = None

    def to_json(self) -> dict[str, Any]:
        return {k: r.to_json() for k in ("check", "snap", "level", "align", "anchor") if (r := getattr(self, k)) is not None}


__all__ = ["Frame", "InnerLines", "SnapRecord", "LevelRecord", "AlignRecord", "CornerFit", "AnchorRecord", "Tried", "CheckRecord", "Steps"]
