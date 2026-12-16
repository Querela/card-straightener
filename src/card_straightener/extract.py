from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import cv2
import numpy as np

from .geometry import QuadCandidate, detect_card_quad, edge_lengths, order_quad


STANDARD_CARD_RATIO = 63.0 / 88.0


@dataclass(frozen=True)
class ExtractionResult:
    quad: list[list[float]]
    source_size: list[int]
    output_size: list[int]
    card_size: list[int]
    margin: int
    ratio: float
    ratio_deviation: float
    ratio_warning: bool
    curved: bool
    confidence: float

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


def load_image(path: str | Path) -> np.ndarray:
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not read image: {path}")
    return apply_exif_orientation(image)


def apply_exif_orientation(image: np.ndarray) -> np.ndarray:
    # OpenCV often loses EXIF data when reading through IMREAD_COLOR; this helper
    # is intentionally file-agnostic for callers that supply already-decoded arrays.
    return image


def apply_exif_orientation_from_file(path: str | Path, image: np.ndarray) -> np.ndarray:
    try:
        from PIL import Image, ImageOps

        with Image.open(path) as pil_image:
            pil_image = ImageOps.exif_transpose(pil_image)
            oriented = cv2.cvtColor(np.asarray(pil_image.convert("RGB")), cv2.COLOR_RGB2BGR)
            return oriented
    except ImportError:
        return image
    except Exception:
        return image


def load_image_with_orientation(path: str | Path) -> np.ndarray:
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not read image: {path}")
    return apply_exif_orientation_from_file(path, image)


def _boundary_curves(
    quad: np.ndarray, contour: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, bool]:
    """Fit small edge displacements in source coordinates for Coons-style remapping."""
    quad = order_quad(quad)
    displacement: list[np.ndarray] = []
    edge_pairs = [(0, 1), (1, 2), (2, 3), (3, 0)]
    has_enough_evidence = True

    contour_points = contour.reshape(-1, 2)
    sample_count = 33

    for start_index, end_index in edge_pairs:
        start = quad[start_index]
        end = quad[end_index]
        direction = end - start
        length = float(np.linalg.norm(direction))
        if length <= 1:
            displacement.append(np.zeros((sample_count, 2), dtype=np.float32))
            continue

        unit = direction / length
        normal = np.array([-unit[1], unit[0]], dtype=np.float32)
        projections = np.dot(contour_points - start, unit)
        normal_offsets = np.dot(contour_points - start, normal)
        mask = (projections >= -length * 0.03) & (projections <= length * 1.03)
        along = projections[mask]
        offsets = normal_offsets[mask]
        if len(along) < 8:
            displacement.append(np.zeros((sample_count, 2), dtype=np.float32))
            has_enough_evidence = False
            continue

        parameters = np.clip(along / length, 0.0, 1.0)
        bins = np.linspace(0.0, 1.0, sample_count)
        curve_offsets = np.zeros(sample_count, dtype=np.float32)
        counts = np.zeros(sample_count, dtype=np.int32)
        bin_indices = np.searchsorted(bins, parameters, side="right") - 1
        bin_indices = np.clip(bin_indices, 0, sample_count - 1)
        np.add.at(curve_offsets, bin_indices, offsets)
        np.add.at(counts, bin_indices, 1)
        valid_bins = counts > 0
        curve_offsets[valid_bins] /= counts[valid_bins]
        if np.count_nonzero(valid_bins) < 5:
            displacement.append(np.zeros((sample_count, 2), dtype=np.float32))
            has_enough_evidence = False
            continue

        valid_parameters = bins[valid_bins]
        valid_offsets = curve_offsets[valid_bins]
        coefficient = np.polyfit(valid_parameters, valid_offsets, min(2, len(valid_parameters) - 1))
        fitted = np.polyval(coefficient, bins)
        fitted = np.clip(fitted, -length * 0.12, length * 0.12)
        points = start[None, :] + bins[:, None] * direction[None, :] + fitted[:, None] * normal[None, :]
        displacement.append(points.astype(np.float32))

    top = displacement[0]
    right = displacement[1]
    bottom = np.flip(displacement[2], axis=0)
    left = np.flip(displacement[3], axis=0)
    curves = (top, right, bottom, left)

    targets = (
        quad[0] + np.linspace(0.0, 1.0, sample_count)[:, None] * (quad[1] - quad[0]),
        quad[1] + np.linspace(0.0, 1.0, sample_count)[:, None] * (quad[2] - quad[1]),
        quad[2] + np.linspace(0.0, 1.0, sample_count)[:, None] * (quad[3] - quad[2]),
        quad[3] + np.linspace(0.0, 1.0, sample_count)[:, None] * (quad[0] - quad[3]),
    )
    deviation = sum(
        float(np.max(np.linalg.norm(curve - target, axis=1)))
        for curve, target in zip(curves, targets)
    )
    curved = has_enough_evidence and deviation > 1.5
    return top, right, bottom, left, curved


def _source_remap(
    source_size: tuple[int, int],
    quad: np.ndarray,
    contour: np.ndarray,
    output_width: int,
    output_height: int,
    margin: int,
    curved_remap: bool = False,
) -> tuple[np.ndarray, np.ndarray, bool]:
    """Create an inverse source map, including mild curved-boundary correction."""
    quad = order_quad(quad)
    content_width = output_width - 2 * margin
    content_height = output_height - 2 * margin
    destination = np.array(
        [
            [margin, margin],
            [margin + content_width, margin],
            [margin + content_width, margin + content_height],
            [margin, margin + content_height],
        ],
        dtype=np.float32,
    )
    transform = cv2.getPerspectiveTransform(destination, quad)
    grid_y, grid_x = np.mgrid[0:output_height, 0:output_width]
    destination_points = np.stack((grid_x, grid_y), axis=-1).astype(np.float32)
    base_source = cv2.perspectiveTransform(
        destination_points.reshape(-1, 1, 2), transform
    ).reshape(output_height, output_width, 2)

    if not curved_remap:
        map_x = base_source[..., 0]
        map_y = base_source[..., 1]
        return map_x, map_y, False

    top, right, bottom, left, curved = _boundary_curves(quad, contour)
    if not curved:
        map_x = base_source[..., 0]
        map_y = base_source[..., 1]
        return map_x, map_y, False

    u = np.clip((grid_x - margin) / max(1, content_width), 0.0, 1.0)
    v = np.clip((grid_y - margin) / max(1, content_height), 0.0, 1.0)
    top_source = _curve_at(top, u)
    right_source = _curve_at(right, v)
    bottom_source = _curve_at(bottom, u)
    left_source = _curve_at(left, v)

    top_target = quad[0] + u[..., None] * (quad[1] - quad[0])
    right_target = quad[1] + v[..., None] * (quad[2] - quad[1])
    bottom_target = quad[2] + u[..., None] * (quad[3] - quad[2])
    left_target = quad[0] + v[..., None] * (quad[3] - quad[0])

    displacement = (
        (1.0 - v[..., None]) * (top_source - top_target)
        + v[..., None] * (bottom_source - bottom_target)
        + (1.0 - u[..., None]) * (left_source - left_target)
        + u[..., None] * (right_source - right_target)
    )

    map_x = base_source[..., 0] + displacement[..., 0]
    map_y = base_source[..., 1] + displacement[..., 1]
    return map_x, map_y, True


def _curve_at(curve: np.ndarray, parameter: np.ndarray) -> np.ndarray:
    parameter = np.clip(parameter, 0.0, 1.0)
    scaled = parameter * (curve.shape[0] - 1)
    lower = np.floor(scaled).astype(np.int32)
    upper = np.minimum(lower + 1, curve.shape[0] - 1)
    weight = (scaled - lower)[..., None]
    return curve[lower] * (1.0 - weight) + curve[upper] * weight


def rounded_card_alpha(
    width: int,
    height: int,
    margin: int,
    corner_radius: int | None = None,
) -> np.ndarray:
    """Build an alpha mask containing only the rounded card, plus optional margin."""
    alpha = np.zeros((height, width), dtype=np.uint8)
    if margin >= width // 2 or margin >= height // 2:
        return alpha

    card_width = width - 2 * margin
    card_height = height - 2 * margin
    if card_width <= 0 or card_height <= 0:
        return alpha

    radius = corner_radius if corner_radius is not None else max(8, int(card_width * 0.035))
    radius = min(radius, card_width // 2, card_height // 2)
    left = margin
    top = margin
    right = margin + card_width - 1
    bottom = margin + card_height - 1

    cv2.rectangle(alpha, (left + radius, top), (right - radius, bottom), 255, -1)
    cv2.rectangle(alpha, (left, top + radius), (right, bottom - radius), 255, -1)
    cv2.ellipse(alpha, (left + radius, top + radius), (radius, radius), 180, 0, 90, 255, -1)
    cv2.ellipse(alpha, (right - radius, top + radius), (radius, radius), 270, 0, 90, 255, -1)
    cv2.ellipse(alpha, (right - radius, bottom - radius), (radius, radius), 0, 0, 90, 255, -1)
    cv2.ellipse(alpha, (left + radius, bottom - radius), (radius, radius), 90, 0, 90, 255, -1)
    return alpha


def extract_card(
    image: np.ndarray,
    *,
    width: int = 750,
    margin: int = 0,
    transparent: bool = False,
    ratio_tolerance: float = 0.05,
    corner_radius: int | None = None,
    curved_remap: bool = False,
) -> tuple[np.ndarray, ExtractionResult]:
    if width < 100:
        raise ValueError("Output width must be at least 100 pixels")
    if margin < 0:
        raise ValueError("Margin cannot be negative")
    if ratio_tolerance < 0:
        raise ValueError("Ratio tolerance cannot be negative")

    candidate = detect_card_quad(image)
    quad = order_quad(candidate.quad)
    card_width = int(width)
    card_height = int(round(card_width / STANDARD_CARD_RATIO))
    output_width = card_width + 2 * margin
    output_height = card_height + 2 * margin

    map_x, map_y, curved = _source_remap(
        (image.shape[1], image.shape[0]),
        quad,
        candidate.contour,
        output_width,
        output_height,
        margin,
        curved_remap,
    )
    if curved:
        extracted = cv2.remap(
            image,
            map_x.astype(np.float32),
            map_y.astype(np.float32),
            cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0),
        )
    else:
        destination = np.array(
            [
                [margin, margin],
                [margin + card_width, margin],
                [margin + card_width, margin + card_height],
                [margin, margin + card_height],
            ],
            dtype=np.float32,
        )
        transform = cv2.getPerspectiveTransform(quad, destination)
        extracted = cv2.warpPerspective(
            image,
            transform,
            (output_width, output_height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0),
        )

    if transparent:
        alpha = rounded_card_alpha(output_width, output_height, margin, corner_radius)
        extracted = cv2.cvtColor(extracted, cv2.COLOR_BGR2BGRA)
        extracted[..., 3] = alpha

    source_width, source_height = edge_lengths(quad)
    ratio = source_width / source_height
    if ratio > 1:
        ratio = 1.0 / ratio
    deviation = abs(ratio - STANDARD_CARD_RATIO) / STANDARD_CARD_RATIO
    warning = deviation > ratio_tolerance
    confidence = float(np.clip(candidate.score, 0.0, 1.0))
    result = ExtractionResult(
        quad=[[float(x), float(y)] for x, y in quad],
        source_size=[int(image.shape[1]), int(image.shape[0])],
        output_size=[output_width, output_height],
        card_size=[card_width, card_height],
        margin=margin,
        ratio=ratio,
        ratio_deviation=deviation,
        ratio_warning=warning,
        curved=curved,
        confidence=confidence,
    )
    return extracted, result


def save_extraction(image: np.ndarray, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), image):
        raise OSError(f"Could not write image: {path}")
