"""Line art and colouring pages from flat card images (plan 30, docs/plans/30-lineart.md).

    art = Lineart(bgr)
    result = art.run(LineartOptions())          # result.image: black lines on white
    art.run(replace(options, detail_subject=70))  # recomputes only what follows the changed setting

No model is needed. With TEED (`edges` in models.py) the lines are cleaner. The tool draws what the
card shows; it does not invent hidden parts. Runs in CPython and in the browser (Pyodide), so it uses
only OpenCV's core, imgproc and geometry modules.
"""

from __future__ import annotations

from .options import PRESETS, LineartOptions, Mark, preset
from .steps import Lineart, LineartResult

__all__ = ["PRESETS", "Lineart", "LineartOptions", "LineartResult", "Mark", "preset"]
