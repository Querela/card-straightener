"""Run an end-to-end check in a browser whose animation frames come late, as on a busy or slow computer.

The pages draw on the next frame. A check that reads something at once instead of waiting for it passes on a fast
computer and fails now and then in CI; here it fails every time.

Run: uv run --group e2e tests/e2e/slow_frames.py e2e_bleed.py --synthetic   (takes up to twice as long)
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

from playwright.sync_api import Browser

LATE = 120  # ms
SCRIPT = f"""(() => {{
  const next = window.requestAnimationFrame.bind(window);
  window.requestAnimationFrame = (f) => next(() => setTimeout(() => f(performance.now()), {LATE}));
}})()"""


def slowed(method):
    """`Browser.new_page` or `new_context` with the late frames in every page."""
    def call(self, **options):
        target = method(self, **options)
        target.add_init_script(SCRIPT)
        return target
    return call


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    here = Path(__file__).resolve().parent
    Browser.new_page, Browser.new_context = slowed(Browser.new_page), slowed(Browser.new_context)
    sys.argv = [str(here / Path(sys.argv[1]).name), *sys.argv[2:]]
    runpy.run_path(sys.argv[0], run_name="__main__")
