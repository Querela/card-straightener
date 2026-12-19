# Prompt 09: curved edges in the picker

The two todo items under *02* in [todo.md](todo.md), given as the request:

> - Curved edges: a quadratic fit per edge for display and de-bending, but straight end segments for the corners. Export a bend to `warp.Bend`. The outline guides of `Adopt: outline` ([04-outline.md](04-outline.md), [../outline.md](../outline.md)) are the input this needs: bend guides are the key points of each side's bend profile, so `outline.fit_profile` / `rebuild` turn them back into a `Bend` (to port to JS). Still missing: the fit in the browser, its display, and the output warp with it (next item).
> - Output warp with a bend in the browser: port `warp.output_maps` with `Bend` (Coons blend, then the inverse homography) to JS, recommended, since it is small and the picker already warps with a homography.

Answers to the planning questions:
- Bend source: adopted bend guides plus the user's own (an edge point's menu gets *Use as bend guide*), so it also works without the bridge.
- Output: de-bent automatically when there is a bend, with a *Straighten bends* checkbox to turn it off; the mini preview follows it.
- Also in this round: the fitted curve display, the bend in the JSON export, the arc guides' radius for the output corners, and a Python parity fixture for the JS port.

Added when the plan was reviewed:

> Yes, use auto mode but also first store the plan. Due to usage limits, we might not finish the work this week, so we should account for it.
