# Trying it online, and models on a GPU

Two ways to try the project without installing it. The notebook is a demo, not a hosted service.

| Way | What runs | GPU | Needs |
| --- | --- | --- | --- |
| [GitHub Pages](https://querela.github.io/card-straightener/) | the web apps, with the detection in your browser | no | nothing |
| [Colab notebook](https://colab.research.google.com/github/Querela/card-straightener/blob/main/notebooks/colab-demo.ipynb) | the Python commands step by step, and for a short look the web apps with the Python backend | optional | a Google account |

## Google Colab

The notebook is [notebooks/colab-demo.ipynb](../notebooks/colab-demo.ipynb). Run the cells from top to bottom; for a GPU choose one under *Runtime › Change runtime type* first. It uses your own photo or a card drawn by [demo_card.py](../notebooks/demo_card.py).

**The rule about web interfaces.** Without paid compute units, Colab [does not allow](https://research.google.com/colaboratory/faq.html#disallowed-activities) "bypassing the notebook UI to interact primarily via a web UI" and may end such a session at any time. On all its machines it forbids "connecting to remote proxies". So the notebook is about the commands, the web apps are the optional last section, and there is no tunnel (ngrok, cloudflared): the apps are shown through Colab's own `serve_kernel_port_as_iframe`.

To try the notebook of a branch, open `https://colab.research.google.com/github/Querela/card-straightener/blob/<branch>/notebooks/colab-demo.ipynb` and enter the branch as `VERSION` in the first cell.

## Models on an NVIDIA GPU

This is for tests, and for finding out what larger models could achieve. The targets that speed is optimized for are the Python commands on an ordinary computer without such a GPU, and the installed web app on phones.

`CS_DEVICE=cuda` runs the optional models on a GPU, on Colab or on any computer with an NVIDIA GPU. The default is `cpu`. It needs `onnxruntime-gpu` **in place of** `onnxruntime`, as both install into the same folder:

```bash
uv sync --no-install-package onnxruntime
# the version of onnxruntime in uv.lock; with the libraries of CUDA 13, about 1.5 GB to download
uv pip install "onnxruntime-gpu[cuda,cudnn]==1.32.0"
# --no-sync: otherwise uv puts onnxruntime back
CS_DEVICE=cuda uv run --no-sync card-straightener models
CS_DEVICE=cuda uv run --no-sync card-straightener lineart card.png
```

The last line of `models` says where they run. Without a usable GPU there is one message, and the CPU does the work.

- **Only the models use it.** OpenCV and NumPy stay on the CPU.
- **The 8-bit models stay on the CPU** (`depth`, `click`, the picture network of `identity`; `ModelFile.cpu_only`): CUDA lacks some of their operators, so the data would go back and forth.
- **The title OCR** (`title`) has a runtime of its own and stays on the CPU.
- **The browser is not affected.** The setting belongs to the Python onnxruntime, which the browser does not have.

### What it gains

Measured on Colab with a T4 on 2027-01-01: the drawn card, all models, the median of three runs after the first one. Section 5 of the notebook ([demo_timing.py](../notebooks/demo_timing.py)) makes this table.

| Task | Device | First run | Later runs | of it models |
| --- | --- | --- | --- | --- |
| Detection | CPU | 7.7 s | 5.9 s | 1.9 s |
| Detection | T4 | 9.8 s | 5.5 s | 1.3 s |
| Line art with colours | CPU | 7.8 s | 6.6 s | 5.6 s |
| Line art with colours | T4 | 2.0 s | **1.1 s** | **0.2 s** |

- **Line art is 6× faster,** its models alone 30×. What is left is OpenCV and NumPy.
- **Detection hardly gains** (8 %), and its first run is slower. Most of it is not models, and the depth model has 8 bit and stays on the CPU.
- **The results are the same:** no difference in the corners (to 0.01 px) or in the line art.
- **Larger models** would be affordable in this setting: the models of the line art take 0.2 s in all. To be shipped they would still have to run on an ordinary CPU and on phones.

The web apps also ran in the last section of the notebook, in Colab's iframe in Firefox on Windows, with an own photo uploaded, straightened and kept in the library. On a small screen the iframe should not be higher than the window, as otherwise the notebook and the app both scroll: hence its *HEIGHT*.

## Services that were not used

As of 2027-01-01:

| Service | Reason |
| --- | --- |
| GitHub Codespaces | Left out for now: no GPU, and beyond the free monthly quota (120 compute hours, weighted by the size of the machine) it costs money. It would run the web apps with the Python backend without the rule about web interfaces. |
| Hugging Face Spaces | Creating a Docker Space needs a paid plan. The free ZeroGPU takes only Gradio apps. |
| Kaggle | Free GPU, but no documented way to show a web app, and tunnels are reported to be against its rules (from other sites; its own text was not found). |
| Lightning AI | The free plan restarts after 4 hours; how much GPU time it includes was not clear. |
| SageMaker Studio Lab | Reported to be closed to new users. |

A GPU for the models in the browser (WebGPU) is a separate question: [porting.md](porting.md#gpu-in-the-browser-webgpu).
