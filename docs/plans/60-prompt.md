# Prompt of plan 60

> let's look at and fix some bugs mentioned in "Several, framed and covered cards" todos.
>
> Primarily the "candidates.overlap can miss an overlap".
> The first three bugs, too, if they fit and can be handled in one go.

Chosen when asked: the overlap fix, the foto08 trial and also the cut-off cards; in the main working directory.

Comments on the first version of the plan:

> Maybe also overlaying real cards (either most similar ones for custom cards or official cards that match the partial artwork) to guess the approximate card outline.
> Side-remark: I (the user) also find it difficult to annotate cards that are cut-off more than 30% and trying to place points for the missing sides which are currently required for annotations.
>
> This is maybe more for another future plan but my initial thoughts:
> - run rough card extraction -> run card detection to find the most likely card that matches it -> download (or from cache) the original card image (low-res might be enouhg) -> match the original card image against the photo to refine the outline using not just a known frame but known card
> - matching of half-occluded cards (top-bottom, left-right)
