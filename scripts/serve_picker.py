#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
#   "pillow>=11.3",  # AVIF support
#   "onnxruntime>=1.18",  # only used with --depth
# ]
# ///
"""Serve the manual corner picker (web/) with the optional bridge to the Python pipeline.

The picker also works without this server (open web/index.html directly). The bridge adds:
an image list, the detected quad as a hint, debug layers as map-style overlays, and saving
corners (plus the picked edge points) to data/annotations.jsonl.

Examples:
  uv run scripts/serve_picker.py                       # serves examples/ on http://127.0.0.1:8765
  uv run scripts/serve_picker.py examples out/synthetic --port 9000
  uv run scripts/serve_picker.py --host 0.0.0.0        # reachable from a phone in the same network
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import threading
from collections import OrderedDict
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from card_straightener.feedback import ANNOTATIONS_FILE, rel_path, upsert_annotation  # noqa: E402
from card_straightener.imageio import iter_images, load_image, read_jsonl, to_jsonable  # noqa: E402
from card_straightener.layers import LAYER_INFO, available_layers, candidates_legend, render_layer  # noqa: E402
from card_straightener.pipeline import DetectionError, Options, Result, process  # noqa: E402

WEB_DIR = ROOT / "web"
EDGES = ("top", "right", "bottom", "left")
CORNERS = ("TL", "TR", "BR", "BL")


class BridgeError(Exception):
    def __init__(self, status: HTTPStatus, message: str):
        super().__init__(message)
        self.status = status


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def oriented_size(path: Path) -> tuple[int, int]:
    """Image size after EXIF orientation (what load_image and the picker see)."""
    with Image.open(path) as im:
        w, h = im.size
        if im.getexif().get(0x0112, 1) in (5, 6, 7, 8):  # rotated by 90 degrees
            w, h = h, w
    return w, h


def encode_png(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise BridgeError(HTTPStatus.INTERNAL_SERVER_ERROR, "PNG encoding failed")
    return buf.tobytes()


class Bridge:
    """The API behind the HTTP handler (kept separate so it can be tested without a server)."""

    def __init__(self, dirs: list[Path], annotations: Path = ANNOTATIONS_FILE, depth: bool = False,
                 cache_size: int = 6):
        self.dirs = [d.resolve() for d in dirs]
        self.annotations = annotations
        self.options = Options(depth=depth)
        self.cache_size = cache_size
        self._results: OrderedDict[str, Result] = OrderedDict()
        self._sha: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ helpers

    def resolve(self, path: str | None) -> Path:
        """An image path from a request, restricted to the served directories."""
        if not path:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "missing path")
        p = Path(path)
        p = (p if p.is_absolute() else ROOT / p).resolve()
        if not any(p == d or d in p.parents for d in self.dirs):
            raise BridgeError(HTTPStatus.FORBIDDEN, "path outside the served directories")
        if not p.is_file():
            raise BridgeError(HTTPStatus.NOT_FOUND, "no such image")
        return p

    def sha256(self, p: Path) -> str:
        key, mtime = str(p), p.stat().st_mtime
        cached = self._sha.get(key)
        if cached and cached[0] == mtime:
            return cached[1]
        sha = file_sha256(p)
        self._sha[key] = (mtime, sha)
        return sha

    def annotation_rows(self) -> list[dict[str, Any]]:
        return read_jsonl(self.annotations)

    def result(self, p: Path) -> Result:
        key = str(p)
        with self._lock:  # one detection at a time; results are cached
            if key in self._results:
                self._results.move_to_end(key)
                return self._results[key]
            r = process(p, self.options)
            self._results[key] = r
            while len(self._results) > self.cache_size:
                self._results.popitem(last=False)
            return r

    # ------------------------------------------------------------------ endpoints

    def ping(self) -> dict[str, Any]:
        return {"ok": True, "dirs": [rel_path(d) for d in self.dirs]}

    def images(self) -> dict[str, Any]:
        rows = {r["path"]: r for r in self.annotation_rows()}
        out = []
        for p in iter_images(self.dirs):
            key = rel_path(p)
            try:
                w, h = oriented_size(p)
            except OSError:
                continue
            ann = rows.get(key)
            out.append({"path": key, "name": p.name, "sha256": self.sha256(p), "size": [w, h],
                        "annotation": ann})
        return {"images": out}

    def picks(self, sha256: str) -> dict[str, Any]:
        """Saved annotation of an image identified by content (files opened from disk)."""
        for row in reversed(self.annotation_rows()):
            if row.get("sha256") == sha256:
                return {"annotation": row}
        return {"annotation": None}

    def image_png(self, path: str | None) -> bytes:
        return encode_png(load_image(self.resolve(path)).bgr)

    def detect(self, path: str | None) -> dict[str, Any]:
        p = self.resolve(path)
        try:
            r = self.result(p)
        except DetectionError as exc:
            return {"error": str(exc), "layers": []}
        rec = r.to_json()
        names = available_layers(r)
        return {
            "path": rel_path(p),
            "quad": rec["quad"],
            "flat": r.flat,
            "sides": [{"name": s.name, "line": [float(v) for v in s.line], "support": round(float(s.support), 3),
                       "bend": round(float(s.bend), 4)} for s in r.refinement.sides],
            "candidates": candidates_legend(r) if "candidates" in names else [],
            "warnings": rec["warnings"],
            "metrics": rec["metrics"],
            "timings": rec["timings"],
            "layers": [{"name": n, "info": LAYER_INFO[n]} for n in names],
        }

    def layer_png(self, path: str | None, name: str | None) -> bytes:
        r = self.result(self.resolve(path))
        try:
            return encode_png(render_layer(r, name or ""))
        except KeyError:
            raise BridgeError(HTTPStatus.NOT_FOUND, f"layer not available: {name}") from None

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        p = self.resolve(payload.get("path"))
        quad = payload.get("quad")
        try:
            quad = [[round(float(x), 2), round(float(y), 2)] for x, y in quad]
        except (TypeError, ValueError):
            raise BridgeError(HTTPStatus.BAD_REQUEST, "quad must be 4 points [x, y]") from None
        if len(quad) != 4 or not all(np.isfinite(quad).ravel()):
            raise BridgeError(HTTPStatus.BAD_REQUEST, "quad must be 4 finite points [x, y]")
        points = payload.get("points") or {}
        points = {e: [[round(float(x), 2), round(float(y), 2)] for x, y in points.get(e, [])] for e in EDGES}
        pinned = payload.get("pinned") or {}
        pinned = {c: [round(float(pinned[c][0]), 2), round(float(pinned[c][1]), 2)] for c in CORNERS if pinned.get(c)}
        extra = {"sha256": self.sha256(p), "points": points, "pinned": pinned,
                 "saved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        record = upsert_annotation(p, quad, str(payload.get("note") or ""), path=self.annotations,
                                   checked_by="manual (web picker)", extra=extra)
        return {"ok": True, "annotation": record}


def make_handler(bridge: Bridge, allowed_hosts: set[str] | None):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(WEB_DIR), **kwargs)

        def log_message(self, fmt, *args):  # quieter: only API errors and non-200 responses
            if len(args) > 1 and str(args[1]) not in ("200", "304"):
                super().log_message(fmt, *args)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def _host_ok(self) -> bool:
            if allowed_hosts is None:
                return True
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            return host in allowed_hosts  # protects the API against DNS rebinding

        def _send(self, status: HTTPStatus, body: bytes, ctype: str):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: Any, status: HTTPStatus = HTTPStatus.OK):
            body = json.dumps(data, ensure_ascii=False, default=to_jsonable).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _api(self, method: str):
            url = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if not self._host_ok():
                    raise BridgeError(HTTPStatus.FORBIDDEN, "unexpected Host header")
                route = (method, url.path)
                if route == ("GET", "/api/ping"):
                    return self._json(bridge.ping())
                if route == ("GET", "/api/images"):
                    return self._json(bridge.images())
                if route == ("GET", "/api/picks"):
                    return self._json(bridge.picks(q.get("sha256", "")))
                if route == ("GET", "/api/image"):
                    return self._send(HTTPStatus.OK, bridge.image_png(q.get("path")), "image/png")
                if route == ("GET", "/api/detect"):
                    return self._json(bridge.detect(q.get("path")))
                if route == ("GET", "/api/layer"):
                    return self._send(HTTPStatus.OK, bridge.layer_png(q.get("path"), q.get("name")), "image/png")
                if route == ("POST", "/api/save"):
                    if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                        raise BridgeError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "expected application/json")
                    length = int(self.headers.get("Content-Length") or 0)
                    if length > 2_000_000:
                        raise BridgeError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "payload too large")
                    payload = json.loads(self.rfile.read(length) or b"{}")
                    return self._json(bridge.save(payload))
                raise BridgeError(HTTPStatus.NOT_FOUND, "unknown endpoint")
            except BridgeError as exc:
                self._json({"error": str(exc)}, exc.status)
            except Exception as exc:  # report, keep serving
                self.log_error("API error on %s: %r", self.path, exc)
                self._json({"error": f"{type(exc).__name__}: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_GET(self):
            if self.path.startswith("/api/"):
                return self._api("GET")
            return super().do_GET()

        def do_POST(self):
            if self.path.startswith("/api/"):
                return self._api("POST")
            self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    return Handler


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dirs", nargs="*", type=Path, default=[ROOT / "examples"], help="image folders to offer")
    p.add_argument("--host", default="127.0.0.1", help="bind address (0.0.0.0: reachable from other devices)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--depth", action="store_true", help="compute depth maps (needs the optional model)")
    p.add_argument("--annotations", type=Path, default=ANNOTATIONS_FILE, help="where saved corners go")
    args = p.parse_args(argv)

    dirs = [d for d in args.dirs if d.is_dir()]
    if not dirs:
        p.error("no existing image folder given")
    bridge = Bridge(dirs, args.annotations, args.depth)
    local = {"127.0.0.1", "localhost", "::1"}
    allowed = local if args.host in local else None  # on a LAN address any Host is accepted
    server = ThreadingHTTPServer((args.host, args.port), make_handler(bridge, allowed))
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(f"Corner picker: http://{shown}:{server.server_address[1]}/  (folders: {', '.join(map(str, dirs))})")
    print(f"Saving to {args.annotations}. Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
