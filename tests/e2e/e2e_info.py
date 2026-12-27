"""End-to-end check of the card info page (src/web/info.html, plan 34) in headless Chromium.

Not part of the pytest suite. Sections (all by default, the ones that can run):

- backend: the page with `card-straightener webapp`: its values are Python's; then, with an invented record (what
  is recognised on a real card, as no such picture is in git): the list, one entry alone, the eyes, the labels,
  saving, the phone width, what is kept for the next visit.
- static: the build on a plain server, computing in the browser: the question before the download, the same values
  as Python's. Needs `uv run scripts/build_offline.py && npm run build`.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_info.py [--synthetic | --image examples/SWSH9_EN_69.png] [--sections backend] [--shots DIR]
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

import cv2
from page_clock import follow_page
from PIL import Image
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout, sync_playwright
from static_server import ROOT, StaticServer

from card_straightener.imageio import load_image
from card_straightener.info import inspect

sys.path.insert(0, str(ROOT / "tests" / "python"))

LONG = 120_000  # ms: Pyodide on a slow machine
results: dict[str, bool] = {}
errors: list[str] = []
started = time.monotonic()


def icon(name: str, *box: float, similarity: float = 0.9) -> dict:
    return {"name": name, "similarity": similarity, "box": list(box)}


RECORD = {  # invented
    "layout": {"kind": "art window", "similarity": 0.6, "window": [0.1, 0.12, 0.9, 0.52]},
    "border": {"kind": "yellow", "similarity": 0.95, "width": 0.04, "closed": True, "color": "#ffdd44"},
    "icons": {k: None for k in ("trainer", "leader", "team", "badge", "edition", "delta", "stage")}
    | {"type": icon("Fire", 0.88, 0.04, 0.94, 0.08), "rule": icon("ex", 0.35, 0.9, 0.95, 0.95, similarity=0.65)},
    "stamps": [icon("Pikachu", 0.6, 0.4, 0.8, 0.5)], "warnings": ["a test"], "era": "sv", "category": "Pokemon",
    "fields": {"name": [0.2, 0.04, 0.5, 0.09], "hp": [0.7, 0.04, 0.86, 0.08], "attacks": [0.08, 0.58, 0.92, 0.8], "stage": [0.04, 0.04, 0.17, 0.07],
               "weakness": [0.06, 0.85, 0.27, 0.89], "resistance": [0.3, 0.85, 0.55, 0.89], "retreat": [0.6, 0.85, 0.95, 0.89], "number": [0.18, 0.94, 0.29, 0.96]},
}


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(f"{time.monotonic() - started:6.1f} s  " + ("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)


def state(page: Page, what: str):
    return page.evaluate(f"() => CS.info.{what}")


def until(page: Page, that: str, ms: int = 10_000) -> bool:
    try:
        page.wait_for_function(f"() => {that}", timeout=ms)
        return True
    except PlaywrightTimeout:
        print("     waited in vain for", that, page.evaluate("() => [...document.querySelectorAll('.toast')].map((t) => t.textContent)"))
        return False


def watch(page: Page) -> None:
    follow_page(page)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not m.text.startswith("Failed to load resource:") else None)
    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 and not r.url.endswith(("/about.json", "/offline.json", "/api/ping")) else None)
    page.on("pageerror", lambda e: errors.append(str(e)))


def open_card(page: Page, image: Path) -> bool:
    before = state(page, "opened")
    page.set_input_files('[data-role="file"]', str(image))
    return until(page, f"CS.info.opened > {before} && CS.info.record && !CS.info.working", LONG)


def index(page: Page, label: str, which: str = "id") -> int:
    return page.evaluate("([v, k]) => CS.info.entries.findIndex((e) => e[k] === v)", [label, which])


def click_box(page: Page, i: int) -> None:
    """In the middle of an entry's box on the picture."""
    r, area = page.evaluate("(i) => CS.info.stage.rect(i)", i), page.locator('[data-role="stage"]').bounding_box()
    page.mouse.click(area["x"] + r["x"] + r["w"] / 2, area["y"] + r["y"] + r["h"] / 2)


def rim(page: Page) -> tuple[float, float]:
    r, area = page.evaluate("() => CS.info.stage.rect(3)"), page.locator('[data-role="stage"]').bounding_box()
    return area["x"] + r["x"] - 8, area["y"] + r["y"] + r["h"] * 0.6


def pixel(page: Page, x: float, y: float) -> int:
    """How bright the canvas is at a place of the card (shares)."""
    return page.evaluate("""([x, y]) => { const c = document.querySelector('[data-role="canvas"]'), e = CS.info.entries.findIndex((v) => v.id === 'layout'), r = CS.info.stage.rect(e), b = CS.info.entries[e].box;
        const w = r.w / (b[2] - b[0]), h = r.h / (b[3] - b[1]), k = devicePixelRatio;
        const d = c.getContext('2d').getImageData((r.x + (x - b[0]) * w) * k, (r.y + (y - b[1]) * h) * k, 6, 6).data; let s = 0; for (let i = 0; i < d.length; i += 4) s += d[i] + d[i + 1] + d[i + 2]; return s / 108; }""", [x, y])


def choose(page: Page, combo: str, value: str) -> None:
    page.click(f'.toolbar [data-combo="{combo}"] [data-role="toggle"]')
    page.click(f'.combo-button__menu:not([hidden]) [data-value="{value}"]')


def saved(page: Page, value: str) -> tuple[str, bytes]:
    with page.expect_download() as d:
        choose(page, "save", value)
    return d.value.suggested_filename, Path(d.value.path()).read_bytes()


def backend(browser, image: Path, shots: Path | None) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as tmp:
        server = subprocess.Popen([sys.executable, "-m", "card_straightener", "webapp", tmp, "--port", str(port), "--annotations", f"{tmp}/a.jsonl"],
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
            page.goto(f"http://127.0.0.1:{port}/info.html")
            page.wait_for_selector(".backend-group--connected", timeout=20_000)
            check("backend: before a card is open, nothing to save and no boxes", page.is_disabled('[data-combo="save"] [data-role="main"]') and page.is_disabled('[data-combo="places"] [data-role="main"]'))
            check("backend: a card is examined without a question", open_card(page, image), str(errors))
            check("backend: the values are Python's", state(page, "record") == json.loads(json.dumps(inspect(load_image(image).bgr).record())))
            page.route("**/api/info", lambda r: r.fulfill(json=RECORD))
            check("backend: the next card replaces the first", open_card(page, image) and until(page, "CS.info.record.era === 'sv'"))
            the_list(page, shots)
            one_alone(page, shots)
            line_width(page)
            eyes(page)
            labels(page, shots)
            files(page, image)
            phone_and_next_visit(page, image, shots)
            page.unroute("**/api/info")
            page.route("**/api/info", lambda r: r.fulfill(status=200, json=RECORD | {"layout": {"kind": "full art", "similarity": 0.8, "window": None}}))
            open_card(page, image)
            choose(page, "save", "art")
            check("backend: full art has no window to save, and says so", page.locator(".toast--error", has_text="full art").count() == 1)
        finally:
            server.terminate()
            server.wait(timeout=20)


def the_list(page: Page, shots: Path | None) -> None:
    text = page.inner_text('[data-role="values"]')
    check("list: values, unknown ones, warnings and what was not found", all(t in text for t in ("Scarlet & Violet", "Fire", "unknown", "a test", "Not found: team")), text)
    pieces = page.evaluate("() => [...document.querySelectorAll('[data-piece]')].map((c) => c.getBoundingClientRect()).every((r) => r.width > 5 && r.width <= 126 && r.height <= 42)")
    check("list: each icon and text beside its piece of the card", pieces and page.locator("[data-piece]").count() == 11, str(page.locator("[data-piece]").count()))
    check("list: the first group is short, without pieces", page.locator(".info-row--short").count() == 4 and page.locator(".info-row--short [data-piece]").count() == 0)
    check("list: a weaker match is marked", page.locator(".info-row .info-dot--weak").count() == 2)
    if shots:
        page.screenshot(path=str(shots / "info.png"))


def one_alone(page: Page, shots: Path | None) -> None:
    hp, attacks = index(page, "text:hp"), index(page, "text:attacks")
    page.mouse.move(5, 400)
    before = pixel(page, 0.5, 0.7)
    page.click(f'[data-choose="{hp}"]')
    page.mouse.move(5, 400)
    page.wait_for_timeout(50)
    check("alone: a click in the list shows one entry and fades out the rest", state(page, "chosen") == hp and pixel(page, 0.5, 0.7) < 0.5 * before, f"{before} {pixel(page, 0.5, 0.7)}")
    check("alone: its row is marked, also for screen readers", page.get_attribute(f'[data-choose="{hp}"]', "aria-pressed") == "true" and page.locator(".info-row--on").count() == 1)
    if shots:
        page.screenshot(path=str(shots / "info-alone.png"))
    page.click(f'[data-choose="{hp}"]')
    check("alone: the same click again shows all", state(page, "chosen") == -1 and abs(pixel(page, 0.5, 0.7) - before) < 3)
    click_box(page, attacks)
    check("alone: a click on a box does the same, its row comes into view", state(page, "chosen") == attacks
          and page.evaluate("(i) => { const r = document.querySelector(`[data-entry=\"${i}\"]`).getBoundingClientRect(), p = document.querySelector('[data-tab=\"values\"]').getBoundingClientRect(); return r.top >= p.top - 1 && r.bottom <= p.bottom + 1; }", attacks))
    page.keyboard.press("Escape")
    check("alone: Esc shows all", state(page, "chosen") == -1)
    click_box(page, index(page, "stamp"))
    check("alone: of a box in another one the inner one is taken", state(page, "chosen") == index(page, "stamp"))
    page.keyboard.press("Escape")
    page.hover(f'[data-choose="{hp}"]')
    check("alone: the row under the mouse is marked on the card, with its name", state(page, "stage.hovered") == hp and len(state(page, "stage.labels")) == 1)
    page.click('[data-choose="3"]')
    page.wait_for_timeout(50)
    check("alone: the border is the rim, the inside fades out", pixel(page, 0.5, 0.7) < 0.5 * before and pixel(page, 0.02, 0.7) > before * 0.5)
    page.keyboard.press("Escape")
    page.mouse.click(*rim(page))
    check("alone: a click on the rim takes it", state(page, "chosen") == 3)
    page.keyboard.press("Escape")
    check("alone: what has no place cannot be chosen", page.is_disabled('[data-choose="0"]'))


def line_width(page: Page) -> None:
    """The slider below the list, from the keyboard: the colour of the attacks' box beside its line at 1×."""
    attacks, slider = index(page, "text:attacks"), page.locator('[data-role="drawing"] [name="width"]')
    colored = "([i]) => { const r = CS.info.stage.rect(i), c = document.querySelector('[data-role=\"canvas\"]'), k = c.width / c.clientWidth; return [...c.getContext('2d').getImageData(Math.round((r.x + r.w / 2) * k), Math.round((r.y - 3) * k), 1, 1).data.slice(0, 3)]; }"
    page.mouse.move(5, 400)
    thin = page.evaluate(colored, [attacks])
    slider.focus()
    page.keyboard.press("End")
    page.wait_for_timeout(50)
    thick = page.evaluate(colored, [attacks])
    check("line width: the slider makes the boxes thicker", state(page, "width") == 4 and thick != thin and page.inner_text('[data-role="drawing"] output') == "4×", f"{thin} {thick}")
    page.click('[data-role="drawing"] [data-reset]')
    page.wait_for_timeout(50)
    check("line width: ↺ brings it back", state(page, "width") == 1 and page.evaluate(colored, [attacks]) == thin and page.locator('[data-role="drawing"] [data-reset]').is_hidden())
    slider.focus()
    page.keyboard.press("ArrowRight")  # is kept for the next visit


def eyes(page: Page) -> None:
    hp = index(page, "text:hp")
    page.click('[data-eye="text:hp"]')
    page.mouse.move(5, 400)
    click_box(page, hp)
    check("eyes: a hidden box is not there for clicks either", state(page, "hidden") == ["text:hp"] and state(page, "chosen") == -1)
    check("eyes: the eyes show it: struck through, the group's and the toolbar's dashed", page.get_attribute('[data-eye="text:hp"]', "aria-pressed") == "true"
          and page.locator('[data-eyes="texts"].info-eye--some').count() == 1 and page.locator('[data-combo="places"].combo-button--filtered').count() == 1)
    page.click(f'[data-choose="{hp}"]')
    check("eyes: its row still shows it alone", state(page, "chosen") == hp)
    page.keyboard.press("Escape")
    page.click('[data-eyes="texts"]')
    check("eyes: a group with some hidden shows all of it", state(page, "hidden") == [])
    page.click('[data-eyes="texts"]')
    check("eyes: then hides all of it", len(state(page, "hidden")) == 7 and "type" not in state(page, "hidden"), str(state(page, "hidden")))
    page.click('.toolbar [data-combo="places"] [data-role="toggle"]')
    page.click('.combo-button__menu:not([hidden]) [data-value="texts"]')
    page.click('.combo-button__menu:not([hidden]) [data-value="icons"]')
    check("eyes: the toolbar's list does the same and stays open", sorted(state(page, "hidden")) == ["rule", "stage", "stamp", "type"] and page.locator(".combo-button__menu:not([hidden])").count() == 1)
    page.click('.combo-button__menu:not([hidden]) [data-value="icons"]')
    page.keyboard.press("Escape")
    page.keyboard.press("h")
    check("eyes: H hides all boxes", not state(page, "boxes") and page.get_attribute('[data-combo="places"] [data-role="main"]', "aria-pressed") == "true")
    page.click('[data-eye="type"]')
    check("eyes: a click on an eye then brings them back", state(page, "boxes") and state(page, "hidden") == [])


def labels(page: Page, shots: Path | None) -> None:
    page.mouse.move(5, 400)
    page.wait_for_timeout(50)
    check("labels: none beside the open panel", not state(page, "labels") and state(page, "stage.labels") == [])
    page.keyboard.press("p")
    until(page, "CS.info.stage.labels.length > 3")
    places, card = state(page, "stage.labels"), page.evaluate("() => CS.info.stage.rect(CS.info.entries.findIndex((e) => e.id === 'border'))")
    boxes = page.evaluate("() => CS.info.entries.filter((e) => e.box).length")
    apart = all(a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"] or a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] for i, a in enumerate(places) for b in places[i + 1:])
    check("labels: with the panel closed all of them, beside the card, none on another", len(places) == boxes and apart
          and all(p["x"] + p["w"] <= card["x"] or p["x"] >= card["x"] + card["w"] for p in places), f"{len(places)} of {boxes}")
    if shots:
        page.screenshot(path=str(shots / "info-labels.png"))
    area = page.locator('[data-role="stage"]').bounding_box()
    page.mouse.click(area["x"] + places[0]["x"] + 5, area["y"] + places[0]["y"] + 5)
    check("labels: a click on a label shows its entry alone", state(page, "chosen") == places[0]["i"] and len(state(page, "stage.labels")) == 1)
    page.keyboard.press("Escape")
    page.keyboard.press("p")
    page.keyboard.press("l")
    check("labels: On, also beside the open panel", state(page, "labels") and until(page, "CS.info.stage.labels.length > 3"))
    page.keyboard.press("l")
    page.keyboard.press("p")
    check("labels: Off, also with the panel closed", not state(page, "labels"))
    page.keyboard.press("p")


def files(page: Page, image: Path) -> None:
    name, data = saved(page, "values")
    w, h = Image.open(image).size
    check("save: the values as JSON", json.loads(data) == {"file": image.name, "size": [w, h], **RECORD} and name == f"{image.stem}-info.json", name)
    name, data = saved(page, "art")
    got, (x0, y0, x1, y1) = Image.open(io.BytesIO(data)).convert("RGB"), RECORD["layout"]["window"]
    box = (int(x0 * w + 0.5), int(y0 * h + 0.5), int(x1 * w + 0.5), int(y1 * h + 0.5))
    check("save: the art window in the resolution of the file", got.tobytes() == Image.open(image).convert("RGB").crop(box).tobytes() and name == f"{image.stem}-art.png", f"{got.size} {box}")


def phone_and_next_visit(page: Page, image: Path, shots: Path | None) -> None:
    page.click('[data-eye="border"]')
    page.set_viewport_size({"width": 390, "height": 780})
    check("phone: one line per value, without the pieces", page.locator(".info-row__piece:visible").count() == 0
          and page.locator(f'[data-entry="{index(page, "type")}"]').bounding_box()["height"] <= 40)
    choose(page, "labels", "auto")
    if shots:
        page.screenshot(path=str(shots / "info-phone.png"))
    page.click('[data-role="collapse"]')
    until(page, "CS.info.stage.labels.length > 3")
    check("phone: the labels are on the screen", page.evaluate("() => { const s = document.querySelector('[data-role=\"stage\"]'); return CS.info.stage.labels.every((l) => l.x >= 0 && l.x + l.w <= s.clientWidth && l.y >= 0 && l.y + l.h <= s.clientHeight); }"))
    if shots:
        page.screenshot(path=str(shots / "info-phone-labels.png"))
    page.set_viewport_size({"width": 1280, "height": 760})
    page.reload()
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    open_card(page, image)
    check("next visit: what was hidden stays hidden", state(page, "hidden") == ["border"])
    check("next visit: the line width too", state(page, "width") == 1.25 and page.input_value('[data-role="drawing"] [name="width"]') == "1.25")
    page.click('[data-eye="border"]')


def static(browser, image: Path, shots: Path | None) -> None:
    with StaticServer(ROOT / "dist" / "web") as url:
        page = browser.new_context(viewport={"width": 1280, "height": 760}, accept_downloads=True).new_page()
        watch(page)
        page.goto(f"{url}info.html")
        page.wait_for_selector(".backend-group--static", timeout=20_000)
        page.set_input_files('[data-role="file"]', str(image))
        page.wait_for_selector("dialog[open]", timeout=20_000)
        check("static: asks before the download, with its size", " MB" in page.inner_text("dialog[open]"), page.inner_text("dialog[open]"))
        if shots:
            page.screenshot(path=str(shots / "info-question.png"))
        page.click('dialog[open] .dialog__button[value=""]')
        page.wait_for_selector('[data-action="start"]:not([hidden])', timeout=5000)
        check("static: after Cancel a button offers it again", state(page, "record") is None)
        page.click('[data-action="start"]')
        page.click("dialog[open] .dialog__button--primary")
        check("static: examines the card in the browser", until(page, "CS.info.record && !CS.info.working", LONG), str(errors))
        check("static: the values are Python's", close(state(page, "record"), json.loads(json.dumps(inspect(load_image(image).bgr).record()))), str(state(page, "record")))
        page.reload()
        page.wait_for_function("() => window.CS && CS.info", timeout=20_000)
        check("static: no question the next time", open_card(page, image) and page.locator("dialog[open]").count() == 0)


def close(a, b, by: float = 0.003) -> bool:
    """The same record; numbers may differ a little, as OpenCV rounds in another way without SIMD."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= by
    return a == b


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", type=Path, default=ROOT / "examples" / "SWSH9_EN_69.png")
    ap.add_argument("--synthetic", action="store_true", help="use a card made here instead of an example (CI)")
    ap.add_argument("--sections", nargs="*", choices=("backend", "static"), default=["backend", "static"])
    ap.add_argument("--shots", type=Path, help="write screenshots to this directory")
    args = ap.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        if args.synthetic:
            from test_borders import drawn

            args.image = Path(tmp) / "card.png"
            cv2.imwrite(str(args.image), drawn("yellow", size=2))
        browser = pw.chromium.launch()
        if "backend" in args.sections:
            backend(browser, args.image, args.shots)
        if "static" in args.sections:
            if (ROOT / "dist" / "web" / "offline.json").exists() and (ROOT / "dist" / "web" / "info.html").exists():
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
