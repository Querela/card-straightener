"""The drawing: black lines on white, with a width per role."""

from __future__ import annotations

import cv2
import numpy as np

from .lines import ellipse

SCALE = 2  # the drawing's size relative to the working picture, for smooth lines in print
WIDER = 0.5  # px by which `draw` makes lines wider than asked for (measured)
RIM = 23  # width in px of the band around the subject's border that can be its outline
ALONG = 0.8  # cosine of the largest angle between an outline and the subject's border


def roles(lines: np.ndarray, subject: np.ndarray | None, rim: float = RIM) -> list[np.ndarray]:
    """The lines as [outline of the subject, inside it, background]. Without a subject every line
    counts as inside. Near the border only lines that run along it are the outline; texture that
    crosses it would make the thick line bumpy."""
    none = np.zeros_like(lines)
    if subject is None:
        return [none, lines, none]
    band = cv2.dilate(subject, ellipse(rim)) - cv2.erode(subject, ellipse(rim))
    outline = lines & band & _along(lines, subject, rim)
    rest = lines & (1 - outline)
    return [outline, rest & subject, rest & (1 - subject)]


def _along(lines: np.ndarray, subject: np.ndarray, rim: float) -> np.ndarray:
    """Where the lines run parallel to the subject's border (1), from the main direction of the
    lines around each pixel."""
    def slopes(mask: np.ndarray, blur: float) -> list[np.ndarray]:
        soft = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), blur)
        return [cv2.Sobel(soft, cv2.CV_32F, *d, ksize=3) for d in ((1, 0), (0, 1))]
    gx, gy = slopes(lines, rim / 12)
    xx, yy, xy = (cv2.GaussianBlur(v, (0, 0), rim / 4) for v in (gx * gx, gy * gy, gx * gy))
    line = 0.5 * np.arctan2(2 * xy, xx - yy)  # across the line
    bx, by = slopes(subject, rim / 2)
    across = np.abs(np.cos(line) * bx + np.sin(line) * by)
    return (across >= ALONG * np.hypot(bx, by)).astype(np.uint8)


def over_colors(flat: np.ndarray, drawing: np.ndarray, hints: np.ndarray | None = None) -> np.ndarray:
    """The flat colours with the drawing on top (a posterized picture), in the drawing's size; `hints` (BGRA) lie between them."""
    big = cv2.resize(flat, drawing.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    big = cv2.medianBlur(big, 5)  # rounds the pixel steps
    if hints is not None:
        big[hints[..., 3] > 0] = hints[hints[..., 3] > 0][:, :3]
    return cv2.multiply(big, cv2.cvtColor(drawing, cv2.COLOR_GRAY2BGR), scale=1 / 255)


def draw(parts: list[np.ndarray], widths: list[float]) -> np.ndarray:
    """One grey picture, `SCALE` times as large; widths in px of the working picture."""
    h, w = parts[0].shape
    out = np.zeros((SCALE * h, SCALE * w), np.uint8)
    for part, width in zip(parts, widths):
        big = cv2.resize(part, (SCALE * w, SCALE * h), interpolation=cv2.INTER_NEAREST)
        out |= cv2.dilate(big, ellipse(SCALE * width))

    # Blur and steep contrast: rounds the pixel steps, but keeps a crisp edge.
    soft = cv2.GaussianBlur(out * 255, (0, 0), 2.2).astype(np.float32)
    return 255 - np.clip((soft - 95) * 4, 0, 255).astype(np.uint8)
