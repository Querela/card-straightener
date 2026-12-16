from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .geometry import QuadCandidate, edge_lengths, order_quad


STANDARD_CARD_RATIO = 63.0 / 88.0


@dataclass(frozen=True)
class MaskResult:
    mask: np.ndarray
    confidence: float
    quad: np.ndarray
    candidate: QuadCandidate


def resolve_model_path(path: str | Path, project_root: str | Path) -> Path:
    model_path = Path(path)
    if not model_path.is_absolute():
        model_path = Path(project_root) / model_path
    return model_path.resolve()


class VisualCardSegmenter:
    """Reusable ONNX visual mask session for a project-relative segmentation model."""

    def __init__(
        self,
        model_path: str | Path,
        project_root: str | Path,
        *,
        threshold: float = 0.5,
        mask_class: int = 1,
        input_size: int = 512,
    ) -> None:
        if threshold < 0 or threshold > 1:
            raise ValueError("Mask threshold must be between 0 and 1")
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise RuntimeError(
                "ONNX visual masking requires onnxruntime. Run with the extract_card.py uv environment."
            ) from exc

        self.model_path = resolve_model_path(model_path, project_root)
        if not self.model_path.is_file():
            raise FileNotFoundError(f"Visual mask model does not exist: {self.model_path}")
        self.threshold = threshold
        self.mask_class = mask_class
        self.input_size = input_size
        self.session = ort.InferenceSession(
            str(self.model_path),
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name
        self.input_shape = self.session.get_inputs()[0].shape

    def segment(self, image: np.ndarray) -> MaskResult:
        height, width = image.shape[:2]
        model_height = self.input_size
        model_width = self.input_size
        if isinstance(self.input_shape, list) and len(self.input_shape) >= 4:
            if isinstance(self.input_shape[2], int) and self.input_shape[2] > 0:
                model_height = self.input_shape[2]
            if isinstance(self.input_shape[3], int) and self.input_shape[3] > 0:
                model_width = self.input_shape[3]

        resized = cv2.resize(
            image,
            (model_width, model_height),
            interpolation=cv2.INTER_LINEAR,
        )
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        tensor = np.transpose(rgb.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]

        output = self.session.run(None, {self.input_name: tensor})[0]
        probability = _extract_output_channel(output, self.mask_class)
        probability = cv2.resize(
            probability,
            (width, height),
            interpolation=cv2.INTER_LINEAR,
        )
        mask = np.where(probability >= self.threshold, 255, 0).astype(np.uint8)
        confidence = float(np.mean(probability[mask > 0])) if np.any(mask) else 0.0

        quad_candidate = quad_from_mask(mask, image.shape)
        if quad_candidate is None:
            raise RuntimeError("Visual mask did not contain a plausible card quadrilateral")
        quad, candidate, mask_confidence = quad_candidate
        confidence = max(confidence, mask_confidence)
        return MaskResult(
            mask=mask,
            confidence=confidence,
            quad=quad,
            candidate=candidate,
        )


def _extract_output_channel(output: np.ndarray, mask_class: int) -> np.ndarray:
    array = np.asarray(output, dtype=np.float32)
    array = np.squeeze(array)
    if array.ndim == 2:
        channel = array
    elif array.ndim == 3:
        if array.shape[0] in (1, 2, 3, 4) and array.shape[1] > 8 and array.shape[2] > 8:
            if array.shape[0] == 1:
                channel = array[0]
            elif mask_class < array.shape[0]:
                channel = array[mask_class]
            else:
                channel = array[1 if array.shape[0] > 1 else 0]
        elif array.shape[-1] in (1, 2, 3, 4) and array.shape[0] > 8 and array.shape[1] > 8:
            channel = array[..., mask_class] if mask_class < array.shape[-1] else array[..., -1]
        else:
            channel = array[mask_class] if array.shape[0] > mask_class else array.reshape(-1)[0]
    else:
        raise ValueError(f"Unsupported visual mask output shape: {array.shape}")

    if channel.min() < 0 or channel.max() > 1:
        channel = 1.0 / (1.0 + np.exp(-np.clip(channel, -20, 20)))
    return channel.astype(np.float32)


def infer_card_mask(
    image: np.ndarray,
    model_path: str | Path,
    project_root: str | Path,
    *,
    threshold: float = 0.5,
    mask_class: int = 1,
    input_size: int = 512,
) -> MaskResult:
    segmenter = VisualCardSegmenter(
        model_path,
        project_root,
        threshold=threshold,
        mask_class=mask_class,
        input_size=input_size,
    )
    return segmenter.segment(image)


def quad_from_mask(
    mask: np.ndarray,
    image_shape: tuple[int, ...],
) -> tuple[np.ndarray, QuadCandidate, float] | None:
    """Convert a binary card mask to a ranked convex four-point candidate."""
    mask = np.asarray(mask)
    if mask.ndim != 2:
        return None

    binary = np.where(mask > 127, 255, 0).astype(np.uint8)
    kernel = np.ones((max(5, binary.shape[0] // 100), max(5, binary.shape[1] // 100)), np.uint8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)

    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    image_height, image_width = image_shape[:2]
    image_area = float(image_height * image_width)
    selected: tuple[np.ndarray, np.ndarray, float] | None = None

    for contour in contours:
        area = float(cv2.contourArea(contour))
        if area < image_area * 0.015:
            continue
        hull = cv2.convexHull(contour)
        perimeter = cv2.arcLength(hull, True)
        approximation = None
        for epsilon in (0.01, 0.015, 0.02, 0.025, 0.03, 0.04, 0.05):
            candidate = cv2.approxPolyDP(hull, epsilon * perimeter, True)
            if len(candidate) == 4:
                approximation = candidate.reshape(-1, 2).astype(np.float32)
                break
        if approximation is None:
            rect = cv2.minAreaRect(hull)
            approximation = cv2.boxPoints(rect).astype(np.float32)

        quad = order_quad(approximation)
        width, height = edge_lengths(quad)
        if width <= 0 or height <= 0:
            continue
        ratio = width / height
        if ratio > 1:
            ratio = 1.0 / ratio
        if ratio < 0.62 or ratio > 0.82:
            continue
        outside_count = sum(
            1
            for x, y in quad
            if x < -image_width * 0.03
            or x > image_width * 1.03
            or y < -image_height * 0.03
            or y > image_height * 1.03
        )
        if outside_count >= 1:
            continue

        filling = area / image_area
        ratio_score = max(0.0, 1.0 - abs(ratio - STANDARD_CARD_RATIO) / 0.12)
        area_score = min(1.0, filling / 0.55)
        score = 0.60 * area_score + 0.40 * ratio_score
        confidence = float(np.clip(score, 0.0, 1.0))
        ranked = (quad, hull, confidence)
        if selected is None or confidence > selected[2]:
            selected = ranked

    if selected is None:
        return None
    quad, hull, confidence = selected
    width, height = edge_lengths(quad)
    ratio = width / height
    if ratio > 1:
        ratio = 1.0 / ratio
    candidate = QuadCandidate(
        quad=quad,
        contour=hull.astype(np.float32),
        area=float(cv2.contourArea(hull)),
        ratio=ratio,
        score=confidence,
        scale=1.0,
    )
    return quad, candidate, confidence
