# UI style guide

> **Defaults, not limits.** This guide describes the project as of 2026-12-25 (version 0.7.0). A feature may deviate if there is a reason; then update the guide in the same change. New feedback from the user takes precedence, and where guide and code disagree, check which one is outdated. Many general rules come from a single remark, so read the reason before applying one.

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

| Area | Holds | Rule |
| --- | --- | --- |
| Toolbar (top) | Global actions, in groups: file and history, view, processing, export and help | One row. If it does not fit, it scrolls sideways; it never wraps. |
| Canvas (centre) | The content, with a short instruction while it is empty | Gets all remaining space. |
| Floating panels | Tools for direct work on the content (edges, measuring) | Movable by a grip (`⠿`). They disappear when their tool has nothing to act on. |
| Side panel (right) | Output, information, layers, as tabs | Collapsible. Below 800 px it moves under the canvas. |
| Status bar (bottom) | What a click and the keys do right now; version on the right | Fixed height, one line. |

Put a control next to what it affects: *Fit* is beside the zoom factor, the panel toggle is on the panel, and the busy indicator is a ring around the connection dot, whose backend or browser does the work.

## Look

All values are custom properties at the top of [style.css](../src/web/style.css). The values below are a snapshot to start from; the file is authoritative. There is one theme, dark, so that the photo stands out.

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
- **Icons on buttons** only where the meaning is common (undo, eye, ruler, `?`, `i`), always with a tooltip that names the action and its key.
- **Icons in menus** (21 × 14 px, [icons.js](../src/web/picker/icons.js)) stand in front of an entry's name, never instead of it, and the description starts at the icon's left edge. They are small drawings of what the entry does, in the drawing language of the canvas, or familiar symbols (reload, download). A menu whose entries would look alike gets none (*Grid*). The help uses the same icons next to the names.
- **In help texts** a box is a button, drawn as it looks in the app, a key cap is a key, and an icon with a name in italics is a menu entry. The boxes must not make a line higher. Boxes around menu entries, tabs and fields as well were too busy.

## Controls

| Need | Control | Example |
| --- | --- | --- |
| Run an action | Button; `…` if a dialog follows | *Open…* |
| Step through a few modes | Combo button: a click takes the next one, `▾` lists all | *Aid: Fade outside* |
| An action with variants | Split button: a click runs the shown one, `▾` lists the others | *Save: PNG* |
| Several independent switches | Button with a checklist. If several entries are usually changed together, the list stays open. | the eye, *Adopt* |
| A number | Input with its unit. `↺` appears only when the value differs from the default. | *Margin* |
| Actions on one object | Small menu at the object; it closes on an outside click and on arrow-key nudges | point menu |

- **Combo labels** are `Label: Value`, with the label in the muted colour. Menu entries have a one-line explanation below the name.
- **Active and available:** active controls get the accent border and tint. A result that is missing or outdated gives its button the attention border.
- **Unavailable:** hide what can never work in this mode. Grey out what could work, and say in the text or tooltip why not and what to do.

## Behaviour

- **Pointer:** left click acts, right or middle drag pans, wheel zooms, a trackpad swipe pans and a pinch zooms. Touch: tap acts, drag pans, pinch zooms. The browser's context menu is off over the canvas.
- **Precision:** a magnifier while dragging, arrow keys for 1 px and `Shift` for 0.1 px, `Shift` to lock an axis. Use a crosshair where the exact position matters.
- **Keys:** single letters for modes, the usual `Ctrl` combinations for undo, redo, open and save. Single letters are ignored in input fields, all keys in dialogs. A letter is the first one of the label where possible, and keys that are standard in other programs keep their meaning. Buttons that write data or remove everything (*Annotate*, *Clear*) have no key. Keys with `Alt` are left to the browser. `Esc` goes back one level at a time. Keys are listed in the help and in the tooltips, a tap on `Alt` shows them on the buttons (drawn by [lib/keyhints.js](../src/web/lib/keyhints.js); each page has its own list), and what a key does can also be done with the mouse.
- **Undo:** the tooltip names the step (*Undo: add point (top)*), `▾` jumps several steps, and a drag or a held arrow key is one step.
- **Long work:** one indicator per process, however many buttons wait for it; a ring if progress is known, a spinner if not. It must not take or free space when it comes and goes. A first click during the work is queued, a second one only says so.
- **Failed or replaced input:** clear the old result and disable its download, so it is never taken for the result of the new input or settings.
- **Automatic or on request:** automatic when it is cheap (detection on the backend), a button when it is slow or needs a download (detection in the browser).
- **Background updates** (a finished detection, a connection check) never swallow a click, close an open list or move the keyboard focus.
- **Messages:** a toast for results (3.5 s, longer for errors), a dialog only when a decision is needed, the status bar for guidance. A toast with buttons stays until it is answered.
- **Memory:** work is saved automatically and restoring it is offered. View settings are kept for the next image. Removing a detected result leaves the user's own points. Where applying one replaces them (*Adopt* for the corners), the toast says so and one undo brings them back.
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
| The point menu covered the point during nudging, and two rings marked it | The menu closes on a nudge; one ring | Remove overlays as soon as they are in the way. |
| The magnifier cursor hid the exact spot | Crosshair | The cursor must not cover the target. |
| "I need to move my mouse … and that changes the readout" | Click to keep, *Copy* button, `C` | Try the whole task, including getting the result out. |
| The readout scrolled out of view | The head of the panel is sticky | Keep values visible next to what changes them. |
| Hovering a point made the screen flicker | The status bar has a fixed height (a hint with keys was 1 px taller) | Changing text must not change the layout. |
| The minimap flashed on page load | It starts hidden | The first frame shows the empty state. |
| Two spinners for one process; unclear repeat clicks | One shared indicator; the first click is queued | Show the process, not the button. |
| The buttons after the spinner moved whenever it appeared, which could cause misclicks | The spinner is a ring around the connection dot; the dot stays visible and nothing moves | Lay temporary indicators over something that is always there, instead of inserting them or reserving empty space. |
| Changed settings had no visible way to recompute | *Detect* button, highlighted while the result is outdated | Changed settings need a visible way to apply them. |
| *Optional models* seemed to affect the backend too | Greyed out there, with the reason | Settings must show their scope. |
| *About* inside *Help* flashed; a split help button looked wrong | Two buttons, `?` and `i` | Do not open a dialog from a dialog. |
| Grid lines wobbled at 125 % display scale | The view offset is snapped to device pixels | Test canvas work at fractional scaling. |
| "How does it work when I open a settings section? Would it switch when I change a slider?" (line art) | Opening a section changes nothing in the picture; a changed setting switches the preview only if the shown step does not depend on it | A change is always visible; looking around changes nothing. |
| The line art page had its own *Undo* / *Redo* and *Fit* buttons, its picture was off centre with a scaled display, and two fingers zoomed | It uses the picker's undo buttons with their history, its minimap and its wheel handling (`lib/`); the checks run at 125 % | The pages share controls and gestures, as shared code, not as copies. |
| Every change of the step moved the picture back | What the user moved or zoomed stays at the same place of the card | Only another card or *Fit* resets the view. |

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

- The side panel tabs have `role="tablist"`, but the tabs lack `role="tab"`, `aria-selected` and arrow keys.
- Two icon buttons (ruler, panel toggle) have only a `title` as their accessible name, no `aria-label`.
- Menu entries and filters replace the browser's focus outline with a slight colour change, which is hard to see.
- `--color-off` and `--color-bad` as small text on `--color-surface-2` have a contrast of about 4.2 : 1, just below the 4.5 : 1 of WCAG AA. Text and muted text pass on all surfaces.
- Only the busy indicator respects `prefers-reduced-motion`.
- Font sizes are written as numbers, not tokens, and toasts can cover the edges panel for a moment.
