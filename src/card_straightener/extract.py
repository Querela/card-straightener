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
    detector: str = "opencv"
    mask_confidence: float = 0.0
    mask_error: str = ""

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


def expand_card_quad(
    quad: np.ndarray,
    candidate_area: float,
    candidate_ratio: float,
    source_width: int,
    source_height: int,
    border_expand: float = 0.0,
) -> np.ndarray:
    """Expand a selected card hull slightly to recover border pixels."""
    quad = order_quad(quad)
    image_area = float(source_width * source_height)
    filling = max(0.0, candidate_area / image_area)
    ratio_deviation = abs(candidate_ratio - STANDARD_CARD_RATIO) / STANDARD_CARD_RATIO
    center = quad.mean(axis=0)

    raw_width, raw_height = edge_lengths(quad)

    if border_expand > 1.0:
        vertical_factor = border_expand
        horizontal_factor = border_expand
    elif raw_width > raw_height:
        target_height = raw_width / STANDARD_CARD_RATIO
        vertical_factor = min(2.0, max(1.0, target_height / raw_height))
        horizontal_factor = 1.06
    elif filling < 0.20:
        vertical_factor = 1.18 if ratio_deviation > 0.04 else 1.10
        horizontal_factor = vertical_factor
    elif filling < 0.35:
        vertical_factor = 1.12
        horizontal_factor = 1.12
    elif filling < 0.50:
        vertical_factor = 1.06
        horizontal_factor = 1.06
    else:
        vertical_factor = 1.03
        horizontal_factor = 1.03

    for vertical_factor, horizontal_factor in (
        (vertical_factor, horizontal_factor),
        (1.12, 1.12),
        (1.08, 1.08),
        (1.05, 1.05),
        (1.03, 1.03),
        (1.0, 1.0),
    ):
        expanded = np.zeros_like(quad)
        expanded[:, 0] = center[0] + (quad[:, 0] - center[0]) * horizontal_factor
        expanded[:, 1] = center[1] + (quad[:, 1] - center[1]) * vertical_factor
        outside_count = sum(
            1
            for x, y in expanded
            if x < -source_width * 0.03
            or x > source_width * 1.03
            or y < -source_height * 0.03
            or y > source_height * 1.03
        )
        if outside_count <= 1:
            return expanded.astype(np.float32)
    return quad


def refine_quad_for_occlusion(
    image: np.ndarray,
    quad: np.ndarray,
    candidate_ratio: float,
) -> np.ndarray:
    """Use foreground/background fitting to recover a border hidden by a holder."""
    height, width = image.shape[:2]
    quad = order_quad(quad)
    xs = np.clip(quad[:, 0].astype(np.int32), 0, width - 1)
    ys = np.clip(quad[:, 1].astype(np.int32), 0, height - 1)
    x0 = max(0, int(xs.min()) - 24)
    y0 = max(0, int(ys.min()) - 24)
    x1 = min(width, int(xs.max()) + 25)
    y1 = min(height, int(ys.max()) + 25)
    if x1 - x0 < 40 or y1 - y0 < 40:
        return quad

    roi = image[y0:y1, x0:x1]
    mask = np.full((roi.shape[0], roi.shape[1]), cv2.GC_PR_BGD, dtype=np.uint8)
    local = quad - np.array([x0, y0], dtype=np.float32)
    cv2.fillPoly(mask, [local.astype(np.int32)], cv2.GC_PR_FGD)

    center = local.mean(axis=0)
    inner = center + (local - center) * 0.72
    cv2.fillPoly(mask, [inner.astype(np.int32)], cv2.GC_FGD)
    cv2.rectangle(
        mask,
        (0, 0),
        (roi.shape[1] - 1, roi.shape[0] - 1),
        cv2.GC_BGD,
        20,
    )

    background_model = np.zeros((1, 65), dtype=np.float64)
    foreground_model = np.zeros((1, 65), dtype=np.float64)
    cv2.grabCut(
        roi,
        mask,
        None,
        background_model,
        foreground_model,
        3,
        cv2.GC_INIT_WITH_MASK,
    )
    foreground = np.where(
        (mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD),
        255,
        0,
    ).astype(np.uint8)
    contours, _ = cv2.findContours(
        foreground,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    if not contours:
        return quad

    hull = cv2.convexHull(max(contours, key=cv2.contourArea))
    perimeter = cv2.arcLength(hull, True)
    refined = None
    for epsilon in (0.01, 0.015, 0.02, 0.025, 0.03, 0.04, 0.05):
        approximation = cv2.approxPolyDP(hull, epsilon * perimeter, True)
        if len(approximation) == 4:
            refined = approximation.reshape(-1, 2).astype(np.float32)
            break
    if refined is None:
        rect = cv2.minAreaRect(hull)
        refined = cv2.boxPoints(rect)

    refined = order_quad(refined + np.array([x0, y0], dtype=np.float32))
    width_value, height_value = edge_lengths(refined)
    if width_value <= 0 or height_value <= 0:
        return quad
    refined_ratio = width_value / height_value
    if refined_ratio > 1:
        refined_ratio = 1.0 / refined_ratio

    original_deviation = abs(candidate_ratio - STANDARD_CARD_RATIO) / STANDARD_CARD_RATIO
    refined_deviation = abs(refined_ratio - STANDARD_CARD_RATIO) / STANDARD_CARD_RATIO
    if refined_deviation + 0.02 >= original_deviation:
        return quad
    return refined


def extract_card(
    image: np.ndarray,
    *,
    width: int = 750,
    margin: int = 0,
    transparent: bool = False,
    ratio_tolerance: float = 0.05,
    corner_radius: int | None = None,
    curved_remap: bool = False,
    border_expand: float = 0.0,
    mask_segmenter: object | None = None,
    mask_mode: str = "fallback",
) -> tuple[np.ndarray, ExtractionResult]:
    if width < 100:
        raise ValueError("Output width must be at least 100 pixels")
    if margin < 0:
        raise ValueError("Margin cannot be negative")
    if ratio_tolerance < 0:
        raise ValueError("Ratio tolerance cannot be negative")

    candidate = detect_card_quad(image)
    detector = "opencv"
    mask_confidence = 0.0
    mask_result = None
    mask_error = ""

    if mask_segmenter is not None:
        if mask_mode not in {"fallback", "primary"}:
            raise ValueError("Mask mode must be 'fallback' or 'primary'")
        try:
            mask_result = mask_segmenter.segment(image)
        except (RuntimeError, ValueError, cv2.error) as exc:
            # OpenCV remains a usable fallback if a model cannot produce a valid mask.
            mask_result = None
            mask_error = str(exc)

        candidate_ratio_deviation = (
            abs(candidate.ratio - STANDARD_CARD_RATIO) / STANDARD_CARD_RATIO
        )
        use_mask = mask_mode == "primary" or (
            mask_result is not None
            and (
                candidate.score < 0.65
                or candidate_ratio_deviation > 0.05
            )
        )
        if use_mask and mask_result is not None:
            candidate = mask_result.candidate
            detector = "visual-mask"
            mask_confidence = mask_result.confidence
    quad = expand_card_quad(
        order_quad(candidate.quad),
        candidate.area,
        candidate.ratio,
        int(image.shape[1]),
        int(image.shape[0]),
        border_expand,
    )
    ratio_deviation = abs(candidate.ratio - STANDARD_CARD_RATIO) / STANDARD_CARD_RATIO
    if border_expand <= 0 and ratio_deviation > 0.06:
        refined = refine_quad_for_occlusion(image, quad, candidate.ratio)
        if not np.allclose(refined, quad):
            quad = refined
            measured_width, measured_height = edge_lengths(quad)
            source_ratio = measured_width / measured_height
            if source_ratio > 1:
                source_ratio = 1.0 / source_ratio
        else:
            source_ratio = candidate.ratio
    else:
        source_ratio = candidate.ratio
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

    ratio = source_ratio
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
        detector=detector,
        mask_confidence=mask_confidence,
        mask_error=mask_error,
    )
    return extracted, result


def save_extraction(image: np.ndarray, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), image):
        raise OSError(f"Could not write image: {path}")
