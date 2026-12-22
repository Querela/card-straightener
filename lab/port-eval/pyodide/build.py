#!/usr/bin/env python3
"""Build the self-hosted Pyodide bundle of plan 13 into dist/port-eval/pyodide/.

The folder is static files only (serve it from GitHub Pages or `python -m http.server`):
  pyodide.mjs, pyodide.asm.mjs, pyodide.asm.wasm, python_stdlib.zip  the Pyodide core (npm tarball)
  pyodide-lock.json   trimmed to the packages below (sha256 rewritten for slimmed wheels)
  *.whl               numpy and opencv-python from the Pyodide CDN, checked against the lock
  card_straightener.zip  src/card_straightener + lab/port-eval/py (portlab, entry)
  detector.mjs        the loader and detect() API (lab/port-eval/pyodide/detector.mjs)

  python3 lab/port-eval/pyodide/build.py           # slim: cv2/data (Haar cascades) dropped
  python3 lab/port-eval/pyodide/build.py --full    # wheels as published
  python3 lab/port-eval/pyodide/build.py --opencv-wheel dist/port-eval/pyodide-build/dist/<whl> --out pyodide-cv51
      # phase 5b: our own OpenCV 5.1 build (scripts/pyodide/build_opencv.sh since plan 17) in place of Pyodide's 4.11 wheel
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import shutil
import tarfile
import urllib.request
import zipfile
from pathlib import Path

VERSION = "314.0.8"
NPM = f"https://registry.npmjs.org/pyodide/-/pyodide-{VERSION}.tgz"
NPM_INTEGRITY = None  # filled from the registry metadata (sha512)
CDN = f"https://cdn.jsdelivr.net/pyodide/v{VERSION}/full/"
PACKAGES = ["numpy", "opencv-python"]
CORE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip"]

LAB = Path(__file__).resolve().parents[1]
ROOT = LAB.parents[1]
CACHE = ROOT / "dist" / "port-eval" / "dl"
OUT = ROOT / "dist" / "port-eval" / "pyodide"  # --out changes the folder name


def fetch(url: str, target: Path) -> bytes:
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "card-straightener-build"})
        with urllib.request.urlopen(req, timeout=300) as resp:
            target.write_bytes(resp.read())
    return target.read_bytes()


def npm_core() -> dict[str, bytes]:
    meta = json.loads(fetch(f"https://registry.npmjs.org/pyodide/{VERSION}", CACHE / f"pyodide-{VERSION}.json"))
    blob = fetch(NPM, CACHE / f"pyodide-{VERSION}.tgz")
    algo, digest = meta["dist"]["integrity"].split("-", 1)
    if base64.b64encode(hashlib.new(algo, blob).digest()).decode() != digest:
        raise ValueError("npm tarball integrity mismatch")
    out = {}
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        for name in CORE + ["pyodide-lock.json"]:
            out[name] = tar.extractfile(f"package/{name}").read()  # type: ignore[union-attr]
    return out


def slim_wheel(data: bytes, drop: str) -> bytes:
    """Repack a wheel without the files under `drop` (and their RECORD lines)."""
    src = zipfile.ZipFile(io.BytesIO(data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as dst:
        for info in src.infolist():
            if info.filename.startswith(drop):
                continue
            body = src.read(info)
            if info.filename.endswith(".dist-info/RECORD"):
                body = b"".join(line + b"\n" for line in body.splitlines() if not line.startswith(drop.encode()))
            dst.writestr(info, body)
    return buf.getvalue()


def package_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted((ROOT / "src" / "card_straightener").glob("*.py")):
            z.write(f, f"card_straightener/{f.name}")
        for f in sorted((LAB / "py").glob("*.py")):
            z.write(f, f.name)
    return buf.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--full", action="store_true", help="keep the wheels as published (no slimming)")
    ap.add_argument("--opencv-wheel", type=Path, help="a cv2 wheel built for this Pyodide (scripts/pyodide/build_opencv.sh)")
    ap.add_argument("--out", default="pyodide", help="folder under dist/port-eval (default: pyodide)")
    args = ap.parse_args()
    global OUT
    OUT = ROOT / "dist" / "port-eval" / args.out
    core = npm_core()
    lock = json.loads(core.pop("pyodide-lock.json"))
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name, data in core.items():
        (OUT / name).write_bytes(data)
    packages = {}
    for name in PACKAGES:
        entry = dict(lock["packages"][name])
        if name == "opencv-python" and args.opencv_wheel:
            # own build: same lock key (detector.mjs loads "opencv-python"), the wheel's file and version
            data = args.opencv_wheel.read_bytes()
            entry |= {"file_name": args.opencv_wheel.name, "version": args.opencv_wheel.name.split("-")[1],
                      "sha256": hashlib.sha256(data).hexdigest()}
            (OUT / entry["file_name"]).write_bytes(data)
            packages[name] = entry
            continue
        data = fetch(CDN + entry["file_name"], CACHE / entry["file_name"])
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"sha256 mismatch for {entry['file_name']}")
        if name == "opencv-python" and not args.full:
            data = slim_wheel(data, "cv2/data/")
            entry["sha256"] = hashlib.sha256(data).hexdigest()
        (OUT / entry["file_name"]).write_bytes(data)
        packages[name] = entry
    lock["packages"] = packages
    (OUT / "pyodide-lock.json").write_text(json.dumps(lock))
    (OUT / "card_straightener.zip").write_bytes(package_zip())
    shutil.copy(LAB / "pyodide" / "detector.mjs", OUT / "detector.mjs")
    total = 0
    for f in sorted(OUT.iterdir()):
        total += f.stat().st_size
        print(f"{f.stat().st_size / 1e6:8.2f} MB  {f.name}")
    print(f"{total / 1e6:8.2f} MB  total in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
