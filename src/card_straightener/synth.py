"""Synthetic test scenes: flat (official) card images placed into random photos.

Each scene records the exact card corners, so detection accuracy can be measured.
Variations: procedural backgrounds, 3D pose with perspective, mild bending, drop
shadow, card-stand / finger occlusion, uneven light, glare, blur, noise and JPEG.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from . import CORNER_RADIUS_RATIO
from .warp import rounded_alpha


@dataclass
class Scene:
    image: np.ndarray  # BGR
    quad: np.ndarray  # true card corners TL TR BR BL (sharp corners of the rounded rectangle)
    params: dict[str, Any] = field(default_factory=dict)
    occluder: np.ndarray | None = None  # uint8 0/255: card pixels covered by the stand or finger (None: none)


# --------------------------------------------------------------------------- backgrounds

def fractal_noise(rng: np.random.Generator, h: int, w: int, octaves: int = 5) -> np.ndarray:
    out = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = 2 ** (o + 2)
        small = rng.random((cells, max(2, int(cells * w / h)))).astype(np.float32)
        out += amp * cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
        total += amp
        amp *= 0.55
    out /= total
    return (out - out.min()) / max(float(np.ptp(out)), 1e-6)


def random_color(rng: np.random.Generator) -> np.ndarray:
    hsv = np.uint8([[[rng.integers(0, 180), rng.integers(0, 200), rng.integers(20, 240)]]])
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0].astype(np.float32)


def background(rng: np.random.Generator, h: int, w: int) -> tuple[np.ndarray, str]:
    kind = str(rng.choice(["solid", "gradient", "fractal", "wood", "fabric", "crinkle"]))
    c1, c2 = random_color(rng), random_color(rng)
    if kind == "solid":
        t = np.zeros((h, w), np.float32)
    elif kind == "gradient":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        a = rng.uniform(0, 2 * math.pi)
        t = (np.cos(a) * xx / w + np.sin(a) * yy / h)
        t = (t - t.min()) / max(float(np.ptp(t)), 1e-6)
    elif kind == "fractal":
        t = fractal_noise(rng, h, w)
    elif kind == "wood":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        warp = fractal_noise(rng, h, w, 3) * rng.uniform(10, 40)
        t = 0.5 + 0.5 * np.sin((xx * rng.uniform(0.02, 0.08)) + warp)
    elif kind == "fabric":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        p = rng.uniform(6, 30)
        t = 0.5 + 0.25 * (np.sin(xx * 2 * math.pi / p) + np.sin(yy * 2 * math.pi / p))
    else:  # crinkle: high-frequency metallic texture (like the silver foil backdrops)
        t = fractal_noise(rng, h, w, 7)
        t = np.clip(np.abs(cv2.Laplacian(t, cv2.CV_32F, ksize=5)) * 4, 0, 1)
    img = c1[None, None] * (1 - t[..., None]) + c2[None, None] * t[..., None]
    img += rng.normal(0, rng.uniform(1, 8), img.shape).astype(np.float32)
    return np.clip(img, 0, 255).astype(np.uint8), kind


# --------------------------------------------------------------------------- card pose

def rotation(rx: float, ry: float, rz: float) -> np.ndarray:
    rx, ry, rz = np.radians([rx, ry, rz])
    mx = np.array([[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]])
    my = np.array([[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]])
    mz = np.array([[math.cos(rz), -math.sin(rz), 0], [math.sin(rz), math.cos(rz), 0], [0, 0, 1]])
    return mz @ my @ mx


def project_card(rng: np.random.Generator, w: int, h: int, card_aspect: float, difficulty: float,
                 upright: bool = False) -> tuple[np.ndarray, dict]:
    """Corners of a randomly posed card (pinhole camera, f = 0.8 * long side).

    Typical hand-held photos: mostly mild tilt, occasionally strong. `upright` models a
    card in a stand (no in-plane rotation, leaning back a little).
    """
    f = 0.8 * max(w, h)
    lim = 35 * difficulty
    if upright:
        rx = float(np.clip(rng.normal(-8, 8), -lim, lim))
        ry = float(np.clip(rng.normal(0, 10 * difficulty), -lim, lim))
        rz = float(rng.normal(0, 1.5))
    else:
        rx, ry = np.clip(rng.normal(0, 14 * difficulty, 2), -lim, lim)
        rz = float(np.clip(rng.normal(0, 10 * difficulty), -25 * difficulty, 25 * difficulty))
    rot = rotation(rx, ry, rz)
    ch = 1.0
    cw = card_aspect
    corners3 = np.array([[-cw / 2, -ch / 2, 0], [cw / 2, -ch / 2, 0], [cw / 2, ch / 2, 0], [-cw / 2, ch / 2, 0]])
    z = f * ch / (rng.uniform(0.4, 0.75) * h)  # distance at which the card spans 40-75 % of the image height
    # Move the card in 3D along a random viewing ray (never shift the 2D projection: that
    # would move the principal point away from the image centre and break the camera model).
    for _ in range(50):
        target = np.array([rng.uniform(0.3, 0.7) * w, rng.uniform(0.3, 0.7) * h])
        ray = np.array([(target[0] - w / 2) / f, (target[1] - h / 2) / f, 1.0])
        pts = corners3 @ rot.T + ray * z
        quad = f * pts[:, :2] / pts[:, 2:3] + [w / 2, h / 2]  # pinhole projection, principal point at the centre
        if quad[:, 0].min() > 0.02 * w and quad[:, 0].max() < 0.98 * w and \
           quad[:, 1].min() > 0.02 * h and quad[:, 1].max() < 0.98 * h:
            break
        z *= 1.05  # too large or off-frame: move the card a little further away
    return quad, {"rx": float(rx), "ry": float(ry), "rz": float(rz), "focal": f}


def bend_card(card: np.ndarray, amount: float) -> np.ndarray:
    """Bulge the card edges in card space (corners fixed); amount = sagitta / width."""
    h, w = card.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / (w - 1), yy / (h - 1)
    s = amount * w
    # Bulge horizontally (left/right edges curve), like a card bowed around its vertical axis.
    # 4 v (1 - v) is a parabola that is 0 at top and bottom and 1 in the middle; (2u - 1) scales it from
    # -1 on the left to +1 on the right, so both side edges bow the same way by up to s pixels.
    mx = xx - s * 4 * v * (1 - v) * (2 * u - 1)
    return cv2.remap(card, mx, yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


# --------------------------------------------------------------------------- scene

def make_scene(card_bgra: np.ndarray, rng: np.random.Generator, size: tuple[int, int] = (1200, 1600),
               difficulty: float = 1.0) -> Scene:
    """Render one random scene. difficulty scales tilt, occlusion and degradation.

    Flow:
    1. Prepare the card: add a rounded alpha to opaque images, upscale small ones, maybe bend it.
    2. Pick a background and a random 3D pose; warp the card into the photo by the homography
       from its rectangle to the projected corners (the ground-truth quad).
    3. Composite: optional drop shadow under the card, then the card by its alpha.
    4. Occluders: a card-stand bar across the bottom edge, a finger over one side.
    5. Lighting: exposure gain, linear illumination gradient, optional glare spot on the card.
    6. Degradation: blur, noise and a JPEG round trip.
    """
    # 1. Card image.
    w, h = size
    params: dict[str, Any] = {}
    card = card_bgra
    if card.shape[2] == 3:
        card = np.dstack([card, rounded_alpha((card.shape[1], card.shape[0]), 0, CORNER_RADIUS_RATIO)])

    # Upscale small official images so the rendered card is not blocky.
    scale = max(1.0, 900 / card.shape[0])
    card = cv2.resize(card, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    ch_, cw_ = card.shape[:2]

    if rng.random() < 0.25 * difficulty:
        params["bend"] = float(rng.uniform(-0.02, 0.02))
        card = bend_card(card, params["bend"])

    # 2. Background, pose and the card warped into the photo.
    bg, params["background"] = background(rng, h, w)
    stand = rng.random() < 0.3 * difficulty
    quad, pose = project_card(rng, w, h, cw_ / ch_, difficulty, upright=stand)
    params.update(pose)
    src = np.array([[0, 0], [cw_, 0], [cw_, ch_], [0, ch_]], np.float32)
    hom = cv2.getPerspectiveTransform(src, quad.astype(np.float32))
    warped = cv2.warpPerspective(card, hom, (w, h), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    alpha = warped[..., 3:4].astype(np.float32) / 255

    # 3. Shadow and card composite.
    img = bg.astype(np.float32)
    if rng.random() < 0.6:  # drop shadow
        off = rng.uniform(-0.02, 0.03, 2) * h
        m = np.float32([[1, 0, off[0]], [0, 1, off[1]]])
        sh = cv2.warpAffine(warped[..., 3], m, (w, h)).astype(np.float32) / 255  # shifted card silhouette
        sh = cv2.GaussianBlur(sh, (0, 0), rng.uniform(4, 20))
        img *= (1 - 0.45 * sh)[..., None]
        params["shadow"] = True
    img = img * (1 - alpha) + warped[..., :3].astype(np.float32) * alpha

    # 4. Occluders (they do not change the ground-truth quad). Their union over the card is the
    # ground truth of the occlusion mask.
    covered = np.zeros((h, w), np.float32)

    if stand:  # card stand: a bar in front of the card's bottom edge, wider than the card
        bottom_y = quad[2:, 1].mean()
        card_h = np.linalg.norm(quad[3] - quad[0])
        bar_h = rng.uniform(0.05, 0.12) * card_h
        y0 = bottom_y - rng.uniform(0.3, 0.9) * bar_h
        x0 = quad[:, 0].min() - rng.uniform(0.05, 0.25) * card_h
        x1 = quad[:, 0].max() + rng.uniform(0.05, 0.25) * card_h
        overlay = np.zeros((h, w), np.float32)
        cv2.rectangle(overlay, (int(x0), int(y0)), (int(x1), int(y0 + bar_h)), 1.0, -1)
        overlay = cv2.GaussianBlur(overlay, (0, 0), 1.2)[..., None]
        acrylic = rng.random() < 0.4
        color = np.array([235, 235, 235], np.float32) if acrylic else random_color(rng)
        opacity = 0.35 if acrylic else 1.0
        img = img * (1 - opacity * overlay) + color * opacity * overlay
        covered = np.maximum(covered, overlay[..., 0])
        params["stand"] = "acrylic" if acrylic else "solid"
    if rng.random() < 0.15 * difficulty:  # finger over one side
        i = int(rng.integers(0, 4))
        p = quad[i] + (quad[(i + 1) % 4] - quad[i]) * rng.uniform(0.3, 0.7)
        size_f = 0.08 * np.linalg.norm(quad[2] - quad[0])
        mask = np.zeros((h, w), np.float32)
        cv2.ellipse(mask, (int(p[0]), int(p[1])), (int(size_f), int(size_f * 1.6)), float(rng.uniform(0, 180)),
                    0, 360, 1.0, -1)
        mask = cv2.GaussianBlur(mask, (0, 0), 2)[..., None]
        skin = np.array([140, 170, 220], np.float32) * rng.uniform(0.6, 1.1)
        img = img * (1 - mask) + skin * mask
        covered = np.maximum(covered, mask[..., 0])
        params["finger"] = i

    # 5. Lighting: global exposure, linear illumination gradient, glare spot.
    gain = rng.uniform(0.65, 1.25)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = rng.uniform(0, 2 * math.pi)
    grad = 1 + rng.uniform(0, 0.35) * difficulty * (np.cos(a) * (xx / w - 0.5) + np.sin(a) * (yy / h - 0.5))
    img = img * gain * grad[..., None]
    if rng.random() < 0.3 * difficulty:
        c = quad.mean(0) + rng.normal(0, 0.15, 2) * np.ptp(quad, axis=0)
        r = rng.uniform(0.05, 0.15) * h
        spot = np.exp(-(((xx - c[0]) ** 2 + (yy - c[1]) ** 2) / (2 * r ** 2)))
        img += (spot * rng.uniform(80, 200) * alpha[..., 0])[..., None]
        params["glare"] = True
    params["gain"] = float(gain)

    # 6. Camera degradation.
    if (blur := rng.uniform(0, 1.6 * difficulty)) > 0.3:
        img = cv2.GaussianBlur(img, (0, 0), blur)
    img += rng.normal(0, rng.uniform(0, 6 * difficulty), img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    q = int(rng.integers(55, 96))
    img = cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])[1], cv2.IMREAD_COLOR)
    params.update({"blur": float(blur), "jpeg": q})
    occluder = ((covered > 0.5) & (alpha[..., 0] > 0.5)).astype(np.uint8) * 255
    return Scene(img, quad.astype(np.float64), params, occluder if occluder.any() else None)
