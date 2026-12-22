"""Serve the manual corner picker (src/web/) with the optional bridge to the Python pipeline.

The picker also works without this server, in static mode (any static server, or the Pages
build). The bridge adds: an image list, the detected quad as a hint, debug layers as map-style
overlays, and saving corners (plus the picked edge points) to data/annotations.jsonl.

Pictures opened in the browser (file, drop, paste) are uploaded to the bridge for detection.
They go to a temporary folder that is removed when the server stops, unless --uploads names
a folder to keep them in (then they can be annotated and appear in the image list). Their
annotations are kept next to them, in <uploads>/annotations.jsonl, apart from the reference set.

Examples:
  uv run card-straightener picker                       # serves examples/ on http://127.0.0.1:8765
  uv run card-straightener picker examples out/synthetic --port 9000
  uv run card-straightener picker --host 0.0.0.0        # reachable from a phone in the same network
  uv run card-straightener picker --uploads data/uploads  # keep uploaded pictures (and allow annotating them)
  uv run card-straightener picker --occlusion --depth     # add the occlusion mask layer
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
from collections import OrderedDict
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import cv2
import numpy as np
from PIL import Image

from card_straightener import PROJECT_ROOT as ROOT
from card_straightener.feedback import ANNOTATIONS_FILE, rel_path, upsert_annotation
from card_straightener.imageio import IMAGE_SUFFIXES, iter_images, load_image, read_jsonl, to_jsonable
from card_straightener.layers import LAYER_GROUPS, LAYER_INFO, available_layers, candidates_legend, render_layer
from card_straightener.pipeline import DetectionError, Options, Result, process
from card_straightener.outline import representations

WEB_DIR = ROOT / "src" / "web"
EDGES = ("top", "right", "bottom", "left")
MAX_UPLOAD = 64 * 1024 * 1024
UPLOAD_SUFFIX = {"JPEG": ".jpg", "MPO": ".jpg", "PNG": ".png", "WEBP": ".webp", "AVIF": ".avif", "BMP": ".bmp", "TIFF": ".tif"}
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


def line_through(a, b) -> list[float]:
    """Homogeneous line [a, b, c] (a² + b² = 1) through two points."""
    ln = np.cross([a[0], a[1], 1.0], [b[0], b[1], 1.0])
    return [float(v) for v in ln / (np.hypot(ln[0], ln[1]) or 1.0)]


def hint_sides(quad, refined) -> list[dict[str, Any]]:
    """The sides of the final quad as lines, with the refinement's support and bend.

    The refined side lines can differ from the final quad: a later step may move a side, e.g.
    from the card's inner border line out onto its edge (warning "border_snap"). The hint shows
    what the quad really uses; `offset` says how far (px, at the side's middle) the refined line
    was, which the "refined" debug layer still shows.
    """
    q = np.asarray(quad, dtype=float)
    by_name = {s.name: s for s in refined}
    out = []
    for i, name in enumerate(EDGES):  # top = TL-TR, right = TR-BR, bottom = BR-BL, left = BL-TL
        a, b = q[i], q[(i + 1) % 4]
        side = {"name": name, "line": line_through(a, b)}
        r = by_name.get(name)
        if r is not None:
            mid = (a + b) / 2
            ln = np.asarray(r.line, dtype=float)
            side.update(support=round(float(r.support), 3), bend=round(float(r.bend), 4),
                        offset=round(float(abs(ln[0] * mid[0] + ln[1] * mid[1] + ln[2]) / (np.hypot(ln[0], ln[1]) or 1.0)), 1))
        out.append(side)
    return out


def outline_guides(r: Result) -> dict[str, Any]:
    """The detected card outline for the picker ("Adopt: outline"), see docs/outline.md.

    * `outline`: the exact output outline (debug tile 1b) as a closed polygon, for display.
    * `key`: the model key points: 8 edge points on the quad's side lines (what Adopt's
      corners already give), bend points where a side curves, one point per rounded corner.
    * `simplified`: the measured outline thinned by Douglas–Peucker, one polyline per stretch
      where a clear edge was found (for comparison).
    """
    rep = representations(r)
    model = rep.model
    def pts(a):
        return np.round(np.asarray(a, float), 2).tolist()
    return {"outline": pts(model.polygon(n_side=40, n_arc=8)), "key": [k.to_json() for k in rep.key],
            "simplified": [pts(part) for part in rep.simplified], "radius": round(model.radius * model.side_scale(0), 2),
            "stats": {k: {f: (None if isinstance(v, float) and not np.isfinite(v) else v) for f, v in st.items()}
                      for k, st in rep.stats.items()}}  # NaN (nothing measured) is not valid JSON


def save_guides(payload: dict[str, Any]) -> dict[str, Any]:
    """Outline guides of a save request, rounded: {bend: {edge: [[x, y]]}, arc: {corner: [x, y]}}.

    Guides are hints only: the quad comes from the edge points and pins. The older `samples`
    key (edge samples per side) is read as bend guides."""
    def pt(p):
        return [round(float(p[0]), 2), round(float(p[1]), 2)]
    g = payload.get("guides") or {}
    bend_in = dict(g.get("bend") or {})
    for e, pts in (payload.get("samples") or {}).items():
        bend_in[e] = list(bend_in.get(e, [])) + list(pts)
    bend = {e: [pt(p) for p in bend_in.get(e, [])] for e in EDGES if bend_in.get(e)}
    arc = {c: pt(g["arc"][c]) for c in CORNERS if (g.get("arc") or {}).get(c)}
    return {k: v for k, v in (("bend", bend), ("arc", arc)) if v}


def save_bend(payload: dict[str, Any]) -> dict[str, Any]:
    """The curved edges of a save request, checked: `bend` in the form of `warp.Bend.to_json`
    ({size: [w, h], profiles: 4 lists of 1-4 coefficients}; `Bend.from_json` rescales it) and
    `radius_ratio` (corner radius over the card width, from the arc guides). Malformed values
    are dropped: they describe the output, not the annotation's quad."""
    out: dict[str, Any] = {}
    b = payload.get("bend")
    try:
        size = [int(v) for v in b["size"]]
        profiles = [[float(c) for c in p] for p in b["profiles"]]
        if len(size) == 2 and min(size) > 0 and len(profiles) == 4 and all(1 <= len(p) <= 4 for p in profiles) \
                and np.isfinite(sum(profiles, [])).all():
            out["bend"] = {"size": size, "profiles": profiles}
    except (TypeError, KeyError, ValueError):
        pass
    try:
        r = float(payload.get("radius_ratio"))
        if 0 <= r < 0.5:
            out["radius_ratio"] = round(r, 5)
    except (TypeError, ValueError):
        pass
    return out


def encode_png(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise BridgeError(HTTPStatus.INTERNAL_SERVER_ERROR, "PNG encoding failed")
    return buf.tobytes()


class Bridge:
    """The API behind the HTTP handler (kept separate so it can be tested without a server)."""

    def __init__(self, dirs: list[Path], annotations: Path = ANNOTATIONS_FILE, depth: bool = False,
                 cache_size: int = 6, uploads: Path | None = None, occlusion: bool = False, edge_model: bool = False):
        self.dirs = [d.resolve() for d in dirs]
        # uploaded pictures: kept in `uploads` (listed, can be annotated) or in a temporary folder
        self.keep_uploads = uploads is not None
        if uploads is not None:
            uploads.mkdir(parents=True, exist_ok=True)
            self.uploads = uploads.resolve()
            if self.uploads not in self.dirs:
                self.dirs.append(self.uploads)
        else:
            self.uploads = Path(tempfile.mkdtemp(prefix="card-picker-uploads-")).resolve()
        self.annotations = annotations
        self.options = Options(depth=depth, occlusion=occlusion or edge_model, edge_model=edge_model)
        self.cache_size = cache_size
        self._results: OrderedDict[str, Result] = OrderedDict()
        self._outlines: dict[str, dict[str, Any]] = {}  # per path, for the results still cached
        self._sha: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ helpers

    def resolve(self, path: str | None) -> Path:
        """An image path from a request, restricted to the served directories."""
        if not path:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "missing path")
        p = Path(path)
        p = (p if p.is_absolute() else ROOT / p).resolve()
        if not any(p == d or d in p.parents for d in [*self.dirs, self.uploads]):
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

    @property
    def upload_annotations(self) -> Path | None:
        """Annotations of kept uploads live next to them, apart from the reference set."""
        return self.uploads / "annotations.jsonl" if self.keep_uploads else None

    def annotations_for(self, p: Path) -> Path:
        if self.upload_annotations and self.uploads in p.parents:
            return self.upload_annotations
        return self.annotations

    def annotation_rows(self) -> list[dict[str, Any]]:
        rows = read_jsonl(self.annotations) if self.annotations.exists() else []
        extra = self.upload_annotations
        if extra and extra.exists() and extra.resolve() != self.annotations.resolve():
            rows += read_jsonl(extra)
        return rows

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

    def is_temporary_upload(self, p: Path) -> bool:
        return not self.keep_uploads and self.uploads in p.parents

    def cleanup(self) -> None:
        """Remove the temporary upload folder (never a kept --uploads folder)."""
        if not self.keep_uploads:
            shutil.rmtree(self.uploads, ignore_errors=True)

    def ping(self) -> dict[str, Any]:
        return {"ok": True, "dirs": [rel_path(d) for d in self.dirs], "keep_uploads": self.keep_uploads}

    def upload(self, data: bytes, filename: str = "") -> dict[str, Any]:
        """Store a picture sent by the browser, so detect/layers/save can use it by path."""
        if not data:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "empty upload")
        try:
            with Image.open(io.BytesIO(data)) as im:
                fmt = im.format or ""
                im.verify()
        except Exception:
            raise BridgeError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "not a readable image") from None
        suffix = Path(filename).suffix.lower()
        if suffix not in IMAGE_SUFFIXES:
            suffix = UPLOAD_SUFFIX.get(fmt, "")
        if not suffix:
            raise BridgeError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, f"unsupported image format: {fmt or 'unknown'}")
        sha = hashlib.sha256(data).hexdigest()
        stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).stem)[:60].strip("._") or "upload"
        # Only finished files: an interrupted write leaves just `<name>.part` (the final name
        # appears atomically via replace), which must not be taken for the stored picture.
        existing = sorted(q for q in self.uploads.glob(f"*-{sha[:12]}.*") if q.suffix.lower() in IMAGE_SUFFIXES)
        p = existing[0] if existing else self.uploads / f"{stem}-{sha[:12]}{suffix}"
        if not existing:
            tmp = p.with_name(p.name + ".part")
            tmp.write_bytes(data)
            tmp.replace(p)
        return {"path": rel_path(p), "name": p.name, "sha256": sha, "kept": self.keep_uploads}

    def images(self) -> dict[str, Any]:
        """Every image of the served folders, with its annotation and whether it is an official scan.

        Official: flagged `"official": true` in the `links.jsonl` of its folder (as for
        `card-straightener extract --links`); the picker lists them apart from the photos. That file's
        `url` (the image) and `page` (where it was found) come along as `link`, for the info panel."""
        rows = {r["path"]: r for r in self.annotation_rows()}
        links: dict[Path, dict[str, dict[str, Any]]] = {}
        out = []
        for p in iter_images(self.dirs):
            if p.parent not in links:
                links[p.parent] = {str(r.get("name")): r for r in read_jsonl(p.parent / "links.jsonl")}
            meta = links[p.parent].get(p.name) or {}
            link = {k: meta[k] for k in ("url", "page") if isinstance(meta.get(k), str)}
            key = rel_path(p)
            try:
                w, h = oriented_size(p)
            except OSError:
                continue
            ann = rows.get(key)
            out.append({"path": key, "name": p.name, "sha256": self.sha256(p), "size": [w, h],
                        "official": meta.get("official") is True, "link": link or None, "annotation": ann})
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
            "sides": hint_sides(rec["quad"], r.refinement.sides),
            "candidates": candidates_legend(r) if "candidates" in names else [],
            "warnings": rec["warnings"],
            "metrics": rec["metrics"],
            "occlusion": rec["metrics"].get("occlusion"),
            "timings": rec["timings"],
            "layers": [{"name": n, "info": LAYER_INFO[n], "group": LAYER_GROUPS[n]} for n in names],
        }

    def outline(self, path: str | None) -> dict[str, Any]:
        """The detected outline as guides to adopt ("Adopt: outline"): see `outline_guides`."""
        p = self.resolve(path)
        try:
            r = self.result(p)
        except DetectionError as exc:
            return {"error": str(exc)}
        key = str(p)
        with self._lock:
            if key not in self._outlines:
                self._outlines = {k: v for k, v in self._outlines.items() if k in self._results}
                self._outlines[key] = outline_guides(r)
            guides = self._outlines[key]
        return {"path": rel_path(p), "quad": np.round(r.quad, 2).tolist(), **guides}

    def layer_png(self, path: str | None, name: str | None) -> bytes:
        r = self.result(self.resolve(path))
        try:
            return encode_png(render_layer(r, name or ""))
        except KeyError:
            raise BridgeError(HTTPStatus.NOT_FOUND, f"layer not available: {name}") from None

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        p = self.resolve(payload.get("path"))
        if self.is_temporary_upload(p):
            raise BridgeError(HTTPStatus.CONFLICT, "uploaded pictures are only kept while the server runs; "
                              "start it with --uploads DIR (e.g. data/uploads) to annotate them")
        quad = payload.get("quad")
        try:
            quad = [[round(float(x), 2), round(float(y), 2)] for x, y in quad]
        except (TypeError, ValueError):
            raise BridgeError(HTTPStatus.BAD_REQUEST, "quad must be 4 points [x, y]") from None
        if len(quad) != 4 or not all(np.isfinite(quad).ravel()):
            raise BridgeError(HTTPStatus.BAD_REQUEST, "quad must be 4 finite points [x, y]")
        points = payload.get("points") or {}
        points = {e: [[round(float(x), 2), round(float(y), 2)] for x, y in points.get(e, [])] for e in EDGES}
        guides = save_guides(payload)
        pinned = payload.get("pinned") or {}
        pinned = {c: [round(float(pinned[c][0]), 2), round(float(pinned[c][1]), 2)] for c in CORNERS if pinned.get(c)}
        extra = {"sha256": self.sha256(p), "points": points, "pinned": pinned,
                 **({"guides": guides} if guides else {}),
                 **save_bend(payload),
                 "saved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        record = upsert_annotation(p, quad, str(payload.get("note") or ""), path=self.annotations_for(p),
                                   checked_by="manual (web picker)", extra=extra)
        return {"ok": True, "annotation": record, "file": rel_path(self.annotations_for(p))}


def make_handler(bridge: Bridge, allowed_hosts: set[str] | None):
    """HTTP handler class: serves the picker's static files from src/web/ and the JSON API under /api/.

    The web apps are served as they are, unbuilt (ES modules). A path missing in src/web/ is looked
    up in src/web/public/, which Vite copies to the root of the build (favicons, app icons).

    Routes (all answered by `bridge`; errors come back as {"error": ...} with a status code):

    * GET /api/ping: server status, served folders, whether uploads are kept.
    * GET /api/images: the images in the served folders with their saved annotations, and from
      the folder's links.jsonl whether each is an official scan and its source links.
    * GET /api/picks?sha256=: the saved annotation of an image identified by its content.
    * GET /api/image?path=: the image as PNG (EXIF orientation applied).
    * GET /api/detect?path=: run the pipeline: quad, side hints, candidates, warnings, layer names.
    * GET /api/outline?path=: the detected outline as guides ("Adopt: outline").
    * GET /api/layer?path=&name=: one debug layer as PNG.
    * POST /api/upload: raw image bytes (file name in X-Filename), stored so the routes above can use it.
    * POST /api/save: JSON annotation (quad, edge points, pins, guides, bend, note); replaces the image's record.

    With `allowed_hosts`, API requests with another Host header are refused (DNS rebinding).
    """
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(WEB_DIR), **kwargs)

        def translate_path(self, path):
            found = super().translate_path(path)
            if not os.path.exists(found):
                public = os.path.join(self.directory, "public", os.path.relpath(found, self.directory))
                if os.path.exists(public):
                    return public
            return found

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
                if route == ("GET", "/api/outline"):
                    return self._json(bridge.outline(q.get("path")))
                if route == ("GET", "/api/layer"):
                    return self._send(HTTPStatus.OK, bridge.layer_png(q.get("path"), q.get("name")), "image/png")
                if route == ("POST", "/api/upload"):
                    ctype = self.headers.get("Content-Type") or ""
                    if not (ctype.startswith("application/octet-stream") or ctype.startswith("image/")):
                        raise BridgeError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "expected the image bytes")
                    length = int(self.headers.get("Content-Length") or 0)
                    if length > MAX_UPLOAD:
                        raise BridgeError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "image too large")
                    name = unquote(self.headers.get("X-Filename") or "")
                    return self._json(bridge.upload(self.rfile.read(length), name))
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
    p.add_argument("--occlusion", action="store_true",
                   help="compute the occlusion mask (what covers the card) as a layer; better with --depth")
    p.add_argument("--edge-model", action="store_true",
                   help="occlusion with the learned edge detector (implies --occlusion; needs the optional model)")
    p.add_argument("--annotations", type=Path, default=ANNOTATIONS_FILE, help="where saved corners go")
    p.add_argument("--uploads", type=Path, help="keep pictures uploaded from the browser in this folder "
                   "(default: a temporary folder, removed on exit; uploads cannot be annotated then)")
    args = p.parse_args(argv)

    dirs = [d for d in args.dirs if d.is_dir()]
    if not dirs:
        p.error("no existing image folder given")
    bridge = Bridge(dirs, args.annotations, args.depth, uploads=args.uploads, occlusion=args.occlusion,
                    edge_model=args.edge_model)
    local = {"127.0.0.1", "localhost", "::1"}
    allowed = local if args.host in local else None  # on a LAN address any Host is accepted
    server = ThreadingHTTPServer((args.host, args.port), make_handler(bridge, allowed))
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(f"Corner picker: http://{shown}:{server.server_address[1]}/  (folders: {', '.join(map(str, dirs))})")
    uploads = (f"kept in {bridge.uploads} (annotations in {bridge.upload_annotations})" if bridge.keep_uploads
               else "temporary")
    print(f"Saving to {args.annotations}; uploads {uploads}. Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        bridge.cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
