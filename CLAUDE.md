# Card Straightener

Python pipeline (`src/card_straightener/`) and web apps (`src/web/`) that turn photos of trading cards into flat scans. Overview, commands, layout and a table of all docs: [README.md](README.md). Details: [docs/cli.md](docs/cli.md) (options, warnings), [docs/webapp.md](docs/webapp.md) (apps, backend, file formats), [docs/development.md](docs/development.md) (build, CI, evaluation files), [docs/modules.md](docs/modules.md) (what depends on what). How the detection works: [docs/approach.md](docs/approach.md).

## Conventions

Follow the [agreed rules](docs/code-style-guide.md#agreed-rules): documented steps in long or complicated functions, and no unused code without a note. These are agreed rules, not suggestions.

## Style guides

- Before changing the interface, read [docs/ui-style-guide.md](docs/ui-style-guide.md).
- Before larger code changes, read [docs/code-style-guide.md](docs/code-style-guide.md).

The style guides are defaults, not limits: deviate when there is a reason, and say so. The user's current request takes precedence. If a change or new feedback alters a convention, update the guide in the same change, including its date and the feedback table. Do not add an entry for every small remark.

## Checks

```bash
# while working: only what the changes since the last commit can affect (--changed: since main)
uv run scripts/run_tests.py --since HEAD
# before finishing: lint, Python tests, web tests, types, list of unused code
uv run scripts/run_tests.py
# picker in the browser, after changes to its interface (without --synthetic: with the example photos)
uv run --group e2e tests/e2e/e2e_picker.py --synthetic --skip-reconnect
# confirmed detection results, after changes to the pipeline (about 2 min)
uv run scripts/regression.py check
```

The last one needs the example photos, which are not in git.

`run_tests.py` runs the parts side by side and looks at the free memory and at other programs, so do not start several pytest processes by hand. Browser checks by name (`uv run --group e2e scripts/run_tests.py e2e_library`), or all that fit the changes with `--changed --browser`. Exit code 75 means that parts were not run for lack of memory: look at what uses the memory (`ps -eo pid,etime,rss,args --sort=-rss | head`) and ask the user whether something can be stopped, then `--resume`. Do not wait longer than the 5 minutes of the default (at most 10), unless it is known that memory gets free by itself, such as at the end of a training. The result of each part is in `out/tests/last-run.json`, its output beside it. If it says that `tests/resources.json` is outdated, measure those parts again when the computer is quiet.
