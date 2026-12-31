# Prompt of plan 50

> let's start with plan 50. "Named presets for the settings of the apps"
>
> - UI layout: It could be something like the "?" and "i" icons on the right. This feels like it would be an understandable place to put them? Unclear about icon (gear or pen+paper or open for suggestions and new drafts)
> - If managed using the "library", the "Save: ..." button should offer the possibility to download the presets on their own (aka a backup without projects?) or be a toggle option in the menu.
>
> I'm unsure what exactly should go in the preset, only parameters/settings for processing or also some visibility customizations (those in the side panel but not the menu bar)?
>
> I would definitely like some mockups before deciding how it would look like (in particular the list of settings) and where it integrates.
>
> Aside: we will start from main in the current working directory. Currently staged files will be committed when we are done with planning.

From four questions with text sketches, the user chose: an icon beside `?` and `i`, rows that unfold, the view as an option when saving, and an own backup entry with the presets always in the full backup.

On the first version of the plan:

> There should also be an Apply-variant that only applies the changed settings. Kind of like stacking partial settings on top of the current settings.
>
> Also with regards to view adjustments (what is shown in UI), so I can choose to apply only the processing settings, the view settings or both (default). (Since save current settings has no mode to only save the "Also what is shown" on its own?)
>
> For the delta-settings applying, it would be good to store the default settings for each version so we can compute what are the changes from the default if we only want to apply those instead of all settings (even unchanged) that are stored.

> Should palettes be their own type of file in a backup? (Besides baked-in palettes like "Ohuhu Kahuku 120")

> Question: not quite sure what exactly the difference is and what goes into what file. (`card-presets-<date>.json` and `presets.json`)

On the second:

> [picker's detection settings] Can we also include this here please.

> Or should we rather have some kind of "hidden" defaults presets for each version for which we store a new preset for. (So only store a version X defaults preset if we create a new preset at version X). This avoids duplicating defaults for multiple presets for the same app version.

On the third:

> [Card info has no settings that change a result] "Line width" as view settings (not output setting for results)?

> [optional models] This could also be information for the backup, its own file. So what models are currently enabled in all apps and which were downloaded. In a future plan, this could be something a Backup loading could process.
