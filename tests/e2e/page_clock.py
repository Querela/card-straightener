"""Keeps the end-to-end checks in step with the page, also on a slow machine (CI).

The pages draw in the next animation frame and render outputs after a short timer. A check that reads
the page right after an action, or after a pause measured outside the page, can be earlier than that.
"""

from __future__ import annotations

from playwright.sync_api import Error as PlaywrightError

FRAMES = "requestAnimationFrame(() => requestAnimationFrame(() => done()))"  # the second one follows the drawing


def follow_page(page) -> None:
    """From now on every action on the page returns after it has drawn, and `page.wait_for_timeout`
    runs on the page's clock: after the page's own timers of up to that length, and the drawing.

    Not a replacement for waiting for a condition: what depends on a request, a worker or an image
    still needs `wait_for_function` or `wait_for_selector`. Swipes (`mouse.wheel`) are left alone:
    their timing is part of the checks."""
    pause = page.wait_for_timeout

    def drawn() -> None:
        try:
            page.evaluate(f"() => new Promise((done) => {FRAMES})")
        except PlaywrightError:
            pass  # the action opened another page

    def then_drawn(action):
        def run(*args, **kwargs):
            result = action(*args, **kwargs)
            drawn()
            return result
        return run

    def page_pause(ms: float) -> None:
        try:
            page.evaluate(f"(ms) => new Promise((done) => setTimeout(() => {FRAMES}, ms))", ms)
        except PlaywrightError:
            pause(ms)

    page.wait_for_timeout = page_pause
    for owner, names in ((page, ("click", "check", "uncheck", "fill", "hover", "select_option", "set_viewport_size")),
                         (page.keyboard, ("press",)), (page.mouse, ("click", "move", "up"))):
        for name in names:
            setattr(owner, name, then_drawn(getattr(owner, name)))
