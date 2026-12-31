"""MoGe-2 ViT-S as ONNX, also with 8-bit weights, for depth_models.py (plan 49). Only for the comparison: the weights are CC BY-NC-SA 4.0.

The authors withdrew their ONNX files in December 2026, so it is made from the official weights (microsoft/moge-2-vits-normal, model.pt)
with their code (github.com/microsoft/MoGe, MIT), both in ~/.cache/plan49-moge/.
  PYTHONPATH=~/.cache/plan49-moge/code lab/training/.venv/bin/python lab/lineart-eval/export_moge.py   ->  .models/lineart/moge2-small/
"""

import os
import sys
import types
from pathlib import Path

os.environ["XFORMERS_DISABLED"] = "1"
sys.modules["utils3d_moge"] = types.ModuleType("utils3d_moge")  # only for the steps after the network, which are not exported

import torch  # noqa: E402
from moge.model.v2 import MoGeModel  # noqa: E402
from onnxruntime.quantization import QuantType, quantize_dynamic  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / ".models/lineart/moge2-small"
OUT.mkdir(parents=True, exist_ok=True)
model = MoGeModel.from_pretrained(str(Path.home() / ".cache/plan49-moge/model.pt")).eval()
model.onnx_compatible_mode = True
torch.onnx.export(model, (torch.rand(1, 3, 518, 518), torch.tensor(1800)), str(OUT / "model.onnx"), input_names=["image", "num_tokens"],
                  output_names=["points", "normal", "mask", "metric_scale"], dynamic_axes={"image": {0: "batch_size", 2: "height", 3: "width"}}, opset_version=17, dynamo=False)
quantize_dynamic(OUT / "model.onnx", OUT / "model-int8.onnx", weight_type=QuantType.QUInt8, op_types_to_quantize=["MatMul", "Conv"])
for f in sorted(OUT.iterdir()):
    print(f.name, round(f.stat().st_size / 1e6, 1), "MB")
