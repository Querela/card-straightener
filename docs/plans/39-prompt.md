# Prompt of plan 39

> Some library improvements:
> - When having a small workflow and deleting one of the branch roots (Image 1 attached), it folds everything flat (Image 2 attached). Loading a backup from (Image 1) it will not really reconstruct it and keep a flat structure (Image 3 attached). This could be intentional to not keep invalid references to removed images but maybe the hash from the existing can be used to check against the backup's information to reconstruct the branch structure?
> - Image 2 attached also shows the issue when the branch structure gets flattened due to removing a branch root. Here I think it would be good to have vertical separator lines to split what is its own workflow graph, so "card 1 -> lineart", "card2", "card3", "card4".
> - Image 3 attached: it would be nice to see the ancestors of a selected image. So when selecting an image, all other sibling branches not leading from the root to the selected image should be faded out. The descandants can all remain normal.
> - Image 4 attached: images in a branch should be aligned on the images' bottom edge and first text line. Image stack can go more upwards, and more text can extend downwards but the bottom edge of the images should be on one line for a more harmony
> - I would also like the image stack to be a bit different. It currently has only up to 3 layers with equal offsets: it should rather have decreasing offsets the more the layer is in the back. I would keep the current offset for the second image (layer) and for each subsequent image halved or by some other rate (logarithmic, same size). So 2 or 3 layers are clearly visible but at 5-6 layers it becomes indistinct because the last offset is 1 or less pixels so 6-7 layers do not need to be drawn. It would give a more realistic feeling of depth/amount of layers.
> - The library backup structure could maybe be a bit different for easier manual updating (even if not exactly encouraged). I would like to have the whole projects information in their own JSON/JSONL file, together with the images (which are already in their own folder in the ZIP) in a folder. The `library.json` could provide more of a list or pointer to the projects and not include all the details about points/parameters. This would make it easier to delete or merge together projects in backups. Single project image editing (adding/removing) is likely still easier to do via the UI.
>
> Plan 37: lineart and bleed settings should also be exportable in their apps in the "Save: ..." button. This would also allow to keep in the library. Restoring should be possible, too. Just visual settings like line-width or stuff like the layer visibility in the "picker" are not settings that belong in a backup, only those that need to be there to reproduce the same output image for a given input image.
>
> Is the library export format documented somewhere? I saw a `version: 1` field. If not already there, it would be good to store the application version in the backup. On restore it can check against the current runtime version and warn if incompatible or apps and code changed which would make reusing the saved setting produce potentially different images as a result. It might then also be useful to store the models used in some processes, too. They are kind of like parameters / environment settings.
>
> For the TODO: I checked sharing one/many picture(s) and picture + JSON, JSON alone (which warns about no picture found)
> With what type the JSON arrives I don't quite know. But sending via the file manager app works as intended.

The images: 1, a photo with four cards, the first with a line art; 2, the same after removing the photo, all in one flat row; 3, after loading the backup, the photo back but the row still flat; 4, a card with two versions, whose pictures stand at different heights.

Answers to questions: the original stands on the first row; warn only if the output of an app changed; a picture opened in the app that made it opens its source with its settings; work in the main directory.

Comment on the plan: restoring settings for results kept before 0.15.0 is not important and can be ignored.
