"""End-to-end check of the detection in the browser (plan 17) in headless Chromium.

Not part of the pytest suite. Needs the offline bundle and the build:

  uv run scripts/build_offline.py && npm run build
  uv run --group e2e tests/e2e/e2e_detect.py

Static build (dist/web on a plain server, as on GitHub Pages or installed):
- Hint asks first (size, optional models), then loads Pyodide and detects; the quad matches CPython's
  (same pixels: a lossless PNG of a synthetic scene), the layers render;
- Optional models: depth downloaded on its own, the next detection uses it (and matches CPython with
  depth, when .models/ has it); an incomplete model (a file deleted from the cache) is shown as such,
  the detection runs without it, *Download again* restores it; a corrupt model file gives a toast and a
  detection without it;
- offline (service worker) the detection still works without asking again;
- several cards (plan 20): the card list comes from the browser too, and Card 2 gives CPython's card 2
  without detecting again.
Backend (card-straightener webapp): the ▾ switches the source both ways; with the backend stopped,
Hint offers *Detect in this browser*, which detects.
"""

from __future__ import annotations

import importlib.metadata
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from playwright.sync_api import Error as PlaywrightError, sync_playwright
from page_clock import follow_page
from static_server import ROOT, StaticServer

sys.path.insert(0, str(ROOT / "tests" / "python"))

from card_straightener import models  # noqa: E402
from card_straightener.hints import detect_json  # noqa: E402
from card_straightener.imageio import from_pixels  # noqa: E402
from card_straightener.pipeline import Options, process_cards, process_image  # noqa: E402
from card_straightener.synth import make_scene  # noqa: E402

DIST = ROOT / "dist" / "web"
LONG = 180_000  # ms: Pyodide start plus a detection on a slow machine
results: dict[str, bool] = {}
errors: list[str] = []
foreign: set[str] = set()  # addresses of other computers that a page asked for: the site ships all it needs


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""), flush=True)


def scene(path: Path) -> np.ndarray:
    """A synthetic photo as a lossless PNG; returns its RGBA pixels (what the browser decodes)."""
    from test_card_straightener import fake_card

    s = make_scene(fake_card(), np.random.default_rng(7), (900, 1200), difficulty=0.4)
    cv2.imwrite(str(path), s.image)
    return cv2.cvtColor(s.image, cv2.COLOR_BGR2RGBA)


def reference(rgba: np.ndarray, with_models: set[str]) -> dict:
    """The bridge's hint from CPython with exactly these models."""
    import onnxruntime as ort

    sessions: dict = {}

    def run(name: str, index: int, x: np.ndarray) -> np.ndarray:
        if (name, index) not in sessions:
            sessions[(name, index)] = ort.InferenceSession(str(models.model_path(name, index)), providers=["CPUExecutionProvider"])
        s = sessions[(name, index)]
        return s.run(None, {s.get_inputs()[0].name: x})[0]

    models.set_runner(run, lambda name: name in with_models and models.is_installed(name))
    r = process_image(from_pixels(rgba, name="scene"), Options(depth="depth" in with_models, finder="finder" in with_models))
    return detect_json(r, None)


def used(h: dict | None) -> list[str]:
    """The models a hint used ({"depth": True, ...})."""
    return sorted(k for k, v in ((h or {}).get("models") or {}).items() if v)


def corner_diff(a, b) -> float:
    return float(np.abs(np.asarray(a) - np.asarray(b)).max())


def watch(page) -> None:
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not m.text.startswith("Failed to load resource:") else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    # the context also sees the requests of the workers
    page.context.on("request", lambda r: foreign.add(r.url) if r.url.startswith("http") and "//127.0.0.1" not in r.url and "//localhost" not in r.url else None)
    follow_page(page)


def hint(page) -> dict | None:
    return page.evaluate("() => CS.app.store.getState().hint")


def wait_hint(page, source: str, timeout: int = LONG) -> dict | None:
    page.wait_for_function(f"() => {{ const h = CS.app.store.getState().hint; return h && h.source === '{source}' && (h.quad || h.error); }}",
                           timeout=timeout)
    return hint(page)


def dialog_title(page) -> str:
    page.wait_for_selector("dialog[open] .dialog__title", timeout=20_000)
    return page.text_content("dialog[open] .dialog__title") or ""


def press_hint(page) -> None:
    """Hint from scratch: the current hint dropped, so the button detects again."""
    page.evaluate("() => CS.app.store.dispatch({ type: 'setHint', hint: null })")
    page.click('[data-action="hint-toggle"]')


def model_state(page, name: str) -> str:
    row = page.locator(f'dialog[open] .detect-dialog__model:has([data-model="{name}"])')
    return (row.locator(".detect-dialog__state").text_content() or "").strip()


def open_models(page) -> None:
    page.click('[data-role="detect-menu"]')
    page.click('[data-value="models"]')
    page.wait_for_selector("dialog[open] .detect-dialog__models", timeout=20_000)


def close_dialog(page) -> None:
    page.click("dialog[open] .dialog__close")
    page.wait_for_selector("dialog[open]", state="detached", timeout=10_000)


def footer(page, where: str, version: str, commit: str | None) -> None:
    """The status bar's right end: version · commit, GitHub link; the version opens About."""
    page.wait_for_selector(".about-meta__version", timeout=10_000)
    meta = page.text_content(".about-meta") or ""
    check(f"{where}: the footer shows the version and the commit", f"v{version}" in meta and (commit is None or commit[:7] in meta), meta)
    repo = page.get_attribute(".about-meta__repo", "href")
    check(f"{where}: the GitHub link", repo == "https://github.com/Querela/card-straightener", str(repo))
    if commit:
        href = page.get_attribute(".about-meta__commit", "href") or ""
        check(f"{where}: the commit links to its page", href.endswith(f"/commit/{commit}"), href)
    page.click(".about-meta__version")
    page.wait_for_selector("dialog.about-dialog[open]", timeout=10_000)
    tp = json.loads((ROOT / "src" / "web" / "public" / "third-party.json").read_text())
    rows = page.locator("dialog.about-dialog[open] .about-dialog__table--parts tbody tr").count()
    text = page.text_content("dialog.about-dialog[open]") or ""
    names = [x["name"] for x in tp["components"] + tp["models"] + tp["sources"]]
    check(f"{where}: About lists every third-party part and data source", rows == len(names) and all(n in text for n in names), f"{rows} rows")
    notice = page.text_content("dialog.about-dialog[open] .about-dialog__notice") or ""
    check(f"{where}: About says that the project is unofficial and names the rights holders", "unofficial" in notice and all(n in notice for n in ("The Pokémon Company", "Nintendo", "Creatures", "GAME FREAK")), notice[:60])
    lic = page.locator('dialog.about-dialog[open] a[href="licenses/MPL-2.0.txt"]').first.get_attribute("href")
    status = page.evaluate("(u) => fetch(u).then((r) => r.status)", lic)
    check(f"{where}: the license texts are served", status == 200, str(status))
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.about-dialog", state="detached", timeout=10_000)


def load_without_image(browser, url: str) -> None:
    """The chip's ▾ loads the detection before any picture is open; the i button opens About."""
    ctx = browser.new_context(viewport={"width": 1300, "height": 850})
    page = ctx.new_page()
    watch(page)
    page.goto(url + "picker.html")
    page.wait_for_function("() => !!(window.CS && CS.app && CS.app.det) && CS.app.det.browserAvailable", timeout=20_000)
    page.click('[data-action="about"]')
    page.wait_for_selector("dialog.about-dialog[open]", timeout=10_000)
    check("the i button opens the About dialog", True)
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.about-dialog", state="detached", timeout=10_000)
    check("chip ▾: no About entry any more", page.locator('[data-role="detect-menu"]').count() == 1)
    page.click('[data-role="detect-menu"]')
    check("chip ▾: Load the detection is offered without an image", page.locator('[data-value="load"]').count() == 1
          and page.locator('.backend-group [data-value="about"]').count() == 0)
    page.click('[data-value="load"]')
    title = dialog_title(page)
    check("chip ▾: Load asks first", "this browser" in title, title)
    page.click("dialog[open] .dialog__button--primary")
    page.wait_for_function("() => CS.app.det.browserReady", timeout=LONG)
    check("chip ▾: the detection loads without an image", page.evaluate("() => CS.app.store.getState().image") is None)
    ctx.close()


def static_build(browser, image: Path, rgba: np.ndarray, site: Path, cards_image: Path, cards_rgba: np.ndarray) -> None:
    ref = reference(rgba, set())
    with StaticServer(site) as url:
        load_without_image(browser, url)
        ctx = browser.new_context(viewport={"width": 1300, "height": 850})
        page = ctx.new_page()
        watch(page)
        page.goto(url + "picker.html")
        page.wait_for_function("() => !!(window.CS && CS.app && CS.app.det)", timeout=20_000)
        page.wait_for_selector(".backend-group--static", timeout=20_000)
        page.wait_for_function("() => CS.app.det.browserAvailable", timeout=20_000)
        check("static: the detection buttons stay visible", page.locator('[data-action="hint-toggle"]').is_visible())
        built = json.loads((site / "about.json").read_text())
        footer(page, "static", built["version"], built["commit"])
        page.goto(url + "bleed.html")
        footer(page, "bleed page", built["version"], built["commit"])
        page.goto(url + "picker.html")
        page.wait_for_function("() => !!(window.CS && CS.app && CS.app.det) && CS.app.det.browserAvailable", timeout=20_000)
        page.set_input_files('[data-role="file"]', str(image))
        page.wait_for_function("() => !!CS.app.store.getState().image", timeout=20_000)
        check("static: Detect is shown and highlighted for a new picture", page.locator('[data-action="detect"].toolbar__button--attention').is_visible())
        check("static: opening a picture does not load anything yet", page.evaluate("() => CS.app.det.local.state") == "idle"
              and hint(page) is None, page.evaluate("() => CS.app.det.local.state"))

        page.click('[data-action="hint-toggle"]')
        title = dialog_title(page)
        text = page.text_content("dialog[open] .dialog__content") or ""
        check("static: Hint asks first, with the size and the optional models", "this browser" in title and " MB" in text
              and page.locator('dialog[open] input[name^="model:"]').count() == 4, title)
        check("static: no model is chosen by default", page.locator('dialog[open] input[name^="model:"]:checked').count() == 0)
        page.evaluate("""() => { window.__busy = { ring: false, spin: false };
            const b = document.querySelector('[data-role="detect-busy"]');
            new MutationObserver(() => { if (b.hidden) return;
                if (b.classList.contains('detect-busy--progress')) window.__busy.ring = true; else window.__busy.spin = true; }).observe(b, { attributes: true });
            const l = document.querySelector('[data-role="busy"]'); window.__said = [];
            new MutationObserver(() => { if (!l.hidden && window.__said.at(-1) !== l.textContent) window.__said.push(l.textContent); })
                .observe(l, { attributes: true, childList: true, characterData: true, subtree: true }); }""")
        t0 = time.time()
        page.click('dialog[open] .dialog__button--primary')
        h = wait_hint(page, "browser")
        check("static: the browser detects the card", bool(h and h.get("quad")), f"{time.time() - t0:.1f} s, {h and h.get('error')}")
        if h and h.get("quad"):
            d = corner_diff(h["quad"], ref["quad"])
            codes = sorted(w["code"] for w in h["warnings"]), sorted(w["code"] for w in ref["warnings"])
            check("static: the quad matches CPython's", d <= 0.5, f"{d:.3f} px")
            check("static: the warnings match CPython's", codes[0] == codes[1], str(codes))
            check("static: no models used", used(h) == [], str(used(h)))
        check("static: the hint is shown", page.evaluate("() => CS.app.store.getState().showHint"))
        busy = page.evaluate("() => window.__busy")
        check("static: the indicator around the connection dot shows a progress ring while downloading, then a spinner", busy["ring"] and busy["spin"], str(busy))
        said = page.evaluate("() => window.__said")
        steps = ["Looking for the card…", "Finding the exact edges…", "Checking the corners…"]
        check("static: the picture says what is loaded and which step runs, in order", any(t.startswith("Loading: ") for t in said)
              and [t for t in said if t in steps] == steps, str([t for t in said if not t.startswith("Loading: ")]))
        check("static: the label is hidden when done", page.locator('[data-role="busy"]').is_hidden())
        check("static: the indicator is hidden when done", page.locator('[data-role="detect-busy"]').is_hidden())
        check("static: the chip says where the detection runs", "in browser" in (page.text_content(".backend-group__label") or ""),
              page.text_content(".backend-group__label") or "")

        # layers come from the worker's pixels
        page.click('[data-tab-button="layers"]')
        page.wait_for_selector(".layer-panel__check", timeout=20_000)
        names = [n for n in page.eval_on_selector_all(".layer-panel__check", "els => els.map((e) => e.dataset.layer)") if n != "photo"]
        check("static: the layers are listed", len(names) >= 3 and "depth" not in names, str(names))
        check("static: the panel says why there is no depth layer", "depth model is not in use" in (page.text_content(".layer-panel") or ""))
        page.locator(f'.layer-panel__check[data-layer="{names[0]}"]').check()
        page.wait_for_function("() => !document.querySelector('.layer-panel__row--loading')", timeout=60_000)
        url0 = page.evaluate("(n) => CS.app.det.local.layerURL(CS.app.store.getState().image.sha256, n)", names[0])
        size = page.evaluate("(u) => new Promise((ok) => { const i = new Image(); i.onload = () => ok([i.width, i.height]); i.onerror = () => ok(null); i.src = u; })", url0)
        check("static: a layer renders as an image", url0.startswith("blob:") and bool(size), f"{url0[:12]}… {size}")

        # optional models: depth alone
        open_models(page)
        check("models: every model is offered with its license", page.locator("dialog[open] .detect-dialog__model").count() == 4
              and page.locator('dialog[open] a[href*="apache.org"], dialog[open] a[href*="LICENSE"], dialog[open] a[href*="license"], dialog[open] a[href*="LICENSE.md"]').count() >= 4)
        check("models: depth not downloaded", "not downloaded" in model_state(page, "depth"), model_state(page, "depth"))
        page.click('dialog[open] [data-panel-action="download"][data-model="depth"]')
        page.wait_for_function("() => { const r = document.querySelector('dialog[open] .detect-dialog__model--complete [data-model=\"depth\"]'); return !!r; }",
                               timeout=LONG)
        check("models: depth downloaded", model_state(page, "depth").startswith("downloaded"), model_state(page, "depth"))
        check("models: the others stay missing", "not downloaded" in model_state(page, "ocr") and "not downloaded" in model_state(page, "edges"))
        close_dialog(page)

        # a change in the dialog applies from the next detection: Detect is highlighted and runs it
        # the toolbar is redrawn in the next animation frame after the dialog closes: wait for it, do not just look
        try:
            page.wait_for_selector('[data-action="detect"].toolbar__button--attention', timeout=5_000)
        except PlaywrightError:
            pass
        check("models: after a change Detect is highlighted", page.locator('[data-action="detect"].toolbar__button--attention').count() == 1)
        page.click('[data-action="detect"]')
        page.wait_for_function("() => { const h = CS.app.store.getState().hint; return h && h.models && h.models.depth; }", timeout=LONG)
        h = hint(page)
        check("models: Detect is no longer highlighted", page.locator('[data-action="detect"].toolbar__button--attention').count() == 0)
        check("models: Detect detects the open picture again, with depth", bool(h) and used(h) == ["depth"] and "depth" in (h.get("timings") or {}),
              str(used(h)))
        if h and h.get("quad") and models.is_installed("depth"):
            ref_d = reference(rgba, {"depth"})
            d = corner_diff(h["quad"], ref_d["quad"])
            check("models: with depth the quad matches CPython's with depth", d <= 0.5, f"{d:.3f} px")
        check("models: the depth layer is listed", page.locator('.layer-panel__check[data-layer="depth"]').count() == 1)

        # the occlusion layer switched on in the dialog: detected again, the layer is there and renders
        open_models(page)
        size = page.viewport_size
        page.set_viewport_size({"width": 390, "height": 844})
        box, text = page.evaluate("""() => { const i = document.querySelector('dialog[open] [data-panel-action="occlusion"]'), r = document.createRange();
            r.selectNodeContents(i.parentElement); r.setStartAfter(i);
            const lines = [...r.getClientRects()].filter((x) => x.width > 2), b = i.getBoundingClientRect();
            return [[b.right, b.bottom], lines.map((x) => [x.left, x.top])]; }""")
        check("models: on a phone the text of the occlusion box wraps beside it, not below it", len(text) > 1 and text[0][1] < box[1] and all(x > box[0] for x, _ in text), f"{box} {text}")
        page.set_viewport_size(size)
        page.check('dialog[open] [data-panel-action="occlusion"]')
        close_dialog(page)
        page.click('[data-action="detect"]')
        page.wait_for_function("() => { const h = CS.app.store.getState().hint; return h && h.layers && h.layers.some((l) => l.name === 'occlusion'); }",
                               timeout=LONG)
        page.wait_for_selector('.layer-panel__check[data-layer="occlusion"]', timeout=20_000)
        page.check('.layer-panel__check[data-layer="occlusion"]')
        page.wait_for_function("() => !document.querySelector('.layer-panel__row--loading')", timeout=60_000)
        on = page.evaluate("() => CS.app.store.getState().layers.occlusion")
        check("models: occlusion on, Detect: the occlusion layer is there and renders", bool(on and on.get("on")), str(on))
        open_models(page)
        page.uncheck('dialog[open] [data-panel-action="occlusion"]')
        close_dialog(page)
        page.click('[data-action="detect"]')
        page.wait_for_function("() => { const h = CS.app.store.getState().hint; return h && h.quad && !h.layers.some((l) => l.name === 'occlusion'); }",
                               timeout=LONG)
        check("models: occlusion off, Detect: without the layer again", True)

        # an incomplete model: one file gone from the cache
        page.evaluate("""async () => { const c = await caches.open('cs-offline');
            for (const r of await c.keys()) if (r.url.includes('/models/depth/')) await c.delete(r); }""")
        open_models(page)
        check("models: a file gone from the cache shows the model as not (completely) downloaded", "incomplete" in model_state(page, "depth")
              or "not downloaded" in model_state(page, "depth"), model_state(page, "depth"))
        close_dialog(page)
        press_hint(page)
        h = wait_hint(page, "browser")
        check("models: the detection runs without the missing model", bool(h and h.get("quad")) and used(h) == [],
              str(used(h)))
        open_models(page)
        btn = page.locator('dialog[open] [data-model="depth"][data-panel-action="download"]')
        check("models: Download (again) is offered", btn.count() == 1)
        btn.click()
        page.wait_for_function("() => !!document.querySelector('dialog[open] .detect-dialog__model--complete [data-model=\"depth\"]')", timeout=LONG)
        check("models: downloading again restores it", model_state(page, "depth").startswith("downloaded"), model_state(page, "depth"))
        close_dialog(page)

        # offline: everything from the caches, no question
        page.evaluate("() => navigator.serviceWorker.ready")
        ctx.set_offline(True)
        page.reload()
        page.wait_for_function("() => !!(window.CS && CS.app && CS.app.det)", timeout=20_000)
        page.wait_for_function("() => CS.app.det.browserAvailable", timeout=20_000)
        page.wait_for_function("() => CS.app.det.browserReady", timeout=LONG)
        check("offline: the cached runtime starts by itself in idle time", page.evaluate("() => CS.app.store.getState().image") is None)
        page.set_input_files('[data-role="file"]', str(image))
        page.wait_for_function("() => !!CS.app.store.getState().image", timeout=20_000)
        page.click('[data-action="hint-toggle"]')
        h = wait_hint(page, "browser")
        check("offline: the detection works from the cache without asking", bool(h and h.get("quad")) and page.locator("dialog[open]").count() == 0,
              str(h and h.get("error")))
        check("offline: with the cached depth model", bool(h) and used(h) == ["depth"], str(used(h)))
        ctx.set_offline(False)

        # a corrupt model file: a toast, the detection goes on without it
        page.evaluate("""async () => { const c = await caches.open('cs-offline');
            for (const r of await c.keys()) if (r.url.includes('/models/depth/')) await c.put(r, new Response(new Uint8Array(1000)));
            location.reload(); }""")
        page.wait_for_function("() => !!(window.CS && CS.app && CS.app.det)", timeout=20_000)
        page.wait_for_function("() => CS.app.det.browserAvailable", timeout=20_000)
        page.set_input_files('[data-role="file"]', str(image))
        page.wait_for_function("() => !!CS.app.store.getState().image", timeout=20_000)
        # record error toasts as they appear: a toast lasts 9 s, a slow detection longer (read after it, it was gone)
        page.evaluate("""() => { window.__toasts = [];
            new MutationObserver((ms) => { for (const m of ms) for (const n of m.addedNodes)
                if (n.classList && n.classList.contains('toast--error')) window.__toasts.push(n.textContent || ''); })
              .observe(document.body, { childList: true, subtree: true }); }""")
        page.click('[data-action="hint-toggle"]')
        h = wait_hint(page, "browser")
        check("corrupt model: the detection runs without it", bool(h and h.get("quad")) and used(h) == [], str(used(h)))
        try:
            page.wait_for_function("() => window.__toasts.length > 0", timeout=20_000)
        except Exception:
            pass  # no toast: the check below fails with an empty text
        toast = page.evaluate("() => window.__toasts.join(' | ')")
        check("corrupt model: a toast says so", "failed" in toast and "Optional models" in toast, toast[:100])
        open_models(page)
        check("corrupt model: offered for a new download", page.locator('dialog[open] [data-panel-action="redownload"][data-model="depth"]').count() == 1,
              model_state(page, "depth"))
        close_dialog(page)

        # several cards (plan 20): the card list in the browser, another card without detecting again
        page.set_input_files('[data-role="file"]', str(cards_image))
        page.wait_for_function("() => { const s = CS.app.store.getState(); return s.image && s.image.name === 'cards.png'; }", timeout=20_000)
        page.click('[data-action="hint-toggle"]')
        h = wait_hint(page, "browser")
        ref_cards = process_cards(from_pixels(cards_rgba), Options(classify=False))
        check("cards: the browser lists both cards", bool(h) and len(h.get("cards") or []) == 2 and h.get("card") == 1,
              str(h and len(h.get("cards") or [])))
        page.click('[data-tab-button="info"]')
        page.wait_for_selector('.info-panel__card[data-value="2"]', timeout=20_000)
        t0 = time.time()
        page.click('.info-panel__card[data-value="2"]')
        page.wait_for_function("() => { const h = CS.app.store.getState().hint; return h && h.source === 'browser' && h.card === 2; }", timeout=LONG)
        h2 = hint(page)
        d = corner_diff(h2["quad"], np.round(ref_cards[1].quad, 2).tolist()) if h2 and len(ref_cards) > 1 else 99.0
        check("cards: Card 2 in the browser matches CPython's card 2", d <= 0.5, f"{d:.3f} px, {time.time() - t0:.1f} s")
        tm = (h2 or {}).get("timings", {})
        # the timings carry the detection's time over (total = detection + this card): the browser took less
        check("cards: choosing a card does not detect again", tm.get("browser_total", 99) < tm.get("total", 0),
              f"{tm.get('browser_total')} s in the browser, {tm.get('total')} s with the detection")
        ctx.close()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_bridge(port: int, annotations: Path) -> subprocess.Popen:
    cmd = [sys.executable, "-m", "card_straightener", "webapp", "examples", "--port", str(port), "--annotations", str(annotations)]
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=0.5)
            return proc
        except Exception:
            if proc.poll() is not None:
                raise RuntimeError("bridge did not start") from None
            time.sleep(0.2)
    proc.terminate()
    raise RuntimeError("bridge did not answer")


def card_finder(browser, image: Path, rgba: np.ndarray, site: Path) -> None:
    """The learned card finder (plan 44), chosen in the first question: used, the same quad as CPython's, its layer renders."""
    with StaticServer(site) as url:
        ctx = browser.new_context(viewport={"width": 1300, "height": 850})
        page = ctx.new_page()
        watch(page)
        page.goto(url + "picker.html")
        page.wait_for_function("() => !!(window.CS && CS.app && CS.app.det) && CS.app.det.browserAvailable", timeout=20_000)
        page.set_input_files('[data-role="file"]', str(image))
        page.click('[data-action="hint-toggle"]')
        dialog_title(page)
        page.check('dialog[open] input[name="model:finder"]')
        page.click("dialog[open] .dialog__button--primary")
        h = wait_hint(page, "browser")
        check("card finder: chosen at the start, it is used", used(h) == ["finder"] and "finder" in ((h or {}).get("timings") or {}), str(used(h)))
        if h and h.get("quad") and models.is_installed("finder"):
            d = corner_diff(h["quad"], reference(rgba, {"finder"})["quad"])
            check("card finder: the quad matches CPython's", d <= 0.5, f"{d:.3f} px")
        page.click('[data-tab-button="layers"]')
        page.check('.layer-panel__check[data-layer="learned cards"]')
        page.wait_for_function("() => !document.querySelector('.layer-panel__row--loading')", timeout=60_000)
        drawn = page.evaluate("""(u) => new Promise((ok) => { const i = new Image(); i.onload = () => ok(i.width > 0); i.onerror = () => ok(false); i.src = u; })""",
                              page.evaluate("() => CS.app.det.local.layerURL(CS.app.store.getState().image.sha256, 'learned cards')"))
        check("card finder: its layer renders", drawn)
        ctx.close()


def bridge_mode(browser, image: Path, tmp: Path) -> None:
    ann = tmp / "annotations.jsonl"
    ann.write_text("")
    port = free_port()
    srv = start_bridge(port, ann)
    try:
        ctx = browser.new_context(viewport={"width": 1300, "height": 850})
        page = ctx.new_page()
        watch(page)
        page.goto(f"http://127.0.0.1:{port}/picker.html")
        page.wait_for_selector(".backend-group--connected", timeout=20_000)
        page.wait_for_function("() => CS.app.det.browserAvailable", timeout=20_000)
        check("bridge: Pyodide is not loaded", page.evaluate("() => CS.app.det.local.state") == "idle")
        check("bridge: no Detect button while the backend detects", page.locator('[data-action="detect"]').is_hidden())
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or None
        footer(page, "bridge", importlib.metadata.version("card-straightener"), head)
        page.evaluate("""() => { const l = document.querySelector('[data-role="busy"]'); window.__said = [];
            new MutationObserver(() => { if (!l.hidden && window.__said.at(-1) !== l.textContent) window.__said.push(l.textContent); })
                .observe(l, { attributes: true, childList: true, characterData: true, subtree: true }); }""")
        page.set_input_files('[data-role="file"]', str(image))
        h = wait_hint(page, "bridge", 60_000)
        check("bridge: the backend detects an opened picture", bool(h and h.get("quad")))
        said = page.evaluate("() => window.__said")
        check("bridge: the picture says which step of the detection runs", said[0] == "Detecting…" and len(said) > 1
              and set(said[1:]) <= {"Detecting…", "Looking for the card…", "Finding the exact edges…", "Checking the corners…", "Finding printed text…"}, str(said))
        page.wait_for_selector('[data-role="busy"]', state="hidden")
        # a flat picture (a scan or a digital render filling it, e.g. examples/image16.jpg) has no signal
        # layers: the panel says why (the hint as the pipeline gives it for one)
        page.evaluate("""() => { const h = CS.app.store.getState().hint;
            CS.app.store.dispatch({ type: 'setHint', hint: { ...h, flat: true, layers: h.layers.filter((l) => ['refined', 'fit'].includes(l.name)) } }); }""")
        page.click('[data-tab-button="layers"]')
        page.wait_for_selector(".layer-panel__check", timeout=20_000)
        names = page.eval_on_selector_all(".layer-panel__check", "els => els.map((e) => e.dataset.layer)")
        check("bridge: a flat picture lists refined and fit, and the panel says why",
              names == ["photo", "refined", "fit"] and "Flat picture" in (page.text_content(".layer-panel") or ""), str(names))
        page.click('[data-tab-button="output"]')
        page.evaluate("() => CS.app.store.dispatch({ type: 'setHint', hint: null })")
        page.click('[data-action="hint-toggle"]')
        h = wait_hint(page, "bridge", 60_000)
        bridge_quad = h["quad"] if h else None

        # a running detection: a spinner on Hint and Adopt; a second Adopt meanwhile adopts nothing twice
        page.evaluate("""() => { CS.app.store.dispatch({ type: 'setHint', hint: null }); window.__busy = { hint: false, adopt: false };
            const b = document.querySelector('[data-role="detect-busy"]'), h = document.querySelector('[data-action="hint-toggle"]');
            new MutationObserver(() => { if (!b.hidden && !b.classList.contains('detect-busy--progress')) window.__busy.hint = true;
                if (h.getAttribute('aria-busy') === 'true') window.__busy.adopt = true; }).observe(document.querySelector('.toolbar'), { attributes: true, subtree: true }); }""")
        page.locator('[data-combo="adopt"] [data-role="main"]').dblclick()
        page.wait_for_function("() => document.querySelector('[data-role=\"detect-busy\"]').hidden", timeout=60_000)
        page.wait_for_timeout(300)
        busy = page.evaluate("() => window.__busy")
        check("bridge: the spinner shows while the pipeline runs (Hint and Adopt aria-busy)", busy["hint"] and busy["adopt"], str(busy))
        toasts = " ".join(page.locator(".toast").all_text_contents())
        check("bridge: a second Adopt while detecting is only noted", "still running" in toasts, toasts[:120])
        check("bridge: the double Adopt leaves the outline adopted (not adopted and removed again)",
              page.locator('[data-combo="adopt"].combo-button--on').count() == 1)

        # the ▾ offers the source
        page.click('[data-role="detect-menu"]')
        check("bridge: the ▾ offers both sources", page.locator('[data-value="source:browser"]').count() == 1
              and page.locator('[data-value="source:auto"]').count() == 1)
        check("bridge: Optional models… is greyed out while the backend detects",
              page.locator('[data-value="models"][disabled]').count() == 1)
        page.click('[data-value="source:browser"]')
        check("bridge: switching drops the backend's hint", hint(page) is None)
        title = dialog_title(page)
        check("bridge: choosing the browser asks before the download", "this browser" in title, title)
        page.click('dialog[open] .dialog__button--primary')
        page.wait_for_function("() => CS.app.det.browserReady", timeout=LONG)
        check("bridge: once loaded, nothing runs by itself; Detect is highlighted", hint(page) is None
              and page.locator('[data-action="detect"].toolbar__button--attention').count() == 1)
        page.click('[data-action="detect"]')
        h = wait_hint(page, "browser")
        check("bridge: Detect detects the open picture in the browser", bool(h and h.get("quad")))
        d = corner_diff(h["quad"], bridge_quad) if h and h.get("quad") and bridge_quad else 99
        check("bridge: the browser gives the backend's quad", d <= 0.5, f"{d:.3f} px")
        page.click('[data-role="detect-menu"]')
        check("bridge: Optional models… is available while the browser detects", page.locator('[data-value="models"]:not([disabled])').count() == 1)
        page.click('[data-value="source:auto"]')
        page.wait_for_function("() => CS.app.store.getState().detect.source === 'bridge'", timeout=10_000)
        h = wait_hint(page, "bridge", 60_000)
        check("bridge: switching back detects on the backend again", bool(h and h.get("quad")))

        # the backend stops: Hint offers the browser
        srv.terminate()
        srv.wait(10)
        page.evaluate("() => CS.app.bridge.check()")
        page.wait_for_function("() => !document.querySelector('.backend-group--connected')", timeout=60_000)
        press_hint(page)
        title = dialog_title(page)
        check("bridge stopped: Hint explains and offers the browser", title == "Backend not reachable"
              and page.locator('dialog[open] .dialog__button:has-text("Detect in this browser")').count() == 1, title)
        page.click('dialog[open] .dialog__button:has-text("Detect in this browser")')
        h = wait_hint(page, "browser")
        check("bridge stopped: the browser detects instead", bool(h and h.get("quad")))
        check("bridge stopped: the source stays the browser", page.evaluate("() => CS.app.det.preference") == "browser")
        ctx.close()
    finally:
        if srv.poll() is None:
            srv.terminate()
            srv.wait(10)


def main() -> int:
    if not (DIST / "offline.json").exists() or not (DIST / "sw.js").exists():
        print("needs the bundle and the build: uv run scripts/build_offline.py && npm run build", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        site = tmp / "web"
        shutil.copytree(DIST, site)
        image = tmp / "scene.png"
        rgba = scene(image)
        from test_cards import layout

        cards_image = tmp / "cards.png"
        cards_bgr, _ = layout(2, 1)
        cv2.imwrite(str(cards_image), cards_bgr)
        cards_rgba = cv2.cvtColor(cards_bgr, cv2.COLOR_BGR2RGBA)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            print("-- static build")
            static_build(browser, image, rgba, site, cards_image, cards_rgba)
            print("-- card finder")
            card_finder(browser, image, rgba, site)
            print("-- with the backend")
            bridge_mode(browser, image, tmp)
            browser.close()

    check("nothing is loaded from another host", not foreign, str(sorted(foreign)[:5]))
    print("browser errors:", errors or "none")
    failed = [k for k, ok in results.items() if not ok]
    print(f"{len(results) - len(failed)}/{len(results)} passed" + (f"; failed: {failed}" if failed else ""))
    print(json.dumps({"passed": len(results) - len(failed), "total": len(results)}))
    return 0 if not failed and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
