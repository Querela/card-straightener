# Prompt of plan 27

The section of [todo.md](todo.md) selected by the user:

> ## Debug images and layers for the steps that have none (likely the next task)
> 
> Found on 2026-12-23 (after plan 21's `cards.jpg` and *cards* layer). The photo-space steps are covered (signals, candidates, cards, refinement, fit, occlusion); the steps that adjust the outline on the rectified card mostly leave a warning and numbers in the metrics tile. Their intermediate data is not kept on the `Result`, so each needs a record first (as `mask_rounds` for the masked pass). Order by value:
> 
> - **Border snap** (`border_snap`): the edge profiles across each side, the estimated border width and the proposed / applied moves (pipeline steps 1–4 of the snap). Today only the warning and the old line's offset in the *refined* layer; it changes the outline and is the hardest to follow.
> - **Level / content align** (`level`, `content_align`, `analysis.content_skew`): the detected inner lines on the rectified card with their angles, the skew of top and bottom, the rotation applied. Today only "inner lines N: skew ±x°" in the metrics tile.
> - **Candidate decisions**: completion (`+complete:<side>`: the hidden side placed by the card ratio, with the quad it came from), `promote_outer` (the inner candidate and the outer one that replaced it), `prefer_single_card` (the pair rectangle and the card chosen from it) and `prefer_inner_card` (plan 23: the frame and the card inside it that replaced it; `terms["demoted"]`). Today only the source names in the candidates legend.
> - **Corner anchor** (`corner_anchor`): the side end before and after the move onto the rounded corner, with the corner evidence. Today only "TL … shift" text in the rectified tile.
> - **Glare and lighting**: the clipped-highlight mask behind `glare_frac` (cheap).
> - Not worth a picture: the flat check and the pose (a yes/no and a few numbers).
> - Design question for the picker (ask the user): steps 1–4 work on the rectified card, the picker's layers lie over the photo. Either map the drawings back onto the photo (a layer like the others), or add card-space layers to the Output / Edges tabs.

Answers to the questions while planning: all five steps; the picker's drawings mapped onto the photo (ordinary layers); `--debug` writes an own file `steps.jpg`; main working directory; the new layers grouped (a new group *Adjustments*).
