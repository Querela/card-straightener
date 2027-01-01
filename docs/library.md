# Library: what is stored, and the backup file

How the library page behaves is in its help and in [webapp.md](webapp.md#library), why it is built this way in [plan 37](plans/37-library.md) and [plan 39](plans/39-library-structure.md). This page describes the data: what the browser stores, what is in a backup, and what you can change in it by hand.

## In the browser

Everything stays in the browser, separately for each address (protocol, host and port).

| Where | What |
| --- | --- |
| IndexedDB `cs-library`, store `files` | the pictures, unchanged, by the SHA-256 of the file |
| store `thumbs` | a preview of each picture |
| store `items` | everything else about a picture, see [pictures](#pictures) |
| `localStorage` | what the apps save for a picture themselves: points of the corner picker, corrections of card info. The library only reads it, and copies it into a backup. Also what belongs to no picture: the [presets](#presets) of all apps (`cs.presets`) and the user's own palettes of pens (`cs.lineart.palettes`), and the colours and descriptions of the [tags](#tags) (`cs.tags`) |

A removed picture is deleted for good about an hour later, so that *Undo* works. What was made from it stays, moves up to the next picture that is still there, and goes back to its place when the removed one returns.

## Backup file

*Backup ▾* saves `card-library-<date>.zip`, or `<name>-library-<date>.zip` for one project:

```
card-library-2026-12-29.zip
├ library.json            table of contents
├ foto01/                 a project: a picture and everything made from it
│ ├ project.json          everything about this project
│ ├ foto01.jpg
│ ├ foto01_corners.json   points, as the corner picker saves them
│ └ foto01_card.png
├ card4/
│ ├ project.json
│ ├ card4.png
│ └ card4-info.json       corrections, as card info saves them
├ presets.json            the presets of all apps
├ palettes/
│ ├ My pens.json          a palette that this browser keeps
│ └ ticks.json            the pens that you do not have, by palette
├ tags.json               the colours and descriptions of the tags
└ models.json             which optional models are downloaded and switched on
```

The pictures are the original files. The JSON files of the apps can also be opened in their app on their own.

The last five are only there if there is something to save. The backup of one project has only `tags.json`, with the tags of this project. *Backup ▾* › *Save presets and palettes* writes them without the pictures and the tags, as `card-presets-<date>.zip`. Loading adds the presets and palettes and replaces nothing: the same content is skipped, another one with the same name becomes *Name (2)*, and ticks only count for a palette that has none here. `models.json` is only a note for now: loading it downloads nothing and switches nothing on. It never contains the models themselves. Older versions of the app ignore these files, so the format is still 2.

### Changing a backup by hand

Every folder is complete by itself. When a backup is loaded, every `project.json` in it is used, wherever it is; `library.json` is only a list to look at. So you can unpack a backup, change it and pack it again:

| To do this | Change this |
| --- | --- |
| Leave a project out | Delete its folder. Loading says that the list names a project that is not there; nothing is wrong |
| Put backups together | Copy the folders into one. If both have a folder of the same name, rename one, do not merge them |
| Load one project | Pack its folder, or only what is in it |
| Rename a folder | Just rename it |
| Change a note, a star, a tag or a name | Edit `project.json` |
| Leave a picture out | Delete its file and its entry in `pictures`. Without the second, loading counts it as missing |

A picture itself cannot be exchanged: it is recognised by its SHA-256, and another file under the same `id` is left out as damaged.

### Loading

Nothing that is here is replaced. A picture that is there already stays, gets a note or tags only if it has none, and goes back to its place if it had lost it. Of the points the newer ones count, and the others become a choice in the corner picker; corrections of card info that are here stay. A tag that is here keeps its colour and description, and gets the description of the backup only if it has none. *Undo* takes all of it back.

## `project.json`

```json
{
  "format": 2,
  "version": "0.15.0",
  "saved": "2026-12-29T10:00:00.000Z",
  "id": "8f43…",
  "name": "foto01.jpg",
  "star": true,
  "tags": ["full art", "gift"],
  "pictures": [
    { "file": "foto01.jpg", "id": "8f43…", "name": "foto01.jpg", "type": "image/jpeg", "size": 2481022, "width": 4000, "height": 3000,
      "added": "2026-12-28T10:00:00.000Z", "parent": null, "note": "three cards",
      "annotations": [{ "app": "picker", "card": 1, "file": "foto01_corners.json" }] },
    { "file": "foto01_card.png", "id": "c1d2…", "name": "foto01_card.png", "type": "image/png", "size": 5120331, "width": 1490, "height": 2081,
      "added": "2026-12-28T10:05:00.000Z", "parent": "8f43…",
      "tags": ["fire"],
      "made": { "app": "picker", "time": "2026-12-28T10:05:00.000Z", "key": "…", "card": 1, "version": 1, "record": { "quad": [] } } }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `format` | format of the backup, now 2. A newer one is refused |
| `version` | version of the app that saved it; missing if the app does not know its own |
| `saved` | time |
| `id` | the project: the SHA-256 of its first picture, also if that was removed |
| `name` | name of the first picture, for reading only |
| `star`, `group` | the star, and the group if it was chosen by hand: `new`, `progress` or `finished` |
| `tags` | names of the tags of the project; missing for none |
| `pictures` | the pictures |

### Pictures

| Field | Meaning |
| --- | --- |
| `file` | name in this folder. Only in the backup |
| `id` | SHA-256 of the file |
| `name`, `type`, `size`, `width`, `height` | of the file. When loading, size, width and height are taken from the picture itself |
| `added`, `opened` | time it was added, and last opened in an app |
| `parent` | `id` of the picture it was made from, or `null`. If that one was removed: the next one above it |
| `origin` | only then: `id` of the picture it was really made from |
| `note`, `previousNote` | the note, and the one before |
| `tags` | names of the tags of this picture alone; missing for none. In the browser they are called `ownTags`, and `tags` are those of the project, which each of its pictures has |
| `made` | how it was made; missing if it came from outside |
| `attached` | JSON of an app that was added for this picture: `app`, `record`, the name of the `file`, how it was matched (`match`), and whether the app has loaded it (`used`) |
| `annotations` | what the apps had saved in the browser: `app`, `file`, and for the picker the `card`. Only in the backup; the library reads it from the apps |

`made` holds:

| Field | Meaning |
| --- | --- |
| `app`, `time` | `picker`, `bleed`, `lineart` or `info`, and when |
| `key` | settings and annotations as text, to see whether they changed since |
| `kind` | which one, if an app makes several things from a picture |
| `label`, `about` | the text below the picture, and the settings in words |
| `card` | number of the card in its photo |
| `version` | number of this result: 1, 2, … It has nothing to do with the version of the app |
| `record` | what is needed to make it again: the points and the outline as in *Save: JSON* of the corner picker, or the [settings](#settings-of-print-bleed-and-line-art) of print bleed and line art. With its [`maker`](#maker). Missing in results kept before 0.15.0 |

Every field is checked when a backup is loaded, and one that is not valid is dropped.

### Maker

What made a picture is in `maker`, in `made.record` and in the JSON files that the apps save:

| Field | Meaning |
| --- | --- |
| `version`, `commit` | of the app, for reading |
| `output` | a number that is raised only when the same settings give another picture than before. The pages warn if it differs, not for every version. Card info has none |
| `where`, `models` | line art: computed in the `browser` or by the `backend`, and the models that were used, with the first 12 digits of the SHA-256 of their files |

## Settings of print bleed and line art

*Save: Settings* writes `<name>-bleed.json` or `<name>-lineart.json`, and a kept result has the same object as its `record`:

```json
{
  "app": "lineart",
  "maker": { "version": "0.15.0", "commit": "93d6a8a", "output": 1, "where": "browser", "models": { "edges": "b81f5787d21a" } },
  "name": "card.png", "sha256": "…", "size": [1490, 2081], "created": "2026-12-29T10:00:00.000Z",
  "settings": { "colors": 14, "detail_subject": 50 }
}
```

`name`, `sha256` and `size` are of the picture that the settings were used on. `settings` has every setting with its value, also those that were not changed, since a default may change later:

- **Print bleed:** the rows of its side panel ([settings.js](../src/web/bleed/settings.js)).
- **Line art:** the settings of all steps ([settings.js](../src/web/lineart/settings.js)), the `marks` and the frame (`window`: `null` for the full card, `"art"` for the art window, or left, top, right and bottom as shares of the card), and with a palette its `palette_name` and the `pens` that were ticked. For another picture, marks and a frame set by hand are left out.

Line art also has `view` beside `settings` since 0.25: the `mode` (`lineart` or `analysis`) and the shown picture of *Analysis* (`study`), and the picked colours (`picks`: place and `d`, the sampled area in px of the card, with the `hex` found there; `of` if it is from another picture than the card). They bring the page back as it was, but only for the same picture. If [guides](lineart.md#guides) were shown, it also has the `guides` (a list, in the order in which they were switched on) and how they are mirrored (`mirrors`: `x`, `y` or `both` by guide, only those that are); these also come back for another picture. Records without it are drawings.

What else is only on the screen (the view of a drawing, layers) is not in it. The corner picker saves the fields of its output in `output`: `resolution`, `width`, `margin`, `transparent`, `radius` (% of a standard card's), `bend` and `fill`.

## Presets

A preset is a set of settings with a name, for any picture. The window behind the sliders in an app (`R`) lists those of that app. The storage (`cs.presets`), `presets.json` in a backup and `<name>-preset.json` (*Save as file*) have the same format:

```json
{
  "format": 1,
  "defaults": [{ "id": "3f9a1c0b7d2e4a68", "app": "bleed", "version": "0.27.0", "values": { "settings": { "unit": "in", "all": 0.125, "method": "auto" }, "view": { "guides": ["cut", "safe"] } } }],
  "presets": [{
    "id": "…", "app": "bleed", "name": "Print shop", "description": "3 mm all around",
    "created": "2026-12-31T10:00:00.000Z", "updated": "2026-12-31T10:00:00.000Z",
    "maker": { "version": "0.27.0" }, "defaults": "3f9a1c0b7d2e4a68",
    "settings": { "unit": "mm", "all": 3, "method": "auto" }, "view": { "guides": ["cut"] }
  }]
}
```

- `settings` changes the result and has every value, as a default may change later. `view` is what is only shown. A preset has at least one of them; those of card info only have a `view`. The example leaves most settings out.
- `defaults` are the default values at the time of saving, to show what a preset changes. Presets with the same defaults share an entry; its `id` comes from the values, so it is the same in every browser. An entry goes with the last preset that uses it. If it is missing, the current defaults are used.
- `updated` is the time at which the values were last replaced (*Update with the current settings*). A new name or description leaves it, so that it says how old the settings are.
- Marks, a frame set by hand, picked colours, points, corrections and the permissions for other sites are never in a preset.
- A preset of line art has its palette inside, so that the file works alone.

The code: [lib/presets.js](../src/web/lib/presets.js) (list, format, merging) and [ui/presets.js](../src/web/ui/presets.js) (the window). Which settings an app has is in `presets.js` of its folder, for the corner picker in [settings.js](../src/web/picker/settings.js).

## Tags

A tag is a name on a project or on a single picture. Two names are the same tag if they differ only in upper and lower case, accents, or a space and a hyphen: *Full Art* and `full-art`. The search uses this short form, `#full-art`. A name has at most 40 characters and no `#` or comma; a project or a picture has at most 30 tags.

The pictures have only the names. Colour and description are in one list for the whole library, in `cs.tags` and in `tags.json`:

```json
{ "format": 1, "tags": [{ "name": "gift", "color": "#e5484d", "description": "To give away", "created": "2027-01-01T10:00:00.000Z" }] }
```

A tag that is not in this list still works: it has a colour that follows from its name, and no description. So `tags.json` can be left out of a backup, and a name can be added to a `project.json` by hand.

In the search, a picture counts as having its own tags, those of the pictures that it was made from, and those of the project. `#fire #holo` needs a picture with both. `-#gift` leaves out a project that has the tag anywhere. A new version of a result takes over the tags of the version before it.

The code: [lib/tags.js](../src/web/lib/tags.js) (names, search, suggestions, colours, storage), [lib/tag-words.js](../src/web/lib/tag-words.js) (the word list with colours and descriptions), [library/tags.js](../src/web/library/tags.js) (on the page) and [library/tag-window.js](../src/web/library/tag-window.js) (the window).

## `library.json`

`format`, `version` and `saved` as above, and `projects` with the `folder`, `name`, number of `pictures` and `id` of each. It is used only to say which projects are not there.

In **format 1** (versions 0.13 and 0.14) there was no `project.json`; `library.json` held all pictures in `items` (with `project`, `star` and `group` in each) and the files of the apps in `annotations`. Such backups can still be loaded.

The code: [backup.js](../src/web/lib/backup.js) (content), [zip.js](../src/web/lib/zip.js) (the ZIP file), [library.js](../src/web/lib/library.js) (storage and merging), [palettes.js](../src/web/lib/palettes.js) (own palettes and ticks), [setup.js](../src/web/detect/setup.js) (`models.json`).
