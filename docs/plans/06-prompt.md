# Prompt 06: measuring grid for the picker

From the session of plan 05, as a todo note (while looking at the new `edge_grid.jpg` debug image):

> As a todo note, this could also be something for the web app where we can overlay a grid over the image. Maybe with configurable resolution. Might also be coupled with the zoom level to add more subdivisions the more zoomed in you are to see and provide more acurate numbers. The mouse pointer might then also be able to measure either coordinate or using points the distance.

Then:

> Ok. Let's implement the measuring grid for the picker web app.

Answers to the planning questions:
- Grid orientation: photo axes (not card-aligned).
- The measuring tool shows: pointer coordinate, two-point distance, offset to the outline, copy as text.
- Measurements: view only (not saved).

During the work:

> The help popup can allow scrolling up/down, it should just not scroll to the side (horizontally). And it should start scrolled up, the overflow is on the bottom.
