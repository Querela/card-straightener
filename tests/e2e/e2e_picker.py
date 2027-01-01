"""End-to-end check of the web corner picker (src/web/) in headless Chromium.

Not part of the pytest suite (slow, needs a browser). It uses the example photos, or with
--synthetic photos made here (CI: the example photos are not in git). It starts
its own bridge (card-straightener webapp) on a free port with a temporary copy of
data/annotations.jsonl, so data/ is never written, and a static server without the bridge
(static_server.py: src/web/, or E2E_WEB_ROOT=dist/web for the build) for the static mode sections.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_picker.py [--synthetic | --image examples/image07.jpg] [--sections NAME ...] [--skip-reconnect] [--shots DIR]

Sections: bridge mode (restore, hint, clicks, menu, trash, pin, layers, minimap, exports,
save, restore by content), measuring (grid, readout, measure, copy), upload of a picture opened from disk, static mode (no backend), corner kinds, helpers for hidden edges, the Edges tab, navigation (drag, touch, trackpad
swipe and pinch, mouse wheel), laptop width (toolbar fits, combo buttons, help, negative
margin), phone layout with touch, and the
bridge reconnect schedule (~40 s; skip with --skip-reconnect).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
from library_menu import keep_in_library
from measuring import check_lines
from page_clock import follow_page
from static_server import StaticServer, web_root

ROOT = Path(__file__).resolve().parents[2]
photos = ROOT / "examples"  # the folder the bridge serves, with its links.jsonl (--synthetic: a temporary one)
static_url = ""  # the pages without the bridge (static mode), set in main
# the parts of the check, in order; each works on its own (--sections), so they can run in parallel
SECTIONS = ("bridge", "measuring", "upload", "static", "corners", "helpers", "cards", "saved", "edges", "presets", "navigation", "laptop", "keys", "phone", "reconnect")
results: dict[str, bool] = {}
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""), flush=True)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(port: int, annotations: Path) -> subprocess.Popen:
    # same environment as this check (uv run --group e2e): the project with numpy, OpenCV, ...
    cmd = [sys.executable, "-m", "card_straightener", "webapp", str(photos), "--port", str(port),
           "--annotations", str(annotations)]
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


def watch(page, expect_network_errors: bool = False) -> None:
    def on_console(m):
        if m.type != "error":
            return
        url = (m.location or {}).get("url", "")
        if m.text.startswith("Failed to load resource:"):
            # the bridge answers 404 for offline.json while the browser bundle is not built (as in CI)
            no_bundle = url.endswith("/offline.json") and not (ROOT / "dist" / "offline" / "offline.json").exists()
            if expect_network_errors or no_bundle:
                return
        errors.append(f"{m.text} {url}".strip())
    page.on("console", on_console)
    page.on("pageerror", lambda e: errors.append(str(e)))
    follow_page(page)


def png_dpi(path: Path) -> float | None:
    """DPI from a PNG's pHYs chunk (None if missing or its CRC is wrong)."""
    data = path.read_bytes()
    pos = 8
    while pos < len(data):
        n = int.from_bytes(data[pos:pos + 4], "big")
        kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        crc = int.from_bytes(data[pos + 8 + n:pos + 12 + n], "big")
        if kind == b"pHYs":
            if zlib.crc32(kind + body) != crc or body[8] != 1:
                return None
            return int.from_bytes(body[:4], "big") * 0.0254
        pos += 12 + n
    return None


def output_size(page) -> list:
    return page.evaluate("() => { const c = document.querySelector('.preview-panel__canvas'); return [c.hidden, c.width, c.height]; }")


def pick_aid(page, value: str) -> None:
    page.click('[data-combo="aid"] [data-role="toggle"]')
    page.click(f'.combo-button__menu[data-combo="aid"] [data-value="{value}"]')


def settle(page, selector: str, timeout: int = 2000, state: str = "visible") -> None:
    """Wait until selector matches (the UI updates in the next animation frame); the check after it reports a miss."""
    try:
        page.wait_for_selector(selector, timeout=timeout, state=state)
    except Exception:
        pass


def wait_points(page, n: int, timeout: int = 3000) -> None:
    try:
        page.wait_for_function(f"() => Object.values(CS.app.store.getState().points).flat().length === {n}", timeout=timeout)
    except Exception:
        pass


def quad(page):
    return page.evaluate("() => { const d = CS.picker.derive(CS.app.store.getState()); return d.quad && d.quad.map(p => [p.x, p.y]); }")


def counts(page):
    return page.evaluate("() => Object.values(CS.app.store.getState().points).map(p => p.length)")


def maxdist(a, b) -> float:
    return max(math.dist(p, q) for p, q in zip(a, b))


def side_points(q):
    """Two points on each side of a quad (TL TR BR BL), in picker edge order."""
    out = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        for t in (0.3, 0.7):
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return out


def place(page, q, tap: bool = False) -> None:
    box = page.locator(".viewer__canvas").bounding_box()
    for x, y in side_points(q):
        s = page.evaluate("([x, y]) => CS.app.viewer.toScreen({x, y})", [x, y])
        if tap:
            page.touchscreen.tap(box["x"] + s["x"], box["y"] + s["y"])
        else:
            page.mouse.click(box["x"] + s["x"], box["y"] + s["y"])
        page.wait_for_timeout(30)


# --------------------------------------------------------------------------- sections

def bridge_mode(browser, base: str, image: str, truth, ann: Path, shots: Path | None) -> None:
    page = browser.new_page(viewport={"width": 1400, "height": 900}, accept_downloads=True)
    watch(page)
    shot = (lambda name: page.screenshot(path=str(shots / name))) if shots else (lambda name: None)

    page.goto(f"{base}/picker.html?image={image}")
    page.wait_for_selector(".backend-group--connected", timeout=10000)
    check("status chip connected", True)
    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_timeout(100)
    rows = page.evaluate("""() => { const t = document.querySelector('.toolbar');
        return [new Set([...t.children].map(g => { const r = g.getBoundingClientRect(); return Math.round((r.top + r.bottom) / 20); })).size, t.scrollWidth - t.clientWidth]; }""")
    check("the toolbar fits one row at 1280 px (with the backend)", rows == [1, 0], f"rows, overflow: {rows}")
    page.set_viewport_size({"width": 1400, "height": 900})
    page.wait_for_selector("dialog[open]", timeout=15000)
    page.click("dialog .dialog__button--primary")  # the saved annotation
    page.wait_for_timeout(300)
    # a photo that loaded while the window was small (above) keeps that size: fit it to the window now
    page.evaluate("() => CS.app.viewer.fit()")
    q = quad(page)
    check("restoring the annotation reproduces its quad", q is not None and maxdist(q, truth) < 0.01,
          f"max {maxdist(q, truth):.4f} px" if q else "no quad")
    shot("01_restored.png")
    check("the image button shows the open image", page.text_content(".image-picker__name") == Path(image).name,
          page.text_content(".image-picker__name") or "")
    page.click('[data-role="images"] [data-role="toggle"]')
    menu = '.combo-button__menu[data-combo="images"]'
    page.wait_for_selector(menu + ":not([hidden])")
    opts = page.locator(menu + " [data-value]")
    page.locator(menu + " [data-value]").nth(0 if opts.nth(0).get_attribute("data-value") != image else 1).hover()
    page.mouse.wheel(0, 40)
    sel = page.locator(menu + " .combo-button__option--selected")
    check("the open image stays marked in the list while hovering", sel.count() == 1 and sel.get_attribute("data-value") == image
          , f"{opts.count()} images, selected: {sel.count()} {sel.first.get_attribute('data-value') if sel.count() else ''}")
    # groups and filters: official scans (links.jsonl) apart from the photos
    heads = page.locator(menu + " .combo-button__heading").all_text_contents()
    check("the image list has icons in its headings, not in its entries", page.locator(menu + " .combo-button__heading svg.menu-icon").count() == len(heads)
          and page.locator(menu + " [data-value] svg.menu-icon").count() == 0, str(heads))
    check("the image list groups photos and official scans", [h.split()[0] for h in heads] == ["Photos", "Official"], str(heads))
    shown = lambda: page.locator(menu + " [data-value]").evaluate_all("els => els.map(e => e.dataset.value)")  # noqa: E731
    n_all = len(shown())
    official = set(page.evaluate("() => fetch('/api/images').then(r => r.json()).then(d => d.images.filter(i => i.official).map(i => i.path))"))
    page.click(menu + ' [data-filter="kind"][data-filter-value="official"]')
    only = shown()
    check("the Official filter shows only the official scans, without headings", set(only) == official and len(official) > 0
          and page.locator(menu + " .combo-button__heading").count() == 0, f"{len(only)} shown, {len(official)} official")
    page.click(menu + ' [data-filter="kind"][data-filter-value="photo"]')
    page.click(menu + ' [data-filter="state"][data-filter-value="annotated"]')
    texts = page.locator(menu + " [data-value]").evaluate_all("els => els.map(e => e.textContent)")
    check("Photos + Annotated: only annotated photos, the open one among them", image in shown() and not set(shown()) & official
          and all("not annotated" not in t for t in texts), f"{len(texts)} shown")
    if shots:
        page.screenshot(path=str(shots / "01b_image_filters.png"))
    page.keyboard.press("Escape")
    check("Esc closes the image list", page.locator(menu + "[hidden]").count() == 1)
    page.click('[data-role="images"] [data-role="toggle"]')
    page.wait_for_selector(menu + ":not([hidden])")
    check("the filters are kept when the list opens again", len(shown()) == len(texts))
    page.click(menu + ' [data-filter="kind"][data-filter-value="all"]')
    page.click(menu + ' [data-filter="state"][data-filter-value="all"]')
    check("All + All shows every image again", len(shown()) == n_all)
    page.keyboard.press("Escape")

    page.wait_for_function("() => { const h = CS.app.store.getState().hint; return h && (h.quad || h.error); }", timeout=90000)
    # the busy ring lies around the connection dot: no button moves when a detection starts, downloads or ends
    lefts = lambda: page.evaluate("() => [...document.querySelectorAll('.toolbar button')].map(b => b.getBoundingClientRect().left)")  # noqa: E731
    def busy_as(detect: dict) -> list:
        page.evaluate("d => CS.app.store.dispatch({ type: 'setDetect', detect: d })", detect)
        page.wait_for_timeout(0)  # until it is drawn: from running to loading the ring stays visible, so settle alone returns at once
        settle(page, '[data-role="detect-busy"]', state="visible" if detect["running"] or detect["browser"] == "loading" else "hidden")
        return lefts()
    was = page.evaluate("() => { const { browser, progress, running } = CS.app.store.getState().detect; return { browser, progress, running }; }")
    idle, spin = lefts(), busy_as({**was, "running": True})
    ring_at = page.evaluate("""() => { const c = q => { const r = document.querySelector(q).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; };
        const a = c('[data-role="detect-busy"]'), b = c('.backend-group__dot'); return Math.hypot(a[0] - b[0], a[1] - b[1]); }""")
    busy_text = lambda: page.text_content('[data-role="busy"]') if page.locator('[data-role="busy"]').is_visible() else None  # noqa: E731
    said = [busy_text()]
    shot("02a_busy.png")
    load = busy_as({**was, "browser": "loading", "progress": 0.37})
    settle(page, '[data-action="bridge-check"][title^="Loading"]')  # the ring was already there: wait for the redraw
    tip = page.get_attribute('[data-action="bridge-check"]', "title") or ""
    said.append(busy_text())
    shot("02a_loading.png")
    # the label on the picture: in the corner of the other apps, and out of the way of the live preview there
    aid = page.evaluate("() => { const { mask, preview } = CS.app.store.getState(); return { mask, preview }; }")
    label_at = """() => { const r = q => document.querySelector(q).getBoundingClientRect(), v = r('[data-role="viewer"]'), l = r('[data-role="busy"]');
        const over = [...document.querySelectorAll('.mini-preview, .edge-panel, .minimap')].filter(e => e.offsetParent).filter(e => { const o = e.getBoundingClientRect();
            return o.left < l.right && l.left < o.right && o.top < l.bottom && l.top < o.bottom; }).map(e => e.className);
        return { right: v.right - l.right < 20, top: l.top - v.top < 20, over }; }"""
    page.evaluate("() => CS.app.store.dispatch({ type: 'setAid', mask: 'off', preview: false })")
    settle(page, ".mini-preview", state="hidden")
    alone = page.evaluate(label_at)
    page.evaluate("() => CS.app.store.dispatch({ type: 'setAid', mask: 'off', preview: true })")
    settle(page, ".mini-preview")
    beside = page.evaluate(label_at)
    shot("02a_loading_preview.png")
    # in a narrower window the edges panel reaches into the corner, also on a phone
    page.evaluate("() => CS.app.store.dispatch({ type: 'setAid', mask: 'off', preview: false })")
    size, narrow = page.viewport_size, {}
    for w in (1250, 1000, 780, 390):
        page.set_viewport_size({"width": w, "height": 800})
        page.wait_for_function("w => innerWidth === w", arg=w)
        narrow[w] = page.evaluate(label_at)
    page.set_viewport_size(size)
    page.wait_for_function("w => innerWidth === w", arg=size["width"])
    page.evaluate("a => CS.app.store.dispatch({ type: 'setAid', ...a })", aid)
    check("the label on the picture is at the top right, and covers neither the live preview nor the panels",
          alone == {"right": True, "top": True, "over": []} and beside == {"right": True, "top": False, "over": []}, f"{alone} {beside}")
    check("in a narrower window the label is at the bottom right", all(v == {"right": True, "top": False, "over": []} for v in narrow.values()), str(narrow))
    check("the busy ring is centred on the connection dot and moves no button", idle == spin == load == busy_as(was) and ring_at < 0.75
          and page.locator('[data-role="detect-busy"]').is_hidden(), f"{ring_at:.2f} px off the dot")
    check("the picture says what is running, and nothing when idle", said == ["Detecting…", "Loading: 37 %"] and busy_text() is None, str(said))
    check("the chip's tooltip says what is running", tip.startswith("Loading the detection into this browser: 37 %"), tip)

    # preview icons in front of the entries, except in the grid menu
    icons = lambda menu: page.evaluate("""m => { const o = [...document.querySelectorAll(`.combo-button__menu${m} [data-value]`)];
        return [o.length, o.filter(e => e.querySelector('.combo-button__option-label > svg.menu-icon')).length]; }""", menu)  # noqa: E731
    found = {m: icons(f'[data-combo="{m}"]') for m in ("aid", "line-mode", "place", "measure", "export", "copy")}
    check("the menu entries have preview icons, the grid's have none", all(n == k > 1 for n, k in found.values())
          and icons('[data-combo="grid"]') == [8, 0], str(found))
    # the detection menu is in the same button group as Adopt and Annotate: opening one closes the other
    open_menus = lambda: page.locator(".combo-button__menu:not([hidden])").evaluate_all("els => els.map(e => e.getAttribute('aria-label'))")  # noqa: E731
    page.click('[data-role="detect-menu"]')
    opened = open_menus()
    n_opts, n_icons = icons('[aria-label="Detection and backend"]')
    check("the entries of the detection menu have icons", n_opts == n_icons > 0, f"{n_icons} of {n_opts}")
    page.click('[data-combo="adopt"] [data-role="toggle"]')
    check("opening Adopt closes the detection menu", opened == ["Detection and backend"] and open_menus() == ["Adopt"], f"{opened} -> {open_menus()}")
    page.click('[data-role="detect-menu"]')
    again = open_menus()
    page.click('[data-role="detect-menu"]')
    check("the detection menu closes Adopt, and its own button closes it", again == ["Detection and backend"] and open_menus() == [], f"{again} -> {open_menus()}")

    page.click('[data-combo="adopt"] [data-role="main"]')
    page.wait_for_timeout(200)
    q = quad(page)
    check("adopted detection", q is not None, f"max corner distance to the annotation {maxdist(q, truth):.2f} px" if q else "")
    shot("02_hint_adopted.png")

    # Adopt: outline adds the detected outline as guides (line, arc and bend guides); the corners stay
    samples = lambda: page.evaluate("() => CS.picker.sampleCount(CS.app.store.getState().points)")  # noqa: E731
    guides = lambda: page.evaluate("() => CS.picker.guideCount(CS.app.store.getState())")  # noqa: E731
    page.click('[data-combo="adopt"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="adopt"] [data-value="outline"]')
    page.wait_for_function("() => CS.app.store.getState().outline", timeout=60000)
    q2 = quad(page)
    n_samples, n_guides = samples(), guides()
    arcs = page.evaluate("() => Object.values(CS.app.store.getState().arcs).filter(Boolean).length")
    n_line = page.evaluate("() => CS.app.store.getState().outline.length")
    check("Adopt: outline adds the outline line, 4 arc guides and a few bend guides; the corners stay",
          arcs == 4 and n_line > 100 and n_samples <= 16 and n_guides == n_samples + 4 and q2 is not None and maxdist(q, q2) < 1e-6
          and page.evaluate("() => CS.picker.EDGES.map(e => CS.picker.mainCount(CS.app.store.getState().points[e]))") == [2, 2, 2, 2],
          f"{n_samples} bend guides, {arcs} arc guides, line of {n_line}")
    page.click('[data-combo="adopt"] [data-role="toggle"]')
    checked = page.locator('.combo-button__menu[data-combo="adopt"] .combo-button__option--selected').evaluate_all("els => els.map(e => e.dataset.value)")
    check("the Adopt list shows corners and outline checked", checked == ["corners", "outline"], str(checked))
    page.keyboard.press("Escape")
    saved = page.evaluate("() => CS.picker.picks(CS.app.store.getState())")
    check("the guides are saved apart from the points", len(saved.get("guides", {}).get("arc", {})) == 4 and "outline" not in saved
          and sum(map(len, saved["points"].values())) == 8, str(saved.get("guides")))
    # outline on/off leaves the points alone, also moved ones
    page.evaluate("() => { const p = CS.app.store.getState().points.top.find(q => q.detected); CS.app.store.dispatch({ type: 'movePoint', edge: 'top', id: p.id, x: p.x + 3, y: p.y }); }")
    top0 = page.evaluate("() => CS.picker.picks(CS.app.store.getState()).points.top")
    for _ in range(2):
        page.click('[data-combo="adopt"] [data-role="toggle"]')
        page.click('.combo-button__menu[data-combo="adopt"] [data-value="outline"]')
        page.wait_for_timeout(300)
    check("unchecking and checking outline keeps moved points", guides() == n_guides
          and page.evaluate("() => CS.picker.picks(CS.app.store.getState()).points.top") == top0, str(guides()))
    page.click('[data-combo="adopt"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="adopt"] [data-value="corners"]')
    check("unchecking corners removes the adopted points, the guides stay", sum(counts(page)) == n_samples and guides() == n_guides)
    page.click('[data-combo="adopt"] [data-role="main"]')
    page.wait_for_timeout(200)
    check("the Adopt button brings the corners back", q is not None and maxdist(q, quad(page) or q) < 1e-6 and guides() == n_guides)
    page.click('[data-tab-button="info"]')
    settle(page, ".info-panel:has-text('arc r')")
    info = page.text_content(".info-panel") or ""
    check("the info panel lists the corner radius (and the bend)", "arc r ≈" in info and (n_samples == 0 or "bend" in info))
    links = page.locator(".info-panel .info-panel__link").evaluate_all("els => els.map(e => [e.href, e.target, e.rel])")
    rows = {r["name"]: r for r in map(json.loads, (ln for ln in (photos / "links.jsonl").read_text().splitlines() if ln.strip() and not ln.startswith("#")))}
    want = [rows[Path(image).name][k] for k in ("url", "page") if k in rows.get(Path(image).name, {})]
    check("the info panel links the image's source from links.jsonl (new tab)", [h for h, _, _ in links] == want
          and all(t == "_blank" and "noopener" in r for _, t, r in links), str(links))
    page.click('[data-tab-button="output"]')
    shot("02b_outline_guides.png")
    # curved edges (plan 09): the bend guides bend the edges, the output straightens them
    bent = page.evaluate("""() => { const b = CS.picker.deriveBend(CS.app.store.getState());
        return b && { active: b.active, maxAbs: b.maxAbs, ratio: b.radiusRatio }; }""")
    radius = page.input_value('[name="radius"]')
    want = str(round(100 * bent["ratio"] / 0.047)) if bent and bent["ratio"] else "100"
    check("the arc guides set the default corner radius", radius == want, f"{radius} % vs {want} % ({bent})")
    rec = page.evaluate("() => CS.picker.cornerRecord(CS.app.store.getState(), CS.picker.derive(CS.app.store.getState()))")
    check("the corner JSON has the radius ratio (and the bend when an edge is bent)", "radius_ratio" in rec
          and (("bend" in rec and len(rec["bend"]["profiles"]) == 4) if bent["active"] else "bend" not in rec), str({k: rec.get(k) for k in ("bend", "radius_ratio")}))
    if bent["active"]:
        output_png = lambda: page.evaluate("() => document.querySelector('[data-role=output]').toDataURL()")  # noqa: E731
        settle(page, '[data-role="debend-field"]')
        page.wait_for_timeout(600)
        on = output_png()
        page.uncheck('[name="debend"]')
        page.wait_for_timeout(600)
        off = output_png()
        check("Straighten bends changes the output, and is shown for a bent card", on != off
              and "px:" in (page.text_content('[data-role="debend-info"]') or ""), page.text_content('[data-role="debend-info"]') or "")
        page.check('[name="debend"]')
        page.wait_for_timeout(600)
        check("Straighten bends on again gives the same output", output_png() == on)
    else:
        check("no bend: Straighten bends is hidden", page.locator('[data-role="debend-field"]').is_hidden())
    if n_samples:
        edge = page.evaluate("() => CS.picker.EDGES.find(e => CS.app.store.getState().points[e].some(p => p.sample))")
        box = page.locator(".viewer__canvas").bounding_box()
        gid = page.evaluate("(e) => CS.app.store.getState().points[e].find(p => p.sample).id", edge)
        sp = page.evaluate("""([e, id]) => CS.app.viewer.toScreen(CS.app.store.getState().points[e].find(p => p.id === id))""", [edge, gid])
        page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
        check("a bend guide opens its own menu", page.locator('.radial-menu--open [data-action="menu-promote"]').count() == 1)
        page.click('.radial-menu [data-action="menu-promote"]')
        check("a promoted guide becomes a point of the line", samples() == n_samples - 1
              and page.evaluate("(e) => CS.picker.mainCount(CS.app.store.getState().points[e])", edge) == 3)
        sp = page.evaluate("""([e, id]) => CS.app.viewer.toScreen(CS.app.store.getState().points[e].find(p => p.id === id))""", [edge, gid])
        page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
        page.click('.radial-menu--open [data-action="menu-demote"]', timeout=3000)
        check("a point's menu turns it into a bend guide", samples() == n_samples
              and page.evaluate("(e) => CS.picker.mainCount(CS.app.store.getState().points[e])", edge) == 2)
        page.evaluate("() => CS.app.store.dispatch({ type: 'undo' })")
        check("undo makes it a point again", samples() == n_samples - 1)
    else:
        print("  (no bend guides on this photo: promote not tested)")
    if samples():
        box = page.locator(".viewer__canvas").bounding_box()  # the toolbar may have changed height
        sp = page.evaluate("""() => { const s = CS.app.store.getState();
            const p = CS.picker.EDGES.flatMap(e => s.points[e]).find(p => p.sample); return CS.app.viewer.toScreen(p); }""")
        page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
        page.click('.radial-menu [data-action="menu-remove-samples"]', timeout=5000)
    else:
        page.click('[data-combo="adopt"] [data-role="toggle"]')
        page.click('.combo-button__menu[data-combo="adopt"] [data-value="outline"]')
    expect = 8 + (1 if n_samples else 0)
    check("removing all outline guides keeps the points", guides() == 0 and sum(counts(page)) == expect
          and page.evaluate("() => CS.app.store.getState().outline") is None, str(counts(page)))
    check("the Adopt menu has no remove item", page.locator('.combo-button__menu[data-combo="adopt"] [data-value]').count() == 2)

    # long combo labels at a laptop width: the toolbar scrolls sideways instead of wrapping
    page.set_viewport_size({"width": 1280, "height": 900})
    page.evaluate("() => CS.app.store.dispatch({ type: 'setLineMode', mode: 'segments' })")
    pick_aid(page, "outside+preview")
    page.wait_for_timeout(200)
    rows = page.evaluate("""() => { const t = document.querySelector('.toolbar');
        return new Set([...t.children].map(g => { const r = g.getBoundingClientRect(); return Math.round((r.top + r.bottom) / 20); })).size; }""")
    check("long labels do not wrap the toolbar", rows == 1, f"{rows} rows")
    page.evaluate("() => CS.app.store.dispatch({ type: 'setLineMode', mode: 'fitted' })")
    page.set_viewport_size({"width": 1400, "height": 900})

    before = page.evaluate("() => CS.picker.picks(CS.app.store.getState())")
    page.click('[data-action="image-edges"]')
    border = page.evaluate("() => { const i = CS.app.store.getState().image, x = i.width - 0.5, y = i.height - 0.5; return [[-0.5, -0.5], [x, -0.5], [x, y], [-0.5, y]]; }")
    q = quad(page)
    check("Image edges puts 2 points per edge on the image border", counts(page) == [2, 2, 2, 2] and q is not None and maxdist(q, border) < 1e-6
          and guides() == 0, str(q))
    shot("02b_image_edges.png")
    page.keyboard.press("Control+z")
    check("Undo takes Image edges back in one step", page.evaluate("() => CS.picker.picks(CS.app.store.getState())") == before)

    page.click('[data-action="clear"]')
    place(page, truth)
    q = quad(page)
    scale = page.evaluate("() => CS.app.viewer.getView().scale")
    check("8 clicked points give the corners", q is not None and maxdist(q, truth) < 3 / scale,
          f"max {maxdist(q, truth):.2f} px at scale {scale:.2f}" if q else "")
    check("the active edge advances after 2 points", counts(page) == [2, 2, 2, 2], str(counts(page)))

    # the edges panel follows a dragged point: the next click adds to its edge
    box = page.locator(".viewer__canvas").bounding_box()
    before = page.evaluate("() => CS.picker.picks(CS.app.store.getState())")
    for edge in ("right", "top"):
        s = page.evaluate("(e) => CS.app.viewer.toScreen(CS.app.store.getState().points[e][0])", edge)
        page.mouse.move(box["x"] + s["x"], box["y"] + s["y"])
        page.mouse.down()
        page.mouse.move(box["x"] + s["x"] + 10, box["y"] + s["y"] + 10, steps=4)
        page.mouse.up()
        settle(page, f'.edge-panel [data-edge="{edge}"].edge-panel__button--active')
        check(f"dragging a point of the {edge} edge makes that edge active in the panel",
              page.locator(f'.edge-panel [data-edge="{edge}"].edge-panel__button--active').count() == 1)
    mid = page.evaluate("() => { const [a, b] = CS.app.store.getState().points.top; return CS.app.viewer.toScreen({x: (a.x + b.x) / 2, y: (a.y + b.y) / 2}); }")
    page.mouse.click(box["x"] + mid["x"], box["y"] + mid["y"])
    wait_points(page, 9)
    check("the next click adds to the edge of the dragged point", counts(page) == [3, 2, 2, 2], str(counts(page)))
    for _ in range(3):
        page.keyboard.press("Control+z")
    check("three undos take the drags and the point back", page.evaluate("() => CS.picker.picks(CS.app.store.getState())") == before)

    pick_aid(page, "outside+preview")
    check("the aid menu sets mask and preview", page.evaluate("() => { const s = CS.app.store.getState(); return [s.mask, s.preview]; }") == ["outside", True])
    page.wait_for_timeout(600)
    out = output_size(page)
    native = page.evaluate("() => CS.warp.nativeWidth(CS.picker.derive(CS.app.store.getState()).quad)")
    expect = [False, native, round(native * 88 / 63)]
    check("the output defaults to the photo's own resolution", out == expect, f"{out}, expected {expect}")
    check("mini preview visible", page.locator(".mini-preview--visible").count() == 1)
    shot("03_manual_both.png")

    box = page.locator(".viewer__canvas").bounding_box()
    s = page.evaluate("() => CS.app.viewer.toScreen(CS.app.store.getState().points.top[0])")
    page.mouse.click(box["x"] + s["x"], box["y"] + s["y"])
    check("tap on a point opens the radial menu", page.locator(".radial-menu--open .radial-menu__item").count() == 7)  # delete, use as bend guide, 4 edges, close
    at = page.evaluate("() => { const m = document.querySelector('.radial-menu'); return [parseFloat(m.style.left), parseFloat(m.style.top)]; }")
    check("the radial menu is centred on the point, without a second ring",
          abs(at[0] - s["x"]) < 0.5 and abs(at[1] - s["y"]) < 0.5 and page.locator(".radial-menu__hub").count() == 0, f"{at} vs {s}")
    page.wait_for_timeout(200)
    shot("04_radial_menu.png")
    page.click('.radial-menu__item[data-edge="left"]')
    check("the menu moves the point to the left edge", counts(page) == [1, 2, 2, 3], str(counts(page)))
    page.wait_for_timeout(100)  # the toolbar re-renders on the next frame
    undo_title = page.get_attribute('[data-action="undo"]', "title")
    check("the undo tooltip names the action", undo_title == "Undo: move point to the left edge (Ctrl+Z)", undo_title)
    page.keyboard.press("Control+z")
    check("undo", counts(page) == [2, 2, 2, 2], str(counts(page)))
    page.wait_for_timeout(100)  # the toolbar re-renders on the next frame
    redo_title = page.get_attribute('[data-action="redo"]', "title")
    check("the redo tooltip names the action", redo_title == "Redo: move point to the left edge (Ctrl+Y)", redo_title)

    s = page.evaluate("() => CS.app.viewer.toScreen(CS.app.store.getState().points.right[1])")
    page.mouse.move(box["x"] + s["x"], box["y"] + s["y"])
    page.mouse.down()
    page.mouse.move(box["x"] + s["x"] + 30, box["y"] + s["y"] + 30, steps=4)
    check("loupe while dragging", page.locator(".loupe--visible").count() == 1)
    tz = page.locator(".trash-zone").bounding_box()
    page.mouse.move(tz["x"] + tz["width"] / 2, tz["y"] + tz["height"] / 2, steps=8)
    check("trash zone highlights", page.locator(".trash-zone--hover").count() == 1)
    shot("05_trash.png")
    page.mouse.up()
    check("a point dropped on the trash is deleted", counts(page) == [2, 1, 2, 2], str(counts(page)))
    page.wait_for_timeout(100)  # the toolbar re-renders on the next frame
    undo_title = page.get_attribute('[data-action="undo"]', "title")
    check("a trash drop is undone as a delete", undo_title == "Undo: delete point (right) (Ctrl+Z)", undo_title)
    check("loupe and trash hidden after the drop", page.locator(".loupe--visible, .trash-zone--visible").count() == 0)
    page.keyboard.press("Control+z")
    check("one undo per drag", counts(page) == [2, 2, 2, 2], str(counts(page)))

    s = page.evaluate("() => CS.app.viewer.toScreen(CS.picker.derive(CS.app.store.getState()).corners.TL)")
    page.mouse.move(box["x"] + s["x"], box["y"] + s["y"])
    page.mouse.down()
    page.mouse.move(box["x"] + s["x"] - 25, box["y"] + s["y"] - 15, steps=5)
    page.mouse.up()
    dist = page.evaluate("() => CS.picker.derive(CS.app.store.getState()).pinDistance.TL")
    check("a dragged corner is pinned, with its distance", bool(dist) and dist > 5, f"{dist:.1f} px" if dist else "")
    page.click('[data-tab-button="info"]')
    page.wait_for_timeout(100)
    check("the info panel shows the offset", page.locator(".info-panel__offset").count() == 1)

    # arrow-key nudges of one point are one undo step (held key or quick taps)
    past = lambda: page.evaluate("() => CS.app.store.history.pastLabels.length")  # noqa: E731
    sp = page.evaluate("() => CS.app.viewer.toScreen(CS.app.store.getState().points.bottom[0])")
    page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])  # select it (opens its menu)
    page.keyboard.press("Escape")
    page.evaluate("() => { const p = CS.app.store.getState().points.bottom[0]; CS.app.store.dispatch({ type: 'select', selection: { kind: 'point', edge: 'bottom', id: p.id } }); }")
    n0, x0 = past(), page.evaluate("() => CS.app.store.getState().points.bottom[0].x")
    for _ in range(12):
        page.keyboard.press("ArrowRight")
    x1 = page.evaluate("() => CS.app.store.getState().points.bottom[0].x")
    check("12 arrow presses move the point 12 px in one undo step", abs(x1 - x0 - 12) < 1e-6 and past() == n0 + 1,
          f"{x1 - x0:.1f} px, {past() - n0} steps")
    check("the step is labelled as a nudge", page.get_attribute('[data-action="undo"]', "title") == "Undo: nudge point (bottom) (Ctrl+Z)",
          page.get_attribute('[data-action="undo"]', "title") or "")
    page.keyboard.press("Control+z")
    check("one undo reverts the whole nudge", page.evaluate("() => CS.app.store.getState().points.bottom[0].x") == x0)
    page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])  # its menu again
    opened = page.locator(".radial-menu--open").count() == 1
    page.keyboard.press("ArrowLeft")
    check("an arrow-key nudge closes the point's menu", opened and page.locator(".radial-menu--open").count() == 0
          and page.evaluate("() => CS.app.store.getState().points.bottom[0].x") == x0 - 1)
    page.keyboard.press("Control+z")

    # the undo ▾ list jumps several steps, or back to the start
    n = past()
    total = n + page.evaluate("() => CS.app.store.history.futureLabels.length")  # the undone nudge can be redone too
    page.click('[data-history="undo"] [data-role="toggle"]')
    n_opts, n_icons = icons('[aria-label="Undo history"]')
    check("every step of the undo list has an icon", n_opts == n_icons + (n > 25) > 3, f"{n_icons} of {n_opts}")
    shot("06_undo_list.png")
    page.click('.combo-button__menu:not([hidden]) [data-value="3"]')
    check("the undo list jumps 3 steps at once", past() == n - 3, f"{n} -> {past()}")
    page.click('[data-history="redo"] [data-role="toggle"]')
    page.click('.combo-button__menu:not([hidden]) [data-value="all"]')
    check("Redo all restores them", past() == total, f"{past()} of {total}")
    page.click('[data-history="undo"] [data-role="toggle"]')
    page.click('.combo-button__menu:not([hidden]) [data-value="all"]')
    check("Back to the start undoes everything", past() == 0 and counts(page) == [0, 0, 0, 0], str(counts(page)))
    page.click('[data-history="redo"] [data-role="toggle"]')
    page.click('.combo-button__menu:not([hidden]) [data-value="all"]')
    check("and Redo all brings everything back", past() == total, f"{past()} of {total}")
    shot("06_pinned.png")

    page.keyboard.press("l")
    check("line mode toggles", page.evaluate("() => CS.app.store.getState().lineMode") == "segments")
    page.keyboard.press("l")

    # the eye hides points and lines (e.g. to see the photo or the layers alone); editing pauses
    pts = lambda: page.evaluate("() => Object.values(CS.app.store.getState().points).flat().length")  # noqa: E731
    n0 = pts()
    page.click('[data-action="picks-toggle"]')
    settle(page, '[data-role="hidden-badge"]:not([hidden])')
    check("the eye hides points and lines, and the edges panel", page.evaluate("() => CS.app.store.getState().showPicks") is False
          and page.locator('[data-role="hidden-badge"]:not([hidden])').count() == 1 and page.locator(".edge-panel").is_hidden())
    shot("06b_hidden.png")
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    check("no invisible points are added while hidden", pts() == n0, f"{n0} -> {pts()}")
    page.keyboard.press("h")
    settle(page, '[data-role="hidden-badge"][hidden]', state="attached")
    check("H shows them again", page.evaluate("() => CS.app.store.getState().showPicks") is True
          and page.locator('[data-role="hidden-badge"]:not([hidden])').count() == 0 and page.locator(".edge-panel").is_visible())

    # the eye's ▾ (plan 11): edge points, edge lines, bend guides and bend curves on their own
    show = lambda: page.evaluate("() => CS.app.store.getState().show")  # noqa: E731
    menu = '.combo-button__menu[data-combo="show"]'
    # a click on the photo while a ▾ list is open only closes it; the next one places a point
    n0 = pts()
    page.click('[data-combo="show"] [data-role="toggle"]')
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    check("a click on the photo closes an open ▾ list and places nothing",
          page.locator(f"{menu}[hidden]").count() == 1 and pts() == n0, f"{n0} -> {pts()}")
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    check("the next click places a point again", pts() == n0 + 1, f"{n0} -> {pts()}")
    page.keyboard.press("Control+z")
    page.click('[data-combo="show"] [data-role="toggle"]')
    check("the eye's ▾ lists 6 groups, all on", page.locator(f'{menu} [role="menuitemcheckbox"][aria-checked="true"]').count() == 6)
    page.click(f'{menu} [data-value="lines"]')
    check("switching an entry keeps the list's icons", page.locator(f"{menu} [data-value] svg.menu-icon").count() == 6)
    check("unticking Edge lines hides them, the list stays open",
          show()["lines"] is False and page.locator(f"{menu}:not([hidden])").count() == 1
          and page.locator(f'{menu} [data-value="lines"][aria-checked="false"]').count() == 1)
    shot("06c_no_lines.png")
    page.keyboard.press("Escape")
    check("a filtered view shows the eye with a dashed strike", page.locator('[data-combo="show"].combo-button--filtered').count() == 1
          and page.locator('[data-combo="show"] .toolbar__icon--partial').is_visible()
          and page.locator('[data-combo="show"] .toolbar__icon--shown').is_hidden())
    shot("06d_filtered_eye.png")
    page.keyboard.press("h")
    page.keyboard.press("h")
    check("H off and on keeps the choice", show()["lines"] is False and page.evaluate("() => CS.app.store.getState().showPicks") is True)
    page.keyboard.press("h")
    page.click('[data-combo="show"] [data-role="toggle"]')
    page.click(f'{menu} [data-value="lines"]')
    page.keyboard.press("Escape")
    check("ticking an entry while all is hidden shows all again", show()["lines"] is True
          and page.evaluate("() => CS.app.store.getState().showPicks") is True
          and page.locator('[data-combo="show"].combo-button--filtered').count() == 0)
    page.click('[data-combo="show"] [data-role="toggle"]')
    page.click(f'{menu} [data-value="points"]')
    page.keyboard.press("Escape")
    n0 = pts()
    sp = page.evaluate("() => CS.app.viewer.toScreen(CS.app.store.getState().points.top[0])")
    page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
    page.wait_for_timeout(300)
    added = page.evaluate("() => Object.values(CS.app.store.getState().points).flat().reduce((a, b) => (b.id > a.id ? b : a))")
    add_kind = lambda: page.locator('[data-combo="place"] [data-role="main"]').inner_text()  # noqa: E731
    check("unticking Edge points switches the edges panel's Add to Bend guide", "Bend guide" in add_kind()
          and page.locator('[data-combo="place"].edge-panel__combo--guide').count() == 1, add_kind())
    check("a hidden point cannot be grabbed; with only the guides shown, the click adds a bend guide",
          page.locator(".radial-menu--open").count() == 0 and pts() == n0 + 1 and added.get("sample") is True
          and show()["points"] is False, f"{n0} -> {pts()}, {added}, {show()}")
    page.keyboard.press("Control+z")
    page.click('[data-combo="show"] [data-role="toggle"]')
    page.click(f'{menu} [data-value="guides"]')
    page.keyboard.press("Escape")
    page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
    page.wait_for_timeout(300)
    added = page.evaluate("() => Object.values(CS.app.store.getState().points).flat().reduce((a, b) => (b.id > a.id ? b : a))")
    check("unticking Bend guides switches Add back to Edge point", "Edge point" in add_kind(), add_kind())
    check("with both hidden, the click adds a point of the edge and shows the edge points again",
          pts() == n0 + 1 and not added.get("sample") and show()["points"] is True and show()["guides"] is False, f"{added}, {show()}")
    page.keyboard.press("Control+z")
    page.click('[data-combo="show"] [data-role="toggle"]')
    page.click(f'{menu} [data-value="guides"]')
    page.keyboard.press("Escape")
    page.click('[data-combo="place"] [data-role="main"]')
    check("the edges panel's Add cycles to Bend guide, the edge points stay shown",
          page.evaluate("() => CS.app.store.getState().place") == "guide" and show()["points"] is True, add_kind())
    shot("06e_add_guide.png")
    n0 = pts()
    page.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    page.wait_for_timeout(300)
    added = page.evaluate("() => Object.values(CS.app.store.getState().points).flat().reduce((a, b) => (b.id > a.id ? b : a))")
    check("then a click adds a bend guide", pts() == n0 + 1 and added.get("sample") is True, str(added))
    page.keyboard.press("Control+z")
    for _ in range(3):  # guide → corner → arc guide → edge point
        page.keyboard.press("b")
    try:  # the label follows on the next frame
        page.wait_for_function("() => document.querySelector('[data-combo=\"place\"] [data-role=\"main\"]').innerText.includes('Edge point')", timeout=2000)
    except PlaywrightTimeout:
        pass  # the check below reports it
    check("B cycles through all four kinds back to Edge point", page.evaluate("() => CS.app.store.getState().place") == "point" and "Edge point" in add_kind(), add_kind())

    page.click('[data-tab-button="layers"]')
    page.wait_for_selector('[data-layer="edges"]', timeout=10000)
    check("the photo is the first layer, on and opaque", page.locator("[data-layer]").first.get_attribute("data-layer") == "photo"
          and page.is_checked('[data-layer="photo"]') and page.input_value('[data-layer-opacity="photo"]') == "1")
    check("layers are grouped", page.locator(".layer-panel__group").all_text_contents() == ["Signals", "Outline", "Adjustments", "Masks"],
          str(page.locator(".layer-panel__group").all_text_contents()))
    page.check('[data-layer="edges"]')
    page.wait_for_function("() => document.querySelector('.layer-panel__row--on:has([data-layer=\"edges\"]):not(.layer-panel__row--loading)')", timeout=30000)
    page.fill('[data-layer-opacity="edges"]', "0.9")
    page.fill('[data-layer-opacity="photo"]', "0.3")
    check("the photo can be dimmed", page.evaluate("() => CS.app.store.getState().layers.photo.opacity") == 0.3)
    page.check('[data-layer="candidates"]')
    page.wait_for_timeout(1500)
    check("two layers enabled (and the photo)", page.locator(".layer-panel__row--on").count() == 3)
    title = page.get_attribute(".layer-panel__legend-item", "title") or ""
    check("the candidate legend has a heading and explains each row", page.locator(".layer-panel__heading").inner_text() == "Candidate outlines"
          and "score" in title and "from " in title, title.replace("\n", " | "))
    shot("07_layers.png")
    # a layer of a step on the rectified card (plan 27), drawn back onto the photo
    page.check('[data-layer="border snap"]')
    page.wait_for_function("() => document.querySelector('.layer-panel__row--on:has([data-layer=\"border snap\"]):not(.layer-panel__row--loading)')", timeout=30000)
    check("the border snap layer loads", page.is_checked('[data-layer="border snap"]') and page.locator(".toast--error").count() == 0)
    page.uncheck('[data-layer="border snap"]')
    page.uncheck('[data-layer="edges"]')
    page.uncheck('[data-layer="candidates"]')
    page.fill('[data-layer-opacity="photo"]', "1")

    check("zoom factor shown at fit", page.locator(".minimap--fit .minimap__zoom").is_visible())
    check("no toolbar Fit button any more", page.locator('.toolbar [data-action="fit"]').count() == 0)
    page.click(".minimap__zoom")
    page.wait_for_timeout(100)
    label = page.locator(".minimap__zoom").inner_text()
    check("overview visible when zoomed in", page.locator(".minimap__canvas").is_visible(), label)
    v0 = page.evaluate("() => CS.app.viewer.getView()")
    mb = page.locator(".minimap__canvas").bounding_box()
    page.mouse.click(mb["x"] + 5, mb["y"] + 5)
    v1 = page.evaluate("() => CS.app.viewer.getView()")
    check("clicking the overview pans", (v0["tx"], v0["ty"]) != (v1["tx"], v1["ty"]))
    shot("08_zoomed.png")
    page.click(".minimap__fit")
    page.wait_for_timeout(100)
    check("the fit button next to the zoom factor fits the image", page.locator(".minimap--fit").count() == 1
          and page.is_disabled(".minimap__fit"))

    with page.expect_download() as dl:
        page.click('[data-combo="export"] [data-role="main"]')
    check("PNG export (Save: PNG)", dl.value.suggested_filename.endswith("_card.png"), dl.value.suggested_filename)
    dpi = png_dpi(Path(dl.value.path()))
    native = page.evaluate("() => CS.warp.nativeWidth(CS.picker.derive(CS.app.store.getState()).quad)")  # a corner was pinned since
    check("the PNG records its print resolution (pHYs)", dpi is not None and abs(dpi - native * 25.4 / 63) < 0.5,
          f"{dpi:.1f} dpi" if dpi else "missing")
    with page.expect_download() as dl:
        page.click('[data-combo="export"] [data-role="toggle"]')
        page.click('.combo-button__menu[data-combo="export"] [data-value="json"]')
    rec = json.loads(Path(dl.value.path()).read_text())
    check("JSON export (from the list)", rec["quad"] and len(rec["quad"]) == 4 and rec["orientation"] == "pipeline" and "TL" in rec["pinned"],
          dl.value.suggested_filename)
    with page.expect_download() as dl:
        page.click('[data-combo="export"] [data-role="main"]')
    check("the split button now saves JSON", dl.value.suggested_filename.endswith(".json")
          and "JSON" in (page.text_content('[data-combo="export"] [data-role="main"]') or ""), dl.value.suggested_filename)
    page.click('[data-combo="annotate"] [data-role="toggle"]')
    shot("06a_annotate_menu.png")
    page.click('.combo-button__menu[data-combo="annotate"] [data-value="note"]')
    page.wait_for_selector("dialog[open] .dialog__input", timeout=5000)
    page.fill("dialog .dialog__input", "corner hidden")
    shot("06b_annotate_note.png")
    page.press("dialog .dialog__input", "Enter")
    page.wait_for_selector(".toast--ok", timeout=5000)
    row = [json.loads(line) for line in ann.read_text().splitlines() if image in line][-1]
    check("save writes the annotation with points and the note", row["checked_by"] == "manual (web picker)"
          and sum(map(len, row["points"].values())) == 8 and row["note"] == "corner hidden", str(row.get("note")))
    before = ann.read_text()
    page.click('[data-combo="annotate"] [data-role="main"]')
    for _ in range(50):  # the first toast may still be shown: wait for the file instead
        if ann.read_text() != before:
            break
        page.wait_for_timeout(100)
    row = [json.loads(line) for line in ann.read_text().splitlines() if image in line][-1]
    check("Annotate without the dialog keeps the saved note", row["note"] == "corner hidden", str(row.get("note")))

    page.goto(f"{base}/picker.html?image={image}")
    page.wait_for_selector("dialog[open]", timeout=15000)
    labels = page.locator("dialog .dialog__button").all_inner_texts()
    check("reload offers the saved picks once (autosave identical)", len(labels) == 2, " | ".join(labels))
    page.click("dialog .dialog__button--primary")
    page.wait_for_timeout(200)
    check("restored picks keep the pinned corner", page.evaluate("() => !!CS.app.store.getState().pinned.TL"))

    # Continue in: a picture of the backend goes into the library as the PNG that the page has
    text, kept = keep_in_library(page)
    stem = Path(image).stem
    check("continue in: the straightened card, kept with its photo", text.startswith("The straightened card") and [(k["name"], k["source"]) for k in kept] == [(f"{stem}_card.png", f"{stem}.png")], f"{text} {kept}")
    page.reload()
    page.wait_for_selector("dialog[open]", timeout=15000)
    labels = page.locator("dialog .dialog__button").all_inner_texts()
    check("continue in: the kept points are not offered twice", len(labels) == 2, " | ".join(labels))
    page.goto(f"{base}/picker.html?item={kept[0]['id']}")
    page.wait_for_function("() => CS.app.store.getState().image && (CS.app.store.getState().pinned.TL || document.querySelector('dialog[open]'))", timeout=15000)
    check("the kept card opens as its photo with its points", page.evaluate("() => [CS.app.store.getState().image.name, !!CS.app.store.getState().pinned.TL]") == [f"{stem}.png", True])
    page.close()


def upload_mode(browser, base: str, image: Path) -> None:
    """A picture opened from disk while the backend runs is uploaded and detected on the server."""
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    watch(page)
    page.goto(base + "/picker.html")
    page.wait_for_selector(".backend-group--connected", timeout=10000)
    page.set_input_files('[data-role="file"]', str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    page.wait_for_timeout(300)
    if page.locator("dialog[open]").count():
        page.click("dialog .dialog__button:has-text('Start fresh')")
    page.wait_for_function("() => { const s = CS.app.store.getState(); return s.image.path && s.hint && (s.hint.quad || s.hint.error); }",
                           timeout=90000)
    img = page.evaluate("() => CS.app.store.getState().image")
    check("an opened picture is uploaded and detected", img["uploaded"] == "temporary" and img["source"] == "file"
          and page.evaluate("() => !!CS.app.store.getState().hint.quad"), img["path"])
    page.click('[data-combo="adopt"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="adopt"] [data-value="corners"]')
    check("Adopt works for an uploaded picture", counts(page) == [2, 2, 2, 2], str(counts(page)))
    page.click('[data-tab-button="layers"]')
    page.wait_for_selector('[data-layer="edges"]', timeout=10000)
    check("debug layers for an uploaded picture", page.locator("[data-layer]").count() >= 3)
    page.click('[data-combo="annotate"] [data-role="main"]')
    page.wait_for_selector(".toast--error", timeout=5000)
    check("Annotate explains that temporary uploads are not kept", "--uploads" in (page.text_content(".toast--error") or ""))
    # the server path is added to the same image: the view must not jump back to fit
    page.evaluate("() => CS.app.viewer.zoomTo(3)")
    page.evaluate("() => { const s = CS.app.store.getState(); CS.app.store.dispatch({ type: 'setImagePath', path: s.image.path, uploaded: 'temporary' }); }")
    page.wait_for_timeout(100)
    scale = page.evaluate("() => CS.app.viewer.getView().scale")
    check("adding the server path keeps the view", abs(scale - 3) < 1e-6, f"scale {scale}")

    # points handed over from a static page land in this origin's autosave
    sha = "ab" * 32
    transfer = json.dumps({"sha256": sha, "name": "x.jpg", "picks": {"points": {"top": [[1, 2], [3, 4]]}, "pinned": {}}})
    page.goto(base + "/?handover#transfer=" + urllib.parse.quote(transfer))  # a new load, like coming from a static page
    page.wait_for_timeout(300)
    stored = page.evaluate(f"() => JSON.parse(localStorage.getItem('cs-picker:{sha}') || 'null')")
    check("handed-over points are stored for the picture", bool(stored) and stored["points"]["top"] == [[1, 2], [3, 4]]
          and page.evaluate("() => location.hash") == "", str(stored))
    page.close()


def static_mode(browser, image: Path, truth, tmp: Path, shots: Path | None) -> None:
    ctx = browser.new_context(viewport={"width": 1300, "height": 850}, accept_downloads=True)
    page = ctx.new_page()
    watch(page, expect_network_errors=True)  # static mode: /api/ping answers 404, then the default backend address is probed
    page.goto(static_url + "picker.html")
    settle(page, ".backend-group--static")
    # a build with the browser bundle (scripts/build_offline.py) detects in the browser: tests/e2e/e2e_detect.py
    browser_detection = (web_root() / "offline.json").exists()
    if browser_detection:
        page.wait_for_function("() => CS.app.det.browserAvailable", timeout=10000)
    label = page.text_content(".backend-group__label") or ""
    check("static: the chip says no backend" + (" (detection in the browser)" if browser_detection else ""),
          page.locator(".backend-group--static").count() == 1 and label.startswith("in browser" if browser_detection else "static"), label)
    hidden = page.evaluate("""() => ['hint-toggle'].map(a => document.querySelector(`[data-action="${a}"]`).hidden)
        .concat(['[data-combo="annotate"]', '[data-combo="adopt"]', '[data-role="images"]'].map(q => document.querySelector(q).hidden))""")
    check("backend buttons and the image list are hidden" + (" (Hint and Adopt stay: detection in the browser)" if browser_detection else ""),
          hidden == ([False, True, False, True] if browser_detection else [True] * 4), str(hidden))
    check("the Layers tab is shown (photo and lines)", page.locator('[data-tab-button="layers"]').is_visible())
    page.set_input_files('[data-role="file"]', str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    if page.locator("dialog[open]").count():
        page.click("dialog .dialog__button:has-text('Start fresh')")
    info = page.evaluate("() => CS.app.store.getState().image")
    check("image loads from a file", info["orientation"] == "browser", f'{info["width"]}x{info["height"]}')
    place(page, truth)
    check("corners from 8 clicks (static)", quad(page) is not None)
    page.click('[data-tab-button="layers"]')
    settle(page, '[data-layer-opacity="photo"]')
    page.fill('[data-layer-opacity="photo"]', "0.3")
    page.fill('[data-line-scale]', "2.5")
    check("static: the Layers tab dims the photo and widens the lines", page.evaluate("() => CS.app.store.getState().layers.photo.opacity") == 0.3
          and page.evaluate("() => CS.app.store.getState().lineScale") == 2.5
          and page.text_content('[data-role="line-scale-value"]') == "2.5×"
          and ("Hint" if browser_detection else "backend") in (page.text_content(".layer-panel") or ""))
    if shots:
        page.screenshot(path=str(shots / "10b_static_layers.png"))
    page.click('[data-action="line-scale-reset"]')
    check("↺ sets the lines back to 1×", page.evaluate("() => CS.app.store.getState().lineScale") == 1
          and page.input_value('[data-line-scale]') == "1")
    page.fill('[data-layer-opacity="photo"]', "1")
    page.click('[data-tab-button="output"]')
    page.click('[data-action="bridge-check"]')
    page.wait_for_selector("dialog[open]", timeout=5000)
    title = page.text_content("dialog[open] .dialog__title") or ""
    check("the static note explains itself", title in ("No backend", "A backend is running"), title)
    page.keyboard.press("Escape")
    with page.expect_download() as dl:
        page.click('[data-combo="export"] [data-role="main"]')
    out = tmp / "file_card.png"
    dl.value.save_as(out)
    check("PNG export (static)", out.stat().st_size > 10_000, f"{out.stat().st_size} bytes")
    if shots:
        page.screenshot(path=str(shots / "10_static_mode.png"))
    renamed = tmp / ("renamed_copy" + image.suffix)
    shutil.copy(image, renamed)
    page.wait_for_timeout(600)  # autosave
    page.reload()
    page.set_input_files('[data-role="file"]', str(renamed))
    page.wait_for_selector("dialog[open]", timeout=5000)
    check("restore offered for the same content under another name", True,
          page.locator("dialog .dialog__button--primary").inner_text())
    page.click("dialog .dialog__button--primary")
    try:
        page.wait_for_function("() => Object.values(CS.app.store.getState().points).flat().length === 8", timeout=3000)
    except Exception:
        pass
    n = page.evaluate("() => Object.values(CS.app.store.getState().points).flat().length")
    check("8 points restored", n == 8, str(n))
    import_picks(page, image, tmp)
    # another picture opened within the autosave delay (400 ms): the last edit is kept, the other picture's autosave too
    kept = page.evaluate("""async () => {
        const { store, openFile } = CS.app;
        const wait = (ms) => new Promise((r) => setTimeout(r, ms));
        const picture = async (name, color) => {
          const c = Object.assign(document.createElement('canvas'), { width: 63, height: 88 });
          const g = c.getContext('2d'); g.fillStyle = color; g.fillRect(0, 0, 63, 88);
          return new File([await new Promise((r) => c.toBlob(r, 'image/png'))], name, { type: 'image/png' });
        };
        const a = await picture('a.png', 'red'), b = await picture('b.png', 'blue');
        await openFile(b, { offerRestore: false });
        store.dispatch({ type: 'addPoint', x: 5, y: 5, edge: 'top' });
        await wait(600);
        await openFile(a, { offerRestore: false });
        store.dispatch({ type: 'addPoint', x: 9, y: 9, edge: 'top' });
        await openFile(b, { offerRestore: false });
        await wait(600);
        const saved = Object.keys(localStorage).filter((k) => k.startsWith('cs-picker:')).map((k) => JSON.parse(localStorage[k]));
        return ['a.png', 'b.png'].map((n) => saved.filter((x) => x.name === n).map((x) => CS.storage.countPoints(x)));
    }""")
    check("switching pictures quickly keeps both autosaves", kept == [[1], [1]], str(kept))
    ctx.close()


def import_picks(page, image: Path, tmp: Path) -> None:
    """Restore points from a Save: JSON file: drop it, replace or add, warn for another image."""
    npts = lambda: page.evaluate("() => Object.values(CS.app.store.getState().points).flat().length")  # noqa: E731
    with page.expect_download() as dl:
        page.click('[data-combo="export"] [data-role="toggle"]')
        page.click('.combo-button__menu[data-combo="export"] [data-value="json"]')
    saved = tmp / "picks.json"
    dl.value.save_as(saved)
    text = saved.read_text()
    drop = """([text, name]) => { const dt = new DataTransfer(); dt.items.add(new File([text], name, { type: 'application/json' }));
        document.querySelector('[data-role="viewer"]').dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true })); }"""
    page.evaluate(drop, [text, "picks.json"])
    page.wait_for_selector("dialog[open]", timeout=5000)
    labels = page.locator("dialog .dialog__button").all_inner_texts()
    check("dropping a JSON on a picked image asks to replace or add", labels == ["Replace", "Add", "Cancel"]
          and page.locator("dialog .dialog__warning").count() == 0, " | ".join(labels))
    page.click("dialog .dialog__button:has-text('Add')")
    wait_points(page, 16)
    check("Add appends the imported points", npts() == 16, str(npts()))
    check("the import is one undo step", page.get_attribute('[data-action="undo"]', "title") == "Undo: add imported points (Ctrl+Z)",
          page.get_attribute('[data-action="undo"]', "title") or "")
    page.keyboard.press("Control+z")
    page.evaluate("() => CS.app.store.dispatch({ type: 'clearPoints' })")
    page.evaluate(drop, [text, "picks.json"])
    page.wait_for_function("() => Object.values(CS.app.store.getState().points).flat().length === 8", timeout=3000)
    check("without points and for the same image it imports straight away", page.locator("dialog[open]").count() == 0)

    other = json.loads(text)
    other["sha256"] = "0" * 64
    other["size"] = [10, 20]
    page.evaluate(drop, [json.dumps(other), "other.json"])
    page.wait_for_selector("dialog[open]", timeout=5000)
    warn = page.locator("dialog .dialog__warning").all_inner_texts()
    check("a JSON of another image is flagged (hash and size)", len(warn) == 2 and "different picture" in warn[0] and "10 × 20" in warn[1],
          " / ".join(warn))
    page.click("dialog .dialog__button:has-text('Replace')")
    wait_points(page, 8)
    check("Replace swaps the points", npts() == 8, str(npts()))

    ref = tmp / "annotations.jsonl"
    name = page.evaluate("() => CS.app.store.getState().image.name")  # the copy opened under another name above
    ref.write_text("# reference corners\n" + json.dumps({"path": f"examples/{name}", "quad": other["quad"]}) + "\n")
    page.evaluate("() => CS.app.store.dispatch({ type: 'clearPoints' })")
    page.set_input_files('[data-role="file"]', str(ref))
    page.wait_for_selector("dialog[open]", timeout=5000)
    msg = page.text_content("dialog .dialog__message") or ""
    check("an annotations.jsonl row (quad only) is matched by name", "four corners" in msg
          and "file name only" in (page.text_content("dialog .dialog__warning") or ""), msg)
    page.click("dialog .dialog__button--primary")
    wait_points(page, 8)
    q = quad(page)
    check("its quad comes back as 2 points per edge", npts() == 8 and q is not None and maxdist(q, [tuple(c) for c in other["quad"]]) < 0.05,
          f"{maxdist(q, [tuple(c) for c in other['quad']]):.3f} px" if q else "no quad")

    page.reload()
    page.set_input_files('[data-role="file"]', [str(image), str(saved)])
    page.wait_for_function("() => Object.values(CS.app.store.getState().points).flat().length === 8", timeout=10000)
    check("image and JSON opened together: no restore question, points imported", page.locator("dialog[open]").count() == 0)


def corner_kinds(browser, image: Path, truth, shots: Path | None) -> None:
    """Plan 12: Add: Corner pins corners by clicking, Add: Arc guide places arc guides; the panel follows the kind."""
    ctx = browser.new_context(viewport={"width": 1300, "height": 850})
    page = ctx.new_page()
    watch(page, expect_network_errors=True)  # static mode: /api/ping answers 404, then the default backend address is probed
    page.goto(static_url + "picker.html")
    page.evaluate("() => localStorage.clear()")
    page.set_input_files('[data-role="file"]', str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    if page.locator("dialog[open]").count():
        page.click("dialog .dialog__button:has-text('Start fresh')")
    page.wait_for_timeout(200)
    box = page.locator(".viewer__canvas").bounding_box()
    state = lambda expr: page.evaluate(f"() => {{ const s = CS.app.store.getState(); return {expr}; }}")  # noqa: E731

    def click_at(x, y):
        sp = page.evaluate("([x, y]) => CS.app.viewer.toScreen({x, y})", [x, y])
        page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
        page.wait_for_timeout(60)

    def choose(kind):
        page.click('[data-combo="place"] [data-role="toggle"]')
        page.click(f'.combo-button__menu[data-combo="place"] [data-value="{kind}"]')
        page.wait_for_timeout(100)

    labels = lambda: page.locator('.edge-panel [data-action="slot"] [data-role="label"]').all_inner_texts()  # noqa: E731
    slot_counts = lambda: page.locator('.edge-panel [data-action="slot"] [data-role="count"]').all_inner_texts()  # noqa: E731
    first = page.evaluate("() => document.querySelector('.edge-panel').children[1].dataset.combo")
    check("the edges panel starts with Add", first == "place", str(first))
    # per slot: the edges whose colour is a stripe on their own side, and the number of border colours
    stripes = lambda: page.evaluate("""() => {
        const root = getComputedStyle(document.documentElement), probe = document.body.appendChild(document.createElement('i'));
        const rgb = (e) => { probe.style.color = root.getPropertyValue(`--edge-${e}`); return getComputedStyle(probe).color; };
        const at = { top: '0px 3px', right: '-4px 0px', bottom: '0px -3px', left: '4px 0px' };
        const out = [...document.querySelectorAll('.edge-panel [data-action="slot"]')].map((b) => {
            const c = getComputedStyle(b), own = Object.keys(at).filter((e) => c.boxShadow.includes(`${rgb(e)} ${at[e]} 0px 0px inset`));
            const drawn = c.boxShadow.split('inset').length - 1;
            return `${own.join('+')}/${drawn} ${new Set([c.borderLeftColor, c.borderTopColor, c.borderRightColor, c.borderBottomColor]).size}`; });
        probe.remove();
        return out; }""")  # noqa: E731
    check("Edge point: the slots are the edges", labels() == ["Top", "Right", "Bottom", "Left"], str(labels()))
    check("each edge button has its colour on the side it names", stripes() == ["top/1 1", "right/1 1", "bottom/1 1", "left/1 1"], str(stripes()))

    choose("corner")
    check("Corner: the slots become the corners with 0 counts", labels() == ["Top left", "Top right", "Bottom right", "Bottom left"]
          and slot_counts() == ["0"] * 4 and page.locator('.edge-panel [data-corner="TL"].edge-panel__button--active').count() == 1,
          f"{labels()} {slot_counts()}")
    check("each corner button has the colours of its two edges on their sides",
          stripes() == ["top+left/2 1", "top+right/2 1", "right+bottom/2 1", "bottom+left/2 1"], str(stripes()))
    for x, y in truth:
        click_at(x, y)
    pinned = page.evaluate("() => CS.picker.CORNERS.map(c => CS.app.store.getState().pinned[c])")
    q = quad(page)
    check("4 clicks pin the 4 corners in order and give the quad without edge points",
          all(pinned) and q is not None and maxdist(q, truth) < 0.5 and sum(counts(page)) == 0 and slot_counts() == ["1"] * 4,
          f"{pinned} {slot_counts()}")
    click_at((truth[0][0] + truth[2][0]) / 2, (truth[0][1] + truth[2][1]) / 2)
    q2 = quad(page)
    hint = page.text_content(".status-bar") or ""
    check("a 5th click adds nothing and the status bar says why", q2 is not None and maxdist(q, q2) < 1e-9 and "pinned already" in hint, hint)
    page.click('.edge-panel [data-corner="TR"]')
    check("a corner button makes that corner active", state("s.activeCorner") == "TR")
    page.keyboard.press("4")
    check("4 chooses the bottom-left corner in a corner kind", state("s.activeCorner") == "BL")

    # arc guides: a point on each rounded corner, about r·(√2 − 1)·(1/√2) inside the sharp corner along each axis
    choose("arc")
    check("Arc guide: the corner slots count the arc guides; the active corner stays", slot_counts() == ["0"] * 4
          and state("s.activeCorner") == "BL", f"{slot_counts()} {state('s.activeCorner')}")
    page.keyboard.press("1")
    cx = sum(p[0] for p in truth) / 4
    cy = sum(p[1] for p in truth) / 4
    def arc_click(i, inward=7):
        x, y = truth[i]
        dx, dy = cx - x, cy - y
        n = math.hypot(dx, dy)
        click_at(x + inward * dx / n, y + inward * dy / n)

    def wait_state(expr):
        try:
            page.wait_for_function(f"() => {{ const s = CS.app.store.getState(); return {expr}; }}", timeout=3000)
            return True
        except PlaywrightTimeout:
            return False

    # Top left is active, the first click is at the top right: the position decides
    arc_click(1)
    check("an arc guide goes to the corner nearest to the click, not to the active one",
          wait_state("s.arcs.TR && !s.arcs.TL && s.activeCorner === 'BR'"), f"{state('s.arcs')} {state('s.activeCorner')}")
    guide = state("s.arcs.TR")
    arc_click(1, inward=60)
    selected = wait_state("s.selected?.kind === 'arc' && s.selected.name === 'TR' && s.activeCorner === 'TR'")
    settle(page, ".status-bar:has-text('TR has its arc guide already')")
    check("a click near a corner with an arc guide selects that one and moves nothing", selected and state("s.arcs.TR") == guide
          and "TR has its arc guide already" in (page.text_content(".status-bar") or ""), str(state("s.selected")))
    for i in (0, 2, 3):
        arc_click(i)
    arcs = page.evaluate("() => CS.picker.CORNERS.filter(c => CS.app.store.getState().arcs[c]).length")
    page.click('[data-tab-button="info"]')
    settle(page, ".info-panel:has-text('arc r')")
    info = page.text_content(".info-panel") or ""
    ratio = state("CS.picker.deriveBend(s).radiusRatio")
    check("4 clicks add the 4 arc guides; the info panel shows the radius", arcs == 4 and "arc r ≈" in info and ratio, f"{arcs} {ratio}")
    page.click('[data-tab-button="output"]')
    want = str(round(100 * ratio / 0.047)) if ratio else "?"
    try:  # the output panel re-renders (debounced) when its tab opens
        page.wait_for_function(f"() => document.querySelector('[name=radius]').value === '{want}'", timeout=3000)
    except PlaywrightTimeout:
        pass  # the check below reports it
    radius = page.input_value('[name="radius"]')
    check("hand-placed arc guides set the default corner radius", radius == want, f"{radius} % vs {want} %")
    if shots:
        page.screenshot(path=str(shots / "12_arc_guides.png"))
    # drag the TL arc guide, then delete it from its menu
    a0 = state("s.arcs.TL")
    sp = page.evaluate("() => CS.app.viewer.toScreen(CS.app.store.getState().arcs.TL)")
    page.mouse.move(box["x"] + sp["x"], box["y"] + sp["y"])
    page.mouse.down()
    page.mouse.move(box["x"] + sp["x"] + 12, box["y"] + sp["y"] + 6, steps=6)
    page.mouse.up()
    page.wait_for_timeout(100)
    a1 = state("s.arcs.TL")
    check("an arc guide can be dragged (one undo step)", a1["x"] > a0["x"] and state("s.pinned.TL") is not None
          and page.evaluate("() => CS.app.store.history.undoLabel") == "move arc guide TL", f"{a0} -> {a1}")
    sp = page.evaluate("() => CS.app.viewer.toScreen(CS.app.store.getState().arcs.TL)")
    page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
    settle(page, ".radial-menu--open")
    page.click('.radial-menu [data-action="menu-delete-arc"]')
    page.wait_for_timeout(100)
    check("its menu deletes the arc guide", state("s.arcs.TL") is None and state("s.selected") is None)
    page.click('[data-combo="show"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="show"] [data-value="guides"]')
    page.keyboard.press("Escape")
    check("unticking Bend guides in Arc guide switches Add to Corner", state("s.place") == "corner", state("s.place"))
    ctx.close()


def edge_grid(browser, image: Path, truth, shots: Path | None) -> None:
    """Plan 18: the Edges tab shows 5 tiles of one side, switches sides, reads offsets, locates a spot,
    keeps a clicked readout and copies it."""
    ctx = browser.new_context(viewport={"width": 1300, "height": 850}, permissions=["clipboard-read", "clipboard-write"])
    page = ctx.new_page()
    watch(page, expect_network_errors=True)  # static mode, as corner_kinds
    page.goto(static_url + "picker.html")
    page.evaluate("() => localStorage.clear()")
    page.set_input_files('[data-role="file"]', str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    if page.locator("dialog[open]").count():
        page.click("dialog .dialog__button:has-text('Start fresh')")
    page.wait_for_timeout(200)
    page.click('.side-panel__tab[data-tab-button="edges"]')
    check("edges tab without points says what is missing", page.locator('.edge-grid-panel [data-role="empty"]').is_visible()
          and "2 points on every edge" in page.locator('.edge-grid-panel [data-role="empty"]').inner_text())
    place(page, truth)
    wait_points(page, 8)
    page.wait_for_function("() => CS.app.edgeGrid.tiles.length === 5", timeout=3000)
    captions = lambda: page.locator(".edge-grid-panel__caption").all_inner_texts()  # noqa: E731
    check("edges tab: 5 tiles of the top side", captions() == ["TL", "top 25% from left", "top 50% from left", "top 75% from left", "TR"], str(captions()))
    drawn = page.evaluate("""() => [...document.querySelectorAll('.edge-grid-panel__canvas')].map((c) => {
        const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
        let lit = 0; for (let k = 0; k < d.length; k += 4) if (d[k] + d[k + 1] + d[k + 2] > 60) lit++;
        return c.width > 100 && lit > d.length / 16; })""")
    check("edges tab: every tile is drawn", drawn == [True] * 5, str(drawn))
    size = page.locator('.edge-grid-panel [data-role="size"]').inner_text()
    width = page.evaluate("() => Number(document.querySelector('[name=\"width\"]').value)")
    check("edges tab: numbers in output px of the Output tab's width", size.startswith(f"card {width} "), f"{size} / {width}")
    if shots:
        page.locator(".side-panel").screenshot(path=str(shots / "edges-top.png"))
    page.click('.edge-grid-panel__side[data-side="right"]')
    check("edges tab: Right shows the right side's tiles", captions()[0] == "TR" and captions()[-1] == "BR"
          and page.locator('.edge-grid-panel__side[data-side="right"]').get_attribute("aria-pressed") == "true", str(captions()))
    tile = page.locator('.edge-grid-panel__tile[data-tile="2"] canvas')
    tile.hover()
    readout = page.locator('.edge-grid-panel [data-role="readout"]').inner_text()
    check("edges tab: the readout gives the distance from the outline", re.fullmatch(r"right 50% from top: (0|[+-]\d+) at (0|[+-]\d+)", readout) is not None, readout)
    tile.click()
    page.wait_for_timeout(100)
    clicked = page.locator('.edge-grid-panel [data-role="readout"]').inner_text()
    centre = page.evaluate("() => { const b = CS.app.viewer.getBox(); return CS.app.viewer.toImage({x: b.w / 2, y: b.h / 2}); }")
    mid = ((truth[1][0] + truth[2][0]) / 2, (truth[1][1] + truth[2][1]) / 2)
    scale = page.evaluate("() => CS.app.viewer.getView().scale")
    check("edges tab: a click on a tile zooms the photo to that spot", scale >= 4 and math.dist((centre["x"], centre["y"]), mid) < 15,
          f"scale {scale:.2f}, {math.dist((centre['x'], centre['y']), mid):.1f} px from the side's middle")
    readout_el = page.locator('.edge-grid-panel [data-role="readout"]')
    page.locator('.edge-grid-panel [data-action="edge-copy"]').hover()
    check("edges tab: a clicked readout stays when the pointer leaves the tiles",
          readout_el.inner_text() == clicked and "edge-grid-panel__readout--kept" in (readout_el.get_attribute("class") or ""), clicked)
    page.click('.edge-grid-panel [data-action="edge-copy"]')
    page.wait_for_timeout(100)
    clip = page.evaluate("() => navigator.clipboard.readText()")
    check("edges tab: Copy puts the clicked readout on the clipboard", clip == clicked, clip)
    page.locator('.edge-grid-panel__tile[data-tile="0"] canvas').hover(position={"x": 5, "y": 5})
    page.keyboard.press("c")
    page.wait_for_timeout(100)
    clip = page.evaluate("() => navigator.clipboard.readText()")
    check("edges tab: C copies the readout under the pointer", clip.startswith("TR: top ") and clip == readout_el.inner_text(), clip)
    page.set_viewport_size({"width": 1300, "height": 560})  # a small screen: the tiles scroll
    page.wait_for_timeout(200)
    page.evaluate("() => { const s = document.querySelector('.edge-grid-panel'); s.scrollTop = s.scrollHeight; }")
    page.wait_for_timeout(100)
    sec = page.locator(".edge-grid-panel").bounding_box()
    ro = readout_el.bounding_box()
    last = page.locator('.edge-grid-panel__tile[data-tile="4"] canvas').bounding_box()
    scrolled = page.evaluate("() => document.querySelector('.edge-grid-panel').scrollTop")
    check("edges tab: the readout stays in view while the tiles scroll", scrolled > 0 and ro["y"] >= sec["y"] - 1
          and ro["y"] + ro["height"] <= sec["y"] + sec["height"] and last["y"] + last["height"] <= sec["y"] + sec["height"] + 1,
          f"scrolled {scrolled}, readout at {ro['y'] - sec['y']:.0f} px in the section")
    if shots:
        page.locator(".side-panel").screenshot(path=str(shots / "edges-scrolled.png"))
    page.set_viewport_size({"width": 1300, "height": 850})
    page.wait_for_timeout(200)
    page.select_option('.edge-grid-panel [name="window"]', "80")
    check("edges tab: Window ±80 px widens the tiles", page.evaluate("() => CS.app.edgeGrid.tiles[1].n") == 160)
    before = page.evaluate("() => CS.app.edgeGrid.renders")
    page.evaluate("() => { const s = CS.app.store.getState(); const p = s.points.right[0]; CS.app.store.dispatch({ type: 'movePoint', edge: 'right', id: p.id, x: p.x + 3, y: p.y }); }")
    page.wait_for_timeout(400)
    after = page.evaluate("() => CS.app.edgeGrid.renders")
    check("edges tab: follows a moved point", after > before, f"{before} -> {after}")
    page.keyboard.press("p")  # hide the side panel
    page.wait_for_timeout(100)
    page.evaluate("() => { const s = CS.app.store.getState(); const p = s.points.right[0]; CS.app.store.dispatch({ type: 'movePoint', edge: 'right', id: p.id, x: p.x - 3, y: p.y }); }")
    page.wait_for_timeout(400)
    check("edges tab: no drawing while the side panel is hidden", page.evaluate("() => CS.app.edgeGrid.renders") == after)
    ctx.close()


def presets(browser, base: str, image: str, truth, shots: Path | None) -> None:
    """Plan 50: named presets with the settings of the detection and of the output. The points stay, the detection
    runs again once, and Undo is in the message. The window itself is checked with the gallery."""
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    watch(page)
    runs: list[str] = []
    page.on("request", lambda q: runs.append(q.url) if q.url.split("?")[0].endswith("/api/detect") else None)
    # the message with Undo goes after 10 s; a detection can take longer here, while other checks run
    page.add_init_script("const later = window.setTimeout; window.setTimeout = (run, ms, ...rest) => later(run, ms === 10000 ? 120000 : ms, ...rest);")
    page.goto(f"{base}/picker.html?image={image}")
    page.wait_for_selector(".backend-group--connected", timeout=10000)
    page.wait_for_function("() => { const h = CS.app.store.getState().hint; return h && h.quad; }", timeout=60000)
    if page.locator("dialog[open]").count():
        page.click("dialog .dialog__button:has-text('Start fresh')")
    place(page, truth)
    wait_points(page, 8)
    window = page.locator("dialog[open] .presets")
    row = lambda name: window.locator(".presets__row", has=page.locator(".presets__name", has_text=name))  # noqa: E731
    now = """() => { const s = CS.app.store.getState(), v = (n) => document.querySelector(`.preview-panel [name="${n}"]`);
        return [CS.app.det.lookForCards, CS.app.det.official, s.cards.look, s.detect.official, v('resolution').value, v('width').value, v('margin').value, v('radius').value, v('transparent').checked, v('fill').checked, s.lineMode, s.show.curves].join(); }"""

    def becomes(name: str, wanted: str) -> None:
        try:
            page.wait_for_function(f"(w) => ({now})() === w", arg=wanted, timeout=5000)
            check(name, True)
        except PlaywrightTimeout:
            check(name, False, page.evaluate(now))

    def detected(name: str, count: int) -> None:
        """The detection is finished, and ran so often since the last time."""
        page.wait_for_function("() => { const s = CS.app.store.getState(); return !s.detect.running && s.hint && s.hint.quad; }", timeout=60000)
        check(name, len(runs) == count, str(len(runs)))
        runs.clear()

    runs.clear()
    page.keyboard.press("r")
    window.locator('[data-panel-action="save"]').click()
    check("presets: a new visit is at the defaults", "All of them; 0 differ" in page.inner_text("dialog[open]"), page.inner_text("dialog[open]"))
    page.keyboard.press("Escape")
    window.locator('[data-panel-action="save"]').wait_for()
    page.keyboard.press("Escape")
    start = page.evaluate(now)
    page.click('[data-tab-button="info"]')
    page.click('.info-panel [data-action="detect-official"]')
    detected("presets: (a switch in the Info tab detects again)", 1)
    # the other switch is only there for a photo with several cards
    page.evaluate("() => { CS.app.det.lookForCards = false; CS.app.store.dispatch({ type: 'setCards', look: false }); }")
    page.click('[data-tab-button="output"]')
    page.select_option('[name="resolution"]', "custom")
    page.fill('[name="width"]', "900")
    page.fill('[name="margin"]', "12")
    page.check('[name="transparent"]')
    page.fill('[name="radius"]', "50")
    page.check('[name="fill"]')
    page.click('[data-action="presets"]')
    window.locator('[data-panel-action="save"]').click()
    page.fill('dialog[open] [name="name"]', "Stand")
    page.check('dialog[open] [name="view"]')
    page.click('dialog[open] [value="ok"]')
    row("Stand").wait_for()
    text = row("Stand").inner_text()
    check("presets: the row says what is changed", all(t in text for t in ("8 changed", "in use", "900 px", "12 px", "50 %", "Official cards only", "Custom", "Fill missing strip")), text)
    if shots:
        page.screenshot(path=str(shots / "picker-presets.png"))
    points = page.evaluate("() => JSON.stringify(CS.app.store.getState().points)")

    window.locator('[data-panel-action="reset"]').click()
    becomes("presets: Reset all sets the switches and the fields", start)
    detected("presets: both switches changed, but it detects once", 1)
    page.keyboard.press("l")  # the view
    page.click('[data-action="presets"]')
    row("Stand").locator('[data-panel-action="apply"]').click()
    becomes("presets: Apply sets them, and the view", "false,true,false,true,custom,900,12,50,true,true,fitted,true")
    detected("presets: it detects once here, too", 1)
    page.locator(".toast", has_text="Applied Stand").locator(".toast__button").click()
    becomes("presets: Undo in the message brings back all", start.replace("fitted", "segments"))
    detected("presets: with one more detection", 1)
    check("presets: the points stay", page.evaluate("() => JSON.stringify(CS.app.store.getState().points)") == points and page.evaluate("() => CS.app.store.getState().image !== null"))

    data = {"format": 1, "presets": [{"id": "abcdef12", "app": "picker", "name": "From a file", "settings": {"margin": 3}}]}
    page.locator('[data-role="file"]').set_input_files({"name": "x-preset.json", "mimeType": "application/json", "buffer": json.dumps(data).encode()})
    page.locator(".toast", has_text="Added the preset From a file").wait_for()
    check("presets: a file is no corner file", page.evaluate("() => JSON.stringify(CS.app.store.getState().points)") == points and page.locator("dialog[open]").count() == 0)
    page.evaluate("() => localStorage.clear()")
    page.close()


def click_during_update(page, selector: str, action: str) -> None:
    """Press on the element, let the page handle a state change and draw, then release: the click has to arrive."""
    page.wait_for_timeout(100)  # the update after an earlier click
    page.locator(selector).scroll_into_view_if_needed()
    b = page.locator(selector).bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    page.mouse.down()
    page.evaluate(f"() => CS.app.store.dispatch({action})")
    page.wait_for_timeout(50)
    page.mouse.up()
    page.wait_for_timeout(100)


def several_cards(browser, base: str, image: str) -> None:
    """Plan 20: a photo with two cards. The info panel's Cards row chooses the card the hint shows,
    draws the other cards on request, and switches to single card mode and back."""
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    watch(page)
    page.goto(f"{base}/picker.html?image={image}")
    page.wait_for_selector(".backend-group--connected", timeout=10000)
    page.click('[data-tab-button="info"]')
    page.wait_for_selector(".info-panel__cards", timeout=60000)

    def state():
        return page.evaluate("""() => { const s = CS.app.store.getState(), h = s.hint;
            return {card: h && h.card, n: h && h.cards ? h.cards.length : 0, quad: h && h.quad, cards: s.cards}; }""")

    first = state()
    labels = page.locator(".info-panel__card").all_text_contents()
    check("cards: the Cards row lists both cards, card 1 shown", labels == ["Card 1 (primary)", "Card 2"] and first["card"] == 1,
          f"{labels} {first['card']}")
    check("cards: the multiple_cards warning is shown", page.locator(".info-panel code:text('multiple_cards')").count() == 1)
    layers = page.evaluate("() => (CS.app.store.getState().hint.layers || []).map((l) => l.name)")
    check("cards: the cards layer (masked pass) is offered", "cards" in layers, str(layers))
    tag_line = page.locator(".info-panel__meta:has-text('Tags:')").all_text_contents()
    check("cards: the links.jsonl tags are shown, multiple with its count",
          len(tag_line) == 1 and "multiple (2 cards)" in tag_line[0], str(tag_line))
    page.click('.info-panel__card[data-value="2"]')
    page.wait_for_function("() => { const h = CS.app.store.getState().hint; return h && h.card === 2; }", timeout=30000)
    second = state()
    check("cards: Card 2 moves the hint to the other card", maxdist(second["quad"], first["quad"]) > 50,
          f"{maxdist(second['quad'], first['quad']):.0f} px")
    settle(page, '.info-panel__card--on[data-value="2"]')
    check("cards: the chosen card's button is pressed", page.locator('.info-panel__card--on[data-value="2"]').count() == 1)
    check("cards: the other cards' outlines are off by default", second["cards"]["show"] is False)
    page.click('.info-panel [data-action="cards-show"]')
    check("cards: Show other cards switches them on", state()["cards"]["show"] is True)
    check("cards: Show main card is on by default", second["cards"]["main"] is True
          and page.locator('.info-panel [data-action="cards-main"]').is_checked())
    page.click('.info-panel [data-action="cards-main"]')
    check("cards: Show main card off leaves only the other cards", state()["cards"]["main"] is False
          and not page.locator('.info-panel [data-action="cards-main"]').is_checked())
    page.click('.info-panel [data-action="cards-main"]')

    # an update of the panel between press and release (a ping, a finished detection) does not lose the click
    ping = "{ type: 'setBridge', bridge: { lastCheck: Date.now() } }"
    click_during_update(page, '.info-panel [data-action="cards-show"]', ping)
    check("cards: a click arrives although the backend is pinged during it", state()["cards"]["show"] is False)
    click_during_update(page, '.info-panel [data-action="cards-show"]', "{ type: 'setCards', main: false }")
    check("cards: a click arrives although the panel changes during it, and the change is shown after it",
          state()["cards"] == {**second["cards"], "show": True, "main": False}
          and not page.locator('.info-panel [data-action="cards-main"]').is_checked(), str(state()["cards"]))
    page.click('.info-panel [data-action="cards-main"]')
    grid = "() => JSON.stringify([CS.app.store.getState().grid, CS.app.store.getState().measure])"
    page.click('[data-action="measure-panel-toggle"]')
    before = page.evaluate(grid)
    click_during_update(page, '.measure-panel .combo-button__main >> nth=0', ping)
    check("measure panel: a click arrives although the backend is pinged during it", page.evaluate(grid) != before, before)
    page.click('[data-action="measure-panel-toggle"]')
    page.locator(".info-panel__help summary").click()
    page.evaluate("() => CS.app.store.dispatch({ type: 'setCards', show: false })")
    page.wait_for_timeout(100)
    check("info panel: the open Shortcuts list stays open when the panel changes", page.evaluate("() => document.querySelector('.info-panel__help').open"))
    page.locator(".info-panel__help summary").click()

    page.click('.info-panel [data-action="cards-look"]')
    page.wait_for_selector(".info-panel:has-text('Single card mode')", timeout=30000)
    page.wait_for_function("() => { const h = CS.app.store.getState().hint; return h && h.cards; }", timeout=30000)
    one = state()
    check("cards: single card mode lists one card, no Cards buttons, no warning",
          one["n"] == 1 and page.locator(".info-panel__card").count() == 0
          and page.locator(".info-panel code:text('multiple_cards')").count() == 0, str(one["n"]))
    check("cards: single card mode is kept in localStorage",
          page.evaluate("() => JSON.parse(localStorage.getItem('cs.detect')).cards") is False)
    page.click('.info-panel [data-action="cards-look"]')
    page.wait_for_selector(".info-panel__cards", timeout=30000)
    check("cards: Look for other cards brings the list back", state()["n"] == 2)

    # official cards only (plan 43): detects again, with a layer of its own
    names = "() => { const h = CS.app.store.getState().hint; return h && (h.layers || []).map((l) => l.name); }"
    # compare outlines with the known designs (plan 59): the same, switched off and on again
    compared = f"(on) => {{ const n = ({names})(); return n && n.includes('outlines compared') === on; }}"
    check("check: as in the defaults", page.locator('.info-panel [data-action="detect-check"]').is_checked()
          == page.evaluate("() => CS.app.store.getState().hint.choice.check"))
    for on in (False, True, False):
        if page.locator('.info-panel [data-action="detect-check"]').is_checked() != on:
            page.click('.info-panel [data-action="detect-check"]')
        page.wait_for_function(compared, arg=on, timeout=60000)
    check("check: detects again each time, with a layer of its own; kept in localStorage",
          page.evaluate("() => JSON.parse(localStorage.getItem('cs.detect')).check") is False)
    check("official: off by default, no layer", "known print" not in page.evaluate(names)
          and not page.locator('.info-panel [data-action="detect-official"]').is_checked())
    page.click('.info-panel [data-action="detect-official"]')
    page.wait_for_function(f"() => (({names})() || []).includes('known print')", timeout=60000)
    page.wait_for_selector('.info-panel [data-action="detect-official"]:checked', timeout=10000)
    check("official: kept in localStorage", page.evaluate("() => JSON.parse(localStorage.getItem('cs.detect')).official") is True)
    page.click('.info-panel [data-action="detect-official"]')
    page.wait_for_function(f"() => {{ const n = ({names})(); return n && !n.includes('known print'); }}", timeout=60000)
    check("official: off again, the layer is gone", True)
    page.close()


def saved_cards(browser, base: str, ann: Path, image: str) -> None:
    """Plan 22: two cards of one photo annotated, the second as a new card; an outline over a saved
    card asks before replacing it; Remove moves a card to the history file; reopening offers both."""
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    watch(page)
    history = ann.with_name("annotations.history.jsonl")
    rows = lambda: [json.loads(ln) for ln in ann.read_text().splitlines() if image in ln]  # noqa: E731
    state = lambda: page.evaluate("() => { const s = CS.app.store.getState(); return {editing: s.editing, saved: s.savedCards.map((r) => r.card), card: s.hint && s.hint.card}; }")  # noqa: E731

    def wait_rows(n: int, what: str) -> None:
        for _ in range(100):  # the file, not the toast (an earlier toast may still be shown)
            if len(rows()) == n:
                return
            page.wait_for_timeout(100)
        check(what, False, f"{len(rows())} rows")

    def wait_state(js: str, what: str) -> None:
        try:  # the page handles the answer after the file is written: wait for the page, not the file
            page.wait_for_function(f"() => {{ const s = CS.app.store.getState(); return {js}; }}", timeout=10000)
        except Exception:
            check(what, False, str(state()))

    def wait_match(card_rank: int, text: str, what: str) -> None:
        """Plan 24: wait until the Cards row button of a detected card shows its match ("saved card N" / "not saved")."""
        sel = f'.info-panel__card[data-action="card-choose"][data-value="{card_rank}"]'
        try:
            page.wait_for_function("([s, t]) => { const b = document.querySelector(s); return !!b && b.textContent.includes(t); }", arg=[sel, text], timeout=10000)
            check(what, True)
        except Exception:
            check(what, False, page.locator(sel).text_content() if page.locator(sel).count() else "no button")

    def wait_saved_text(text: str, n: int, what: str) -> None:
        """Plan 24: wait until n rows of the Saved cards list contain the text."""
        try:
            page.wait_for_function("([t, n]) => [...document.querySelectorAll('.info-panel__saved')].filter((e) => e.textContent.includes(t)).length === n", arg=[text, n], timeout=10000)
            check(what, True)
        except Exception:
            check(what, False, " | ".join(page.locator(".info-panel__saved").all_inner_texts()))

    def adopt(card: int) -> None:
        switch = (state()["card"] or 1) != card
        if switch:
            page.click(f'.info-panel__card[data-action="card-choose"][data-value="{card}"]')
        page.wait_for_function(f"() => {{ const h = CS.app.store.getState().hint; return h && h.quad && (h.card || 1) === {card}; }}", timeout=90000)
        if switch and page.evaluate("() => CS.picker.EDGES.some(e => CS.app.store.getState().points[e].some(p => p.detected))"):
            # the points adopted from the card shown before stay, but the Adopt list no longer ticks them
            page.click('[data-combo="adopt"] [data-role="toggle"]')
            menu = '.combo-button__menu[data-combo="adopt"]'
            page.wait_for_selector(f"{menu} [data-value]", timeout=5000)
            ticked = page.locator(f"{menu} .combo-button__option--selected").evaluate_all("els => els.map(e => e.dataset.value)")
            check(f"saved cards: after choosing card {card} the Adopt list ticks nothing (the corners came from another card)", ticked == [], str(ticked))
            page.keyboard.press("Escape")
        page.click('[data-combo="adopt"] [data-role="main"]')
        page.wait_for_function("() => !!CS.picker.derive(CS.app.store.getState()).quad", timeout=5000)

    page.goto(f"{base}/picker.html?image={image}")
    page.wait_for_selector(".backend-group--connected", timeout=10000)
    page.click('[data-tab-button="info"]')
    page.wait_for_selector(".info-panel__cards", timeout=90000)
    adopt(1)
    page.click('[data-combo="annotate"] [data-role="main"]')
    wait_rows(1, "saved cards: the first card is saved")
    wait_state("s.editing === 1", "saved cards: the page edits card 1 after saving")
    wait_match(1, "saved card 1", "saved cards: the Cards row names the saved card of detected card 1")
    wait_match(2, "not saved", "saved cards: the Cards row marks detected card 2 as not saved")
    wait_saved_text("detected as card 1", 1, "saved cards: the Saved cards list names the detected card of card 1")
    check("saved cards: the first record is card 1, now being edited", rows()[0].get("card") == 1 and state()["editing"] == 1, str(state()))
    # the user's flow (foto11): another detected card adopted right after saving card 1, no New card
    adopt(2)
    wait_state("s.editing === null", "saved cards: adopting another detected card edits a new card")
    page.click('[data-combo="annotate"] [data-role="main"]')
    wait_rows(2, "saved cards: the second card is added")
    wait_state("s.editing === 2 && document.querySelectorAll('.info-panel__saved').length === 2", "saved cards: the page shows card 2")
    check("saved cards: the other card is added as card 2, not replacing card 1",
          sorted(r["card"] for r in rows()) == [1, 2] and state()["saved"] == [1, 2] and state()["editing"] == 2, str(state()))
    check("saved cards: the Info tab lists both", page.locator(".info-panel__saved").count() == 2)
    wait_match(2, "saved card 2", "saved cards: after saving the second, detected card 2 names saved card 2")
    wait_saved_text("detected as card", 2, "saved cards: both saved cards name their detected card")
    # a new outline over card 1: asks first
    page.click('.info-panel [data-action="saved-new"]')
    check("saved cards: New card clears the points and edits a new card",
          state()["editing"] is None and page.evaluate("() => CS.picker.derive(CS.app.store.getState()).quad") is None)
    # points picked by hand over card 1 (Adopt would switch to card 1 itself): Annotate has to ask
    q1 = next(r["quad"] for r in rows() if r["card"] == 1)
    page.evaluate("(q) => CS.app.store.dispatch({ type: 'adoptQuad', detected: false, quad: q.map(([x, y]) => ({ x: x + 3, y: y + 2 })) })", q1)
    page.click('[data-combo="annotate"] [data-role="main"]')
    page.wait_for_selector("dialog[open]", timeout=5000)
    check("saved cards: an outline over a saved card asks", "Replace card 1" in (page.text_content("dialog[open]") or ""))
    page.click('dialog[open] .dialog__button[value="replace"]')
    wait_state("s.editing === 1", "saved cards: the page edits card 1 after replacing it")
    check("saved cards: Replace keeps two cards and moves the old record to the history",
          len(rows()) == 2 and history.exists() and json.loads(history.read_text().splitlines()[-1])["reason"] == "replaced"
          and state()["editing"] == 1, str(state()))
    page.click('.info-panel [data-action="saved-remove"][data-value="2"]')
    page.wait_for_selector("dialog[open]", timeout=5000)
    page.click('dialog[open] .dialog__button[value="yes"]')
    wait_rows(1, "saved cards: Remove leaves one card")
    wait_state("s.savedCards.length === 1", "saved cards: the page lists one card after Remove")
    check("saved cards: Remove moves card 2 to the history", state()["saved"] == [1]
          and json.loads(history.read_text().splitlines()[-1])["reason"] == "removed", str(state()))
    wait_match(2, "not saved", "saved cards: after Remove, detected card 2 is not saved again")
    # editing card 1, points picked by hand on the other card: Annotate adds a card, card 1 stays
    q2 = next(json.loads(ln)["quad"] for ln in reversed(history.read_text().splitlines()) if json.loads(ln)["reason"] == "removed")
    page.evaluate("(q) => CS.app.store.dispatch({ type: 'adoptQuad', detected: false, quad: q.map(([x, y]) => ({ x, y })) })", q2)
    page.click('[data-combo="annotate"] [data-role="main"]')
    wait_rows(2, "saved cards: an outline elsewhere while editing card 1 adds a card")
    check("saved cards: ... as number 3 (2 is in the history), card 1 unchanged", sorted(r["card"] for r in rows()) == [1, 3]
          and page.locator("dialog[open]").count() == 0, str([r["card"] for r in rows()]))
    # Annotate as new card: never asks, never replaces
    wait_state("s.editing === 3", "saved cards: the page edits card 3")
    page.click('[data-combo="annotate"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="annotate"] [data-value="new"]')
    wait_rows(3, "saved cards: Annotate as new card adds a card")
    check("saved cards: Annotate as new card adds card 4", sorted(r["card"] for r in rows()) == [1, 3, 4], str([r["card"] for r in rows()]))
    page.goto(f"{base}/picker.html?image={image}")
    page.wait_for_selector("dialog[open]", timeout=15000)
    labels = page.locator("dialog[open] .dialog__button").all_inner_texts()
    check("saved cards: reopening offers every saved card", sum("Saved card" in t for t in labels) == 3, " | ".join(labels))
    page.close()


def boxes_overlap(page, a: str, b: str) -> bool:
    """Do the bounding boxes of two visible elements intersect?"""
    return page.evaluate("""([a, b]) => {
        const [p, q] = [a, b].map(s => document.querySelector(s).getBoundingClientRect());
        return p.width > 0 && q.width > 0 && p.left < q.right && q.left < p.right && p.top < q.bottom && q.top < p.bottom; }""", [a, b])


def boxes_apart(page, selectors: list[str]) -> bool:
    """Are all of these visible, and does none cover another?"""
    return (all(page.locator(s).is_visible() for s in selectors)
            and not any(boxes_overlap(page, a, b) for i, a in enumerate(selectors) for b in selectors[i + 1:]))


def helpers(browser, image: Path, truth, shots: Path | None) -> None:
    """Plan 42: the helpers panel for an edge that is hidden: what new and dragged points snap to."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 760})
    page = ctx.new_page()
    watch(page, expect_network_errors=True)  # static mode, as in corner_kinds
    page.goto(static_url + "picker.html")
    page.evaluate("() => localStorage.clear()")
    page.set_input_files('[data-role="file"]', str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    box = page.locator(".viewer__canvas").bounding_box()
    points = lambda: page.evaluate("() => CS.app.store.getState().points.right.map(p => [p.x, p.y])")  # noqa: E731
    status = lambda: page.text_content('[data-role="status"]') or ""  # noqa: E731

    def on_screen(p, dx=0.0):
        s = page.evaluate("([x, y]) => CS.app.viewer.toScreen({x, y})", list(p))
        return box["x"] + s["x"] + dx, box["y"] + s["y"]

    def off_line(p, a, b) -> float:
        """Distance of p to the line through a and b, image px."""
        return abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / math.dist(a, b)

    def turn() -> float:
        """Degrees between the right and the left edge line."""
        return page.evaluate("""() => { const { left, right } = CS.picker.derive(CS.app.store.getState()).lines;
            return Math.acos(Math.min(1, Math.abs(left.line[0] * right.line[0] + left.line[1] * right.line[1]))) * 180 / Math.PI; }""")

    # three edges are known; the right one is still to be placed
    pts = side_points(truth)
    for key, i in (("1", 0), ("3", 4), ("4", 6)):
        for p in pts[i:i + 2]:
            page.keyboard.press(key)
            page.mouse.click(*on_screen(p))
    page.keyboard.press("2")
    check("the helpers panel starts closed", page.locator(".helper-panel").is_hidden() and counts(page) == [2, 0, 2, 2], str(counts(page)))
    height = page.locator(".edge-panel").bounding_box()["height"]
    check("the edges panel with Helpers is one line at 1280 px", height < 60, f"{height}")
    page.keyboard.press("s")
    settle(page, ".helper-panel")
    check("S opens the helpers panel below the edges panel", boxes_apart(page, [".edge-panel", ".helper-panel"])
          and page.get_attribute('[data-action="helpers-toggle"]', "aria-pressed") == "true")
    borders = page.evaluate("""() => [...document.querySelectorAll('[data-action="helpers-toggle"], .helper-panel [data-action="helper"]')]
        .map(e => { const c = getComputedStyle(e); return new Set([c.borderLeftColor, c.borderTopColor, c.borderRightColor, c.borderBottomColor]).size; })""")
    check("switched on, these buttons have the same border on all sides", borders == [1] * 4, str(borders))
    check("the status bar says how to place freely", "turns snapping off" in status(), status())

    # the expected edge, worked out here: a card width from the left edge, along the top and the bottom one
    a, b = page.evaluate("""() => { const { lines } = CS.picker.derive(CS.app.store.getState()), G = CS.geometry;
        const [t, l, b] = ['top', 'left', 'bottom'].map(e => lines[e].line), tl = G.intersect(t, l), bl = G.intersect(b, l), w = G.dist(tl, bl) * 63 / 88;
        const m = CS.app.store.getState().points.top[0], side = Math.sign(G.signedDistance(l, m)), right = [l[0], l[1], l[2] - side * w];
        const p = G.intersect(right, t), q = G.intersect(right, b);
        return [0.25, 0.75].map(k => [p.x + k * (q.x - p.x), p.y + k * (q.y - p.y)]); }""")

    # new points: the first to the expected edge, the second to the parallel
    page.keyboard.press("2")
    x, y = on_screen(a, 6)
    page.mouse.move(x, y)
    if shots:
        page.screenshot(path=str(shots / "17_helpers_first.png"))
    page.mouse.click(x, y)
    wait_points(page, 7)
    check("the status bar still says so for the second point", "turns snapping off" in status(), status())
    check("the first point snaps to the expected edge", off_line(points()[0], a, b) < 0.01, f"{off_line(points()[0], a, b):.3f} px")
    page.keyboard.press("Control+z")
    wait_points(page, 6)
    page.keyboard.press("2")
    page.keyboard.down("Control")
    page.mouse.click(x, y)
    page.keyboard.up("Control")
    wait_points(page, 7)
    free = off_line(points()[0], a, b)
    check("with Ctrl it stays where it was clicked", free > 1, f"{free:.2f} px")
    x, y = on_screen(b, 2)  # nearer to the expected edge than to the parallel
    page.mouse.move(x, y)
    if shots:
        page.screenshot(path=str(shots / "18_helpers_second.png"))
    page.mouse.click(x, y)
    wait_points(page, 8)
    check("the second one snaps to the parallel through the first, not to the expected edge",
          turn() < 0.01 and abs(off_line(points()[1], a, b) - free) < 0.05, f"{turn():.3f}° {off_line(points()[1], a, b):.2f} px")

    # dragging, with Ctrl pressed and released on the way
    page.keyboard.press("2")
    x, y = on_screen(points()[1])
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 7, y + 20, steps=4)
    snapped = turn()
    page.keyboard.down("Control")
    page.wait_for_timeout(50)
    loose = turn()
    if shots:
        page.screenshot(path=str(shots / "19_helpers_drag.png"))
    page.keyboard.up("Control")
    page.wait_for_timeout(50)
    again = turn()
    page.mouse.up()
    check("a dragged point snaps, Ctrl lets it go at once and back", snapped < 0.01 < 0.2 < loose and again < 0.01, f"{snapped:.3f}° {loose:.3f}° {again:.3f}°")

    # zoomed in, the texts of the lines stay on the screen (the canvas is asked what it draws)
    page.evaluate("""() => { const draw = CanvasRenderingContext2D.prototype.fillText; window.texts = {};
        CanvasRenderingContext2D.prototype.fillText = function (t, x, y) {
          if (this.canvas.classList.contains('viewer__canvas')) { const left = this.textAlign === 'center' ? this.measureText(t).width / 2 : 0;
            window.texts[t] = [x - left, y, x - left + this.measureText(t).width]; }
          return draw.call(this, t, x, y); }; }""")
    mid = page.evaluate("() => CS.app.viewer.getView().scale")
    page.evaluate("([p, z]) => { window.texts = {}; CS.app.viewer.zoomTo(z, { x: p[0], y: p[1] }); }", [points()[0], mid * 12])
    page.wait_for_function("() => Object.keys(window.texts).some(t => t.startsWith('expected side'))")
    texts = page.evaluate("() => window.texts")
    seen = {t: 0 <= x0 and x1 <= box["width"] and 0 <= y <= box["height"] for t, (x0, y, x1) in texts.items() if t.startswith(("expected side", "parallel to"))}
    check("zoomed in, the texts of the helper lines are on the screen", len(seen) == 2 and all(seen.values()), str(texts))
    page.keyboard.press("m")
    for p in (side_points(truth)[0], side_points(truth)[1]):
        page.evaluate("([x, y]) => CS.app.store.dispatch({ type: 'measurePoint', x, y })", list(p))
    a0, b0 = side_points(truth)[:2]
    page.evaluate("([p, z]) => { window.texts = {}; CS.app.viewer.zoomTo(z, { x: p[0], y: p[1] }); }", [a0, mid * 12])
    text = f"{math.dist(a0, b0):.1f} px"
    page.wait_for_function("() => Object.keys(window.texts).length > 0")
    x0, y, x1 = page.evaluate("t => window.texts[t] || [-1, -1, -1]", text)
    check("zoomed in, a measured distance is on the screen", 0 <= x0 and x1 <= box["width"] and 0 <= y <= box["height"], f"{text}: {x0:.0f} {y:.0f} {x1:.0f}")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    page.click('[data-action="measure-panel-toggle"]')
    page.keyboard.press("f")
    page.keyboard.press("2")

    # the switches, and where there are no helpers
    page.click('.helper-panel [data-value="parallels"]')
    x, y = on_screen(points()[1])
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 7, y, steps=4)
    page.mouse.up()
    check("with Parallels off it does not snap", turn() > 0.2, f"{turn():.3f}°")
    for key, times in (("b", 4), ("m", 1)):  # Add: the three other kinds and back; measuring
        for i in range(times):
            page.keyboard.press(key)
            back = key == "b" and i == 3
            settle(page, ".helper-panel", state="visible" if back else "hidden")
            name = "Edge point" if back else "measuring" if key == "m" else page.evaluate("() => CS.app.store.getState().place")
            check(f"{name}: the helpers are {'there again' if back else 'hidden'}", page.locator(".helper-panel").is_visible() == back
                  and page.locator('[data-action="helpers-toggle"]').is_visible() == back)
    page.keyboard.press("Escape")
    settle(page, ".helper-panel")
    check("the measure panel opens below the helpers", boxes_apart(page, [".edge-panel", ".helper-panel", ".measure-panel"]))
    page.keyboard.press("s")
    settle(page, ".helper-panel", state="hidden")
    check("S closes the helpers panel", page.locator(".helper-panel").is_hidden() and page.locator('[data-action="helpers-toggle"]').is_visible())
    ctx.close()


def measuring(browser, base: str, image: str, truth, shots: Path | None) -> None:
    """Measuring grid, pointer readout, measure kinds (point, distance, polygon), copy as text and JSON, status bar
    (http: the clipboard needs a secure context)."""
    ctx = browser.new_context(viewport={"width": 1300, "height": 850}, permissions=["clipboard-read", "clipboard-write"])
    page = ctx.new_page()
    watch(page)
    page.goto(f"{base}/picker.html?image={image}")
    page.wait_for_selector("dialog[open]", timeout=15000)
    page.click("dialog .dialog__button--primary")  # the saved annotation: a quad to measure against
    page.wait_for_timeout(300)
    check("the measure panel starts hidden", page.locator(".measure-panel").is_hidden())
    status = lambda: page.text_content('[data-role="status"]') or ""  # noqa: E731
    check("the status bar shows a hint for editing", page.locator(".status-bar").is_visible() and "adds a point to the" in status(), status())
    check("the status bar stays clear of the minimap", not boxes_overlap(page, ".status-bar", ".minimap"))
    # hovering a point changes the hint; the bar must keep its height, or the canvas resizes and flickers
    bar_h = lambda: page.locator(".status-bar").bounding_box()["height"]  # noqa: E731
    h0, w0 = bar_h(), page.evaluate("() => CS.app.viewer.getBox().h")
    cbox = page.locator(".viewer__canvas").bounding_box()
    sp = page.evaluate("([x, y]) => CS.app.viewer.toScreen({x, y})", [truth[0][0] + (truth[1][0] - truth[0][0]) / 3, truth[0][1] + (truth[1][1] - truth[0][1]) / 3])
    pts = page.evaluate("() => CS.app.store.getState().points.top")
    tp = page.evaluate("(p) => CS.app.viewer.toScreen(p)", pts[0]) if pts else sp
    page.mouse.move(cbox["x"] + tp["x"], cbox["y"] + tp["y"])
    page.wait_for_timeout(150)
    hover_hint = status()
    check("hovering a point keeps the status bar and the viewer at their height", "Drag to move" in hover_hint and bar_h() == h0
          and page.evaluate("() => CS.app.viewer.getBox().h") == w0, f"{hover_hint} | {h0} -> {bar_h()}")
    page.mouse.move(5, 5)
    page.click('[data-action="measure-panel-toggle"]')
    settle(page, ".measure-panel")
    check("the ruler button shows the measure panel", page.locator(".measure-panel").is_visible()
          and page.get_attribute('[data-action="measure-panel-toggle"]', "aria-pressed") == "true")
    eb, mb = page.locator(".edge-panel").bounding_box(), page.locator(".measure-panel").bounding_box()
    check("the measure panel opens just below the edges panel", eb and mb and 0 <= mb["y"] - (eb["y"] + eb["height"]) < 12
          and abs(mb["x"] - eb["x"]) < 2, f"edges {eb}, measure {mb}")
    page.click('.edge-panel [data-edge="right"]')
    check("an edges panel button sets the active edge", page.evaluate("() => CS.app.store.getState().activeEdge") == "right")
    g = page.locator('.measure-panel [data-role="grip"]').bounding_box()
    p0 = page.locator(".measure-panel").bounding_box()
    page.mouse.move(g["x"] + g["width"] / 2, g["y"] + g["height"] / 2)
    page.mouse.down()
    page.mouse.move(g["x"] + 120, g["y"] + 90, steps=5)
    page.mouse.up()
    p1 = page.locator(".measure-panel").bounding_box()
    check("the grip moves the measure panel", abs(p1["x"] - p0["x"] - 120 + g["width"] / 2) < 3 and abs(p1["y"] - p0["y"] - 90 + g["height"] / 2) < 3,
          f"moved by {p1['x'] - p0['x']:.0f}, {p1['y'] - p0['y']:.0f}")
    box = page.locator(".viewer__canvas").bounding_box()
    to_screen = lambda x, y: page.evaluate("([x, y]) => CS.app.viewer.toScreen({x, y})", [x, y])  # noqa: E731

    # grid: G turns it on; the canvas changes along a major line
    st = page.evaluate("() => CS.geometry.gridSteps(CS.app.viewer.getView().scale, 'auto')")
    cx, cy = (truth[0][0] + truth[2][0]) / 2, (truth[0][1] + truth[2][1]) / 2
    gx = round(cx / st["major"]) * st["major"]
    def col():
        return page.evaluate("""([x]) => { const c = document.querySelector('.viewer__canvas'), d = devicePixelRatio;
            const px = Math.round((x + 0.5) * d) - 1; return [...c.getContext('2d').getImageData(px, 0, 3, c.height).data]; }""",
            [to_screen(gx, cy)["x"]])
    before = col()
    page.keyboard.press("g")
    page.wait_for_timeout(150)
    after = col()
    changed = sum(1 for u, v in zip(before, after) if abs(u - v) > 8) / len(before)
    check("G turns on the grid: the canvas changes along a major line", page.evaluate("() => CS.app.store.getState().grid") == "auto"
          and changed > 0.2, f"{changed:.0%} of the column changed, major {st['major']} px")
    step0 = page.text_content('.measure-panel [data-role="step"]')
    for _ in range(4):
        page.keyboard.press("+")
    page.wait_for_timeout(150)
    step1 = page.text_content('.measure-panel [data-role="step"]')
    check("the Auto grid step follows the zoom", step0 and step1 and float(step1.split()[0]) < float(step0.split()[0]), f"{step0} -> {step1}")
    page.keyboard.press("f")
    page.wait_for_timeout(100)

    # pointer readout: offset sign inside (−) and outside (+) the quad
    s_in = to_screen(cx, (truth[2][1] + truth[3][1]) / 2 - 20)  # 20 px above the bottom side
    page.mouse.move(box["x"] + s_in["x"], box["y"] + s_in["y"])
    page.wait_for_timeout(100)
    r_in = (page.text_content('.measure-panel [data-role="readout"]') or "").replace("\xa0", " ")
    s_out = to_screen(cx, (truth[2][1] + truth[3][1]) / 2 + 20)
    page.mouse.move(box["x"] + s_out["x"], box["y"] + s_out["y"])
    page.wait_for_timeout(100)
    r_out = (page.text_content('.measure-panel [data-role="readout"]') or "").replace("\xa0", " ")
    check("the readout gives the offset to the outline: − inside, + outside", "bottom −" in r_in and "bottom +" in r_out, f"{r_in} | {r_out}")
    page.keyboard.press("c")
    page.wait_for_timeout(200)
    clip = page.evaluate("() => navigator.clipboard.readText()")
    check("C copies the position under the pointer", clip.startswith(Path(image).name) and "bottom +" in clip, clip)

    # hover loupe: Z makes the magnifier follow the mouse; leaving the canvas hides it
    loupe_on = lambda: page.locator(".loupe.loupe--visible").count() == 1  # noqa: E731
    check("no loupe while hovering by default", not loupe_on())
    page.keyboard.press("z")
    page.mouse.move(box["x"] + s_in["x"] + 3, box["y"] + s_in["y"] + 3)
    page.wait_for_timeout(200)
    lb = page.locator(".loupe").bounding_box()
    near = lb and abs(lb["x"] - (box["x"] + s_in["x"])) < 220 and abs(lb["y"] - (box["y"] + s_in["y"])) < 220
    check("Z: the loupe follows the mouse", loupe_on() and near and page.get_attribute('[data-action="hover-loupe"]', "aria-pressed") == "true")
    page.mouse.move(5, 5)  # over the toolbar: off the canvas
    page.wait_for_timeout(200)
    check("leaving the canvas hides the hover loupe", not loupe_on())
    page.keyboard.press("z")
    page.mouse.move(box["x"] + s_in["x"], box["y"] + s_in["y"])
    page.wait_for_timeout(200)
    check("Z again turns the hover loupe off", not loupe_on())

    # two-point measure: no edge points added, distance as expected
    n0 = counts(page)
    page.keyboard.press("m")
    settle(page, ".edge-panel", state="hidden")
    check("the status bar follows measure mode", "Click the first point" in status() and "ends measuring" in status(), status())
    # guide lines: dashed, horizontal and vertical through the pointer across the view; off by default, X toggles them
    page.mouse.move(box["x"] + s_in["x"], box["y"] + s_in["y"])
    page.wait_for_timeout(150)
    row = lambda: page.evaluate("""(y) => {
        const c = document.querySelector('.viewer__canvas'), r = devicePixelRatio || 1;
        return Array.from(c.getContext('2d').getImageData(0, Math.round(y * r), c.width, 1).data);
    }""", s_in["y"])  # noqa: E731
    without = row()
    check("no guide lines by default", page.get_attribute('[data-action="cross-guides"]', "aria-pressed") == "false")
    page.keyboard.press("x")
    page.wait_for_timeout(150)
    with_guides = row()
    changed = sum(1 for i in range(0, len(without), 4) if abs(with_guides[i] - without[i]) + abs(with_guides[i + 1] - without[i + 1]) + abs(with_guides[i + 2] - without[i + 2]) > 60)
    check("X shows guide lines through the pointer (they span the view)", changed > len(without) // 4 // 3 and page.get_attribute('[data-action="cross-guides"]', "aria-pressed") == "true", f"{changed} of {len(without) // 4} px changed")
    page.keyboard.press("x")
    page.wait_for_timeout(100)
    check("X hides them again", page.get_attribute('[data-action="cross-guides"]', "aria-pressed") == "false")
    edge0 = page.evaluate("() => CS.app.store.getState().activeEdge")
    page.keyboard.press("1" if edge0 != "top" else "2")
    check("measure mode hides the edges panel and ignores the edge keys", page.locator(".edge-panel").is_hidden()
          and page.evaluate("() => CS.app.store.getState().activeEdge") == edge0)
    a, b = (cx - 50, cy - 30), (cx + 70, cy + 20)
    for x, y in (a, b):
        sp = to_screen(x, y)
        page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
        page.wait_for_timeout(50)
    m = page.evaluate("() => CS.app.store.getState().measure")
    pts = m["points"]
    got = math.dist((pts[0]["x"], pts[0]["y"]), (pts[1]["x"], pts[1]["y"])) if len(pts) == 2 else -1
    check("measure mode: two clicks measure, no edge point is added", m["mode"] == "distance" and counts(page) == n0 and abs(got - 130) < 1.5,
          f"{got:.1f} px (130 expected)")
    copy_main = '.measure-panel [data-combo="copy"] [data-role="main"]'
    page.click(copy_main)
    page.wait_for_timeout(200)
    clip = page.evaluate("() => navigator.clipboard.readText()")
    check("Copy puts the measurement on the clipboard", f"distance {got:.1f} px" in clip and " A (" in clip, clip)
    if shots:
        page.screenshot(path=str(shots / "14_measuring.png"))
    page.keyboard.press("Escape")
    m = page.evaluate("() => CS.app.store.getState().measure")
    check("Esc clears the measurement first", m["on"] and not m["points"])

    # polygon: chosen from ▾, 4 clicks on a known rectangle; right click removes the last point, a right drag pans
    page.click('.measure-panel [data-combo="measure"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="measure"] [data-value="polygon"]')
    m = page.evaluate("() => CS.app.store.getState().measure")
    check("▾ Polygon chooses the kind and keeps measuring", m["on"] and m["mode"] == "polygon" and not m["points"], str(m))
    remove_btn, clear_btn = '.measure-panel [data-action="measure-remove-last"]', '.measure-panel [data-action="measure-clear"]'
    check("Remove last and Clear are hidden without points", page.locator(remove_btn).is_hidden() and page.locator(clear_btn).is_hidden())
    rect = [(cx - 60, cy - 40), (cx + 60, cy - 40), (cx + 60, cy + 40), (cx - 60, cy + 40)]
    for x, y in rect:
        sp = to_screen(x, y)
        page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
        page.wait_for_timeout(50)
    page.mouse.move(5, 5)  # off the canvas: the readout shows the measurement
    page.wait_for_timeout(100)
    r = (page.text_content('.measure-panel [data-role="readout"]') or "").replace("\xa0", " ")
    area = re.search(r"area (\d+) px²", r)
    per = re.search(r"perimeter ([\d.]+) px", r)
    check("polygon: the readout gives the area and perimeter, no edge point is added",
          counts(page) == n0 and "4 points" in r and area and abs(int(area.group(1)) - 9600) < 60 and per and abs(float(per.group(1)) - 400) < 2, r)
    if shots:
        sp = to_screen(cx + 20, cy + 70)
        page.mouse.move(box["x"] + sp["x"], box["y"] + sp["y"])  # the live lines to the pointer
        page.wait_for_timeout(100)
        page.screenshot(path=str(shots / "15_polygon.png"))
        page.mouse.move(5, 5)
    check("the status bar tells how to remove and copy polygon points", "removes the last point" in status() and "JSON" in status(), status())
    check("Remove last and Clear show with points", page.locator(remove_btn).is_visible() and page.locator(clear_btn).is_visible())
    page.click('.measure-panel [data-combo="copy"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="copy"] [data-value="json"]')
    page.wait_for_timeout(200)
    clip = page.evaluate("() => navigator.clipboard.readText()")
    try:
        js = json.loads(clip)
    except ValueError:
        js = None
    check("Copy ▾ JSON puts the polygon's points on the clipboard",
          isinstance(js, list) and len(js) == 4 and all(abs(p[0] - q[0]) < 1.5 and abs(p[1] - q[1]) < 1.5 for p, q in zip(js, rect)), clip)
    check("the copy format stays JSON for the main part", "JSON" in (page.text_content(copy_main) or ""))
    view0 = page.evaluate("() => CS.app.viewer.getView()")
    centre = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.move(*centre)
    page.mouse.down(button="right")
    page.mouse.move(centre[0] + 60, centre[1] + 30, steps=5)
    page.mouse.up(button="right")
    view1 = page.evaluate("() => CS.app.viewer.getView()")
    n_pts = len(page.evaluate("() => CS.app.store.getState().measure.points"))
    check("a right drag pans and removes no measure point", n_pts == 4 and abs(view1["tx"] - view0["tx"] - 60) < 2, f"{n_pts} points")
    page.mouse.click(*centre, button="right")
    page.wait_for_timeout(50)
    n_pts = len(page.evaluate("() => CS.app.store.getState().measure.points"))
    check("a right click removes the last measure point", n_pts == 3, f"{n_pts} points")
    sp = to_screen(cx + 50, cy + 90)  # Shift: kept on the vertical through the last point (cx + 60, cy + 40)
    page.keyboard.down("Shift")
    page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
    page.keyboard.up("Shift")
    last = page.evaluate("() => CS.app.store.getState().measure.points.at(-1)")
    check("Shift keeps the next measure point vertical to the last one", abs(last["x"] - (cx + 60)) < 0.01 and abs(last["y"] - (cy + 90)) < 1.5, str(last))
    page.keyboard.press("Backspace")
    page.keyboard.press("Backspace")
    page.click(remove_btn)
    n_pts = len(page.evaluate("() => CS.app.store.getState().measure.points"))
    check("Backspace and Remove last each remove the last point", n_pts == 1, f"{n_pts} points")
    page.click(clear_btn)
    check("Clear removes all measure points", not page.evaluate("() => CS.app.store.getState().measure.points"))

    # point: a single point, replaced by the next click
    page.click('.measure-panel [data-combo="measure"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="measure"] [data-value="point"]')
    for x, y in rect[:2]:
        sp = to_screen(x, y)
        page.mouse.click(box["x"] + sp["x"], box["y"] + sp["y"])
        page.wait_for_timeout(50)
    m = page.evaluate("() => CS.app.store.getState().measure")
    check("Point mode keeps a single point", m["mode"] == "point" and len(m["points"]) == 1 and abs(m["points"][0]["x"] - rect[1][0]) < 1.5, str(m["points"]))
    page.keyboard.press("Escape")
    page.click('.measure-panel [data-combo="measure"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="measure"] [data-value="distance"]')
    page.keyboard.press("Escape")
    settle(page, ".edge-panel")
    check("a second Esc leaves measure mode, the edges panel comes back", not page.evaluate("() => CS.app.store.getState().measure.on")
          and page.locator(".edge-panel").is_visible())
    page.keyboard.press("m")
    page.click('[data-action="measure-panel-toggle"]')
    settle(page, ".measure-panel", state="hidden")
    check("the ruler button hides the panel and ends measure mode", page.locator(".measure-panel").is_hidden()
          and not page.evaluate("() => CS.app.store.getState().measure.on"))
    page.keyboard.press("g")
    settle(page, ".measure-panel")
    check("G shows the panel again", page.locator(".measure-panel").is_visible())
    check("the measure and edges panels stay clear of the minimap and the preview",
          not any(boxes_overlap(page, a, b) for a in (".measure-panel", ".edge-panel") for b in (".minimap", ".mini-preview"))
          and not boxes_overlap(page, ".measure-panel", ".edge-panel"))
    ctx.close()


def phone_mode(browser, image: Path, truth, shots: Path | None) -> None:
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    watch(page, expect_network_errors=True)  # static mode: /api/ping answers 404, then the default backend address is probed
    page.goto(static_url + "picker.html")
    page.set_input_files('[data-role="file"]', str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    page.wait_for_timeout(200)
    if page.locator("dialog[open]").count():
        page.click("dialog .dialog__button:has-text('Start fresh')")
    place(page, truth, tap=True)
    check("taps place points on a phone", counts(page) == [2, 2, 2, 2], str(counts(page)))
    arrow = lambda: page.evaluate("() => getComputedStyle(document.querySelector('.side-panel__collapse'), '::before').content")  # noqa: E731
    check("the collapsed bottom sheet shows an up arrow", arrow() == '"▴"', arrow())
    page.tap('.side-panel [data-role="collapse"]')
    check("the open bottom sheet shows a down arrow", arrow() == '"▾"', arrow())
    page.tap('.side-panel [data-role="collapse"]')
    pick_aid(page, "preview")
    page.wait_for_timeout(300)
    page.tap('[data-action="measure-panel-toggle"]')
    page.wait_for_timeout(200)
    check("phone: the edges and measure panels stay clear of each other, the minimap, the preview and the toolbar",
          page.locator(".measure-panel").is_visible() and page.locator(".edge-panel").is_visible()
          and not boxes_overlap(page, ".measure-panel", ".edge-panel")
          and not any(boxes_overlap(page, a, o) for a in (".measure-panel", ".edge-panel") for o in (".minimap", ".mini-preview", ".toolbar")))
    for panel in (".edge-panel", ".measure-panel"):
        check_lines(page, check, panel)
    if shots:
        page.screenshot(path=str(shots / "11_phone.png"))
    page.tap('[data-action="helpers-toggle"]')
    settle(page, ".helper-panel")
    check("phone: the helpers panel fits between the edges and the measure panel",
          boxes_apart(page, [".edge-panel", ".helper-panel", ".measure-panel", ".mini-preview", ".toolbar"]))
    if shots:
        page.screenshot(path=str(shots / "11_phone_helpers.png"))
    page.tap('[data-action="helpers-toggle"]')
    settle(page, ".helper-panel", state="hidden")
    # measuring by tap: Remove last and Clear stand in for the right click and Esc
    n0 = counts(page)
    page.tap('.measure-panel [data-combo="measure"] [data-role="main"]')
    box = page.locator(".viewer__canvas").bounding_box()
    for fx, fy in ((0.4, 0.45), (0.6, 0.55)):
        page.touchscreen.tap(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
        page.wait_for_timeout(100)
    hint = page.text_content('[data-role="status"]') or ""
    check("phone: the status bar names the panel buttons, not the right click", "Remove last" in hint and "Right click" not in hint, hint)
    page.tap('.measure-panel [data-action="measure-remove-last"]')
    m = page.evaluate("() => CS.app.store.getState().measure")
    check("phone: taps measure, Remove last removes one point", counts(page) == n0 and m["on"] and len(m["points"]) == 1, str(m))
    page.tap('.measure-panel [data-action="measure-clear"]')
    page.wait_for_timeout(100)
    check("phone: Clear removes the rest and hides the buttons", not page.evaluate("() => CS.app.store.getState().measure.points")
          and page.locator('.measure-panel [data-action="measure-clear"]').is_hidden())
    check("phone: the status bar stays clear of the minimap", page.locator(".status-bar").is_visible() and not boxes_overlap(page, ".status-bar", ".minimap"))
    ctx.close()


def laptop_mode(browser, image: Path, truth, shots: Path | None) -> None:
    """1280 px wide: no toolbar scrollbar; combo buttons, help, negative margin, card mask."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 760})
    page = ctx.new_page()
    watch(page, expect_network_errors=True)  # static mode: /api/ping answers 404, then the default backend address is probed
    page.goto(static_url + "picker.html")
    page.evaluate("() => localStorage.clear()")
    tb = page.evaluate("() => { const t = document.querySelector('.toolbar'); return [t.scrollWidth, t.clientWidth]; }")
    check("no toolbar scrollbar at 1280 px", tb[0] <= tb[1], f"scrollWidth {tb[0]}, clientWidth {tb[1]}")
    page.set_input_files('[data-role="file"]', str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    page.wait_for_timeout(200)
    place(page, truth)
    aid = lambda: page.evaluate("() => { const s = CS.app.store.getState(); return [s.mask, s.preview]; }")  # noqa: E731
    page.click('[data-combo="aid"] [data-role="main"]')
    check("the aid button cycles: fade outside -> fade card", aid() == ["inside", False], str(aid()))
    page.keyboard.press("a")
    check("key A cycles to the preview", aid() == ["off", True], str(aid()))
    page.click('[data-combo="line-mode"] [data-role="toggle"]')
    check("the lines menu opens", page.locator('.combo-button__menu[data-combo="line-mode"]:not([hidden])').count() == 1)
    page.click('.combo-button__menu[data-combo="line-mode"] [data-value="segments"]')
    check("the lines menu sets the mode", page.evaluate("() => CS.app.store.getState().lineMode") == "segments")
    check("the menu closes", page.locator(".combo-button__menu:not([hidden])").count() == 0)
    pick_aid(page, "inside")
    page.wait_for_timeout(100)
    if shots:
        page.screenshot(path=str(shots / "12_laptop_fade_card.png"))

    native = page.evaluate("() => CS.warp.nativeWidth(CS.picker.derive(CS.app.store.getState()).quad)")
    check("no reset button at the original resolution", page.locator('[data-reset="width"]').is_hidden())
    page.select_option('[name="resolution"]', "300")
    page.wait_for_timeout(500)
    check("300 dpi sets the card width to 744 px", page.input_value('[name="width"]') == "744" and output_size(page) == [False, 744, 1039],
          str(output_size(page)))
    check("a changed resolution offers a reset", page.locator('[data-reset="width"]').is_visible())
    upscaled = 744 > native * 1.02
    check("an upscale is flagged" if upscaled else "no upscale warning at 300 dpi",
          page.locator('[data-role="upscale"]').is_visible() == upscaled, f"photo {native} px")
    page.fill('[name="margin"]', "-20")
    page.dispatch_event('[name="margin"]', "change")
    page.wait_for_timeout(500)
    check("a negative margin crops: 704x999", output_size(page) == [False, 704, 999], str(output_size(page)))
    size = page.text_content('[data-role="size"]') or ""
    check("the image size and dpi are shown", size == "Image size 704 × 999 px · 300 dpi", size)
    page.fill('[name="width"]', "2000")
    check("typing a width selects Custom", page.input_value('[name="resolution"]') == "custom")
    page.wait_for_timeout(500)
    check("upscaling warns", page.locator('[data-role="upscale"]').is_visible(), page.text_content('[data-role="upscale"]') or "")
    page.click('[data-reset="width"]')
    page.wait_for_timeout(500)
    check("reset returns to the original resolution (margin kept)", page.input_value('[name="resolution"]') == "original"
          and output_size(page)[1] == native - 40 and page.locator('[data-reset="width"]').is_hidden()
          and page.locator('[data-reset="margin"]').is_visible() and page.locator('[data-role="upscale"]').is_hidden(), str(output_size(page)))
    check("the corner radius is off without transparency", page.is_disabled('[name="radius"]'))
    page.click('[data-reset="margin"]')  # margin 0: the card's corner is the image's corner
    page.check('[name="transparent"]')
    page.wait_for_timeout(500)
    alpha = lambda: page.evaluate("""() => { const c = document.querySelector('.preview-panel__canvas');
        return c.getContext('2d').getImageData(1, 1, 1, 1).data[3]; }""")  # noqa: E731
    check("100 % radius: the corner pixel is transparent", page.is_enabled('[name="radius"]') and alpha() == 0, str(alpha()))
    page.fill('[name="radius"]', "0")
    page.wait_for_timeout(500)
    check("0 % radius: a square corner", alpha() == 255 and page.locator('[data-reset="radius"]').is_visible(), str(alpha()))
    check("the radius info shows px and mm", (page.text_content('[data-role="radius-info"]') or "").startswith("= 0.0 px"),
          page.text_content('[data-role="radius-info"]') or "")
    page.click('[data-reset="radius"]')
    page.uncheck('[name="transparent"]')

    # Fill missing strip: the same outline moved beyond the left border of the photo, by a little and by a lot
    def beyond(share: float) -> None:
        page.evaluate("""(share) => { const q = CS.picker.derive(CS.app.store.getState()).quad, by = Math.max(q[0].x, q[3].x) + share * (q[1].x - q[0].x);
            CS.app.store.dispatch({ type: 'adoptQuad', quad: q.map((p) => ({ x: p.x - by, y: p.y })), detected: false }); }""", share)

    def fill_says(name: str, text: str, alpha: int) -> None:
        """Wait for the hint and the alpha value of the middle of the left side."""
        now = """() => { const c = document.querySelector('.preview-panel__canvas');
            return [document.querySelector('[data-role="fill-info"]').textContent, c.getContext('2d').getImageData(1, c.height >> 1, 1, 1).data[3]]; }"""
        try:
            page.wait_for_function(f"([text, alpha]) => {{ const [t, a] = ({now})(); return (text ? t.includes(text) : !t) && a === alpha; }}", arg=[text, alpha], timeout=5000)
            check(name, True)
        except PlaywrightTimeout:
            check(name, False, str(page.evaluate(now)))

    whole = page.evaluate("() => CS.picker.derive(CS.app.store.getState()).quad")
    check("Fill missing strip is off by default", not page.is_checked('[name="fill"]'))
    page.check('[name="fill"]')
    fill_says("fill: nothing is missing of a whole card", "nothing is missing", 255)
    beyond(0.03)
    fill_says("fill: a narrow strip outside the photo is made up", "% of the card is made up", 255)
    check("fill: Continue in says so", "missing strip filled" in page.evaluate("() => CS.app.shown().made.about"))
    page.uncheck('[name="fill"]')
    fill_says("fill off: the strip is transparent", "", 0)
    page.check('[name="fill"]')
    beyond(0.12)
    fill_says("fill: a wide strip is left alone, which is said", "more than 6 %", 0)
    page.uncheck('[name="fill"]')
    page.evaluate("(quad) => CS.app.store.dispatch({ type: 'adoptQuad', quad, detected: false })", whole)
        # like the browser restoring form fields on reload: the values change without an input event
    page.evaluate("() => { document.querySelector('[name=resolution]').value = 'custom'; document.querySelector('[name=width]').value = '300'; }")
    page.evaluate("() => CS.app.store.dispatch({ type: 'addPoint', edge: 'top', x: 300, y: 300 })")  # re-renders the output
    page.wait_for_timeout(500)
    check("restored fields without an event still offer the reset", page.locator('[data-reset="width"]').is_visible())
    page.click('[data-reset="width"]')

    page.evaluate("() => document.activeElement.blur()")  # keys in a field are not shortcuts
    page.keyboard.press("?")
    check("? opens the help", page.locator("dialog[open] .help__list").count() >= 1)
    drawn = page.evaluate("""() => { const name = e => e.textContent.replace('▾', '').split(':')[0].trim();
        const real = new Set([...document.querySelectorAll('button')].map(name)), all = [...document.querySelectorAll('.help__button')];
        return { n: all.length, unknown: all.map(name).filter(t => t && !real.has(t)), icons: all.filter(e => e.querySelector('svg > path')).length }; }""")
    check("the buttons drawn in the help are named like the real ones", drawn["n"] > 20 and drawn["unknown"] == [] and drawn["icons"] == 3, str(drawn))
    higher = page.evaluate("""() => { const items = [...document.querySelectorAll('dialog[open] li')], h = () => items.map(e => e.getBoundingClientRect().height);
        const all = [...document.querySelectorAll('.help__button, .help__chip')], a = h();
        for (const e of all) e.style.marginBlock = '-9px';  // as good as no height
        const b = h();
        for (const e of all) e.removeAttribute('style');
        return a.filter((v, i) => v - b[i] > 0.1).length; }""")
    check("the drawn buttons make no text line higher", higher == 0, f"{higher} items")
    if shots:
        page.screenshot(path=str(shots / "13_help.png"))
    fit = page.evaluate("""() => { const d = document.querySelector('dialog[open]');
        return [d.scrollHeight - d.clientHeight, d.scrollWidth - d.clientWidth, d.scrollTop, d.scrollLeft]; }""")
    check("the help fits the width at 1280x760 and opens at the top (scrolling down is fine)", fit[1] == 0 and fit[2:] == [0, 0],
          f"overflow y, x, scroll: {fit}")
    page.click("dialog[open] .dialog__close")
    page.click('[data-action="help"]')
    check("the help button opens the help", page.locator("dialog[open] .help__item").count() >= 5)
    page.mouse.click(5, 400)  # the backdrop
    check("a click outside closes the help", page.locator("dialog[open]").count() == 0)

    side = lambda: page.evaluate("() => CS.app.store && document.querySelector('.side-panel').getBoundingClientRect().width")  # noqa: E731
    w_open = side()
    page.click('.side-panel [data-role="collapse"]')
    w_closed = side()
    check("the panel handle collapses the side panel to its tab strip", w_closed < 60 < w_open, f"{w_open:.0f} -> {w_closed:.0f} px")
    page.click('.side-panel [data-tab-button="info"]')
    check("a tab of the collapsed panel opens it", side() == w_open and page.locator('.info-panel:not([hidden])').count() == 1)
    ctx.close()


def button_keys(pw, browser, image: Path, truth, shots: Path | None) -> None:
    """The keys of the buttons and the key hints (a tap on Alt), in Chromium and, if it is installed, in Firefox."""
    firefox = None
    if Path(pw.firefox.executable_path).exists():
        firefox = pw.firefox.launch()
    else:
        print("   (Firefox is not installed: skipped; uv run --group e2e playwright install firefox)")
    for name, b in (("Chromium", browser), ("Firefox", firefox)):
        if b is not None:
            button_keys_in(name, b, image, truth, shots)
    if firefox:
        firefox.close()


def button_keys_in(name: str, browser, image: Path, truth, shots: Path | None) -> None:
    ctx = browser.new_context(viewport={"width": 1280, "height": 760})
    page = ctx.new_page()
    watch(page, expect_network_errors=True)
    page.goto(static_url + "picker.html")
    page.evaluate("() => localStorage.clear()")
    key = page.keyboard
    hints = lambda: page.evaluate("() => [...document.querySelectorAll('.key-hints__key')].map(e => e.textContent)")  # noqa: E731
    state = lambda expr: page.evaluate("() => { const s = CS.app.store.getState(); return " + expr + "; }")  # noqa: E731
    points = "Object.values(s.points).flat().length"

    def ok(text: str, good: bool, detail: str = "") -> None:
        check(f"{text} ({name})", good, detail)

    key.press("Alt")
    ok("without an image, only the buttons that work show a key", {"Ctrl+O", "?", "L"} <= set(hints()) and not {"Ctrl+S", "H", "T", "1"} & set(hints()), str(hints()))
    key.press("Alt")
    key.press("Control+s")
    ok("Ctrl+S without an outline only says so", "Nothing to save" in (page.locator(".toast").last.text_content() or ""))
    with page.expect_file_chooser() as chooser:
        key.press("Control+o")
    chooser.value.set_files(str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    ok("Ctrl+O opens an image", True)
    place(page, truth)
    page.evaluate("() => CS.app.store.dispatch({ type: 'setShowMeasure', show: true })")
    page.wait_for_function("() => !document.querySelector('.measure-panel').hidden && !document.querySelector('[data-combo=export] button').disabled")

    # the hints (zoomed in: only then there is a button to fit the image)
    key.press("+")
    page.wait_for_selector('.minimap [data-action="fit"]')
    key.press("Alt")
    shown = hints()
    ok("a tap on Alt shows the keys on the buttons", {"Ctrl+O", "Ctrl+Z", "Ctrl+S", "H", "L", "A", "?", "B", "1", "4", "E", "S", "G", "M", "Z", "X", "C", "F", "P"} <= set(shown), str(shown))
    ok("a disabled button shows none", "Ctrl+Y" not in shown and "Ctrl+Z / Y" not in shown)
    apart = page.evaluate("""() => { const r = [...document.querySelectorAll('.key-hints__key')].map(e => [e.textContent, e.getBoundingClientRect()]);
        return r.filter(([, a]) => a.left < 0 || a.right > innerWidth || a.bottom > innerHeight).map(x => x[0]).concat(
          r.flatMap(([n, a], i) => r.slice(i + 1).filter(([, b]) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom).map(([m]) => n + '/' + m))); }""")
    ok("the key caps do not overlap and stay in the window", apart == [], str(apart))
    if shots:
        page.screenshot(path=str(shots / f"14_key_hints_{name.lower()}.png"))
    lines = state("s.lineMode")
    key.press("l")
    ok("the next key does its job and hides the hints", hints() == [] and state("s.lineMode") != lines)
    key.press("Alt")
    key.press("Alt")
    ok("a second tap hides them", hints() == [])
    page.evaluate("() => CS.app.store.dispatch({ type: 'select', selection: { kind: 'corner', name: 'TL' } })")
    key.press("Alt")
    key.press("Escape")
    ok("Esc first only hides them", hints() == [] and state("!!s.selected"))
    key.press("Escape")
    ok("the next Esc deselects", not state("!!s.selected"))
    key.press("Alt")
    n = state(points)
    key.press("Control+z")
    page.wait_for_function("() => !document.querySelector('[data-history=redo] button').disabled")
    ok("Ctrl+Z works while they are shown", state(points) < n and hints() == [])
    key.press("Alt")
    ok("undo and redo share a key cap", "Ctrl+Z / Y" in hints() and "Ctrl+Y" not in hints(), str(hints()))
    page.mouse.click(1000, 745)  # the side panel's empty end
    ok("a click hides them", hints() == [])
    key.press("Control+y")
    lines = state("s.lineMode")
    key.press("Alt+l")
    ok("Alt with another key is no tap, and not that key alone", hints() == [] and state("s.lineMode") == lines)
    key.down("Alt")
    page.mouse.click(1000, 745)
    key.up("Alt")
    ok("Alt with a click is no tap", hints() == [])
    key.down("Alt")
    page.evaluate("() => window.dispatchEvent(new Event('blur'))")
    key.up("Alt")
    ok("Alt+Tab is no tap", hints() == [])

    # the new keys
    n = state(points)
    key.press("e")
    ok("E puts the edges on the image border", state(points) == 8 and state("s.points.top[0].y") < 1, f"{n} -> {state(points)}")
    key.press("Control+z")
    page.evaluate("""() => { window.clicked = []; for (const [k, q] of [['n', '[data-action="hint-toggle"]'], ['t', '[data-combo="adopt"] [data-role="main"]'], ['d', '[data-action="detect"]']]) {
        const el = document.querySelector(q); el.hidden = false; el.disabled = false;
        el.addEventListener('click', e => { window.clicked.push(k); e.stopImmediatePropagation(); }, true); } }""")
    page.evaluate("() => { document.querySelector('[data-combo=\"adopt\"]').hidden = false; }")
    for k in "ntd":
        key.press(k)
    ok("N, T and D click Hint, Adopt and Detect", page.evaluate("() => window.clicked") == ["n", "t", "d"], str(page.evaluate("() => window.clicked")))
    page.focus('[name="width"]')
    key.press("n")
    ok("in a field a single key is not a shortcut", page.evaluate("() => window.clicked.length") == 3)
    key.press("Alt")
    ok("in a field Alt shows no hints", hints() == [])
    page.locator('[name="width"]').select_text()  # also removes the n, which Firefox accepts in number fields
    key.type("300")
    with page.expect_download() as dl:
        key.press("Control+s")
    path = Path(dl.value.path())
    size = [int.from_bytes(path.read_bytes()[i:i + 4], "big") for i in (16, 20)]  # the PNG header
    ok("Ctrl+S saves from a field, with the typed width", size[0] == 300, str(size))
    ok("the field keeps the focus", page.evaluate("() => document.activeElement.name") == "width")
    page.evaluate("() => document.activeElement.blur()")
    key.press("?")
    key.press("Alt")
    ok("in a dialog Alt shows no hints", hints() == [])
    listed = page.evaluate("() => [...document.querySelectorAll('.help__column--keys kbd')].map(e => e.textContent)")
    ok("the help lists the keys on the buttons", {k for h in shown for k in h.replace("−", "-").replace(" ", "+").split("+") if k} - {"2", "3"} <= set(listed), str(listed))
    ctx.close()


def navigation(browser, image: Path) -> None:
    """Pan and zoom: drags (mouse, touch) and trackpad swipes pan; wheel notches and pinches zoom."""
    for touch in (False, True):
        ctx = browser.new_context(viewport={"width": 390, "height": 844} if touch else {"width": 1200, "height": 800},
                                  has_touch=touch, is_mobile=touch)
        page = ctx.new_page()
        watch(page, expect_network_errors=True)  # static mode: /api/ping answers 404, then the default backend address is probed
        page.goto(static_url + "picker.html")
        page.evaluate("() => localStorage.clear()")
        page.set_input_files('[data-role="file"]', str(image))
        page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
        page.wait_for_timeout(200)
        box = page.locator(".viewer__canvas").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        view = lambda: page.evaluate("() => CS.app.viewer.getView()")  # noqa: E731
        v0 = view()
        if touch:
            cdp = ctx.new_cdp_session(page)
            send = lambda t, pts: cdp.send("Input.dispatchTouchEvent", {  # noqa: E731
                "type": t, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)]})
            send("touchStart", [(cx, cy)])
            for k in range(1, 11):
                send("touchMove", [(cx + 8 * k, cy + 5 * k)])
            send("touchEnd", [])
        else:
            page.mouse.move(cx, cy)
            page.mouse.down()
            page.mouse.move(cx + 80, cy + 50, steps=10)
            page.mouse.up()
            vl = view()
            npts = page.evaluate("() => Object.values(CS.app.store.getState().points).flat().length")
            check("a left drag on the background neither pans nor places a point", vl == v0 and npts == 0, f"{vl} vs {v0}")
            page.mouse.down(button="right")
            page.mouse.move(cx + 160, cy + 100, steps=10)
            page.mouse.up(button="right")
        v1 = view()
        n = page.evaluate("() => Object.values(CS.app.store.getState().points).flat().length")
        kind = "touch" if touch else "mouse (right button)"
        check(f"{kind} drag pans without placing a point", (round(v1["tx"] - v0["tx"]), round(v1["ty"] - v0["ty"])) == (80, 50) and n == 0)
        if not touch:
            page.mouse.click(cx, cy)
            page.mouse.click(cx, cy, button="right")
            page.wait_for_timeout(150)
            check("a right click on a point neither opens its menu nor pans", page.locator(".radial-menu--open").count() == 0 and view() == v1)
            blocked = page.evaluate("""() => [...document.querySelectorAll('.viewer__canvas, .loupe, .radial-menu, .minimap')].map(el => {
                const e = new MouseEvent('contextmenu', {bubbles: true, cancelable: true}); el.dispatchEvent(e); return e.defaultPrevented; })""")
            check("the browser menu is suppressed over the whole viewer", len(blocked) >= 3 and all(blocked), str(blocked))
            page.keyboard.press("Control+z")
        if not touch:
            def step(fn):
                a = view()
                fn()
                page.wait_for_timeout(400)  # past the trackpad stickiness window
                z = view()
                return z["scale"] / a["scale"], (round(z["tx"] - a["tx"]), round(z["ty"] - a["ty"]))
            page.mouse.move(cx, cy)
            f, d = step(lambda: page.mouse.wheel(30, 20))
            check("trackpad diagonal swipe pans", f == 1 and d == (-30, -20), f"{f:.3f} {d}")
            f, d = step(lambda: page.mouse.wheel(0, 20))
            check("trackpad vertical swipe pans", f == 1 and d == (0, -20), f"{f:.3f} {d}")
            f, d = step(lambda: page.mouse.wheel(0, -100))
            check("mouse wheel notch zooms", f > 1.05, f"x{f:.3f}")

            def pinch():
                page.keyboard.down("Control")
                page.mouse.wheel(0, -10)
                page.keyboard.up("Control")
            f, d = step(pinch)
            check("trackpad pinch (ctrl+wheel) zooms", f > 1.05, f"x{f:.3f}")

        # the menu of a point goes as soon as the photo or the point moves away from under it
        page.evaluate("() => CS.app.viewer.fit()")
        tap = page.touchscreen.tap if touch else page.mouse.click
        tap(cx, cy)
        wait_points(page, 1)

        def spot():
            p = page.evaluate("() => CS.app.viewer.toScreen(Object.values(CS.app.store.getState().points).flat()[0])")
            return box["x"] + p["x"], box["y"] + p["y"]

        def opened() -> bool:
            """Whether the menu is there and stays: its buttons are in place, a late click of the tap is over."""
            settle(page, ".radial-menu--open .radial-menu__item")
            page.wait_for_function("() => document.querySelector('.radial-menu').getAnimations({ subtree: true }).length === 0")
            page.wait_for_timeout(300)
            return page.locator(".radial-menu--open").count() == 1

        def drag(x, y, button="left"):
            """A drag of 60, 40 px from there: one finger, or the mouse."""
            if touch:
                send("touchStart", [(x, y)])
                for k in range(1, 6):
                    send("touchMove", [(x + 12 * k, y + 8 * k)])
                send("touchEnd", [])
            else:
                page.mouse.move(x, y)
                page.mouse.down(button=button)
                page.mouse.move(x + 60, y + 40, steps=5)
                page.mouse.up(button=button)

        def two_fingers():
            for t, d in (("touchStart", 40), ("touchMove", 50), ("touchMove", 60)):
                send(t, [(cx - d, cy + 150), (cx + d, cy + 150)])
            send("touchEnd", [])

        moves = {"a swipe": lambda: drag(cx - 100, cy + 150), "a pinch": two_fingers} if touch else {
            "a right drag": lambda: drag(cx - 100, cy + 150, "right"),
            "a wheel zoom": lambda: (page.mouse.move(cx - 100, cy + 150), page.mouse.wheel(0, -100)),
            "a trackpad swipe": lambda: (page.mouse.move(cx - 100, cy + 150), page.wait_for_timeout(400), page.mouse.wheel(30, 20))}
        moves |= {"dragging the point": lambda: drag(*spot()), "undo in the toolbar": lambda: page.click('[data-action="undo"]')}
        # touch: the browser sends a click after the tap, when the opening menu's buttons are still at the finger
        n = counts(page)
        tap(*spot())
        check(f"{kind}: the tap that opens a point's menu presses none of its buttons", opened() and counts(page) == n, f"{n} -> {counts(page)}")
        page.keyboard.press("Escape")
        for what, move in moves.items():
            tap(*spot())
            opened()
            before = spot()
            move()
            try:
                page.wait_for_function("() => !document.querySelector('.radial-menu--open')", timeout=2000)
                closed = True
            except PlaywrightTimeout:
                closed = False
                page.keyboard.press("Escape")
            check(f"{kind}: {what} closes the point's menu", closed and spot() != before, f"closed: {closed}, {before} -> {spot()}")
        ctx.close()


def reconnect(browser, ann: Path) -> None:
    port = free_port()
    srv = start_server(port, ann)
    try:
        ctx = browser.new_context(viewport={"width": 1300, "height": 850})
        page = ctx.new_page()
        watch(page, expect_network_errors=True)  # the pings fail while the backend is down
        page.goto(f"http://127.0.0.1:{port}/picker.html")
        page.wait_for_selector(".backend-group--connected", timeout=10000)
        check("connected", True)
        srv.terminate()
        srv.wait(10)
        t0 = time.time()
        page.click('[data-action="bridge-check"]')
        page.wait_for_selector(".backend-group--reconnecting", timeout=10000)
        check("amber when the backend stops", True, f"{time.time() - t0:.1f} s")
        page.wait_for_selector(".backend-group--offline", timeout=60000)
        check("grey after the fast retries", True, f"{time.time() - t0:.1f} s after stop")
        failures = page.evaluate("() => CS.app.store.getState().bridge.failures")
        check("6 failed pings before offline", failures == 6, str(failures))
        srv = start_server(port, ann)
        check("stays offline until the next slow ping", page.locator(".backend-group--offline").count() == 1)
        page.click('[data-action="bridge-check"]')
        page.wait_for_selector(".backend-group--connected", timeout=10000)
        check("a manual check reconnects", True)
        ctx.close()
    finally:
        srv.terminate()
        srv.wait(10)


def synthetic_photos(folder: Path) -> tuple[Path, Path]:
    """Stand-ins for the example photos, with links.jsonl and annotations.jsonl next to them: one card
    seen at a slight angle and a little bent (annotated), two cards side by side, an official scan.
    Returns the photos of the one and of the two cards."""
    import cv2
    import numpy as np

    sys.path.insert(0, str(ROOT / "tests" / "python"))
    from test_card_straightener import fake_card
    from test_cards import layout, paste, table

    from card_straightener.synth import bend_card

    folder.mkdir()
    one, two, scan = folder / "one.jpg", folder / "two.webp", folder / "scan.png"
    quad = [[188.2, 82.1], [763.8, 64.3], [776.0, 892.6], [183.8, 890.6]]
    img = table((959, 960))
    paste(img, bend_card(fake_card(), -0.012), np.array(quad))
    cv2.imwrite(str(one), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
    cv2.imwrite(str(two), layout(2, 1, card_w=500, tilt=2.0)[0], [cv2.IMWRITE_WEBP_QUALITY, 95])
    cv2.imwrite(str(scan), fake_card())
    links = [{"name": one.name, "url": "https://example.org/one.jpg", "page": "https://example.org/one", "tags": ["custom"]},
             {"name": two.name, "url": "https://example.org/two.webp", "tags": ["custom", "multiple"], "number": 2},
             {"name": scan.name, "url": "https://example.org/scan.png", "official": True}]
    (folder / "links.jsonl").write_text("".join(json.dumps(x) + "\n" for x in links))
    (folder / "annotations.jsonl").write_text(json.dumps({"path": str(one), "quad": quad, "note": ""}) + "\n")
    return one, two


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--image", default="examples/image07.jpg", help="annotated example photo (relative to the project)")
    p.add_argument("--synthetic", action="store_true", help="use photos made here instead of the examples (CI)")
    p.add_argument("--sections", nargs="+", choices=SECTIONS, metavar="NAME", help=f"run only these: {', '.join(SECTIONS)}")
    p.add_argument("--skip-reconnect", action="store_true", help="skip the ~40 s reconnect check")
    p.add_argument("--shots", type=Path, help="write screenshots to this folder")
    args = p.parse_args()

    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)

    global static_url, photos
    with tempfile.TemporaryDirectory() as td, StaticServer() as static_url:
        tmp = Path(td).resolve()
        ann = tmp / "annotations.jsonl"

        # The photos: `args.image` and `two_cards` as the bridge names them (relative to the project, or absolute).
        two_cards, reference = "examples/image24.webp", ROOT / "data" / "annotations.jsonl"
        if args.synthetic:
            photos = tmp / "photos"
            args.image, two_cards = map(str, synthetic_photos(photos))
            reference = photos / "annotations.jsonl"
        image = ROOT / args.image
        rows = [json.loads(line) for line in reference.read_text().splitlines() if line.strip() and not line.startswith("#")]
        truth = next((r["quad"] for r in rows if r["path"] == args.image), None)
        if not image.exists() or truth is None:
            print(f"needs {args.image} in examples/ and in data/annotations.jsonl (or --synthetic)", file=sys.stderr)
            return 2
        # without the saved cards of the photo with two cards: the sections cards and saved annotate it from the start
        ann.write_text("".join(line for line in reference.read_text().splitlines(keepends=True) if f'"{two_cards}"' not in line))

        port = free_port()
        srv = start_server(port, ann)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                base = f"http://127.0.0.1:{port}"
                run = {
                    "bridge": lambda: bridge_mode(browser, base, args.image, truth, ann, args.shots),
                    "measuring": lambda: measuring(browser, base, args.image, truth, args.shots),
                    "upload": lambda: upload_mode(browser, base, image),
                    "static": lambda: static_mode(browser, image, truth, tmp, args.shots),
                    "corners": lambda: corner_kinds(browser, image, truth, args.shots),
                    "helpers": lambda: helpers(browser, image, truth, args.shots),
                    "cards": lambda: several_cards(browser, base, two_cards),
                    "saved": lambda: saved_cards(browser, base, ann, two_cards),
                    "edges": lambda: edge_grid(browser, image, truth, args.shots),
                    "presets": lambda: presets(browser, base, args.image, truth, args.shots),
                    "navigation": lambda: navigation(browser, image),
                    "laptop": lambda: laptop_mode(browser, image, truth, args.shots),
                    "keys": lambda: button_keys(pw, browser, image, truth, args.shots),
                    "phone": lambda: phone_mode(browser, image, truth, args.shots),
                    "reconnect": lambda: reconnect(browser, ann),
                }
                assert tuple(run) == SECTIONS
                for name in args.sections or SECTIONS:
                    if name == "reconnect" and args.skip_reconnect:
                        continue
                    t0 = time.time()
                    print(f"-- {name}", flush=True)
                    try:
                        run[name]()
                    except Exception:  # the other sections still run
                        traceback.print_exc()
                        check(f"{name}: the section ran to its end", False)
                    print(f"   ({name}: {time.time() - t0:.0f} s)", flush=True)
                browser.close()
        finally:
            srv.terminate()
            srv.wait(10)

    print("browser errors:", errors or "none")
    failed = [k for k, ok in results.items() if not ok]
    print(f"{len(results) - len(failed)}/{len(results)} passed" + (f"; failed: {failed}" if failed else ""))
    return 0 if not failed and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
