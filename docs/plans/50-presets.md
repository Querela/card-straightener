# Plan 50: named presets for the settings of the apps

Prompt: [50-prompt.md](50-prompt.md). Status: **done** (2026-12-31, version 0.27.0), branch `plan/50-presets`. What came out differently: [Outcome](#outcome).

## Context

Line art and print bleed start with the settings of the last visit, so a new picture often opens with many `↺` showing, and good settings for a kind of card cannot be kept by name. *Save: Settings* writes a file per picture, which is no list to choose from. Presets give settings a name and a description, are applied with two clicks in any picture, show what they change, and can be backed up. The entry in `docs/plans/todo.md` (*All apps*) is the starting point.

## Decisions

| Question | Decision |
| --- | --- |
| Where | An icon button left of `?` and `i`, in the same place in every app and mode. It opens a window (chosen by the user from three sketches) |
| Icon | Sliders (chosen by the user from three in the mockup). A gear reads as preferences of the whole app, pen and paper as editing a text |
| List | A row per preset that unfolds to the differences from the defaults, grouped by step; all values on request (chosen by the user) |
| Content | All settings that change the result, in line art also those of *Analysis*. Two checkboxes when saving: *Settings of the result* (on) and *What is shown* (off). At least one is needed, so a preset can also hold only the view |
| Applying | Everything in the preset by default. On request only the settings that it changes, laid over the current ones, and only the settings or only the view (asked for by the user). Behind a `▾` at *Apply*, so that it works without unfolding the row (chosen from two mockups). Its four entries are *Everything*, *Only the changed settings*, *Only the settings*, *Only what is shown* |
| Order | The user's own presets first, the built-in ones below (chosen by the user) |
| Never in a preset | Marks, a frame set by hand, picked colours: they belong to one card. Also open groups, folded panels, where it is computed, optional models, what a click does, the mode |
| Backup | *Save all* in the library always has the presets, a new entry saves only them. No toggle (chosen by the user). Own palettes of pens come along in both, as files of their own; today no backup has them. So does a list of the optional models (`models.json`, asked for by the user); for now it is only saved, a later plan can use it when loading |
| Which apps | Line art, print bleed, the corner picker and card info (the last two were added by the user) |
| What of card info | Only *What is shown*: line width, labels, hidden boxes and groups, *Side by side* and its loupe. Nothing of it changes a saved file, so its save dialog has no checkboxes and its rows no choice of parts. Not the permissions for TCGdex and malie.io: a preset must not switch on access to other sites |
| What of the picker | Detection: *look for other cards*, *official cards*, *occlusion layer*. Also the *Output* tab, by the same rule as in the other apps: resolution (with the width if *Custom*), margin, transparent corners, radius, *Straighten bends*. Not the optional models, as they need a download (see *Backup* for those), and not where it runs |
| Start of a visit | As now: the last settings. *Reset all* in the window gives a clean start with one click |
| Quick buttons *Simple / Balanced / Detailed* and the bleed amounts | Stay where they are. The window lists them as built in, with the note that they change only their own settings (4 in line art) and leave the others |

## What the user gets

```
+- Presets: Line art ------------------------ x -+
| [Save current settings...] [Reset all] [Load…] |
| YOURS                                          |
| v Full art, calm   6 changed  [Apply|v] [ : ]  |
|   For full art cards with much texture         |
|   30 Dec 2026, version 0.26.1                  |
|     Text      Remove icons      off  ->  on    |
|     Colours   Colours            14  ->  9     |
|     [Show all values]                          |
| BUILT IN  (change only the settings listed)    |
| > Simple           4 settings          [Apply] |
+------------------------------------------------+
```

- **Save current settings…** asks for a name (needed, unique within the app), a description and the two checkboxes. It works without an open card.
- **Apply** takes everything: all settings, and the view if the preset has one. It closes the window, is one step of *Undo* (*preset Full art, calm*) and a toast names it. Marks and a hand-drawn frame of the open card stay. A preset with a view says so in its row and also sets the view; the view is not part of *Undo*, as today.
- **Only the changed ones** sets just what differed from the defaults when the preset was saved, and leaves all other settings as they are, so presets can be stacked. The list of differences shows exactly what that is. Settings that only make sense together are taken together: the amounts, the unit and *Different per side* of print bleed, resolution and width in the picker, and the palette with its pens. Otherwise 0.25 in could become 0.25 mm.
- **Only the settings / Only what is shown** are offered for presets that have both. A choice from the `▾` runs at once and is not kept, so that *Apply* always does the same.
- **`⋮`**: *Update with the current settings*, *Rename and describe…*, *Save as file*, *Delete*. Updating and deleting offer *Undo* in the toast for 10 s.
- **In the picker** the history holds only what is done to the points, so applying and *Reset all* are not steps in it. Their toast has an *Undo* button instead that brings the earlier settings back. The points are never touched. If a changed setting affects a shown detection, it runs again once, as with the switches in the *Info* tab today; for the occlusion layer *Detect* is only highlighted, as today.
- **In card info** applying is no step of *Undo* either, as that holds the corrections of the boxes. The toast has the same *Undo* button as in the picker, and corrections and the answer which card it is are never touched.
- **In use** marks the preset whose settings equal the current ones, and the tooltip of the icon names it. This is derived from the values, not remembered.
- **Reset all** sets every setting back to its default, keeps marks and frame, and is one step of *Undo*.
- **Load…**, *Open…*, dropping and pasting take a preset file and add its presets to the list; they do not apply them. A file with presets of another app is stored too, and the message says where they are.
- An empty list explains in one sentence what a preset is for.
- Key: `R`, free in all apps today; `tests/web/structure.test.js` checks that no app uses a key twice.

## Data

- `localStorage` key `cs.presets`, all apps in one list. Not IndexedDB: the library is only created when the user keeps something, and presets are a few kB. Other tabs follow through the `storage` event. A full or blocked storage gives an error toast instead of a silent loss.
- A preset: `{ id, app, name, description, created, updated, maker, settings?, defaults?, view? }`, where `defaults` is the id of an entry in the hidden list, see below. `id` is random, `maker` from `lib/maker.js` (version and output number). `settings` has every value, as a default can change later; with a palette also its name and pens, as in the settings file.
- **Defaults are stored once, not in every preset** (idea of the user). `cs.presets` holds `{ format, defaults, presets }`. `defaults` is a hidden list of `{ id, app, version, values }`. When a preset is saved, the defaults of that moment are added only if the list does not have the same values for this app yet, and the preset points to them by `defaults: <id>`. So nothing is stored for versions in which no preset was made, and versions with the same defaults share one entry.
  - The `id` is the start of the SHA-256 of app and values, not the version: a development build can change a default without a new version number, and two browsers get the same id for the same values, so merging needs no renaming. `version` is the one that first stored them, for reading.
  - An entry is deleted with the last preset that uses it; *Undo* brings both back.
  - A file has the entries that its presets need, so it also works in another version of the app. If one is missing or damaged, the current defaults are used and the row says so.
  - If a default has changed since, the list says so.
- `view` in line art: *View*, picture of *Shading*, *Card below*, own layers, *Mark poor matches*, guides with their mirroring. In print bleed: *View* and *Guides*. In the picker: help lines, *Aid*, the entries of the eye, width of the lines, and which cards are drawn. In card info: see *Decisions*; its differences are listed against the defaults like settings.
- Files. There is one format for presets, `{ "format": 1, "defaults": [ … ], "presets": [ … ] }`, wherever it is:

  | How it is saved | File | Holds |
  | --- | --- | --- |
  | `⋮` › *Save as file* in an app | `<name>-preset.json` | this one preset |
  | *Backup ▾* › *Save presets and palettes* | `card-presets-<date>.zip` | `presets.json` with the presets of all apps, `palettes/` and `models.json` |
  | *Backup ▾* › *Save all* | `card-library-<date>.zip`, as today | the projects, and the same `presets.json`, `palettes/` and `models.json` |

- `palettes/` has a file for each palette that this browser keeps, in the normal palette format, so *Legend: load a palette…* can open it too, and `ticks.json` with the pens that the user does not have, also those of the built-in palettes. Built-in palettes themselves are not saved.
- `models.json` says how the optional models are set up in this browser: `{ "format": 1, "version", "saved", "downloaded": { name: { state, sha256 } }, "enabled": { "picker": { name: true }, "lineart": { … }, "info": { … } } }`.
  - Downloads are shared by the apps, so `downloaded` is one list; which are switched on is said for each app. A model without its files is listed as `missing`, and an incomplete or outdated one as such. The hashes tell later whether it is the same model.
  - It comes from `status()` and `loadManifest()` in `detect/offline.js` and from what the apps keep (`cs.detect`, `cs.lineart.engine`, `cs.info.models`). Without the manifest (a copy without the browser bundle) only `enabled` is written. The models of the backend are not in it, and never the model files themselves.
  - Loading ignores it for now: nothing is downloaded or switched on. `todo.md` gets an entry: offer these downloads after loading a backup, with their size, and switch the models on as they were.
- A preset still has its pens inside, so that a single file works alone. When it is applied, `palettes.fitting` finds the same palette if it is here, and only else adds one.
- Older versions of the app ignore the new files in a full backup, so its format stays 2.
- Loading trusts nothing: known apps only, text cut to a length and escaped, settings through the app's own `fromStored` / `fromRecord` when used. Nothing that is here is replaced: same content → *is here already*; same name or id with other content → added as *Name (2)*. *Undo* takes it back. Palettes follow the same rule, and ticks of the backup count only for palettes without own ticks here.

## Code

| File | Change |
| --- | --- |
| `src/web/lib/presets.js` (new, no DOM) | Read and write the store, clean, merge, file format, unique names, the hidden list of defaults (add, share, clean up), differences from them, laying the changed ones over other settings with the groups that belong together |
| `src/web/ui/presets.js` (new) | The button and the window for any app. The app passes: its id, fields with their groups, defaults, built-in presets, `current()`, `apply()`, `reset()`, `valueText`, and which settings belong together |
| `src/web/ui/components.js`, `components.css` | `createDialog().form` also returns text fields; the rows of the window. Check first whether the `⋮` menu (`createPopupMenu`) can open above a modal dialog; if not, it is attached inside the dialog |
| `src/web/ui/icons.js` | The sliders icon |
| `src/web/lineart/app.js`, `lineart/settings.js`, `lineart.html` | Button, key, apply. The handling of pens in `takeSettings` becomes a shared step for both, using `palettes.fitting`. `fromRecord(…, false)` drops marks and frame of the file; apply must put those of the open card back |
| `src/web/bleed/app.js`, `bleed/settings.js`, `bleed.html` | The same, with `toRecord` / `fromStored` |
| `src/web/picker/settings.js` (new, no DOM) | Names, labels, groups, defaults and valid values of the detection and output settings; `picker/detection.js` and `createPreviewPanel` take their defaults from there |
| `src/web/picker/app.js`, `ui.js`, `detection.js`, `picker.html` | Button, key, apply. `preview.fields()` / `setFields()` are reused for the output; the occlusion setting gets a getter and setter like `official`; one common function runs the detection again once after several changes |
| `src/web/info/app.js`, `values.js`, `info.html` | Button, key, apply; the view with its defaults and valid values as functions without DOM |
| `src/web/ui/handover.js` (`sortFiles`), `src/web/lib/records.js`, opening files in `picker/app.js` and `info/app.js` | Recognise a preset file before it is taken for a settings or corner file |
| `src/web/lib/backup.js`, `library/backup.js`, `library/app.js`, `library.html` | `presets.json`, `palettes/` and `models.json` in *Save all*, not in the backup of one project; entry *Save presets and palettes*; *Load…* and dropping also take that ZIP, which has no pictures, and a single preset file. *Save all* with presets but no pictures points to that entry |
| `src/web/detect/models.js` or a small neighbour | Collect the list for `models.json`, usable from the library page without starting a worker |
| `src/web/lineart/palettes.js` | Reading and writing what the browser keeps, usable from the library page without the backend |

Reused as they are: `createHistory` and `same` (`lib/history.js`), `maker` and `differences` (`lib/maker.js`), `warningText` (`lib/settings-record.js`), `downloadJSON` / `downloadBlob`, `valueText`, `FIELDS`, `STEPS`, `defaultOf`.

## Progress

The user's staged files are committed. In the main directory: check that the tree is clean apart from the user's own `docs/plans/todo-new-and-unsorted.md`, create `plan/50-presets` from `main`, and commit after each green phase.

- [x] 0 Store this plan as `docs/plans/50-presets.md` with *Progress* and *Resume here*, the prompt as `50-prompt.md`, a row in `docs/plans/README.md`, a link in `todo.md`
- [x] 1 **Rendered mockups, then stop for the user's choice.** With the real stylesheets, in `out/plan50/`: the toolbar at 1280 px with each of the three icons; the window in line art and in the picker, which has few settings; the window with several presets, one unfolded; the ways to apply as in the sketch and, as an alternative, behind a `▾` at *Apply*; the save dialog; the *Backup* menu; the window on a phone. No feature code before the answer
- [x] 2 `lib/presets.js` with tests in Node
- [x] 3 The window as a shared component, with an example in the component gallery
- [x] 4 Line art
- [x] 5 Print bleed
- [x] 6 Corner picker: `picker/settings.js` first, without a change in behaviour, then the presets
- [x] 7 Card info
- [x] 8 Files, and the backup of the library with presets, palettes and the list of models
- [x] 9 Docs, version 0.27.0 (`pyproject.toml`, `__init__.py`, `uv.lock`), outcome in the plan. Then ask: squash, `--no-ff`, or the user merges

Docs: `docs/ui-style-guide.md` (order of the toolbar, control table, keys, date, feedback), `docs/library.md` (`presets.json`, storage), `docs/lineart.md`, `docs/bleed.md`, `README.md`, the help of the four apps and of the library.

## Verification

- **Node** (`tests/web/presets.test.js`, additions to `backup.test.js`, `records.test.js`): saving and reading gives the same settings; damaged and foreign data is dropped; merging the same file twice adds nothing; name collisions; only the changed settings over others, with the groups; a default that changed since; two presets with the same defaults share one entry, a changed default adds one, and the last preset takes its entry along; a file without its defaults; a preset with only a view; palettes and ticks there and back; the list of models with and without a manifest, and a backup with it opens without changing any model; differences also for *automatic* and for settings that a preset from an older version does not have; a backup with presets opens, and one without still does.
- **Browser** (`e2e_lineart`, `e2e_bleed`, `e2e_picker`, `e2e_info`, `e2e_library`, `e2e_gallery`): save, change, apply, undo; marks and a hand-drawn frame survive applying and *Reset all*; a preset with pens; two presets stacked; settings only, view only and both; update, rename, delete and undo; drop a file; a second tab sees the change; *Save all*, clear the storage, *Load…* brings the presets back. In the picker: the output fields and the switches follow, the points stay, the detection runs once and not once per setting, and *Undo* in the toast. In card info: line width and labels follow, corrections and the permissions for other sites stay. Without models too, as in CI. The checks wait for conditions instead of reading once.
- **Layout**: with an open card with a long name and the *Mirror* button showing, the toolbar of line art still fits at 1280 px. With no card open, 185 px were free there and the button needs 34 px plus a gap. The window at 1280 × 760 and at phone width, by screenshot.
- While working `uv run scripts/run_tests.py --since HEAD` and the affected browser checks by name; before finishing the complete `uv run scripts/run_tests.py`. The runner already runs its parts side by side within the free memory, so no pytest processes beside it. The regression check of the detection is not needed, as the Python pipeline does not change.

## Outcome

Built as planned, with these differences:

- **The window has its messages inside**, as a toast cannot be clicked below an open dialog. Menus open inside an open dialog, too.
- **A long file name in the toolbar gives way** between 801 and 1500 px, if need be completely. With the new button, line art was 43 px too wide at 1280 px with a long name and *Mirror* showing.
- **Reading and merging palettes** is in `src/web/lib/palettes.js`, as the library page needs it without line art. The list for `models.json` is in `src/web/detect/setup.js`.
- **The first check of the backup found a mistake:** with only one project in the library, *Save all* counted as the backup of that project and left the presets out. It now always is the full backup, also by name (`card-library-<date>.zip`).
- **What applying would change now** (asked for by the user after trying it): each entry of the `▾` has the number of values that it changes, each row says how many are different now, and the current values stand in yellow beside those of the preset. A line separates the settings from *What is shown*.
- **Line art did not start any more once a preset was saved** (found by the user): the tooltip asked for the settings while the page was still loading. The checks never opened a page with a preset in the storage; one in `e2e_gallery.py` now does so for every app.
- *Update with the current settings* keeps which parts a preset has.

Left for later, in [todo.md](todo.md): starting a visit with a chosen preset, and offering the models of `models.json` after loading a backup.
