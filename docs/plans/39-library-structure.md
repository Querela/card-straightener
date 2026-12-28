# Plan 39: library structure, backup folders, and settings that can be restored

Prompt: [39-prompt.md](39-prompt.md). Status: **done** (version 0.15.0), see [Outcome](#outcome). Branch `plan/39-library-structure` from `main` (93d6a8a, version 0.14.1), in the main working directory. Phase commits; at the end I ask how to merge.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Structure
- [x] 2. Rows (decided by the user from mockups: pictures centred over their text, no left alignment or fixed width; stack 4-3-2-1)
- [x] 3. Backup format 2, `docs/library.md`
- [x] 4. `maker` and the output tests
- [x] 5. Settings
- [x] 6. Finish

## Context

The library (plan 37) works, but using it showed gaps:

- **The structure is lost.** `remove` in `lib/library.js` moves the results of a removed picture up to the next one still there and forgets where they came from. `restore` skips a picture that is already there (only note and JSON are added), so loading a backup brings the photo back, but not the branches.
- **The rows are hard to read**: separate workflows run together, images do not stand on one line, and the chosen picture does not show its path.
- **The backup is hard to edit by hand**: all details are in one `library.json`.
- **Settings of print bleed and line art are only a text for comparison** (`made.key`). They can be neither saved nor restored, and nothing says which app version or models made a picture.

Decided with the user:

- The original stands on the line of the first branch.
- A warning comes only if the *output* of an app has changed, not for every version.
- A picture opened in the app that made it opens its source with its settings.
- Work in the main directory.

Answers to the questions in the prompt:

- The export format is documented only in plan 37 and in code comments. It gets a reference, `docs/library.md`.
- `"format": 1` in `library.json` is the format. `"version": 1` inside `made` is the number of that result (version 1, 2, …), not of the app. No app version is stored today.

## 1. Structure that survives removing

`src/web/lib/library.js`:

- New field `origin` on an item: the picture that it was really made from, set by `remove` when `parent` has to move up. `originOf(item) = item.origin ?? item.parent`.
- **A picture comes back** (`add`, `keep`, `restore`): items of the same project whose `origin` is its id go below it again, in the same write, so *Undo* covers it. Adding the original file by hand therefore also repairs the branches, without a backup.
- **`restore` of a picture that is here already:** if the backup names a parent that is here, and the present parent is missing or an ancestor of that one, the item moves below it. The same hash is the same file, so this is safe; a circle is refused. It also repairs libraries that are flat already, like image 3.
- `versionsOf`, `earlierResults` and the card numbers compare `originOf`. This also fixes a related bug: after removing two cards, their two drawings both move up to the photo and are taken for versions of each other.
- The message after loading says it: "Nothing new, 5 were here already, 4 of them are back in their place".

## 2. Rows

`library/rows.js`, `library.css`, `app.js`:

```
[photo] → [card 1] → [bleed] → [lines]       after removing the photo:
original  card 1     3 mm      line art
        │ version 2                          [card 1] → [lines] │ [card 2] │ [card 3]
        ├→ [card 1] → [lines]                 card 1    line art │  card 2  │  card 3
        │  card 1     line art
        │  version 1
        └→ [card 2]
           card 2
```

- **One line:** pictures align on the first line of their text (`align-items: baseline`), so the image edges are on one line too. Stacks grow upwards, more text downwards. Arrows stand at half the image height, and a thin connector leads to the further branches.
- **Separate workflows:** every root of a project is its own block, with a vertical line between them. Roots go through `visible()`, so versions still stack without their original.
- **Path of the chosen picture:** in its project, everything except its ancestors, itself and its descendants is faded, including arrows. Full strength on hover and focus. Other projects stay as they are.
- **Stack:** layers are offset by 4, 3, 2 and 1 px (together 4, 7, 9, 10; chosen by the user from a comparison with 5-3-2-1 and 3-3-2-1), whole pixels so that the lines stay sharp. At most 4 are drawn behind the front one, instead of 2. This also applies to *View: Originals*.

## 3. Backup format 2

```
card-library-2026-12-29.zip
├ library.json          format, app version, date, list of projects: folder, name, number of pictures
├ foto01/
│ ├ project.json        format, app version, id, star, group; every picture with file, parent, note, made, attached
│ ├ foto01.jpg
│ ├ foto01_corners.json as saved by the app
│ └ foto01_card.png …
└ card4/ …
```

- **Each folder is complete by itself.** Loading looks for every `project.json`; `library.json` is only a table of contents. So deleting a folder removes a project, copying folders together merges backups, and one zipped folder can be loaded. Nothing else has to be edited. If listed folders are missing, a message says so, but not as damage.
- Folder names are free. The same project in two folders is merged by the existing rules.
- Format 1 can still be loaded (backups from 0.13 and 0.14). A newer format is refused, as today.
- Every field is still checked (`cleanItem`), now with `origin` and the fields of section 4.

Files: `lib/backup.js`, `library/backup.js`. `lib/zip.js` stays as it is.

## 4. Settings to save and restore

**What is saved:** everything that is needed to get the same output from the same input, as full values, because defaults may change.

| App | Saved | Not saved |
| --- | --- | --- |
| Print bleed | all `DEFAULTS` of `bleed/settings.js` | view, guides |
| Line art | all `DEFAULTS`, colour by numbers, marks, frame, the pens that were used; line widths too, as they change the drawing | view, layers, card below the result, *Mark poor matches* |
| Corner picker | as today, and new `output`: width, margin, corners, bend | help lines, visibility, grid |
| Card info | as today | labels, visible boxes |

```json
{ "app": "lineart", "maker": { "version": "0.15.0", "commit": "93d6a8a", "output": 1, "where": "browser", "models": { "edges": "b81f5787d21a" } },
  "name": "card.png", "sha256": "…", "size": [1490, 2081], "created": "…", "settings": { … } }
```

- **Saving:** a new entry *Settings* in *Save: ▾*, as `<name>-bleed.json` and `<name>-lineart.json`. The button of print bleed becomes a menu like in the other apps (*PNG*, *Settings*).
- **In the library:** the same object is kept as `made.record`, as the corner picker already does. Rules that use `made.record` to recognise a card of a photo ask for the picker instead.
- **Restoring from the library:** *Open in: Print bleed* on a picture made by print bleed opens its card with its settings (small text "with its settings"); the same for line art. A message says it, and the settings from before are one undo away. A normally opened card uses the current settings, as today. Results kept before this version have no record and simply open as today; nothing is done for them, now or later (not important, said the user).
- **Restoring from JSON:** both apps accept it with *Open…*, dropping and sharing, alone or with a picture. For another picture the general settings are used; marks and a frame set by hand are left out, which is said.
- **Pens:** if the palette is missing here or has other pens, it is loaded from the file as a palette of its own.
- `lib/records.js`: `appOf` and the attachments also know `bleed` and `lineart`, so matching, sharing, icons and the backup work for them. Values are checked by `fromStored` of each app; line art needs a variant that keeps marks and frame.

## 5. Version and models

New `src/web/lib/maker.js`: `maker(app)` from `about.json`, and `differences(maker, now)` as sentences.

- **`output`** is a number per app, starting at 1. It is raised only when the same settings give another picture.
- **Guarded by tests** with small synthetic reference pictures: straightening and bleed in Node, line art without models in pytest. Line art gets a tolerance, as OpenCV may differ slightly between processors. If one fails, its message says: raise the number and renew the reference. This becomes a rule in `docs/code-style-guide.md`.
- **Models** only matter for line art: the picker's output follows from the saved points, and card info uses none. Saved are the models that the settings really use, with the start of their SHA-256, and whether the browser or the backend computed it, since one model has a smaller copy in the browser. The backend adds the hashes to its answer (`lineart/pictures.py: info`).
- **Warnings:**
  - when settings are loaded in an app: "The drawing may differ from the kept one: line art has changed since 0.15.0; the model U²-Net small is missing here."
  - after loading a backup, once: "3 pictures were made by versions that work differently. They are unchanged, but would look different if made again."
- The details in the library show the version. Without a recorded version there is no warning.
- *Continue in ▾* no longer says "unchanged" if the output number or the models differ.

## Phases

0. **Store the plan:** branch, plan and prompt, row in `docs/plans/README.md`, section in `todo.md`. Phone check of plan 37 marked as done in `37-library.md`, the README row and `todo.md`: one and several pictures, picture with JSON, JSON alone; the type of the JSON is unknown, but sending from the file manager works.
1. **Structure** (section 1) with unit tests.
2. **Rows** (section 2). I show screenshots (wide, phone, stacks of 2 to 6) and **stop for your feedback**.
3. **Backup format 2** (section 3), and `docs/library.md`: storage, ZIP, JSON files, what can be edited by hand.
4. **`maker` and the output tests** (section 5), also stored in backups and in the JSON of the picker and card info.
5. **Settings** (section 4) in print bleed, line art and the picker's `output`, with the warnings.
6. **Finish:** help texts, gallery, README, both style guides, `todo.md`, version 0.15.0 (three places), outcome; ask how to merge.

It is usable after every phase. **Effort:** about 1,200 to 1,500 lines with tests. Writing them takes me a few minutes; most of the time goes into the browser tests, which run one at a time and which I have not timed.

## Files

- Changed: `src/web/lib/` (`library.js`, `backup.js`, `records.js`), `src/web/library/` (`rows.js`, `library.css`, `app.js`, `details.js`, `backup.js`, `texts.js`), `src/web/ui/handover.js`, `src/web/bleed/` and `src/web/lineart/` (`app.js`, `settings.js`, `palettes.js`), their HTML, `src/web/picker/` (`app.js`, `picker.js`, `ui.js`), `src/web/info/app.js`, `src/card_straightener/lineart/pictures.py`
- New: `src/web/lib/maker.js`, `docs/library.md`, reference pictures in `tests/fixtures/`, `tests/web/maker.test.js`
- Reused: `versionsOf`, `resultState`, `parentsFirst`, `cleanItem`, `readRecords`, `attachRecords`, `doubts`, `createComboButton`, `fromStored`, `parsePalette`, `mountAbout`

## Verification

- After every phase: `uv run scripts/run_tests.py` and `npm run check`.
- **Unit tests:**
  - remove the original, the middle one, or both, then bring them back by backup, by hand and by *Undo*
  - a library that is flat already; no circle; no wrong versions after removing two cards
  - format 1 and 2, a deleted folder, two backups merged, one folder alone, a missing `library.json`
  - settings saved and loaded for every field, wrong values dropped, settings for another picture
  - `differences` for version, output, models and unknown
- **`e2e_library.py`:**
  - your case from image 1: remove the photo, separators appear, load the backup, the tree is as before
  - the image edges of a row are on one line (measured), also with stacks, two lines of text and on a phone
  - fading for a chosen root, middle and leaf
  - keep a bleed, change the settings, open it in print bleed: the old settings are back, undo brings the others
- `e2e_bleed.py`, `e2e_lineart.py`, `e2e_picker.py --synthetic --skip-reconnect` and `e2e_info.py` for saving and dropping JSON; `e2e_pwa.py` for sharing settings. New checks also with `slow_frames.py` and in a clean clone without models, one heavy job at a time.
- The pipeline is not touched, so `scripts/regression.py` is not needed.

## Out of scope

- Editing single pictures in a backup by hand beyond deleting them; the page is easier for that.
- Synchronising between devices (stays in [todo.md](todo.md), section 37).

## Outcome

Built as planned. What was decided or turned out on the way:

- **Rows:** pictures stay centred over their text. Left alignment and a fixed width were compared in mockups; one wide picture (an art window) breaks fixed columns, or stretches every row. The stack is 4-3-2-1.
- **Backup:** projects that `library.json` names but that are not there are recognised by their id, as a folder may have been renamed. A damaged `project.json` is named and does not stop the others. A `library.json` of format 1 and folders of format 2 may be in one file.
- **Models:** those that a drawing used are watched while they run (`models.watch`) and kept with each step, so they are also known when nothing runs again. In the browser the hashes are those of its own, partly smaller files. Models that were used or not only count as a difference for the same picture: another card may need others (a small one is enlarged).
- **Output tests:** the reference drawing of line art was the same with all fast paths of OpenCV switched off, so its limit is tight (0.02 % of the pixels); looser ones missed real changes. The reference pictures use all settings with their values, as kept results do, so that a new default is no new output.
- **Opening the source:** a result opens as its source only if the source itself is there (`opensSource`), not if `parent` stands in for a removed one. This also corrects the corner picker, which would have put the points on the wrong picture.
- **Settings without a card** are taken too; they count for the next one.
- **The output of the corner picker** (width, margin, corners, bend) comes back when a straightened card is opened to change its outline.
- **Measured along the way:** what each part of the tests needs is in `tests/resources.json` (`scripts/measure_tests.py`).

Later items: [todo.md](todo.md), section 39.
