"""Where the models run (`CS_DEVICE`, plan 58), with a stand-in for onnxruntime: no GPU is needed. And that
the setting cannot reach the browser, which brings its own runner."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import numpy as np
import pytest

from card_straightener import cli, models

X = np.zeros((1, 3, 8, 8), np.float32)
CPU, CUDA = "CPUExecutionProvider", "CUDAExecutionProvider"
EIGHT_BIT = {("depth", 0), ("click", 0), ("click", 1), ("identity", 0)}


class FakeOrt:
    """onnxruntime as far as models.py uses it. `built`: it has CUDA; `works`: a session gets it."""

    def __init__(self, built: bool, works: bool):
        self.built, self.works = built, works
        self.asked: list[list[str]] = []  # the providers of each session
        self.preloaded = self.probed = 0
        self.SessionOptions = SimpleNamespace

    def get_available_providers(self):
        return [CUDA, CPU] if self.built else [CPU]

    def preload_dlls(self):
        self.preloaded += 1
        print("Failed to load libcudnn.so")  # the real one prints to stdout, too

    def InferenceSession(self, path, options=None, *, providers):
        if isinstance(path, str):
            self.asked.append(providers)
        else:
            self.probed += 1  # the tiny model that tries CUDA
        got = [p for p in providers if p == CPU or self.works]
        return SimpleNamespace(get_providers=lambda: got, get_inputs=lambda: [SimpleNamespace(name="x")],
                               run=lambda _names, inputs: [inputs["x"]])


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("CS_DEVICE", raising=False)
    models.set_runner(None)
    yield
    models.set_runner(None)


@pytest.fixture
def ort(monkeypatch):
    def install(built=True, works=True):
        fake = FakeOrt(built, works)
        monkeypatch.setitem(sys.modules, "onnxruntime", fake)
        return fake
    return install


@pytest.mark.parametrize("value", [None, "", "cpu"])
def test_cpu_is_the_default(ort, monkeypatch, value):
    fake = ort()
    if value is not None:
        monkeypatch.setenv("CS_DEVICE", value)
    models.run("edges", 0, X)
    assert fake.asked == [[CPU]] and not fake.preloaded


def test_cuda_except_for_the_8_bit_models(ort, monkeypatch, capsys):
    fake = ort()
    monkeypatch.setenv("CS_DEVICE", "CUDA")
    files = [(name, i) for name, m in models.MODELS.items() for i, f in enumerate(m["files"]) if f.path.endswith(".onnx")]
    for name, index in files:
        models.run(name, index, X)
    on_cpu = {file for file, providers in zip(files, fake.asked, strict=True) if providers == [CPU]}
    assert on_cpu == EIGHT_BIT
    assert all(providers in ([CPU], [CUDA, CPU]) for providers in fake.asked)
    assert fake.preloaded == fake.probed == 1
    assert capsys.readouterr().out == ""  # stdout may be JSON


@pytest.mark.parametrize("built, works", [(False, False), (True, False)])
def test_without_cuda_one_message_and_the_cpu(ort, monkeypatch, capsys, built, works):
    fake = ort(built, works)
    monkeypatch.setenv("CS_DEVICE", "cuda")
    for name in ("edges", "subject", "upscale"):
        assert models.run(name, 0, X).shape == X.shape
    out, err = capsys.readouterr()
    assert out == "" and err.count("the models run on the CPU") == 1
    assert fake.asked == [[CPU]] * 3 and fake.probed == int(built)
    assert not models.failures()


def test_unknown_device_is_an_error_and_no_failed_model(ort, monkeypatch, capsys):
    ort()
    monkeypatch.setenv("CS_DEVICE", "gpu")
    with pytest.raises(ValueError, match="expected cpu or cuda"):
        models.run("edges", 0, X)
    assert not models.failures()
    assert cli.main(["models"]) == 2
    assert "expected cpu or cuda" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["cuda", "nonsense"])
def test_the_browser_never_sees_the_setting(monkeypatch, value):
    """Pyodide has no onnxruntime: with a runner set, it must not be imported, whatever CS_DEVICE says."""
    monkeypatch.setitem(sys.modules, "onnxruntime", None)  # an import raises
    monkeypatch.setenv("CS_DEVICE", value)
    models.set_runner(lambda name, index, x: x + 1, lambda name: True)
    assert models.available("edges")
    assert np.array_equal(models.run("edges", 0, X), X + 1)
    assert not models.failures()


def test_models_command_tells_where_they_run(ort, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["card-straightener"])
    monkeypatch.setenv("CS_DEVICE", "cuda")
    for works, where in ((True, "cuda"), (False, "cpu")):
        models.set_runner(None)
        ort(True, works)
        assert cli.main(["models"]) == 0
        assert f"They run on: {where}" in capsys.readouterr().out


def test_the_tiny_model_is_a_model():
    real = pytest.importorskip("onnxruntime")
    session = real.InferenceSession(models._PROBE, providers=[CPU])
    assert session.run(None, {"x": np.array([3], np.float32)})[0].tolist() == [3]


def test_without_onnxruntime(monkeypatch, capsys):
    """An installation that went wrong, as the first try on Colab: say so, no traceback."""
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    monkeypatch.setattr("sys.argv", ["card-straightener"])
    monkeypatch.setenv("CS_DEVICE", "cuda")
    assert not models.cuda_ready()
    assert "onnxruntime is not installed" in capsys.readouterr().err
    assert cli.main(["models"]) == 1
    assert "They cannot run: onnxruntime is not installed" in capsys.readouterr().out
