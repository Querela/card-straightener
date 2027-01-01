# Plan 55: Tags for the projects of the library

**Status:** done on 2027-01-01, on the branch `plan/55-library-tags`, version 0.30.0. See [Outcome](#outcome).

## Progress

- [x] 0. Plan stored
- [x] 1. Mockups, opinion of the user
- [x] 2. Model
- [x] 3. Chips, picker, search, order
- [x] 4. Window
- [x] 5. Backup
- [x] 6. Help, docs, version
- [x] 7. Trial of Needle 3, outcome

## Decisions after the mockups

These replace what the sections below say otherwise.

- **Small projects** have their tags beside the picture, also on a phone: in the head only one would fit at 1280 px. Wide rows have them in the head, on a phone on a line of their own below it.
- **Soft colours** (a tint of 24 %), and a tilted tag as icon on *Tags…* and the buttons to add one.
- **Single pictures can have tags, too**, from the same list, for photos with several cards. In the details *Tags* then has two lines, *This picture* and *Project*; a project with one picture has only its own. Picture tags stand below the picture.
  - Stored as `ownTags` on the item, beside `tags` of the project; in `project.json` both are called `tags`, at their level.
  - A picture counts as having its own tags, those of the pictures it was made from, and those of the project. `#fire #holo` has to fit one picture, and the other pictures fade. `-#gift` leaves out every project that has it anywhere.
  - A new version of a result takes over the tags of the version before it.
  - A folded project also shows the tags of its pictures. Tagged projects and tagged pictures are counted each for itself, *2 projects · 6 pictures* (remark of the user on the finished window; first only projects were counted).
- **12 colours:** as in the mockup.

## Context

A project in the library has a star, a group and notes, but no way to sort by theme ("full art", "gift", "to sell"). Wanted: tags on projects with suggestions of existing ones or a new one, filtering and sorting (`#…`), and a tag browser with well-suggested but changeable colours and a description. An LLM that writes the description was "only a gimmick": it may be tried, nothing depends on it.

**Decisions by the user:** the tag browser is a **window like Presets**; tags are **tinted chips in the head** of a project; work in the **main folder**, with **rendered mockups first**; the LLM is optional and only interesting if it is small (Cactus Compute).

## What it does

**On a project** (`library/rows.js`): chips after the name, in the tag's colour, A–Z. What does not fit becomes `+2`. A click on a chip filters by it, a second click removes the filter. `+` opens the picker.

```
☆ foto01.jpg (full art)(gift) +   4 cards · changed today …      ▾ ⋮      ☆ card4.png (full art) +2 ⋮
```

**In the details** (side panel, `library/details.js`): a section *Tags* directly above *Note*. It always shows all tags in full, wrapped over several lines, so it is also where the tags behind a `+2` can be read.

```
│ OPEN IN                          │
│ [Corner picker] [Print bleed] …  │
│ TAGS · of the whole project      │
│ (full art ×) (gift ×) (to sell ×)│
│ (+ Add tag)                      │
│ NOTE                             │
│ [three cards, left one is bent ] │
│ Saved automatically              │
```

- A note belongs to one picture, the tags to the project. The heading says so, and every picture of a project shows the same tags.
- A click on a chip filters by it, as in the list; `×` takes it off the project, with *Undo* in the message. The description of a tag is its tooltip. *+ Add tag* opens the picker.
- Without tags only *+ Add tag* is there. Changing tags redraws only this section, so a note that is being written is not disturbed.

**Picker** (the `+` in the head and *+ Add tag* in the details): a text field above a checklist that stays open.
- Empty field: the tags of this project, then those often used together with them, then the most used.
- Typing: names that start with it, then a word inside that does, then the rest, then near misses (one letter off), so that no second "fullart" appears. Then *New tag "…"*, with the colour it would get, and fitting entries of the word list and the card's name if card info knows it.
- `Enter` takes the first entry, arrows move, `Esc` closes.

**Search:** `#full-art` filters by tag, several have to fit all, `-#gift` excludes, other words still search the text, now also in tag names. While typing, `#fu` counts as a beginning, unless a tag has exactly this name. If no tag begins like that, it stays a plain text search, so a file "card #5" is still found. Typing `#` lists the matching tags below the field. The key `#` starts such a search.

**Show** gets *Without tags*. **Order** gets *Tags A–Z* (without tags last, inside the groups as now).

**Window *Tags…*** (key `T`), in the pattern of `ui/presets.js`:

```
┌ Tags ─────────────────────────────────────── ✕ ┐
│ [Find or create a tag      ]   Order: Most used │
│ ▸ (full art)   12 projects   Art covers the card│
│ ▾ (gift)        3 projects                      │
│     Name         [gift              ]  #gift    │
│     Colour       ● ● ● ● ● ● ● ● ● ● ● ● [Own…] │
│     Description  [To give away      ] [Suggest] │
│     [Show projects] [Merge into ▾]   [Remove]   │
└─────────────────────────────────────────────────┘
```

Colour and text save by themselves. A new name that exists already offers to merge. Merging and removing name the number of projects and can be undone in the window.

**Colours:** 12 fixed ones that differ clearly on the dark surface, plus an own one. The suggestion is the colour of the word list if it knows the tag (Fire: red), else the one that is farthest from those in use. The text of a chip is lightened until it has a contrast of 4.5 : 1, whatever colour was chosen. The name is always there, so colour alone never carries the meaning.

**Description, *Suggest*:** from a small word list in the app (about 80 entries: kinds of cards, art, energy types, stamps, condition and collecting, each with colour and one sentence of our own). Offline and at once. Without an entry the button is greyed out and says so. It never overwrites text without a click.

## Data

- **On the items:** `tags?: string[]`, names as written, the same on all items of a project, like `star`. Names instead of ids keep a backup readable and editable by hand, and a tag survives if its definition is lost.
- **Same tag:** `tagKey` = without case and accents, spaces as `-`. At most 40 characters, no `#` or comma, at most 30 per project.
- **Definitions** (name, colour, description, created): `localStorage` `cs.tags`, `{format: 1, tags: []}`, like the presets. No new version of the IndexedDB: an upgrade would hit the apps, which open it with `create = false` and abort there. A tag without definition gets its suggested colour. Unused tags stay until removed.
- **Backup** (format stays 2, older versions ignore the new parts): `tags` in `project.json`; `tags.json` with the definitions, in the backup of one project only those it uses. Loading replaces nothing: a project here gets the tags only if it has none, a definition here only a missing description. *Undo* takes both back. All fields are checked.

## Steps

Each phase: tests green, one commit, *Progress* and *Resume here* in the stored plan updated.

0. **Store the plan.** Branch `plan/55-library-tags`; `docs/plans/55-library-tags.md`, `55-prompt.md`, row in `docs/plans/README.md`. The two untracked files stay out of the commits.
1. **Mockups, then stop for your opinion.** A page in `out/tags-mockups/` (not committed) with the real stylesheets and synthetic cards, as screenshots at 1280 px and phone width, also with a wide font: the chips in two strengths, the details with *Tags* above *Note*, the picker, the `#` list, the window, the 12 colours, and where *Tags…* stands. The toolbar is nearly full at 1280 px: if the button does not fit, it becomes an icon beside `?`, as the presets in the apps. No label gets shorter.
2. **Model.** New `src/web/lib/tags.js` (pure, and the store over `localStorage`): `tagKey`, `cleanTags`, parsing the search, ranking, suggested colour, readable text colour, rename, merge, loading. `plain` moves there from `lib/library.js`. New `src/web/lib/tag-words.js`: the word list.
   In `lib/library.js`: `tags` in `Item` and `Project`; `matches`, `sorted`; `tag(projects, {add, remove})` and `retag(from, to)`, in turn and with *Undo*, also on removed items, so that a restored one has the new name; `keep` and `restore` pass `tags` on like `star` and `group`.
3. **Chips, picker, search, order.** New `src/web/library/tags.js`; `rows.js`, `details.js`, `app.js`, `library.html`, `library.css`. Reuses `createPopupMenu` (`head`, `keepOpen`) with one small extension, focus on its field, and `createObjectMenu`'s way to stand at a button that is drawn again.
4. **Window.** `dialog.panel` in `ui/components.js` replaces its content on a redraw, which would lose text while it is typed. So the panel gets a fixed frame with the search field, and only the list below is redrawn; text being typed is kept as a draft.
5. **Backup.** `lib/backup.js`, `library/backup.js`.
6. **Finish the feature.** Help dialog, README, `docs/library.md`, both style guides where a rule changes, version 0.30.0 (`pyproject.toml`, `__init__.py`, `uv.lock`), `todo.md`.
7. **Trial of Needle 3, at most a short one** (`lab/tag-words/`), see below. Then the outcome section, and the branch is handed over with a proposed squash message.

## Research: a tiny LLM for the description

| Model | Download | Licence | For this |
| --- | --- | --- | --- |
| [Needle 3](https://huggingface.co/Cactus-Compute/needle3) (Cactus) | 35 MB, plus a WASM engine of its own | Apache-2.0 | Fits the 50 MB. But [its makers](https://cactuscompute.com/needle) list tool calls, extraction and sentence vectors as output and say that it gives up general chat ability for that. Free text is not promised |
| [SmolLM2 135M](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) | 118–137 MB | Apache-2.0 | Writes text, but above the limit |
| [Gemma 3 270M](https://huggingface.co/onnx-community/gemma-3-270m-it-ONNX) | 273 MB and more | Gemma | Too large |
| Qwen 2.5 0.5B, Qwen3 0.6B | 483 MB, 570 MB and more | – | Too large |
| Built into Chrome | – | – | [Not in Firefox](https://dev.to/itxshakil/built-in-ai-in-chrome-edge-firefox-and-safari-2027-guide-49lp) |

Nothing was run yet; sizes are from Hugging Face. My expectation, to be checked: models this small invent facts about Pokémon.

**The trial:** Needle 3 only, as it is already in the cache of this computer, in the setup of `lab/mirage-eval` (no network, telemetry off, memory limit). About 40 tag names, two questions:
1. Is the description right and usable? It counts only if at least 9 of 10 are right.
2. Do its sentence vectors find related tags ("shiny" → "holo") better than comparing letters? This may be the better use, also elsewhere.

The result is a short README with the numbers. Building it into the app would be a plan of its own.

## Not in this plan (to `todo.md`)

Tagging many projects at once, tags set automatically from card info, names of all Pokémon and trainers from `../card-data` in the word list, tags shown in the other apps.

## Verification

- **Web tests:** new `tests/web/tags.test.js` (keys, search including `card #5` and `-#`, ranking, contrast of any colour, distance of the 12 colours, rename and merge, damaged storage); additions to `library.test.js` (tags through `keep`, `restore`, undo, rename with removed items), `backup.test.js` (round trip, one project, old backup, bad fields, nothing replaced), `library-page.test.js` (chips, escaping).
- **In the browser,** `tests/e2e/e2e_library.py`, new part `tags`: tag a project in the head and in the details, take a tag off there while a note is half written, reload, filter by chip and by `#`, sort, rename, merge, remove with undo, text kept while typing, backup into an empty browser, phone width, toolbar fits at 1280 px. Once with `slow_frames.py`, and in a clean clone without models. Its memory goes into `tests/resources.json`.
- **Commands:** `uv run scripts/run_tests.py --since HEAD` while working; before the end `uv run scripts/run_tests.py` and `uv run --group e2e scripts/run_tests.py e2e_library`.
- **By eye:** screenshots at 1280 px and phone width against the chosen mockup.

## Outcome

Tags are in the library as planned, on projects and on single pictures. How they are stored: [docs/library.md](../library.md#tags).

Different from the plan:

- **A new tag that the word list knows gets its description at once,** not only its colour. Nothing is overwritten by that; *Suggest* brings the sentence back after a change.
- **Counts:** the window first said how many projects have a tag. The user asked to tell apart whether the project or its pictures have it, so it says *2 projects · 6 pictures* now.
- **Small projects** show six tags and `+5` for the others, else one tile makes its whole row tall. Wide rows keep room for a part of their facts.
- **`createObjectMenu`** can have a field above its entries and stay open, and finds its button again after it was drawn anew. The list to add tags and *Merge into* use it.

**Needle 3:** not worth adding, see [lab/tag-words](../../lab/tag-words/README.md). 0 of 40 descriptions were usable, as it only copies words of the question, and its vectors put a right tag in the first three for 23 to 33 % of the words, against 23 % by comparing letters. The word list stays.

**Open:** see *Library and sharing* in [todo.md](todo.md).
