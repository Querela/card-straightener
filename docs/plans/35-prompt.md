# Prompt of plan 35

> Edit mode for the boxes (idea of 2026-12-27) (in "info" webapp): move a box and drag its sides and corners, on the art window first (then Save: Art window uses it), then on every other entry; reset one or all. Changed boxes are marked, and are in the saved JSON. The page needs undo and redo for it (the shared buttons exist) and a clear switch between looking and editing, as a click now shows one entry alone. Corrected boxes could also be collected as test data for the recognition.

Answers to questions: an *Edit* button; test data via the backend; any missing entry can be added; work in the main directory.

Comments on the first version of the plan:

> [a side or corner resizes it] Maybe we can Shift/Ctrl to use change how resizing works (similar in other editing programs). So Shift might snap to horizontal/vertical only (similar to "picker"'s Measurement stuff), while Ctrl might mirror the resizing on the other side (on the sides it just extends both sides of the frame, on corner it extends everywhere?

> [Marking a recognised box as wrong altogether (nothing is printed there)] Could be done by just deleting a box

> [confirming that all boxes of a card are right] Is implicit if I save as feedback? (Could still be missing boxes but the saved boxes are likely right.)

After the first use:

> Question: is the rarity symbol not an box option? And is it not even being detected?

> It should be finding it automatically. Which then also makes it an option for editing. Let's work on this here. Another suggestion for the editing: Can we add a preview of the box content in the top left, similar to the "picker"'s "Aid: Preview"?

> A bug, I think. When I save some changed boxes (see `info-boxes.jsonl`), on reload they are being restored. If I however click "Reset All" in the UI, then reloading does not restore the annotations from `info-boxes.jsonl` - it might just take them from the browser cache? Even if the correctly edited boxes are available in the backend.

> You can also download some higher res images for the difficult rarity symbols.
