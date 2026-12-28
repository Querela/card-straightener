# Plan 37: a library for pictures, and handing them between the apps

Prompt: [37-prompt.md](37-prompt.md). Status: done, version 0.13.0; checked on an Android phone by the user. Branch `plan/37-library` from `main` (730a19d, version 0.12.0), in the main working directory. Phase commits; at the end I ask how to merge.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Mockups, approved by the user
- [x] 2. Storage and matching (`lib/`), unit tests
- [x] 3. The library page, home screen and switcher
- [x] 4. Handover between the apps
- [x] 5. Sharing and JSON
- [x] 6. Backup file
- [x] 7. Gallery, help, docs, version, outcome

**Resume here:** nothing is left; plan [39](39-library-structure.md) continues it.

How phase 6 differs from the plan:

- The ZIP has a folder for each project, with its pictures and the JSON of the apps beside them, instead of one folder `pictures/`. `library.json` has the rest. `lib/zip.js` is the format, `lib/backup.js` the content, `library/backup.js` the page.
- Loading takes one picture at a time and checks it against its hash. A damaged one is left out and counted; a full storage stops it. *Undo* takes everything back, also the points.
- Newer points win. The older ones are attached to the picture, so that the picker offers them. Corrections of card info have no date, so those of the browser stay.
- Cards and versions that both libraries have are numbered again where two would have the same number.
- A backup can also be dropped on the page or chosen with *Add…*. An empty library shows *Load…* first.

How phase 5 differs from the plan:

- The apps get the shared files through `openItem` in `ui/handover.js`; `lib/share.js` only knows the inbox, the address and the kinds of files. The dialogs are in `library/arrival.js`.
- The service worker takes every shared file, whatever its form field; what it is follows from name and content.
- In the picker, points from JSON are a choice in the dialog *Restore points?*. They are loaded without a question if there is nothing else to restore and their hash fits. Later they stay one of the choices.
- Card info lays the corrections of the JSON over its own recognition; the ones that were there before are one undo away. JSON without corrections changes nothing.
- JSON that fits a picture neither by hash nor by name is only attached if it came with exactly one new picture. The app then asks before it loads it.
- Fixed on the way: a click on *Continue in ▾* right after *Only keep in library* was ignored while the picture was still being written; now it waits.

How phase 4 differs from the plan:

- The menu is in `ui/handover.js`, not in `ui/components.js`. It has the key `I`.
- After going on to another page, that page shows the message with *Undo*. Back leads to the picture that was open.
- A picture of the backend is kept as the PNG that the page gets, so its hash is not that of the file on the backend.
- The drawing of line art, its colours and colour by numbers are kept as separate results, so that one does not replace the other (`made.kind`).
- *Corner picker* on a straightened card loads its points without a question, unless the last points of the photo are not kept anywhere.
- Versions (after the user's remarks): they have numbers that stay, and the library stacks them, the newest in front; earlier ones that something was made from are always shown. Only the newest is updated, and only if nothing was made from it and the work did not start from an earlier one; otherwise a new version is made. This replaces the mark "earlier version" on what was made from an updated picture.
- *View* `V`: *Steps* (as before) or *Originals*, where each project is a tile with its original on a stack and a line per app of what was made ("2 cards, 3 versions", "2 × line art"). `▸` / `▾` on a project changes it for this one alone. A choice that is hidden by folding moves to the picture in front of it.
- `Del` removes the chosen picture.
- Fixed on the way: *Save: PNG* gave an outdated card if points were moved while another tab of the side panel was shown; a change within 0.4 s before leaving the page was not saved; a moved arc guide alone was not saved; after opening a file, a reload brought back the picture of the backend that was open before; a message covered a menu opened below it.

Decided with the mockups: *Continue in ▾*, app icons on pictures, side panel closed at the start, names *Library* and *Finished*. Changed from the sketches: pictures with no result yet are small and stand side by side. The picker's toolbar has room for *Continue in ▾* at 1280 px, also with a backend (measured: 217 px free today, 119 px with the button).

## Context

Each app opens one file and forgets it. A straightened card has to be saved and opened again for print bleed or line art, and of several shared pictures only the first is opened. The browser keeps annotations by picture hash, but not the pictures or what was made from them. This covers three to-do items (hand a picture on, several shared pictures, bleed as a share target) and the idea "in-browser workflow management".

Intended result: a page `library.html` that keeps pictures with their details and history and opens them in any app. **Every app keeps working on its own as today; the library is optional.**

Decided with the user:

- Layout: one row per project (an original photo and everything made from it).
- A picture is stored only on request. Opening a file in an app stores nothing.
- Sharing one picture asks for the app, without storing it. With JSON, the fitting app is preselected. Several pictures: add to the library or cancel.
- First version includes JSON attached to pictures and a backup file. No queue inside the apps: save the current picture, return to the library, open the next one. The library shows what is still waiting, and pictures can be starred.

## How it looks

Phase 1 turns these sketches into HTML pages with the real stylesheet, to be approved before anything else is built.

```
┌────────────────────────────────────────────────────────┐
│ ▣▾ Add…  │ All ▾  Newest ▾  Search │ Backup ▾     ? i  │
├─────────────────────────────────────┬──────────────────┤
│ NEW · 2                             │ » │ Details      │
│ ☆ scan_07.png       today 14:20   ⋮ ├──────────────────┤
│ [scan]  nothing made from it yet    │ [preview]        │
│ ☆ IMG_1250.jpg      today 14:20   ⋮ │ 1490 × 2081 px   │
│ [photo] nothing made from it yet    │ 4.1 MB, PNG      │
│                                     │ from IMG_1234.jpg│
│ IN PROGRESS · 1                     │ Corner picker,   │
│ ★ IMG_1241.jpg      today 14:12   ⋮ │ today 14:10      │
│ [photo ◆ 8]  8 points, not saved    │ Note [_________] │
│                                     │                  │
│ FINISHED · 2                        │ Open in          │
│ ★ IMG_1234.jpg      today 14:02   ⋮ │ [ Print bleed  ] │
│ [photo ◆ 8] → [card] → [+3 mm]      │ [ Line art     ] │
│                     └→ [lines]      │ [ Card info    ] │
│ ☆ IMG_1240.jpg  2 cards  yesterday ⋮│ [ Corner picker] │
│ [photo ◆ 8] → [#1]                  │                  │
│            └→ [#2]                  │ Save file        │
│                                     │ Remove           │
├─────────────────────────────────────┴──────────────────┤
│ 2 new, 1 in progress · 9 pictures, 31 MB       v0.13.0 │
└────────────────────────────────────────────────────────┘

Phone                      One shared picture
┌──────────────────────┐   ┌──────────────────────────────┐
│ ▣▾ Add… │ All ▾     →│   │ Open IMG_1234.jpg            │
├──────────────────────┤   │ [preview]  3024 × 4032 px    │
│ IMG_1234.jpg       ⋮ │   │ With corners.json: 8 points  │
│ [photo]→[card]→[+3] →│   │                              │
│ scan_07.png        ⋮ │   │ ╔ Corner picker ═══════════╗ │ ← coloured border:
│ [scan]               │   │ ╚ fits the JSON ═══════════╝ │   preselected
├──────────────────────┤   │ [ Print bleed ] [ Line art ] │
│ ▾ │ Details          │   │ [ Card info   ]              │
├──────────────────────┤   │                              │
│ [preview] 4.1 MB     │   │ [ Add to library ]  [Cancel] │
│ Open in [Bleed] …    │   └──────────────────────────────┘
├──────────────────────┤   Several shared pictures
│ 7 pictures · 31 MB   │   ┌──────────────────────────────┐
└──────────────────────┘   │ Add 5 pictures to the library?│
                           │ [▫][▫][▫][▫][▫]   18 MB      │
In every app, before Save  │ 1 JSON file, fits 3 of them  │
┌──────────────────────┐   │ [ Add to library ]  [Cancel] │
│Continue in ▾│Save: PNG│   └──────────────────────────────┘
├───────────┴──────────┤
│ Print bleed          │
│ Line art             │
│ Card info            │
│ Library              │
│ Only keep in library │
└──────────────────────┘
```

- **What is waiting:** rows are grouped as *New* (never opened from the library, nothing made), *In progress* (opened or annotated, but no result yet) and *Finished* (at least one result). The group follows from the work by itself; the row's `⋮` can set another one by hand, e.g. *Finished* for a photo that needs nothing, and *Automatic* undoes that. The name *Finished* stays for now: *With results* was considered, but would not fit a photo that was put there by hand. After sharing five pictures and working on three, two are left under *New*. The home screen shows the number of new ones and those in progress beside the library.
- **Star:** `☆` on every row marks favourites, independent of the group. The filter *All ▾* offers *Starred* and each group.
- **One after the other:** *Continue in: Library* stores the result and goes to the library, where the waiting pictures are at the top. No previous / next in the apps.
- **Card-shaped picture:** if the ratio is within 2 % of 63 : 88, the dialog says "Already has the shape of a card, so it probably needs no straightening" and lists the corner picker last. It is only a hint; nothing is hidden. JSON that fits an app wins over the hint.
- **Row menu `⋮`** (tooltip "Group, backup, remove"): the group (*Automatic*, *New*, *In progress*, *Finished*), *Save a backup* of this project, *Remove project*.
- **Side panel:** closed at the start; a click on a picture opens it, a second click on the same one or `P` closes it. The clicked picture stays in view when the rows get narrower.
- **Notes** are saved by themselves, shortly after typing and when the field is left. *↺ Previous note* puts back the text that was there when the field was last entered to change it: one visit to the field is one change, however long the pauses in it are, and a visit without a change does not count. It is one step, not a history: a second click swaps back, so nothing is lost by trying it. The tooltip shows the text that a click brings back; the button is there only if there is one, also after a reload (`previousNote` is written with the first automatic save of a visit). Small steps while typing: `Ctrl+Z`, as in every text field.
- **Files:** *Download picture* (not *Save file*, which sounds like saving the changes) with the tooltip "Save … as a file on this device (the library keeps it too)".
- **Order:** *Newest*, *Oldest*, *Name A–Z*, *Name Z–A* (request of 2026-12-28); "newest" goes by the last change.
- **View:** *Steps* or *Originals* (request of 2026-12-28), kept for the next visit; `▸` / `▾` folds one project.
- **Search** is a filter: groups and order stay, empty groups disappear, the status bar says "3 of 12 projects". Every word has to occur somewhere in the project (names of all its pictures, notes), in any order and also inside a word; upper and lower case and accents do not matter ("pokemon" finds "Pokémon"). No fuzzy search and no ranking: with file names and short notes they bring wrong hits and an order that jumps while typing.
- **App icons on pictures** instead of a badge with the number of points: the same small icons as in the share dialog, on the right border, for every app that the picture has annotations of; the numbers are in the tooltip and the details.
- **Several shared pictures:** a picture that attached annotations fit has the small icons of their apps on its right border, from top to bottom (corner picker, card info), with the app's name as a tooltip.
- **`Continue in ▾` in an app** stores the current result and opens it in the other app, or goes to the library; *Only keep in library* stores it and stays here. Not called *Open in*, as that is easily confused with *Open…* in the same toolbar (feedback of 2026-12-28). In the library and the share dialogs, which have no *Open…*, it stays *Open in*. The source picture is stored too if it is not there yet, so the row is complete. A toast says so. Results: picker the straightened card; bleed the card with margin; line art the shown drawing as PNG; card info the art window, or the card itself if there is none.
- **Already in the library:** the annotations (points, guides, corrections) are saved by themselves, as today, with or without the library. The result is a picture and is only stored on request, as it would otherwise be stored again after every moved point. The menu says what is there: nothing yet: *Library* and *Only keep in library*; unchanged since: "Already there, unchanged", nothing is written; changed since: *Library* and *Only update in library* replace the kept picture ("Kept today 14:10, changed since"), *Only keep as version 2* leaves it. Only the newest version can be replaced, and only if nothing was made from it and the work did not start from an earlier one; otherwise there is only *Keep as version N*. The other apps in the menu update it too. A toast offers *Undo*. The library marks a result whose points changed later with "points changed since". Line art marks and bleed settings are not saved per picture; what is not kept or downloaded is lost there, as today.
- **Several cards in one photo:** all results are in the project of that photo, one branch for each card with what was made from it. Whether a straightened card is a new one or an update follows from its outline (`quadIoU`, `overlappingCard`, as for *Annotate*): an overlap above 0.5 is the same card. Each result stores its points (`made.record`, as in *Save: JSON*), because without a backend the browser remembers only one set of points per photo. So the picker offers the points of every kept card when the photo is opened (`offerRestore` with these records), and *Corner picker* on a straightened card opens the photo with the points of that card ("change its outline").
- **Icon:** cards in a box, the front one with the white card and blue picture that the icons of the apps share (`lab/library/icon.svg`; becomes `public/favicon-library.svg`, used for the tab, the switcher, the home screen, the menus and the shortcut of the installed app).
- **Home screen and app switcher** get an entry for the library: on the home screen a card in the two free places beside *Card info* (on a phone the last one), in the switcher between the apps and *Home*, both with "2 new, 1 in progress" (without a library: what it is for). The picture on the home screen is a tree: a photo with two cards, the two straight cards, and what was made from them (bleed and line art; card info), from left to right, on a phone from top to bottom. The second card is the example card in other colours. A row of the drawings without lines looked like the corner picker on a phone. The tile is always the last one and fills its row by itself (`:nth-child`: two places now, one with a fifth app, three with a sixth); the wide tree also fits into a normal tile, down to 801 px, where the phone version takes over. Existing, to fix along with it: between 801 and about 900 px the pictures of the other tiles touch the edge. It is not one of the `APPS`, because it is not a tool with the areas and keys of the layout guideline.

## Storage

IndexedDB `cs-library`, in a new module `src/web/lib/library.js`:

| Store | Content |
| --- | --- |
| `items` | `id` (SHA-256 of the file, so the same file is never stored twice), `name`, `type`, `size`, `width`, `height`, `added`, `note`, `previousNote`, `project` (id of the original), `parent`, `opened` (time), and on the original `star` and `group` (only if set by hand), `made` (`app`, `version`, `time`, `card`, the settings used, for the picker `record` with the outline and points), `attached` (JSON records with their app and whether they were taken over), `removed` |
| `files` | the untouched file as a Blob, by `id` |
| `thumbs` | a small WebP / PNG preview, by `id`, so that the page never decodes full pictures |

**Annotations stay where they are** (`localStorage`, by hash; `loadLocal` and `keepEdits`). The library only reads them, for the app icons and for the backup, so there is one truth and the apps stay independent. JSON that comes in is kept in `attached` and goes through the app's normal import when the picture is opened. Card info keeps corrections of only 50 pictures today (`KEPT` in `info/edits.js`); raise this to 500, as they are small.

**Limits:** no fixed number. Browsers allow up to 60 % of the disk (Chrome, Safari) or 10 %, at most 10 GiB (Firefox). Instead:

- The status bar shows the space used. Below 200 MB or 10 % of free quota, whichever is smaller, a warning suggests a backup.
- Before adding, the size is compared with the free space (`navigator.storage.estimate()`). A full storage during writing is caught, nothing is left half stored, and the message says what was not added.
- The first added picture calls `navigator.storage.persist()`. If refused, the page says once that the browser may clear everything when space runs out, including annotations and downloaded models, as eviction affects the whole site.
- `navigator.storage` only exists in secure contexts (https, localhost). On a plain `http://` LAN address (`card-straightener webapp --host 0.0.0.0`, opened from a phone) it is missing, while IndexedDB works. Both calls are skipped there: pictures are added without the check beforehand, the status bar shows the size of the stored pictures without the free space, and a full storage is still caught during writing.
- Reading the file size is by picture: work on one file at a time, so that many large photos do not fill the memory.

The library belongs to one address: the published page and the local backend each have their own. The backup file moves data between them. Nothing is uploaded. An address is protocol, host and port, so another `--port` or the LAN address instead of `127.0.0.1` also starts an empty library. The empty page therefore says so in one line, e.g. "The library belongs to this address. Used another one before? Load a backup from there."

**Removing** marks items as `removed` and shows a toast with *Undo*; the next start of the page deletes them for good. Removing one picture keeps what was made from it in the same project; the row's `⋮` removes the whole project. Annotations are not removed.

**Several tabs:** a `BroadcastChannel` tells open library pages to read again.

## Handing over

- **From the library to an app:** `picker.html?item=<id>`. The app reads the file and calls its existing `openFile(file)`, then imports a new attachment. The parameter stays in the address, so a reload opens the picture again. Unknown id: a message and the empty app.
- **From the share sheet:** `share-target-sw.js` accepts JSON besides images and redirects to `library.html?share-target`. The page looks into the inbox without emptying it. Choosing an app goes to `<app>.html?share-target`, and the app takes the files out with today's `takeSharedFiles`. *Cancel* empties the inbox.
- `ignoreURLParametersMatching` in `vite.config.mjs` also gets `item`, so that this works offline. The home screen forwards old `?share-target` links to the library instead of the picker.
- **JSON alone:** attached to a matching library picture. If none matches, a message asks for the picture as well.

**Matching JSON** (`src/web/lib/records.js`, pure functions): `parseCornerFile`, `recordPicks`, `findRecord` and their helpers move there from `picker/picker.js`, as an app may not import from another. New is `appOf(record)`: points, pins or quad → corner picker; layout or corrections → card info. Match by `sha256`, then by file name; a record that matches neither is attached only if there is exactly one picture and one record, with a warning. Card info's saved JSON has no hash today, so it gets `sha256`, and card info learns to import it (through `usableEdits`).

**What Android does:** tested by the user, sharing a PNG together with an MHT or TXT file already offers the installed app, while a file that is no picture is not offered on its own. The second fits the manifest, which accepts only `image/*`; declaring `application/json` as well should change that. In today's version JSON would be lost in any case: the service worker reads only the form field `image`. To find out on a phone: whether the JSON arrives together with pictures, and which type the sending app gives it (`text/plain` or `application/octet-stream` instead of `application/json` is possible). So the page decides by file name and content, not by type, and if pictures arrive without JSON it says nothing about it. If JSON does not arrive, *Add…* in the library still works. `*/*` is not declared, as it would show the app for every kind of file.

## Backup file

`src/web/lib/zip.js`, without a dependency: writes an uncompressed ZIP (pictures are already compressed) and reads stored and deflated entries (`DecompressionStream`). `crc32` in `lib/warp.js` gets exported for it.

The ZIP contains `library.json` (items with a format version), `pictures/`, and for every annotated picture a normal `<name>_corners.json` or `<name>-info.json` that the apps can open on their own. *Backup ▾*: save everything, save the selected project, load a backup. Loading merges by hash and never overwrites newer annotations: older ones are added as an attachment. Above 4 GB (the limit of the simple ZIP format) the page asks to save projects separately. File names from a ZIP are only used as text.

## Files

| New | |
| --- | --- |
| `src/web/library.html`, `src/web/library/` (`app.js`, `rows.js`, `details.js`, `arrival.js`, `icons.js`, `library.css`) | the page |
| `src/web/lib/library.js`, `records.js`, `zip.js` | storage, matching, backup |
| `src/web/lib/share.js` | moved from `picker/share.js`, now for every app |
| `tests/web/library.test.js`, `records.test.js`, `zip.test.js`; `tests/e2e/e2e_library.py` | |

| Changed | |
| --- | --- |
| `ui/components.js` | `createContinueIn` (the menu), library entry in the switcher |
| `picker/`, `bleed/`, `lineart/`, `info/` (`app.js`) and their HTML | `Continue in ▾`, `?item=`, `?share-target` |
| `public/share-target-sw.js`, `vite.config.mjs`, `index.html` | sharing, build entry, shortcut, link |
| `tests/web/structure.test.js`, `share.test.js`, `e2e_pwa.py` | the new page and the new way of a share |
| README, both style guides, `todo.md`, `.github` workflow if it lists the e2e scripts | |

Reused: `sha256`, `loadLocal`, `localKey` (`lib/storage.js`); `downloadBlob`, `stem`, `withDpi` (`lib/warp.js`); `acceptFiles`, dialog, toasts, combo and popup menu, side panel (`ui/components.js`).

## Phases

0. **Store the plan:** branch, `docs/plans/37-library.md` with *Progress* and *Resume here*, `37-prompt.md`, README row, to-do section.
1. **Mockups:** HTML with the real stylesheet and example cards under `out/library-mockup/`: library wide and phone, empty library, both share dialogs, `Continue in ▾` in the picker at 1280 px, where the toolbar is tightest. **Stop for your feedback.**
2. **Storage and matching:** `library.js`, `records.js`, `share.js`, with unit tests. No visible change.
3. **The page:** add, rows, details, note, groups, star, filter, search, remove and undo, space used; home screen and switcher.
4. **Handover:** `?item=` and `Continue in ▾` in all four apps. Also a small existing gap: moving only an arc guide does not trigger the autosave (`store.subscribe` in `picker/app.js` compares `points` and `pinned`, not `arcs`).
5. **Sharing and JSON:** dialogs, attachments, service worker.
6. **Backup file.**
7. **Finish:** gallery section, help texts, docs, version 0.13.0 (`pyproject.toml`, `__init__.py`, `uv.lock`), outcome; ask how to merge.

It is usable after phase 4; 5 and 6 are independent of each other. **Effort:** medium, about 2,000 lines with tests. My working time is roughly an hour, about a quarter of it writing and the rest mostly test runs in the browser (rough estimate from the line count), plus your review of the mockups.

## Verification

- After every phase: `uv run scripts/run_tests.py` and `npm run check`.
- Unit tests: matching by hash, name and neither; JSONL with records of several pictures; several cards in one photo; app chosen for a record; ratio hint at its limits; the group of a project (new, opened, annotated, with a result, set by hand); ZIP written and read again, also checked with Python's `zipfile`; removing the original of a project. Also: adding a picture without `navigator.storage`; search (words, case, accents); the previous note (pauses while typing, a visit without a change, swapping back); result new, unchanged, changed; second card of a photo against a changed outline of the first.
- `e2e_library.py`: add two pictures → open one in the picker → place points → the row is under *In progress* → `Continue in: Print bleed` → the bleed page shows the straightened card → the library shows one row with both pictures and the badge under *Finished*, the other picture still under *New* → remove and undo → backup → clear the storage → load the backup → everything is back, points included. Also: full storage (simulated), two tabs, phone width.
- `e2e_pwa.py`, against the build: share one picture, one with JSON, several, and only JSON; also offline; *Cancel* leaves nothing behind.
- All existing e2e scripts unchanged in their results: opening a file directly must store nothing in the library (own check in each app).
- New checks also with `slow_frames.py` and in a clean clone without models, one heavy job at a time.
- By you, on an Android phone: share one picture, several, a picture with JSON, and only JSON.

## Out of scope

See [todo.md](todo.md), section 37.

## Outcome

Built as planned; the differences are listed by phase under [Progress](#progress). In short: pictures are kept on request in the browser, go to any app and come back as results with *Continue in ▾*, arrive from the share sheet with their JSON, and move to another browser as a ZIP file. Every app works without the library as before.

Requests that came while it was built, all included: `Del`, orders in both directions, numbered versions in a stack, *View: Originals*, and dropping files anywhere on the page.

Checked by the user on an Android phone (2026-12-28): one and several pictures, a picture with JSON, and JSON alone, which says that no picture was found. Sent from the file manager, the JSON arrives; with which type is not known, and it does not matter, as name and content decide.
