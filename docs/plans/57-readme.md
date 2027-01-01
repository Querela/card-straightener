# Plan 57: A short README

**Status:** done on 2027-01-01, on the branch `plan/57-readme`, version 0.31.1. See [Outcome](#outcome).

## Context

The [README](../../README.md) has 10,756 words. 4,882 of them describe the corner picker, much of it also in the app's help and partly outdated. An agent reads all of that before it finds a command, and a person does not find the start. The README should say what the project is, give an overview, and lead to the right page. Also an entry in `docs/plans/todo-new-and-unsorted.md`.

**Decisions by the user:** details go to separate docs (a collapsed block still costs an agent its full length); the picker text is shortened into `docs/webapp.md`; plan references go from the README and `docs/*.md`, not from code comments or `docs/plans/`; start from `main` (has plan 56, `21cdfb2`) in the main folder.

**Goal:** README of 1,300 to 1,800 words. No fact is lost that is not written elsewhere.

## Progress

- [x] 0. Plan stored
- [x] 1. Detail pages
- [x] 2. README
- [x] 3. Plan references, links
- [x] 4. Checks

## The new README

| Section | Content |
| --- | --- |
| Intro | What it is: a Python command line tool, and web apps that can be installed (PWA). For whom: people who photograph, print, draw or catalogue cards. What goes in and comes out. Runs on the own device; unofficial fan project. Link to the website |
| › Documentation | Table "I want to know … → page", grouped: use, how it works, data and models, development, plans |
| Quick start | Website; `uv run card-straightener extract …`; `webapp`; optional models in one line with a link |
| Commands and scripts | Table of all commands incl. `info` (missing today), one short line each, with a link to their details. Scripts as a collapsed table, one line each |
| Command line and web apps | Table: what each can do, where it computes (Python, backend, in the browser with Pyodide), what works offline, what they exchange (picker JSON ↔ `extract --picks`, settings as JSON, annotations). When to use which |
| Data, models and workflows | 5 to 8 lines: small data files in the package, optional models, `lab/` makes them from `card-data`; links to [modules.md](../modules.md), [lab/training](../../lab/training/README.md), [publishing-models.md](../publishing-models.md) |
| Development | Subsections: setup; conventions (the two agreed rules in two lines, links to the style guides); tests and lint (4 commands); build (3 commands) |
| Evaluation | What is measured with which file and script (table), the loop after a pipeline change |
| Project layout | About 12 lines, top folders only. Related: [card-data](../modules.md) (needed only by `lab/`, not to use the tools) |

Warnings are not a section of their own: one sentence under *Commands*, the list in `docs/cli.md`.

## Where the rest goes

| Today in the README | New place |
| --- | --- |
| Options of `extract`, several cards, `--picks` / `--compare` / `--results`, options of `bleed`, examples of `info` and `lineart`, warnings, model downloads | **`docs/cli.md`** (new). Bullets cut to what `--help` does not say; details that [bleed.md](../bleed.md), [lineart.md](../lineart.md) and [card-info.md](../card-info.md) already have are only linked |
| Corner picker, static mode, backend, detection in the browser, installing and sharing, QR code, reverse proxy, presets, measuring, library in use | **`docs/webapp.md`** (new, at most about 2,000 words). First what all apps share (where it computes, offline, presets, **measuring and keys with the reason for them**, saving and continuing), then a short part per app |
| Web development, OpenCV wheel, CI and Pages, tests of the web apps, files for tracking quality, detailed folder list of `src/web/` | **`docs/development.md`** (new) |
| Code conventions | [code-style-guide.md](../code-style-guide.md), as its first section *Agreed rules*, unchanged in meaning; the note there that the README holds the exception is turned around |

**Rule for the picker text:** each statement is compared with the help dialogs (`src/web/picker/ui.js`) and the code. In the help or obvious in the app: dropped. Kept: difference to `extract` (width, resampling, transparency), JSON fields and their order, what is saved where, what needs the backend, limits, the reason behind unusual behaviour. Wrong: corrected, and listed in the outcome. If something important is missing in the help, it is noted in the outcome, not changed here.

## Steps

**0.** Branch `plan/57-readme` from `main`; `docs/plans/57-readme.md`, `57-prompt.md`, row in `docs/plans/README.md`. First commit. The user's files that are not committed stay out.

**1.** Write the three pages and the section in the style guide, from the README and checked against `--help`, the help dialogs and the code. Every sentence of the README gets one of: moved, already elsewhere, in the help, outdated. Commit.

**2.** Write the README anew. Commit.

**3.** References and links:
  - About 18 lines in `docs/*.md` (approach, ablation, bleed, outline, porting, occlusion, library, lineart-methods …): "since plan 23", "(plan 27)" are removed. A link stays where the plan holds reasons or measurements found nowhere else, e.g. the comparisons in `lineart-methods.md` and the design of the library.
  - The convention for unused code keeps "with the date and the context (plan, issue, experiment)", as it is about code comments.
  - Links to moved sections: [CLAUDE.md](../../CLAUDE.md) (code conventions), `docs/bleed.md`, `docs/library.md`, `docs/extraction-methods.md`, `docs/code-style-guide.md`. In CLAUDE.md also a line on where the details are.
  - New rule in the code style guide, *Docs change with the code*: options go to `docs/cli.md`, app behaviour to the help and `docs/webapp.md`; the README stays an overview and names no plans.

**4.** Checks, outcome in the plan. No new version, as only documentation changes (rule of the style guide). (Later 0.31.1, as help texts and descriptions changed too.)

## Verification

- A small script in the scratchpad: every relative link and `#anchor` in `README.md`, `CLAUDE.md` and `docs/*.md` leads somewhere; every command of `card-straightener --help` and every `scripts/*.py` is in the README; every option named in `cli.md` exists in `--help`; no `plan NN` in the README; word counts.
- All commands of the quick start and the development section run once (without downloads and deploys).
- A fresh agent gets only the README and answers questions such as "how do I render a picked outline?", "what do I run after a pipeline change?", "where is the format of the backup?". It should find the right page with one link.
- `uv run scripts/run_tests.py` (lint and tests that read files of the project).
- By eye: the README rendered, with the collapsed table and narrow tables.

Not in this plan: the other entries of the to-do list (Colab, linting rules for prose, documentation of the UI principles), texts in the apps, shortening the other docs.

## Outcome

README from 10,756 to about 1,700 words; `cli.md` 1,760, `webapp.md` 2,020, `development.md` 1,130. The old text is `git show 21cdfb2:README.md`.

**Checked** by a script (links, anchors, commands, options), by running the commands of the quick start, `--picks` and `--compare`, and by two fresh agents. One had only the README and its links and answered all ten questions; the other compared the new pages with the code and the old README.

**Wrong in the old README, now corrected:**

- Outlines in `regression.jsonl` have 60 points, not 84 (also in `approach.md`).
- CI runs the browser checks of every page, not only of the picker and print bleed.
- Card info can also load pictures from malie.io, not only from TCGdex.
- The command `info` was missing in the table.
- The command for a reverse proxy put `--host 0.0.0.0` first, which leaves the backend reachable past the login of the proxy.

**Outdated texts in the code.** The first two were corrected afterwards, on request of the user:

- Help of the corner picker, *Share*: says that a shared photo opens there and that of several the first one opens. Since the library exists, the home screen sends shared pictures to the library page, which asks.
- `card-straightener webapp --help`: "The start page forwards to the corner picker". It is the home screen.
- The table in the docstring of `analysis.py` lacks five notes that `pipeline.py` adds.
