"""Serve the WebGPU trial (plan 58): the optional models in the browser, WebAssembly against WebGPU.

Makes the real inputs of the models from the drawn card of notebooks/demo_card.py, then serves the page. It needs
`npm ci` (onnxruntime-web) and the models in .models/; a model that is missing is left out.

  uv run lab/webgpu-eval/serve.py           # then open http://localhost:8780/
"""

from __future__ import annotations

import argparse
import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from card_straightener import MODELS_DIR, models
from card_straightener.depth import depth_input
from card_straightener.edge_model import edge_probability
from card_straightener.finder import finder_input
from card_straightener.lineart import lines, subject, upscale
from card_straightener.synth import make_scene

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "notebooks"))
from demo_card import draw_card  # noqa: E402

INPUTS = ROOT / "out" / "webgpu-eval"
FOLDERS = {"ort": ROOT / "node_modules" / "onnxruntime-web" / "dist", "models": MODELS_DIR, "inputs": INPUTS}


def captured(task) -> np.ndarray:
    """The first input that `task` gives to a model. The model does not run."""
    class Got(Exception):
        pass

    def runner(name, index, x):
        raise Got(x)

    models.set_runner(runner)
    try:
        task()
    except models.ModelFailed as exc:
        return exc.__cause__.args[0]
    finally:
        models.set_runner(None)
    raise RuntimeError("no model was called")


def write_inputs() -> None:
    card = draw_card(750)[:, :, :3]
    photo = make_scene(draw_card(), np.random.default_rng(12), (1200, 1600), difficulty=0.5).image
    figure = captured(lambda: subject._figure(card))
    # title, file, input, kind of the output to show (a picture for those the eye has to judge)
    rows = [
        ("Upscaler, one tile (Real-ESRGAN)", "lineart/animevideov3-256.onnx", captured(lambda: upscale.upscale(card[100:400, 200:500])), "rgb"),
        ("Subject (U²-Net small)", "lineart/u2netp.onnx", captured(lambda: subject._compact(card)), None),
        ("Edges (TEED)", "edges/teed.onnx", captured(lambda: edge_probability(card)), None),
        ("Card finder (QuadDet)", "finder/quaddet.onnx", finder_input(photo), None),
        ("Figure (ISNet), original", "lineart/isnet-anime.onnx", figure, None),
        ("Figure (ISNet), 8 bit as in the apps", "lineart/isnet-anime-int8.onnx", figure, None),
        ("Depth (Depth Anything), 8 bit", "depth/depth-anything-v2-small-q8.onnx", depth_input(photo), None),
        # last: on the first computer it took the GPU down, and Firefox then gave none to the models after it
        ("Drawing (Informative Drawings)", "lineart/informative-anime.onnx", captured(lambda: lines.drawing_strength(card)), "gray"),
    ]
    INPUTS.mkdir(parents=True, exist_ok=True)
    listed = []
    for title, file, x, show in rows:
        if not (MODELS_DIR / file).exists():
            print(f"left out: {title}, {MODELS_DIR / file} is missing")
            continue
        name = f"{Path(file).stem}.bin"
        np.ascontiguousarray(x, dtype=np.float32).tofile(INPUTS / name)
        listed.append({"title": title, "file": file, "input": name, "dims": list(x.shape), "show": show,
                       "mb": round((MODELS_DIR / file).stat().st_size / 1e6, 1)})
    (INPUTS / "inputs.json").write_text(json.dumps(listed, indent=1))


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript", ".wasm": "application/wasm"}

    def translate_path(self, path: str) -> str:
        """/ort/, /models/ and /inputs/ lie elsewhere, the rest is in this folder."""
        top, _, rest = path.lstrip("/").partition("/")
        if top not in FOLDERS:
            return super().translate_path(path)
        keep, self.directory = self.directory, str(FOLDERS[top])
        try:
            return super().translate_path("/" + rest)
        finally:
            self.directory = keep

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format, *args) -> None:  # quiet
        pass


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8780)
    args = p.parse_args()
    if not FOLDERS["ort"].is_dir():
        p.error("onnxruntime-web is missing: run npm ci")
    write_inputs()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, directory=str(Path(__file__).parent)))
    print(f"Open http://localhost:{args.port}/  (Ctrl+C to stop)", flush=True)  # WebGPU needs localhost or https
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
