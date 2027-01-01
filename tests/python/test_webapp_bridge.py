"""Tests for the web picker's Python side: debug layers, annotation extras, bridge API."""

from __future__ import annotations

import hashlib
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np
import pytest

from card_straightener.feedback import upsert_annotation
from card_straightener.layers import LAYER_GROUPS, available_layers, candidates_legend, render_layer
from card_straightener.pipeline import Options, process
from card_straightener.synth import make_scene
from test_card_straightener import fake_card

ROOT = Path(__file__).resolve().parents[2]

def load_server_module():
    from card_straightener.cli import webapp
    return webapp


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


def test_layer_order_follows_groups(scene_dir):
    """The picker draws layers bottom to top in list order, under group headings: signals (depth
    with them), then outlines, their adjustments, then masks: the fit check, glare and, when computed, the
    occlusion mask on top."""
    d, _ = scene_dir
    r = process(d / "scene.jpg", Options(classify=False, occlusion=True))
    names = available_layers(r)
    assert names[-3:] == ["fit", "glare", "occlusion"]
    groups = [LAYER_GROUPS[n] for n in names]
    assert groups == sorted(groups, key=["signals", "outline", "adjustments", "masks"].index)  # each group in one block
    assert [n for n in names if LAYER_GROUPS[n] == "adjustments"] == ["border snap", "align", "corner anchor"]
    img = render_layer(r, "occlusion")
    assert img.ndim == 3 and img.shape[2] == 4
    r.signals.depth = np.zeros(r.signals.lab.shape[:2], np.float32)  # pretend --depth
    names = available_layers(r)
    assert names[:5] == ["edges", "lines", "foreground", "contours", "depth"] and names[-3:] == ["fit", "glare", "occlusion"]
    plain = available_layers(process(d / "scene.jpg", Options(classify=False)))
    assert plain[-2:] == ["fit", "glare"] and "occlusion" not in plain


def test_candidates_legend_is_json_with_per_side_terms(scene_dir):
    """With --depth a candidate has a per-side term (depth_support, a list): the legend must still serialise."""
    d, _ = scene_dir
    r = process(d / "scene.jpg", Options(classify=False))
    r.candidates[0].terms["depth_support"] = [0.51234, 0.2, np.float64(0.3), 0.4]
    legend = candidates_legend(r)
    assert legend[0]["terms"]["depth_support"] == [0.512, 0.2, 0.3, 0.4]
    json.dumps(legend)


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

def test_bridge_images_official_and_links(scene_dir, tmp_path):
    """The folder's links.jsonl marks official scans and gives the source links."""
    mod = load_server_module()
    d, _ = scene_dir
    folder = tmp_path / "imgs"
    folder.mkdir()
    for name in ("photo.jpg", "scan.jpg", "bare.jpg"):
        (folder / name).write_bytes((d / "scene.jpg").read_bytes())
    (folder / "links.jsonl").write_text("# sources\n"
        + json.dumps({"name": "photo.jpg", "url": "https://x.test/p.jpg", "page": "https://x.test/item",
                     "tags": ["custom", "multiple"], "number": 2}) + "\n"
        + json.dumps({"name": "scan.jpg", "url": "https://x.test/s.png", "official": True}) + "\n")
    images = {im["name"]: im for im in mod.Bridge([folder], tmp_path / "ann.jsonl").images()["images"]}
    assert images["photo.jpg"]["official"] is False
    assert images["photo.jpg"]["link"] == {"url": "https://x.test/p.jpg", "page": "https://x.test/item"}
    assert images["scan.jpg"]["official"] is True and images["scan.jpg"]["link"] == {"url": "https://x.test/s.png"}
    assert images["bare.jpg"]["official"] is False and images["bare.jpg"]["link"] is None
    assert images["photo.jpg"]["tags"] == ["custom", "multiple"] and images["photo.jpg"]["number"] == 2
    assert images["scan.jpg"]["tags"] == [] and images["scan.jpg"]["number"] is None


def test_bridge_lists_only_the_named_pictures(tmp_path):
    mod = load_server_module()
    photos = tmp_path / "photos"
    photos.mkdir()
    for name in ("a.png", "b.png"):
        cv2.imwrite(str(photos / name), np.zeros((20, 20, 3), np.uint8))
    names = [i["name"] for i in mod.Bridge([photos], tmp_path / "ann.jsonl", only={"b.png"}).images()["images"]]
    assert names == ["b.png"]


def test_bridge_official_is_a_detection_of_its_own(scene_dir, tmp_path):
    mod = load_server_module()
    d, _ = scene_dir
    bridge = mod.Bridge([d], tmp_path / "ann.jsonl")
    path = str(d / "scene.jpg")
    layers = [[x["name"] for x in bridge.detect(path, bridge.choice(q))["layers"]] for q in ({"check": "0"}, {"check": "0", "official": "1"}, {"check": "0"})]
    assert ["known print" in names for names in layers] == [False, True, False]
    assert len(bridge._detections) == 2
    assert bridge.layer_png(path, "known print", bridge.choice({"official": "1"})).startswith(b"\x89PNG")


def test_bridge_check_is_a_detection_of_its_own(scene_dir, tmp_path, monkeypatch):
    """check=1 and check=0 win over the default, and the card finder's outline is then not taken without the check."""
    mod = load_server_module()
    d, _ = scene_dir
    bridge = mod.Bridge([d], tmp_path / "ann.jsonl", finder=True)
    used, real = [], mod.detect
    monkeypatch.setattr(mod, "detect", lambda image, opts, **kw: used.append((opts.check, opts.finder)) or real(image, opts, **kw))
    layers = [[x["name"] for x in bridge.detect(str(d / "scene.jpg"), bridge.choice(q))["layers"]] for q in ({"check": "1"}, {"check": "0"}, {"check": "1"})]
    assert ["outlines compared" in names for names in layers] == [True, False, True]
    assert used == [(True, False), (False, True)]
    assert bridge.choice({})[-1] is mod.Options.check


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


def test_annotation_cards_replace_add_remove(tmp_path):
    """Plan 22: card ids per photo, replaced and removed records in the history, ids never reused."""
    from card_straightener.feedback import annotations_of, card_of, history_path, remove_annotation

    a = tmp_path / "ann.jsonl"
    a.write_text("# comment\n" + json.dumps({"path": "examples/x.jpg", "quad": [[0, 0], [1, 0], [1, 1], [0, 1]]}) + "\n"
                 + json.dumps({"path": "examples/y.jpg", "quad": [[0, 0], [1, 0], [1, 1], [0, 1]]}) + "\n")
    q = lambda k: [[0, 0], [k, 0], [k, k], [0, k]]  # noqa: E731
    second = upsert_annotation("examples/x.jpg", q(2), path=a, card=None)  # the old record without id is card 1
    assert second["card"] == 2
    upsert_annotation("examples/x.jpg", q(3), path=a, card=1)  # replaced in place
    lines = a.read_text().splitlines()
    assert lines[0] == "# comment" and json.loads(lines[1])["quad"] == q(3) and json.loads(lines[2])["path"] == "examples/y.jpg"
    rows = [json.loads(ln) for ln in lines[1:]]
    assert [card_of(r) for r in annotations_of(rows, "examples/x.jpg")] == [1, 2]
    history = [json.loads(ln) for ln in history_path(a).read_text().splitlines()]
    assert len(history) == 1 and history[0]["reason"] == "replaced" and history[0]["quad"] == [[0, 0], [1, 0], [1, 1], [0, 1]]
    assert remove_annotation("examples/x.jpg", 2, path=a)["quad"] == q(2)
    assert remove_annotation("examples/x.jpg", 2, path=a) is None
    assert upsert_annotation("examples/x.jpg", q(4), path=a, card=None)["card"] == 3  # 2 is in the history: not reused
    assert [json.loads(ln)["reason"] for ln in history_path(a).read_text().splitlines()] == ["replaced", "removed"]


def test_concurrent_saves_keep_every_record(tmp_path):
    """The bridge answers requests in threads: simultaneous saves must not lose records or break the file."""
    from concurrent.futures import ThreadPoolExecutor

    from card_straightener.feedback import card_of
    from card_straightener.imageio import read_jsonl

    n = 16
    for i in range(n):
        cv2.imwrite(str(tmp_path / f"p{i}.png"), np.full((20, 20, 3), i, np.uint8))
    ann = tmp_path / "ann.jsonl"
    b = load_server_module().Bridge([tmp_path], ann)
    try:
        quad = [[1, 1], [9, 1], [9, 15], [1, 15]]
        with ThreadPoolExecutor(n) as pool:
            for _ in range(4):  # every round adds a new card to every photo
                list(pool.map(lambda i: b.save({"path": str(tmp_path / f"p{i}.png"), "quad": quad}), range(n)))
            list(pool.map(lambda _: b.save({"path": str(tmp_path / "p0.png"), "quad": quad}), range(n)))  # one photo
    finally:
        b.cleanup()
    rows = read_jsonl(ann)
    assert len(rows) == 5 * n
    assert len({(r["path"], card_of(r)) for r in rows}) == 5 * n  # no card number given twice
    assert not list(tmp_path.glob(".*.part"))


def test_bridge_saves_several_cards(scene_dir, tmp_path):
    mod = load_server_module()
    d, _ = scene_dir
    ann = tmp_path / "ann.jsonl"
    bridge = mod.Bridge([d], ann)
    path = str(d / "scene.jpg")
    quad = [[100, 100], [700, 100], [700, 800], [100, 800]]
    first = bridge.save({"path": path, "quad": quad})  # no card: a new one
    second = bridge.save({"path": path, "quad": [[0, 0], [50, 0], [50, 70], [0, 70]], "card": None, "note": "other"})
    assert first["annotation"]["card"] == 1 and second["annotation"]["card"] == 2
    assert [r["card"] for r in second["annotations"]] == [1, 2]
    again = bridge.save({"path": path, "quad": quad, "card": 2})
    assert again["annotation"]["card"] == 2 and len(again["annotations"]) == 2
    entry = bridge.images()["images"][0]
    assert [r["card"] for r in entry["annotations"]] == [1, 2] and entry["annotation"]["card"] == 1
    picks = bridge.picks(entry["sha256"])
    assert [r["card"] for r in picks["annotations"]] == [1, 2] and picks["annotation"]["card"] == 1
    for bad, status in (({"card": 0}, 400), ({"card": "2"}, 400), ({"card": 9}, 409)):
        with pytest.raises(mod.BridgeError) as exc:
            bridge.save({"path": path, "quad": quad, **bad})
        assert exc.value.status == status, bad
    removed = bridge.remove({"path": path, "card": 1})
    assert removed["removed"]["card"] == 1 and [r["card"] for r in removed["annotations"]] == [2]
    with pytest.raises(mod.BridgeError) as exc:
        bridge.remove({"path": path, "card": 1})
    assert exc.value.status == 404
    assert (tmp_path / "ann.history.jsonl").exists()
    assert bridge.save({"path": path, "quad": quad})["annotation"]["card"] == 3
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


def test_upload_ignores_a_half_written_file(scene_dir, tmp_path):
    """A `.part` file left by an interrupted write is not taken for the stored picture."""
    mod = load_server_module()
    d, _ = scene_dir
    up_dir = tmp_path / "up"
    bridge = mod.Bridge([d], tmp_path / "ann.jsonl", uploads=up_dir)
    data = (d / "scene.jpg").read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    up_dir.mkdir(parents=True, exist_ok=True)
    (up_dir / f"card-{sha[:12]}.jpg.part").write_bytes(data[:100])  # truncated leftover
    up = bridge.upload(data, "card.jpg")
    assert up["name"] == f"card-{sha[:12]}.jpg"
    assert (up_dir / up["name"]).read_bytes() == data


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
    load_server_module()

    class Side:
        def __init__(self, name, line):
            self.name, self.line, self.support, self.bend = name, line, 0.9, 0.0

    quad = [[100, 100], [500, 100], [500, 700], [100, 700]]
    refined = [Side("top", [0, 1, -130]), Side("right", [1, 0, -500]), Side("bottom", [0, 1, -700]), Side("left", [1, 0, -100])]
    from card_straightener.hints import hint_sides

    sides = hint_sides(quad, refined)  # the top was snapped 30 px outwards after refining
    assert [s["name"] for s in sides] == ["top", "right", "bottom", "left"]
    assert sides[0]["offset"] == 30.0 and sides[1]["offset"] == 0.0
    a, b, c = sides[0]["line"]
    assert abs(a) < 1e-9 and abs(abs(b) - 1) < 1e-9 and abs(c / b + 100) < 1e-9  # y = 100


def test_step_of_a_running_detection(scene_dir, tmp_path, monkeypatch):
    mod = load_server_module()
    d, _ = scene_dir
    bridge = mod.Bridge([d], tmp_path / "ann.jsonl")
    path = str(d / "scene.jpg")
    seen = []

    def watched(what):  # asks at each step, as the page does meanwhile
        def run(*args, on_step, **kw):
            def tell(name):
                on_step(name)
                seen.append((name, bridge.step(path)["step"]))
            return what(*args, on_step=tell, **kw)
        return run

    monkeypatch.setattr(mod, "detect", watched(mod.detect))
    real = mod.extract
    monkeypatch.setattr(mod, "extract", lambda det, card, at, on_step: watched(real)(det, card, at, on_step=on_step))
    assert bridge.step(path) == {"step": ""}
    assert bridge.detect(path)["quad"]
    assert [name for name, _ in seen][:3] == ["cards", "outline", "corners"] and all(name == step for name, step in seen)
    assert bridge.step(path) == {"step": ""}

    # another picture is not the running one, and an error leaves no step behind
    cv2.imwrite(str(d / "other_step.jpg"), np.zeros((40, 60, 3), np.uint8))

    def fails(*_args, on_step, **_kw):
        on_step("cards")
        assert bridge.step(path) == {"step": ""} and bridge.step(str(d / "other_step.jpg")) == {"step": "cards"}
        raise mod.DetectionError("nothing found")

    monkeypatch.setattr(mod, "detect", fails)
    assert bridge.detect(str(d / "other_step.jpg"))["error"] == "nothing found"
    assert bridge.step(str(d / "other_step.jpg")) == {"step": ""}
    (d / "other_step.jpg").unlink()


def test_model_of_a_running_line_art(tmp_path, monkeypatch):
    mod = load_server_module()
    card = fake_card()
    cv2.imwrite(str(tmp_path / "card.png"), card)
    bridge = mod.Bridge([tmp_path], tmp_path / "ann.jsonl")
    path, seen = str(tmp_path / "card.png"), []

    def runner(name, index, x):  # while a model runs, the page can ask which one it is
        seen.append((name, bridge.step(path)["step"]))
        raise RuntimeError("not here")  # the drawing goes on without it

    mod.models.set_runner(runner)
    try:
        bridge.lineart({"path": path})
    finally:
        mod.models.set_runner(None)
    assert {"subject", "edges"} <= {name for name, _ in seen} and all(name == step for name, step in seen)
    assert bridge.step(path) == {"step": ""}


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
        with urllib.request.urlopen(base + "/api/step?path=" + urllib.parse.quote(str(d / "scene.jpg"))) as r:
            assert json.load(r) == {"step": ""}
        with urllib.request.urlopen(base + "/") as r:  # the static app
            assert b"picker.html" in r.read()
        # a save needs a JSON content type (no simple cross-site form posts)
        req = urllib.request.Request(base + "/api/save", data=b"path=x", method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == 415
        # remove (plan 22): JSON only, and a card that is not saved is a 404
        req = urllib.request.Request(base + "/api/remove", data=b"path=x", method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == 415
        req = urllib.request.Request(base + "/api/remove", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"path": str(d / "scene.jpg"), "card": 1}).encode())
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == 404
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


def test_malformed_requests_are_client_errors(tmp_path):
    """400 with a message, nothing saved; not a 500."""
    mod = load_server_module()
    photo = tmp_path / "p.png"
    cv2.imwrite(str(photo), np.zeros((20, 20, 3), np.uint8))
    bridge = mod.Bridge([tmp_path], tmp_path / "ann.jsonl")
    server = ThreadingHTTPServer(("127.0.0.1", 0), mod.make_handler(bridge, {"127.0.0.1"}))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def post(path: str, body: bytes, **headers) -> int:
        req = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}{path}", data=body, method="POST",
                                     headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as exc:
            assert json.load(exc)["error"]
            return exc.code

    ok = {"path": str(photo), "quad": [[1, 1], [9, 1], [9, 15], [1, 15]]}
    try:
        for body in (b"{nope", b"[]", b"\xff"):
            assert post("/api/save", body) == 400 and post("/api/remove", body) == 400, body
        for length in ("x", "-1"):
            assert post("/api/save", b"{}", **{"Content-Length": length}) == 400, length
        for bad in ({"path": 5}, {"path": "a\0b"}, {"quad": None}, {"quad": [1, 2, 3, 4]}, {"quad": [[1, float("nan")]] * 4},
                    {"points": {"top": [1]}}, {"points": [1]}, {"points": {"top": [[float("inf"), 1]]}},
                    {"pinned": {"TL": [1]}}, {"guides": {"arc": {"TL": "x"}}}, {"guides": 3}):
            assert post("/api/save", json.dumps(ok | bad).encode()) == 400, bad
        assert not (tmp_path / "ann.jsonl").exists()
        assert post("/api/save", json.dumps(ok).encode()) == 200
    finally:
        server.shutdown()
        server.server_close()
        bridge.cleanup()


def test_save_guides_reads_new_and_old_formats():
    mod = load_server_module()
    g = mod.save_guides({"guides": {"bend": {"top": [[1.234, 2]]}, "arc": {"TL": [3, 4.5678], "XX": [0, 0]}}})
    assert g == {"bend": {"top": [[1.23, 2.0]]}, "arc": {"TL": [3.0, 4.57]}}
    assert mod.save_guides({"samples": {"left": [[1, 2], [3, 4]]}}) == {"bend": {"left": [[1.0, 2.0], [3.0, 4.0]]}}
    assert mod.save_guides({}) == {}


def test_save_bend_checks_the_form():
    mod = load_server_module()
    from card_straightener.warp import Bend
    good = {"bend": Bend(((-8, 8, 0), (0.0,), (0.0,), (1, -2, 1, 0))).to_json((630, 880)), "radius_ratio": 0.0471234}
    out = mod.save_bend(good)
    assert out["bend"]["size"] == [630, 880] and out["bend"]["profiles"][3] == [1.0, -2.0, 1.0, 0.0]
    assert out["radius_ratio"] == 0.04712
    assert Bend.from_json(out["bend"]).active
    assert mod.save_bend({}) == {}
    assert mod.save_bend({"bend": {"size": [630, 880], "profiles": [[1]] * 3}, "radius_ratio": "x"}) == {}
    assert mod.save_bend({"bend": {"size": [630, 880], "profiles": [[float("nan")]] * 4}}) == {}
    assert mod.save_bend({"bend": {"size": [630, 880], "profiles": [[1] * 5] * 4}}) == {}  # cubic at most


def test_bridge_outline_and_guides_saved(scene_dir, tmp_path):
    mod = load_server_module()
    d, _ = scene_dir
    ann = tmp_path / "ann.jsonl"
    bridge = mod.Bridge([d], ann)
    path = bridge.images()["images"][0]["path"]
    out = bridge.outline(path)
    kinds = [k["kind"] for k in out["key"]]
    assert kinds.count("edge") == 8 and kinds.count("corner") == 4 and len(kinds) <= 28, out["key"]
    assert len(out["outline"]) > 100 and out["radius"] > 0 and out["simplified"]
    assert out["stats"]["key points"]["max"] < 0.5
    json.dumps(out, allow_nan=False)
    assert bridge.outline(path) is out or bridge.outline(path) == out  # cached
    quad = out["quad"]
    arc = {k["where"]: [k["x"], k["y"]] for k in out["key"] if k["kind"] == "corner"}
    points = {e: [quad[i], quad[(i + 1) % 4]] for i, e in enumerate(["top", "right", "bottom", "left"])}
    guides = {"bend": {"top": [[quad[0][0] + 50, quad[0][1] - 1]]}, "arc": arc}
    bend = {"size": [630, 880], "profiles": [[-8, 8, 0], [0], [0], [0]]}
    bridge.save({"path": path, "quad": quad, "points": points, "pinned": {}, "guides": guides, "bend": bend, "radius_ratio": 0.05})
    row = [json.loads(line) for line in ann.read_text().splitlines() if line.startswith("{")][-1]
    assert len(row["guides"]["arc"]) == 4 and len(row["guides"]["bend"]["top"]) == 1
    assert sum(map(len, row["points"].values())) == 8 and "samples" not in row
    assert row["bend"] == {"size": [630, 880], "profiles": [[-8.0, 8.0, 0.0], [0.0], [0.0], [0.0]]} and row["radius_ratio"] == 0.05


def test_bridge_serves_the_browser_bundle(scene_dir, tmp_path, monkeypatch):
    """Plan 17: offline.json with a package zip of the current source, the bundle's files, models
    from .models/ first; nothing outside those folders."""
    mod = load_server_module()
    from card_straightener.bundle import package_zip

    d, _ = scene_dir
    off = tmp_path / "offline"
    (off / "pyodide" / "abc").mkdir(parents=True)
    (off / "pyodide" / "abc" / "pyodide.asm.wasm").write_bytes(b"\0asm")
    (off / "models" / "edges").mkdir(parents=True)
    (off / "models" / "edges" / "teed.onnx").write_bytes(b"built")
    (off / "offline.json").write_text(json.dumps({"runtime": {"index": "pyodide/abc/", "files": [],
                                                              "package": {"path": "pyodide/card_straightener-old.zip"}}, "models": []}))
    models_dir = tmp_path / "models"
    (models_dir / "edges").mkdir(parents=True)
    (models_dir / "edges" / "teed.onnx").write_bytes(b"local")
    monkeypatch.setattr(mod, "MODELS_DIR", models_dir)
    bridge = mod.Bridge([d], tmp_path / "ann.jsonl")
    bridge.offline_dir = off
    server = ThreadingHTTPServer(("127.0.0.1", 0), mod.make_handler(bridge, {"127.0.0.1", "localhost"}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def get(path):
        with urllib.request.urlopen(base + path) as r:
            return r.read(), r.headers.get("Content-Type")

    try:
        info = json.loads(get("/about.json")[0])
        assert info["version"] and info["repository"] == "https://github.com/Querela/card-straightener"
        manifest = json.loads(get("/offline.json")[0])
        pkg = manifest["runtime"]["package"]
        assert pkg["path"] != "pyodide/card_straightener-old.zip"
        data, ctype = get("/" + pkg["path"] + "?v=1")
        assert data == package_zip() and ctype == "application/zip" and len(data) == pkg["size"]
        assert get("/pyodide/abc/pyodide.asm.wasm") == (b"\0asm", "application/wasm")
        assert get("/models/edges/teed.onnx?v=x")[0] == b"local"  # .models/ first
        (models_dir / "edges" / "teed.onnx").unlink()
        assert get("/models/edges/teed.onnx")[0] == b"built"
        (tmp_path / "secret.txt").write_text("outside the bundle")
        for bad in ("/pyodide/../../secret.txt", "/pyodide/%2e%2e/%2e%2e/secret.txt", "/models/../../secret.txt",
                    "/models/%2e%2e/secret.txt", "/ort/missing.mjs"):
            with pytest.raises(urllib.error.HTTPError) as exc:
                urllib.request.urlopen(base + bad)
            assert exc.value.code == 404
        bridge.offline_dir = tmp_path / "none"
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + "/offline.json")
        assert exc.value.code == 404
    finally:
        server.shutdown()
        server.server_close()
        bridge.cleanup()


def test_package_zip_has_the_subpackages_but_not_the_commands():
    import io
    import zipfile

    from card_straightener.bundle import package_zip

    names = zipfile.ZipFile(io.BytesIO(package_zip())).namelist()
    assert {"card_straightener/pipeline.py", "card_straightener/lineart/__init__.py", "card_straightener/lineart/steps.py",
            "card_straightener/layouts.npz", "card_straightener/stamps.npz", "card_straightener/info.py", "card_straightener/icons.npz"} <= set(names)
    assert not [n for n in names if n.startswith("card_straightener/cli/")]
