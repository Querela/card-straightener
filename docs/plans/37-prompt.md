# Prompt of plan 37

> Looking at:
> - Hand a picture from one app to another, e.g. a straightened card from the picker to print bleed or line art. Several shared pictures and "Open with": see 19.
>
> And:
> - Several shared images as a queue in the picker (next/previous), instead of opening only the first.
> - The bleed page as a share target too. A manifest has one share_target, so either ask on arrival (picker or print bleed) or hand the image over from the picker ("Open in print bleed").
>
> How complicated would it be to have a workflow/staging page where shared/uploaded/processed images can live and the user can preview them with some metadata and then decide to forward them to an app for further processing. Would there need to be a number of images / total size limit?
>
> Currently, some work is already stored in the browser when user annotate stuff which is then restored on loading the same picture (hash). This could be a description of the project data: image + annotations (JSON stuff) + metadata (timestamps, notes, hierarchy to other files, processing steps).
>
> It could then theoretically also be used for a multi-share target and handover to the correct app. Also sharing an image and JSON/JSONL could automatically attach the JSON data (if it fits to the image) to the image as shared bundle for the app, and maybe preselect the app.
>
> If we decide to do this, the apps should always be usable on their own as they currently do (e.g., open image, load cached annotations, save image, annotations, other formats). I would also like to see mockups how to structure and design the staging/workflow/project-data UI.

Answers to questions:

- Layout: projects as rows. Storing: only on request. First version: JSON attached to pictures, backup file. Work on a branch in the main directory.
- Sharing, a combination: one image: ask which app to open it in (if it already has the shape of a card, say that the picker might not be necessary); one image with metadata: ask, but preselect the app that the metadata fits (maybe a coloured border); several: ask whether to add them to the library or cancel. One shared picture that is opened in an app is not stored.

Comments on the plan:

> It should work, I tested PNG + MHT/TXT and the Card Straightener PWA was offered. So JSON likely works, too. But currently not on its own, likely due to `image/*` filter? I'm not sure if the JSON is forwarded to the app if in combination with images or silently dropped, however, this we will need to test later.

> [Queue with previous / next in the apps] I likely don't want this and a more explicit, save the current one, return to library, open a new one. What would be good is a marked/favourited/wip area, so I can see which files are new (e.g., I shared 5 and worked on 3 already, so 2 are left in the queue and hint that they might want the user to process them).
