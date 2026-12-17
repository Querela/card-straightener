# Ideas

## Visual tool top select corners (and edges)

Goal: user selects corner(s) for perspective distorted shapes (and where corners are rounded but we want the "corners" (intersections) where the extension of the edges would form)

Idea: user can place points on the edges that connect and extend lines. where the lines cross in the corner areas, the user can hopefully correctly place the corner point from the horizontal + vertical help lines

Approach:
- user can place a point
  - where the cursor or point is, zoom in for exact placement or to move (correct) the placement of the point
- user can place another point
  - between two points (maybe the user can select which, or just the nearest) a line is placed that crosses both points but also extends outwards
- for a card shaped object, the user has to place at least 8 edge points (2 on each edge) - assuming there is no bending/bulging - to have help lines that correctly intersect in the corners
- if there is a bend/bulge of an edge, the user can place more points
  - preferably the help lines detect if they are on a straight (allows bends) line and only extend the lines from the outermost two points on the edge
    - maybe the user can pick and choose which lines get to extend
    - or the user can pick for each edge a new category/state, so all points belong to it, and points between different states do not form help/extension lines (only for intersection on corners)
  - line extend behaviour
    - may always be completely straight
    - may consider bends and infer the curve (a bit like bezier curves?)
- optionally, the user can also place points on the corner but they are either manually selected as corner points or detected by unnaturally high change of angles between each two consecutive points

Core ideas:
- two points nearest to each other form a line that crosses each point but extends outwards (infinitely)
- points may belong to different categories so they do not automatically form lines

Usability:
- point selection should allow an easy zoom-in feature so corrections and exact placement are possible
- "snap to grid" like functionality (toggleable) to select corner points
- "snap to line" if user follows (mouse drag or finger swip) along a line, the points will detect the edge and snap to it - user does not need to be 100% correct but provides the corridor in which the edge lies
  - points need to be spaced out a bit and middle points might be omitted if any three points lay on a line,beware for rounding errors which gradually follow a curve and which would not be accurate -> so keep all possible points but only "show" distinctive points that should be enough to clearly mark the line (maybe reduce the point set after th dragging/swiping is finished)
- this whole card straightening approach might be used as hints (if the user wants), kind of line ghost lines or by fading out the outside area

Implementation: webapp (javascript), real mobile phone app?

Uses: perspective correction based on corner points (or optionally edge points)

## Bleed border for printers

Status: implemented as `scripts/bleed.py` and `web/bleed.html`, see [bleed.md](../bleed.md). The image's own pixels are used through the inset (*Ignore edge*) and the sampled border band.

Background: some printing services need some safe area (where colors bleed outwards) since printing is not always exact and having margin for cutting is sometimes required

Goal: some script (and also an interactive web app) that for a given input image (pokemon cards primarily) adds a configurable bleed margin
  - configurable via pixels (`px`), points (`pt`, likely dependent on DPI) or percentage (`%`) as unit symbol for a given unit
  - by default uniform for all sides
  - might be configurable how much image context from the border is used (unsure)

Task:
- investigate what bleeding strategies exist and how they work
- create a cli tool to create a processed output image for a given input image and config params
  - maybe add a debug grid to show different parameter settings
- create a webapp to play around with the options and immediately see the differences

Examples:
- https://proxxied.com/app has an processing/output option
- ...?
