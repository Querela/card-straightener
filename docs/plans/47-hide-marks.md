# Plan 47: an eye button that hides the mark tags in line art

Status: **done** (2026-12-30), see [Outcome](#outcome). Version 0.22.0. Small change in the main working directory, without a branch or a stored prompt.

## Context

In the line art page, a click marks an object as *Subject*, *Background* or *Removed*, and a tag stays at that place in every step. That shows where the marks are, but the tags cover part of the picture. They should be easy to hide.

The first idea was an entry in *View ▾*. After the user's comment ("Or should it be its own menu, like *Show ▾*?") it becomes **a control of its own: the eye button** that the picker and card info already have, with the same key `H`. Reasons:

- *View* chooses one of three pictures and jumps to step 6. Showing the tags is independent of that and applies to every step.
- Hiding and showing again takes one click or `H`, not two clicks through a menu.
- The shared menu component does not need a new kind of entry.
- Without `▾` for now, as the list would have a single entry. If line art gets more to hide, the button becomes the checklist of the other apps (`createCheckButton`), in the same place and with the same key.

Decisions by the user: a click that marks an object while the tags are hidden **shows them again**; work directly in the main directory, uncommitted. The plan was added here afterwards, on request.

## Behaviour

- The eye is beside the ruler, before *View*. Open eye: tags visible (default); struck-through eye, button highlighted: hidden. Its tooltip is "Hide the marks on the picture (H)" / "Show the marks on the picture (H)". It is disabled without a card, like *View*.
- Switching changes neither the shown step nor the layers, and draws nothing again. It is no step of *Undo*.
- Only the tags are hidden: the marks still count, and the side panel lists them under step 3, where they can be removed.
- Adding a mark by a click switches the tags on again. If the click adds none (*Click: Off*, model dialog dismissed), they stay hidden.
- The choice is kept for the next visit, like the view.

## Changes

1. **[src/web/lineart.html](../../src/web/lineart.html)**: a `toolbar__button toolbar__button--icon` with `data-action="marks-toggle"` after the ruler button.
2. **[src/web/lineart/app.js](../../src/web/lineart/app.js)**
   - Fill the button with the shared `EYE_ICONS` from [src/web/ui/icons.js](../../src/web/ui/icons.js); the pressed look comes from the existing toolbar styles.
   - State `marksShown = true`, read from and written to `localStorage` in `remember()`.
   - `ACTIONS['marks-toggle']`, and `H` in `KEYS`, which also gives the key hint on `Alt`.
   - `render()`: the state, tooltip and `disabled` of the button, and `hidden` on `[data-role="marks"]`.
   - `addMark()`: switch it on right before `setMarks`.
   - Help: a sentence at *Click*, and `H` in the list of keys. `marksShown` in `CS.lineart` for the test.
3. **Docs**: [docs/lineart.md](../lineart.md) (*Clicks on the picture*); [docs/ui-style-guide.md](../ui-style-guide.md): control table (a single thing to hide: the eye without `▾`), one feedback row, date and version.
4. **Version** 0.21.1 → 0.22.0 (feature): `pyproject.toml`, `src/card_straightener/__init__.py`, `uv.lock` and `lab/training/uv.lock`, then `uv sync`.

## Tests

[tests/e2e/e2e_lineart.py](../../tests/e2e/e2e_lineart.py), waiting for conditions, no fixed sleeps:

- Without a model: the button and `H` switch the state, it is stored and comes back at the next visit, step and view stay, nothing is drawn again.
- In the block with the marks (needs the model `click`): hidden → the tag is not visible, the mark is still in the settings; another click on the picture → two marks, and the tags are visible.
- The existing check that the toolbar fits at 1280 px covers the additional button.

## Verification

1. While working: `uv run scripts/run_tests.py --since HEAD`
2. In the browser: `uv run --group e2e scripts/run_tests.py e2e_lineart`, and screenshots with and without tags at 1280 px and phone width.
3. Before finishing: `uv run scripts/run_tests.py`

The regression check of the detection is not needed, as the pipeline does not change.

## Outcome

Built as planned; no shared component had to change. The browser test also covers that the tags stay hidden at the next visit.
