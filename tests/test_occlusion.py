"""Occlusion mask: an occluder over the card edge is found, a clean card or a card cut off by the
photo frame gives nothing. Scenes are rendered from the procedural card face."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from card_straightener.pipeline import Options, corner_error, process  # noqa: E402
from card_straightener.warp import card_size  # noqa: E402
from test_card_straightener import fake_card  # noqa: E402

W, H = 900, 1200


def render(tmp_path: Path, name: str, quad: np.ndarray, occluder: np.ndarray | None = None,
           color=(120, 150, 210)) -> tuple[Path, np.ndarray]:
    """The card at `quad` on a calm background, optionally under an opaque polygon. Returns the
    file and the true occluded card pixels."""
    rng = np.random.default_rng(0)
    bg = np.full((H, W, 3), (95, 110, 90), np.float32)
    bg += cv2.GaussianBlur(rng.normal(0, 25, (H, W, 1)).astype(np.float32), (0, 0), 6)[..., None]
    card = fake_card()
    ch, cw = card.shape[:2]
    hom = cv2.getPerspectiveTransform(np.float32([[0, 0], [cw, 0], [cw, ch], [0, ch]]), quad.astype(np.float32))
    warped = cv2.warpPerspective(card, hom, (W, H), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    alpha = warped[..., 3:4].astype(np.float32) / 255
    img = bg * (1 - alpha) + warped[..., :3] * alpha
    covered = np.zeros((H, W), np.uint8)
    if occluder is not None:
        cv2.fillPoly(covered, [occluder.astype(np.int32)], 255, cv2.LINE_AA)
        a = cv2.GaussianBlur(covered.astype(np.float32) / 255, (0, 0), 1.2)[..., None]
        shade = np.linspace(0.85, 1.1, W, dtype=np.float32)[None, :, None]  # a little shading, like a finger
        img = img * (1 - a) + np.array(color, np.float32) * shade * a
    img = cv2.GaussianBlur(np.clip(img, 0, 255).astype(np.uint8), (0, 0), 0.7)
    path = tmp_path / f"{name}.jpg"
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
    true = ((covered > 127) & (alpha[..., 0] > 0.5)).astype(np.uint8) * 255
    return path, true


QUAD = np.array([[200, 180], [700, 200], [690, 880], [190, 860]], np.float64)


def run(path: Path):
    return process(path, Options(classify=False, occlusion=True))


def test_finger_over_the_edge(tmp_path):
    # A thumb-like polygon from the right photo border over the card's right edge.
    finger = np.array([[W, 430], [610, 450], [560, 500], [580, 560], [W, 600]])
    path, true = render(tmp_path, "finger", QUAD, finger)
    r = run(path)
    occ = r.occlusion
    assert occ is not None and occ.regions, r.analysis.warnings
    found = occ.photo_mask > 127
    t = true > 127
    recall = (found & t).sum() / t.sum()
    card = np.zeros((H, W), np.uint8)
    cv2.fillConvexPoly(card, QUAD.astype(np.int32), 1)
    false = (found & ~t & card.astype(bool)).sum() / card.sum()
    assert recall > 0.6, recall
    assert false < 0.01, false
    assert "right" in occ.regions[0].name
    assert any(w["code"] == "occluded" for w in r.analysis.warnings)
    # the mask in output geometry: card size plus margin, covered on the right
    w, h = card_size(r.options.width)
    assert occ.card_mask.shape == (h, w)
    assert occ.card_mask[:, w // 2:].sum() > 10 * occ.card_mask[:, :w // 2].sum()


def test_clean_card_gives_nothing(tmp_path):
    path, _ = render(tmp_path, "clean", QUAD)
    r = run(path)
    assert r.occlusion is not None and not r.occlusion.regions, r.occlusion.to_json()
    assert not r.occlusion.photo_mask.any()


def test_card_cut_off_by_the_frame_is_not_occluded(tmp_path):
    quad = QUAD + np.array([-200, -185])  # the top-left corner lies outside the photo
    path, _ = render(tmp_path, "cut", quad)
    r = run(path)
    assert corner_error(r.quad, quad) < 0.015  # precondition: the outline itself is right
    assert "cutoff" in r.analysis.codes
    assert r.occlusion is not None and not r.occlusion.regions, r.occlusion.to_json()


def test_occlusion_is_off_by_default(tmp_path):
    path, _ = render(tmp_path, "default", QUAD)
    r = process(path, Options(classify=False))
    assert r.occlusion is None and "occlusion" not in r.analysis.metrics


@pytest.mark.parametrize("margin", [0, 20])
def test_card_mask_follows_the_output_margin(tmp_path, margin):
    finger = np.array([[W, 430], [610, 450], [560, 500], [580, 560], [W, 600]])
    path, _ = render(tmp_path, f"margin{margin}", QUAD, finger)
    r = process(path, Options(classify=False, occlusion=True, margin=margin, width=300))
    assert r.occlusion.card_mask.shape == r.output.shape[:2]
