# Prompt of plan 34

> for **card frames and icons** from the local collection (first version: [lab/layouts/frame.py](../../lab/layouts/frame.py), empty frames with (optional) your own artwork):
>
> - Clean up the rest: ghosts of HP numbers and damage, small print; own name and text on the frame.
> - Border styles by themselves (yellow, silver, grey, gold of the anniversary reprints, none), shared by many sets and series, so far fewer than frames and made from many more cards; group them by colour profile and width of the outer few percent. Where art runs over the border the pixels differ between cards: leave these cards out, or mark the layout as one without a closed border. Also useful for the bleed (known border colour) and the full-art window.
> - Icons as cut-outs: set symbols, energy symbols, stamps, V / VMAX / ex / Prism Star marks. Same idea as the frames: what stays the same at one place over many cards. Energy symbols and marks have fixed places; set symbols need the cards of one set; stamps: done for 21 set logos and the anniversary Pikachu ([lab/stamps](../../lab/stamps/README.md)); more need pictures of stamped cards. TCGdex has logos and symbols of most sets as files with transparency.
> - Download large images only of the most typical cards (`frame.py --best 30`), with the fetcher of the grouping project and its rate limits.
> - A card minus its empty frame shows its printed text exactly: test it for whole cards with an art window. Icons as templates could remove stamps in the line art.

See also related points for todos in plan 30.

(This is the entry of [todo.md](todo.md), section 30, which now points to the plan.)

Answers to the planning questions:

- Scope: including the web app (the "card info" page of the todo list).
- Main use: recognising cards, line art and bleed, asset collection, own cards.
- Downloads: symbols and logos, and large images of about 30 kinds.
- Place: the main working directory.

Comments on the plan:

- On changing the grouping project's downloader: "Better to copy what is needed from there to here, code-wise. Changes can then be committed here and need not be tied to rules from the grouper project."
- On the large images: "Symlink the grouper folder to here. Add the larger images as needed and matching the groupers strategy. More can be downloaded in the background."
- On the marks: "Maybe also the energy type logos?"
- On the stamps: "Maybe also the trainer portraits for trainer pokemons. Journey Together etc."
