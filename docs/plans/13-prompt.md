# Prompt 13: card detection in the browser: Pyodide vs. JS port vs. WebAssembly

> translating the python card extraction logic to JavaScript, so it can also offline auto-detect in the browser.
>
> Here, I would like some research and comparison what really works best. My main priorities are:
> - if Python translated to JavaScript, how to keep both sides synchronous for future updates
> - if JavaScript, can we also convert the models so they can also be used
> - if Python via Pyodide: can we prepare and bundle everything, so we can offer everything (even as multpile files) from our static host (e.g., Github Pages), and how to optimize performance (opencv, etc.)
> - If JavaScript, is WebAssembly also a good target for performance optimization
> - If we translate it, in the future, a Java port would also be nice, not sure if we can somehow reuse stuff (preferably Python directly) but then performance is the goal.
>
> I think some testing to compare the various approaches would be good: Pyodide, WebAssembly, JavaScript translation.
>
> The end goal would be the integration into the picker web app but for the evaluation and research, the translation should be look at in isolation. Especially if we want to maybe also provide this as a software library without the picker web UI, i.e., for integration in other stuff.
>
> I guess the Pyodide todo text got lost somewhere in earlier changes but it was not that much.
>
> Note, if you spin up subagents, maybe also look at the memories in `~/privat/claude-stuff/insights/` for guard rails.

Answers to the planning questions:
- Scope of the JS/WASM prototypes: a vertical slice (signals + candidates); Pyodide runs the whole pipeline.
- Java: desk research plus a small, time-boxed spike.
- `file://`: in-browser detection only when the page is served (GitHub Pages, static server), offline after a first visit.
- Research: 3 Sonnet agents, staggered, resumable.
- Comment on the plan: "I think for this research, we can also assume that it get's so complex that we might want to use a build system like `vite`. Then ES modules are also a valid target, especially if it runs faster. That serving via `file://` won't work anymore might be a non-issue if we want to run the offline pipeline, so IIFE should not be a show-stopper and a hard-restriction."

Added during the work (after phase 3):

> Look also into updatint our Python dependencies if they are a performance factor. Should have been at latest anyway but we probably need to verify our extraction doesn't suffer, and if it does, why and how to fix it.

And: "I have started docker if it's needed for some experiments." (Not needed: emsdk was installed locally.)

Added after the draft of `docs/porting.md` (2026-12-22), on the question whether Pyodide could use opencv.js like onnxruntime-web:

> Add it to the plan and start it next.
>
> Also: is the mix possible but just using OpenCV.js 5.1 and we port a few selected (hopefully less complicated) function to JS that are called often?
> And: is it maybe possible to use shared memory and work on it in WASM/Pyodide? Something, I think, the new vite v8 rust rewrite does. But might also need lots more refactoring.

> If building our own OpenCV.js 5.1 works out: Can you maybe look into a SIMD/BLAS numpy variant? Stripped? Whatever works and is usable and also works for future changes. So some performance tuning.
