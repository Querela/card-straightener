# Prompts of plan 43

> So, in `examples_miror/` are some photos from the Miror Android app, a Pokemon card scanner.
> - `examples_miror/miror_cards.csv` is a CSV with index to minimal metadata. It should for most of the cards contain the set-code + card number, for TCGdex.
>
> The images can likely also be used to test extraction ("picker", "extract"), detection ("info"). However, they are already quite closely cropped but not perfectly. The metadata also includes language codes.

> Well, most are also in sleeves, so have glares. Some have stickers on them...

After a trial run and the proposal of four steps (test script, annotations, better outlines on tight crops, a more tolerant `info`):

> yes, let's do this. Tight crops are not the primary use-case, so normal pictures are more important but being able to use `extract` to refine the Miror crops would be nice.
> As for info, I likely want to only input straightened images, so extract running first, even if automated.
> What would be interesting would be improving `extract` with the found borders and other features from the `info` tool. It should however also work without if there are custom or painted cards. So might be a flag to enable if I know it's only official cards.

Answers to questions: the annotations of the Miror photos stay in the private folder; off by default, with a flag and a setting in the picker; the user adds 10–20 normal photos of official cards; work in the main working directory.
