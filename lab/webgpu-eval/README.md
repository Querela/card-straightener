# WebGPU for the models in the browser

Trial of [plan 58](../../docs/plans/58-online-demo.md): how much faster are our models with WebGPU than with WebAssembly, and do they give the same result? Background: [docs/porting.md](../../docs/porting.md#gpu-in-the-browser-webgpu). Nothing here is part of the apps.

```bash
# onnxruntime-web, once
npm ci
# the models, once (figure: 176 MB); the 8-bit copy of figure is made by scripts/build_offline.py
uv run card-straightener models drawing upscale subject edges finder figure depth
uv run lab/webgpu-eval/serve.py
```

Open http://localhost:8780/ (also from Windows when it runs in WSL), press *Start*, leave the tab in front, and copy the results at the end. `?only=anime,teed` runs a part of the models (parts of the file names), `?runs=1` is a quick check.

- Every model runs in a worker of its own, first with WebAssembly as in the apps (plain build, one thread), then with WebGPU.
- *First run* with WebGPU includes compiling the GPU programs. *Later runs* is the median of up to 5, and includes sending the input and reading the output. A slow model gets fewer runs (20 s in all, at least one).
- *Difference* is relative to the range of the CPU's output.
- The inputs are the real ones of the pipeline, made from a drawn card.

**Worth a plan of its own if**, in Firefox on Windows, the drawing model and the upscaler are at least 3× faster after the first run and their pictures look the same.

## Results

Firefox 162 on Windows, 2027-01-01, a GPU with 16-bit numbers (the browser does not tell which). The drawing model, then the first in the list, failed while its output was read (`MapAsync`), probably because the GPU ran out of memory or time and was reset. After that Firefox gave out no GPU, so the other models were not tried at all. The page now runs the drawing model last and says when the GPU is gone.

The small models, after Firefox was closed completely and started again:

| Model | First run, CPU / GPU | Later runs, CPU / GPU | Faster | Largest difference |
| --- | --- | --- | --- | --- |
| Upscaler, one tile | 6.5 s / 1.4 s | 4.0 s / 1.0 s | 4.0× | 0.00 % |
| U²-Net small | 2.0 s / 2.8 s | 1.9 s / 1.5 s | 1.2× | 0.01 % |
| TEED | 1.3 s / 2.6 s | 1.1 s / 0.9 s | 1.2× | 0.00 % |
| Card finder | 0.5 s / 1.0 s | 0.5 s / 0.3 s | 1.5× | 0.03 % |

The outputs are right. Only the upscaler gains clearly. The others run only once or a few times per picture, and their first run is slower on the GPU. ISNet and depth were not tried on the GPU.

Before that restart, a second run got no GPU from the start. That is not because of `http://localhost`, which counts as secure; the first run had found the GPU there. The CPU times were the same within 10 %, but for the drawing model (34.6 instead of 17.8 s, a single run each).

WebAssembly on the same computer, later runs of the first time:

| Model | Time |
| --- | --- |
| Drawing | 17.8 s |
| Upscaler, one tile | 3.1 s |
| U²-Net small | 1.6 s |
| TEED | 1.0 s |
| Card finder | 0.5 s |
| ISNet, original (176 MB) | 12.9 s |
| ISNet, 8 bit as in the apps (44 MB) | 20.7 s |
| Depth, 8 bit | 2.5 s |

The 8-bit ISNet saves download, not time: it is 1.6× slower than the original.

**Verdict:** parked. The rule asked for the drawing model and the upscaler to be at least 3× faster: the upscaler is, the drawing model does not run. A model that can take the GPU away from the browser until it is restarted does not fit in seamlessly, and the upscaler alone, used only for small scans, is not worth a further download of 29 MB.

In headless Chromium with a GPU emulated in software, which says nothing about speed, but shows what runs (input of 64 × 64 px):

| Model | Result |
| --- | --- |
| TEED, card finder | run, with the same output as WebAssembly |
| Drawing | does not start without 16-bit numbers on the GPU (`shader-f16`), as its weights have 16 bit. The page shows whether the browser has them. |
| Others | not finished in a minute |
