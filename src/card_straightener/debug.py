from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from .geometry import find_quad_candidates, order_quad
from .quality import analyze_quality


def _title_panel(title: str, image: np.ndarray, width: int, height: int) -> np.ndarray:
    tile = cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
    if tile.ndim == 2:
        tile = cv2.cvtColor(tile, cv2.COLOR_GRAY2BGR)
    elif tile.shape[2] == 4:
        tile = cv2.cvtColor(tile, cv2.COLOR_BGRA2BGR)
    labeled = np.zeros((height + 32, width, 3), dtype=np.uint8)
    labeled[32:, :, :] = tile
    cv2.rectangle(labeled, (0, 0), (width - 1, 31), (28, 28, 28), -1)
    cv2.putText(
        labeled,
        title,
        (8, 21),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (240, 240, 240),
        1,
        cv2.LINE_AA,
    )
    return labeled


def _draw_quad(image: np.ndarray, quad: np.ndarray, color: tuple[int, int, int], thickness: int = 3) -> np.ndarray:
    canvas = image.copy()
    points = order_quad(quad).astype(np.int32)
    cv2.polylines(canvas, [points], True, color, thickness, cv2.LINE_AA)
    for index, point in enumerate(points):
        cv2.circle(canvas, tuple(point), 7, color, -1, cv2.LINE_AA)
        cv2.putText(
            canvas,
            str(index),
            (point[0] + 5, point[1] - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            color,
            1,
            cv2.LINE_AA,
        )
    return canvas


def _edge_maps(image: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    otsu, _ = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    low = cv2.Canny(blurred, max(10, int(otsu * 0.35)), max(30, int(otsu * 0.75)))
    high = cv2.Canny(blurred, max(20, int(otsu * 0.50)), max(80, int(otsu)))
    edges = cv2.Canny(blurred, 50, 150)
    return low, high, edges


def _hough_overlay(image: np.ndarray, edge: np.ndarray) -> np.ndarray:
    canvas = image.copy()
    lines = cv2.HoughLinesP(
        edge,
        1,
        np.pi / 180,
        threshold=60,
        minLineLength=max(40, int(min(image.shape[:2]) * 0.12)),
        maxLineGap=20,
    )
    if lines is not None:
        for line in lines[:120]:
            coordinates = line.reshape(-1)
            if len(coordinates) < 4:
                continue
            x1, y1, x2, y2 = map(int, coordinates[:4])
            cv2.line(canvas, (x1, y1), (x2, y2), (0, 215, 255), 2, cv2.LINE_AA)
    return canvas


def _candidate_overlay(image: np.ndarray, candidates: list, selected: np.ndarray) -> np.ndarray:
    canvas = image.copy()
    for index, candidate in enumerate(candidates[:10]):
        color = (80, 180, 255) if index < 5 else (120, 120, 120)
        points = order_quad(candidate.quad).astype(np.int32)
        cv2.polylines(canvas, [points], True, color, 2, cv2.LINE_AA)
        cv2.putText(
            canvas,
            f"{index}:{candidate.score:.2f}",
            tuple(points[0]),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            color,
            1,
            cv2.LINE_AA,
        )
    return _draw_quad(canvas, selected, (0, 0, 255), 4)


def _grabcut_overlay(image: np.ndarray, quad: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    mask = np.full((height, width), cv2.GC_PR_BGD, dtype=np.uint8)
    points = order_quad(quad).astype(np.int32)
    cv2.fillPoly(mask, [points], cv2.GC_PR_FGD)
    center = points.mean(axis=0)
    inner = center + (points.astype(np.float32) - center) * 0.72
    cv2.fillPoly(mask, [inner.astype(np.int32)], cv2.GC_FGD)
    cv2.rectangle(mask, (0, 0), (width - 1, height - 1), cv2.GC_BGD, 15)
    foreground = np.zeros((1, 65), dtype=np.float64)
    background = np.zeros((1, 65), dtype=np.float64)
    cv2.grabCut(
        image,
        mask,
        None,
        background,
        foreground,
        2,
        cv2.GC_INIT_WITH_MASK,
    )
    region = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    region = cv2.resize(region, (width, height), interpolation=cv2.INTER_NEAREST)
    color = np.zeros_like(image)
    color[:, :, 1] = region
    overlay = cv2.addWeighted(image, 0.72, color, 0.28, 0)
    return _draw_quad(overlay, quad, (0, 0, 255), 3)


def _mask_overlay(image: np.ndarray, mask_segmenter: object | None) -> tuple[np.ndarray, dict[str, object]]:
    if mask_segmenter is None:
        return image.copy(), {"available": False}
    try:
        result = mask_segmenter.segment(image)
        mask = cv2.cvtColor(result.mask, cv2.COLOR_GRAY2BGR)
        overlay = cv2.addWeighted(image, 0.65, mask, 0.35, 0)
        overlay = _draw_quad(overlay, result.quad, (255, 0, 255), 3)
        return overlay, {
            "available": True,
            "confidence": result.confidence,
            "quad": [[float(x), float(y)] for x, y in result.quad],
        }
    except Exception as exc:
        return image.copy(), {"available": False, "error": str(exc)}


def _lighting_overlay(image: np.ndarray, quality: dict[str, object]) -> np.ndarray:
    panel = np.full((360, 480, 3), (18, 18, 18), dtype=np.uint8)
    cv2.rectangle(panel, (0, 0), (479, 359), (70, 70, 70), 1)
    entries = [
        ("blur variance", quality["blur_laplacian_variance"]),
        ("brightness", quality["brightness_mean"]),
        ("contrast", quality["contrast_std"]),
        ("shadow clipped", quality["shadow_clipped_ratio"]),
        ("highlight clipped", quality["highlight_clipped_ratio"]),
        ("rotation deg", quality["rotation_degrees"]),
        ("perspective skew", quality["perspective_skew_degrees"]),
        ("curvature residual", quality["max_edge_residual"]),
    ]
    for index, (label, value) in enumerate(entries):
        y = 36 + index * 38
        cv2.putText(
            panel,
            f"{label}: {float(value):.3f}",
            (18, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (230, 230, 230),
            1,
            cv2.LINE_AA,
        )
    return panel


def _quality_overlay(quality: dict[str, object], result: dict[str, object]) -> np.ndarray:
    panel = np.full((360, 480, 3), (18, 18, 18), dtype=np.uint8)
    entries = [
        ("detector", result.get("detector", "opencv")),
        ("ratio", quality["card_ratio"]),
        ("ratio deviation", quality["ratio_deviation"]),
        ("border cutoff", quality["border_cutoff_score"]),
        ("border margins", ", ".join(f"{value:.1f}" for value in quality["border_margins"])),
        ("warnings", ", ".join(quality["warning_categories"]) or "none"),
    ]
    for index, (label, value) in enumerate(entries):
        y = 42 + index * 48
        text = f"{label}: {value}" if label == "detector" or label == "warnings" or label == "border margins" else f"{label}: {float(value):.3f}"
        cv2.putText(
            panel,
            text[:72],
            (18, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (230, 230, 230),
            1,
            cv2.LINE_AA,
        )
    return panel


def _depth_unavailable_panel(image: np.ndarray) -> np.ndarray:
    panel = np.full((360, 480, 3), (18, 18, 18), dtype=np.uint8)
    cv2.putText(
        panel,
        "depth model unavailable",
        (46, 170),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.72,
        (210, 210, 210),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        panel,
        "no depth model is bundled",
        (82, 205),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.50,
        (150, 150, 150),
        1,
        cv2.LINE_AA,
    )
    return panel


def build_debug_grid(
    source_path: str | Path,
    original: np.ndarray,
    extracted: np.ndarray,
    result: object,
    debug_dir: str | Path,
    mask_segmenter: object | None = None,
) -> dict[str, object]:
    source_path = Path(source_path)
    debug_dir = Path(debug_dir)
    debug_dir.mkdir(parents=True, exist_ok=True)

    quad = np.asarray(result.quad, dtype=np.float32)
    candidates = find_quad_candidates(original)
    candidate_contour = candidates[0].contour if candidates else None
    quality = analyze_quality(original, quad, candidate_contour).to_dict()
    result_record = result.to_json()
    result_dict = json.loads(result_record)

    cv2.imwrite(str(debug_dir / "original.jpg"), original)
    output_suffix = ".png" if extracted.ndim == 3 and extracted.shape[2] == 4 else ".jpg"
    cv2.imwrite(str(debug_dir / f"corrected{output_suffix}"), extracted)

    low_edges, high_edges, hough_edges = _edge_maps(original)
    hough_overlay = _hough_overlay(original, hough_edges)
    candidate_overlay = _candidate_overlay(original, candidates, quad)
    grabcut_overlay = _grabcut_overlay(original, quad)
    mask_overlay, mask_info = _mask_overlay(original, mask_segmenter)
    hull_overlay = original.copy()
    for candidate in candidates[:10]:
        hull = cv2.convexHull(candidate.contour.astype(np.float32).astype(np.int32))
        cv2.polylines(hull_overlay, [hull], True, (255, 180, 0), 2, cv2.LINE_AA)

    original_panel = _draw_quad(original, quad, (0, 255, 0), 4)
    lighting_panel = _lighting_overlay(original, quality)
    quality_panel = _quality_overlay(quality, result_dict)

    panels = [
        ("1-original-selected", original_panel),
        ("2-canny-low", low_edges),
        ("3-canny-high", high_edges),
        ("4-hough-lines", hough_overlay),
        ("5-four-point-candidates", candidate_overlay),
        ("6-convex-hulls", hull_overlay),
        ("7-grabcut", grabcut_overlay),
        ("8-visual-mask", mask_overlay),
        ("9-lighting", lighting_panel),
        ("10-quality", quality_panel),
        ("11-final-card", extracted),
        ("12-depth-unavailable", _depth_unavailable_panel(original)),
    ]

    tile_width = 480
    tile_height = 360
    grid_columns = 4
    grid_rows = 3
    grid = np.zeros(
        (grid_rows * (tile_height + 32), grid_columns * tile_width, 3),
        dtype=np.uint8,
    )
    for index, (title, panel) in enumerate(panels):
        row = index // grid_columns
        column = index % grid_columns
        tile = _title_panel(title, panel, tile_width, tile_height)
        y = row * (tile_height + 32)
        x = column * tile_width
        grid[y:y + tile_height + 32, x:x + tile_width] = tile

    grid_path = debug_dir / "grid.jpg"
    cv2.imwrite(str(grid_path), grid)

    cv2.imwrite(str(debug_dir / "convex-hulls.jpg"), hull_overlay)

    analysis = {
        "source": str(source_path),
        "grid": str(grid_path),
        "result": result_dict,
        "quality": quality,
        "mask": mask_info,
        "candidate_count": len(candidates),
        "candidates": [
            {
                "score": candidate.score,
                "area": candidate.area,
                "ratio": candidate.ratio,
                "quad": [[float(x), float(y)] for x, y in candidate.quad],
            }
            for candidate in candidates[:20]
        ],
    }
    analysis_path = debug_dir / "analysis.json"
    analysis_path.write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return analysis
