from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from card_straightener.geometry import edge_lengths, order_quad
from card_straightener.extract import (
    expand_card_quad,
    extract_card,
    rounded_card_alpha,
)
from card_straightener.masking import quad_from_mask
from card_straightener.sources import (
    canonical_ebay_image_url,
    extract_image_urls,
    read_listing_or_jsonl,
    read_reference_jsonl,
)
from card_straightener.debug import build_debug_grid
from card_straightener.feedback import append_feedback, summarize_feedback
from card_straightener.quality import analyze_quality


def test_order_quad():
    points = np.array([[500, 500], [100, 100], [500, 100], [100, 500]], dtype=np.float32)
    ordered = order_quad(points)
    assert np.allclose(ordered, [[100, 100], [500, 100], [500, 500], [100, 500]])


def test_edge_lengths():
    quad = np.array([[0, 0], [100, 0], [100, 140], [0, 140]], dtype=np.float32)
    assert edge_lengths(quad) == (100.0, 140.0)


def test_rounded_alpha_has_transparent_margin_and_corners():
    alpha = rounded_card_alpha(400, 600, 30)
    assert alpha.shape == (600, 400)
    assert alpha[0, 0] == 0
    assert alpha[30, 30] == 0
    assert alpha[300, 200] == 255


def test_transparent_alpha_corner_radius_is_clamped():
    alpha = rounded_card_alpha(300, 400, 20, corner_radius=1000)
    assert alpha.dtype == np.uint8
    assert alpha[20, 20] == 0


def test_canonical_ebay_url():
    url = "https://i.ebayimg.com/images/g/abc123/s-l960.jpg"
    assert canonical_ebay_image_url(url) == "https://i.ebayimg.com/images/g/abc123/s-l1600.jpg"


def test_extract_image_urls_deduplicates_assets():
    html = """
    <img src="https://i.ebayimg.com/images/g/abc123/s-l960.jpg">
    <img src="https://i.ebayimg.com/images/g/abc123/s-l1600.jpg">
    <img src="//i.ebayimg.com/images/g/def456/s-l500.jpg">
    """
    urls = extract_image_urls(html)
    assert len(urls) == 2
    assert all(url.endswith("s-l1600.jpg") for url in urls)


def test_extract_card_applies_margin_and_accepts_standard_ratio():
    image = np.full((1600, 1200, 3), 20, dtype=np.uint8)
    cv2.rectangle(image, (200, 200), (1000, 1318), (180, 100, 220), -1)

    extracted, result = extract_card(
        image,
        width=500,
        margin=25,
        transparent=True,
        ratio_tolerance=0.05,
    )

    assert result.output_size == [550, 748]
    assert result.card_size == [500, 698]
    assert result.margin == 25
    assert extracted.shape == (748, 550, 4)
    assert result.ratio_warning is False


def test_extract_card_defaults_to_planar_homography():
    image = np.full((1600, 1200, 3), 40, dtype=np.uint8)
    cv2.rectangle(image, (216, 269), (1016, 1407), (180, 100, 220), -1)

    _, result = extract_card(image, width=500)

    assert result.curved is False


def test_expand_card_quad_recovers_small_candidate_border():
    quad = np.array(
        [[373, 537], [813, 537], [813, 859], [373, 859]],
        dtype=np.float32,
    )
    expanded = expand_card_quad(
        quad,
        candidate_area=70494,
        candidate_ratio=0.732,
        source_width=1200,
        source_height=1600,
    )

    assert expanded[0, 0] < quad[0, 0]
    assert expanded[0, 1] < quad[0, 1]
    assert expanded[2, 0] > quad[2, 0]
    assert expanded[2, 1] > quad[2, 1]


def test_expand_card_quad_targets_portrait_ratio_for_holder_sample():
    quad = np.array(
        [[373, 537], [813, 537], [813, 859], [373, 859]],
        dtype=np.float32,
    )
    expanded = expand_card_quad(
        quad,
        candidate_area=70494,
        candidate_ratio=0.732,
        source_width=1200,
        source_height=1600,
    )
    width, height = edge_lengths(expanded)
    ratio = width / height

    assert abs(ratio - (63.0 / 88.0)) < 0.05


def test_quad_from_mask_recovers_card_ratio():
    mask = np.zeros((1600, 1200), dtype=np.uint8)
    cv2.rectangle(mask, (200, 200), (1000, 1318), 255, -1)

    result = quad_from_mask(mask, (1600, 1200, 3))

    assert result is not None
    _, candidate, confidence = result
    assert abs(candidate.ratio - (63.0 / 88.0)) < 0.02
    assert confidence > 0.0


def test_extract_card_can_use_visual_mask_primary():
    image = np.full((1600, 1200, 3), 40, dtype=np.uint8)
    cv2.rectangle(image, (200, 200), (1000, 1318), (180, 100, 220), -1)
    mask = np.zeros((1600, 1200), dtype=np.uint8)
    cv2.rectangle(mask, (200, 200), (1000, 1318), 255, -1)
    _, candidate, _ = quad_from_mask(mask, image.shape)
    mask_result = type("MaskResult", (), {})()
    mask_result.candidate = candidate
    mask_result.confidence = 0.91
    mask_segmenter = type(
        "Segmenter",
        (),
        {"segment": lambda self, source: mask_result},
    )()

    _, result = extract_card(
        image,
        width=500,
        mask_segmenter=mask_segmenter,
        mask_mode="primary",
    )

    assert result.detector == "visual-mask"
    assert result.mask_confidence == 0.91


def test_jsonl_comments_and_empty_lines_are_ignored(tmp_path):
    jsonl = tmp_path / "links.jsonl"
    jsonl.write_text(
        '# comment\n\n'
        '{"name":"SVP_EN_75.png","url":"https://example.test/SVP_EN_75.png","official":true}\n',
        encoding="utf-8",
    )
    references = read_reference_jsonl(jsonl)
    listings = read_listing_or_jsonl(jsonl)

    assert len(references) == 1
    assert listings == [
        ("https://example.test/SVP_EN_75.png", "SVP_EN_75.png")
    ]


def test_official_reference_images_are_available_and_readable():
    references = read_reference_jsonl(ROOT / "examples" / "links.jsonl")
    official = [item for item in references if item.get("official") is True]

    assert len(official) >= 10
    for item in official:
        source = ROOT / "examples" / str(item["name"])
        assert source.is_file(), source
        image = cv2.imread(str(source), cv2.IMREAD_UNCHANGED)
        assert image is not None


def test_quality_report_for_standard_card(tmp_path):
    image = np.full((1600, 1200, 3), 160, dtype=np.uint8)
    quad = np.array(
        [[216, 269], [1016, 285], [1006, 1407], [211, 1396]],
        dtype=np.float32,
    )

    report = analyze_quality(image, quad)

    assert abs(report.card_ratio - (63.0 / 88.0)) < 0.02
    assert len(report.border_margins) == 4
    assert isinstance(report.warning_categories, list)


def test_debug_grid_writes_grid_and_analysis(tmp_path):
    image = np.full((1600, 1200, 3), 40, dtype=np.uint8)
    cv2.rectangle(image, (200, 200), (1000, 1318), (180, 100, 220), -1)
    extracted, result = extract_card(image, width=500)
    debug_dir = tmp_path / "debug"

    analysis = build_debug_grid(
        tmp_path / "synthetic.jpg",
        image,
        extracted,
        result,
        debug_dir,
    )

    assert (debug_dir / "grid.jpg").is_file()
    assert (debug_dir / "analysis.json").is_file()
    assert analysis["candidate_count"] >= 0


def test_feedback_append_and_summary(tmp_path):
    feedback_path = tmp_path / "feedback.jsonl"
    append_feedback(
        feedback_path,
        source="examples/s-l1600-6.jpg",
        output="out/cards/s-l1600-6-card.jpg",
        rating=4,
        category="border",
        notes="Full border recovered",
        detector="opencv",
    )
    append_feedback(
        feedback_path,
        source="examples/s-l1600-7.jpg",
        output="out/cards/s-l1600-7-card.jpg",
        rating=3,
        category="tilt",
        detector="opencv",
    )

    summary = summarize_feedback(feedback_path)

    assert summary["count"] == 2
    assert summary["average_rating"] == 3.5
