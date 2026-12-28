"""Keeps the end-to-end checks in step with the page, also on a slow machine (CI).

The pages draw in the next animation frame and render outputs after a short timer. A check that reads
the page right after an action, or after a pause measured outside the page, can be earlier than that.
"""

from __future__ import annotations

from playwright.sync_api import Error as PlaywrightError, Locator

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
            # a timer first: after a mouse click, lists with buttons are drawn by a timer of 0 ms (`htmlUpdater`)
            page.evaluate(f"() => new Promise((done) => setTimeout(() => {FRAMES}, 0))")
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
    page.after_action = drawn


def _locator_action(name: str):
    """The same for the actions of a locator (`page.locator(…).click()`), on pages of `follow_page`."""
    action = getattr(Locator, name)

    def run(self, *args, **kwargs):
        result = action(self, *args, **kwargs)
        getattr(self.page, "after_action", lambda: None)()
        return result
    return run


for _name in ("click", "check", "uncheck", "fill", "hover", "press", "select_option"):
    setattr(Locator, _name, _locator_action(_name))
