"""Serve the web apps (src/web/: corner picker, print bleed, line art, card info, library) with the bridge to the Python pipeline.

The start page shows all apps. They also work without this server, in static mode (any static server, or the Pages
build). For the picker the bridge adds: an image list, the detected quad as a hint, debug layers as map-style
overlays, and saving corners (plus the picked edge points) to data/annotations.jsonl. For the line art page it draws with
the Python code and offers the pen palettes of --pens. For the card info page it recognises the cards.

Pictures opened in the browser (file, drop, paste) are uploaded to the bridge for detection.
They go to a temporary folder that is removed when the server stops, unless --uploads names
a folder to keep them in (then they can be annotated and appear in the image list). Their
annotations are kept next to them, in <uploads>/annotations.jsonl, apart from the reference set.

Examples:
  uv run card-straightener webapp                       # serves examples/ on http://127.0.0.1:8765
  uv run card-straightener webapp examples out/synthetic --port 9000
  uv run card-straightener webapp --host 0.0.0.0        # reachable from a phone in the same network
  uv run card-straightener webapp --uploads data/uploads  # keep uploaded pictures (and allow annotating them)
  uv run card-straightener webapp --occlusion --depth     # add the occlusion mask layer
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
import time
from collections import OrderedDict
from contextlib import contextmanager
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Iterator
from urllib.parse import parse_qs, unquote, urlsplit

import cv2
import numpy as np
from PIL import Image

from card_straightener import MODELS_DIR, boxes, identity, models
from card_straightener import PROJECT_ROOT as ROOT
from card_straightener.about import about
from card_straightener.bundle import package_entry, package_zip
from card_straightener.feedback import (ANNOTATIONS_FILE, ANNOTATIONS_LOCK, annotations_of, card_of, rel_path, remove_annotation,
                                        upsert_annotation)
from card_straightener.imageio import IMAGE_SUFFIXES, file_sha256, iter_images, load_image, read_jsonl, to_jsonable
from card_straightener.hints import EDGES, detect_json, outline_json
from card_straightener.info import inspect
from card_straightener.layers import render_layer
from card_straightener.lineart import Lineart, pens, pictures
from card_straightener.lineart.options import from_json
from card_straightener.pipeline import Detection, DetectionError, Options, Result, detect, extract
from card_straightener.warp import checked_bend

WEB_DIR = ROOT / "src" / "web"
OFFLINE_DIR = ROOT / "dist" / "offline"  # scripts/build_offline.py: detection in the browser (plan 17)

MAX_UPLOAD = 64 * 1024 * 1024
UPLOAD_SUFFIX = {"JPEG": ".jpg", "MPO": ".jpg", "PNG": ".png", "WEBP": ".webp", "AVIF": ".avif", "BMP": ".bmp", "TIFF": ".tif"}
CORNERS = ("TL", "TR", "BR", "BL")
MALFORMED = (TypeError, ValueError, KeyError, IndexError, AttributeError)  # what reading a wrongly shaped request raises


Choice = tuple[bool, int, tuple[float, float] | None, bool, bool]  # single, card (rank), at (photo px), official, check


class BridgeError(Exception):
    def __init__(self, status: HTTPStatus, message: str):
        super().__init__(message)
        self.status = status


def oriented_size(path: Path) -> tuple[int, int]:
    """Image size after EXIF orientation (what load_image and the picker see)."""
    with Image.open(path) as im:
        w, h = im.size
        if im.getexif().get(0x0112, 1) in (5, 6, 7, 8):  # rotated by 90 degrees
            w, h = h, w
    return w, h


def point(p: Any) -> list[float]:
    """A point [x, y] of a request, rounded; ValueError if it is not finite."""
    xy = [round(float(p[0]), 2), round(float(p[1]), 2)]
    if not np.isfinite(xy).all():
        raise ValueError("not a finite point")
    return xy


def save_guides(payload: dict[str, Any]) -> dict[str, Any]:
    """Outline guides of a save request, rounded: {bend: {edge: [[x, y]]}, arc: {corner: [x, y]}}.

    Guides are hints only: the quad comes from the edge points and pins. The older `samples`
    key (edge samples per side) is read as bend guides."""
    g = payload.get("guides") or {}
    bend_in = dict(g.get("bend") or {})
    for e, pts in (payload.get("samples") or {}).items():
        bend_in[e] = list(bend_in.get(e, [])) + list(pts)
    bend = {e: [point(p) for p in bend_in.get(e, [])] for e in EDGES if bend_in.get(e)}
    arc = {c: point(g["arc"][c]) for c in CORNERS if (g.get("arc") or {}).get(c)}
    return {k: v for k, v in (("bend", bend), ("arc", arc)) if v}


def save_bend(payload: dict[str, Any]) -> dict[str, Any]:
    """The curved edges of a save request, checked: `bend` in the form of `warp.Bend.to_json`
    ({size: [w, h], profiles: 4 lists of 1-4 coefficients}; `Bend.from_json` rescales it) and
    `radius_ratio` (corner radius over the card width, from the arc guides). Malformed values
    are dropped: they describe the output, not the annotation's quad."""
    out: dict[str, Any] = {}
    bend = checked_bend(payload.get("bend"), max_coefficients=4)
    if bend is not None:
        out["bend"] = bend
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


PALETTES_DIR = ROOT / "data" / "pens"  # in git only those that the project ships


class Bridge:
    """The API behind the HTTP handler (kept separate so it can be tested without a server)."""

    def __init__(self, dirs: list[Path], annotations: Path = ANNOTATIONS_FILE, depth: bool = False,
                 cache_size: int = 6, uploads: Path | None = None, occlusion: bool = False, edge_model: bool = False,
                 masked_pass: str = "auto", palettes: Path = PALETTES_DIR, info_boxes: Path = boxes.INFO_BOXES_FILE,
                 only: set[str] | None = None, finder: bool = False):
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
        self.only = only  # names of the pictures to list; None: all
        self.info_boxes = info_boxes
        self.options = Options(depth=depth, occlusion=occlusion or edge_model, edge_model=edge_model, masked_pass=masked_pass, finder=finder)
        self.cache_size = cache_size
        self._detections: OrderedDict[tuple, Detection] = OrderedDict()  # per (path, single, official, check): steps 1-3, shared by its cards
        self._results: OrderedDict[tuple, Result] = OrderedDict()  # per (path, single, card, at, official, check)
        self._outlines: dict[tuple, dict[str, Any]] = {}  # per result key, for the results still cached
        self._sha: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()
        self._steps: dict[str, str] = {}  # path -> what runs for this picture now; read without the locks
        self._lineart: OrderedDict[tuple[str, float], Lineart] = OrderedDict()  # per picture, with the results of its steps
        self._lineart_lock = threading.Lock()
        self.palettes_dir = palettes
        self.offline_dir = OFFLINE_DIR
        self._package: tuple[str, bytes] | None = None  # the live package zip of the last offline.json

    # ------------------------------------------------------------------ helpers

    def resolve(self, path: str | None) -> Path:
        """An image path from a request, restricted to the served directories."""
        if not path or not isinstance(path, str):
            raise BridgeError(HTTPStatus.BAD_REQUEST, "missing path")
        if "\0" in path:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "bad path")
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

    @staticmethod
    def choice(q: dict[str, str]) -> Choice:
        """Which card a request asks for (plan 20): single=1 (forced single card mode), card=N
        (rank), at=X,Y (photo px), official=1 (known designs of official cards), check=1 or 0 (compare outlines with the
        known designs; without it the pipeline's default). BridgeError for malformed values."""
        try:
            at = tuple(float(v) for v in q["at"].split(",")) if q.get("at") else None
            card = int(q.get("card") or 1)
        except ValueError:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "card=N or at=X,Y expected") from None
        if at is not None and len(at) != 2 or card < 1:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "card=N (from 1) or at=X,Y expected")
        check = q["check"] in ("1", "true") if q.get("check") else Options.check
        return q.get("single") in ("1", "true"), card, at, q.get("official") in ("1", "true"), check

    def result(self, p: Path, choice: Choice = (False, 1, None, False, Options.check)) -> Result:
        """The pipeline's result for the chosen card; detections and results are cached, so choosing
        another card of the same picture does not detect again."""
        single, card, at, official, check = choice
        dkey, key = (str(p), single, official, check), (str(p), single, card, at, official, check)
        with self._lock:  # one detection at a time
            if key in self._results:
                self._results.move_to_end(key)
                return self._results[key]
            det = self._detections.get(dkey)
            if det is None:
                # The check decides card by card whether the card finder's outline is taken, `finder` would always take it.
                opts = Options(**{**self.options.__dict__, "single": single, "official": official, "check": check,
                                  "finder": self.options.finder and not check})
                t0 = time.perf_counter()
                image = load_image(p, opts.work_size)
                with self._told(p) as on_step:
                    det = detect(image, opts, load_s=time.perf_counter() - t0, on_step=on_step)
                self._detections[dkey] = det
                while len(self._detections) > self.cache_size:
                    self._detections.popitem(last=False)
            self._detections.move_to_end(dkey)
            with self._told(p) as on_step:
                r = extract(det, card, at, on_step)
            self._results[key] = r
            while len(self._results) > self.cache_size:
                self._results.popitem(last=False)
            return r

    # ------------------------------------------------------------------ browser detection (plan 17)

    def offline_manifest(self) -> dict[str, Any] | None:
        """dist/offline/offline.json with the package entry of the current source (None: not built)."""
        f = self.offline_dir / "offline.json"
        if not f.exists():
            return None
        manifest = json.loads(f.read_text())
        data = package_zip()
        manifest["runtime"]["package"] = package_entry(data)
        self._package = (manifest["runtime"]["package"]["path"], data)
        return manifest

    def offline_file(self, path: str) -> Path | bytes | None:
        """A file of the browser bundle by its URL path (no query): the live package zip, a file of
        dist/offline/, or a model from .models/ (dist/offline/models/ otherwise). None: not there."""
        rel = path.lstrip("/")
        if self._package and rel == self._package[0]:
            return self._package[1]
        roots = [(MODELS_DIR, rel[len("models/"):]), (self.offline_dir, rel)] if rel.startswith("models/") else [(self.offline_dir, rel)]
        for root, sub in roots:
            target = (root / sub).resolve()
            if root.resolve() in target.parents and target.is_file():
                return target
        return None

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
        """Every image of the served folders, with its annotations and whether it is an official scan.

        `annotations`: the saved cards of the image (plan 22), by card id; `annotation`: the first of
        them (the list's annotated state).

        Official: flagged `"official": true` in the `links.jsonl` of its folder (as for
        `card-straightener extract --links`); the picker lists them apart from the photos. That file's
        `url` (the image) and `page` (where it was found) come along as `link`, its `tags` (and `number`,
        the cards in a photo tagged `multiple`) as they are, for the info panel."""
        rows: dict[str, list[dict[str, Any]]] = {}
        for r in self.annotation_rows():
            rows.setdefault(r.get("path"), []).append(r)
        links: dict[Path, dict[str, dict[str, Any]]] = {}
        out = []
        for p in iter_images(self.dirs):
            if self.only is not None and p.name not in self.only and self.uploads not in p.parents:
                continue
            if p.parent not in links:
                links[p.parent] = {str(r.get("name")): r for r in read_jsonl(p.parent / "links.jsonl")}
            meta = links[p.parent].get(p.name) or {}
            link = {k: meta[k] for k in ("url", "page") if isinstance(meta.get(k), str)}
            key = rel_path(p)
            try:
                w, h = oriented_size(p)
            except OSError:
                continue
            anns = annotations_of(rows.get(key, []), key)
            tags = [str(t) for t in meta.get("tags", []) if isinstance(t, str)] if isinstance(meta.get("tags"), list) else []
            number = meta.get("number") if isinstance(meta.get("number"), int) else None
            out.append({"path": key, "name": p.name, "sha256": self.sha256(p), "size": [w, h],
                        "official": meta.get("official") is True, "link": link or None, "tags": tags, "number": number,
                        "annotation": anns[0] if anns else None, "annotations": anns})
        return {"images": out}

    def picks(self, sha256: str) -> dict[str, Any]:
        """Saved annotations of an image identified by content (files opened from disk), by card id;
        `annotation`: the first of them. The cards come from the records of one path (the newest
        record with this content names it)."""
        rows = self.annotation_rows()
        last = next((r for r in reversed(rows) if sha256 and r.get("sha256") == sha256), None)
        if last is None:
            return {"annotation": None, "annotations": []}
        anns = annotations_of(rows, last.get("path"))
        return {"annotation": anns[0], "annotations": anns}

    def _annotatable(self, path: str | None) -> Path:
        p = self.resolve(path)
        if self.is_temporary_upload(p):
            raise BridgeError(HTTPStatus.CONFLICT, "uploaded pictures are only kept while the server runs; "
                              "start it with --uploads DIR (e.g. data/uploads) to annotate them")
        return p

    def saved_cards(self, p: Path) -> list[dict[str, Any]]:
        f = self.annotations_for(p)
        return annotations_of(read_jsonl(f), rel_path(p))

    @staticmethod
    def card_id(value: Any, allow_new: bool) -> int | None:
        if value is None and allow_new:
            return None
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "card must be a card id (1, 2, ...)"
                              + (" or null for a new card" if allow_new else ""))
        return value

    def remove(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Remove one saved card of an image (it goes to the history file)."""
        p = self._annotatable(payload.get("path"))
        card = self.card_id(payload.get("card"), allow_new=False)
        with ANNOTATIONS_LOCK:
            removed = remove_annotation(p, card, path=self.annotations_for(p))
            if removed is None:
                raise BridgeError(HTTPStatus.NOT_FOUND, f"card {card} is not saved for this image")
            saved = self.saved_cards(p)
        return {"ok": True, "removed": removed, "annotations": saved, "file": rel_path(self.annotations_for(p))}

    def image_png(self, path: str | None) -> bytes:
        return encode_png(load_image(self.resolve(path)).bgr)

    def detect(self, path: str | None, choice: Choice = (False, 1, None, False, Options.check)) -> dict[str, Any]:
        p = self.resolve(path)
        try:
            r = self.result(p, choice)
        except DetectionError as exc:
            return {"error": str(exc), "layers": []}
        return detect_json(r, rel_path(p))

    @contextmanager
    def _told(self, p: Path) -> Iterator[Callable[[str], None]]:
        """For the work inside: a function that takes what runs now, for `step`."""
        def on_step(name: str) -> None:
            self._steps[str(p)] = name

        try:
            yield on_step
        finally:
            self._steps.pop(str(p), None)

    def step(self, path: str | None) -> dict[str, str]:
        """What runs for this picture now: the step of the detection (`OnStep` in pipeline.py) or the model of the line art; "" if
        that is nothing. Answers at once, also during the work."""
        return {"step": self._steps.get(str(self.resolve(path)), "")}

    def outline(self, path: str | None, choice: Choice = (False, 1, None, False, Options.check)) -> dict[str, Any]:
        """The detected outline as guides to adopt ("Adopt: outline"): see `outline_guides`."""
        p = self.resolve(path)
        try:
            r = self.result(p, choice)
        except DetectionError as exc:
            return {"error": str(exc)}
        key = (str(p), *choice)
        with self._lock:
            if key not in self._outlines:
                self._outlines = {k: v for k, v in self._outlines.items() if k in self._results}
                self._outlines[key] = outline_json(r, rel_path(p))
            return self._outlines[key]

    def layer_png(self, path: str | None, name: str | None, choice: Choice = (False, 1, None, False, Options.check)) -> bytes:
        r = self.result(self.resolve(path), choice)
        try:
            return encode_png(render_layer(r, name or ""))
        except KeyError:
            raise BridgeError(HTTPStatus.NOT_FOUND, f"layer not available: {name}") from None

    def info(self, payload: dict[str, Any]) -> dict[str, Any]:
        """What a flat card shows and where (plan 34): `CardInfo.record`; and which card it is (plan 44): `identity`, null without
        its models. `missing_models` names those that are not there."""
        card = load_image(self.resolve(payload.get("path"))).bgr
        missing = [name for name in ("identity", "print") if not models.available(name)]
        try:
            which = identity.identify(card).record() if "identity" not in missing else None
        except models.ModelFailed:
            which, missing = None, ["identity", *missing]
        return {**inspect(card).record(), "identity": which, "missing_models": missing}

    def keep_boxes(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Keep the checked boxes of a flat card as test data (plan 35), with what is recognised now. Only its hash
        tells which picture it is, so an upload may be a temporary one."""
        p, name = self.resolve(payload.get("path")), payload.get("name")
        if not isinstance(name, str) or not 0 < len(name) <= 255:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "name must be the file name of the card")
        try:
            right = boxes.checked(payload.get("boxes"))
        except ValueError as exc:
            raise BridgeError(HTTPStatus.BAD_REQUEST, str(exc)) from None
        card = load_image(p).bgr
        h, w = card.shape[:2]
        record = boxes.keep(self.sha256(p), name, (w, h), right, boxes.boxes(inspect(card).record(), w / h), self.info_boxes)
        return {"ok": True, "record": record, "file": rel_path(self.info_boxes)}

    def kept_boxes(self, sha256: str) -> dict[str, Any]:
        """The kept boxes of a flat card, for the page to go on with them; `record` is null if there are none."""
        return {"record": boxes.kept(sha256, self.info_boxes)}

    def lineart(self, payload: dict[str, Any]) -> tuple[bytes, str]:
        """The line art of a flat card (plan 30): body and content type. `options`: the settings that
        differ from the defaults; `colors`: flat colours, too; `composition`: planes, shapes and main lines, too. Without `picture` the answer is
        `pictures.info`, with it that picture as PNG, with `svg` that drawing as SVG, with
        `legend` the colours of colour by numbers and their pens. The steps are
        cached, so asking for the pictures of a result one by one computes nothing twice."""
        p = self.resolve(payload.get("path"))
        name, vector, dpi, legend = payload.get("picture"), payload.get("svg"), payload.get("dpi", 300), payload.get("legend") is True
        if isinstance(dpi, bool) or not isinstance(dpi, (int, float)) or not 10 <= dpi <= 2400:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "dpi must be between 10 and 2400")
        try:
            options = from_json(payload.get("options") or {})
        except ValueError as exc:
            raise BridgeError(HTTPStatus.BAD_REQUEST, str(exc)) from None
        with self._lineart_lock:  # one at a time: the large models need much memory
            key = (str(p), p.stat().st_mtime)
            card = self._lineart.pop(key, None) or Lineart(load_image(p).bgr)
            self._lineart[key] = card
            while len(self._lineart) > 2:
                self._lineart.popitem(last=False)
            try:
                with self._told(p) as on_step, models.listen(on_step):
                    result = card.run(options, colors=legend or payload.get("colors") is True or (name or vector) in pictures.COLORED,
                                      composition=payload.get("composition") is True or name in pictures.COMPOSED)
                if legend:
                    return json.dumps(result.legend_json()).encode("utf-8"), "application/json; charset=utf-8"
                if vector:
                    return pictures.svg(result, str(vector), float(dpi)).encode("utf-8"), "image/svg+xml"
                if name:
                    return encode_png(cv2.cvtColor(pictures.picture(result, str(name)), cv2.COLOR_RGBA2BGRA)), "image/png"
            except ValueError as exc:
                raise BridgeError(HTTPStatus.BAD_REQUEST, str(exc)) from None
            except KeyError:
                raise BridgeError(HTTPStatus.NOT_FOUND, f"not available: {name or vector}") from None
            return json.dumps(pictures.info(card, result)).encode("utf-8"), "application/json; charset=utf-8"

    def palettes(self) -> dict[str, Any]:
        """The pens for colour by numbers (plan 31): the palettes in the folder, and the files that are none."""
        found, errors = [], []
        for path in sorted(self.palettes_dir.glob("*.json")):
            try:
                found.append(pens.load(path).to_json())
            except (OSError, ValueError) as exc:
                errors.append({"file": path.name, "error": str(exc)})
        return {"palettes": found, "errors": errors}

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Save one card of an image: `card` replaces that saved card, null (or missing) adds a new one."""
        p = self._annotatable(payload.get("path"))
        card = self.card_id(payload.get("card"), allow_new=True)
        quad = payload.get("quad")
        try:
            quad = [point(p) for p in quad]
        except MALFORMED:
            quad = []
        if len(quad) != 4:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "quad must be 4 finite points [x, y]")
        try:
            points = payload.get("points") or {}
            points = {e: [point(p) for p in points.get(e, [])] for e in EDGES}
            guides = save_guides(payload)
            pinned = payload.get("pinned") or {}
            pinned = {c: point(pinned[c]) for c in CORNERS if pinned.get(c)}
        except MALFORMED:
            raise BridgeError(HTTPStatus.BAD_REQUEST, "points, pinned and guides must hold finite points [x, y]") from None
        extra = {"sha256": self.sha256(p), "points": points, "pinned": pinned,
                 **({"guides": guides} if guides else {}),
                 **save_bend(payload),
                 "saved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        with ANNOTATIONS_LOCK:  # the check and the change in one step
            if card is not None and card not in {card_of(r) for r in self.saved_cards(p)}:
                raise BridgeError(HTTPStatus.CONFLICT, f"card {card} is not saved for this image (removed meanwhile?)")
            record = upsert_annotation(p, quad, str(payload.get("note") or ""), path=self.annotations_for(p),
                                       checked_by="manual (web picker)", extra=extra, card=card)
            saved = self.saved_cards(p)
        return {"ok": True, "annotation": record, "annotations": saved,
                "file": rel_path(self.annotations_for(p))}


def make_handler(bridge: Bridge, allowed_hosts: set[str] | None):
    """HTTP handler class: serves the picker's static files from src/web/ and the JSON API under /api/.

    The web apps are served as they are, unbuilt (ES modules). A path missing in src/web/ is looked
    up in src/web/public/, which Vite copies to the root of the build (favicons, app icons).

    Routes (all answered by `bridge`; errors come back as {"error": ...} with a status code):

    * GET /api/ping: server status, served folders, whether uploads are kept.
    * GET /api/images: the images in the served folders with their saved annotations, and from
      the folder's links.jsonl whether each is an official scan and its source links.
    * GET /api/picks?sha256=: the saved annotations (cards) of an image identified by its content.
    * GET /api/image?path=: the image as PNG (EXIF orientation applied).
    * GET /api/detect?path=: run the pipeline: quad, side hints, candidates, cards, warnings, layer names.
    * GET /api/step?path=: what runs for this picture now, "" if nothing: the step of /api/detect or the model of /api/lineart (the pages ask meanwhile, plan 51).
    * GET /api/outline?path=: the detected outline as guides ("Adopt: outline").
    * GET /api/layer?path=&name=: one debug layer as PNG.
      All three take the card (plan 20): &card=N (rank in the card list) or &at=X,Y, &single=1, &official=1 and &check=1 (or 0).
    * POST /api/upload: raw image bytes (file name in X-Filename), stored so the routes above can use it.
    * POST /api/info: {path}: what a flat card shows and where (plan 34).
    * POST /api/info-boxes: {path, name, boxes}: keep the checked boxes of a flat card as test data (plan 35).
    * GET /api/info-boxes?sha256=: the kept record of a picture, or null.
    * POST /api/lineart: {path, options, picture | svg, dpi}: line art of a flat card (plan 30).
    * POST /api/save: JSON annotation (quad, edge points, pins, guides, bend, note) of one card: `card`
      replaces that saved card, null adds a new card (plan 22); the old record goes to the history file.
    * POST /api/remove: {path, card}: remove a saved card (to the history file).

    With `allowed_hosts`, API requests with another Host header are refused (DNS rebinding).
    """
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(WEB_DIR), **kwargs)

        # Static files: the source folder first, then public/ (see above).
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

        # Helpers of the API: host check, answers, request bodies.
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

        def _length(self, limit: int, message: str) -> int:
            """The request body's size, checked."""
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length < 0:
                raise BridgeError(HTTPStatus.BAD_REQUEST, "bad Content-Length")
            if length > limit:
                raise BridgeError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, message)
            return length

        def _json_body(self, limit: int) -> dict[str, Any]:
            """The JSON object of a request. Only with its content type: no simple cross-site form posts."""
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                raise BridgeError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "expected application/json")
            length = self._length(limit, "payload too large")
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:  # not JSON, or not UTF-8
                raise BridgeError(HTTPStatus.BAD_REQUEST, "malformed JSON") from None
            if not isinstance(payload, dict):
                raise BridgeError(HTTPStatus.BAD_REQUEST, "expected a JSON object")
            return payload

        def _api(self, method: str):
            """Answer an API request: check the host, call the route's `bridge` method, turn errors into JSON."""
            url = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if not self._host_ok():
                    raise BridgeError(HTTPStatus.FORBIDDEN, "unexpected Host header")
                route = (method, url.path)
                # Reading: status, images, annotations, detection results.
                if route == ("GET", "/api/ping"):
                    return self._json(bridge.ping())
                if route == ("GET", "/api/images"):
                    return self._json(bridge.images())
                if route == ("GET", "/api/picks"):
                    return self._json(bridge.picks(q.get("sha256", "")))
                if route == ("GET", "/api/info-boxes"):
                    return self._json(bridge.kept_boxes(q.get("sha256", "")))
                if route == ("GET", "/api/palettes"):
                    return self._json(bridge.palettes())
                if route == ("GET", "/api/image"):
                    return self._send(HTTPStatus.OK, bridge.image_png(q.get("path")), "image/png")
                if route == ("GET", "/api/detect"):
                    return self._json(bridge.detect(q.get("path"), bridge.choice(q)))
                if route == ("GET", "/api/step"):
                    return self._json(bridge.step(q.get("path")))
                if route == ("GET", "/api/outline"):
                    return self._json(bridge.outline(q.get("path"), bridge.choice(q)))
                if route == ("GET", "/api/layer"):
                    return self._send(HTTPStatus.OK, bridge.layer_png(q.get("path"), q.get("name"), bridge.choice(q)), "image/png")

                # Writing: uploads and annotations (the body is checked before it is read).
                if route == ("POST", "/api/upload"):
                    ctype = self.headers.get("Content-Type") or ""
                    if not (ctype.startswith("application/octet-stream") or ctype.startswith("image/")):
                        raise BridgeError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "expected the image bytes")
                    length = self._length(MAX_UPLOAD, "image too large")
                    name = unquote(self.headers.get("X-Filename") or "")
                    return self._json(bridge.upload(self.rfile.read(length), name))
                if route == ("POST", "/api/info"):
                    return self._json(bridge.info(self._json_body(10_000)))
                if route == ("POST", "/api/info-boxes"):
                    return self._json(bridge.keep_boxes(self._json_body(100_000)))
                if route == ("POST", "/api/lineart"):
                    return self._send(HTTPStatus.OK, *bridge.lineart(self._json_body(200_000)))
                if route == ("POST", "/api/save"):
                    return self._json(bridge.save(self._json_body(2_000_000)))
                if route == ("POST", "/api/remove"):
                    return self._json(bridge.remove(self._json_body(100_000)))
                raise BridgeError(HTTPStatus.NOT_FOUND, "unknown endpoint")
            except BridgeError as exc:
                self._json({"error": str(exc)}, exc.status)
            except Exception as exc:  # report, keep serving
                self.log_error("API error on %s: %r", self.path, exc)
                self._json({"error": f"{type(exc).__name__}: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_GET(self):
            if self.path.startswith("/api/"):
                return self._api("GET")
            url = urlsplit(self.path)

            # Files that a build has and the source folder does not: made or looked up by the bridge.
            if url.path == "/about.json":
                return self._json(about(ROOT))
            if url.path == "/offline.json":
                manifest = bridge.offline_manifest()
                if manifest is None:
                    return self._json({"error": "the browser bundle is not built: uv run scripts/build_offline.py"}, HTTPStatus.NOT_FOUND)
                return self._json(manifest)
            if url.path.startswith(("/pyodide/", "/ort/", "/models/")):
                found = bridge.offline_file(unquote(url.path))
                if found is None:
                    return self._json({"error": "not in the browser bundle"}, HTTPStatus.NOT_FOUND)
                if isinstance(found, bytes):
                    return self._send(HTTPStatus.OK, found, "application/zip")
                ctype = self.guess_type(str(found)) or "application/octet-stream"
                return self._send(HTTPStatus.OK, found.read_bytes(), ctype)

            # Everything else is a static file (`translate_path`).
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
    p.add_argument("--card-model", action="store_true", help="use the learned card finder, as extract --card-model (needs the optional model)")
    p.add_argument("--occlusion", action="store_true",
                   help="compute the occlusion mask (what covers the card) as a layer; better with --depth")
    p.add_argument("--edge-model", action="store_true",
                   help="occlusion with the learned edge detector (implies --occlusion; needs the optional model)")
    p.add_argument("--masked-pass", choices=("auto", "always", "off"), default="auto",
                   help="several cards: look again with the found cards masked out, as extract --masked-pass "
                        "(auto = when at least two cards were found)")
    p.add_argument("--annotations", type=Path, default=ANNOTATIONS_FILE, help="where saved corners go")
    p.add_argument("--only", type=Path, metavar="LIST", help="list only the pictures named in this text file "
                   "(one per line; what follows the name, and lines with #, are ignored)")
    p.add_argument("--info-boxes", type=Path, default=boxes.INFO_BOXES_FILE, help="where the card info page keeps checked boxes as test data")
    p.add_argument("--uploads", type=Path, help="keep pictures uploaded from the browser in this folder "
                   "(default: a temporary folder, removed on exit; uploads cannot be annotated then)")
    p.add_argument("--pens", type=Path, default=PALETTES_DIR, help="folder with palettes of pens for colour by numbers (default data/pens)")
    args = p.parse_args(argv)

    dirs = [d for d in args.dirs if d.is_dir()]
    if not dirs:
        p.error("no existing image folder given")
    only = None
    if args.only:
        if not args.only.is_file():
            p.error(f"no such file: {args.only}")
        only = {line.split()[0] for line in args.only.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")}
    bridge = Bridge(dirs, args.annotations, args.depth, uploads=args.uploads, occlusion=args.occlusion,
                    edge_model=args.edge_model, masked_pass=args.masked_pass, palettes=args.pens, info_boxes=args.info_boxes, only=only,
                    finder=args.card_model)
    local = {"127.0.0.1", "localhost", "::1"}
    allowed = local if args.host in local else None  # on a LAN address any Host is accepted
    server = ThreadingHTTPServer((args.host, args.port), make_handler(bridge, allowed))
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(f"Web apps: http://{shown}:{server.server_address[1]}/  (folders: {', '.join(map(str, dirs))})")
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
