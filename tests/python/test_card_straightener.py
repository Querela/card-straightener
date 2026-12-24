"""Unit and end-to-end tests. No copyrighted example images are needed: scenes are rendered
from a procedurally drawn card face."""

from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from card_straightener import CARD_RATIO
from card_straightener.candidates import complete_side
from card_straightener.geometry import estimate_focal_and_ratio, estimate_pose, order_corners
from card_straightener.pipeline import Options, corner_error, filled_corners, process
from card_straightener.synth import make_scene, project_card
from card_straightener.warp import card_size, compose_output, rectify, rounded_alpha


def fake_card(width: int = 630) -> np.ndarray:
    """A card-like face: yellow border, art box, text bars (BGRA with rounded corners)."""
    w, h = card_size(width)
    img = np.full((h, w, 3), (40, 200, 240), np.uint8)
    cv2.rectangle(img, (25, 25), (w - 26, h - 26), (200, 180, 170), -1)
    cv2.rectangle(img, (50, 90), (w - 51, int(h * 0.5)), (90, 60, 160), -1)
    for i in range(8):
        y = int(h * 0.56) + i * 38
        cv2.rectangle(img, (60, y), (w - 60 - (i % 3) * 70, y + 14), (30, 30, 30), -1)
    cv2.putText(img, "Testmon", (60, 70), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3)
    return np.dstack([img, rounded_alpha((w, h), 0)])


# --------------------------------------------------------------------------- geometry

def test_order_corners_portrait():
    pts = np.array([[100, 300], [10, 10], [210, 300], [120, 10]], float)
    q = order_corners(pts)
    assert np.allclose(q[0], [10, 10]) and np.allclose(q[2], [210, 300])


def test_order_corners_landscape_card_becomes_portrait():
    q = order_corners(np.array([[0, 0], [300, 0], [300, 200], [0, 200]], float))
    lens = np.linalg.norm(np.roll(q, -1, 0) - q, axis=1)
    assert lens[0] < lens[1]  # top side is a short side


@pytest.mark.parametrize("seed", range(5))
def test_aspect_ratio_under_perspective(seed):
    rng = np.random.default_rng(seed)
    quad, pose = project_card(rng, 1200, 1600, CARD_RATIO, 1.0)
    _, ratio = estimate_focal_and_ratio(quad, (1200, 1600))
    assert abs(ratio / CARD_RATIO - 1) < 0.01
    assert estimate_pose(quad, (1200, 1600)).tilt_3d < 60


def test_complete_side_restores_ratio():
    rng = np.random.default_rng(3)
    quad, _ = project_card(rng, 1200, 1600, CARD_RATIO, 0.5)
    damaged = quad.copy()
    damaged[2:] = quad[1:3][::-1] + (quad[2:] - quad[1:3][::-1]) * 0.85  # bottom side moved up
    damaged[2], damaged[3] = quad[1] + (quad[2] - quad[1]) * 0.85, quad[0] + (quad[3] - quad[0]) * 0.85
    fixed = complete_side(damaged, 2, (1200, 1600))
    assert fixed is not None
    assert corner_error(fixed, quad) < 0.03


# --------------------------------------------------------------------------- warp

def test_rounded_alpha_and_margin():
    a = rounded_alpha((200, 279), 10)
    assert a.shape == (299, 220)
    assert a[0, 0] == 0 and a[10, 10] == 0  # margin and rounded corner transparent
    assert a[150, 110] == 255


def test_rectify_identity():
    img = np.random.default_rng(0).integers(0, 255, (300, 200, 3), np.uint8)
    quad = np.array([[0, 0], [200, 0], [200, 300], [0, 300]], float)
    out, cov = rectify(img, quad, (200, 300), 0)
    assert out.shape == (300, 200, 3) and cov.min() == 255
    out4 = compose_output(out, cov, (200, 300), 0, True)
    assert out4.shape[2] == 4


# --------------------------------------------------------------------------- end to end

@pytest.fixture(scope="module")
def scenes(tmp_path_factory):
    d = tmp_path_factory.mktemp("scenes")
    rng = np.random.default_rng(42)
    card = fake_card()
    out = []
    for i in range(4):
        scene = make_scene(card, rng, (900, 1200), difficulty=0.6)
        path = d / f"scene{i}.jpg"
        cv2.imwrite(str(path), scene.image)
        out.append((path, scene.quad))
    return out


def test_pipeline_finds_synthetic_cards(scenes):
    errors = [corner_error(process(p, Options(align="edges", classify=False)).quad, q) for p, q in scenes]
    assert np.median(errors) < 0.01, errors
    assert max(errors) < 0.05, errors


def test_pipeline_outputs(scenes):
    path, _ = scenes[0]
    r = process(path, Options(width=300, margin=12, transparent=True, classify=False))
    w, h = card_size(300)
    assert r.output.shape == (h + 24, w + 24, 4)
    assert r.output[0, 0, 3] == 0
    rec = r.to_json()
    json.dumps(rec)  # serialisable
    assert {"quad", "warnings", "metrics"} <= rec.keys()


def test_every_step_can_be_skipped(scenes):
    from card_straightener.pipeline import STEPS

    path, quad = scenes[0]
    r = process(path, Options(align="edges", classify=False, skip=frozenset(STEPS)))
    assert corner_error(r.quad, quad) < 0.05  # the bare candidate is still roughly right
    assert not r.bend.active and not r.corners


def test_depth_silhouette_beats_inner_frame():
    """A dark card border on a dark table: colour edges only show the inner frame, but the
    depth map has a plateau over the whole card. With depth, the outer quad wins."""
    from card_straightener.candidates import generate_candidates
    from card_straightener.signals import compute_signals, depth_contours

    h, w = 800, 700
    img = np.full((h, w, 3), 30, np.uint8)
    outer = np.array([[150, 100], [550, 100], [550, 660], [150, 660]])
    inner = outer + np.array([[25, 25], [-25, 25], [-25, -25], [25, -25]])
    cv2.fillConvexPoly(img, outer.astype(np.int32), (34, 34, 34))  # border: nearly the table colour
    cv2.fillConvexPoly(img, inner.astype(np.int32), (60, 160, 230))
    depth = np.full((h, w), 0.2, np.float32)
    cv2.fillConvexPoly(depth, outer.astype(np.int32), 0.9)
    depth = cv2.GaussianBlur(depth, (0, 0), 3)
    assert any(abs(cv2.contourArea(c["contour"].astype(np.float32)) - 400 * 560) < 0.05 * 400 * 560
               for c in depth_contours(depth))
    best = generate_candidates(compute_signals(img, depth))[0]
    assert corner_error(best.quad, outer) < 0.02, best.quad
    assert corner_error(generate_candidates(compute_signals(img))[0].quad, inner) < 0.02  # without depth: inner


def test_flat_png_is_kept(tmp_path):
    p = tmp_path / "flat.png"
    cv2.imwrite(str(p), fake_card(245))
    r = process(p, Options(classify=False))
    assert r.flat and not r.analysis.warnings or all(w["code"] != "ratio" for w in r.analysis.warnings)


def silver_scan(radius: float | tuple[float, ...] = 0.047, border: int = 235, width: int = 600) -> np.ndarray:
    """An opaque scan that fills the image: light border, white corner pockets (radius / width,
    one or per corner TL TR BR BL)."""
    w, h = card_size(width)
    img = fake_card(width)[..., :3]
    b = 24
    img[:b], img[-b:], img[:, :b], img[:, -b:] = border, border, border, border
    radii = radius if isinstance(radius, tuple) else (radius,) * 4
    yy, xx = np.mgrid[:h, :w]
    for r, x, y in zip(radii, (xx, w - 1 - xx, w - 1 - xx, xx), (yy, yy, h - 1 - yy, h - 1 - yy)):
        r *= w
        img[(x < r) & (y < r) & (np.hypot(r - x, r - y) > r)] = 255
    return img


def test_light_bordered_scan_is_flat(tmp_path):
    """A silver border on white pockets: the whole image is the card, not the inner print edge."""
    p = tmp_path / "silver.png"
    cv2.imwrite(str(p), silver_scan())
    r = process(p, Options(classify=False))
    h, w = silver_scan().shape[:2]
    assert r.flat and np.allclose(r.quad, [[0, 0], [w, 0], [w, h], [0, h]])


def test_light_border_needs_rounded_pockets():
    assert filled_corners(silver_scan())
    assert not filled_corners(silver_scan(radius=0.0))  # no pockets
    assert not filled_corners(silver_scan(radius=0.12))  # much rounder than a card
    assert not filled_corners(silver_scan(radius=(0.047, 0.047, 0.047, 0.12)))  # one corner differs
    assert not filled_corners(silver_scan(border=253))  # no visible border
    square = silver_scan(radius=0.0)  # white squares in the corners reach further along the diagonal
    s = 20
    square[:s, :s] = square[:s, -s:] = square[-s:, :s] = square[-s:, -s:] = 255
    assert not filled_corners(square)
    inset = np.full_like(square, 255)  # a card in the middle of a white image
    inset[60:-60, 45:-45] = cv2.resize(silver_scan(), (inset.shape[1] - 90, inset.shape[0] - 120))
    assert not filled_corners(inset)


def test_debug_row(scenes):
    from card_straightener.debug import build_row

    r = process(scenes[1][0], Options(classify=False))
    row = build_row(r, height=200)
    assert row.ndim == 3 and row.shape[0] == 200 + 26
    assert build_row(r, height=200, stress=True).shape[1] > row.shape[1]  # extra bend-stress tile


def test_bend_profiles_straighten_a_curled_corner():
    """A side profile that grows towards one end (curled corner) is removed by the warp, and
    the displacement of perpendicular sides stays consistent at the shared corner."""
    from card_straightener.warp import Bend, bend_displacement

    w, h, m = 200, 280, 10
    curl = np.polyfit([0, 0.5, 1], [-6.0, -1.0, 0.0], 2)  # top edge pulled in near TL
    dx, dy = bend_displacement((w, h), m, Bend((tuple(curl), (0.0,), (0.0,), (0.0,))))
    assert dy[m, m] == pytest.approx(6.0, abs=1e-6)  # TL output samples 6 px lower (inside)
    assert dy[m, m + w] == pytest.approx(0.0, abs=1e-6) and dy[m + h, m] == pytest.approx(0.0, abs=1e-6)
    assert np.allclose(dx, 0)

    # Render a card whose top edge follows the curl, and check the warp puts it on row m.
    img = np.zeros((h + 2 * m, w + 2 * m, 3), np.uint8)
    for x in range(w + 1):
        top = m - np.polyval(curl, x / w)
        img[int(round(top)):m + h, m + x] = 255
    quad = np.array([[m, m], [m + w, m], [m + w, m + h], [m, m + h]], float)
    out, _ = rectify(img, quad, (w, h), 0, Bend((tuple(curl), (0.0,), (0.0,), (0.0,))))
    assert out[0, 5:-5].mean() > 200 and out[:3, 5:-5].min() > 100


# --------------------------------------------------------------------------- sources & feedback

def test_ebay_url_extraction():
    from card_straightener.sources import extract_image_urls, image_name

    html = """<img src="https://i.ebayimg.com/images/g/iWgAAeSwh~Bn6-g6/s-l140.jpg">
    <script>{"u":"https:\\/\\/i.ebayimg.com\\/images\\/g\\/iWgAAeSwh~Bn6-g6\\/s-l1600.webp",
    "v":"https://i.ebayimg.com/images/g/SrgAAeSwRMRn6-g6/s-l500.jpg"}</script>"""
    urls = extract_image_urls(html, "https://www.ebay.de/itm/205390944395")
    assert urls == ["https://i.ebayimg.com/images/g/iWgAAeSwh~Bn6-g6/s-l1600.jpg",
                    "https://i.ebayimg.com/images/g/SrgAAeSwRMRn6-g6/s-l1600.jpg"]
    assert image_name(urls[0], "https://www.ebay.de/itm/205390944395", 1) == "205390944395-01.jpg"


def test_generic_page_images():
    from card_straightener.sources import extract_image_urls

    html = '<meta property="og:image" content="https://x.org/a.jpg"><img src="/b.png"><img src="/logo.png">'
    assert extract_image_urls(html, "https://x.org/item") == ["https://x.org/a.jpg", "https://x.org/b.png"]


def test_feedback_roundtrip(tmp_path):
    from card_straightener.feedback import add_feedback, load_feedback, upsert_annotation

    f = tmp_path / "fb.jsonl"
    record = {"quad": [[0, 0], [1, 0], [1, 1], [0, 1]], "warnings": [{"code": "glare"}], "metrics": {"ratio": 0.7}}
    add_feedback("examples/x.jpg", "bad", record, "note", ["stand"], path=f)
    rows = load_feedback(f)
    assert rows[0]["rating"] == "bad" and rows[0]["result"]["warnings"] == ["glare"]
    a = tmp_path / "ann.jsonl"
    a.write_text("# comment\n")
    upsert_annotation("examples/x.jpg", [[0, 0], [1, 0], [1, 1], [0, 1]], path=a)
    upsert_annotation("examples/x.jpg", [[0, 0], [2, 0], [2, 2], [0, 2]], path=a)
    lines = a.read_text().splitlines()
    assert lines[0] == "# comment" and len(lines) == 2 and json.loads(lines[1])["quad"][1] == [2, 0]


# --------------------------------------------------------------------------- optional models

def test_layout_classification():
    from card_straightener import layout

    if not layout.available():
        pytest.skip("OCR models not installed")
    card = fake_card()[..., :3]
    assert layout.classify_layout(card).text_lines >= 1
    art = cv2.GaussianBlur(np.random.default_rng(0).integers(0, 255, card.shape, np.uint8), (0, 0), 6)
    assert layout.classify_layout(art).label == "art_only"
