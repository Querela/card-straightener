# UI style guide

> **Defaults, not limits.** This guide describes the project as of 2027-01-01 (version 0.33.0). A feature may deviate if there is a reason; then update the guide in the same change. New feedback from the user takes precedence, and where guide and code disagree, check which one is outdated. Many general rules come from a single remark, so read the reason before applying one.

How the web apps in [src/web/](../src/web/) look and behave, which feedback shaped that, and what to reuse in other web apps. The code side is in [code-style-guide.md](code-style-guide.md).

The feedback comes from one person, the project owner, using the apps mostly with a mouse on a 1280 px laptop. It is good evidence for this kind of tool (dense, visual, precise work) and weak evidence for phones, beginners or accessibility. Rules without an entry under [Feedback](#feedback-and-what-it-changed) are design choices that nobody objected to.

## Principles

1. **The content is the main thing.** Controls surround the photo or float over it, and everything drawn on it can be hidden.
2. **Say it in words.** Written-out labels, units and tooltips. Too little space is solved by regrouping, not by abbreviating.
3. **A click does one predictable thing.** Closing a menu does not also edit, and switching the detected outline on does not touch the user's points.
4. **Always show the state**: what is hidden, running, outdated, not available, and what the next click does.
5. **Everything can be undone or reset**, in steps that match what the user did.
6. **Ask before anything costly**, such as a large download, and offer only what works right now.

## Layout

**Character.** Every app is a tool with one work area: one picture, and everything else serves it. The page is exactly as large as the window and does not scroll. The picture fills it, the bars around it are thin and dark, and every control has its fixed place, so that a new app feels familiar at once. The corner picker is the baseline.

To try it out: the first section of the **component gallery**, `components.html`, shows this layout as a small working app, wide and on a phone, with the same numbers. It is [online](https://querela.github.io/card-straightener/components.html) and local (`card-straightener webapp` or `npm run dev`), but no app links to it. The gallery also has every shared control; use one of them before drawing a new one.

```
wide (from 801 px)                                        phone (up to 800 px)
┌──────────────────────────────────────────────────┐      ┌──────────────────────┐
│ 1  apps  Open…  file  ↶ ↷ │ view │ save   ≡ ? i │      │ 1  apps  Open…  fil →│
├──────────────────────────────────┬───────────────┤      ├──────────────────────┤
│ ┌───────────┐  ┌────────────┐    │ » │ tab │ tab │      │ ┌───┐ ┌────────────┐ │
│ │ 3 panel   │  │ 7 message  │    ├───────────────┤      │ │ 3 │ │ 7 message  │ │
│ └───────────┘  └────────────┘    │               │      │ └───┘ └────────────┘ │
│                                  │ 5  side panel │      │      2  picture      │
│           2  picture             │    settings,  │      │ ┌───────────┐        │
│                                  │    layers,    │      │ │ 4 minimap │        │
│ ┌───────────┐                    │    output     │      │ └───────────┘        │
│ │ 4 minimap │                    │               │      ├──────────────────────┤
│ └───────────┘                    │               │      │ ▾ │ tab │ tab        │
├──────────────────────────────────┴───────────────┤      ├──────────────────────┤
│ 6  what a click and the keys do now      version │      │ 5  side panel        │
└──────────────────────────────────────────────────┘      ├──────────────────────┤
                                                          │ 6  status bar        │
                                                          └──────────────────────┘
```

### Areas

| | Area | Place and size | Holds | Rule |
| --- | --- | --- | --- | --- |
| 1 | Toolbar | Top, full width, 48 px | Actions for the whole app, in groups (order below) | One row. If it does not fit, it scrolls sideways; it never wraps. Only *Open…* is a primary button. |
| 2 | Picture | Centre, all remaining space | The content. While there is none: what to open, and what the app does with it, in two or three sentences | It opens fitted and centred. Only another picture or *Fit* resets the view. |
| 3 | Floating panel (optional) | Over the picture, top left | Tools for direct work on the picture: measuring in every app, edges and helpers in the picker | Movable by a grip (`⠿`). It disappears when its tool has nothing to act on, and other things at the top left move below it. |
| 4 | Minimap | Over the picture, bottom left | The zoom factor, *Fit*, and an overview while not everything is visible | It hides while there is no picture. |
| 5 | Side panel | Right, 340 px | Settings, layers, information and output, as tabs | It folds down to its tabs (`P`). Its content scrolls up and down; the page never does. |
| 6 | Status bar | Bottom, full width, 25 px | What a click and the keys do right now; the version on the right | Fixed height, one line. |
| 7 | Messages | Below the toolbar, centred, over everything except an open menu | Results and errors | They go by themselves, unless they ask something. |
| | Step bar (line art only) | Between picture and side panel, 112 px | The steps of the work, or the pictures of the mode *Analysis*, as small pictures | It folds with the same arrow as the side panel, and scrolls if the pictures would get too small. |
| | Dialog | Over everything, centred, 480 px; the help and *About* up to 1000 px | A decision, or a long text | One at a time. Prefer a message or the side panel. |

**Order of the toolbar**, from left to right (a test checks it for every app):

1. The app switcher, *Open…*, the name of the file (in the picker the list of images), undo and redo
2. The mode switch, if the app has modes, then the view, with the ruler button for measuring first or beside the eye, and what a click does
3. Where the work is done, if there is a choice, with the buttons that start it
4. *Continue in ▾*, which keeps the result in the library and opens it in another app, then *Save:*
5. Presets (sliders), `?` and `i`, at the right end, in every app and mode; if the toolbar has to scroll, directly after *Save:*

**Where does a control go?** Next to what it affects: *Fit* is beside the zoom factor, the panel toggle is on the panel, and the busy indicator is a ring around the connection dot, whose backend or browser does the work, with a label on the picture that says the same in words ([Long work](#behaviour)). What changes the result is a setting in the side panel; what changes only the view is in the toolbar.

**Every app also has** drop and paste, wheel and pinch, the measuring panel, the keys `Ctrl+O`, `Ctrl+S`, `I` (*Continue in*), `Ctrl+Z`, `F`, `P`, `R` (presets) and `?`, those of measuring (`G`, `M`, `Z`, `X`, `C`), and the key hints on `Alt`. A new function gets a letter that is not among these; a test checks that no app uses one twice. See [Behaviour](#behaviour).

### Widths

| Width | What changes |
| --- | --- |
| Above 1500 px | Nothing: the normal size. |
| 801 to 1500 px | The toolbar gets smaller text and gaps, and the connection chip shows only its dot, so that everything fits at 1280 px. A long file name gives way first, if need be completely, and only if that is not enough, *Mirror* in line art shows its choice as an icon instead of in words (`fitToolbar`). The user's desktop is the baseline: Firefox on Windows, 1280 px. There the labels stay readable, not as short as possible. Fonts differ between computers, so check with a wide one, too (DejaVu Sans). The pages use the system font on purpose: Segoe UI must not be shipped with a web page, and on Windows it is there anyway. |
| Up to 800 px (phones) | The side panel moves below the picture, 42 % of the window high, and folds down to a row of tabs; its arrow points down or up. The toolbar scrolls sideways. Rows of settings get higher. The step bar becomes a tab of the side panel. |

Nothing is left out on a phone: every function stays, at another place if needed. The only wide layout inside a dialog is the help, with two columns from 900 px.

### Where the apps differ on purpose

| App | Difference | Reason |
| --- | --- | --- |
| Corner picker | Moves the picture with the right or middle button, not the left one | A left click places points |
| Corner picker | Has two more floating panels, for the edges and, opened from there, the helpers for hidden edges, and on request (*Aid: Preview*) a small live preview at the top right. Card info has the same preview at the top left while a box is edited | It is the app where most of the work is done on the picture itself |
| Corner picker | Measures in px only; the other apps also in mm | In a photo the card is tilted, so a px has no fixed size |
| Print bleed | No measuring in *Compare methods* | There is no single picture |
| Corner picker | Starts with the side panel folded on a phone | Placing points needs the space; the other apps are mostly settings |
| Print bleed | No connection chip | Everything is computed in the browser, there is no choice |
| Line art | The step bar | The result is made in steps that are worth looking at |
| Card info | A click shows one entry alone, until *Edit* is switched on | The app is mostly for looking; the few controls for corrections stand above the values |
| Card info | Two tabs that do not depend on each other: *Card* (which one it is) and *Regions and Values* (what is on it and where). Your answer to the first is kept without checking the second | Knowing the card is quick, correcting all boxes is not |
| Card info | *Side by side* covers the picture with two cards; pointing at a card in a list swaps the official one, and the loupe shows the same place on both | Two printings differ in small things such as the set symbol |
| Library (`library.html`) | Toolbar, side panel, messages and status bar as in an app, but rows of pictures instead of one, so no minimap, measuring, *Save:* or presets (open whether its view should have them). *Add…* stands in the place of *Open…*. The side panel starts folded and opens with a click on a picture | It keeps pictures instead of working on one. It is not in `APPS`, but has its own entry in the switcher, and a tile on the home screen that is always the last and fills its row |
| Home screen (`index.html`) | None of these areas: a normal page that scrolls, with *About* and the QR code of the address at the bottom. *What it can do* on a tile opens a panel below its row, one at a time, with possible results, use cases and features. **A feature with a new kind of result also gets a line in [features.js](../src/web/home/features.js)**; what is true for every app stands once below the tiles. On a phone the dialog of the QR code fills the screen in white | It has no picture to work on. A QR code is dark on white in any theme, as many scanners fail on the reverse, and a page cannot make the screen brighter |

### A new app

Copy [gallery/layout.html](../src/web/gallery/layout.html) with its script and stylesheet: it has all areas in the right order and the usual keys. Then decide in this order: what the picture is, what a left click does, what belongs into the side panel, and only then what else the toolbar needs. Leave out what the app has no use for instead of filling it (floating panel, connection chip). Presets belong to every app; leave them out only if it has no setting and no view that is worth keeping. A difference from this layout needs a reason and a row in the table above. Files and entries to add: [code style guide](code-style-guide.md#structure).

## Look

All values are custom properties in [ui/base.css](../src/web/ui/base.css). The values below are a snapshot to start from; the file is authoritative. There is one theme, dark, so that the photo stands out.

| Role | Token | Value |
| --- | --- | --- |
| Page, panels, controls | `--color-bg`, `--color-surface`, `--color-surface-2` | `#16171b`, `#212329`, `#2b2e36` |
| Lines | `--color-border` | `#3a3e48` |
| Text, secondary text | `--color-text`, `--color-muted` | `#eef0f4`, `#9aa1ad` |
| Active, selected, primary | `--color-accent` | `#7aa2ff`, as a border plus a 25–35 % tint, not a solid fill |
| Good, attention, error, off | `--color-ok`, `--color-warn`, `--color-bad`, `--color-off` | `#4caf50`, `#ffb300`, `#ff4d4d`, `#8a8f98` |
| Spacing | `--space-1` to `--space-4` | 4, 8, 12, 16 px |
| Corners | `--radius` | 6 px |

- **Type:** the system font at 14 px; 12 px for secondary text, 11 px for group headings. Toolbar controls are 34 px high.
- **Domain colours** (the four card edges) are tokens too, and mean the same thing everywhere: on the canvas, buttons, legends and the icon. They are never used for status.
- **Drawing on photos:** give lines and text a dark outline so they stay visible on any background. Solid lines are the user's or the result, dashed lines are a reference or a hint, and hollow markers are secondary points.
- **Icons on buttons** only where the meaning is common (undo, eye, ruler, sliders for presets, `?`, `i`), always with a tooltip that names the action and its key.
- **Icons in menus** (21 × 14 px, [ui/icons.js](../src/web/ui/icons.js)) stand in front of an entry's name, never instead of it, and all lines of the description start below the name, not below the icon: the drawings differ in width, so their left edges do not line up. They are small drawings of what the entry does, in the drawing language of the canvas, or familiar symbols (reload, download). A menu whose entries would look alike gets none (*Grid*). The same thing has the same icon in every app (PNG, SVG and JSON files, whatever the entry is called); such a drawing belongs in `ui/icons.js`, and the picker's version is the baseline. In the undo list a changed setting has the icon of its control (slider, switch on or off, list; `settingIcon`), a mark or an edge the icon of what was done to it, and removing never looks like adding. The help uses the same icons next to the names.
- **In help texts** a box is a button, drawn as it looks in the app, a key cap is a key, and an icon with a name in italics is a menu entry. The boxes must not make a line higher. Boxes around menu entries, tabs and fields as well were too busy.

## Controls

| Need | Control | Example |
| --- | --- | --- |
| Run an action | Button; `…` if a dialog follows | *Open…* |
| Two or three work modes of one app that share the open picture, but differ in what a click does and in the side panel | Mode switch (`createModeSwitch`): all modes visible, left of the view group, key `A`. Controls of the other mode are hidden, and their keys do nothing. What is true for the picture is shared between the modes, what is a matter of taste is not. What only changes the view is no mode, and what needs another picture is another app | *Line art* / *Analysis* |
| Step through a few modes | Combo button: a click takes the next one, `▾` lists all | *Aid: Fade outside* |
| An action with variants | Split button: a click runs the shown one, `▾` lists the others. More than about ten: headings as in a checklist (`group`), all explanations as tooltips, and a subtitle (`note`) only where the name does not explain itself, as a touch screen shows no tooltips | *Save: PNG*, with headings in line art |
| Several independent switches | Button with a checklist. If several entries are usually changed together, the list stays open. More than about ten entries: headings, and one line each with the explanation as a tooltip, so that the list fits on the screen (`group`). | the eye, *Adopt* |
| Hide what is drawn over the picture | The eye beside the ruler, with the key `H`: open or struck through. `▾` with a checklist only if there are several things to hide | picker, card info and line art, there also for what is laid over on request (guides) |
| A number | Input with its unit, or a slider with its value. `↺` appears only when the value differs from the default. | *Margin*, *Smoothing* |
| A choice in a side panel | List; with icons where a drawing explains the entries | *Corners*, *Fill* |
| Fold rows to an overview | *View* in the toolbar for all, `▸` / `▾` on the row for one; what is hidden is counted in words | the library's *Steps* / *Originals* |
| Go on with the result in another app | *Continue in ▾* (`createContinueIn`): the other apps and the library with their icons, and whether the result is kept already. *Open in* is for a picture of the library | before *Save:* |
| Use settings again | *Save: Settings* as JSON; *Open…*, dropping and sharing take it back; the library keeps them with each result. Loaded settings are one step of *Undo*, and the message says so | print bleed, line art |
| Keep settings under a name | *Presets* (`createPresets` in [ui/presets.js](../src/web/ui/presets.js)): a window with the user's own presets first and the built-in ones below. A row unfolds to the differences from the defaults. *Apply* takes everything, its `▾` only a part; *only the changed settings* never touches what is shown. Each entry says how many values it changes now, a row how many are different (*3 different now*), and values that differ from the current ones have those in yellow (*now 14*). The app says what its settings are; what belongs to one card (marks, frame, points, corrections) and permissions for other sites are never in a preset | sliders in the toolbar of every app |
| Words that the user gives to things | Tags (`library/tags.js`): chips in a colour of their own, always with the name. A click filters by it. They are added in a list with a field above it, which stays open and offers what is there before it makes something new. All of them are managed in one window, with *Undo* in it, as a toast cannot be clicked below a window | the library |
| Go to another app | App switcher: the icon of this app, `▾` lists all and the home screen as real links. It asks first only if something would be lost. | first in every toolbar |
| Actions on one object | Small menu at the object, or behind a `⋮` in a list; it closes on an outside click and as soon as the object moves: pan, zoom, drag, nudge, undo | point menu |

- **Combo labels** are `Label: Value`, with the label in the muted colour. Menu entries have a one-line explanation below the name.
- **Names and focus:** a button with only an icon or `▾` has an `aria-label`, as a screen reader would read out the sign and not the tooltip ([e2e_gallery.py](../tests/e2e/e2e_gallery.py) checks this). The outline of the keyboard focus is in `base.css`; do not switch it off.
- **Active and available:** active controls get the accent border and tint. A result that is missing or outdated gives its button the attention border.
- **Explanations of settings** are behind a small `?` beside the label and open below the row, as a finger cannot reach a tooltip. Leave the `?` out where the label says it all. The right edges of lists, values and checkboxes are in line.
- **Looking and editing** in one app: one button in the toolbar with the accent while it is on, the status bar says what a click does now, and `Esc` leaves it.
- **Measuring** takes over the click while it is on: nothing else is marked, chosen or moved, the cursor is a crosshair, and `Esc` first clears the points, then ends it. A left drag still moves the picture where it does so normally. Lengths have a mm value where the scale is known.
- **Clicks that start work** on the picture can be switched off (*Click: Off* in line art).
- **Eyes:** where a list belongs to boxes on the picture, each row has an eye for its box and each heading one for the group: open, dashed strike (some hidden), solid strike. What is hidden stays hidden for the next picture.
- **Unavailable:** hide what can never work in this mode. Grey out what could work, and say in the text or tooltip why not and what to do.

## Behaviour

- **Pointer:** left click acts, right or middle drag pans, wheel zooms, a trackpad swipe pans and a pinch zooms. Touch: tap acts, drag pans, pinch zooms. The browser's context menu is off over the canvas.
- **Dragging boxes:** only the selected one can be dragged, by its inside, sides and corners; a drag anywhere else moves the picture. As in drawing programs, `Shift` keeps to one direction and `Ctrl` mirrors to the opposite side, also when pressed on the way.
- **Active item in a panel:** it follows what was last selected in the picture, so the next click continues there, but it does not interrupt a guided sequence (the first two points per edge). Where the position of a click already says what is meant, it beats the preselected button.
- **Snapping** has no switch of its own: it belongs to the lines that are shown, and `Ctrl` places freely while held, also pressed on the way. A point has only one target at a time, which is named beside it, so it never jumps between two that are close together.
- **Precision:** a magnifier while dragging, arrow keys for 1 px and `Shift` for 0.1 px, `Shift` to lock an axis. Use a crosshair where the exact position matters.
- **Keys:** single letters for modes, the usual `Ctrl` combinations for undo, redo, open and save. Single letters are ignored in input fields, all keys in dialogs. A letter is the first one of the label where possible, and keys that are standard in other programs keep their meaning. Buttons that write data or remove everything (*Annotate*, *Clear*) have no key. Keys with `Alt` are left to the browser. `Esc` goes back one level at a time. Keys are listed in the help and in the tooltips, a tap on `Alt` shows them on the buttons (drawn by [lib/keyhints.js](../src/web/lib/keyhints.js); each page has its own list), and what a key does can also be done with the mouse.
- **Undo:** the tooltip names the step (*Undo: add point (top)*), `▾` jumps several steps, and a drag or a held arrow key is one step.
- **Long work:** one indicator per process, however many buttons wait for it; a ring if progress is known, a spinner if not. It must not take or free space when it comes and goes. A label on the picture says in words what is running (*Loading: 37 %*, *Finding the exact edges…*), the same in every app (`updateBusyLabel`, *Busy label* in the gallery). It is at the top right, and at the bottom right where that corner is taken: by a small preview there, in windows up to 1250 px and on phones. Clicks go through it. Steps shorter than about a second share a name, or nobody could read them. A first click during the work is queued, a second one only says so.
- **Failed or replaced input:** clear the old result and disable its download, so it is never taken for the result of the new input or settings.
- **Automatic or on request:** automatic when it is cheap (detection on the backend), a button when it is slow or needs a download (detection in the browser).
- **Background updates** (a finished detection, a connection check) never swallow a click, close an open list or move the keyboard focus.
- **Messages:** a toast for results (3.5 s, longer for errors), a dialog only when a decision is needed, the status bar for guidance. A toast with buttons stays until it is answered; one that only offers *Undo* goes after 10 s.
- **Memory:** work is saved automatically and restoring it is offered. View settings are kept for the next image. Removing a detected result leaves the user's own points. Where applying one replaces them (*Adopt* for the corners), the toast says so and one undo brings them back.
- **Notes** save by themselves. One visit to the field is one change, and *↺ Previous note* swaps with the text from before it; its tooltip shows that text.
- **Search** is a filter: every word has to occur, without case and accents, and the order of the list stays. A word with `#` is a tag, `-#` leaves it out; if no tag begins like that, it is searched as text. Newly added things are never hidden by it.
- **Copying:** a value that follows the pointer needs a way to keep it: a click holds it, and a key copies it without moving the mouse.

## Text

- Short, plain sentences that say what happens: *Removes the last point*, not *Undo measurement vertex*. British spelling.
- Say each thing once. Give units and context where a number could be misread (*Image size 959 × 1340 px · 387 dpi*).
- Say what is wrong and what follows from it: *Upscaled ×2.48: the card is only 599 px wide in the photo, so the extra pixels add no detail.*
- Name controls in help and messages exactly as they are labelled, and use one name per concept.
- Explain debug output too: scores and ranks need a heading, a direction ("higher = better") and a tooltip.

## Feedback and what it changed

| Feedback | Decision | General rule |
| --- | --- | --- |
| The toolbar scrolls at 1280 px. Abbreviated labels as a fix were rejected. | Cycling buttons merged into combo buttons, *Fit* and the panel toggle moved to where they act, edge buttons moved to a floating panel | Merge, move or regroup before shortening text. Test at the smallest common laptop width. |
| "It is better to then simply use scrollbars" (the toolbar wrapped with long labels) | One row that scrolls | Controls keep their place; the layout does not jump. |
| "I'm a bit unsure what the numbers mean" | Help dialog with a legend, tooltips, headings with explanations | If someone has to ask, the answer belongs in the interface. |
| Card size and output size said the same | One line: *Image size …* | No duplicate information. |
| Reset the width after changing it, also after a reload | `↺` appears whenever the value differs from the default, checked on every redraw | Derive such states from the value, not from the last event. |
| Holding an arrow key filled the undo history | Nudges are grouped; the history became a list | One undo step per intention. |
| Buttons for the backend were shown where it could not work | They are hidden, with a hint how to start it | Do not offer what cannot work. |
| *Adopt* was clunky: adding the outline also reset points that had been moved | *Corners* and *Outline* are independent checkboxes, and the outline never touches the points | Separate results get separate switches. Replacing manual work is announced and can be undone. |
| The image list lost its highlight on hover | An own menu that marks the open image | Selected and hovered must look different. |
| Drag with the right button instead of the left | Right drag pans; touch unchanged | Keep the primary button for the primary task. |
| "Bend curves" switched two different outlines | Separate entry, drawn dashed | Things with a different meaning get their own name, switch and style. |
| With edge points hidden, a click still added one | *Add* follows what is visible, and the other way round | A click should not create something the user has just hidden. |
| A dot beside the eye read like a stray character | The icon itself changes: open, dashed strike, solid strike | Show state in the control, not with an extra mark. |
| Text-only menus were slow to tell apart; of five mockups the small icon inside the name line won, with the detailed drawings rather than bolder, simpler ones | Preview icons in the menus and the help | Show what an entry does if a drawing can. Compare sizes in the real layout before building. |
| *Adopt* opened its menu, but the detection menu beside it stayed open | A menu ignores outside clicks only on its own button, not on the whole button group | Opening a menu closes every other one. |
| Keys are hard to learn from tooltips, one at a time | A tap on `Alt` shows them on the buttons, as in Microsoft Word; the next key still does its normal job | Show keys where they are used, without a mode to leave. |
| Clicking outside a menu also placed a point | The first click only closes the menu | Dismissing is not acting. |
| The point menu covered the point during nudging, stayed open when the photo was swiped or the point dragged, and two rings marked it | The menu closes on a nudge, pan, zoom, drag and undo; one ring | Remove overlays as soon as they are in the way. |
| The magnifier cursor hid the exact spot | Crosshair | The cursor must not cover the target. |
| "I need to move my mouse … and that changes the readout" | Click to keep, *Copy* button, `C` | Try the whole task, including getting the result out. |
| The readout scrolled out of view | The head of the panel is sticky | Keep values visible next to what changes them. |
| Hovering a point made the screen flicker | The status bar has a fixed height (a hint with keys was 1 px taller) | Changing text must not change the layout. |
| The minimap flashed on page load | It starts hidden | The first frame shows the empty state. |
| Two spinners for one process; unclear repeat clicks | One shared indicator; the first click is queued | Show the process, not the button. |
| The buttons after the spinner moved whenever it appeared, which could cause misclicks | The spinner is a ring around the connection dot; the dot stays visible and nothing moves | Lay temporary indicators over something that is always there, instead of inserting them or reserving empty space. |
| Changed settings had no visible way to recompute | *Detect* button, highlighted while the result is outdated | Changed settings need a visible way to apply them. |
| *Optional models* seemed to affect the backend too | Greyed out there, with the reason | Settings must show their scope. |
| Explanations as tooltips could not be reached on a phone; of three mockups the `?` that opens the text below won over texts that are always there | `?` in the settings of line art and print bleed | What a tooltip says must be reachable by touch. |
| "I accidentally clicked somewhere", and the drawing was made again | *Click: Off* in line art, kept for the next visit | A click that starts slow work needs a way to switch it off. |
| The step pictures of line art became flat strips when a seventh step was added | They keep a minimum height, and the strip scrolls | A preview must stay large enough to show something; scroll before squashing. |
| The steps of line art folded with another arrow (`⇥`) than the side panel beside them | The same `»` / `«` from one rule (`fold-arrow`), in a bar in line with the tabs | One action, one sign, everywhere; look at neighbours together. |
| With the backend stopped, `i` and then `?` opened the help, and *About* later on top of it | *About* opens at once with what is known, its list is loaded with the page; a question that comes up later replaces an open dialog | A click opens its dialog at once; what is still loading is filled in. Never two dialogs on top of each other. |
| *Colour by numbers* was already ticked at the next visit, but the page showed the normal result | The tick is not kept for the next visit, its palette is; a new card opens with what is ticked | What is restored must match what is shown. If it cannot, start without it. |
| *About* inside *Help* flashed; a split help button looked wrong | Two buttons, `?` and `i` | Do not open a dialog from a dialog. |
| Grid lines wobbled at 125 % display scale | The view offset is snapped to device pixels | Test canvas work at fractional scaling. |
| "How does it work when I open a settings section? Would it switch when I change a slider?" (line art) | Opening a section changes nothing in the picture; a changed setting switches the preview only if the shown step does not depend on it | A change is always visible; looking around changes nothing. |
| The line art page had its own *Undo* / *Redo* and *Fit* buttons, its picture was off centre with a scaled display, and two fingers zoomed | It uses the picker's undo buttons with their history, its minimap and its wheel handling (`lib/`); the checks run at 125 % | The pages share controls and gestures, as shared code, not as copies. |
| "I fear too many small files and fragmentation" (splitting the components) | One shared script and one shared stylesheet with a section per component; only the basic definitions have a file of their own | Share without scattering: a page links three stylesheets and one script. |
| Every change of the step moved the picture back | What the user moved or zoomed stays at the same place of the card | Only another card or *Fit* resets the view. |
| Of three mockups of the card info (compact list, labels beside the card, list with pieces of the card) the last won, with the labels as an option while the side panel is closed, the compact list on a phone, and a click that shows one entry alone | Built like that; the eyes hide single entries or a group | Mockups can be combined: ask what is good in each, not only which one wins. |
| The values of the card info had no lines between their groups, and *Save: PNG* looked different in each app | The same line as between the settings of the other apps; one icon per kind of file, the picker's | A new app looks at its neighbours first: headings, lines, icons, sliders. |
| "Can we also put the general UI layout … into some note or `components.html` file as guideline?" | Both: the [Layout](#layout) section has the rules, the gallery a working example with the same numbers | Describe the whole as well as the parts. What the code can show is shown by the code, not by a screenshot. |
| "I think the 'Open in' is a bit confusing. Maybe a 'Continue …'?" (the menu that hands a result on) | *Continue in ▾* in the apps, *Open in* only for a picture of the library | Name what happens to the work: going on with a result is not the same as opening a file. |
| "Maybe we can use Shift/Ctrl to change how resizing works (similar in other editing programs)" (boxes of the card info) | `Shift` for one direction, `Ctrl` for the opposite side as well | What people know from other programs needs no learning; use the same keys for the same thing. |
| A wrong box: "could be done by just deleting a box"; all boxes right: "implicit if I save as feedback" | No marks for *wrong* or *checked*: removing says one, keeping as test data the other | Use an action that exists before adding a state for it. |
| "I think the picker's measurement tools are quite useful also for the other apps" | The same button, panel and keys in all apps, from one shared file; other functions gave up their letters (print bleed: *View* `V`, *Guides* `L`; line art: *Click* `K`), and the panel's *Guides* became *Crosshair* | A tool that helps in one app is offered in all, and its keys are the same everywhere. One name per concept, also across apps. |
| "The buttons all wrap […] onto a new line. Maybe it would be better to add the buttons first" (measuring panel) | Buttons first, the readout last and with a fixed width; wrapped lines start below the first button, not below the grip, and a number stays with its unit. The edges panel has the same indent, button height (34 px) and gaps (4 px) | In a bar, what changes comes after what is clicked. Lines break between values, never inside one. |
| "A bit fuzzy. What was the 'last change'?" (*Reset last change* for a note) | *↺ Previous note*, with the text that it brings back in the tooltip | Undo names what comes back, not what goes. |
| *Open in* beside *Open…* was confusing | *Continue in ▾* in the apps | Two buttons side by side must not start with the same word. |
| "Confusing and not obvious which version is the most current", and what happens if an older one is updated (library) | Numbers that stay, the newest in front of a stack; only the newest is replaced, and only while nothing was made from it | Say which one is current. Never change something that later work is based on; add a new one. |
| "Collapse the workflows into simple input images […] to get a quicker overview" (library) | *View: Originals*: a tile per project with the original on a stack and a line per app | Offer an overview where rows grow with the work; say in words what is folded away. |
| "The selection border around the Originals stack is too small" | The border has room for the edges of the stack | What is drawn outside an element (shadows, stacks, badges) needs room in its selection too. |
| Separate workflows in a row "run together", the images do not stand on one line, and the way to a chosen picture is hard to see (library) | A line between workflows; pictures of a row stand on one line, whatever text is below them; what does not belong to the chosen picture fades | Align what is compared by its content, not by its box. Show how things belong together before asking to read it. |
| Rows aligned left, with a fixed width, or as they are? (three mockups, also with one wide picture) | Pictures stay centred over their text, and each is as wide as it needs | A grid of columns pays only if all entries are about equally wide: one wide picture would break it or stretch every row. |
| "5-3-2-1 looks a bit weird with the distances" (stack of versions) | 4, 3, 2 and 1 px, chosen from three variants side by side | Show variants of small visual choices next to each other instead of describing them. |
| "automatically switch the Left/Right/Top/[Bottom] based on what edge/bend point I last selected"; "accidentally starting at another corner than the automatically selected button would choose" (picker) | The edges panel follows the selected point, except during the first annotation; corner pins and arc guides go to the corner nearest to the click | A preselection is a guess: what the user does in the picture is the better evidence |
| *Copy Left to Right* is "clunky and unwieldy": I click the button, "but then have to leave the panel", and the line "is always offset to the cursor" (mockup of the helpers) | Dropped; two clicks near the expected side do the same | Do not start a drag from a button in a panel. What a button starts should end with the button, or be done at the thing itself. |
| Snapping "with ctrl to override, no extra button to toggle" (helpers) | No *Snap* button; it comes with the lines shown | A held key for the exception is better than a switch for a mode. |
| "Would be confusing if there are multiple cards or not all are flat" (another card as the reference for the expected side) | Always the size of a real card | Prefer one rule that can be explained in a sentence to a more exact one with conditions. |
| *Helpers* "should likely also only be visible in the Edge point mode" | The button is the last one of the panel and disappears with the other kinds; the panel comes back as it was | Hide what makes no sense in a mode, at the end of its bar, so that nothing else moves. |
| The texts of lines "are centered. In high zoom levels, this can lead to text being out of screen" (measuring, helpers) | They stand at the part of the line that is seen (`lineText`) | Place a label by what is visible, not by the whole object. |
| A button to place both points on the expected side "is a bit redundant, clicking twice is not that much effort" | Removed again; the points snap there anyway | A button has to save more than a click or two. |
| "It might sometimes be easier to just check if the card is correct but not manually correct all the detection boxes" | Which card it is and the boxes are kept and saved each for itself; the page preselects an answer, but it counts only once it is confirmed | Do not tie a quick answer to a long one, and do not count a suggestion as an answer. |
| "If TCGdex is not allowed, it should just not show the image, so no empty black box" | Without permission there is no place for a picture; *no picture* only where TCGdex has none | A placeholder says that something is missing. What the user switched off is not missing. |
| "CDN access but only as fallback and also with its own setting" | Each outside site has its own switch, off by default; the second one is greyed out while the first is off, and only fills its gaps | One consent does not stand for another site. |
| The tags of the marks in line art are "good to see in other steps" but "cover part of the image". An entry in *View*, a menu *Show ▾* and a checkbox in step 3 were considered | The eye of the other apps, without `▾`; adding a mark shows them again | What is drawn over the picture can be hidden from every step with one click, in the same place in all apps. |
| One button that goes through the ways to mirror the guides, only usable if something can be mirrored | A combo button: a click takes the next one, `▾` lists them. It offers only what changes the guide switched on last, shows its icon (a name would change the width of the button), is greyed out if nothing does, and is not there without a guide. Each guide keeps its own mirroring, so that they can be combined | A choice of a few ways that one tries in turn: click for the next, `▾` for a certain one. |
| With the picture *Light and shadow* chosen in the step *Shading*, moving the slider *Tones* jumped to the other picture and changed nothing in the first ("Maybe it should be disabled if it doesn't have an effect") | The tones are greyed out there, with a note why, unless they lie below light and shadow (*Use the tones as colours*); then moving them stays on that picture. Hiding them was tried first, but took away trying them in place | Grey out what has no effect on the chosen picture and say why; what has one must be adjustable while looking at it. |
| Presets "like the *?* and *i* icons on the right", with rendered mockups before the decision | An icon button beside them that opens a window; of a gear, pen and paper, and sliders the last won, as a gear reads as preferences of the whole app | What is the same in every app has the same place in every app. |
| "Can the settings view maybe also give a preview count of how many settings it would update" (presets) | The number of values that change now at each way to apply, and the current value in yellow beside those of the preset; the settings and *What is shown* are separated by a line | Say what an action will do before it is done, with the numbers of now. |
| "The presets button should also be a layout default next to ?/i"; to be left out only if there is nothing to save | In the template of a new app, with `R`; the library, which manages instead of processing, has none for now | What is useful in every app is part of the template, not added later. |
| "The 'Only the 6 changed settings' doesn't include the view settings, correct?" (presets) | It does not; the view has an entry of its own in the menu | What changes the result and what is only shown are chosen separately, and a label counts only what it applies. |
| An open list "doesn't stay connected to the button and stays fixed on the screen while the button scrolls away" | The list follows its button, and closes once the button is out of sight | What belongs to a control moves with it, also in pages that scroll. |
| While placing the frame by hand, a click must not pick a colour | The frame comes first: no loupe, *Click ▾* is greyed out and says why; the other tabs end it | Two tools that use the same click are never active at once, and the page says which one is. |
| Thin edges and specks mislead when a colour is highlighted; does the limit mean the same on small and large scans? | *Leave out fringes* and *Smallest area*, with limits that grow with the picture; the slider sets a share and shows the px of the open card | A setting means the same on every picture; show what it means on this one. |
| The icons of the undo list in line art "do not match the actions"; icons by topic (card, text, colours, …) were compared | One icon per kind of control, a small set shared by the apps | A few icons that are always right are better than many that have to be learned. |
| "Do we want to have scoped tags, so that I can also tag single images in a project?" and "the details side panel could also list the tags" | One list of tags for projects and pictures; the details show both with their scope, above the note | If something can belong to the whole or to a part, say which of the two at the place where it is changed. |
| "I would like processing hints […] also for 'picker'", and to put them into the gallery "with same rules (placement and behaviour, mobile)" | One shared label with one rule for its place, and in the picker the running step of the detection | What one app says while it works, all say, at the same place. |
| The tiles of the home screen say too little; of three mockups (dialog with tabs, panel below the row, tooltip) the panel won: "more integrated and less overall interactions with popups". Tabs get too long with more apps, a tooltip is too small and sits badly on a desktop | A panel below the row that pushes the rest down, without covering anything | Unfold in place what belongs to one thing on a page. Do not repeat for each app what all can do, and name nothing that only users of the app know ("boxes"). |
| Codes such as `low_confidence` in the notes of the detection: "style … differently to make them easier to see at a glance? Maybe code or bold or underlined?" (picker) | A bold tag with a tinted background, amber for warnings and neutral for notes, without bullets; no underline and no border | Let the start of each entry in a list of messages stand out, and show how serious it is. What cannot be clicked must not look like a link or a button. |

**Tried and dropped** (worth another look if the conditions change): *Zoom* and *Grid* fields in the *Edges* tab (from ×4 a corner no longer fits its tile, so *Window* came back with more steps), disabling *Hint* and *Adopt* during a detection (queueing saves a wait), a separate magnifier setting for measuring (the shared one turned out to be useful for editing), and showing hidden edge lines as faint dots (hidden means hidden).

## Using this for another web app

**Reuse as it is:** the principles, the text rules, the control table, the behaviour for menus, undo, long work and messages, and the "general rule" column above.

**Adapt:**

| Here | Elsewhere |
| --- | --- |
| Dark theme only | Keep it for image, video and map tools. For text, forms and long reading use light, or both with `prefers-color-scheme`; the token names stay and only the values change. |
| Dense toolbar and floating panels | For expert tools with one work area. Forms, shops and content sites need a normal page flow and navigation. |
| Four edge colours | Your own domain colours, if any: few, defined once, separate from the status colours. |
| 34 px controls, 12 px secondary text | For the mouse. If touch matters, use at least 44 px and larger text. |
| Single-letter keys, status bar with hints | Only for tools that people use for long stretches. |
| Right drag pans, canvas gestures | Only with a canvas or a map. Never disable the context menu on normal pages. |

**Order of work:**

1. Name the main object and the main task. The object gets the space, the task gets the primary click.
2. Define the tokens: three surfaces, two text colours, one accent, four status colours, a spacing scale.
3. List every state of each feature: empty, loading, ready, outdated, failed, not available. Design each one.
4. Sort the controls by what they affect and choose each from the control table.
5. For choices of layout or icon, compare two to four mockups before building. This worked well here for the *Edges* tab, the corner display and the icons.
6. Try it on real content at 1280 px, on a phone width and at 125 % display scale, and write down each point of confusion with the decision it led to.

**Check before a release:**

- [ ] Every icon has a tooltip and an accessible name, and every key has a visible control.
- [ ] Nothing moves when text, hover or status changes, and nothing flashes on load.
- [ ] Closing a menu or dialog has no other effect, and focus returns to the button that opened it.
- [ ] Every edit can be undone, and every changed setting can be reset.
- [ ] Clicking twice, or during a running process, does no harm, and a click still arrives when the panel updates at that moment.
- [ ] Large downloads are asked about first, and replacing manual work is announced and can be undone.
- [ ] It works offline or without the backend, or it says what is missing.

## Known gaps

As of the date above; do not copy these, and remove an entry once it is fixed:

- `--color-off` and `--color-bad` as small text on `--color-surface-2` have a contrast of about 4.2 : 1, just below the 4.5 : 1 of WCAG AA. Text and muted text pass on all surfaces.
- Only the busy indicator respects `prefers-reduced-motion`.
- Toasts can cover the floating panel for a moment, on a phone always.
