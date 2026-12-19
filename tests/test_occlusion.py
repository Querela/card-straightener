"""Occlusion mask: an occluder over the card edge is found, a clean card or a card cut off by the
photo frame gives nothing. Scenes are rendered from the procedural card face."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from card_straightener import edge_model  # noqa: E402
from card_straightener.pipeline import Options, corner_error, process  # noqa: E402
from card_straightener.warp import card_size  # noqa: E402
from test_card_straightener import fake_card  # noqa: E402

W, H = 900, 1200


def render(tmp_path: Path, name: str, quad: np.ndarray, occluder: np.ndarray | None = None,
           color=(120, 150, 210), clear: np.ndarray | None = None, stripes: bool = False) -> tuple[Path, np.ndarray]:
    """The card at `quad` on a calm background, optionally under an opaque polygon or a clear
    one (`clear`: only its outline darkens a little, its inside barely tints). `stripes` adds
    vertical lines to the background and to the card's top border. Returns the file and the
    true occluded card pixels."""
    rng = np.random.default_rng(0)
    bg = np.full((H, W, 3), (95, 110, 90), np.float32)
    bg += cv2.GaussianBlur(rng.normal(0, 25, (H, W, 1)).astype(np.float32), (0, 0), 6)[..., None]
    card = fake_card()
    if stripes:  # like wooden planks behind a holo card: lines that end at the card's edge
        for x in range(30, W, 70):
            cv2.line(bg, (x, 0), (x, H), (50, 60, 45), 3)
        for x in range(12, card.shape[1], 9):
            cv2.line(card, (x, 3), (x, 22), (20, 150, 200, 255), 2)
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
    if clear is not None:
        cv2.fillPoly(covered, [clear.astype(np.int32)], 255)
        tint = (covered > 127)[..., None]
        img = np.where(tint, img * 0.94 + 15, img)
        rim = np.zeros((H, W), np.uint8)
        cv2.polylines(rim, [clear.astype(np.int32)], True, 255, 2, cv2.LINE_AA)
        a = (rim.astype(np.float32) / 255 * 0.7)[..., None]
        img = img * (1 - a) + np.array((60, 60, 60), np.float32) * a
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


def bottom_y(x: float) -> float:
    """The card's bottom edge in the photo (between QUAD's bottom corners)."""
    (x0, y0), (x1, y1) = QUAD[3], QUAD[2]
    return y0 + (x - x0) / (x1 - x0) * (y1 - y0)


def test_clear_stand_lip_is_not_marked(tmp_path):
    # A clear acrylic stand whose body (the lip) covers a strip along the card's bottom edge, with
    # two hooks rising above it. Only the hooks' outer sides cross the outline, so no pair of
    # crossings encloses a hook; the lip strip between them is deliberately not marked (on real
    # photos an edge along the outline taken for a lip marked strips that were not covered).
    a, b = 300, 580
    stand = np.array([[a, bottom_y(a) - 40], [a + 12, bottom_y(a + 12) - 40], [a + 12, bottom_y(a + 12) - 14],
                      [b - 12, bottom_y(b - 12) - 14], [b - 12, bottom_y(b - 12) - 40], [b, bottom_y(b) - 40],
                      [b + 25, 1000], [a - 25, 1000]])
    path, true = render(tmp_path, "stand", QUAD, clear=stand)
    occ = run(path).occlusion
    found = occ.photo_mask > 127
    xs = np.arange(W)[None, :]
    lip = (true > 127) & (xs > a + 20) & (xs < b - 20)
    assert not (found & lip).any(), occ.to_json()
    card = np.zeros((H, W), np.uint8)
    cv2.fillConvexPoly(card, QUAD.astype(np.int32), 1)
    assert (found & ~(true > 127) & card.astype(bool)).sum() / card.sum() < 0.005


@pytest.mark.skipif(not edge_model.available(), reason="edge model not installed (download_models.py edges)")
def test_small_hooks_need_the_edge_model(tmp_path):
    # A clear stand whose two small hooks rise over the card's bottom edge, joined by a base far
    # below it: both sides of each hook cross the outline. From Canny edges alone the hooks are
    # too small and shallow for the keep rule; confirmed by the learned edge detector they are
    # kept as edge shapes.
    a, b, rise = 320, 560, 22
    stand = np.array([[a, bottom_y(a) - rise], [a + 12, bottom_y(a + 12) - rise], [a + 16, 1150], [b - 16, 1150],
                      [b - 12, bottom_y(b - 12) - rise], [b, bottom_y(b) - rise], [b + 6, 1190], [a - 6, 1190]])
    path, true = render(tmp_path, "hooks", QUAD, clear=stand)
    plain = run(path).occlusion
    assert not plain.regions, plain.to_json()
    occ = process(path, Options(classify=False, occlusion=True, edge_model=True)).occlusion
    assert occ.edge_model_used
    assert [g for g in occ.regions if g.cues == ("edges",)], occ.to_json()
    found = occ.photo_mask > 127
    t = true > 127
    card = np.zeros((H, W), np.uint8)
    cv2.fillConvexPoly(card, QUAD.astype(np.int32), 1)
    inside = t & card.astype(bool)
    assert (found & inside).sum() > 0.3 * inside.sum(), ((found & inside).sum(), inside.sum())
    assert (found & ~t & card.astype(bool)).sum() / card.sum() < 0.005


def test_edge_model_missing_is_noted(tmp_path, monkeypatch):
    monkeypatch.setattr(edge_model, "available", lambda: False)
    path, _ = render(tmp_path, "clean", QUAD)
    r = process(path, Options(classify=False, occlusion=True, edge_model=True))
    assert not r.occlusion.edge_model_used
    assert "edge-model" in r.analysis.codes


def test_lines_ending_at_the_card_are_no_crossings(tmp_path):
    # Background lines meet a striped card border: each side alone has lines across the outline,
    # but nothing continues over it.
    path, _ = render(tmp_path, "stripes", QUAD, stripes=True)
    r = run(path)
    assert r.occlusion is not None and not r.occlusion.regions, r.occlusion.to_json()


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
