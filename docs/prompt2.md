/plan 
I had some more thoughts thoughts, maybe create for each processing steps intermediate results. You could stitch them together so I can easily see where and what went wrong. And also see how it works.

Some additional intermediate steps that could be helpful, either in combination or alone:
- edge detection (black/white?)
- the corner detection (maybe as extension of the major straight lines from the edge detection)
- corner detection you already do using four-point quadrilateral
- the convex hull stuff
- maybe a depth map
- some classification of whether something is the background or a card (background is most likely around the card, there should always be some, except for official images (but those do not need reprocessing anyway))

And then some approach that might combine everything.

Afterwards, some heuristic of whether this really is the full card (is there something cut off). Is there still something extra (card stand, background).
Maybe also a detection of whether of the card layout:
- is it rotated somehow in 2D or 3D (assume most input images are photos taken)
- if edges are not straight, it is likely bent or distorted in some way (which might require some extra processing for perspective correction)

Some additional quality measurement for lighting.

For analysis, maybe keep the original coordinates, so for each approach/step, a debug image can be drawn using the original image (maybe as lines/points or flat semi-transparent areas). Everything can be stitched together in a grid. (a single row for one image or something). Debug measurements can also be included.

For now focus on the cards that are NOT `"official": true`. The official images can be used as guidelines how images should look (the variety of motives/content is still not high). Maybe you can also create a test script that uses the input images and distorts/rotates places them on random backgrounds. If it helps.

If the user evaluates some results, please also store them with feedback so you might refer to them later. It is likely helpful to compare results after changes.
