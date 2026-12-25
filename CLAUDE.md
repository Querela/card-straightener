# Card Straightener

Python pipeline (`src/card_straightener/`) and web apps (`src/web/`) that turn photos of trading cards into flat scans. Overview, commands and layout: [README.md](README.md). How the detection works: [docs/approach.md](docs/approach.md).

## Conventions

Follow the [code conventions in the README](README.md#code-conventions): documented steps in long or complicated functions, and no unused code without a note. These are agreed rules, not suggestions.

## Style guides

- Before changing the interface, read [docs/ui-style-guide.md](docs/ui-style-guide.md).
- Before larger code changes, read [docs/code-style-guide.md](docs/code-style-guide.md).

The style guides are defaults, not limits: deviate when there is a reason, and say so. The user's current request takes precedence. If a change or new feedback alters a convention, update the guide in the same change, including its date and the feedback table. Do not add an entry for every small remark.

## Checks

```bash
# lint, Python tests, web tests, list of unused code
uv run scripts/run_tests.py
# types of the web code
npm run check
# picker in the browser, after changes to its interface (without --synthetic: with the example photos)
uv run --group e2e tests/e2e/e2e_picker.py --synthetic --skip-reconnect
# confirmed detection results, after changes to the pipeline (about 2 min)
uv run scripts/regression.py check
```

The last one needs the example photos, which are not in git.
