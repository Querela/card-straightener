# Code style guide

> **Defaults, not limits.** This guide describes the project as of 2026-12-29 (version 0.20.0). A feature may deviate if there is a reason; then update the guide in the same change. New feedback from the user takes precedence, and where guide and code disagree, check which one is outdated. Many general rules come from a single remark, so read the reason before applying one.
>
> The exception are the [agreed rules](#agreed-rules): follow them unless the user says otherwise.

How the code of this project is written, which feedback shaped that, and what to reuse in other web apps. The focus is on the web side ([src/web/](../src/web/)) and its Python backend; how the detection works is in [approach.md](approach.md). The interface has [its own guide](ui-style-guide.md).

## Agreed rules

Long or complicated functions stay in one piece when their steps belong together, but say what the steps are. This applies from about 50 lines, and to shorter functions with several stages or non-obvious maths:

- The docstring lists the steps under `Flow:` (numbered, one line each), unless the module docstring already does; then it refers to that list.
- In the body, a `# N. ...` comment with the same number starts each step. If the code runs in another order than the list, the docstring says why.
- Flat code without a real sequence (option parsing, request handlers, a series of panels) gets section comments without numbers.
- An empty line goes above step, section and block comments, except directly after a docstring or the line that opens a block. A short remark on the next line needs none.
- Comments give the reason or the meaning of a step, not a repetition of the code.

Unused code does not stay without a reason. `uv run scripts/unused.py` lists it (also at the end of `scripts/run_tests.py`, and as warnings in CI); this is a recommendation and never fails. Remove a finding, or keep it with a comment on its line or directly above it that says why, with the date and the context (plan, issue, experiment); it is then no longer listed (`--all` shows it):

```python
# unused (2026-12-25, plan 27): the limit is recorded for a debug image that is not drawn yet
```

Examples of documented steps: `snap_to_border` in `pipeline.py`, `edge_chains` in `occlusion.py`.

## Principles

1. **Few tools, and only when needed.** Plain JavaScript and CSS, no framework, no runtime dependencies in the page code. The build came when there was a reason for it (modules, offline app).
2. **Logic is separate from the browser.** Everything that can be a pure function is one, and is tested without a DOM.
3. **State lives in one place** and changes in one way.
4. **Comments say why**: the reason, the unit, the case that broke before. How to document the steps of a long function: see the [agreed rules](#agreed-rules).
5. **Readable before fast.** Performance work needs a measurement and must be worth the more complicated code.
6. **Every behaviour the user confirmed is protected by a test.**

## Structure

```
src/web/
  picker.html, …           static markup of each page; index.html is the home screen
  ui/                      the look and the controls of all apps: base.css (tokens, reset, app shell),
                           components.css and components.js (one section per component), icons.js, handover.js,
                           stage.js (movable picture), measure.js (measuring on it)
  lib/                     shared code, knows no page
  picker/, bleed/, info/ … one app each: <app>.css, app.js (composition), icons.js, its model and view
  library/                 the library page: keeps pictures and what was made from them (storage: lib/library.js, backup: lib/backup.js)
  gallery/                 components.html, for developers: the shared components to try out and copy from;
                           layout.html, the template of a new app
  detect/                  heavy work in a worker: client, worker, engine, cache
  public/                  copied unchanged
src/card_straightener/     Python library; cli/ has one module per subcommand
tests/                     python/, web/, e2e/, and fixtures/ shared by both languages
```

Dependencies point one way: `lib` ← `ui` ← `detect` ← app, and in an app: model ← view ← `app.js`. An app never imports from another app, and shared code never from an app ([structure.test.js](../tests/web/structure.test.js) checks both). Folders give the context, so it is `bleed/app.js`, not `bleed/bleed-app.js`.

**Few files, not one per component.** The shared components are one script and one stylesheet with a section for each, so a page links exactly three stylesheets (`ui/base.css`, `ui/components.css`, its own) and one script. Split them only if the apps grow much more.

**A new component** starts in the app that needs it. When a second app needs it, move it to `ui/components.js` and `ui/components.css` (section of the same name) and add a section to [gallery/sections.js](../src/web/gallery/sections.js); a test fails if it is missing there. It gets what is special about an app through its options.

**A new app** is a page with the three stylesheets, a folder with `app.js`, `<app>.css` and `icons.js`, and entries in `vite.config.mjs` (input, shortcut). For its presets it needs its id in `APPS` (`lib/presets.js`) and its name in `NAMES` (`ui/presets.js`), and says in its own `presets.js` what its settings are. What every app has is listed in the [UI guide](ui-style-guide.md#layout).

## JavaScript

- **Modules:** ES modules with named imports and relative paths. The source also runs unbuilt, so page code has no bare npm imports, no `import.meta.env` and no CSS imports.
- **Types:** JSDoc with `// @ts-check`, checked by `tsc` in strict mode (`npm run check`). Give each declaration its own type comment, because editors may apply a shared one only to the first name.
- **Names:** `camelCase` for functions and variables, `UPPER_SNAKE` for constants, `createX` for components. Units go into the name or the comment (`NUDGE_GROUP_MS`).
- **Files** start with a comment on what they do and which constraints apply. Longer ones are divided by banner comments (`// Section: toast — short messages`).
- **Components** are functions, `createThing(root, store, callbacks)`, that return a small object, usually with `update(state)`. They do not call each other; `app.js` connects them.
- **DOM hooks** are `data-action`, `data-role` and similar attributes, with one delegated listener per area. Classes are for styling, so a style can be renamed without breaking behaviour.
- **HTML from strings:** every inserted value goes through `esc()`; plain messages use `textContent`.
- **Rebuilding HTML that holds controls:** a click needs the same element at press and release, so replace nothing while the HTML is unchanged or a pointer is down, and keep the focus and open `<details>`. `htmlUpdater` in [picker/ui.js](../src/web/picker/ui.js) does this. The info panel used to lose clicks whenever the backend was pinged at the wrong moment.

The picker's store, in short:

```js
// a new state object for every change; the same object means "nothing changed"
store.dispatch({ type: 'setActiveEdge', edge: 'left' });

// subscribers compare old and new, and redraw once per animation frame
store.subscribe((s, prev) => { if (s.points !== prev.points) scheduleUI(); });
```

- Derived values (lines, corners) are computed from the state and never stored in it.
- A gesture sends one `checkpoint` before it starts, so it is one undo step.
- The pan and zoom position is not in the store, because it changes with every frame.
- A small page does without a store: the bleed page reads its settings from the form.

## Asynchronous work

- **Outdated results:** each load gets a token, and results of an older one are ignored. Results carry the key of their input, so a result never shows up on another image.
- **Pending work:** a delayed autosave is written before the page switches to another image.
- **Repeated clicks:** a running request is shared, not started again.
- **Heavy work** runs in a worker behind a promise API.
- **Backend:** optional. The page checks for it, retries with growing delays, pauses while the tab is hidden, and works without it.
- **IndexedDB** (the library): a change reads and then writes, so changes run one after the other, and everything that belongs together is one transaction. Large pictures are read one after the other, never all at once.
- **Files from outside** (JSON, a backup, shared files): every field is checked before it is stored or shown, and a picture against its hash. What a file is follows from its name and content, not from the type that it claims.
- **Storage** may be missing or full, so every access to `localStorage` is in a `try` with a default. Autosave is best effort.
- **Errors** reach the user as a sentence with the cause. An empty `catch` needs a comment saying why that is fine.

## CSS

- **BEM** with one block per component: `.combo-button`, `.combo-button__menu`, `.combo-button--open`. States are modifiers. Selectors stay flat, except where a block's state changes its elements.
- **Tokens** in `:root` ([ui/base.css](../src/web/ui/base.css)) for colours, font sizes, spacing, radius and stacking order. The canvas reads its colours from there too.
- **Tints** use `color-mix()` on a token instead of a new colour.
- **A comment** explains each value that looks odd, for example the fixed height of the status bar.

## Python

- `from __future__ import annotations`, type hints, `pathlib`, dataclasses for options and results, constants with units.
- Docstrings say what goes in and out, in which coordinates or units, and why. For long functions the [agreed rules](#agreed-rules) apply.
- The library does the work, and a CLI module only parses arguments and calls it. The backend uses the standard library's HTTP server and the same functions.
- The backend checks the shape, size and type of each request and answers a bad one with a 4xx status and a sentence, not with a crash.
- Files that hold the user's data are changed under a lock and replaced in one step (temporary file, then rename), so parallel requests or an interruption cannot damage them.
- `uv` with a lock file. `ruff` looks for mistakes, not for style (`E4 E7 E9 F B` in [pyproject.toml](../pyproject.toml)).
- Optional parts (models, OCR) are missing by default: the code checks for them and continues with a note.
- `scripts/unused.py` lists unused code in both languages as a recommendation; it never fails.

## Tests

| Kind | Where | Covers |
| --- | --- | --- |
| Unit | `tests/web/`, `tests/python/` | Pure logic, the model, the backend's API, on synthetic data |
| Parity | `tests/fixtures/` | Python writes the expected values and the JavaScript port must match them |
| End to end | `tests/e2e/` | The real pages in Chromium: clicks, touch, phone layout, offline. In CI with synthetic photos, since the real ones are not in git |
| Regression | `scripts/regression.py` | Results that the user confirmed must not get worse |

- A reported bug gets a check that would have found it.
- End-to-end checks wait for a condition and never read right after an action, since the page redraws on the next frame. [page_clock.py](../tests/e2e/page_clock.py) makes actions wait for the drawing (call `follow_page` for every new page); requests, workers and images still need their own wait. [slow_frames.py](../tests/e2e/slow_frames.py) runs a check with late frames: what reads too early then fails every time, not only now and then in CI. Run a new or changed check with it once.
- **The output of an app has a number**, `OUTPUT` in [lib/maker.js](../src/web/lib/maker.js). It is saved with every result and its settings, so that the pages can say when the same settings would give another picture. Reference pictures guard it ([maker.test.js](../tests/web/maker.test.js) for straightening and print bleed, `test_the_same_settings_still_give_the_same_drawing` for line art). If one fails and the change is wanted, raise the number of that app and renew the pictures with `RENEW_OUTPUT=1`; if not, it is a bug. Another default needs no new number, since settings are saved with all values.
- A check that fails only sometimes is not automatically a test problem. Find the cause before adding a wait: one such failure was the lost click above, which users could hit too. Run a new check alone and in full, as CI does, since parallel runs can hide timing problems.
- What each part needs is in [tests/resources.json](../tests/resources.json) (`uv run scripts/measure_tests.py show --by memory_mb`). `scripts/run_tests.py` uses it to run parts side by side: it starts a part only if its memory is free, and never two large ones at once (over 1.2 GB, as line art in the browser), also not from two worktrees. It says when a part is missing in the table or has grown; then run `measure <name>`.
- `--changed` and `--since REF` choose the parts by the imports of the Python modules and by `RULES` in [test_parts.py](../scripts/test_parts.py). A test that reads a file of the project without importing it needs a rule there. They are for working; before a change is finished, everything runs.
- The tests run locally with few threads inside OpenBLAS and OpenCV (`THREADS` in test_parts.py), which saves processor time. CI sets no limit, and [test_threads.py](../tests/python/test_threads.py) checks that the results are the same. After a change of the OpenCV or NumPy version, or of code that uses threads, also run `--threads default`.
- They run on a free port with a copy of the data, so they never change real files, and any error in the browser's console fails the run.

```bash
# lint, Python tests, web tests, types, list of unused code
uv run scripts/run_tests.py
# only what the changes since main can affect, with the browser checks
uv run --group e2e scripts/run_tests.py --changed --browser
# one browser check with the example photos
uv run --group e2e tests/e2e/e2e_picker.py --skip-reconnect
```

## Working method

- **Plans** are stored in [docs/plans/](plans/README.md) with their prompt before the work starts, and get an outcome section on what turned out differently. Later items go to [todo.md](plans/todo.md), under their topic, as one short line with keywords and the number of the plan, the rest in a `<details>` block; finished ones are deleted there.
- **Branches:** plan work happens on its own branch in small steps with passing tests. The user decides how it is merged.
- **Docs change with the code:** they belong to the same change. New options go to `--help` and [cli.md](cli.md), behaviour of an app to its help, and only what the help does not say to [webapp.md](webapp.md). The README stays an overview. README and reference docs do not mention which plan brought something; link a plan only for reasons or measurements that are nowhere else.
- **Versions:** a fix raises the patch number, a feature the minor number; documentation and refactoring raise nothing. A test checks that the number is the same everywhere.
- **New processing steps** should be visible, as a debug image and as a layer in the picker, where that is practical.
- **Third-party parts** are listed with source and license in the *About* dialog, and a test keeps the model list complete.
- **Prose** in Markdown is not hard-wrapped. In shell examples, a comment goes on the line above the command.

## Feedback and what it changed

| Feedback | Decision | General rule |
| --- | --- | --- |
| Larger code blocks "are not always clear what they do" | A pass over the code for comments per step; it also found seven possible mistakes, which were then fixed | Writing the comment is a review of the code. |
| Long functions "seem to be long due to necessity", but their steps were not documented consistently | They stay whole; numbered steps became a convention | Length alone is no reason to split. Undocumented steps are a problem. |
| Unused code: keep it if it can be detected easily | A script lists it, and a dated note explains what stays | Keeping something needs a reason that others can read. |
| Tests and code of both languages lay in separate trees | One `src/` and one `tests/` with shared fixtures | Things that change together live together. |
| Type comments existed, but nothing checked them | `tsc` as a script and in CI, later in strict mode | A convention without a check decays. |
| Asked for `pathLength(…)` with named imports instead of `G.pathLength(…)` | All modules converted, as a step of its own | Import names, not namespaces. Do such conversions separately from other changes. |
| `lib/warp.js` imported the picker's model | The two functions moved to the picker, and the bleed page no longer loads it | Shared code does not know who uses it. |
| The page had to open by double-click, which rules out ES modules | Classic scripts at first; that requirement was dropped later in favour of a static mode and a build | Look again at old constraints before working around them. |
| A faster, vectorised version was offered | Measured (6–7×) and not used: the loop is "a bit easier to understand" | Clear code wins unless the speed is needed. |
| "Changes in the pipeline mustn't make them worse" | Confirmed results are recorded and compared | Turn approval into a test. |
| Outlined text left ghost letters, twice | One helper, `debug.put_text`, for all such text | Fix the second occurrence in a shared place. |
| Lab tests broke CI after a version bump | They run only on request | CI tests what is shipped. |
| `setup-uv@v10` did not exist | Pinned to a commit | Check that a referenced version exists. |
| "Wasn't there a memory about timing stuff?" The rule existed, but 38 older checks broke it | A shared helper applies it to every action | A rule that keeps being broken belongs in code, not only in a note. |
| Large logs went into the git history | Raw logs are ignored | Decide what is committed before the first commit. |
| "I don't want to clutter my git history" | Work branches; the user merges | The history of `main` is for readers. |
| The todo list "is getting quite long and going over everything takes time" | Grouped by topic instead of by plan, a bold line per item, keywords, a section for parked ideas | A list for review shows the point first and folds the details away. |
| Saving a second card replaced the first | A record is replaced only if the outlines overlap; replaced ones go to a history file | Keep what a save overwrites. |

## Using this for another web app

**Reuse as it is:** the one-way dependencies, pure logic apart from the browser, `data-*` hooks, tokens and BEM, the rules for asynchronous work, the test rules, the working method and the README's conventions, which do not depend on the language.

**Choose the size that fits:**

| Project | Suggestion |
| --- | --- |
| One small page, a form | HTML, CSS and one module. No store, no build. |
| An interactive tool like the picker | This structure: a store with pure actions, components as functions, JSDoc types, Vite for the release. |
| Many views, much data, several developers | A framework with TypeScript. Keep the pure model, the tokens and the tests; the framework replaces the components and the redrawing. |
| A canvas or a map | Its own drawing loop, with the view position outside the store. |
| No Python or no second language | Drop the backend and parity parts. |

**Order of work:**

1. Write the model first: the state's shape, the actions, the derived values, and tests for them.
2. Set up the checks at once: types, lint, unit tests, CI. Adding strict types here later meant a separate round of fixes.
3. Add the tokens and the first component, and connect them in `app.js`.
4. Add one end-to-end check of the main task and extend it with each reported bug.
5. Add a build, a framework or a dependency only when you can name the problem it solves.

**Check before merging:**

- [ ] No import points the wrong way, and logic is testable without a browser.
- [ ] Outdated results, double clicks, missing storage and a missing backend are handled.
- [ ] Inserted text is escaped, and requests are checked by the backend.
- [ ] New colours and sizes are tokens.
- [ ] Types, lint and tests pass, and a fixed bug has a check.
- [ ] Help, README and version match the change.

## Known gaps

As of the date above; do not copy these, and remove an entry once it is fixed:

- `picker/ui.js` holds many panels and is still long.
- State, store and actions are typed loosely in places (`any`). Give actions a union type from the start.
- Some components in `app.js` are looked up by class, against the rule above, and a few colours in the stylesheets are not tokens.
- No formatter runs, and `ruff`'s line length of 130 is not enforced. A new project should add a formatter from the first commit.
- The browser checks use Chromium only.
