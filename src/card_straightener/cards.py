"""Several cards in one photo (plan 20): the other cards, found from the ranked candidates.

The primary card is the pipeline's winner (`candidates[0]`), as before. The card list is built
afterwards from the same candidates and never re-ranks them, so the single-card result does not
change. A candidate counts as another card when it is a clean, fully observed card outline that
does not overlap a card already in the list (greedy non-maximum suppression in score order):

* little overlap with every listed card, in both directions (nested frames, the landscape
  rectangle around a pair of cards and duplicates drop out);
* all four sides observed (no completed side): a card mostly hidden behind another is not counted;
* well supported sides, the card ratio, inside the photo;
* a score close to the primary's and a similar size (cards in one photo are about the same size).

Each accepted card gets the same "same rectangle, larger" check as the primary
(`candidates.promote_outer`), so an inner frame line of another card is replaced by its outline.

Masked pass (plan 21): the generators keep only the strongest lines and the largest contours, which
the found cards' edges and frames fill in a grid, so a neighbour may never become a candidate. With
two or more cards found (or when forced), the found cards are masked out of the lines and contour
masks, the generators run again on the same signals, and the new candidates are accepted with
looser gates (MASK_*: one weaker side, a somewhat lower score, a size close to the primary's). They
are appended to the candidate list, so the primary card and the existing candidates do not change.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass, field

import cv2
import numpy as np

from .candidates import (Candidate, Decision, _valid_quad, contour_quads, dedupe, inner_quads, line_quads, prefer_inner_card,
                         promote_outer, score_quad, snap_to_lines)
from .finder import Found
from .signals import Signals, large_contours

# Gates for another card (calibrated on examples/, scripts/cards.py; plan 20).
MAX_OVERLAP = 0.15  # area fraction shared with a listed card, either way
MIN_SIDE = 0.75  # edge support of the weakest side (foto01's second card: 0.795)
MAX_RATIO_DEV = 0.04  # relative deviation from 63:88 (perspective-corrected)
MAX_OUTSIDE = 0.1  # share of the side samples outside the photo
MIN_REL_SCORE = 0.5  # score relative to the primary card
AREA_RANGE = (0.5, 2.0)  # area relative to the primary card
POOL = 300  # candidates looked at
# Looser gates for a card the user points at (Options.at): partly hidden or weaker cards are allowed.
AT_MIN_SIDE = 0.5  # weakest observed side (a completed side is left out of min_side); foto11 top left: 0.58
AT_RATIO_DEV = 0.06
AT_OUTSIDE = 0.25
# Gates of the masked pass (plan 21; probe on examples/: foto01 2→3, foto11 3→4, no false card on single photos).
MASK_MIN_SIDE = 0.5  # foto01 left card 0.53, foto11 top left 0.62
MASK_MIN_REL_SCORE = 0.45  # foto11 top left 0.49
MASK_MAX_OUTSIDE = 0.12
MASK_AREA_RANGE = (0.75, 1.33)  # a grid neighbour has about the primary's size
MASK_GROW = 1.04  # a found card is masked a little beyond its outline (its edge lines)
MASK_LINE_INSIDE = 0.8  # a line counts as the card's when this share of its extent lies in the mask
MASK_ROUNDS = 3
# The learned card finder (plan 44; lab/training/finder_rules.py).
FOUND_NEAR = 0.02  # corners this close (share of the diagonal) are the same outline: the pipeline's own one is more exact
PART_INSIDE = 0.6  # share of a found card inside a listed one, from which it can be a part of it …
PART_GAIN = 0.05  # … and how much more like a known design one of several has to be to replace it
FOUND_APART = 0.1  # a card of the pipeline that shares less than this with every found card stays in the list
MASK_MODES = ("auto", "always", "off")  # auto: when the strict pass found at least two cards


@dataclass
class CardHypothesis:
    """One card in the photo. quad: working coordinates (as the candidates), TL TR BR BL."""

    rank: int  # 1 = primary (what single mode extracts), then by score
    quad: np.ndarray
    score: float
    rel_score: float  # score / primary score
    source: str  # candidate source (with "+outer" when promote_outer replaced it)
    candidate: int  # index into the candidate list: the seed for extracting this card
    found_in: int = 0  # 0: the strict pass (or chosen by a point), else the masked round that found it
    decisions: list[Decision] = field(default_factory=list, repr=False)  # made for this card, before its candidate's own
    other: int | None = None  # index of the learned finder's outline of this card, if it is another one (for check.py)

    def to_json(self, to_original=None) -> dict:
        q = to_original(self.quad) if to_original is not None else self.quad
        return {"rank": self.rank, "quad": np.round(np.asarray(q, float), 2).tolist(), "score": round(self.score, 4),
                "rel_score": round(self.rel_score, 3), "source": self.source, "round": self.found_in}


@dataclass
class MaskRound:
    """One round of the masked pass: the cards masked (ranks), the cards it added, how many
    candidates it generated."""

    round: int  # 1, 2, ...
    masked: list[int]
    added: list[int]
    candidates: int

    def to_json(self) -> dict:
        return dataclasses.asdict(self)


def masked_quad(quad: np.ndarray) -> np.ndarray:
    """The area the masked pass blanks out for a card: its quad grown by MASK_GROW around the centre."""
    c = quad.mean(axis=0)
    return c + (quad - c) * MASK_GROW


def primary_card(cands: list[Candidate]) -> list[CardHypothesis]:
    """The card list of single mode: the winner only (empty without candidates)."""
    if not cands:
        return []
    c = cands[0]
    return [CardHypothesis(1, c.quad, c.score, 1.0, c.source, 0)]


def is_other_card(c: Candidate, primary: Candidate, masked: bool = False) -> bool:
    """The shape gates of another card (overlap is checked by the caller); `masked`: the looser
    gates of the masked pass."""
    t, p = c.terms, primary.terms
    min_side, outside, rel, area = ((MASK_MIN_SIDE, MASK_MAX_OUTSIDE, MASK_MIN_REL_SCORE, MASK_AREA_RANGE) if masked
                                    else (MIN_SIDE, MAX_OUTSIDE, MIN_REL_SCORE, AREA_RANGE))
    return ("complete:" not in c.source and t["min_side"] >= min_side and abs(t["ratio_dev"]) <= MAX_RATIO_DEV
            and t["outside"] <= outside and c.score >= rel * primary.score
            and area[0] <= t["area"] / max(p["area"], 1e-9) <= area[1])


def clip_convex(subject: np.ndarray, clip: np.ndarray) -> np.ndarray:
    """The intersection of two convex polygons (Sutherland-Hodgman), as a polygon (may be empty).

    Used instead of `cv2.intersectConvexConvex`, which returns 0 for clearly overlapping quads
    whose sides nearly coincide (OpenCV 5.1; image03: two nested quads sharing the left side).
    """
    clip = np.asarray(clip, np.float64)
    out = [p for p in np.asarray(subject, np.float64)]
    # orientation of the clip polygon: inside is to the left (ccw) or the right (cw) of each edge
    sign = 1.0 if quad_signed_area(clip) > 0 else -1.0
    for a, b in zip(clip, np.roll(clip, -1, axis=0)):
        if not out:
            break
        e = b - a
        def side(p, a=a, e=e):
            return sign * (e[0] * (p[1] - a[1]) - e[1] * (p[0] - a[0]))
        pts, out = out, []
        for p, q in zip(pts, pts[1:] + pts[:1]):
            sp, sq = side(p), side(q)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                out.append(p + (q - p) * (sp / (sp - sq)))
    return np.array(out).reshape(-1, 2)


def quad_signed_area(poly: np.ndarray) -> float:
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def overlap(inner: np.ndarray, outer: np.ndarray) -> float:
    """Fraction of `inner`'s area that lies inside `outer` (both convex)."""
    part = clip_convex(inner, outer)
    if len(part) < 3:
        return 0.0
    return abs(quad_signed_area(part)) / max(abs(quad_signed_area(np.asarray(inner, np.float64))), 1e-9)


def separate(quad: np.ndarray, cards: list[CardHypothesis]) -> bool:
    return all(overlap(quad, k.quad) < MAX_OVERLAP and overlap(k.quad, quad) < MAX_OVERLAP for k in cards)


def outer_of(cands: list[Candidate], i: int, diag: float) -> int:
    """`promote_outer` for candidate i as if it had won; returns the index of the outline to use.

    Works on copies of the terms: `promote_outer` marks its choice, and the candidates of the
    primary card must stay as they are.
    """
    pool = [dataclasses.replace(cands[i], terms=dict(cands[i].terms))] + [
        dataclasses.replace(c, terms=dict(c.terms)) for j, c in enumerate(cands[:120]) if j != i]
    index = [i] + [j for j in range(min(len(cands), 120)) if j != i]
    best = promote_outer(pool, diag)[0]
    return index[next(k for k, c in enumerate(pool) if c is best)]


def masked_candidates(sig: Signals, cards: list[CardHypothesis], diag: float) -> list[Candidate]:
    """Candidates generated again with the listed cards masked out (no new signals), best first.

    Lines lying mostly inside a (slightly grown) card are dropped, the contour masks of
    `compute_signals` are zeroed inside the cards; then the generators of `generate_candidates`
    without completion. Sources start with "mask:".
    """
    h, w = sig.mag.shape
    mask = np.zeros((h, w), np.uint8)
    for k in cards:
        cv2.fillConvexPoly(mask, np.round(masked_quad(k.quad)).astype(np.int32), 255)

    def inside(m) -> bool:
        pts = np.linspace(m.p0, m.p1, 9)
        xs = np.clip(pts[:, 0].astype(int), 0, w - 1)
        ys = np.clip(pts[:, 1].astype(int), 0, h - 1)
        return float((mask[ys, xs] > 0).mean()) > MASK_LINE_INSIDE

    lines = [m for m in sig.lines if not inside(m)]
    keep = (mask == 0).astype(np.uint8)
    closed = cv2.morphologyEx(sig.canny, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    contours = (large_contours(closed * keep, "edges") + large_contours(sig.grabcut * keep, "grabcut")
                + large_contours(((sig.fg_prob > 0.5) * keep * 255).astype(np.uint8), "fg"))
    raw = contour_quads(sig, contours)
    raw += [(s, "snapped") for q, _ in list(raw) if (s := snap_to_lines(q, lines, diag)) is not None]
    raw += line_quads(lines, (h, w))
    # plan 23: also the quads with a card-like aspect (the area-biased pre-score keeps the large
    # quads spanning several pockets or the whole page, as in the inner pass)
    raw += line_quads(lines, (h, w), limit=300, prescore="card")
    raw = dedupe([(q, s) for q, s in raw if _valid_quad(q, (h, w), 0.02)], 0.006 * diag)
    out = [score_quad(q, sig, "mask:" + s) for q, s in raw]
    out.sort(key=lambda c: -c.score)
    return out


def _add_cards(cards: list[CardHypothesis], cands: list[Candidate], indices, diag: float, masked: bool,
               found_in: int = 0) -> int:
    """Greedy: every candidate of `indices` passing the gates and overlapping no listed card is added."""
    primary, added = cands[0], 0
    for i in indices:
        c = cands[i]
        if not is_other_card(c, primary, masked) or not separate(c.quad, cards):
            continue
        j = outer_of(cands, i, diag)
        o = cands[j]
        if j != i and not (is_other_card(o, primary, masked) and separate(o.quad, cards)):
            j, o = i, c
        source = c.source + ("+outer" if j != i else "")
        cards.append(CardHypothesis(len(cards) + 1, o.quad, c.score, c.score / max(primary.score, 1e-9), source, j,
                                    found_in, [Decision("promote_outer", c, o.quad)] if j != i else []))
        added += 1
    return added


def find_cards(cands: list[Candidate], diag: float, sig: Signals | None = None, masked: str = "auto",
               rounds: list[MaskRound] | None = None, skip: frozenset[str] = frozenset()) -> list[CardHypothesis]:
    """The cards in the photo: the primary (rank 1), then other cards by score (see the module doc).

    `diag`: diagonal of the working image (as for `promote_outer`). With `sig`, the masked pass runs
    (`masked`: "auto" = when at least two cards were found, "always", "off"); its candidates are
    appended to `cands` (the list is extended in place, existing indices stay). `rounds`, if given,
    gets one MaskRound per masked round run (for the "cards" debug layer). `skip` (ablation, as
    `generate_candidates`): "inner_card" or "inner_pass" switches `inner_cards` off.
    """
    if masked not in MASK_MODES:
        raise ValueError(f"masked: one of {MASK_MODES}, not {masked!r}")
    cards = primary_card(cands)
    if not cards:
        return cards
    inner = not skip & INNER_STEPS
    _add_cards(cards, cands, range(1, min(len(cands), POOL)), diag, masked=False)
    if sig is None or masked == "off" or (masked == "auto" and len(cards) < 2):
        if sig is not None and inner:
            inner_cards(cards, cands, sig, diag)
        return cards
    for r in range(1, MASK_ROUNDS + 1):
        masked_ranks = [k.rank for k in cards]
        extra = masked_candidates(sig, cards, diag)[:POOL]
        start = len(cands)
        cands.extend(extra)
        added = _add_cards(cards, cands, range(start, len(cands)), diag, masked=True, found_in=r)
        if rounds is not None:
            rounds.append(MaskRound(r, masked_ranks, [k.rank for k in cards[len(masked_ranks):]], len(extra)))
        if not added:
            break
    if inner:
        inner_cards(cards, cands, sig, diag)
    return cards


INNER_STEPS = frozenset({"inner_card", "inner_pass"})  # Options.skip entries that switch inner_cards off
INNER_LIMIT = 100  # inner quads per further card (the primary's inner pass keeps 300)


def inner_cards(cards: list[CardHypothesis], cands: list[Candidate], sig: Signals, diag: float) -> None:
    """The card inside a card-shaped frame, for every card but the primary (plan 23): a found card
    can be the top-loader or pocket around the card. The inner pass (`inner_quads`) runs inside it,
    and `prefer_inner_card` decides as for the primary; a card it replaces gets the inner outline
    (appended to `cands`, source "+inner")."""
    h, w = sig.mag.shape
    for k in cards[1:]:
        seed = cands[k.candidate]
        inner = dedupe([(q, s) for q, s in inner_quads(k.quad, sig.lines, (h, w), diag, limit=INNER_LIMIT)
                        if _valid_quad(q, (h, w), 0.02)], 0.006 * diag)
        if not inner:
            continue
        # the found card first, as the winner (a copy: prefer_inner_card marks its choice)
        found = dataclasses.replace(seed, terms=dict(seed.terms))
        pool = [found] + sorted((score_quad(q, sig, s) for q, s in inner), key=lambda c: -c.score)
        best = prefer_inner_card(pool, diag)[0]
        if best is found:
            continue
        cands.append(best)
        k.quad, k.candidate, k.source = best.quad, len(cands) - 1, k.source + "+inner"


def corners_apart(a: np.ndarray, b: np.ndarray) -> float:
    """The largest distance between the corners of two outlines, as a share of the diagonal of `b`, whichever corner comes first."""
    far = min(float(np.linalg.norm(np.roll(a, k, axis=0) - b, axis=1).max()) for k in range(4))
    return far / max(1e-6, float(np.linalg.norm(b[2] - b[0])))


def with_found(cards: list[CardHypothesis], cands: list[Candidate], sig: Signals, found: list[Found]) -> list[CardHypothesis]:
    """The card list corrected by the learned card finder (finder.py, working coordinates). New outlines are appended to
    `cands` with the source "finder".

    The finder knows what a card is, the pipeline places its edges better. So the finder decides which cards there are:

    Flow:
      1. Per found card: the pipeline's own outline if one is about the same (FOUND_NEAR), else the found one.
      2. Cards of the pipeline at places where the finder saw none stay: it misses a few.
      3. The primary card stays first, or the found card that took its place; the others follow by score.
    """
    if not found:
        return cards
    # 1.
    out: list[CardHypothesis] = []
    left = list(cards)
    first = None
    for f in found:
        same = min(left, key=lambda k: corners_apart(k.quad, f.quad), default=None)
        if same is not None and corners_apart(same.quad, f.quad) <= FOUND_NEAR:
            left.remove(same)
        else:
            instead = max(left, key=lambda k: overlap(k.quad, f.quad) + overlap(f.quad, k.quad), default=None)
            c = score_quad(f.quad, sig, "finder")
            c.terms["finder"] = f.score
            if instead is not None and overlap(f.quad, instead.quad) >= FOUND_APART:
                c.decisions = [Decision("finder", cands[instead.candidate], f.quad)]
                if instead is cards[0] and first is None:
                    first = len(out)
            cands.append(c)
            same = CardHypothesis(0, f.quad, c.score, 0.0, "finder", len(cands) - 1)
        if cards and same is cards[0]:
            first = len(out)
        out.append(same)

    # 2.
    out += [k for k in left if all(max(overlap(k.quad, f.quad), overlap(f.quad, k.quad)) < FOUND_APART for f in found)]

    # 3.
    if first is None and cards and cards[0] in out:
        first = out.index(cards[0])
    head = out.pop(first) if first is not None else out.pop(max(range(len(out)), key=lambda i: out[i].score))
    out = [head, *sorted(out, key=lambda k: -k.score)]
    return [dataclasses.replace(k, rank=i, rel_score=k.score / max(head.score, 1e-9)) for i, k in enumerate(out, 1)]


def with_finder_outlines(cards: list[CardHypothesis], cands: list[Candidate], sig: Signals, found: list[Found],
                         similarity: Callable[[np.ndarray], float]) -> list[CardHypothesis]:
    """For the check (check.py): the card list with what the learned finder saw as a second opinion, not as the answer as in
    `with_found`. `similarity` of an outline with the known designs. New outlines are appended to `cands`.

    Flow:
      1. Each found card belongs to the listed card it overlaps most; about the same outline says nothing new.
      2. One other outline of a listed card: noted there (`other`), and compared once both are finished.
      3. Several cards inside a listed one: it may be a rectangle around them. They take its place if one of them is
         clearly more like a known design.
      4. Cards at places where none is listed are added at the end.
    """
    # 1.
    inside: dict[int, list[Found]] = {}
    new: list[Found] = []
    for f in found:
        near = [(max(overlap(k.quad, f.quad), overlap(f.quad, k.quad)), i) for i, k in enumerate(cards)]
        share, i = max(near, default=(0.0, -1))
        if share < FOUND_APART:
            new.append(f)
        elif all(corners_apart(k.quad, f.quad) > FOUND_NEAR for k in cards):
            inside.setdefault(i, []).append(f)

    def added(f: Found) -> int:
        c = score_quad(f.quad, sig, "finder")
        c.terms["finder"] = f.score
        cands.append(c)
        return len(cands) - 1

    def card(f: Found, before: CardHypothesis | None = None) -> CardHypothesis:
        i = added(f)
        if before is not None:
            cands[i].decisions = [Decision("finder", cands[before.candidate], f.quad)]
        return CardHypothesis(0, f.quad, cands[i].score, 0.0, "finder", i)

    out: list[CardHypothesis] = []
    for i, k in enumerate(cards):
        mine = inside.get(i, [])
        parts = [f for f in mine if overlap(f.quad, k.quad) >= PART_INSIDE]
        if len(parts) >= 2 and max(similarity(f.quad) for f in parts) >= similarity(k.quad) + PART_GAIN:
            # 3.
            out += sorted((card(f, k) for f in parts), key=lambda c: -c.score)
            continue
        # 2.
        if mine:
            best = max(mine, key=lambda f: overlap(f.quad, k.quad) + overlap(k.quad, f.quad))
            k = dataclasses.replace(k, other=added(best))
            cands[-1].decisions = [Decision("finder", cands[k.candidate], best.quad)]
        out.append(k)

    # 4.
    out += sorted((card(f) for f in new), key=lambda c: -c.score)
    return [dataclasses.replace(k, rank=i, rel_score=k.score / max(out[0].score, 1e-9)) for i, k in enumerate(out, 1)]


def contains_point(quad: np.ndarray, point) -> bool:
    return cv2.pointPolygonTest(np.asarray(quad, np.float32).reshape(-1, 1, 2), (float(point[0]), float(point[1])), False) >= 0


def card_at(cards: list[CardHypothesis], cands: list[Candidate], point, diag: float) -> CardHypothesis | None:
    """The card at `point` (working coordinates): the listed card containing it, else the best
    candidate containing it that passes the looser AT_* gates and does not span another listed card
    (e.g. the rectangle around a pair), after `promote_outer`. The new card gets the next rank.
    None if there is none.
    """
    for k in cards:
        if contains_point(k.quad, point):
            return k
    if not cands:
        return None

    def spans_other(quad: np.ndarray) -> bool:
        return any(contains_point(quad, k.quad.mean(axis=0)) for k in cards)

    primary = cands[0]
    for i, c in enumerate(cands):  # all of them: the user says there is a card
        t = c.terms
        if (not contains_point(c.quad, point) or abs(t["ratio_dev"]) > AT_RATIO_DEV or t["min_side"] < AT_MIN_SIDE
                or t["outside"] > AT_OUTSIDE or spans_other(c.quad)):
            continue
        j = outer_of(cands, i, diag)
        if j != i and spans_other(cands[j].quad):
            j = i
        source = c.source + ("+outer" if j != i else "") + " (at)"
        return CardHypothesis(len(cards) + 1, cands[j].quad, c.score, c.score / max(primary.score, 1e-9), source, j,
                              decisions=[Decision("promote_outer", c, cands[j].quad)] if j != i else [])
    return None


__all__ = ["CardHypothesis", "find_cards", "card_at", "primary_card", "is_other_card", "overlap"]
