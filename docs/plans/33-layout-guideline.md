# Plan 33: the layout of the apps as a guideline

Status: done, not merged yet. Branch `plan/33-layout-guideline` from `main` (3edb8d2, version 0.9.1), in the main working directory.

## Progress

- [x] 0. Branch, plan stored
- [x] 1. Style guide: one *Layout* section
- [x] 2. `components.html`: section *Layout of an app*
- [x] 3. Tests
- [x] 4. Docs, outcome; ask how to merge

**Resume here:** nothing left but the merge.

## Context

The corner picker, print bleed and line art look and behave alike since plan 32, but what makes them alike is spread out: the style guide has a short table of areas and a paragraph on what every app has, the sizes and widths are only in the styles, and the component gallery shows the parts, not where they go. The phone layout is not described at all.

## Approach

Both places, each for what it does best. The style guide explains the layout and holds the rules; `components.html` shows it live. Every rule is written once, in the guide. No screenshots in the docs, because they become outdated.

1. **Style guide** ([ui-style-guide.md](../ui-style-guide.md)): *Layout* and *What every app has* become one section with the character of the apps, a numbered text sketch (wide and phone), all areas with place, size, content and rule, what happens at which width, where the apps differ on purpose, and how to start a new app.
2. **`components.html`**: a new first section *Layout of an app*. It shows a small, empty but working app made of the real components in two frames, wide and phone, with the same numbers as the sketch. It can be opened on its own and is the template to copy for a new app. Files: `src/web/gallery/layout.html` and `layout.js`. Local only, like the gallery.
3. **Tests**: the frames behave as described at both widths, every number of the legend is on the page, the toolbars of all apps keep the order of the guide, the build does not contain the page.

## Not included

Changes to the apps. Differences without a reason that turn up on the way are listed in the outcome. The version stays 0.9.1, because nothing changes for users.

## Verification

`run_tests.py`, `npm run check`, `e2e_gallery.py` (also with `slow_frames.py`), `e2e_pwa.py` on a fresh build, screenshots of the section and the page at 1280 px and phone width.

## Outcome

- **Style guide:** one [Layout](../ui-style-guide.md#layout) section with character, sketch (wide and phone), areas, order of the toolbar, widths, differences on purpose, and how to start a new app. *What every app has* went into it.
- **Gallery:** the first section of `components.html` shows [gallery/layout.html](../../src/web/gallery/layout.html) in two frames. It is a working app that puts a border around a picture: open, drop and paste, undo, a setting with reset, *Save:*, help, *About*, `Alt` hints. *Numbers: Off* shows it as a real app looks. Its stylesheet `layout.css` was not in the plan, but an app has one of its own, too.
- **Tests:** the areas and their numbers are the same in guide, gallery and page; all toolbars keep the order of the guide; both frames are checked in the browser, also with late frames; the build contains neither page.
- **Not shown in the example:** the step bar and the connection chip, as only some apps have them, and the grip of the floating panel, which belongs to the picker's code.

Differences without a clear reason, not changed here:

- The view has the key `V` in line art and `C` in print bleed, while `C` in line art is *Click*.
- Print bleed and line art write *Computing…* or *Drawing…* on the picture, the picker shows only the ring around the connection dot.
- On a phone a message covers the floating panel until it is gone.
