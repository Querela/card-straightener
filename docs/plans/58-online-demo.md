# Plan 58: Demo on Google Colab and GitHub Codespaces, optional GPU

**Status:** done on 2027-01-01, version 0.32.0, without Codespaces, on the branch `plan/58-online-demo` in the git worktree `../card-straightener-57`, begun from `main` at 5cea84d (version 0.30.0) as plan 57, and rebased onto 7743554 (version 0.31.1). The number 57 went to the [README cleanup](57-readme.md), which was merged first. Prompt: [58-prompt.md](58-prompt.md).

## Progress

- [x] 0. Worktree, plan and prompt stored
- [x] 1. GPU setting in `models.py`
- [x] 2. Notebook for Colab
- [x] 3. Codespaces (built, then left out again)
- [x] 4. WebGPU trial: the page (the measurement is part of 6)
- [x] 5. Tests and docs, version
- [x] 6. Checks by the user: Colab works, WebGPU is parked

**Resume here:** nothing open. The user merges. The branch before the rebase is `plan/57-online-demo`.

## Remark of the user during the work

CUDA is mainly for testing and for seeing what larger models could achieve. The primary targets, also for optimization, are the Python CLI on the user's computer and the PWA on mobile devices. WebGPU is interesting if it integrates seamlessly, and no loss if not.

## Outcome

- **GPU:** works as far as it can be checked without one: the real `onnxruntime-gpu` was installed in a clean clone, falls back to the CPU and says so. It must open a session to know whether CUDA starts; asking for the available providers is not enough (`card-straightener models` first said *cuda* on a computer without a GPU). Hence the tiny probe model in `models.py`.
- **Notebook:** all cells ran in a clean clone with IPython and a stand-in for `google.colab`, on the CPU, including an upload and a detection with a foreign `Host` header.
- **Browser build:** no file of it changed. `offline.json` differs only in the package, the version and the date, and Pyodide gives the same corners, line art and card info as CPython.
- **WebGPU page:** runs in headless Chromium with an emulated GPU. TEED and the card finder give the same output as WebAssembly. The drawing model has 16-bit weights and needs `shader-f16`.
- **WebGPU, measured by the user in Firefox on Windows:** parked. The drawing model failed on the GPU and Firefox gave out none until it was restarted. Then the upscaler was 4× faster, U²-Net, TEED and the card finder 1.2–1.5×, all with the right output ([results](../../lab/webgpu-eval/README.md#results)).
- **Colab with a T4, tried by the user:** works, also the web apps in the iframe. Line art 6.6 → 1.1 s, detection 5.9 → 5.5 s, with the same results ([table](../online-demo.md#what-it-gains)). The estimate beforehand (at most 4× and 1.3×) was too low for line art, as the models are a larger part of the time on Colab's processor.
- **Found on Colab:** it sets `UV_SYSTEM_PYTHON`, so `uv pip install` put onnxruntime-gpu into the system's Python. The notebook now names the environment and checks the result.
- **`run_tests.py --browser` leaves out** `e2e_pwa`, `e2e_detect` and `e2e_lineart --sections static`, as they need the built site. They have to be started by hand after a change that could reach the browser build; done for this plan, all pass.
- **The iframe** was 900 px high, more than the user's window, so the notebook and the app both scrolled. It is 600 px now and can be changed.
- **Codespaces is left out for now** (decision of the user, as it could cost something). The dev container was never tried; it is in the history of this branch (`.devcontainer/` before its removal).

## Context

People should be able to try the Python CLI and the web apps without installing anything, and we want to see whether a GPU helps and how smoothly the web apps run on such a service. It is a demo for trying things out, not a hosted service. The GitHub Pages site stays the normal way to try the apps without a backend.

### Findings (2027-01-01)

| Service | Result |
| --- | --- |
| **Colab, free** | Python 3.13 and CUDA 13 fit `onnxruntime-gpu` 1.32. The [FAQ](https://research.google.com/colaboratory/faq.html) disallows on free runtimes "bypassing the notebook UI to interact primarily via a web UI" (may be ended without warning), and on all runtimes "connecting to remote proxies". So: notebook first, no ngrok or cloudflared. |
| **Colab iframe** | `output.serve_kernel_port_as_iframe` needs no tunnel. The variant with a new window is marked as broken by browser changes. Firefox, large uploads and the `Host` header through Colab's proxy are not documented: to be tried. |
| **GitHub Codespaces** | Free monthly quota per user (120 compute hours, weighted by machine size), forwards ports. No GPU offer found. |
| **Hugging Face Spaces** | Docker Spaces need a paid plan. ZeroGPU is free but only takes Gradio apps. Not used. |
| **Kaggle** | Free GPU, but no documented way to show a web app; tunnels are reportedly forbidden (only secondary sources found). Not used. |
| **Lightning AI, SageMaker Studio Lab** | Limits unclear (Lightning), reportedly closed to new users (Studio Lab). Not used. |

The three examples: the Stable Diffusion wiki warns that Colab restricts such web UIs, the small-text notebook expects an Argilla server that runs elsewhere, and no demo notebook was found in the mona-pipe README or the part of its file list that was read.

Where the time goes, one picture each, warm, limited to 2 cores on the development computer:

| Task | Total | Models | Best case with a GPU |
| --- | --- | --- | --- |
| Detection, default | 5.1 s | 0.13 s | almost none |
| Detection, all models | 6.2 s | 1.6 s, half of it the 8-bit depth model | about 1.3× |
| Line art with colours | 4.3 s | 3.3 s | about 4× |

These are upper limits, not GPU measurements. OpenCV and NumPy stay on the CPU.

### WebGPU in the browser

Possible for the models, not worthwhile for NumPy and OpenCV. It is the more promising GPU route for us: in the browser the models run on one CPU thread and take longest (older measurements in Node: ISNet 19 s, the drawing model 4.5–19 s, SlimSAM 9 s, the upscaler 4 s for 4 tiles), and every visitor uses their own GPU, without an account.

| Part | State | For us |
| --- | --- | --- |
| **onnxruntime-web** | Has a WebGPU backend, usable in a worker, as ours is. | Feasible. Candidates: drawing, upscaler, U²-Net, TEED, and ISNet with other weights. |
| **Download** | The WebGPU build needs a WebAssembly file of 28.8 MB instead of 14.9 MB. | Only as an extra download when the user switches it on. |
| **8-bit models** (depth, SlimSAM, the browser's ISNet) | Several projects report them slower than on the CPU, some with wrong results. One such bug is closed since October 2026; whether 1.31.1 has the fix is not checked. | Stay on WebAssembly, or need a 16-bit copy (ISNet about 88 instead of 44 MB, over the limit of about 50 MB per model). |
| **Browsers** | Workers: Chrome and Edge 113+, Firefox 141+ on Windows. Firefox on Linux and Android not by default. Safari 26+ has it, but is optional and not a focus. | Firefox on Windows and Chrome count. Always needs the way without it. |
| **NumPy** | No WebGPU in NumPy or Pyodide. WgPy, a similar library, has had no commit since March 2025. | No. Our time goes into tens of thousands of calls on tiny arrays, which a GPU makes slower. |
| **OpenCV** | No WebGPU backend found; the pull request for its network part was closed without a merge in November 2026. | No. Own shaders for `remap` or filters would be a second code base with other rounding. |

## Fixed requirement: the browser build

The build with Pyodide must never be affected, and must always run by default without a GPU, a server or a new download:
- Nothing under `src/web/`, `browser.py`, `scripts/build_offline.py` or `scripts/pyodide/` changes in this plan.
- `models.py` is also in the browser's package. There, `set_runner` comes first, and the device code is only reached in the branch for the Python onnxruntime: no new import at the top, `CS_DEVICE` is not read on import, and a bad value cannot stop the browser.
- `cpu_only` is not written to `offline.json`.
- This goes into `docs/porting.md` as a rule, and applies to a later WebGPU option too: off by default, WebAssembly as fallback.

## Approach

Git worktree `../card-straightener-57`, branch `plan/58-online-demo` from `main`, one commit per phase with the tests green. Pushing only when the user says so; the user merges.

The main working directory is in use by another session (`plan/56-app-details`, so this began as plan 57). It is only read from: no checkout, commit, `uv sync` or test run there, and its untracked files stay as they are.

**0. Worktree and plan**
- `git worktree add ../card-straightener-57 -b plan/58-online-demo main`, then `uv sync` and `npm ci` there.
- Copy `.models/` (without the trial models of the line art that `models.py` does not list) and the example photos from the main directory. Copies, not symlinks: with linked photos the picker's backend resolves the paths into the main directory and `e2e_picker.py` fails.
- Store the plan as `docs/plans/58-online-demo.md` with *Progress* and *Resume here*, `58-prompt.md`, and a row in `docs/plans/README.md`.

**1. GPU setting in `src/card_straightener/models.py`**
- `CS_DEVICE=cpu|cuda`, default `cpu`, so nothing changes without it. An unknown value is an error that names the allowed ones.
- Move the session creation out of `_answer` into a small function that chooses the providers. With `cuda`: call `onnxruntime.preload_dlls()` once, then `["CUDAExecutionProvider", "CPUExecutionProvider"]`.
- onnxruntime falls back to the CPU silently, so check `session.get_providers()` and print one message to stderr if CUDA is not in use. stdout stays clean for `--json`.
- New field `ModelFile.cpu_only` for the 8-bit files: `depth`, both files of `click`, `art-8bit.onnx`. ONNX Runtime lists no CUDA version of `DynamicQuantizeLinear` and `ConvInteger`, so these would copy data back and forth.
- `card-straightener models` also shows the device in use. The title OCR has its own runtime (RapidOCR) and stays on the CPU; the docs say so.
- No extra in `pyproject.toml`: `onnxruntime` and `onnxruntime-gpu` install into the same folder and must not be installed together.

**2. Notebook `notebooks/colab-demo.ipynb`**, in this order:
1. What it is, the Colab rule in plain words, and the link to the GitHub Pages site. Pictures are processed on the user's Colab machine.
2. Setup: clone (branch or tag as a form field), `uv sync --locked` into its own `.venv`, as Colab has OpenCV 4.14 and we need 5.1. With a GPU: `uv sync --locked --no-install-package onnxruntime`, then `uv pip install "onnxruntime-gpu[cuda,cudnn]==<version in uv.lock>"`. Everything after that runs with `uv run --no-sync`.
3. Models: download from their pinned addresses; `figure` (176 MB) is a checkbox.
4. Picture: upload one, or use a drawn card in a scene from `synth.make_scene`. No card scans go into git.
5. `extract --debug`, `info` and `lineart`, each with its result shown inline.
6. Timing: the same line art and detection with `cpu` and `cuda`, in separate processes, first and later runs apart, as a small table.
7. Optional, last: start `webapp --host 0.0.0.0` in the background with its log in a file, wait for `/api/ping`, show it with `serve_kernel_port_as_iframe`, and a cell that stops it. `0.0.0.0` is needed because the backend otherwise refuses other host names. The rule is repeated here.

The notebook is stored without outputs. The drawn card comes from a small helper beside it (`notebooks/demo_card.py`), modelled on `fake_card` in `tests/python/test_card_straightener.py`.

**3. Codespaces: `.devcontainer/devcontainer.json`**
- Python 3.13 image, uv in a fixed version, `uv sync --locked`, the small models without `figure`.
- Forward port 8765 (private, the default) with a label. The README gives the start command, with `--host 0.0.0.0`.

**4. WebGPU trial in `lab/webgpu-eval/`** (measuring only, nothing in `src/` or the build)
- A page with a worker that runs each model with WebAssembly (one thread, as in our apps) and with WebGPU, on the same input made from the drawn card. It uses onnxruntime-web from `node_modules` and the files in `.models/`, and a small local server.
- Models: drawing, upscaler, U²-Net, TEED, card finder, ISNet with its original weights, and the 8-bit ISNet and depth models to check the reports about them.
- Per model: loading, first run (the GPU compiles its programs then), median of 5 later runs including the transfer of the data, and the largest and mean difference of the output. A button copies the table as Markdown. A model that fails gets a line with the error, and the rest goes on.
- **Worth a plan of its own if**, in Firefox on Windows, the drawing model and the upscaler are at least 3× faster after the first run, and the line art made from both outputs looks the same. Otherwise the numbers are kept and the idea is parked.
- A 16-bit ISNet is only made if its original weights pass that rule.

**5. Tests and docs**
- `tests/python/test_models_device.py` with a fake onnxruntime module: default is CPU, `cuda` chooses both providers, `cpu_only` stays on the CPU, a silent fallback gives one message, a bad value is an error. And for the browser: with a runner set, `CS_DEVICE=cuda` or a bad value changes nothing and onnxruntime is never imported.
- `tests/python/test_demo.py`: the notebook is valid JSON without outputs, its code cells parse, every CLI option it uses exists, its onnxruntime version is the one in `uv.lock`, and `devcontainer.json` uses the web app's default port.
- New `docs/online-demo.md` with the findings, limits and measured times. README: *Try it online* with both badges, and `CS_DEVICE`. (After the README cleanup: a line in *Quick start* and in the table of pages; `CS_DEVICE` is in `docs/cli.md`.) The WebGPU findings go into `docs/porting.md`. Leftovers in `docs/plans/todo.md`, with *WebGPU for the models in the browser* as `big` or parked, depending on the trial.
- Version: the next minor one in `pyproject.toml`, `__init__.py` and `uv.lock`. 0.31.0 if it is still free; plan 56 may take it first, so look at `main` and its branch at the end. Small conflicts with plan 56 are likely there and in the two plan lists (`README.md`, `todo.md`); I will name them in the handover.

## Verification

Here, without a GPU:
- `uv run scripts/run_tests.py --since HEAD` while working, then the complete run. It runs its parts side by side as memory allows, and the other session shares the same 6 GB, so no other heavy job runs beside it.
- `uv run scripts/regression.py check` (about 2 min), since `models.py` is part of the pipeline.
- The commands of the notebook in a clean clone of the branch in the scratchpad, on the CPU and on a port other than 8765, including start, `/api/ping`, an upload and stop of the web app.
- The browser build: build the offline bundle before and after and compare `offline.json` (only the package's entry and the version may differ), then the Pyodide checks that `pages.yml` runs: `scripts/pyodide/` smoke tests, `e2e_pwa.py`, `e2e_detect.py`, and `e2e_lineart.py --sections static`. The OpenCV wheel for Pyodide is copied from the main directory (building it takes about 15 min).
- `CS_DEVICE=cuda` on this computer: one message, same result as on the CPU.

By the user, as it needs a Google and a GitHub account, after the branch is pushed:
- **Colab with a T4:** run all cells, note the timing table, and compare the card corners and the line art of both devices.
- **Web app in the iframe, in Firefox on Windows:** does it load, upload a photo of 5–10 MB, detect, show layers and draw line art; how long is the wait.
- **Codespaces:** the web app opens from the forwarded port.

Also by the user, without an account or a push: open the WebGPU page in Firefox on Windows (and Chrome, if at hand) and send the table. Here I can only check in headless Chromium that the page runs; its times say nothing about a real GPU.

The results go into `docs/online-demo.md`. If the GPU gains little in practice, the docs say so and the notebook suggests a CPU runtime. If the iframe fails in Firefox, the section says which browser works, or is removed.

## Not included

A permanently hosted backend, tunnels, a Gradio version, GPU versions of the 8-bit models, and OpenCV on the GPU. Building WebGPU into the apps: it changes the browser code, which this plan keeps untouched, so it gets its own plan if the trial passes. Testing in Safari.
