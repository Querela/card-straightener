# Prompt 07: occlusion mask

From the spontaneous ideas in [todo.md](todo.md):

> integrate some occlusion detection and create a masking layer as debug/detection output for the python pipeline. It should be similar to the "fit" layer mask. A masking layer that has areas to show everything that covers any part of the cards like fingers/stands/...
>
> The depth map would likely help a lot but it might also work without.
> Could be an extra CLI flag to enable this output. Might also be useful in the debug grid.
>
> Examples in the cards:
> - `image01.jpg` has clear acrylic stands at the bottom (only covers a bit of the bottom border
> - `image15.jpg` has a finger both in the bottom left and top right corner
> - `image04.jpg` has 3d printed card stander over the bottom of the card, masks even some of the card art and text
> - `image13.jpg` has also some kind of acrylic/plastic stander at the bottom, a tiny bit over the border and reaching the card art (left one slightly covers the rarity stars)
> - `image14.jpg` also a clear plastic stander
> Note that `image25.jpg` is a different case as corners are simply cut off from the image (extend beyond the photo), so it is not an occlusion.
>
> For the integration in the picker web app, it would be good to put it below the "fit" layer if this mask is available.
>
> Side note: assuming the layers in the picker web app are drawn in the order they are presented in the "Layers" panel, it would make more sense to show "depth" before the final "fit" layer

During the work:

> I'm not sure if we just add some assumption, e.g., the occlusion always extends out of the card shape and is never limited to it.

> This seems like a good idea [segment the occluder just outside the outline]. I won't want to limit it and say the occluder will always extend to the photo edges but it is likely. But the occlusion detection must also work if that is not the case. E.g. another card overlaying it or something small like a coin. We don't quite have an example for the latter.

> Note that glares are not an occlusion as I would understand it. But having a glare or bad lighting map might be nice, too. Could be some kind of quality measurement of the card image itself. It probably won't and should't (?) be part of the card detection. I feel the card detection works quite well as is currently.

> For the synthethic test cards. Maybe some irregular shapes would also make sense to get stronger examples? Only a suggestion and might not be necessary at the moment.

> Yeah, "fully-inside coins won't be detected" wasn't what I meant. More like a coin that lays halfway on the card. Detection of fully inside might be too difficult and generate too many false positives, even if it would be nice. But we don't have images at the moment, so it is more a todo/for-later thing.

> If it gets too complex, also document your approach the same way as `docs/outline.md`.

> I think the occlusion layer could be after the fit layer in the picker web app since the detection is done, right? The occlusion is diagnostics and would be better as some "quality" measure on top of the final fit.

Also during the work (not about occlusion): new official scans `2M6P_*` were added to `examples/` (30th-anniversary stamp; a connected-art card, a BREAK card rotated by 90°, an e-reader-like card with wide borders), to be run through the pipeline and evaluated.

## Extension 07b: edge crossings

> I feel like this is not quite enough. What are other approaches used elsewhere that are not computationally expensive? Are there models we could use? Similar to depth which kind of works.
>
> I also feel like edge detection could be helpful. I noticed for `image01.jpg` that the stands cross the card edge at an angle. The clear stands also form a visible shape as their own objects. Maybe this could be used to distinguish them compared to colors/hues/... I believe your finger detection kind of works similar but on color.
> So maybe the current edge detection or some other edge detection, or with more postprocessing to clean it up, might work? Using the final card fit outline as given, find all shapes from the edge detection that cross it an some unnatural angle?

> With edge (detection) I mean colour Canny or similar approaches, not the card edge.

(With a screenshot of image01's edges layer over the fit layer: the stand's feet as curved Canny lines crossing the bottom edge.)

Decision: classical edges first; models go to `todo.md` with notes.

> Maybe restricting to only card space is also a limitation? Extending it from the perspective corrected photo to see the occluding shapes better?

## Extension 07c: models

> I think it would be beneficial to at least also investigate the (lightweight) model approaches. Not sure if I want to integrate it just yet in the pipeline but if it brings substantical quality/coverage improvements, then yes.

During the investigation:

> Maybe also adjust the keep rules then if the edge detectors look good but the rules are the bottlenect. I also can take a slight performance hit (optimizing later is okay) for an optional component. Promptable segmenter feels a bit sketchy (are they reliable?) and should only really be considered if they work well above the others. But give your verdict when you are done and we can decide.

After the verdict (segmenters not reliable alone; the keep rule is the bottleneck; loosened keep rule plus an optional TEED filter recommended):

> [Segmenters as refiners of found regions:] Maybe test that.
>
> [Loosened keep rule plus optional TEED filter:] Sounds good. Start implementing.
>
> You can also switch from the original approach if models alone work better. I also thought about it a bit, and maybe an assemble of approaches + final decision could work? Overall, I thinkg precision should count most, when undecided, maybe for higher recall, color potential occlusions differently in the mask (or grey)?

