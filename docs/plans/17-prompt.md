# Prompt 17: detection in the browser (Pyodide), optional models, footer

> I want to start with the pyodide integration. See the TODO notes for details.
>
> In PWA mode (no python bridge):
> - the build step (e.g., Github action) should prepare everything, like model downloads, creating and compiling all files for a static deployment
> - when installing the webapp as a PWA, it should at first only install the minimal set and not directly include all the ONNX models
> - the user should be asked if he wants to also use the ONNX models, what they do and why they might improve results, and if they wants to download them. If downloaded, they should also be cached.
>
> In python bridge mode:
> - by default, the Pyodide stuff should not directly be loaded; it should only load this when the user requests it, e.g., the python bridge fails to connect and they still wants to run the extraction, a prompt should explain what happens and what their options are
> - it should probably be possible to switch between Pyodide and python bridge mode for card extraction if both are available
>
> If we include foreign models, we likely should also clarify what is being used and from where it comes. Preferably with links to the model / library pages and with information about the licenses.
>
> This might also be a good point where we add a github icon in the footer/statusbar (right aligned?) with a link to the repo `https://github.com/Querela/card-straightener` . It should likely be configurable, so if not set, it doesn't show anything.
> For tracing and information, it would be good to include the current version number and maybe git hash (in Github action output) and show them, too.

Answers to the planning questions:

- Static/PWA mode: Pyodide is downloaded on first use, after a prompt.
- Models offered in the browser: depth, text detection, TEED (all three).
- The OpenCV wheel for Pyodide is built in CI and cached.
- Work in the main working directory.

Review comment on the plan: "The pipeline should always be able to run if the models or single models are not available. Then the specific layer is not available (e.g. depth or OCR). The download the user is prompted for should allow for selecting what is to be downloaded, and later (re-)downloads of missing models."
