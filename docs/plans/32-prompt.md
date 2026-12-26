# Prompt of plan 32

> Some webapp cleanup stuff.
>
> - The CLI command still uses `picker` even if there are multiple webapps. Switch to `webapp` as command name.
> - The "bleed" webapp is not quite in line with the other two web apps:
>   - missing the minimap
>   - Alt key handling
>
> I also think, it is time to move the "picker"'s `index.html` to `picker.html`, maybe add a redirect to the picker by default. Or for PWA open `picker.html` by default. (For now until we have a landing page.)
>
> I would also like a menu (before the Open buttons) to switch between the different apps. The app icons can be used in the menu entries or if larger, like nextcloud app switcher.
>
> In general, I would like you to check that all UI/apps use the same design principles and apply same styling, behaviour, ... The "picker" webapp is likely the guide/baseline.
>
> In the "lineart" webapp, there is likely not quite good tooltip support for mobile (touch behaviour). Either put the texts below the sliders like the sliders in the "picker" Layers tab or add small ? icons that can be tapped to show the tooltip.
>
> Finally I would love to see menu entry icons in both the other webapps. Do some mockups, similar style and feel but appropriate for the webapp.
>
> I would also like a mockup of a generic home screen to switch between the different webapps. For the PWA as share target, the picker should for now still be the default, as we don't quite have the stuff mentioned in plan19 todos abouth handover etc. (It probably better to handle this in another plan.)
>
> Finally, I would like you to refactor the codebase with shared functionality, so not everything is imported if it's not quite related (see bleed/lineart importing from picker). I also think but would like feedback about it, of splitting the styles and code into shared UI components for better reusability. Maybe something like a storybook style documentation (could be a dev-kinda webapp) to play around with the components. Similar to the mockups you created in the Claude artifacts. This an then also be a convention for future apps about styling/components/...

Answers and additions while planning:

- Gallery: local only. Old command `picker`: remove. One plan in phases. Main working directory.
- "Note that the CI also had an error, could be fixed here, too."
- Components in one shared script and one shared stylesheet with headings, not many small files: "I fear a HTML with too many imports to keep track of. We can revisit this later if the webapps grow much more."
- "Would a `base.css` style file with definitions like colors, spacing, etc still be good?" (yes, agreed)
