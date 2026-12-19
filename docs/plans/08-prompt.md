# Prompt 08: measure modes and a status bar for the picker

The todo item under *06* in [todo.md](todo.md), given as the request:

> "Measure" button
>
> - toggle mode between:
>   - putting a single point on the image for simple coordinate measurement,
>   - 2 points for measuring distances (default selected),
>   - or N points for polygon (auto closed shape)
> - copy copies the points
>
> unsure about reseting for polygon, maybe here an optional clear functionality? On right click (delete last (or all?); cancel this delete action when moving the image using right click and drag) or as button in panel

Answers to the planning questions:
- Right click (released without dragging) in measure mode: remove the last point.
- A new polygon: only after clearing (no double click to finish).
- Mode UI: a split combo button (`Measure: Distance ▾`).
- Copy format: "Readable by default but maybe as split button with JSON only as another option".
- Touch stand-in for the right click: a panel button only (*Remove last*), no gesture.

Added when the plan was reviewed:

> Also include in this round of changes:
> - I would like a status bar on the bottom that gives hints like the ESC for clearing measure points, right click for deleting last

After the first build:

> I think it would be nice to include a Shift/Control key support for distance/polygon measurement mode that only allows the next point to be vertical/horizontal but not completely free. Unsure about the correct convention.
>
> I also noticed some flickering in default view (not related to measuring I believe). When having some edge guide points (not sure what their official name is), and then moving the mouse near them, the screen flickers. After some moving, I assume it has something to do with different modes because the mouse pointer changes, the status bar changes etc. When moving the mouse away from the point, it also flickers.
