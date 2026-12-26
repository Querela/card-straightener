"""The detection as JSON for the picker: the same for the bridge (`cli/webapp.py`, /api/detect and
/api/outline) and the browser (`browser.py`, Pyodide), so both sources give the page the same hint.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .layers import LAYER_GROUPS, LAYER_INFO, available_layers, candidates_legend
from .outline import representations
from .pipeline import Result

EDGES = ("top", "right", "bottom", "left")


def line_through(a, b) -> list[float]:
    """Homogeneous line [a, b, c] (a² + b² = 1) through two points."""
    ln = np.cross([a[0], a[1], 1.0], [b[0], b[1], 1.0])
    return [float(v) for v in ln / (np.hypot(ln[0], ln[1]) or 1.0)]


def hint_sides(quad, refined) -> list[dict[str, Any]]:
    """The sides of the final quad as lines, with the refinement's support and bend.

    The refined side lines can differ from the final quad: a later step may move a side, e.g.
    from the card's inner border line out onto its edge (warning "border_snap"). The hint shows
    what the quad really uses; `offset` says how far (px, at the side's middle) the refined line
    was, which the "refined" debug layer still shows.
    """
    q = np.asarray(quad, dtype=float)
    by_name = {s.name: s for s in refined}
    out = []
    for i, name in enumerate(EDGES):  # top = TL-TR, right = TR-BR, bottom = BR-BL, left = BL-TL
        a, b = q[i], q[(i + 1) % 4]
        side = {"name": name, "line": line_through(a, b)}
        r = by_name.get(name)
        if r is not None:
            mid = (a + b) / 2
            ln = np.asarray(r.line, dtype=float)
            side.update(support=round(float(r.support), 3), bend=round(float(r.bend), 4),
                        offset=round(float(abs(ln[0] * mid[0] + ln[1] * mid[1] + ln[2]) / (np.hypot(ln[0], ln[1]) or 1.0)), 1))
        out.append(side)
    return out


def outline_guides(r: Result) -> dict[str, Any]:
    """The detected card outline for the picker ("Adopt: outline"), see docs/outline.md.

    * `outline`: the exact output outline (debug tile 1b) as a closed polygon, for display.
    * `key`: the model key points: 8 edge points on the quad's side lines (what Adopt's
      corners already give), bend points where a side curves, one point per rounded corner.
    * `simplified`: the measured outline thinned by Douglas–Peucker, one polyline per stretch
      where a clear edge was found (for comparison).
    """
    rep = representations(r)
    model = rep.model
    def pts(a):
        return np.round(np.asarray(a, float), 2).tolist()
    return {"outline": pts(model.polygon(n_side=40, n_arc=8)), "key": [k.to_json() for k in rep.key],
            "simplified": [pts(part) for part in rep.simplified], "radius": round(model.radius * model.side_scale(0), 2),
            "stats": {k: {f: (None if isinstance(v, float) and not np.isfinite(v) else v) for f, v in st.items()}
                      for k, st in rep.stats.items()}}  # NaN (nothing measured) is not valid JSON


def picker_warning(w: dict[str, Any], rec: dict[str, Any]) -> dict[str, Any]:
    """The pipeline's warning in the picker's words: the card list's note names the Cards row, not
    the command line's flags."""
    if w["code"] == "multiple_cards" and len(rec["cards"]) > 1:
        return w | {"message": f"{len(rec['cards'])} cards in the photo, showing card {rec['card']}: "
                               "choose another one under Cards (Look for other cards off: single card mode)"}
    return w


def detect_json(r: Result, path: str | None) -> dict[str, Any]:
    """The hint: quad, side lines, candidates, warnings, metrics and the available layers."""
    rec = r.to_json()
    names = available_layers(r)
    return {
        "path": path,
        "quad": rec["quad"],
        "flat": r.flat,
        "sides": hint_sides(rec["quad"], r.refinement.sides),
        "candidates": candidates_legend(r) if "candidates" in names else [],
        # the cards in the photo (plan 20): rank, quad (coarse, photo px), score relative to card 1; `card`: the one shown
        "card": rec["card"],
        "cards": [{k: c[k] for k in ("rank", "quad", "rel_score", "source")} for c in rec["cards"]],
        "warnings": [picker_warning(w, rec) for w in rec["warnings"]],
        "metrics": rec["metrics"],
        "occlusion": rec["metrics"].get("occlusion"),
        "timings": rec["timings"],
        "layers": [{"name": n, "info": LAYER_INFO[n], "group": LAYER_GROUPS[n]} for n in names],
    }


def outline_json(r: Result, path: str | None) -> dict[str, Any]:
    """The detected outline as guides to adopt ("Adopt: outline"): see `outline_guides`."""
    return {"path": path, "quad": np.round(r.quad, 2).tolist(), **outline_guides(r)}


__all__ = ["EDGES", "line_through", "hint_sides", "outline_guides", "detect_json", "outline_json"]
