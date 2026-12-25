"""End-to-end check of the line art page (src/web/lineart.html, plan 30) in headless Chromium.

Not part of the pytest suite. Sections (all by default, the ones that can run):

- backend: the page with `card-straightener picker`: opening a card, a moving slider, presets, undo, the
  steps, the frame of the art window, views, layers, saving (the PNG equals Python's drawing), a click on
  an object (only with the model SlimSAM in .models/), the phone width, the restored settings.
- static: the build on a plain server, computing in the browser. The question before the download, the
  drawing (compared with Python and the same models), SVG, the models dialog. Needs
  `uv run scripts/build_offline.py && npm run build`.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_lineart.py [--synthetic | --image examples/SM9_EN_53.png] [--sections backend] [--shots DIR]
"""

from __future__ import annotations

import argparse
import io
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from xml.etree import ElementTree

import cv2
import numpy as np
from PIL import Image
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout, sync_playwright
from static_server import ROOT, StaticServer

from card_straightener import models
from card_straightener.imageio import load_image
from card_straightener.lineart import Lineart
from card_straightener.lineart.options import from_json

sys.path.insert(0, str(ROOT / "tests" / "python"))

LONG = 120_000  # ms: the models on a slow machine
SMALL = ("edges", "ocr", "subject", "upscale")  # ticked in the first question
results: dict[str, bool] = {}
errors: list[str] = []
started = time.monotonic()


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(f"{time.monotonic() - started:6.1f} s  " + ("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)


def state(page: Page, what: str):
    return page.evaluate(f"() => CS.lineart.{what}")


def wait_drawn(page: Page, that: str = "true") -> bool:
    """Until the drawing is finished and `that` (JavaScript) holds; the settings change with a delay."""
    try:
        page.wait_for_function(f"() => CS.lineart.info && !CS.lineart.working && ({that})", timeout=LONG)
        page.wait_for_timeout(150)  # a slider's delay
        page.wait_for_function("() => CS.lineart.info && !CS.lineart.working", timeout=LONG)
        return True
    except PlaywrightTimeout:
        print("     waited in vain for", that, page.evaluate("""() => { const c = CS.lineart; return { info: !!c.info, working: c.working, shown: c.shown, view: c.view,
            marks: c.settings.marks.length, toasts: [...document.querySelectorAll('.toast')].map((t) => t.textContent) }; }"""))
        return False


def slide(page: Page, name: str, value: float) -> None:
    """Move a slider as the mouse does: several `input`, one `change`."""
    page.evaluate("""([name, value]) => { const el = document.querySelector(`[name="${name}"]`), from = Number(el.value);
        for (let i = 1; i <= 4; i++) { el.value = from + (value - from) * i / 4; el.dispatchEvent(new Event('input', { bubbles: true })); }
        el.dispatchEvent(new Event('change', { bubbles: true })); }""", [name, value])


def choose(page: Page, combo: str, value: str) -> None:
    page.click(f'.toolbar [data-combo="{combo}"] [data-role="toggle"]')
    page.click(f'.combo-button__menu:not([hidden]) [data-value="{value}"]')


def saved(page: Page, value: str) -> tuple[str, bytes]:
    with page.expect_download(timeout=LONG) as d:
        choose(page, "save", value)
    return d.value.suggested_filename, Path(d.value.path()).read_bytes()


def agree(a: np.ndarray, b: np.ndarray) -> float:
    """Share of the ink of each drawing that lies within 2 px of the other's."""
    a, b = (a < 128).astype(np.uint8), (b < 128).astype(np.uint8)
    if a.shape != b.shape:
        return 0.0
    near = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    return float(min(cv2.dilate(y, near)[x > 0].mean() if x.any() else 1.0 for x, y in ((a, b), (b, a))))


def grey(data: bytes) -> tuple[np.ndarray, float]:
    im = Image.open(io.BytesIO(data))
    return np.asarray(im.convert("L")), round(float(im.info.get("dpi", (0, 0))[0]))


def watch(page: Page) -> None:
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not m.text.startswith("Failed to load resource:") else None)
    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 and not r.url.endswith(("/about.json", "/offline.json", "/api/ping")) else None)
    page.on("pageerror", lambda e: errors.append(str(e)))


def with_backend(browser, image: Path, shots: Path | None) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as tmp:
        server = subprocess.Popen([sys.executable, "-m", "card_straightener", "picker", tmp, "--port", str(port), "--annotations", f"{tmp}/a.jsonl"],
                                  cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.2)
            page = browser.new_context(viewport={"width": 1280, "height": 760}, accept_downloads=True, device_scale_factor=1.25).new_page()  # as Windows scales laptops
            watch(page)
            backend(page, f"http://127.0.0.1:{port}/lineart.html", image, shots)
        finally:
            server.terminate()
            server.wait(timeout=20)


def position(page: Page) -> None:
    """Where the picture is: in the middle, the same place after another step, moved by two fingers, zoomed by a pinch."""
    def middle() -> tuple[float, float]:
        at = page.evaluate("() => CS.lineart.stage.place(0, 0.5, 0.5)")
        return at["x"], at["y"]

    def zoomed() -> float:
        return page.evaluate("() => CS.lineart.stage.place(0, 1, 0).x - CS.lineart.stage.place(0, 0, 0).x")

    def near(a, b, by: float = 2) -> bool:
        return abs(a[0] - b[0]) <= by and abs(a[1] - b[1]) <= by

    page.keyboard.press("f")
    stage, canvas = (page.locator(s).bounding_box() for s in ('[data-role="stage"]', '[data-role="canvas"]'))
    centre = (stage["width"] / 2, stage["height"] / 2)
    check("backend: the canvas is as large as its area", abs(stage["width"] - canvas["width"]) < 1 and abs(stage["height"] - canvas["height"]) < 1, f"{stage} {canvas}")
    check("backend: the picture is in the middle", near(middle(), centre), f"{middle()} {centre}")
    page.keyboard.press("1")
    page.wait_for_timeout(200)
    check("backend: also after another step", near(middle(), centre), f"{middle()} {centre}")

    page.mouse.move(stage["x"] + centre[0], stage["y"] + centre[1])
    size = zoomed()
    page.mouse.wheel(0, 30 * 1.25)  # Playwright divides by the display's scale
    page.wait_for_timeout(300)  # ends the swipe
    moved = middle()
    check("backend: two fingers on a trackpad move the picture", near(moved, (centre[0], centre[1] - 30)) and abs(zoomed() - size) < 1, f"{moved} {centre}")
    page.keyboard.press("5")
    page.wait_for_timeout(300)
    check("backend: a moved picture stays where it is after another step", near(middle(), moved), f"{middle()} {moved}")
    page.mouse.wheel(0, -120 * 1.25)
    page.wait_for_timeout(100)
    check("backend: the mouse wheel zooms", zoomed() > size * 1.1)

    page.keyboard.press("f")
    page.wait_for_timeout(100)
    size, start = zoomed(), middle()
    cdp = page.context.new_cdp_session(page)

    def fingers(kind: str, *points: tuple[float, float]) -> None:
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": stage["x"] + centre[0] + x, "y": stage["y"] + centre[1] + y, "id": i} for i, (x, y) in enumerate(points)]})
    fingers("touchStart", (-50, 0), (50, 0))
    for i in range(1, 6):
        fingers("touchMove", (-50 + 8 * i, 10 * i), (50 + 10 * i, 10 * i))  # never quite parallel
    fingers("touchEnd")
    page.wait_for_timeout(100)
    now = middle()
    check("backend: two fingers on the screen move the picture without zooming", abs(zoomed() - size) < 1 and near(now, (start[0] + 45, start[1] + 50), 4), f"{size} {zoomed()} {start} {now}")
    fingers("touchStart", (-50, 0), (50, 0))
    for i in range(1, 6):
        fingers("touchMove", (-50 - 15 * i, 0), (50 + 15 * i, 0))
    fingers("touchEnd")
    page.wait_for_timeout(100)
    check("backend: a pinch zooms", zoomed() > size * 1.3, f"{size} {zoomed()}")
    check("backend: the minimap shows the visible part when zoomed in", page.locator(".minimap__canvas").is_visible())
    mini = page.locator(".minimap__canvas").bounding_box()
    page.mouse.click(mini["x"] + mini["width"] / 2, mini["y"] + mini["height"] / 2)
    page.wait_for_timeout(100)
    check("backend: a click in the minimap goes there", near(middle(), centre, 6), f"{middle()} {centre}")
    page.click(".minimap__fit")
    page.wait_for_timeout(100)
    check("backend: its button fits the picture", abs(zoomed() - size) < 1 and page.is_disabled(".minimap__fit"))


def backend(page: Page, url: str, image: Path, shots: Path | None) -> None:
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    check("backend: nothing can be saved before a card is open", page.locator('[data-combo="save"] [data-role="main"]').is_disabled())
    page.set_input_files('[data-role="file"]', str(image))
    check("backend: opening a card draws it without a question", wait_drawn(page), str(errors))
    check("backend: every step has its picture", page.evaluate("() => [...document.querySelectorAll('.step-strip [data-thumb]')].filter((c) => c.width === 200).length") == 6)
    reference = Lineart(load_image(image).bgr)

    # saving
    name, data = saved(page, "result.png")
    ink, dpi = grey(data)
    share = agree(ink, reference.run(from_json({})).image)
    check("backend: the saved PNG is Python's drawing", share > 0.999 and dpi == 300 and name == f"{image.stem}-lineart.png", f"{share:.3f}, {dpi} dpi, {name}")
    for value in ("result.svg", "colors.svg", "numbers.svg"):
        name, data = saved(page, value)
        root = ElementTree.fromstring(data)
        check(f"backend: {value} is an SVG", root.tag.endswith("svg") and name.endswith(".svg"), name)
    name, data = saved(page, "numbers.png")
    check("backend: colour by numbers has a legend below", grey(data)[0].shape[0] > ink.shape[0] and grey(data)[0].shape[1] == ink.shape[1])

    # settings
    slide(page, "detail_subject", 90)
    slide(page, "detail_subject", 100)
    check("backend: a slider changes the drawing", wait_drawn(page, "CS.lineart.settings.detail_subject === 100"))
    check("backend: ↺ appears beside a changed setting", page.locator('[data-reset="detail_subject"]').is_visible())
    page.click('[data-history="undo"] [data-role="toggle"]')
    listed = page.locator(".combo-button__menu:not([hidden]) [data-value]").all_inner_texts()
    check("backend: ▾ lists the steps with their values", "subject detail: 100 %" in listed[0] and "subject detail: 90 %" in listed[1], str(listed))
    page.click('.combo-button__menu:not([hidden]) [data-value="all"]')
    check("backend: back to the start", wait_drawn(page, "CS.lineart.settings.detail_subject === 50"))
    page.click('[data-history="redo"] [data-role="toggle"]')
    page.click('.combo-button__menu:not([hidden]) [data-value="2"]')
    check("backend: redo two steps at once", wait_drawn(page, "CS.lineart.settings.detail_subject === 100"))
    page.click('[data-action="undo"]')
    check("backend: undo takes back one move of the slider", wait_drawn(page, "CS.lineart.settings.detail_subject === 90"), str(state(page, "settings")))
    page.keyboard.press("Control+z")
    check("backend: Ctrl+Z the other one", wait_drawn(page, "CS.lineart.settings.detail_subject === 50"))
    page.evaluate("() => { for (let i = 0; i < 13; i++) for (const v of [60, 50]) { const el = document.querySelector('[name=detail_background]'); el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); } }")
    page.click('[data-history="undo"] [data-role="toggle"]')
    menu = page.locator(".combo-button__menu:not([hidden])")
    note = menu.locator(".combo-button__note")
    check("backend: a long history ends with a line of text, not an entry", note.count() == 1 and "older" in note.inner_text() and note.evaluate("(e) => e.tagName === 'DIV' && !e.dataset.value"))
    left = page.evaluate("""() => [...document.querySelectorAll('.combo-button__menu:not([hidden]) :is(.combo-button__note, .combo-button__option-text)')].map((e) => {
        const r = document.createRange(); r.selectNodeContents(e); return Math.round(r.getBoundingClientRect().left); })""")
    check("backend: it is in line with the texts of the entries", len(set(left)) == 1, str(left))
    if shots:
        note.scroll_into_view_if_needed()
        page.screenshot(path=str(shots / "lineart-history.png"))
    note.click()
    page.keyboard.press("ArrowUp")  # from the first entry to the last one
    check("backend: a click on it does nothing, the keys skip it", menu.count() == 1 and page.evaluate("() => document.activeElement.dataset.value") == "all")
    page.keyboard.press("Escape")
    wait_drawn(page)
    page.click('[data-preset="simple"]')
    check("backend: a preset", wait_drawn(page, "CS.lineart.settings.colors === 8") and page.get_attribute('[data-preset="simple"]', "aria-pressed") == "true")
    _, data = saved(page, "result.png")
    share = agree(grey(data)[0], reference.run(from_json(state(page, "settings"))).image)
    check("backend: the preset's drawing equals Python's", share > 0.999, f"{share:.3f}")

    # steps: a click shows the step and opens its group; opening a group does not change the picture
    page.click('.step-strip [data-step="2"]')
    check("backend: a click on a step shows it", state(page, "shown") == 2 and page.evaluate("() => document.querySelector('details[data-step=\"2\"]').open"))
    page.click('details[data-step="5"] summary')
    check("backend: opening a group keeps the picture", state(page, "shown") == 2)
    slide(page, "shortest", 200)
    check("backend: a setting that the shown step does not depend on shows its own step", wait_drawn(page) and state(page, "shown") == 5, str(state(page, "shown")))
    page.keyboard.press("6")
    check("backend: a number key shows a step", state(page, "shown") == 6)

    position(page)

    # the frame: drag its right side to the left
    page.keyboard.press("1")
    check("backend: the full card is the default", page.input_value('[data-role="window"]') == "full" and state(page, "info.art_window") == [0, 0, 1, 1])
    page.select_option('[data-role="window"]', "art")
    check("backend: the art window as a choice", wait_drawn(page, "CS.lineart.settings.window === 'art'") and state(page, "info.art_window") != [0, 0, 1, 1])
    page.keyboard.press("1")
    page.wait_for_timeout(200)
    before = state(page, "info.art_window")
    box = page.locator('[data-role="canvas"]').bounding_box()
    at = page.evaluate("([x, y]) => CS.lineart.stage.place(0, x, y)", [before[2], (before[1] + before[3]) / 2 + 0.03])
    page.mouse.move(box["x"] + at["x"], box["y"] + at["y"])
    page.mouse.down()
    page.mouse.move(box["x"] + at["x"] - 60, box["y"] + at["y"], steps=5)
    page.mouse.up()
    wait_drawn(page, "Array.isArray(CS.lineart.settings.window)")
    after = state(page, "info.art_window")
    check("backend: dragging the frame draws another part", after[2] < before[2] - 0.05 and after[:2] == [round(v, 4) for v in before[:2]], f"{before} {after}")
    check("backend: the art window is now set by hand", page.input_value('[data-role="window"]') == "hand")
    page.select_option('[data-role="window"]', "full")
    check("backend: back to the full card", wait_drawn(page, "!CS.lineart.settings.window") and state(page, "info.art_window") == [0, 0, 1, 1])

    # a click marks an object, a click on the mark removes it
    if models.available("click"):
        page.keyboard.press("6")
        choose(page, "click", "remove")
        page.locator('[data-role="canvas"]').click(position={"x": box["width"] / 2, "y": box["height"] / 2})
        check("backend: a click marks an object", wait_drawn(page, "CS.lineart.settings.marks.length === 1") and page.locator(".mark-chip").count() == 1)
        page.click(".mark-chip")
        check("backend: a click on the mark removes it", wait_drawn(page, "CS.lineart.settings.marks.length === 0") and page.locator(".mark-chip").count() == 0)
    else:
        print("     (skipped: marks need the model `click`)")

    # views and layers
    choose(page, "view", "numbers")
    page.click('.step-strip [data-step="1"]')
    check("backend: another step while the numbers are drawn ends the busy sign", wait_drawn(page, "CS.lineart.shown === 1"))
    page.click('.step-strip [data-step="6"]')
    for view in ("colors", "numbers", "side", "result"):
        choose(page, "view", view)
        check(f"backend: view {view}", wait_drawn(page, f"CS.lineart.view === '{view}'") and (view == "side" or view in state(page, "pictures")))
        if shots:
            page.wait_for_timeout(200)
            page.screenshot(path=str(shots / f"lineart-{view}.png"))
    page.check('[name="color_names"]')
    check("backend: colour names show colour by numbers", wait_drawn(page, "CS.lineart.settings.color_names") and state(page, "view") == "numbers")
    names = [t for t in ElementTree.fromstring(saved(page, "numbers.svg")[1]).itertext() if any(c.isalpha() for c in t)]
    check("backend: and the names are in the saved legend", len(names) >= 2, str(names))
    choose(page, "view", "result")
    wait_drawn(page)
    page.click('[data-tab-button="layers"]')
    page.check('[data-layer="flat"] [data-role="on"]')
    check("backend: a layer of one's own is no step any more", wait_drawn(page) and page.locator(".step-strip__step--on").count() == 0)
    page.click('.step-strip [data-step="6"]')
    check("backend: a step sets the layers again", not page.is_checked('[data-layer="flat"] [data-role="on"]') or page.wait_for_function(
        "() => !document.querySelector('[data-layer=\"flat\"] [data-role=\"on\"]').checked", timeout=5000) is not None)

    # laptop and phone width
    check("backend: the toolbar fits at 1280 px", page.evaluate("() => { const t = document.querySelector('.toolbar'); return t.scrollWidth <= t.clientWidth; }"))
    page.set_viewport_size({"width": 390, "height": 780})
    page.click('[data-tab-button="steps"]')
    check("backend: on a phone the steps are a tab", page.locator('.side-panel [data-step="3"]').last.is_visible() and page.locator(".step-strip").is_hidden())
    page.click('.side-panel .step-strip__step[data-step="4"]')
    check("backend: and work there", state(page, "shown") == 4)
    if shots:
        page.wait_for_timeout(300)
        page.screenshot(path=str(shots / "lineart-phone.png"))
    page.set_viewport_size({"width": 1280, "height": 760})

    # the next visit
    page.reload()
    page.wait_for_function("() => window.CS && CS.lineart", timeout=20_000)
    kept = state(page, "settings")
    check("backend: the settings are kept, marks and window are not", kept["colors"] == 8 and kept["shortest"] == 200 and not kept["marks"] and not kept["window"], json.dumps(kept))


def static(browser, image: Path, shots: Path | None) -> None:
    with StaticServer(ROOT / "dist" / "web") as url:
        page = browser.new_context(viewport={"width": 1280, "height": 760}, accept_downloads=True).new_page()
        watch(page)
        page.goto(f"{url}lineart.html")
        page.wait_for_selector(".backend-group--static", timeout=20_000)
        page.set_input_files('[data-role="file"]', str(image))
        page.wait_for_selector("dialog[open] .detect-dialog__models", timeout=20_000)
        ticked = page.evaluate("() => [...document.querySelectorAll('dialog[open] input:checked')].map((x) => x.name.slice(6))")
        check("static: asks before the download, the small models are ticked", sorted(ticked) == sorted(SMALL), str(ticked))
        if shots:
            page.screenshot(path=str(shots / "lineart-question.png"))
        page.click('dialog[open] .dialog__button[value=""]')
        page.wait_for_selector('[data-action="start"]:not([hidden])', timeout=5000)
        check("static: after Cancel nothing is loaded, a button offers it again", state(page, "engine.local.state") == "idle")
        page.click('[data-action="start"]')
        page.click('dialog[open] .dialog__button--primary')
        check("static: draws in the browser", wait_drawn(page), str(errors))
        used = state(page, "info.models")
        check("static: with the downloaded models", [m for m in used if used[m]] == [m for m in used if m in SMALL], str(used))

        # the same models in Python
        if all(models.is_installed(m) for m in SMALL):
            real = models.available
            models.available = lambda name: name in SMALL and real(name)
            try:
                expected = Lineart(load_image(image).bgr).run(from_json({})).image
            finally:
                models.available = real
            share = agree(grey(saved(page, "result.png")[1])[0], expected)
            check("static: the drawing equals Python's", share > 0.99, f"{share:.3f}")
        slide(page, "width", 200)
        check("static: a slider changes the drawing", wait_drawn(page, "CS.lineart.settings.width === 200"))
        _, data = saved(page, "numbers.svg")
        check("static: colour by numbers as SVG", ElementTree.fromstring(data).tag.endswith("svg"))

        page.click('[data-role="engine-menu"]')
        page.click('.combo-button__menu:not([hidden]) [data-value="models"]')
        page.wait_for_selector("dialog[open] .detect-dialog__models", timeout=10_000)
        listed = page.evaluate("() => [...document.querySelectorAll('dialog[open] [data-panel-action=\"use\"]')].map((x) => x.dataset.model)")
        check("static: the dialog lists the models of the line art only", "depth" not in listed and {"click", "drawing", "figure"} <= set(listed), str(listed))
        page.uncheck('dialog[open] [data-panel-action="use"][data-model="edges"]')
        page.click("dialog[open] .dialog__close")
        check("static: a switched off model is not used", wait_drawn(page, "!CS.lineart.info.models.edges") and "ink" in state(page, "info.sources"), str(state(page, "info.sources")))

        page.reload()
        page.wait_for_function("() => window.CS && CS.lineart", timeout=20_000)
        page.set_input_files('[data-role="file"]', str(image))
        check("static: no question the next time", wait_drawn(page) and page.locator("dialog[open]").count() == 0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", type=Path, default=ROOT / "examples" / "SM9_EN_53.png")
    ap.add_argument("--synthetic", action="store_true", help="use a card made here instead of an example (CI)")
    ap.add_argument("--sections", nargs="*", choices=("backend", "static"), default=["backend", "static"])
    ap.add_argument("--shots", type=Path, help="write screenshots to this directory")
    args = ap.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        if args.synthetic:
            from test_lineart import make_card

            args.image = Path(tmp) / "card.png"
            cv2.imwrite(str(args.image), make_card())
        browser = pw.chromium.launch()
        if "backend" in args.sections:
            with_backend(browser, args.image, args.shots)
        if "static" in args.sections:
            if (ROOT / "dist" / "web" / "offline.json").exists() and (ROOT / "dist" / "web" / "lineart.html").exists():
                static(browser, args.image, args.shots)
            else:
                print("     (skipped: static needs scripts/build_offline.py and npm run build)")
        browser.close()
    check("no browser errors", not errors, "; ".join(errors[:5]))
    bad = [n for n, ok in results.items() if not ok]
    print(f"{len(results) - len(bad)}/{len(results)} passed" + (f"; failed: {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
