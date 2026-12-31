# Prompt of plan 53

The same prompt started plan 03 of the card data project.

> So, I have a few web scraping and downloading scripts intended for image recognition training and metadata enrichment (e.g., linking to other website, linkings sets across languages etc.). I would like to refactor all of them, so they are more reusable and combinable.
> They should (a) be useable here to provide image data for image recognition training, and (b) allow for various other metadata tasks like linking cards across languages, reprints, etc. and also adding reference links to various other webpage.
> Central to this should be TCGdex but it is incomplete and not 100% correct. Additionally, I have tcgmikmoe card, malie.io cards and also bulbapedia wiki information (metadata mostly).
>
> I would like to convert and harmonize all the various scripts, some are JavaScript, some Python etc.
> I'm not quite sure if I should create another module here as `src/downloader` or such or a complete separate project like `../downloaders/`. I tend to think its own project would be best with clearly defined structures so this project here can easily reuse the data, and maybe also trigger update runs.
> I want adapters for each webpage with maybe shared components for reusability.
> I'm not sure if a `scrapy` approach would be good or to just build it ourselves based on our already existing and working tools and scripts.
>
> One goal would be the mapping and grouping of related cards by different criteria. Some existing code here would likely help a lot, so that would be a reason to combine it here, another to make it separate would be to just focus on the downloading aspect.
>
> Existing downloaders etc.
> - `~/privat/pkmn/pokemon-tcg-collection/` (no AI session logs or memories, only read the following files/folders)
>   - download scripts in `scripts/`
>   - bulbapedia data in `src/model/data/*.json`, `src/model/tcg_sets.ts`
>   - tcgmikmoe data in `scripts/out/` (metadata only?), full data with images in `out/`
> - `~/privat/pkmn/cards-database-grouper/`
> - some stuff here in this project
>
> Related code (probably):
> - `lab/training/`
> - `data/collection` (the TCGdex metadata should best be integrated as a `git submodule`) and `data/txgmikmoe`
>
> I would also like to (re)use the existing coding style (UI, scripts) in the new module/repo, so it fits well together.
> We also have some `lab/...` code here that might or might not be better to put into the `src/...` structure somewhere (own modules, shared code, ...) when it is a more central part of the whole process? Unsure.
> Overall statistics about coverage/overlap etc. would also be a good goal.
>
> You may read the memories and session logs of the relevant projects. If unclear, ask.

Answers to the questions:

- **Location:** evolve the grouper.
- **tcg.mik.moe:** the user runs it, 10 s delay.
- **Bulbapedia:**
  > I can save pages by hand and also run javascript (like bookmarklets or dev tool scripts) to already prepare the data in an easier format. Saving the pages might help for developing/updating the existing scripts.
- **Branch:** merge plan 01 first, then work in the main directory.

On the first version of the plan, at the start of phase 2:

> Can you then pause here?
> I would like to add the new folder to this VSCode workspace but fear that it might interrupt the claude session if I do it now.
