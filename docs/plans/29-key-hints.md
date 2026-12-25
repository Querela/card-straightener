# Plan 29: show the keys on the buttons (`Alt`)

Prompt: [29-prompt.md](29-prompt.md). Status: **done** (version 0.6.0). Branch: `plan/29-key-hints` from `main`, main working directory.

## Progress

- [x] 0. Branch; plan stored
- [x] 1. Mockup on a snapshot of the real picker; the user decided to build it, with keys for more buttons
- [x] 2. The overlay and the new keys; tests in Chromium and Firefox
- [x] 3. Help, style guide, README, version, outcome; the user merges

**Resume here:** nothing left but the merge.

## Context

The picker's keys work without a modifier, but they are visible only in tooltips (one at a time) and in the help. In Microsoft Word a tap on `Alt` shows them on the buttons. The same would help to learn the keys where they are used. The user is not sure they would use it much, so only a mockup is made at first.

## Design

- A tap on `Alt` (down and up, with nothing in between) shows a key cap on every visible, enabled button that has a key. The next key (which also does its normal job), a click, `Esc`, a second tap or leaving the window removes them.
- Not a tap: `Alt+Tab`, `Alt` with a mouse button or another key, `AltGr` (also reported as `Ctrl+Alt`).
- The key caps lie in a layer above the page, so nothing moves. No key mode is needed.
- Ignored in input fields and dialogs, like all keys.

## Decisions after the mockup

The mockup (private page: https://claude.ai/artifact/5oaqqKy3yCM3sDr4UABn14) showed that the bottom edge of the button is the better place for a key cap (on the corner it covers the `▾`), and that undo and redo need one shared key cap (`Ctrl+Z / Y`), as two overlap.

The keys were compared with Photoshop, GIMP, Krita, Inkscape, Figma and Lightroom (mostly through third-party lists, as the official pages of Adobe and Inkscape refuse automated requests). The existing keys stay. New ones:

| Button | Key | Reason |
| --- | --- | --- |
| *Open…* | `Ctrl+O` | standard |
| *Save* | `Ctrl+S` | standard, and it replaces the browser's own "save page" dialog |
| *Detect* | `D` | first letter |
| *Hint* | `N` | `H` is taken; no strong convention against it |
| *Adopt* | `T` | "take over", as `A` and `D` are taken |
| *Image edges* | `E` | first letter |

No key: *Annotate* (writes data), *Clear* (removes everything), and the side panel tabs (`5`–`8` would look like a continuation of the edges `1`–`4`).

Also found: the key handler ignored `Alt`, so `Alt+L` did the same as `L`. Keys with `Alt` now do nothing in the picker.

## Outcome

- `src/web/picker/keyhints.js` holds the list of buttons and keys, the key hints, and the lookup of the button that a key clicks. The new keys click the button itself, so they do the same as the mouse, including the questions before a download.
- Shown are only buttons that can be clicked at that moment: disabled, hidden, scrolled out and covered ones are left out. While the measuring panel is hidden, its ruler button shows `G M`.
- `Ctrl+O` and `Ctrl+S` also work while typing in a field, e.g. right after changing the card width; the typed value is applied first. `Ctrl+S` without an outline shows a message instead of the browser's dialog.
- `Esc` first removes only the hints. `D` does nothing while the detection runs on the backend, as *Detect* is hidden then.
- New e2e section `keys` (24 checks per browser): Chromium, and Firefox if it is installed (`uv run --group e2e playwright install firefox`; CI has only Chromium).

Tried by the user in Firefox on Windows: works well enough. Chrome and Edge on Windows are not tried; there, too, a tap on `Alt` normally moves the focus to the browser's menu, which the page cancels.
