# Prompt of plan 54

> I want to improve the "info" app structure detection.
>
> In the attached example Image 1 or the `card-straightener/examples/m-p-168_gastly.webp`/`card-straightener/examples/2M6P_Classic_EN_5-2x.png` example image, there is a Gym Badge (stamp) that should also be detectable. There might be more stamps to detect like Image 2.
>
> For Trainer or Energy cards, I would also like to detect "structural" elements, like in the attached Image 1 (or `card-straightener/examples/2M6P_Classic_EN_5-2x.png`, `card-straightener/examples/2M6P_Classic_EN_21-2x.png`) the "Trainer" bar on top. It changes between eras/series. For energy there is a similar to bar, e.g., `card-data/extra-data/webpages/cardmarket/Feen-Energie (Pokémon) _ Cardmarket_files/281596_BPjF.jpg`, `card-data/extra-data/webpages/cardmarket/Feen-Energie (Pokémon) _ Cardmarket_files/787895_BPjF.jpg`.
>
> For pokemon the structural elements a likely less homogenous, so focus should for now be on Trainer/Energy, Pokemon only if clear and not already covered (like weakness/retreat/... bars which are quite distinct).

Image 1: the promo *Gym Badge* with Misty (XY series) and the Pokémon League stamp. Image 2: a part of a card with the red and black *Play! Pokémon* stamp.

While planning:

> I put a list of stamps (maybe more relevant for `card-data` project?) into `card-data/extra-data/Pokemon_ Stamped English Cards Full List.xlsx`, from `https://docs.google.com/spreadsheets/d/1HZSOqhORxAqDYEqrr6kkbG9WSLFEaLmNfe5HfMETaL4/edit?gid=1749987719#gid=1749987719`. (`https://www.elitefourum.com/t/complete-list-of-english-stamped-pokemon-cards-help/63704/4`)

From four questions the user chose: a new group *Structure* with the bar and the rule box; one box around the whole bar with the kind as value; all stamps with a usable picture, and loading more; the main folder with a new branch.

On the first version of the plan, about the bars:

> I'm also not sure if we have it already or need to cover it but we already had some `lab` code for frame/icon/structure extraction and cutout generation. It might be worth, looking at it and also extending it for the Trainer/Energy bars. Or using it for detection if we have it already.
