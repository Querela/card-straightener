# Plan 23 — prompt

> So, I added some more annotations for the new `foto*jpg` examples. I noticed some issues with the automatic card detection via the python bridge, so the new edge points can be used to evaluate the current performance and hopefully improve it.

During the evaluation (before the plan):

> `foto06.jpg` might be a special case as the corners are not rounded.

After the evaluation and the suggested plan (per-card benchmark with candidate recall; get the card's outline into the candidates; prefer the card over its container; stands and pockets):

> Yes please. Work in the main working directory. Note I also squash merge the multi-card plan branch. So create a new plan branch for plan 23.
