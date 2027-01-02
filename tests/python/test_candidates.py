"""Candidate generation details (plan 23): the inner pass over a card in a frame."""

from __future__ import annotations

import numpy as np

from card_straightener.candidates import Candidate, inner_quads, line_quads, prefer_inner_card, prefer_single_card
from card_straightener.geometry import line_through, order_corners
from card_straightener.picks import iou
from card_straightener.signals import MajorLine


def seg(p, q, coverage=None) -> MajorLine:
    p, q = np.array(p, float), np.array(q, float)
    n = float(np.linalg.norm(q - p))
    return MajorLine(line_through(p, q), p, q, n, coverage or n, "gray")


def box(x0, y0, x1, y1, scale=1.0) -> list[MajorLine]:
    c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return [seg(c[i], c[(i + 1) % 4], scale * float(np.hypot(*np.subtract(c[(i + 1) % 4], c[i])))) for i in range(4)]


def test_inner_quads_uses_only_the_lines_inside_the_frame():
    shape = (1000, 600)
    frame = box(20, 100, 580, 900, 2.0)  # long, well supported frame lines
    card = box(150, 250, 450, 670)  # 300 x 420: card-shaped, inside the frame
    truth = np.array([[150, 250], [450, 250], [450, 670], [150, 670]], float)
    outer = np.array([[20, 100], [580, 100], [580, 900], [20, 900]], float)
    page = [seg((0, 40), (600, 40), 1200.0), seg((0, 960), (600, 960), 1200.0)]  # page lines outside the frame
    quads = inner_quads(outer, frame + card + page, shape, float(np.hypot(*shape)))
    assert quads and all(src == "inner:lines" for _, src in quads)
    assert max(iou(q, truth) for q, _ in quads) > 0.99
    # the frame's own sides count (on the boundary, within the slack), the page lines outside do not
    assert all(90 < q[:, 1].min() and q[:, 1].max() < 910 for q, _ in quads)
    # the full pass has the frame too; with one line slot per side the card is not proposed at all
    full = line_quads(frame + card, shape, max_lines=4)
    assert max(iou(q, truth) for q, _ in full) < 0.5


def cand(x0, y0, x1, y1, score, source="lines", **terms) -> Candidate:
    q = order_corners(np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float))  # as the generators: TL-TR short
    t = {"area": (x1 - x0) * (y1 - y0) / 1e6, "ratio_dev": 0.0, "min_side": 1.0, "edge": 1.0, "bg_out": 0.8, **terms}
    return Candidate(q, source, score, t)


def test_prefer_inner_card_takes_the_card_out_of_its_frame():
    diag = 1200.0
    frame = cand(100, 100, 500, 660, 0.6)  # card-shaped frame (an image box)
    card = cand(200, 230, 400, 510, 0.5)  # card-shaped, 25 % of the frame, strong sides
    out = prefer_inner_card([frame, card], diag)
    assert out[0] is card and out[0].terms["demoted"] == 0.6 and out[1] is frame
    # inside on all sides: 0.6 of the winner's score is enough; on two sides it needs 0.75
    framed = cand(200, 230, 400, 510, 0.37)
    assert prefer_inner_card([cand(100, 100, 500, 660, 0.6), framed], diag)[0] is framed
    corner = cand(100, 240, 330, 660, 0.47)  # left and bottom on the frame's sides
    assert prefer_inner_card([cand(100, 100, 500, 660, 0.6), corner], diag)[0] is corner


def test_prefer_inner_card_leaves_cards_alone():
    diag = 1200.0
    frame = lambda: cand(100, 100, 500, 660, 0.6)  # noqa: E731
    cases = {
        "landscape part of the card (lower half)": cand(110, 400, 490, 650, 0.55),
        "inner border frame (86 % of the card: promote_outer's case)": cand(115, 120, 485, 640, 0.55),
        "weak side": cand(200, 230, 400, 510, 0.5, min_side=0.8),
        "not card-shaped": cand(200, 230, 400, 510, 0.5, ratio_dev=0.06),
        "low score": cand(200, 230, 400, 510, 0.3),
        "two sides inside, below 0.75 of the score": cand(100, 280, 320, 660, 0.4),
        "completed side": cand(200, 230, 400, 510, 0.5, source="lines+complete:top"),
        "outside the frame": cand(520, 100, 720, 380, 0.5),
        "card print around it (a box inside a card)": cand(200, 230, 400, 510, 0.5, bg_out=0.3),
        "one side moved (a line inside the card)": cand(100, 100, 500, 530, 0.55),  # 77 % of the frame
    }
    for why, inner in cases.items():
        f = frame()
        assert prefer_inner_card([f, inner], diag)[0] is f, why
    promoted = frame()
    promoted.terms["promoted_over"] = 0.7  # moved out from the border frame just before
    assert prefer_inner_card([promoted, cand(200, 230, 400, 510, 0.5)], diag)[0] is promoted


def test_one_card_is_taken_out_of_a_pair_with_nearly_shared_sides():
    """The card shares three sides with the rectangle around both, but for a few tenths of a pixel. cv2.intersectConvexConvex
    (OpenCV 5.1) gives half of the card's area for these corners, so the pair stayed the winner (plan 60)."""
    pair = np.array([[100.6, 100.6], [352.4, 100.4], [351.6, 276.3], [99.9, 276.4]])
    card = np.array([[100.3, 100.3], [226.5, 100.5], [225.9, 276.0], [99.7, 276.1]])
    terms = {"ratio_dev": 0.0, "min_side": 1.0}
    both = Candidate(np.roll(pair, 1, axis=0), "lines", 1.0, terms | {"area": 0.2}, [1.0] * 4)
    one = Candidate(card, "lines", 0.8, terms | {"area": 0.1}, [1.0] * 4)
    assert prefer_single_card([both, one])[0] is one
