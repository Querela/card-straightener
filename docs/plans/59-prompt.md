# Prompt of plan 59

> Check an outline with the known layouts and icons of "info". (todo)
>
> We did spend a bit of time extracting and building cutouts of different cards. (`lab/` stuff as well as for "info")
> It would be great if this could also help the card detection and extraction and produce better straightened cards that in turn work then better with the "info" webapp/CLI-tool.
>
> It should not add too much more processing time preferably and/or could be optional.
> It should also maybe detect (early?) if it is a custom card and then not completely fail the original card extraction.
> I'm also not sure if it can support cutoff images (e.g., miror examples or one of the example pictures) and "kind of" provide potential edge completion if it's minor (bonus goal, should then also be a debug output).
>
> Overall, the "extract"/"picker" should only get better, not worse.
>
> It would also be good to have this then as a debug output in the grid images and a layer in the webapp. E.g., the structures/elements where they match/overlap. IoU?

From four questions, the user chose: on by default if the tests pass; the outline of a cut-off card completed, with an optional fill; a hint for custom cards if the model is there; work in the main working directory.

Comments on the first version of the plan:

> [Re: "Otherwise it stays optional"] If it is (auto) enabled, it should not hard fail if the model or data files about known card designs are missing and just add a warning (maybe with instructions on how to make it work, similar to depth-model).

> [Re: "Icons are no help for choosing"] Maybe besides border, the structural elements (TRAINER/ENERGY bars) etc. could also help.
