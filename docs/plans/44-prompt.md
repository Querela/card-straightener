# Prompts of plan 44

> can we research some self-trained models and how they can be used to improve the card extraction ("picker", better card outline detection, a bit like plan 43) and to provide information ("info" app)? Maybe also for masking/grouping/subjects in "lineart".
> We can also consider creating its own detect/match card app but I would really like to include this in the "info" app.
>
> @docs/plans/todo.md
>
> Plan 01:
> > A learned card segmenter. The pipeline accepts extra candidate sources, so one can be added without touching scoring. A general model is no substitute: Mirage was tried in lab/mirage-eval and changed no result.
>
> Plan 20:
> > A learned multi-card detector; cards partly hidden by another card (stacks, fans) as extra cards; (video/live multi-card scanning). ?
>
> Plan 23:
> > A learned card detector; a higher work resolution for all photos (the trace showed it is not the cause here).
>
> Plan 30:
> > Use the layout templates or a classifier trained on the local card collection in the picker as well (era, kind of card, right way up, is it a card at all); see lab/layouts. (?)
>
> > Official identity of a card
> > Custom cards
> > train a classifier for card detection
>
> Let's work on a git worktree in parallel, account for other sessions running and also using resources (e.g., testing).

Answers to questions: training on the CPU here with small networks; all four parts (card finder, official identity, custom or official, line art subjects as a trial); weights and index may be published; open models may be compared and used if better.

Comment on the first version of the plan, which counted a hit when the card had the same art:

> This would be a bonus to link reprint/translated cards but finding which card in which language and set it is also a goal.
