# Prompt of plan 57

> Can we also do a README cleanup? It got a bit too long and wordy and the target audience is likely more AI agents than humans.
> I would like a more concise README. It can contain collapsible sections with the full details, e.g., about parameters etc.
> If it doesn't hurt for future plans, I would also like to drop all those references to when certain CLI flags were introduced by plan XY etc.
>
> The README should have
> - a short intro to explain what this repo/project is and what it does and for whom, e.g., python CLI and webapp (PWA)
> - where all the documentation live (I think this is mostly covered?), but make it a subheading
> - quickstart setction
> - commands and scripts (as an overview)
>   - any options should be collapsed or in a separate document
> - maybe a section explaining the differences between the CLI and webapp and how they work together/independently
> - a section explaining the (training) data, models and workflows in short (and linking to the full docs)
> - development: style guide / code conventions, testing, commands (linting?), building; can be split into its own subsections
> - Warnings ?
> - Evaluation: how and what, files, commands
> - Project layout and other related/dependant/dependency projects (card-data); briefly
>
> For example what is too long and wordy:
> - "Given outlines and comparison"
> - "Manual corner picker" (a lot of the features are self-explanatory in the webapp and the webapp also has its own help, so text here is duplicated or even stale)
> - "Line art"
> - "Measuring in all apps" maybe more as it's own section about the webapp's features (why all the keybindings etc.)
> - "Layout"
> - ...

From four questions, the user chose separate docs for the details, the picker text shortened into `docs/webapp.md`, and no plan references in the README and the docs pages. On the branch:

> Plan 56 is finished and was squash merged into `main` (as `0.31.0` / `21cdfb2`). Start from `main` in the current working directory.
