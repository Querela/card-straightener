# Prompt 15: one `src/` and one `tests/`

> I would like to reorganize the files:
> - the python stuff lives in `src/card_straightener/` with tests in `tests/`
> - the web apps in `web/` with their tests in `web/tests/`
>
> I would like to merge them together, so
> - `src/` for both python and javascript with
>   - `src/card_straightener/` remaining for the Python stuff
>   - `src/web/` for the web stuff
> - `tests/` should contain both the Python and JS tests, since they are quite connected, maybe they can be shoved together but maybe putting them into subfolder also makes sense. Fixture data could live in a `tests/fixtures/` folder or such.
> - `scripts/` should llikely remain as is for now, might be a bit deprecated going forward but could be useful for agents? (If not, maybe we can also drop it. I do not quite see the benefit now.)
>
> I'm not sure if we need or want to folder split the JS/CSS/SVG/HTML stuff, and if so, how.
> Consider that we will likely soon add a build system to the web apps and might then also use ES modules. Not sure which build system, `vite`?
> I'm however not quite sure where the resulting `package.json` will live. (We likely want to support multiple build outputs, maybe?)

Answers to the planning questions (each the recommended option):
- Tests layout: split by kind, `tests/python/`, `tests/web/`, `tests/e2e/`, `tests/fixtures/`.
- `scripts/`: drop the 8 old-path CLI wrappers, keep the dev tools (`ablation`, `benchmark`, `doc_figures`, `regression`, `run_tests`).
- Web folders: move flat now, split into `lib/`, `picker/`, `bleed/`, `public/` together with the ES module / Vite step.
- `package.json`: at the root, minimal now (only `npm test`); Vite joins it later with `root: 'src/web'`.
