#!/usr/bin/env python3
"""Build the files for detection in the browser (plan 17) into dist/offline/.

Everything is static and same-origin; `npm run build` copies the folder into dist/web/, the
bridge (`card-straightener webapp`) and `npm run dev` serve it as it is:

  offline.json                      the manifest the page reads: files, sizes, sha256, licenses
  pyodide/<hash8>/                  Pyodide core (npm tarball), trimmed lock file, the NumPy wheel and our
                                    OpenCV 5.1 wheel; the folder name is a hash of its files, because Pyodide
                                    fetches them itself (no ?v= query), so a new version is a new URL
  pyodide/card_straightener-<sha8>.zip   our package (without cli/), fetched by the worker
  ort/<version>/                    onnxruntime-web (from node_modules, npm ci first): loader, glue, wasm
  models/<name>/...                 the browser's model files (same paths as .models/), sha256 checked

  uv run scripts/build_offline.py                  # all of it (models downloaded into .models/ once)
  uv run scripts/build_offline.py --no-models      # without ort/ and models/
  uv run scripts/build_offline.py --opencv-wheel dist/pyodide-build/dist/<wheel>
  uv run scripts/build_offline.py --numpy-wheel    # only fetch NumPy's Pyodide wheel, print its path
                                                   # (scripts/pyodide/build_opencv.sh needs its headers)

The OpenCV wheel comes from scripts/pyodide/build_opencv.sh (about 11 minutes; CI caches it).
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from card_straightener import MODELS_DIR, __version__  # noqa: E402  (no NumPy: build_opencv.sh runs this with plain python3)
from card_straightener.bundle import package_entry, package_zip  # noqa: E402

PYODIDE = "314.0.8"
NPM = f"https://registry.npmjs.org/pyodide/-/pyodide-{PYODIDE}.tgz"
CDN = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/"
CORE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip"]
ORT_FILES = ["ort.wasm.min.mjs", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"]

CACHE = ROOT / "dist" / "offline-cache"  # downloads, kept between builds
OUT = ROOT / "dist" / "offline"
QUANTIZE = ["--with", "onnx==1.24.0", "--with", "sympy==1.14.0"]  # for scripts/quantize.py
WHEELS = ROOT / "dist" / "pyodide-build" / "dist"  # scripts/pyodide/build_opencv.sh

# What each model does in the browser, for the download dialog (the registry describes the CLI).
EFFECT = {
    "depth": {"summary": "Better outline when the card's border blends into the background (e.g. a dark border on a dark table): "
                         "the card stands out as a near plateau. Adds about 5 s per photo.",
              "changes_outline": True, "layers": ["depth"]},
    "finder": {"summary": "Finds cards that the edge search misses or outlines wrongly: overlapping cards, cards in frames, binder pages. With Check with known designs it only proposes. "
                          "Adds a few seconds per photo.", "changes_outline": True, "layers": ["learned cards"]},
    "ocr": {"summary": "Finds printed text lines, to note non-standard or art-only cards. Does not change the outline.",
            "changes_outline": False, "layers": []},
    "edges": {"summary": "A learned edge detector that finds clear acrylic stands for the occlusion layer. Needs a browser "
                         "with JavaScript Promise Integration (Chromium); elsewhere the occlusion layer runs without it.",
              "changes_outline": False, "layers": [], "needs_jspi": True},
    "identity": {"summary": "Recognises the card by its picture, with a list of about 50,000 cards. Without the second one the set is a guess if there are reprints.",
                 "changes_outline": False, "layers": []},
    "print": {"summary": "Reads the number and the language, to tell the exact printing. Works only together with the first one.",
              "changes_outline": False, "layers": []},
}

# The same for the line art page; `standard`: ticked when the page asks for the first download.
LINEART = {
    "edges": {"summary": "Finds the lines of the drawing. Without it the lines come from dark strokes and colour borders and are busier.", "standard": True},
    "ocr": {"summary": "Finds printed text, so it can give way to the picture around it.", "standard": True},
    "subject": {"summary": "Finds the main subject, which then gets the bold outline and more detail than the background.", "standard": True},
    "upscale": {"summary": "Smooth lines from small pictures (below about 500 px). Adds about 15 s once per picture.", "standard": True},
    "drawing": {"summary": "Clean lines as an illustrator would draw them, to mix with the others. Adds about 20 s once per picture.", "standard": False},
    "click": {"summary": "Finds the object at a point you click, to add a second subject or to remove something. Adds about 10 s once per picture.",
              "standard": False},
    "depth": {"summary": "Estimates what is near and far, for Planes, Basic shapes and Main lines in Analysis. Without it only light and dark sort them. "
                         "Adds about 5 s once per picture.", "standard": False},
    "figure": {"summary": "Finds drawn figures with arms and legs, which the small subject model often misses. Adds about 20 s once per picture "
                          "and needs more than 1 GB of memory, so better not on a phone.", "standard": False},
}


def log(msg: str) -> None:
    print(msg, flush=True)


def fetch(url: str, target: Path) -> bytes:
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        log(f"fetch   {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "card-straightener-build"})
        with urllib.request.urlopen(req, timeout=300) as resp:
            data = resp.read()
        tmp = target.with_suffix(target.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(target)
    return target.read_bytes()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def npm_core() -> tuple[dict[str, bytes], dict]:
    """The Pyodide core files and its lock file, from the npm tarball (integrity checked)."""
    meta = json.loads(fetch(f"https://registry.npmjs.org/pyodide/{PYODIDE}", CACHE / f"pyodide-{PYODIDE}.json"))
    blob = fetch(NPM, CACHE / f"pyodide-{PYODIDE}.tgz")
    algo, digest = meta["dist"]["integrity"].split("-", 1)
    if base64.b64encode(hashlib.new(algo, blob).digest()).decode() != digest:
        raise ValueError("npm tarball integrity mismatch")
    out = {}
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        for name in CORE + ["pyodide-lock.json"]:
            out[name] = tar.extractfile(f"package/{name}").read()  # type: ignore[union-attr]
    return out, json.loads(out.pop("pyodide-lock.json"))


def numpy_wheel(lock: dict) -> tuple[dict, bytes]:
    entry = dict(lock["packages"]["numpy"])
    data = fetch(CDN + entry["file_name"], CACHE / entry["file_name"])
    if sha256(data) != entry["sha256"]:
        raise ValueError(f"sha256 mismatch for {entry['file_name']}")
    return entry, data


def opencv_wheel(path: Path | None) -> Path:
    if path is None:
        found = sorted(WHEELS.glob("opencv_python_headless-*.whl"), key=lambda p: p.stat().st_mtime)
        if not found:
            sys.exit(f"no OpenCV wheel in {WHEELS.relative_to(ROOT)}: build it with scripts/pyodide/build_opencv.sh "
                     "(about 11 minutes) or pass --opencv-wheel")
        path = found[-1]
    return path


def file_entry(rel: str, data: bytes) -> dict:
    return {"path": rel, "size": len(data), "sha256": sha256(data)}


def build_runtime(opencv: Path) -> dict:
    core, lock = npm_core()
    np_entry, np_data = numpy_wheel(lock)
    cv_data = opencv.read_bytes()
    cv_entry = dict(lock["packages"]["opencv-python"]) | {
        "file_name": opencv.name, "version": opencv.name.split("-")[1], "sha256": sha256(cv_data)}
    lock["packages"] = {"numpy": np_entry, "opencv-python": cv_entry}  # the worker loads "opencv-python"
    files = {**core, np_entry["file_name"]: np_data, opencv.name: cv_data,
             "pyodide-lock.json": json.dumps(lock, sort_keys=True).encode()}
    folder_hash = sha256("".join(f"{n}:{sha256(d)}\n" for n, d in sorted(files.items())).encode())[:8]
    base = f"pyodide/{folder_hash}"
    entries = []
    for name, data in sorted(files.items()):
        (OUT / base).mkdir(parents=True, exist_ok=True)
        (OUT / base / name).write_bytes(data)
        entries.append(file_entry(f"{base}/{name}", data))
    pkg = package_zip()
    pkg_entry = package_entry(pkg)
    (OUT / pkg_entry["path"]).write_bytes(pkg)
    return {"pyodide": PYODIDE, "index": f"{base}/", "numpy": np_entry["version"], "opencv": cv_entry["version"],
            "files": entries, "package": pkg_entry}


def build_ort() -> dict:
    pkg = ROOT / "node_modules" / "onnxruntime-web"
    if not pkg.exists():
        sys.exit("node_modules/onnxruntime-web is missing: run npm ci first (or pass --no-models)")
    version = json.loads((pkg / "package.json").read_text())["version"]
    base = f"ort/{version}"
    (OUT / base).mkdir(parents=True, exist_ok=True)
    entries = []
    for name in ORT_FILES:
        data = (pkg / "dist" / name).read_bytes()
        (OUT / base / name).write_bytes(data)
        entries.append(file_entry(f"{base}/{name}", data))
    return {"version": version, "index": f"{base}/", "files": entries}


def copy_licenses(name: str, folder: Path) -> None:
    """The texts that have to go with a model, next to it: the license, and the authors' notice if they have one."""
    public = ROOT / "src" / "web" / "public"
    entry = next(m for m in json.loads((public / "third-party.json").read_text())["models"] if m["model"] == name)
    for key, target in (("license_file", "LICENSE"), ("notice_file", "NOTICE")):
        if entry.get(key):
            shutil.copyfile(public / entry[key], folder / f"{name}-{target}.txt")


def build_models() -> list[dict]:
    from card_straightener.imageio import file_sha256
    from card_straightener.models import MODELS, download

    out = []
    for name, info in MODELS.items():
        download(name, log=log, browser_only=True)
        files = []
        for index, f in enumerate(info["files"]):
            if not f.browser:
                continue
            if f.quantized and not (MODELS_DIR / f.quantized).exists():
                log(f"quantize {f.path} (about 1 minute)")
                subprocess.run(["uv", "run", *QUANTIZE, str(ROOT / "scripts" / "quantize.py")], check=True, cwd=ROOT)
            path = f.quantized or f.path
            src = MODELS_DIR / path
            rel = f"models/{path}"
            (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, OUT / rel)
            copy_licenses(name, (OUT / rel).parent)
            files.append({"path": rel, "size": src.stat().st_size, "sha256": file_sha256(src), "index": index})
        out.append({"name": name, "title": info["title"], "uses": list(info["uses"]),
                    **EFFECT.get(name, {"summary": "", "changes_outline": False, "layers": []}),
                    **({"lineart": LINEART[name]} if name in LINEART else {}),
                    **{k: info[k] for k in ("homepage", "project", "license", "license_url", "paper")},
                    "files": files})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--opencv-wheel", type=Path, help="our cv2 wheel (default: the newest in dist/pyodide-build/dist/)")
    ap.add_argument("--no-models", action="store_true", help="leave out onnxruntime-web and the models")
    ap.add_argument("--numpy-wheel", action="store_true", help="only fetch NumPy's Pyodide wheel and print its path")
    args = ap.parse_args()
    if args.numpy_wheel:
        _, lock = npm_core()
        entry, _ = numpy_wheel(lock)
        print(CACHE / entry["file_name"])
        return 0
    wheel = opencv_wheel(args.opencv_wheel)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    manifest = {"format": 1, "version": __version__, "built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "runtime": build_runtime(wheel)}
    if not args.no_models:
        manifest["ort"] = build_ort()
        manifest["models"] = build_models()
    else:
        manifest["models"] = []
    (OUT / "offline.json").write_text(json.dumps(manifest, indent=1) + "\n")
    groups = {"runtime": manifest["runtime"]["files"] + [manifest["runtime"]["package"]],
              "ort": manifest.get("ort", {}).get("files", []),
              **{f"model {m['name']}": m["files"] for m in manifest["models"]}}
    for group, files in groups.items():
        log(f"{sum(f['size'] for f in files) / 1e6:8.2f} MB  {group}")
    total = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    log(f"{total / 1e6:8.2f} MB  total in {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
