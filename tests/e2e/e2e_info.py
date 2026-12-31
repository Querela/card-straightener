"""End-to-end check of the card info page (src/web/info.html, plan 34) in headless Chromium.

Not part of the pytest suite. Sections (all by default, the ones that can run):

- backend: the page with `card-straightener webapp`: its values are Python's; then, with an invented record (what
  is recognised on a real card, as no such picture is in git): the list, one entry alone, the eyes, the labels,
  saving, the phone width, what is kept for the next visit.
- edit: correcting the boxes (plan 35), with the same invented record.
- measuring: the measuring tools (plan 36), with the same record: distances to the chosen box, no box is chosen or edited by a click.
- card: which card it is (plan 44), with an invented answer of the networks and stand-ins for the pictures of TCGdex: the tab, nothing is
  asked before the user allows it, the answer and what is kept and saved, side by side and the loupe.
- static: the build on a plain server, computing in the browser: the question before the download, the same values
  as Python's. Needs `uv run scripts/build_offline.py && npm run build`.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_info.py [--synthetic | --image examples/SWSH9_EN_69.png] [--sections backend edit card measuring] [--shots DIR]
"""

from __future__ import annotations

import argparse
import io
import hashlib
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import cv2
from library_menu import keep_in_library
from measuring import CLIPBOARD, at as card_at, check_measuring, check_phone, overlaps, state as page_state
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
    "icons": {k: None for k in ("trainer", "leader", "team", "badge", "edition", "delta", "stage", "rarity")}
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
    opened = until(page, f"CS.info.opened > {before} && CS.info.record && !CS.info.working", LONG)
    page.wait_for_timeout(0)  # until it is drawn
    return opened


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


@contextmanager
def served() -> Iterator[tuple[str, Path]]:
    """The page with `card-straightener webapp` on a free port: its address, and the file for test data."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as tmp:
        server = subprocess.Popen([sys.executable, "-m", "card_straightener", "webapp", tmp, "--port", str(port), "--annotations", f"{tmp}/a.jsonl", "--info-boxes", f"{tmp}/boxes.jsonl"],
                                  cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.2)
            yield f"http://127.0.0.1:{port}/info.html", Path(tmp) / "boxes.jsonl"
        finally:
            server.terminate()
            server.wait(timeout=20)


def laptop(browser, url: str, tab: str = "values") -> Page:
    page = browser.new_context(viewport={"width": 1280, "height": 760}, accept_downloads=True, device_scale_factor=1.25).new_page()  # as Windows scales laptops
    watch(page)
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    page.click(f'[data-tab-button="{tab}"]')
    return page


def recognised(record: dict) -> dict:
    """Without which card it is: that comes from the networks and depends on what is installed."""
    return {k: v for k, v in record.items() if k not in ("identity", "missing_models")}


FULL_ART = RECORD | {"layout": {"kind": "full art", "similarity": 0.8, "window": None}}


def backend(browser, image: Path, shots: Path | None) -> None:
    with served() as (url, _):
        page = laptop(browser, url)
        check("backend: before a card is open, nothing to save, to edit and no boxes", all(page.is_disabled(b) for b in ('[data-combo="save"] [data-role="main"]', '[data-combo="places"] [data-role="main"]', '[data-action="edit"]')))
        check("backend: a card is examined without a question", open_card(page, image), str(errors))
        check("backend: the values are Python's", recognised(state(page, "record")) == json.loads(json.dumps(inspect(load_image(image).bgr).record())))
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
        page.route("**/api/info", lambda r: r.fulfill(json=FULL_ART))
        open_card(page, image)
        page.locator('.combo-button[data-combo="continue"] button').click()
        text = page.locator('.combo-button__menu[data-combo="continue"]:not([hidden])').inner_text()
        check("continue in: full art, the card itself, which is there since the art window was kept", text.startswith("The card (no art window)") and "Already there, unchanged" in text, text)
        page.keyboard.press("Escape")
        choose(page, "save", "art")
        check("backend: full art has no window to save, and says so", page.locator(".toast--error", has_text="full art").count() == 1)


def edit(browser, image: Path, shots: Path | None) -> None:
    with served() as (url, kept):
        page = laptop(browser, url)
        page.route("**/api/info", lambda r: r.fulfill(json=RECORD))
        open_card(page, image)
        json_again(page, image)
        open_card(page, image)
        editing(page, image, shots)
        adding(page, image, shots)
        test_data(page, image, kept)
        presets(page, shots)
        page.unroute("**/api/info")
        page.route("**/api/info", lambda r: r.fulfill(json=FULL_ART))
        open_card(page, image)
        full_art(page, image)
        touch(browser, url, image, shots)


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
    values = json.loads(data)
    made = values.pop("maker", None)
    check("save: the version of the app is in the JSON", bool(made and made.get("version")) and "output" not in made, made)
    check("save: the values as JSON", values == {"file": image.name, "sha256": hashlib.sha256(image.read_bytes()).hexdigest(), "size": [w, h], **RECORD} and name == f"{image.stem}-info.json", name)
    name, data = saved(page, "art")
    got, (x0, y0, x1, y1) = Image.open(io.BytesIO(data)).convert("RGB"), RECORD["layout"]["window"]
    box = (int(x0 * w + 0.5), int(y0 * h + 0.5), int(x1 * w + 0.5), int(y1 * h + 0.5))
    check("save: the art window in the resolution of the file", got.tobytes() == Image.open(image).convert("RGB").crop(box).tobytes() and name == f"{image.stem}-art.png", f"{got.size} {box}")
    text, kept = keep_in_library(page)
    check("continue in: the art window, kept with the card", text.startswith("The art window") and [(k["name"], k["source"], k["width"], k["height"]) for k in kept] == [(name, image.name, *got.size)], f"{text} {kept}")


def at(page: Page, key: str, x: float, y: float) -> tuple[float, float]:
    """A place of an entry's box on the screen: 0, 0 is its upper left corner, 1, 1 the lower right one."""
    r, area = page.evaluate("(i) => CS.info.stage.rect(i)", index(page, key, "key")), page.locator('[data-role="stage"]').bounding_box()
    return area["x"] + r["x"] + r["w"] * x, area["y"] + r["y"] + r["h"] * y


def box(page: Page, key: str) -> list[float] | None:
    return page.evaluate("(k) => CS.info.entries.find((e) => e.key === k)?.box", key)


def px(page: Page) -> tuple[float, float]:
    """The size of the card on the screen."""
    r = page.evaluate("() => { const i = CS.info.entries.findIndex((e) => e.box), r = CS.info.stage.rect(i), b = CS.info.entries[i].box; return [r.w / (b[2] - b[0]), r.h / (b[3] - b[1])]; }")
    return r[0], r[1]


def drag(page: Page, start: tuple[float, float], dx: float, dy: float, *keys: str, late: bool = False) -> None:
    """With keys held; `late`: pressed after the way, while the mouse stands still."""
    page.mouse.move(*start)
    page.mouse.down()
    for k in () if late else keys:
        page.keyboard.down(k)
    page.mouse.move(start[0] + dx / 2, start[1] + dy / 2)
    page.mouse.move(start[0] + dx, start[1] + dy)
    for k in keys if late else ():
        page.keyboard.down(k)
    page.mouse.up()
    for k in keys:
        page.keyboard.up(k)


def moved(page: Page, key: str, before: list[float], *by: float) -> bool:
    """The sides have moved by so many px of the screen (within 1.5)."""
    w, h = px(page)
    return all(abs((a - b) * size - d) < 1.5 for a, b, d, size in zip(box(page, key), before, by, (w, h, w, h)))


def previewed(page: Page) -> float:
    """Width by height of the preview at the top left, 0 if it is not there."""
    return page.evaluate("() => { const r = document.querySelector('.mini-preview__canvas').getBoundingClientRect(); return r.height ? r.width / r.height : 0; }")


def previews(page: Page, key: str) -> bool:
    """The preview has the shape of an entry's box, as it is drawn now."""
    return until(page, f"""(() => {{ const i = CS.info.entries.findIndex((e) => e.key === '{key}'), r = CS.info.stage.rect(i), c = document.querySelector('.mini-preview__canvas').getBoundingClientRect();
        return c.height > 0 && Math.abs(c.width / c.height - r.w / r.h) < 0.03 * r.w / r.h; }})()""", 3000)


def editing(page: Page, image: Path, shots: Path | None) -> None:
    before = pixel(page, 0.5, 0.7)
    page.keyboard.press("Control+z")
    check("edit: nothing to undo at first", page.is_disabled('[data-action="undo"]') and page.locator('[data-role="corrections"]').is_hidden())
    page.keyboard.press("e")
    check("edit: E starts it, the button shows it", state(page, "editing") and page.get_attribute('[data-action="edit"]', "aria-pressed") == "true" and page.locator('[data-role="corrections"]').is_visible())
    window = RECORD["layout"]["window"]
    spot = at(page, "layout", 0.3, 0.3)
    drag(page, spot, 30, 20)
    check("edit: a drag on a box that is not selected moves the picture", box(page, "layout") == window and abs(at(page, "layout", 0.3, 0.3)[0] - spot[0] - 30) < 1)
    page.keyboard.press("f")
    page.mouse.click(*at(page, "layout", 0.3, 0.3))
    page.mouse.move(5, 400)
    check("edit: a click selects a box, nothing fades out", state(page, "chosen") == index(page, "layout") and abs(pixel(page, 0.5, 0.7) - before) < 3)

    check("edit: a preview of what is in the box", previews(page, "layout") and page.inner_text('[data-role="preview-name"]') == "Art window", str(previewed(page)))
    page.click(".mini-preview__toggle")
    check("edit: the preview folds", until(page, "!document.querySelector('.mini-preview__canvas').getBoundingClientRect().height") and page.is_visible(".mini-preview__header"))
    page.click(".mini-preview__toggle")

    # Dragging, with the keys.
    drag(page, at(page, "layout", 0.3, 0.3), 12, 9)
    check("edit: inside, it moves", moved(page, "layout", window, 12, 9, 12, 9), str(box(page, "layout")))
    check("edit: the step has a name", state(page, "steps")[0] == "move Art window", str(state(page, "steps")))
    page.keyboard.press("Control+z")
    check("edit: undo brings it back, without a trace", box(page, "layout") == window and state(page, "edits") == {} and page.locator(".info-row--edited").count() == 0)
    page.keyboard.press("Control+y")
    check("edit: redo", moved(page, "layout", window, 12, 9, 12, 9))
    page.keyboard.press("Control+z")
    for name, place, by, keys, want in (
        ("a side", (1, 0.3), (-20, 15), (), (0, 0, -20, 0)), ("a corner", (0, 1), (15, 10), (), (15, 0, 0, 10)),
        ("Shift at a corner", (1, 1), (6, 14), ("Shift",), (0, 0, 0, 14)), ("Shift inside", (0.3, 0.3), (14, 6), ("Shift",), (14, 0, 14, 0)),
        ("Ctrl at a side", (0.3, 0), (0, 10), ("Control",), (0, 10, 0, -10)), ("Ctrl at a corner", (0, 0), (-10, -8), ("Control",), (-10, -8, 10, 8)),
        ("Ctrl and Shift at a corner", (0, 0), (-10, -4), ("Control", "Shift"), (-10, 0, 10, 0)),
    ):
        for late in (False, True) if keys else (False,):
            drag(page, at(page, "layout", *place), *by, *keys, late=late)
            check(f"edit: {name}{', pressed late' if late else ''}", moved(page, "layout", window, *want), f"{box(page, 'layout')} {window}")
            page.keyboard.press("Control+z")
    drag(page, at(page, "layout", 0, 0.3), -400, 0, "Control")
    got = box(page, "layout")
    check("edit: mirrored, both sides stop at the edge of the card", got[0] == 0 and got[2] == 1, str(got))
    page.keyboard.press("Control+z")
    page.mouse.move(*at(page, "layout", 1, 0.3))
    page.mouse.down()
    page.mouse.move(at(page, "layout", 1, 0.3)[0] - 20, 300)
    check("edit: a magnifier while dragging", page.locator(".loupe--visible").count() == 1)
    check("edit: the preview follows the drag", previews(page, "layout"), str(previewed(page)))
    if shots:
        page.wait_for_timeout(200)
        page.screenshot(path=str(shots / "info-edit.png"))
    page.keyboard.press("Escape")
    page.mouse.up()
    check("edit: Esc during a drag does nothing else", page.locator(".loupe--visible").count() == 0 and state(page, "chosen") == index(page, "layout"))
    page.keyboard.press("Control+z")

    # Arrow keys.
    w, h = Image.open(image).size
    page.mouse.click(*at(page, "layout", 0.3, 0.3))
    steps = len(state(page, "steps"))
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Shift+ArrowDown")
    got = box(page, "layout")
    check("edit: arrow keys move by 1 px, with Shift by 0.1", abs((got[0] - window[0]) * w - 2) < 0.02 and abs((got[1] - window[1]) * h - 0.1) < 0.02, str(got))
    check("edit: together they are one step", len(state(page, "steps")) == steps + 1)
    page.keyboard.press("Control+z")
    page.mouse.click(*at(page, "layout", 1, 0.3))
    page.keyboard.press("ArrowLeft")
    check("edit: after a click on a side they move the side", state(page, "part") == {"x": 1, "y": 0} and abs((box(page, "layout")[2] - window[2]) * w + 1) < 0.02 and box(page, "layout")[0] == window[0])
    page.keyboard.press("Control+ArrowLeft")
    check("edit: with Ctrl the opposite one, too", abs((box(page, "layout")[0] - window[0]) * w - 1) < 0.02)

    # The files, the list.
    name, data = saved(page, "art")
    got = box(page, "layout")
    cut = tuple(int(v * s + 0.5) for v, s in zip(got, (w, h, w, h)))
    check("edit: the art window is saved as corrected", Image.open(io.BytesIO(data)).convert("RGB").tobytes() == Image.open(image).convert("RGB").crop(cut).tobytes())
    name, data = saved(page, "values")
    saved_values = json.loads(data)
    check("edit: the JSON has the corrected box in its place, and both in `edited`", saved_values["layout"] == RECORD["layout"] | {"window": got}
          and saved_values["edited"] == {"layout": {"from": window, "to": got}} and saved_values["sha256"] == hashlib.sha256(image.read_bytes()).hexdigest() and saved_values["icons"] == RECORD["icons"])
    layout = page.locator(f'[data-entry="{index(page, "layout")}"]')
    check("edit: the row is marked", layout.locator(".info-row__edited").count() == 1 and page.locator(".info-row--edited").count() == 1 and "1 box corrected" in page.inner_text('[data-role="count"]'))

    # Two stamps, the border, removing, resetting.
    page.click(f'[data-choose="{index(page, "border")}"]')
    drag(page, at(page, "border", 0, 0.6), 10, 0)
    got = box(page, "border")
    check("edit: the border has one width all around", moved(page, "border", [0.04, 0.04 * w / h, 0.96, 1 - 0.04 * w / h], 10, 10, -10, -10), str(got))
    stamp = RECORD["stamps"][0]["box"]
    page.mouse.click(*at(page, "stamp", 0.5, 0.5))
    page.keyboard.press("Delete")
    row = page.locator(f'[data-entry="{index(page, "stamp")}"]')
    check("edit: Delete removes a box, its row stays", box(page, "stamp") is None and "removed" in row.inner_text() and state(page, "chosen") == -1 and row.locator("[data-choose]").is_disabled())
    check("edit: the JSON has no such stamp", (v := json.loads(saved(page, "values")[1]))["stamps"] == [] and v["edited"]["stamp"] == {"from": stamp, "to": None})
    if shots:
        page.screenshot(path=str(shots / "info-edit-removed.png"))
    page.click('[data-reset-box="stamp"]')
    check("edit: ↺ brings it back", box(page, "stamp") == stamp and sorted(state(page, "edits")) == ["border", "layout"])
    page.click('[data-role="reset-all"]')
    check("edit: Reset all", state(page, "edits") == {} and box(page, "layout") == window)
    page.click('[data-action="undo"]')
    check("edit: and one undo", sorted(state(page, "edits")) == ["border", "layout"])
    page.click(f'[data-choose="{index(page, "border")}"]')
    page.click('[data-role="reset"]')
    check("edit: Reset for the selected one", sorted(state(page, "edits")) == ["layout"])

    # Hidden boxes, and out again.
    page.keyboard.press("Escape")
    check("edit: Esc first drops the selection", state(page, "editing") and state(page, "chosen") == -1)
    page.keyboard.press("Escape")
    check("edit: then ends it; the corrections stay in sight", not state(page, "editing") and page.locator('[data-role="corrections"]').is_visible() and page.locator(".info-row--edited").count() == 1)
    click_box(page, index(page, "text:attacks"))
    page.mouse.move(5, 400)
    check("edit: a click shows one entry alone again", pixel(page, 0.05, 0.7) < 0.5 * 255 and state(page, "chosen") == index(page, "text:attacks"))
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Delete")
    check("edit: keys change nothing while looking", list(state(page, "edits")) == ["layout"])
    page.keyboard.press("Escape")


def add(page: Page, key: str) -> None:
    page.click('[data-role="add"]')
    page.click(f'.combo-button__menu:not([hidden]) [data-value="{key}"]')


def menu_fits(page: Page) -> bool:
    """The open list is inside the window, and its last entry can be scrolled to."""
    menu = page.locator(".combo-button__menu:not([hidden])")
    r, size = menu.bounding_box(), page.viewport_size
    menu.evaluate("(m) => m.scrollTo(0, m.scrollHeight)")
    last = menu.locator("[data-value], .combo-button__note").last.bounding_box()
    return r["y"] >= 0 and r["y"] + r["height"] <= size["height"] and last["y"] >= r["y"] and last["y"] + last["height"] <= r["y"] + r["height"] + 1


def adding(page: Page, image: Path, shots: Path | None) -> None:
    page.click('[data-action="edit"]')
    page.click('[data-eye="stamp"]')
    page.click('[data-role="add"]')
    offered = page.evaluate("() => [...document.querySelectorAll('.combo-button__menu:not([hidden]) [data-value]')].map((e) => e.dataset.value)")
    check("add: offers what has no box, and another stamp", {"badge", "stamp:2", "text:lore"} <= set(offered) and not {"layout", "border", "type", "stage", "text:hp"} & set(offered), str(offered))
    if shots:
        page.screenshot(path=str(shots / "info-add.png"))
    notes = page.locator(".combo-button__menu:not([hidden]) .combo-button__note").all_inner_texts()
    check("add: says what is not offered, as it has a box", any("Name, HP, Attacks" in n for n in notes) and any("Art window, Border" in n for n in notes), str(notes))
    check("add: the last entry of the long list can be reached", menu_fits(page))
    page.keyboard.press("Escape")
    add(page, "stamp:2")
    until(page, "document.querySelector('.info-row--on')")
    check("add: the new box is selected, seen, and unknown", state(page, "chosen") == index(page, "stamp:2", "key") and state(page, "hidden") == [] and state(page, "steps")[0] == "add Stamp"
          and "unknown" in page.locator(".info-row--on").inner_text())
    new, first = box(page, "stamp:2"), box(page, "stamp")
    drag(page, at(page, "stamp:2", 0.5, 0.5), 0, 25)
    check("add: the stamps are moved one by one", moved(page, "stamp:2", new, 0, 25, 0, 25) and box(page, "stamp") == first)
    page.click(f'[data-choose="{index(page, "stamp", "key")}"]')
    page.click('[data-role="remove"]')
    values = json.loads(saved(page, "values")[1])
    check("add: without the first, the second stays the second", values["stamps"] == [{"name": None, "similarity": None, "box": box(page, "stamp:2")}] and values["edited"]["stamp:2"]["from"] is None, str(values["stamps"]))
    add(page, "badge")
    page.keyboard.press("Backspace")
    check("add: an added box that is removed is gone", index(page, "badge") == -1 and "badge" not in state(page, "edits"))
    corrections = state(page, "edits")
    page.reload()
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    open_card(page, image)
    check("next visit: the corrections are back, and it says so", state(page, "edits") == corrections and page.locator(".toast", has_text="3 corrections").count() == 1, f"{state(page, 'edits')} {corrections}")
    page.keyboard.press("Control+z")
    check("next visit: one undo takes them away", state(page, "edits") == {} and not state(page, "editing"))


def json_again(page: Page, image: Path) -> None:
    """The JSON that was saved comes back: on the open card, together with the card, and for another card."""
    window = box(page, "layout")
    corrected = [round(v + 0.01, 5) for v in window]
    saved_values = {"sha256": hashlib.sha256(image.read_bytes()).hexdigest(), "edited": {"layout": {"from": window, "to": corrected}}}
    sent = {"name": "saved-info.json", "mimeType": "application/json", "buffer": json.dumps(saved_values).encode()}
    page.set_input_files('[data-role="file"]', [sent])
    check("JSON: its corrections are taken over", until(page, "Object.keys(CS.info.edits).length === 1") and box(page, "layout") == corrected and page.locator("dialog[open]").count() == 0, str(box(page, "layout")))
    page.click('[data-role="reset-all"]')
    before = state(page, "opened")
    page.set_input_files('[data-role="file"]', [{"name": image.name, "mimeType": "image/png", "buffer": image.read_bytes()}, sent])
    check("JSON: together with the card", until(page, f"CS.info.opened > {before} && !CS.info.working && Object.keys(CS.info.edits).length === 1", LONG) and box(page, "layout") == corrected)
    page.click('[data-role="reset-all"]')
    page.set_input_files('[data-role="file"]', [sent | {"buffer": json.dumps(saved_values | {"sha256": "0" * 64}).encode()}])
    page.wait_for_selector("dialog[open]")
    check("JSON: of another card, it asks first", "different picture" in page.inner_text("dialog[open]"))
    page.keyboard.press("Escape")
    check("JSON: and Cancel takes nothing over", until(page, "!document.querySelector('dialog[open]')") and state(page, "edits") == {})


def presets(page: Page, shots: Path | None) -> None:
    """Named presets: only the view; the corrections of the card stay. The window itself is checked with the gallery."""
    window = page.locator("dialog[open] .presets")
    page.keyboard.press("Escape")
    if not state(page, "editing"):
        page.click('[data-action="edit"]')
    page.click(f'[data-choose="{index(page, "text:hp")}"]')
    page.keyboard.press("Delete")  # a correction
    page.click('[data-action="edit"]')
    before = state(page, "edits"), state(page, "online")
    page.click('[data-eye="border"]')
    page.locator('[data-role="drawing"] [name="width"]').focus()
    page.keyboard.press("End")
    page.click('[data-action="presets"]')
    window.locator('[data-panel-action="save"]').click()
    check("presets: nothing to choose, as there is only the view", page.locator('dialog[open] [type="checkbox"]').count() == 0)
    page.fill('dialog[open] [name="name"]', "Bold")
    page.click('dialog[open] [value="ok"]')
    window.locator(".presets__name", has_text="Bold").wait_for()
    text = window.inner_text()
    check("presets: line width and hidden boxes", all(t in text for t in ("in use", "4×", "Border")) and window.locator('[data-panel-action="how"]').count() == 0, text)
    if shots:
        page.screenshot(path=str(shots / "info-presets.png"))
    window.locator('[data-panel-action="reset"]').click()
    check("presets: Reset all", until(page, "CS.info.width === 1 && !CS.info.hidden.length"), str(state(page, "hidden")))
    page.click('[data-action="presets"]')
    window.locator('[data-panel-action="apply"]').click()
    check("presets: Apply, and the slider follows", until(page, "CS.info.width === 4 && CS.info.hidden.includes('border')") and page.input_value('[data-role="drawing"] [name="width"]') == "4")
    page.locator(".toast", has_text="Applied Bold").locator(".toast__button").click()
    check("presets: Undo in the message", until(page, "CS.info.width === 1 && !CS.info.hidden.length"))
    check("presets: corrections and the permission for other sites stay", (state(page, "edits"), state(page, "online")) == before and bool(before[0]), str(before[0]))
    page.evaluate("() => localStorage.removeItem('cs.presets')")


def test_data(page: Page, image: Path, kept: Path) -> None:
    def keep() -> dict:
        page.click('[data-role="keep"]')
        until(page, "!document.querySelector('[data-role=\"keep\"]').disabled && document.querySelector('.toast--ok')")
        page.evaluate("() => document.querySelectorAll('.toast').forEach((t) => t.remove())")
        rows = [json.loads(line) for line in kept.read_text().splitlines()]
        check("test data: one record for the card", len(rows) == 1 and rows[0]["file"] == image.name and rows[0]["size"] == list(Image.open(image).size))
        return rows[0]["boxes"]

    page.evaluate("() => document.querySelectorAll('.toast').forEach((t) => t.remove())")
    page.click('[data-action="edit"]')
    boxes = keep()
    check("test data: also without a correction, all boxes", len(boxes) == 13 and boxes["layout"] == RECORD["layout"]["window"] and "stage" in boxes, str(boxes))
    page.click(f'[data-choose="{index(page, "text:hp")}"]')
    page.keyboard.press("Delete")
    page.mouse.click(*at(page, "stamp", 0.5, 0.5))
    page.keyboard.press("ArrowRight")
    now = keep()
    check("test data: corrected and without what was removed, in place of the first record", now["stamp"] == box(page, "stamp") != boxes["stamp"] and now.keys() == boxes.keys() - {"text:hp"}
          and len(kept.with_name("boxes.history.jsonl").read_text().splitlines()) == 1)
    corrections, row = state(page, "edits"), json.loads(kept.read_text())
    row["recognised"]["text:hp"] = [0.7, 0.04, 0.85, 0.09]  # the page's record is made up, so the backend has not found it
    kept.write_text(json.dumps(row) + "\n")
    page.click('[data-role="reset-all"]')
    until(page, "!Object.keys(CS.info.edits).length")
    open_card(page, image)
    check("test data: comes back with the card if the browser has no corrections", state(page, "edits") == corrections and page.locator(".toast", has_text="kept as test data").count() == 1,
          f"{state(page, 'edits')} {corrections}")
    page.keyboard.press("Control+z")
    check("test data: one undo shows what is recognised", until(page, "!Object.keys(CS.info.edits).length"))
    kept.unlink()  # the next checks open the same picture
    page.click('[data-action="edit"]')


def full_art(page: Page, image: Path) -> None:
    page.click('[data-action="edit"]')
    add(page, "layout")
    got, (w, h) = box(page, "layout"), Image.open(image).size
    name, data = saved(page, "art")
    check("full art: an added window can be saved", Image.open(io.BytesIO(data)).size == (int(got[2] * w + 0.5) - int(got[0] * w + 0.5), int(got[3] * h + 0.5) - int(got[1] * h + 0.5)), str(got))
    page.click('[data-role="reset-all"]')


def touch(browser, url: str, image: Path, shots: Path | None) -> None:
    page = browser.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True, device_scale_factor=2).new_page()
    watch(page)
    page.route("**/api/info", lambda r: r.fulfill(json=RECORD))
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    open_card(page, image)
    page.click('[data-action="edit"]')  # opens the tab with the values, too
    page.click('[data-role="add"]')
    if shots:
        page.screenshot(path=str(shots / "info-add-phone.png"))
    check("touch: the last entry of Add can be reached", menu_fits(page))
    page.keyboard.press("Escape")
    page.click(f'[data-choose="{index(page, "layout")}"]')
    before, (x, y) = box(page, "layout"), at(page, "layout", 0.5, 1)
    cdp = page.context.new_cdp_session(page)
    for kind, points in (("touchStart", [(x, y + 12)]), ("touchMove", [(x, y + 20)]), ("touchMove", [(x, y + 32)]), ("touchEnd", [])):
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": a, "y": b} for a, b in points]})
    until(page, "Object.keys(CS.info.edits).length === 1")
    check("touch: a finger near a side drags it", moved(page, "layout", before, 0, 0, 0, 20), f"{before} {box(page, 'layout')}")
    check("touch: the panel is not wider than the screen", page.evaluate("() => document.querySelector('[data-tab=\"values\"]').scrollWidth <= innerWidth"))
    if shots:
        page.screenshot(path=str(shots / "info-edit-phone.png"))
    page.context.close()


def measuring(browser, image: Path, shots: Path | None) -> None:
    app, readout = "CS.info", '.measure-panel [data-role="readout"]'
    with Image.open(image) as im:
        w, h = im.size
    with served() as (url, _):
        page = laptop(browser, url)
        page.context.grant_permissions(CLIPBOARD)
        page.route("**/api/info", lambda r: r.fulfill(json=RECORD))
        open_card(page, image)
        check("measuring: the toolbar fits at 1280 px", page.evaluate("() => { const t = document.querySelector('.toolbar'); return t.scrollWidth <= t.clientWidth; }"))
        check_measuring(page, check, app, (w, h), "() => JSON.stringify([CS.info.chosen, CS.info.hidden, CS.info.editing, CS.info.edits])")

        # distances to the chosen box, and no editing meanwhile
        page.keyboard.press("e")
        page.click(f'[data-choose="{index(page, "layout")}"]')
        page.keyboard.press("m")
        page.mouse.move(*card_at(page, app, 0.15 * w, 0.3 * h))
        text = page.inner_text(readout).replace("\xa0", " ")
        d = float(text.split(" left −")[1].split(" px")[0]) if "Art window left −" in text else 0
        check("measuring: distances are to the chosen box", abs(d - 0.05 * w) < 1.5, text)
        x, y = card_at(page, app, 0.2 * w, 0.3 * h)
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 30, y, steps=3)
        page.mouse.up()
        page.mouse.move(*card_at(page, app, 0.3 * w, 0.3 * h))
        page.mouse.click(*card_at(page, app, 0.3 * w, 0.3 * h))
        page.keyboard.press("ArrowLeft")
        page.keyboard.press("Delete")
        page.keyboard.press("Escape")  # there are no points left: ends measuring, the box stays selected
        check("measuring: clicks, drags and keys leave the selected box alone", state(page, "edits") == {} and state(page, "chosen") == index(page, "layout") and not page_state(page, app)["on"])
        page.keyboard.press("m")
        page.keyboard.press("e")
        page.keyboard.press("e")
        check("measuring: Edit ends it", state(page, "editing") and not page_state(page, app)["on"])
        page.keyboard.press("f")
        if shots:
            page.screenshot(path=str(shots / "info-measuring.png"))
        check("measuring: the preview of the box is clear of the panel", not overlaps(page, ".measure-panel", ".mini-preview"))
        page.context.close()

        page = browser.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True, device_scale_factor=2).new_page()
        watch(page)
        page.route("**/api/info", lambda r: r.fulfill(json=RECORD))
        page.goto(url)
        page.wait_for_selector(".backend-group--connected", timeout=20_000)
        open_card(page, image)
        check_phone(page, check, app, (w, h))
        if shots:
            page.screenshot(path=str(shots / "info-measuring-phone.png"))
        page.context.close()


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


def known(name: str, number: str, **more) -> dict:
    return {"id": f"{name}-{number}", "serie": "x", "set": name, "number": number, "total": 132, "date": "2025-09-26", "asian": False, "names": {"en": "A Card", "de": "Eine Karte"}, "english": "A Card",
            "set_names": {"en": f"Set {name}"}, "serie_names": {"en": "Series"}, "category": "Trainer", "kind": "Item", "stage": None, "suffix": None, "types": [], "rarity": "Common", "pictures": ["en"]} | more


def match(card: dict, likeness: float) -> dict:
    return {"card": card, "score": likeness, "likeness": likeness}


WHICH = {"matches": [match(known("one", "113"), 0.9), match(known("two", "80"), 0.9), match(known("three", "7", pictures=[], serie="sv", set="sv03"), 0.9)], "printings": 3, "drawn": [], "similar": [match(known("other", "5"), 0.4)],
         "language": "de", "language_share": 0.99, "number": "113/132", "sure": {"art": True, "printing": True, "language": True}, "suggestion": "official", "reasons": []}
CUSTOM = WHICH | {"matches": [match(known("other", "5"), 0.4)], "printings": 1, "similar": [], "sure": {"art": False, "printing": False, "language": True}, "suggestion": "custom", "reasons": ["no known card looks like it"]}


def which_card(browser, image: Path, shots: Path | None) -> None:
    asked: list[str] = []
    ok, picture = cv2.imencode(".png", cv2.resize(cv2.imread(str(image)), (245, 337)))

    def stand_in(route) -> None:
        asked.append(route.request.url)
        if "assets." in route.request.url or "malie" in route.request.url:
            route.fulfill(body=picture.tobytes(), content_type="image/png")
        else:
            route.fulfill(json={"illustrator": "Somebody"}, headers={"access-control-allow-origin": "*"})

    answers = [RECORD | {"identity": None, "missing_models": ["identity", "print"]}]
    with served() as (url, _):
        page = laptop(browser, url, "card")
        page.route("**://*.tcgdex.net/**", stand_in)
        page.route("**://*.malie.io/**", stand_in)
        page.route("**/api/info", lambda r: r.fulfill(json=answers[-1]))
        open_card(page, image)
        tab, compare = page.locator('[data-role="card-tab"]'), page.locator('[data-action="compare"]')
        check("card: without the models it says what is missing and where", "models identity print" in tab.inner_text() and compare.is_disabled(), tab.inner_text())

        answers.append(RECORD | {"identity": WHICH, "missing_models": []})
        open_card(page, image)
        text = tab.inner_text()
        check("card: name in the language of the card, set, number", all(t in text for t in ("Eine Karte", "Set one · 113/132", "German", "Confirm: Eine Karte, one-113")), text)
        check("card: nothing is asked and there is no place for a picture before TCGdex is allowed", not asked and page.locator(".card-tab__picture").count() == 0 and "no picture" not in text)
        page.check('[data-role="online"]')
        check("card: then small pictures, and a note only where TCGdex has none", until(page, "document.querySelectorAll('img.card-tab__picture').length === 2 && document.querySelectorAll('.card-tab__picture--none').length === 1")
              and all(u.endswith("/low.webp") for u in asked), str(asked))
        check("card: malie.io is not asked before it is allowed", not any("malie" in u for u in asked), str(asked))
        page.check('[data-role="malie"]')
        check("card: then it has the picture that TCGdex lacks", until(page, "document.querySelectorAll('img.card-tab__picture').length === 3") and [u for u in asked if "malie" in u] == ["https://cdn.malie.io/file/malie-io/tcgl/cards/jpg/en/sv3/sv3_en_007_std.jpg"], str(asked))
        page.uncheck('[data-role="malie"]')
        check("card: and without it none again", until(page, "document.querySelectorAll('.card-tab__picture--none').length === 1"))
        page.click('[data-card-action="fold:data"]')
        check("card: more data when its part is unfolded", until(page, "document.querySelector('.card-tab__data')?.textContent.includes('Somebody')") and any("/de/cards/one-113" in u for u in asked), str(asked))

        page.locator('[data-known="two-80"]').hover()
        check("card: pointing at one shows it larger", until(page, "!document.querySelector('.compare-peek').hidden && document.querySelector('.compare').hidden"))
        page.keyboard.press("b")
        check("card: side by side, with the large picture after a moment", until(page, "!document.querySelector('.compare').hidden && document.querySelector('[data-who=\"known\"] img').src.endsWith('/high.webp')"))
        page.keyboard.press("u")
        r = page.locator('[data-who="mine"] .compare__card').bounding_box()
        page.mouse.move(r["x"] + r["width"] * 0.3, r["y"] + r["height"] * 0.6)
        lenses = "[...document.querySelectorAll('.compare__lens')]"
        check("card: the loupe shows the same place on both", until(page, f"{lenses}.every((l) => !l.hidden && l.style.left === {lenses}[0].style.left && parseFloat(l.style.left) > 29 && parseFloat(l.style.left) < 31)"))
        before = page.evaluate(f"() => {lenses}[0].style.backgroundSize")
        page.mouse.wheel(0, -100)
        check("card: the wheel magnifies more", until(page, f"{lenses}[0].style.backgroundSize !== '{before}'"))
        if shots:
            page.screenshot(path=str(shots / "info-card.png"))
        page.keyboard.press("b")

        check("card: the suggestion does not count yet", state(page, "answer") is None and json.loads(saved(page, "values")[1])["card"]["answer"] is None)
        first = page.locator('.card-tab__head [data-card-action="choose:one-113"]')
        check("card: the recognised one has no Choose while it is the suggestion", first.count() == 0)
        page.click('[data-card-action="choose:two-80"]')
        first.click()
        check("card: from another answer back to the recognised card", until(page, "CS.info.answer?.card?.id === 'one-113'") and until(page, "!document.querySelector('.card-tab__head [data-card-action]')"))
        page.click('[data-card-action="choose:two-80"]')
        name, data = saved(page, "values")
        values = json.loads(data)
        check("card: another card is the answer, also in the JSON, and nothing is said about the boxes", values["card"]["answer"]["card"]["id"] == "two-80" and values["card"]["recognised"]["candidates"][0]["id"] == "one-113" and "edited" not in values, str(values["card"]))
        page.reload()
        page.wait_for_selector(".backend-group--connected", timeout=20_000)
        open_card(page, image)
        check("card: the next visit has the answer, and still allows TCGdex", state(page, "answer")["card"]["id"] == "two-80" and state(page, "online") and page.locator('[data-tab-button="card"][aria-selected="true"]').count() == 1)
        page.click('[data-card-action="change"]')
        check("card: Change takes it back, and the recognised card can be chosen", state(page, "answer") is None and until(page, "!!document.querySelector('.card-tab__head [data-card-action=\"choose:one-113\"]')"))
        page.set_input_files('[data-role="file"]', {"name": name, "mimeType": "application/json", "buffer": data})
        check("card: the JSON brings it back", until(page, "CS.info.answer?.card?.id === 'two-80'"))
        page.click('[data-card-action="change"]')

        page.uncheck('[data-role="online"]')
        count = len(asked)
        answers.append(RECORD | {"identity": CUSTOM, "missing_models": []})
        open_card(page, image)
        text = tab.inner_text()
        check("card: possibly custom is preselected, with its reason", "possibly custom" in text and "No known card looks like it" in text and page.locator('[data-card-action="kind:custom"][aria-pressed="true"]').count() == 1, text)
        page.click('[data-card-action="confirm"]')
        check("card: confirmed as custom, and nothing is asked any more", state(page, "answer")["kind"] == "custom" and len(asked) == count and page.locator(".card-tab__picture").count() == 0)
        page.context.close()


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
        check("static: the values are Python's", close(recognised(state(page, "record")), json.loads(json.dumps(inspect(load_image(image).bgr).record()))), str(state(page, "record")))
        page.reload()
        page.wait_for_function("() => window.CS && CS.info", timeout=20_000)
        check("static: no question the next time", open_card(page, image) and page.locator("dialog[open]").count() == 0)
        if any(m["name"] == "identity" for m in json.loads((ROOT / "dist" / "web" / "offline.json").read_text())["models"]):  # left out by --no-models
            page.click('[data-card-action="models"]')
            page.locator('.combo-button__menu:not([hidden]) [data-value="models"]').click()
            page.click('dialog[open] [data-panel-action="download-all"]')
            page.wait_for_function("() => document.querySelectorAll('dialog[open] [data-panel-action=\"remove\"]').length === 2", timeout=LONG)
            before = state(page, "opened")
            page.keyboard.press("Escape")
            check("static: with the models it recognises the card, without a new question", until(page, f"CS.info.opened > {before} && CS.info.record?.identity?.matches.length && !CS.info.working", LONG), str(errors))
            check("static: and says as Python does", state(page, "record.missing_models") == [])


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
    ap.add_argument("--sections", nargs="*", choices=("backend", "edit", "card", "measuring", "static"), default=["backend", "edit", "card", "measuring", "static"])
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
        if "edit" in args.sections:
            edit(browser, args.image, args.shots)
        if "card" in args.sections:
            which_card(browser, args.image, args.shots)
        if "measuring" in args.sections:
            measuring(browser, args.image, args.shots)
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
