"""The line art in the browser (Pyodide, plan 30): the calls `src/web/detect/engine.js` makes.

The steps run models in their middle, but Python in the browser cannot wait for one in every browser.
So `run` stops at a missing model answer and says which model it needs with which input
(`NeedsModel`); the worker runs that model, hands the answer over and calls `run` again. The steps
already done come from the cache of `Lineart`, so starting again costs next to nothing:

    prepare(pixels, w, h, key)
    while (r = run(key, options)).model:  provide(await model(r.model, r.index, inputs()))
    picture(key, "result")

A model that fails is reported with `mark_failed`; the next `run` goes on without it.
"""

from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from typing import Any

import numpy as np

from .. import models
from ..browser import _array, _out
from ..imageio import from_pixels
from . import pictures
from .options import from_json
from .steps import Lineart, LineartResult

KEEP = 2  # cards kept with the results of their steps

_cards: OrderedDict[str, Lineart] = OrderedDict()
_results: dict[str, LineartResult] = {}
_enabled: set[str] = set()  # models the page has complete and switched on
_answers: dict[tuple, list[np.ndarray]] = {}  # of the models, until the run that needs them is through
_wanted: NeedsModel | None = None


class NeedsModel(BaseException):
    """Not an `Exception`: the steps go on without a model that failed, but must not go on here."""

    def __init__(self, name: str, index: int, inputs: dict[str, np.ndarray], key: tuple):
        super().__init__(name)
        self.name, self.index, self.inputs, self.key = name, index, inputs, key


def _answer(name: str, index: int, x: np.ndarray | dict[str, np.ndarray]) -> list[np.ndarray]:
    """The runner for `models`: the answer if the worker gave it already."""
    inputs = x if isinstance(x, dict) else {"": x}
    digest = hashlib.sha1()
    for v in inputs.values():
        digest.update(np.ascontiguousarray(v))
    key = (name, index, digest.hexdigest())
    if key not in _answers:
        raise NeedsModel(name, index, inputs, key)
    return _answers[key]


def set_models(names: Any) -> None:
    global _enabled
    _enabled = set(names.to_py() if hasattr(names, "to_py") else names)
    models.set_runner(_answer, lambda name: name in _enabled)


def mark_failed(name: str, error: str) -> None:
    models.mark_failed(name, error)


def prepare(pixels: Any, width: int, height: int, key: str) -> None:
    if key not in _cards:
        _cards[key] = Lineart(from_pixels(_array(pixels, (height, width, 4), np.uint8)).bgr)
    _cards.move_to_end(key)
    while len(_cards) > KEEP:
        old, _ = _cards.popitem(last=False)
        _results.pop(old, None)


def run(key: str, options: str = "{}", colors: bool = False, composition: bool = False) -> str:
    """JSON: the finished result's `pictures.info`, or the model to run next: {model, index, inputs:
    [{name, type, dims}]} (name "": the model's only input), or {error} for settings that cannot work."""
    global _wanted
    card = _cards[key]
    _cards.move_to_end(key)
    try:
        result = card.run(from_json(json.loads(options)), colors=colors, composition=composition)
    except NeedsModel as need:
        _wanted = need
        return json.dumps({"model": need.name, "index": need.index, "inputs": [
            {"name": n, "type": str(v.dtype), "dims": list(v.shape)} for n, v in need.inputs.items()]})
    except ValueError as exc:
        return json.dumps({"error": str(exc)})
    _answers.clear()
    _wanted = None
    _results[key] = result
    return json.dumps(pictures.info(card, result))


def inputs() -> list[bytes]:
    """The data of the inputs that the last `run` asked for."""
    return [np.ascontiguousarray(v).tobytes() for v in _wanted.inputs.values()] if _wanted else []


def provide(data: Any, shapes: Any) -> None:
    """All float32 outputs of the model that the last `run` asked for."""
    if _wanted:
        _answers[_wanted.key] = [_array(d, s).copy() for d, s in zip(data, shapes)]


def picture(key: str, name: str) -> tuple[bytes, list[int]]:
    """A picture of the last result (`pictures.PICTURES`) as RGBA pixels."""
    return _out(pictures.picture(_results[key], name))


def legend(key: str) -> str:
    """JSON: the colours of colour by numbers and their pens (`LineartResult.legend_json`)."""
    return json.dumps(_results[key].legend_json())


def svg(key: str, name: str, dpi: float) -> str:
    return pictures.svg(_results[key], name, dpi)
