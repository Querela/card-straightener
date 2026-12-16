from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class QuadCandidate:
    quad: np.ndarray
    contour: np.ndarray
    area: float
    ratio: float
    score: float
    scale: float


def order_quad(points: np.ndarray) -> np.ndarray:
    """Return points as top-left, top-right, bottom-right, bottom-left."""
    points = np.asarray(points, dtype=np.float32).reshape(4, 2)
    sums = points.sum(axis=1)
    differences = np.diff(points, axis=1).reshape(-1)
    return np.array(
        [
            points[np.argmin(sums)],
            points[np.argmin(differences)],
            points[np.argmax(sums)],
            points[np.argmax(differences)],
        ],
        dtype=np.float32,
    )


def edge_lengths(quad: np.ndarray) -> tuple[float, float]:
    quad = np.asarray(quad, dtype=np.float32).reshape(4, 2)
    width = (float(np.linalg.norm(quad[0] - quad[1])) + float(np.linalg.norm(quad[3] - quad[2]))) / 2
    height = (float(np.linalg.norm(quad[0] - quad[3])) + float(np.linalg.norm(quad[1] - quad[2]))) / 2
    return width, height


def resize_for_processing(image: np.ndarray, max_dimension: int = 1600) -> tuple[np.ndarray, float]:
    height, width = image.shape[:2]
    scale = min(1.0, max_dimension / max(height, width))
    if scale == 1.0:
        return image, 1.0
    resized = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return resized, scale


def _four_point_contour(contour: np.ndarray) -> np.ndarray | None:
    perimeter = cv2.arcLength(contour, True)
    for epsilon in (0.015, 0.025, 0.035, 0.05):
        approximation = cv2.approxPolyDP(contour, epsilon * perimeter, True)
        if len(approximation) == 4:
            quad = order_quad(approximation.reshape(-1, 2))
            if cv2.isContourConvex(approximation):
                return quad

    rect = cv2.minAreaRect(contour)
    quad = cv2.boxPoints(rect)
    quad = order_quad(quad)
    if cv2.isContourConvex(quad.astype(np.int32)):
        return quad
    return None


def find_quad_candidates(image: np.ndarray, working_max_dimension: int = 1600) -> list[QuadCandidate]:
    working, scale = resize_for_processing(image, working_max_dimension)
    gray = cv2.cvtColor(working, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 9, 75, 75)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    otsu, _ = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    candidates: list[np.ndarray] = []
    binary_masks = [
        cv2.Canny(blurred, max(20, int(otsu * 0.5)), max(80, int(otsu))),
        cv2.Canny(blurred, 10, 30),
        cv2.Canny(blurred, 30, 100),
        cv2.Canny(blurred, 50, 150),
        cv2.Canny(blurred, 100, 220),
        cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1],
        cv2.adaptiveThreshold(
            blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 35, 11
        ),
    ]

    for mask in binary_masks:
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        candidates.extend(contours)

    image_area = float(working.shape[0] * working.shape[1])
    standard_ratio = 63.0 / 88.0
    result: list[QuadCandidate] = []
    seen_quads: set[tuple[int, int, int, int]] = set()

    for contour in candidates:
        area = float(cv2.contourArea(contour))
        if area < image_area * 0.015 or area > image_area * 0.98:
            continue

        quad = _four_point_contour(contour)
        if quad is None:
            continue

        width, height = edge_lengths(quad)
        if height <= 0 or width <= 0:
            continue
        ratio = width / height
        if ratio > 1:
            ratio = 1.0 / ratio

        short_side = min(width, height)
        if short_side < min(working.shape[:2]) * 0.12:
            continue

        key = tuple(sorted((int(round(x)), int(round(y))) for x, y in quad))
        flat_key = tuple(value for point in key for value in point)
        if flat_key in seen_quads:
            continue
        seen_quads.add(flat_key)

        area_score = min(1.0, area / (image_area * 0.55))
        ratio_score = max(0.0, 1.0 - abs(ratio - standard_ratio) / 0.25)
        filling = area / image_area
        edge_score = min(1.0, filling * 1.8)
        score = 0.48 * area_score + 0.42 * ratio_score + 0.10 * edge_score

        height, width = working.shape[:2]
        boundary_margin_x = max(2.0, width * 0.02)
        boundary_margin_y = max(2.0, height * 0.02)
        boundary_count = sum(
            1
            for x, y in quad
            if x <= boundary_margin_x
            or x >= width - boundary_margin_x
            or y <= boundary_margin_y
            or y >= height - boundary_margin_y
        )
        outside_count = sum(
            1
            for x, y in quad
            if x < -width * 0.03
            or x > width * 1.03
            or y < -height * 0.03
            or y > height * 1.03
        )
        if outside_count >= 2:
            continue
        if filling > 0.65 and boundary_count >= 3:
            score -= 0.65
        elif filling > 0.35 and boundary_count >= 3:
            score -= 0.50
        center_x = float(np.mean(quad[:, 0]))
        center_y = float(np.mean(quad[:, 1]))
        normalized_distance = np.hypot(
            (center_x - width / 2) / (width / 2),
            (center_y - height / 2) / (height / 2),
        )
        if normalized_distance < 0.14:
            score += 0.08

        original_quad = quad / scale
        original_contour = contour.astype(np.float32) / scale
        result.append(
            QuadCandidate(
                quad=original_quad.astype(np.float32),
                contour=original_contour,
                area=area / (scale * scale),
                ratio=ratio,
                score=float(score),
                scale=scale,
            )
        )

    result.sort(key=lambda item: item.score, reverse=True)
    return result


def detect_card_quad(image: np.ndarray) -> QuadCandidate:
    candidates = find_quad_candidates(image)
    if not candidates:
        raise RuntimeError("No plausible card quadrilateral found")
    return candidates[0]
