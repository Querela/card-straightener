"""The own art network and the number reader as ONNX, for card info, compared with torch on the tune half of the Miror cards.

    PYTHONPATH=out/cardcorpus/code/scanner lab/training/.venv/bin/python lab/training/export_identity.py      # under 1 min

The art network also with 8-bit weights (one scale per channel; the calculation stays in 32 bits), a quarter of the size. The index
is made with the network that is shipped, and is stored with 8 bits as well.
"""

import json
import time

import cv2
import numpy as np
import onnx
import onnxruntime as ort
import torch
from art_train import SIZE, cards, load_index, tensor
from gallery import OUT, art
from identity_eval import WEST, queries
from onnx import helper, numpy_helper
from PIL import Image
from print_eval import reader
from together import network

MODELS = OUT / "models"
LEAST = 2048  # numbers; smaller weights stay as they are


def session(path, threads: int = 4) -> ort.InferenceSession:
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(str(path), so)


def with_small_weights(source, target) -> None:
    """Every large weight of a convolution or a matrix as int8 and a DequantizeLinear node before its use."""
    model = onnx.load(str(source))
    graph, axis = model.graph, {}
    for node in graph.node:
        if node.op_type in ("Conv", "Gemm", "MatMul") and len(node.input) > 1:
            flipped = node.op_type == "MatMul" or any(a.name == "transB" and a.i == 0 for a in node.attribute) or (node.op_type == "Gemm" and not any(a.name == "transB" for a in node.attribute))
            axis[node.input[1]] = 1 if flipped else 0
    kept, nodes = [], []
    for w in graph.initializer:
        x = numpy_helper.to_array(w)
        if w.name not in axis or x.size < LEAST or x.dtype != np.float32:
            kept.append(w)
            continue
        a = axis[w.name]
        scale = np.maximum(np.abs(x).max(axis=tuple(i for i in range(x.ndim) if i != a)) / 127, 1e-12).astype(np.float32)
        shape = [-1 if i == a else 1 for i in range(x.ndim)]
        q = np.clip(np.round(x / scale.reshape(shape)), -127, 127).astype(np.int8)
        kept += [numpy_helper.from_array(q, w.name + ".q"), numpy_helper.from_array(scale, w.name + ".s")]
        nodes.append(helper.make_node("DequantizeLinear", [w.name + ".q", w.name + ".s"], [w.name], axis=a))
    del graph.initializer[:]
    graph.initializer.extend(kept)
    rest = list(graph.node)
    del graph.node[:]
    graph.node.extend(nodes + rest)
    onnx.checker.check_model(model)
    onnx.save(model, str(target))


def vectors(run: ort.InferenceSession, images) -> np.ndarray:
    return np.concatenate([run.run(None, {"card": tensor(im)[None].numpy()})[0] for im in images])


def main() -> None:
    MODELS.mkdir(parents=True, exist_ok=True)
    # 1. The art network
    net = network().eval()
    full, small = MODELS / "art.onnx", MODELS / "art-8bit.onnx"
    torch.onnx.export(net, (torch.zeros(1, 3, SIZE[1], SIZE[0]),), str(full), input_names=["card"], output_names=["vector"], opset_version=17, dynamo=False)
    with_small_weights(full, small)
    qs = [q for q in queries() if q["half"] == "tune"]
    arts = np.array([art(u) for u, _ in cards()])
    qs = [q for q in qs if art(q["uid"]) in set(arts)]
    truth, west = np.array([art(q["uid"]) for q in qs]), np.array([q["lang"] in WEST for q in qs])
    images = [cv2.resize(cv2.imread(str(q["image"])), SIZE, interpolation=cv2.INTER_AREA) for q in qs]
    index = load_index()
    index8 = np.round(index / np.abs(index).max() * 127).astype(np.int8)
    ref = None
    for path in (full, small):
        run, t = session(path), time.perf_counter()
        v = vectors(run, images)
        t = (time.perf_counter() - t) / len(images)
        ref = v if ref is None else ref
        for name, ix in (("index 32 bit", index), ("index 8 bit", index8.astype(np.float32) / np.linalg.norm(index8.astype(np.float32), axis=1, keepdims=True))):
            right = arts[(v @ ix.T).argmax(1)] == truth
            print(f"{path.name:14} {path.stat().st_size / 1e6:5.1f} MB, {name}: right {right.mean():.1%} (western {right[west].mean():.1%}), {1000 * t:.0f} ms, likeness to the full one at least {(v * ref).sum(1).min():.4f}")
    # 2. The number reader
    r = reader()
    path = MODELS / "number.onnx"
    torch.onnx.export(r.model, (torch.zeros(6, 1, 48, 384),), str(path), input_names=["strips"], output_names=["letters"], opset_version=17, dynamo=False, dynamic_axes={"strips": {0: "n"}, "letters": {0: "n"}})
    r.slots, r.GRID = r.slots[:3], {"box": ((0,), (0,), (0.92, 1.12))}
    run, worst, spent = session(path), 0.0, 0.0
    for q in qs[:40]:
        x = torch.stack(r.strips(Image.open(q["image"]).convert("RGB")))
        t = time.perf_counter()
        y = run.run(None, {"strips": x.numpy()})[0]
        spent += time.perf_counter() - t
        with torch.no_grad():
            worst = max(worst, float(np.abs(y - r.model(x).numpy()).max()))
    print(f"{path.name:14} {path.stat().st_size / 1e6:5.1f} MB, {1000 * spent / 40:.0f} ms for 6 strips, largest difference to torch {worst:.1e}")
    print(json.dumps({"strips": r.slots, "letters": r.charset}))


if __name__ == "__main__":
    main()
