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
    finally:
        server.shutdown()
        server.server_close()
