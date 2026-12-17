"""Tests for the web picker's Python side: debug layers, annotation extras, bridge API."""

from __future__ import annotations

import importlib.util
import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from card_straightener.feedback import upsert_annotation  # noqa: E402
from card_straightener.layers import available_layers, render_layer  # noqa: E402
from card_straightener.pipeline import Options, process  # noqa: E402
from card_straightener.synth import make_scene  # noqa: E402
from test_card_straightener import fake_card  # noqa: E402


def load_server_module():
    spec = importlib.util.spec_from_file_location("serve_picker", ROOT / "scripts" / "serve_picker.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def scene_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("picker")
    scene = make_scene(fake_card(), np.random.default_rng(3), (900, 1200), difficulty=0.4)
    cv2.imwrite(str(d / "scene.jpg"), scene.image)
    return d, scene.quad


# --------------------------------------------------------------------------- layers

def test_layers_render_as_bgra(scene_dir):
    d, _ = scene_dir
    r = process(d / "scene.jpg", Options(classify=False))
    names = available_layers(r)
    assert {"edges", "lines", "refined", "foreground", "contours", "candidates", "fit"} <= set(names)
    w, h = r.image.size
    for name in names:
        img = render_layer(r, name)
        assert img.ndim == 3 and img.shape[2] == 4, name
        assert img.dtype == np.uint8, name
        # every layer covers the whole photo (same aspect ratio), and draws something
        assert abs(img.shape[1] / img.shape[0] - w / h) < 0.01, name
        assert img[..., 3].max() > 0, name
    with pytest.raises(KeyError):
        render_layer(r, "nope")


# --------------------------------------------------------------------------- annotations

def test_upsert_annotation_extras(tmp_path):
    a = tmp_path / "ann.jsonl"
    a.write_text("# comment\n")
    upsert_annotation("examples/x.jpg", [[0, 0], [1, 0], [1, 1], [0, 1]], path=a)
    rec = upsert_annotation("examples/x.jpg", [[0, 0], [2, 0], [2, 2], [0, 2]], path=a, checked_by="manual (web picker)",
                            extra={"sha256": "abc", "points": {"top": [[0, 0], [1, 0]]}})
    lines = a.read_text().splitlines()
    assert lines[0] == "# comment" and len(lines) == 2
    row = json.loads(lines[1])
    assert row == rec
    assert row["checked_by"] == "manual (web picker)" and row["sha256"] == "abc" and row["quad"][1] == [2, 0]


# --------------------------------------------------------------------------- bridge

def test_bridge_paths_detect_and_save(scene_dir, tmp_path):
    mod = load_server_module()
    d, truth = scene_dir
    ann = tmp_path / "ann.jsonl"
    bridge = mod.Bridge([d], ann)

    images = bridge.images()["images"]
    assert len(images) == 1 and images[0]["size"] == [900, 1200] and len(images[0]["sha256"]) == 64
    path = str(d / "scene.jpg")

    # path restriction: outside the served folders, or missing
    for bad, status in ((str(ROOT / "src" / "card_straightener" / "__init__.py"), 403), ("/etc/passwd", 403), (str(d / "missing.jpg"), 404), ("", 400)):
        with pytest.raises(mod.BridgeError) as exc:
            bridge.resolve(bad)
        assert exc.value.status == status, bad

    png = bridge.image_png(path)
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    assert img.shape[:2] == (1200, 900)

    det = bridge.detect(path)
    assert np.abs(np.array(det["quad"]) - truth).max() < 0.05 * np.linalg.norm([900, 1200])
    assert {layer["name"] for layer in det["layers"]} >= {"edges", "fit"} and len(det["sides"]) == 4
    # the hint's side lines go through the final quad's corners (not the pre-snap refined lines)
    q = np.array(det["quad"])
    for i, side in enumerate(det["sides"]):
        a, b, c = side["line"]
        for corner in (q[i], q[(i + 1) % 4]):
            assert abs(a * corner[0] + b * corner[1] + c) < 1e-6, side["name"]
    layer = cv2.imdecode(np.frombuffer(bridge.layer_png(path, "fit"), np.uint8), cv2.IMREAD_UNCHANGED)
    assert layer.shape[2] == 4

    quad = [[100, 100], [700, 100], [700, 800], [100, 800]]
    res = bridge.save({"path": path, "quad": quad, "points": {"top": [[200, 100], [600, 100]]}, "pinned": {"TL": [100, 100]},
                       "note": "test"})
    row = json.loads(ann.read_text().splitlines()[-1])
    assert row["quad"] == quad and row["points"]["top"] == [[200, 100], [600, 100]] and row["pinned"] == {"TL": [100, 100]}
    assert row["sha256"] == images[0]["sha256"] and row["checked_by"] == "manual (web picker)" and "saved_at" in row
    assert res["annotation"] == row
    assert bridge.picks(row["sha256"])["annotation"] == row
    assert bridge.images()["images"][0]["annotation"] == row
    with pytest.raises(mod.BridgeError):
        bridge.save({"path": path, "quad": [[0, 0], [1, 1]]})
    bridge.cleanup()


def test_bridge_temporary_upload(scene_dir, tmp_path):
    mod = load_server_module()
    d, truth = scene_dir
    bridge = mod.Bridge([d], tmp_path / "ann.jsonl")
    data = (d / "scene.jpg").read_bytes()
    up = bridge.upload(data, "my photo (1).JPG")
    assert up["kept"] is False and up["name"].startswith("my_photo_1-") and up["name"].endswith(".jpg")
    assert bridge.upload(data, "other name.jpg")["path"] == up["path"]  # same content: same file
    det = bridge.detect(up["path"])  # the pipeline runs on the uploaded copy
    assert np.abs(np.array(det["quad"]) - truth).max() < 0.05 * np.linalg.norm([900, 1200])
    assert len(bridge.images()["images"]) == 1  # temporary uploads are not listed
    with pytest.raises(mod.BridgeError) as exc:  # not kept: no annotation pointing at a vanishing file
        bridge.save({"path": up["path"], "quad": [[100, 100], [700, 100], [700, 800], [100, 800]]})
    assert exc.value.status == 409
    for bad in (b"", b"not an image"):
        with pytest.raises(mod.BridgeError) as exc:
            bridge.upload(bad, "x.jpg")
        assert exc.value.status in (400, 415)
    folder = bridge.uploads
    assert folder.is_dir()
    bridge.cleanup()
    assert not folder.exists()


def test_bridge_kept_upload(scene_dir, tmp_path):
    mod = load_server_module()
    d, _ = scene_dir
    keep = tmp_path / "uploads"
    bridge = mod.Bridge([d], tmp_path / "ann.jsonl", uploads=keep)
    up = bridge.upload((d / "scene.jpg").read_bytes(), "card.jpg")
    assert up["kept"] is True and (keep / up["name"]).is_file()
    assert any(im["name"] == up["name"] for im in bridge.images()["images"])  # listed like the served folders
    quad = [[100, 100], [700, 100], [700, 800], [100, 800]]
    row = bridge.save({"path": up["path"], "quad": quad})["annotation"]
    assert row["quad"] == quad
    # annotations of uploads stay next to them; the reference set is untouched
    assert not (tmp_path / "ann.jsonl").exists()
    assert json.loads((keep / "annotations.jsonl").read_text().splitlines()[-1])["quad"] == quad
    assert bridge.picks(row["sha256"])["annotation"] == row
    assert next(im for im in bridge.images()["images"] if im["name"] == up["name"])["annotation"] == row
    bridge.save({"path": str(d / "scene.jpg"), "quad": quad})  # a served image still goes to the reference set
    assert json.loads((tmp_path / "ann.jsonl").read_text().splitlines()[-1])["path"].endswith("scene.jpg")
    bridge.cleanup()
    assert (keep / up["name"]).is_file()  # a kept folder is never removed


def test_hint_sides_follow_the_final_quad():
    mod = load_server_module()

    class Side:
        def __init__(self, name, line):
            self.name, self.line, self.support, self.bend = name, line, 0.9, 0.0

    quad = [[100, 100], [500, 100], [500, 700], [100, 700]]
    refined = [Side("top", [0, 1, -130]), Side("right", [1, 0, -500]), Side("bottom", [0, 1, -700]), Side("left", [1, 0, -100])]
    sides = mod.hint_sides(quad, refined)  # the top was snapped 30 px outwards after refining
    assert [s["name"] for s in sides] == ["top", "right", "bottom", "left"]
    assert sides[0]["offset"] == 30.0 and sides[1]["offset"] == 0.0
    a, b, c = sides[0]["line"]
    assert abs(a) < 1e-9 and abs(abs(b) - 1) < 1e-9 and abs(c / b + 100) < 1e-9  # y = 100


def test_bridge_http(scene_dir, tmp_path):
    mod = load_server_module()
    d, _ = scene_dir
    bridge = mod.Bridge([d], tmp_path / "ann.jsonl")
    server = ThreadingHTTPServer(("127.0.0.1", 0), mod.make_handler(bridge, {"127.0.0.1", "localhost"}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with urllib.request.urlopen(base + "/api/ping") as r:
            assert json.load(r)["ok"] is True
        with urllib.request.urlopen(base + "/") as r:  # the static app
            assert b"Card corner picker" in r.read()
        # a save needs a JSON content type (no simple cross-site form posts)
        req = urllib.request.Request(base + "/api/save", data=b"path=x", method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == 415
        # DNS rebinding guard: unexpected Host header
        req = urllib.request.Request(base + "/api/ping", headers={"Host": "evil.example:80"})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == 403
        # upload: raw image bytes only (a form post is refused)
        data = (d / "scene.jpg").read_bytes()
        req = urllib.request.Request(base + "/api/upload", data=data, method="POST",
                                     headers={"Content-Type": "application/octet-stream", "X-Filename": "scene%20copy.jpg"})
        with urllib.request.urlopen(req) as r:
            up = json.load(r)
        assert up["name"].startswith("scene_copy-") and up["kept"] is False
        req = urllib.request.Request(base + "/api/upload", data=data, method="POST",
                                     headers={"Content-Type": "multipart/form-data; boundary=x"})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == 415
    finally:
        server.shutdown()
        server.server_close()
        bridge.cleanup()


def test_outline_samples_lie_on_the_card_edges():
    mod = load_server_module()
    img = np.full((600, 500, 3), 40, np.uint8)
    cv2.rectangle(img, (100, 80), (400, 500), (220, 220, 220), -1)  # card edges: x 100/400, y 80/500
    quad = [[101, 79], [399, 82], [401, 499], [99, 502]]  # a slightly off estimate
    sides = mod.outline_samples(img, quad, max_points=20)
    assert [s["name"] for s in sides] == ["top", "right", "bottom", "left"]
    expect = {"top": (1, 80), "right": (0, 400), "bottom": (1, 500), "left": (0, 100)}
    for s in sides:
        pts = np.asarray(s["points"])
        assert 10 <= len(pts) <= 20
        axis, value = expect[s["name"]]
        assert np.abs(pts[:, axis] - value).max() <= 1.0, (s["name"], pts[:, axis])


def test_bridge_outline_and_samples_saved(scene_dir, tmp_path):
    mod = load_server_module()
    d, _ = scene_dir
    ann = tmp_path / "ann.jsonl"
    bridge = mod.Bridge([d], ann)
    path = bridge.images()["images"][0]["path"]
    out = bridge.outline(path)
    assert len(out["sides"]) == 4 and all(len(s["points"]) >= 2 for s in out["sides"]), out
    assert bridge.outline(path) is not None  # cached
    quad = out["quad"]
    samples = {s["name"]: s["points"][:3] for s in out["sides"]}
    points = {e: [quad[i], quad[(i + 1) % 4]] for i, e in enumerate(["top", "right", "bottom", "left"])}
    bridge.save({"path": path, "quad": quad, "points": points, "pinned": {}, "samples": samples})
    row = [json.loads(line) for line in ann.read_text().splitlines() if line.startswith("{")][-1]
    assert sum(map(len, row["samples"].values())) == 12 and sum(map(len, row["points"].values())) == 8
