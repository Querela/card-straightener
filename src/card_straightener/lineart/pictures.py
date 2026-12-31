"""What the page shows of a result (plan 30): one picture per step, as RGBA, and the files to save.
The backend and the browser both answer with these.

Drawings are black with transparency, so the page can lay them over the card or over the colours.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .. import models, skeleton
from . import numbers, planes, shading
from .lines import ellipse
from .steps import Lineart, LineartResult

SOURCES = ("edges", "drawing", "ink", "borders")
COMPOSED = ("study_planes", "study_shapes", "study_lines")  # need a run with `composition`
PICTURES = ("art", "filled", "subject", "flat", "planes", "lines", "tones", "light", "study_tones", "layout", *COMPOSED, "result", "colors", "numbers", "poor", *SOURCES)
COLORED = ("flat", "light", "numbers", "poor", "colors")  # need a run with `colors`
SHADE = (90, 0, 30)  # RGB laid over what is not the subject


def _solid(bgr: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGBA)


def _ink(dark: np.ndarray) -> np.ndarray:
    """Black where `dark` is 255, transparent where it is 0."""
    out = np.zeros((*dark.shape, 4), np.uint8)
    out[..., 3] = dark
    return out


def picture(r: LineartResult, name: str) -> np.ndarray:
    """One of `PICTURES` as RGBA; KeyError for one this result does not have (see `names`)."""
    if name == "art":
        return _solid(r.cut)
    if name == "filled":
        return _solid(r.art)
    if name == "subject" and r.subject is not None:
        out = np.zeros((*r.subject.shape, 4), np.uint8)
        out[r.subject == 0] = (*SHADE, 190)
        return out
    if name == "flat" and r.flat is not None:
        return _solid(r.flat)
    if name == "planes":
        out = _solid(planes.tinted(r.planes()))
        if r.drawn is not None:
            out[r.drawn == 0] = 0
        return out
    if name == "lines":
        return _ink(cv2.dilate(r.lines, ellipse(3)) * 255)
    if name in ("tones", "study_tones"):
        return _solid(r.tones(study=name == "study_tones"))
    if name in COMPOSED and r.study_step is not None:
        return _solid(r.study(name.removeprefix("study_")))
    if name == "layout":
        return _solid(skeleton.picture(r.skeleton(), r.options.study_names))
    if name == "light" and r.light_step is not None:
        return _solid(r.paint(True, paper=True))
    if name == "result":
        return _ink(255 - r.image)
    if name == "colors" and r.colors is not None:
        return _solid(r.colors)
    if name == "numbers" and r.flat is not None:
        return _solid(numbers.picture(r.numbers(), r.options.px(1), r.legend(), r.options.painted, r.options.numbered,
                                       shading.hints(r.light()[2], r.options.px(1)) if r.options.light_on_numbers else None))
    if name == "poor" and r.flat is not None and r.options.pens:
        return numbers.poor(r.numbers(), r.poor_areas(), r.options.px(1), r.legend(), r.options.numbered)
    if name in r.strengths:
        return _ink(np.clip(r.strengths[name] * 255, 0, 255).astype(np.uint8))
    raise KeyError(name)


def names(r: LineartResult) -> list[str]:
    """The pictures `picture` can make of this result."""
    missing = {n for n in SOURCES if n not in r.strengths}
    if r.subject is None:
        missing.add("subject")
    if r.flat is None:
        missing |= {"flat", "numbers"}
    if r.light_step is None:
        missing.add("light")
    if r.flat is None or not r.options.pens:
        missing.add("poor")
    if r.study_step is None:
        missing |= set(COMPOSED)
    if r.colors is None:
        missing.add("colors")
    return [n for n in PICTURES if n not in missing]


def svg(r: LineartResult, name: str, dpi: float = 300) -> str:
    """The result as SVG: `result`, `colors`, `numbers` or `layout`; KeyError for others."""
    if name in ("colors", "numbers") and r.flat is None:
        raise KeyError(name)
    if name == "layout":
        return skeleton.svg(r.skeleton(), r.options.study_names, dpi)
    if name == "numbers":
        return numbers.svg(r.numbers(), r.options.px(1), dpi, r.legend(), r.options.painted, r.options.numbered,
                           shading.hints_svg(r.light()[2], r.options.px(1)) if r.options.light_on_numbers else ())
    if name in ("result", "colors"):
        return r.svg(dpi, colors=name == "colors")
    raise KeyError(name)


def info(card: Lineart, r: LineartResult) -> dict[str, Any]:
    """What the page needs to know about the result besides the pictures."""
    used: dict[str, list[dict[str, Any]]] = {}  # read first: the art window below may need a model that the drawing did not
    for name, index in sorted(card.used):
        used.setdefault(name, []).append({"index": index, "sha256": models.MODELS[name]["files"][index].sha256})
    return r.to_json() | {
        "art_window": [round(v, 4) for v in card.window(r.options)],  # smaller than `window` if art leaves it
        "layout_window": [round(v, 4) for v in found] if (found := card.art_window()) else None,
        "study_window": [round(v, 4) for v in r.study_window],  # where the art is: what `COMPOSED` shows, and the frame of the guides
        "pictures": names(r), "computed": card.computed,
        "models": {name: models.available(name) for name, m in models.MODELS.items() if "lineart" in m["uses"]},
        "used": used, "failed": models.failures()}
