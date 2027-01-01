# Prompt of plan 58

> let's research how we can use google colab (or other free GPU/notebook services) to run demo deployments of our python CLI with webapp for testing. In particular, the backend could run on colab with GPU support (if we find a way to use GPUs) but we also could start the webui and try it out to see how smoothly it runs.
>
> It is strictly intended as demo.
>
> I found other projects that already did this:
> - https://github.com/AUTOMATIC1111/stable-diffusion-webui/wiki/Online-Services (only intended as demo, to try out GPU features)
> - https://gitlab.gwdg.de/textplus/collections/mona-pipe
> - https://colab.research.google.com/github/webis-de/small-text/blob/dev/examples/notebooks/05-active-learning-with-argilla-interface.ipynb (from https://github.com/webis-de/small-text#quick-start)

Answers to questions: on Colab the notebook comes first and the web app is optional; GitHub Codespaces as a second way; GPU support as an opt-in setting in the package.

Comments on the plan:

> Note, start from `main` in a separate `git worktree`. The main working directory is used otherwise and should not be disturbed.

> The browser build must never be affected and it should always be possible to run it by default via Pyodide.

> Can you also research if there is a way to use WebGPU with onnx/numpy/opencv?

> Safari is not a dealbreaker, more or less optional and not a focus.

> Is WebGPU worth its own phase?
