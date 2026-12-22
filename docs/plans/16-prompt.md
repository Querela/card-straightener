# Prompt 16: a build system for the web apps

> Following up on plan 15 and earlier plans. I think it would be good to add a build system.
>
> Related:
> - Type checking for the web code: the files are // @ts-check with JSDoc, but nothing runs a checker yet. If the JS pipeline port brings a build step, add tsc --checkJs --noEmit to it. Since 15 its place is a check script in the root package.json (see 15).
>
> The offline auto-detect via Pyodide will a future plan/target but should be considered when planning this work.
> - In-browser detection in the picker via Pyodide with our OpenCV 5.1 build.
> A offline PWA is an end goal when we have Pyodide integrated.

Answers to the planning questions:
- file://: drop it, and add a static mode (no backend) in its place; the pages always run over http(s) (recommended option).
- What the Python bridge serves: `src/web/` as it is, native ES modules without a build (recommended option).
- Scope: the full step (type check, ES modules, folder split, Vite build) plus a PWA shell (manifest, service worker, offline) now.
- Workspace: the main working directory.

Comment on the plan: `bleed/bleed-app.js` becomes `bleed/app.js`, since the folder scopes it.

Asked during phase 3: name the imports (`import { pathLength } from './geometry.js'` and `pathLength(…)` instead of `import * as G` and `G.pathLength(…)`), as another phase before finishing.
