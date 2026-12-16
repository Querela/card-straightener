from __future__ import annotations

from dataclasses import asdict, dataclass

import cv2
import numpy as np

from .geometry import edge_lengths, order_quad


STANDARD_CARD_RATIO = 63.0 / 88.0


@dataclass(frozen=True)
class QualityReport:
    blur_laplacian_variance: float
    brightness_mean: float
    contrast_std: float
    shadow_clipped_ratio: float
    highlight_clipped_ratio: float
    card_ratio: float
    ratio_deviation: float
    rotation_degrees: float
    perspective_skew_degrees: float
    left_right_height_asymmetry: float
    max_edge_residual: float
    border_cutoff_score: float
    border_margins: list[float]
    exterior_background_ratio: float
    warning_categories: list[str]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _side_residual(quad: np.ndarray) -> float:
    residual = 0.0
    for start_index, end_index in ((0, 1), (1, 2), (2, 3), (3, 0)):
        start = quad[start_index]
        end = quad[end_index]
        direction = end - start
        length = float(np.linalg.norm(direction))
        if length <= 1:
            continue
        unit = direction / length
        normal = np.array([-unit[1], unit[0]], dtype=np.float32)
        for parameter in (0.25, 0.5, 0.75):
            point = start + parameter * direction
            residual = max(residual, float(abs(np.dot(point - start, normal))))
    return residual


def analyze_quality(
    image: np.ndarray,
    quad: np.ndarray,
    contour: np.ndarray | None = None,
) -> QualityReport:
    quad = order_quad(quad)
    height, width = image.shape[:2]

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    contrast = float(gray.std())
    shadow_ratio = float(np.mean(gray <= 8))
    highlight_ratio = float(np.mean(gray >= 247))

    card_width, card_height = edge_lengths(quad)
    ratio = card_width / card_height
    if ratio > 1:
        ratio = 1.0 / ratio
    ratio_deviation = abs(ratio - STANDARD_CARD_RATIO) / STANDARD_CARD_RATIO

    top_angle = float(np.degrees(np.arctan2(quad[1, 1] - quad[0, 1], quad[1, 0] - quad[0, 0])))
    bottom_angle = float(
        np.degrees(np.arctan2(quad[2, 1] - quad[3, 1], quad[2, 0] - quad[3, 0]))
    )
    left_height = float(np.linalg.norm(quad[3] - quad[0]))
    right_height = float(np.linalg.norm(quad[2] - quad[1]))
    asymmetry = abs(left_height - right_height) / max(left_height, right_height, 1.0)

    horizontal_skew = abs(top_angle - bottom_angle)
    left_angle = float(
        np.degrees(np.arctan2(quad[3, 0] - quad[0, 0], quad[3, 1] - quad[0, 1]))
    )
    right_angle = float(
        np.degrees(np.arctan2(quad[2, 0] - quad[1, 0], quad[2, 1] - quad[1, 1]))
    )
    perspective_skew = abs(left_angle - right_angle) + horizontal_skew * 0.5

    outside_count = sum(
        1
        for x, y in quad
        if x < 0 or x > width or y < 0 or y > height
    )
    cutoff = outside_count / 4.0

    min_x = max(0.0, float(quad[:, 0].min()))
    max_x = min(float(width), float(quad[:, 0].max()))
    min_y = max(0.0, float(quad[:, 1].min()))
    max_y = min(float(height), float(quad[:, 1].max()))
    margins = [
        min_y,
        float(width) - max_x,
        float(height) - max_y,
        min_x,
    ]

    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillConvexPoly(mask, quad.astype(np.int32), 255)
    expanded = order_quad(
        (quad.mean(axis=0) + (quad - quad.mean(axis=0)) * 1.08).astype(np.float32)
    )
    exterior = np.zeros((height, width), dtype=np.uint8)
    cv2.fillConvexPoly(exterior, expanded.astype(np.int32), 255)
    exterior = cv2.subtract(exterior, mask)
    if np.any(exterior):
        exterior_pixels = gray[exterior > 0]
        exterior_background_ratio = float(
            np.mean(exterior_pixels < 8)
            + np.mean(exterior_pixels > 247)
        )
    else:
        exterior_background_ratio = 0.0

    max_residual = _side_residual(quad)
    if contour is not None:
        contour_points = contour.reshape(-1, 2)
        contour_residual = 0.0
        for start_index, end_index in ((0, 1), (1, 2), (2, 3), (3, 0)):
            start = quad[start_index]
            end = quad[end_index]
            direction = end - start
            length = float(np.linalg.norm(direction))
            if length <= 1:
                continue
            unit = direction / length
            normal = np.array([-unit[1], unit[0]], dtype=np.float32)
            projections = np.dot(contour_points - start, unit)
            offsets = np.dot(contour_points - start, normal)
            mask_along = (projections >= -length * 0.03) & (projections <= length * 1.03)
            nearby = mask_along & (np.abs(offsets) <= length * 0.12)
            if np.any(nearby):
                residual_offsets = offsets[nearby]
                median_offset = float(np.median(residual_offsets))
                contour_residual = max(
                    contour_residual,
                    float(np.percentile(np.abs(residual_offsets - median_offset), 95)),
                )
        max_residual = max(max_residual, contour_residual)

    warnings: list[str] = []
    if blur < 50:
        warnings.append("poor_lighting")
    if shadow_ratio > 0.10 or highlight_ratio > 0.10:
        warnings.append("poor_lighting")
    if ratio_deviation > 0.05:
        warnings.append("low_card_ratio_confidence")
    if cutoff > 0.0:
        warnings.append("border_cutoff")
    if min(margins) < 8:
        warnings.append("missing_background_margin")
    if asymmetry > 0.08 or abs(top_angle) > 12:
        warnings.append("heavy_tilt")
    if max_residual > max(card_width, card_height) * 0.015:
        warnings.append("curved_edge")

    return QualityReport(
        blur_laplacian_variance=blur,
        brightness_mean=brightness,
        contrast_std=contrast,
        shadow_clipped_ratio=shadow_ratio,
        highlight_clipped_ratio=highlight_ratio,
        card_ratio=ratio,
        ratio_deviation=ratio_deviation,
        rotation_degrees=top_angle,
        perspective_skew_degrees=perspective_skew,
        left_right_height_asymmetry=asymmetry,
        max_edge_residual=max_residual,
        border_cutoff_score=cutoff,
        border_margins=[float(value) for value in margins],
        exterior_background_ratio=min(1.0, exterior_background_ratio),
        warning_categories=warnings,
    )
