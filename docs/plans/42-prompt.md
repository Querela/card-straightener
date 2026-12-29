# Prompt of plan 42

> in the case of `image24.webp` there the second/left card is hidden behind the primary card on the right. Placing the edge points for the right side is almost impossible due to the side being completely blocked. In the image, there is no distortion just rotation most likely.
>
> Can we do some mockups of ways to support the placement of points?
> - I can imagine some snapping mechanism when the top/bottom/left side is done, to (a) hint at the line where the points will likely be placed based on card dimensions, maybe with snapping if requested
> - showing angles for the corners, so placing or moving points will show how the corner changes (corner should often be 90°)
> - some support element placement? e.g. lines/points like for measurement but with the option to "persist" them so that placing any kind of edge/guide/... point can make use of them by angle/distance/normals - the lines/points could be pinned/unpinned; multiple ones should be possible; maybe also placing them with a static distance/angle and only allowing modifications from the other (if distance then only modify angle around the first point)
> - copying one side and moving a point group together to another side
> - showing if two sides of a card are parallel or how they diverge. Unsure how exactly, maybe a help lines through the points of the currently to be edited line that are parallel to the other side (a bit like the SVG icon), so users can see for both points on the line how the angle is
>
> All those support tools should be kind of like the measurement tools, so only valid while editing but not persisted.

Answers to questions: an interactive page rather than static pictures; published as a private page, with the source in `lab/`; work in the main working directory.
