# Prompt 20: several cards in one photo

The request (the planning prompt; `examples/links.jsonl` had been extended with tags and `number` before):

> I did extend the example images and the metadata in @examples/links.jsonl  . The real world images now have tags, with a short description in the header of the `links.jsonl` file. Some images also don't have an `url` and `page` field if they are just photos. Where there are multiple cards (more than 70% visible) on the image, it contains a "multiple" tag and a `number` attribute with the number of targets to potentially extract.
>
> The pipeline and evaluation scripts might consider this additional information but it is not guaranteed or given in normal card-extraction mode (e.g., in the picker web app).
>
> ---
>
> The main focus should however be on the detection and potentially extract of multiple cards from images. With (a) how can be determined that there are multiple cards in the image (that might be extractable) and (b) how to extract them without loosing performance for single cards (main focus).
>
> The current pipeline and formats only supports a single "frame" to be detected. What would be a good extension mechanism? (adding a candidate number, a list of quads+points+...)
> Focus should primarily be single images. (It's the user's obligation to trim the image to the correct clip to guarantee best results)
> But an optional flag/parameter to specify that there are multiple cards (maybe how many) could allow to extract more than the primary candidate.
> If there is a detection of if there are multiple potential cards, it could be a warning to the end user for the card-extraction and also (if enabled) a multi-card extraction.
> If we remain at single card extraction, can we specify that we want a card in a specific location extracted, a specific candidate (e.g., not the primary) ...

Answers in the planning session:

- The picker is part of the plan (the card list in the hint, choosing the card for Hint/Adopt).
- Cards are numbered by rank: 1 = the primary card (what single mode extracts), then by score.
- Evaluation: the card count from `links.jsonl` now, per-card reference quads later.
- Work in the main working directory, on the branch `plan/20-multi-card`.

Comments on the first draft of the plan:

> - [Re: "Viewer: with the hint shown, the other cards are drawn as dashed outlines with a number badge at their centre"] This should maybe via popup to question the user if they want to see it. Or via a checkbox to show/hide other cards.
> - User must be able to force single card mode (maybe due to false positives, noise).
> - [Re: "similar size and orientation"] Sometimes, pages are bend and orientation might be different for neighbor cards. E.g., `examples/foto11.jpg`.

After writing and committing the plan, wait for the user before implementing.
