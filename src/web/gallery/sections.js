// @ts-check
/* The sections of the component gallery, one per component: when to use it, a demo with its states, and the
 * code to copy. A new component in ui/components.js needs a section here (tests/web/structure.test.js).
 */
import {
  $, $$, acceptFiles, createAppSwitcher, createBackendChip, createCheckButton, createComboButton, createHistoryButton, createLoupe, createMeasurePanel, createMiniPreview, createModeSwitch, createObjectMenu, createPopupMenu, createSettingHelp,
  createSidePanel, createStatusBar, esc, settingRow, updateBusyLabel, updateBusyRing,
} from '../ui/components.js';
import { iconNames, menuIcon } from '../ui/icons.js';
import { createContinueIn } from '../ui/handover.js';
import { createPresets } from '../ui/presets.js';
import { createPanZoom } from '../ui/stage.js';
import { createKeyHints } from '../lib/keyhints.js';
import '../picker/icons.js'; // the apps register their icons
import '../bleed/icons.js';
import '../lineart/icons.js';
import '../info/icons.js';

/**
 * @typedef {object} Section
 * @property {string} id
 * @property {string} name
 * @property {string} when HTML: when to use it, and what to watch out for
 * @property {string} html the demo's markup
 * @property {string} [code] to copy
 * @property {(demo: HTMLElement, page: {toasts: ReturnType<typeof import('../ui/components.js').createToasts>, dialog: ReturnType<typeof import('../ui/components.js').createDialog>}) => void} [run]
 */

/** One line of a demo: what is shown, and the thing. @param {string} state @param {string} html */
const row = (state, html) => `<div class="gallery__row"><span class="gallery__state">${state}</span><div class="gallery__things">${html}</div></div>`;
const REPORT = '<output class="gallery__report" data-role="report">Nothing chosen yet.</output>';
/** @param {HTMLElement} demo @param {string} text */
const report = (demo, text) => { $(demo, '[data-role="report"]').textContent = text; };
const combo = (/** @type {string} */ name) => `<div class="combo-button" data-combo="${name}" role="group"></div>`;

const COLORS = [
  ['--color-bg', 'page'], ['--color-surface', 'panels, menus'], ['--color-surface-2', 'controls, hover'], ['--color-border', 'lines'],
  ['--color-text', 'text'], ['--color-muted', 'secondary text'], ['--color-accent', 'active, primary'], ['--color-ok', 'good'],
  ['--color-warn', 'attention'], ['--color-bad', 'error'], ['--color-off', 'off'], ['--edge-top', 'top edge of a card'], ['--edge-right', 'right edge'],
  ['--edge-bottom', 'bottom edge'], ['--edge-left', 'left edge'],
];
const SIZES = [['--text-xs', 'group headings'], ['--text-s', 'secondary text'], ['--text-m', 'settings'], ['--text-l', 'everything else']];
const SPACES = ['--space-1', '--space-2', '--space-3', '--space-4'];

const FRUIT = [
  { value: 'one', label: 'First', title: 'What the first choice does' },
  { value: 'two', label: 'Second', title: 'What the second choice does' },
  { value: 'three', label: 'Third', title: 'What the third choice does' },
];

/** The areas of an app, numbered from 1 as in docs/ui-style-guide.md and layout.html (`data-area`). */
const AREAS = [
  ['Toolbar', 'Actions for the whole app. One row that scrolls sideways.'],
  ['Picture', 'All the space that is left. While it is empty: what to open.'],
  ['Floating panel', 'Tools for direct work on the picture. Optional.'],
  ['Minimap', 'Zoom, <i>Fit</i>, and an overview while the picture is larger than its area.'],
  ['Side panel', 'Settings, layers, information. It folds; on a phone it is below the picture.'],
  ['Status bar', 'What a click and the keys do now.'],
  ['Messages', 'Results and errors. They go by themselves.'],
];

/** @type {Section[]} */
export const SECTIONS = [
  {
    id: 'layout', name: 'Layout of an app',
    when: 'What every app has, and where: a small working app, wide and on a phone. The rules are in <code>docs/ui-style-guide.md</code>, <i>Layout</i>, with the same numbers. It is also the template of a new app: <code>gallery/layout.html</code>, <code>layout.js</code> and <code>layout.css</code>.',
    html: `<p class="gallery__line">Wide <a class="gallery__open" href="gallery/layout.html" target="_blank">Open on its own</a></p>
      <div class="gallery__scroll"><iframe class="gallery__frame" src="gallery/layout.html" title="Layout of an app, wide" data-frame="wide"></iframe></div>
      <p class="gallery__line">Phone, up to 800 px</p>
      <div class="gallery__beside"><iframe class="gallery__frame gallery__frame--phone" src="gallery/layout.html" title="Layout of an app, on a phone" data-frame="phone"></iframe>
      <ol class="gallery__legend">${AREAS.map(([name, text]) => `<li><b>${name}</b> ${text}</li>`).join('')}</ol></div>`,
  },
  {
    id: 'tokens', name: 'Colours, sizes, spacing',
    when: 'Defined in <code>ui/base.css</code>. Use the tokens, never the values. The edge colours belong to the four edges of a card and are never a status.',
    html: `<div class="gallery__things">${COLORS.map(([t, use]) => `<div class="gallery__swatch"><i style="background:var(${t})"></i><b>${t}</b><span>${use}</span></div>`).join('')}</div>
      <div class="gallery__things gallery__row">${SIZES.map(([t, use]) => `<span class="gallery__swatch" style="display:block;font-size:var(${t})">${t}: ${use}</span>`).join('')}</div>
      <div class="gallery__things gallery__row">${SPACES.map((t) => `<span class="gallery__swatch" style="display:block"><i style="display:inline-block;height:12px;width:var(${t});background:var(--color-accent);border:0;border-radius:0"></i> ${t}</span>`).join('')}</div>`,
  },
  {
    id: 'buttons', name: 'Toolbar and buttons',
    when: 'Runs an action. <code>…</code> at the end if a dialog follows. One primary button per app: <i>Open…</i>. <i>Unavailable</i> looks grey, but a click still says what is missing; <i>disabled</i> does nothing. The toolbar is one row that scrolls sideways and never wraps.',
    html: row('primary', '<button type="button" class="toolbar__button toolbar__button--primary">Open…</button><span class="toolbar__file">card.png</span>')
      + row('normal', '<button type="button" class="toolbar__button">Image edges</button><button type="button" class="toolbar__button toolbar__button--icon" title="Help (?)" aria-label="Help">?</button>')
      + row('label and value', '<button type="button" class="toolbar__button"><span class="combo-button__label">Save:</span> PNG</button>')
      + row('active', '<button type="button" class="toolbar__button toolbar__button--active" aria-pressed="true">Hint</button>')
      + row('attention', '<button type="button" class="toolbar__button toolbar__button--attention">Detect</button>')
      + row('unavailable', '<button type="button" class="toolbar__button toolbar__button--unavailable">Annotate</button>')
      + row('disabled', '<button type="button" class="toolbar__button" disabled>Clear</button>'),
    code: '<button type="button" class="toolbar__button" data-action="clear" title="Remove all points">Clear</button>',
  },
  {
    id: 'apps', name: 'App switcher',
    when: 'The first button of every toolbar: the icon of this app, and a list of all with real links, with the library (<code>LIBRARY</code>) and the home screen at the end. A new app goes into <code>APPS</code> in <code>ui/components.js</code>. Ask before leaving only if something would be lost.',
    html: row('in line art', '<div class="app-switcher" data-combo="apps"></div>'),
    code: "createAppSwitcher(root, 'lineart', async () => !marks.length || await askToLeave());",
    run(demo, page) {
      createAppSwitcher($(demo, '.app-switcher'), 'lineart', async () => {
        const answer = await page.dialog.ask({ title: 'Leave the gallery?', message: 'An app asks like this if something would be lost.', buttons: [{ label: 'Leave', value: 'leave', primary: true }, { label: 'Stay here', value: '' }] });
        return answer === 'leave';
      });
    },
  },
  {
    id: 'continue', name: 'Continue in',
    when: 'Before <i>Save:</i> in every app. It keeps what the app shows in the library and goes on with it elsewhere, or stays; the open picture is kept too, as its beginning. The menu says whether the result is there already. Nothing else in an app stores a picture in the library. The start of an app calls <code>openItem</code>, which opens the picture that the address names (<code>?item=</code>), and opening another file calls <code>forgetItem</code>.',
    html: row('ready', '<div class="combo-button" data-combo="continue" data-example="ready"></div>') + row('disabled', '<div class="combo-button" data-combo="continue" data-example="disabled"></div>'),
    code: "const continueIn = createContinueIn(root, 'bleed', { shown: () => (card ? { what: 'The card with its bleed', noun: 'card', source: file, made: { key: JSON.stringify(settings), label: '3 mm bleed' }, file: makePNG } : null), toasts });\ncontinueIn.setDisabled(!card);",
    run(demo, page) {
      const source = new File(['example'], 'example.png', { type: 'image/png' });
      createContinueIn($(demo, '[data-example="ready"]'), 'bleed', { toasts: page.toasts, shown: () => ({ what: 'The card with its bleed', noun: 'card', source, made: { key: '3' },
        file: async () => { page.toasts.show('Here the app makes its picture; the gallery keeps none.'); return null; } }) }).setDisabled(false);
      createContinueIn($(demo, '[data-example="disabled"]'), 'bleed', { toasts: page.toasts, shown: () => null });
    },
  },
  {
    id: 'combo', name: 'Combo button and split button',
    when: 'Combo: a click takes the next of a few modes, <code>▾</code> lists all with an explanation each. Split: a click runs the shown action, <code>▾</code> lists its variants. The label is muted, the value is not. In a list of more than about ten entries, <code>group</code> sets headings and turns the explanations into tooltips; a <code>note</code> stands below a name that does not explain itself. Icons come from the app’s table under the name in <code>data-combo</code>.',
    html: row('combo', combo('aid')) + row('split', combo('export')) + row('disabled', combo('place')) + REPORT,
    code: `const view = createComboButton(root, { label: 'View', key: 'V', options: [{ value: 'result', label: 'Result', title: 'The drawing' }], onSelect });
createComboButton(root, { label: 'Save', split: true, more: 'other files', options, onSelect });
view.set('result');   view.setDisabled(true);`,
    run(demo) {
      const set = (/** @type {string} */ v) => { cycle.set(v); report(demo, `Aid: ${v}`); };
      const cycle = createComboButton($(demo, '[data-combo="aid"]'), {
        label: 'Aid', options: [{ value: 'off', label: 'Off', title: 'No aid' }, { value: 'outside', label: 'Fade outside', title: 'Darkens the photo around the card' },
          { value: 'inside', label: 'Fade card', title: 'Darkens the card' }], onSelect: set,
      });
      createComboButton($(demo, '[data-combo="export"]'), {
        label: 'Save', split: true, options: [{ group: 'Picture', value: 'png', label: 'PNG', title: 'The picture' }, { group: 'Data', value: 'json', label: 'JSON', title: 'The points of the edges, to go on later' },
          { group: 'Data', value: 'settings', label: 'Settings', title: 'All settings as JSON. Open the file to use them again', note: 'JSON, open it to use them again' }],
        onSelect: (v) => report(demo, `Saved as ${v} (not really)`),
      });
      createComboButton($(demo, '[data-combo="place"]'), { label: 'Add', options: FRUIT, onSelect: () => {} }).setDisabled(true);
    },
  },
  {
    id: 'mode', name: 'Mode switch',
    when: 'Two or three work modes of one app that share the open picture, but differ in what a click does and in the side panel. All are visible, unlike in a combo button. What only changes the view of the picture is no mode, and what needs another picture is another app. With the keyboard: the arrow keys.',
    html: row('switch', '<div class="mode-switch" data-role="mode"></div>') + REPORT,
    code: `const mode = createModeSwitch(root, { label: 'Mode', key: 'A', options: [{ value: 'draw', label: 'Drawing', title: 'Make the drawing' }, { value: 'look', label: 'Analysis', title: 'Look at the card' }], onSelect });
mode.set('look');`,
    run(demo) {
      createModeSwitch($(demo, '[data-role="mode"]'), { label: 'Mode', options: [{ value: 'draw', label: 'Drawing', title: 'Make the drawing' }, { value: 'look', label: 'Analysis', title: 'Look at the card' }],
        onSelect: (v) => report(demo, `Mode: ${v}`) });
    },
  },
  {
    id: 'check', name: 'Button with a checklist',
    when: 'Several switches that are independent of each other. With <code>keepOpen</code> the list stays open while entries are switched. The button is marked while any entry is on.',
    html: row('checklist', combo('show')) + REPORT,
    code: 'createCheckButton(root, { label, title, options, isChecked: (v) => state[v], onToggle: (v) => {…}, keepOpen: true }).update();',
    run(demo) {
      const on = new Set(['points']);
      const button = createCheckButton($(demo, '[data-combo="show"]'), {
        label: 'Show', title: 'What is drawn', keepOpen: true, isChecked: (v) => on.has(v),
        options: [{ value: 'points', label: 'Points', title: 'The points of the edges' }, { value: 'lines', label: 'Lines', title: 'The lines through them' }],
        onToggle(v) { if (!on.delete(v)) on.add(v); button.update(); report(demo, `Shown: ${[...on].join(', ') || 'nothing'}`); },
      });
      button.update();
    },
  },
  {
    id: 'history', name: 'Undo and redo',
    when: 'A click takes one step, <code>▾</code> several. Name each step by what the user did, and keep a drag or a held key to one step.',
    html: row('undo, redo', '<div class="toolbar__group"><div class="combo-button" data-history="undo" role="group"></div><div class="combo-button" data-history="redo" role="group"></div></div>') + REPORT,
    code: "const undo = createHistoryButton(root, () => steps.map((label) => ({ label })), (n) => step('undo', n));\nundo.update(steps);   // after each change",
    run(demo) {
      const past = ['smoothing: 4', 'colours: 12', 'preset simple'], future = /** @type {string[]} */ ([]);
      /** @param {string[]} from @param {string[]} to @param {string} n */
      const step = (from, to, n) => { for (let i = n === 'all' ? from.length : Number(n); i > 0; i--) to.unshift(/** @type {string} */ (from.shift())); refresh(); };
      const undo = createHistoryButton($(demo, '[data-history="undo"]'), () => past.map((label) => ({ label })), (n) => step(past, future, n));
      const redo = createHistoryButton($(demo, '[data-history="redo"]'), () => future.map((label) => ({ label })), (n) => step(future, past, n));
      $(demo, '[data-action="undo"]').addEventListener('click', () => step(past, future, '1'));
      $(demo, '[data-action="redo"]').addEventListener('click', () => step(future, past, '1'));
      function refresh() { undo.update(past); redo.update(future); report(demo, `${past.length} steps back, ${future.length} forward`); }
      refresh();
    },
  },
  {
    id: 'menu', name: 'Menu',
    when: 'The list behind every <code>▾</code>, for a button of your own. Entries can be headings, notes or disabled with the reason in their text. An outside click only closes it: ask <code>anyPopupOpen()</code> before a click on the picture does something.',
    html: row('menu', '<button type="button" class="toolbar__button" data-role="open-menu" aria-haspopup="menu" aria-expanded="false">Detection ▾</button>') + REPORT,
    code: "createPopupMenu(root, toggle, 'Detection', onPick, () => [{ value: 'load', label: 'Load…', text: 'What it does', mod: 'disabled' }]);",
    run(demo) {
      const button = $(demo, '[data-role="open-menu"]');
      createPopupMenu(button, button, 'Detection', (v) => report(demo, `Chosen: ${v}`), () => [
        { value: '', label: 'Heading', text: '3', mod: 'heading' },
        { value: 'check', label: 'Check', text: 'Look again now', icon: menuIcon('detect', 'check') },
        { value: 'source:browser', label: 'In this browser', text: 'The chosen entry', mod: 'selected', icon: menuIcon('detect', 'source:browser') },
        { value: 'models', label: 'Optional models…', text: 'Greyed out, and why', mod: 'disabled', icon: menuIcon('detect', 'models') },
        { value: '', label: 'A note, not choosable', mod: 'note' },
      ]);
    },
  },
  {
    id: 'object-menu', name: 'Menu of an object',
    when: 'One menu for the <code>⋮</code> of many objects, e.g. the rows of a list. It opens at the clicked button, which may be drawn again at any time. A second click closes it.',
    html: row('two objects', ['Apple', 'Pear'].map((f) => `${f} <button type="button" class="toolbar__button toolbar__button--icon" data-fruit="${f}" aria-haspopup="menu" aria-label="${f}: menu">⋮</button>`).join(' ')) + REPORT,
    code: "const menu = createObjectMenu('project', 'Project', (id) => [{ value: 'remove', label: 'Remove project' }], (id, value) => {…});\nmenu.toggle(button, id);",
    run(demo) {
      const menu = createObjectMenu('fruit', 'Fruit', (id) => [{ value: 'eat', label: `Eat the ${id.toLowerCase()}` }, { value: 'keep', label: 'Keep it' }], (id, v) => report(demo, `${id}: ${v}`));
      for (const b of $$(demo, '[data-fruit]')) b.addEventListener('click', () => menu.toggle(b, b.dataset.fruit));
    },
  },
  {
    id: 'icons', name: 'Menu icons',
    when: '21 × 14 px in front of an entry’s name, never instead of it. Drawn on 30 × 20 units with the shapes of <code>ui/icons.js</code>; no text in them. An app adds its own with <code>registerIcons</code>. Shown by menu and entry.',
    html: '',
    code: "registerIcons({ view: { result: rect(8, 1, 14, 18, 1, 'none', WHITE) } });   // for data-combo=\"view\"",
    run(demo) {
      demo.innerHTML = iconNames().map(([menu, names]) => row(esc(menu), names.map((n) => `<span class="gallery__icon">${menuIcon(menu, n)} ${esc(n)}</span>`).join(''))).join('');
    },
  },
  {
    id: 'chip', name: 'Backend chip',
    when: 'Where the work is done, with the choices in its <code>▾</code>. One ring around the dot for all running work; nothing moves when it comes and goes.',
    html: ['connected', 'reconnecting', 'offline', 'browser'].map((s) => row(s, `<div class="toolbar__group backend-group" data-chip="${s}" role="group"><button type="button" class="backend-group__status"><span class="backend-group__dot" aria-hidden="true"></span><span class="backend-group__label"></span></button><span class="detect-busy" role="status" hidden></span><button type="button" class="backend-group__menu" aria-haspopup="menu" aria-expanded="false">▾</button></div>`)).join('')
      + row('ring', '<label><input type="checkbox" data-role="busy"> working</label> <label><input type="checkbox" data-role="pct"> with progress</label>') + REPORT,
    code: "const chip = createBackendChip(el, toggle, { label, onCheck, onMenu, items });\nchip.update({ status: 'connected', browser: false, text: 'backend', title: 'Click to check now' });\nupdateBusyRing(ring, { busy: true, pct: 40 });",
    run(demo) {
      for (const el of $$(demo, '[data-chip]')) {
        const s = el.dataset.chip, browser = s === 'browser';
        createBackendChip(el, $(el, '.backend-group__menu'), {
          label: 'Where', onCheck: () => report(demo, `${s}: checked`), onMenu: (v) => report(demo, `${s}: ${v}`),
          items: () => [{ value: 'check', label: 'Check the backend', text: 'Ask it again', icon: menuIcon('detect', 'check') }],
        }).update({ status: browser ? 'static' : s, browser, text: browser ? 'in browser' : s, title: `The state “${s}”` });
      }
      const busy = $(demo, '[data-role="busy"]'), pct = $(demo, '[data-role="pct"]');
      const show = () => { for (const r of $$(demo, '.detect-busy')) updateBusyRing(r, { busy: busy.checked, pct: pct.checked ? 40 : null, text: 'Working' }); };
      busy.addEventListener('change', show);
      pct.addEventListener('change', show);
    },
  },
  {
    id: 'busy', name: 'Busy label',
    when: 'Says on the picture what is running, together with the ring of the chip, in every app that takes longer than a moment. It is at the top right, and at the bottom right where that corner is taken: by a small preview there, in a window up to 1250 px and on a phone. It moves nothing, and clicks go through it. Name a step only if it can be read (about a second); short ones share a name.',
    html: `<div class="gallery__things"><label><input type="checkbox" data-role="working" checked> working</label> <label><input type="checkbox" data-role="loading"> loading</label> <label><input type="checkbox" data-role="preview"> small preview at the top right</label></div>
      <div class="viewer" style="height:190px"><section class="mini-preview" aria-label="Live preview"><header class="mini-preview__header"><span class="mini-preview__title">Preview</span></header></section>
      <p class="viewer__busy" data-role="label" hidden></p></div>`,
    code: '<p class="viewer__busy" data-role="busy" hidden></p>   <!-- in the .viewer -->\n\nupdateBusyLabel(el, { busy: true, text: \'Drawing…\' });\nupdateBusyLabel(el, { busy: true, text: \'Drawing…\', loading: 0.4 });   // while the Python runtime loads: "Loading: 40 %"',
    run(demo) {
      const on = (/** @type {string} */ role) => /** @type {HTMLInputElement} */ ($(demo, `[data-role="${role}"]`)).checked;
      const show = () => {
        $(demo, '.mini-preview').classList.toggle('mini-preview--visible', on('preview'));
        updateBusyLabel($(demo, '[data-role="label"]'), { busy: on('working'), text: 'Drawing…', loading: on('loading') ? 0.4 : null });
      };
      demo.addEventListener('change', show);
      show();
    },
  },
  {
    id: 'panel', name: 'Side panel',
    when: 'Settings, output and information beside the picture, as tabs (the arrow keys change between them). It folds (key <kbd>P</kbd>); below 800 px it is under the picture.',
    html: `<aside class="side-panel" data-role="panel" style="height:200px"><div class="side-panel__tabs"><button type="button" class="side-panel__collapse" data-role="collapse" aria-expanded="true"></button>
      <div class="side-panel__tab-list" role="tablist" aria-label="Side panel"><button type="button" class="side-panel__tab" data-tab-button="one">Settings</button><button type="button" class="side-panel__tab" data-tab-button="two">Layers</button></div></div>
      <section class="side-panel__section" data-tab="one">First tab</section><section class="side-panel__section" data-tab="two" hidden>Second tab</section></aside>`,
    code: "const side = createSidePanel(root, (tab) => {…});   // '' while folded\nside.show('settings');   side.toggle();",
    run(demo) { createSidePanel($(demo, '[data-role="panel"]'), () => {}).show('one'); },
  },
  {
    id: 'settings', name: 'Settings',
    when: 'One row per setting with its value, made from a list of fields. <code>↺</code> only while it differs from the default, in a column of its own, so nothing moves. The <code>?</code> opens the explanation below the row, as a finger cannot reach a tooltip; leave it out where the label says it all. <code>field</code> and <code>hint</code> are the plain parts for other layouts.',
    html: `<div style="max-width:316px"><h3 class="setting-heading">A group</h3><div class="quick-settings__presets"><button type="button" class="quick-settings__preset">Simple</button><button type="button" class="quick-settings__preset quick-settings__preset--on">Balanced</button><button type="button" class="quick-settings__preset">Detailed</button></div>
      ${/** @type {import('../ui/components.js').SettingField[]} */ ([
    { name: 'g-range', kind: 'range', label: 'Smoothing', title: 'More rounds remove texture and shading', min: 0, max: 10, by: 1 },
    { name: 'g-number', kind: 'number', label: 'Sampled border', title: 'Empty: 2 % of the card width', min: 1, max: 200, by: 1, unit: 'px', empty: 'auto' },
    { name: 'g-check', kind: 'check', label: 'Find the subject', title: 'Off: the whole picture is drawn alike' },
    { name: 'g-select', kind: 'select', label: 'Corners', title: '', options: [['auto', 'automatic'], ['none', 'already square']] },
  ]).map(settingRow).join('')}
      <div class="setting setting--select"><span class="setting__label">With icons</span><div class="combo-button" data-combo="guides" role="group" aria-label="With icons"></div><span></span></div>
      <div class="setting setting--range setting--off"><label class="setting__label" for="g-off">Not available</label><input id="g-off" type="range" disabled><output>–</output><span></span></div>
      <p class="hint">An explanation in small text.</p><p class="hint hint--warn">A warning that belongs to a setting.</p></div>`,
    code: "root.innerHTML = FIELDS.map(settingRow).join('');   // {name, kind, label, title, …}, see SettingField\ncreateSettingHelp(root);                            // the ? of all rows",
    run(demo) {
      createSettingHelp(demo);
      const list = createComboButton($(demo, '[data-combo="guides"]'), { label: 'With icons', list: true, onSelect: (v) => list.set(v),
        options: [{ value: 'cut', label: 'Cut line', title: 'In place of a select when the entries have icons' }, { value: 'safe', label: 'Safe area' }] });
      const range = $(demo, '[name="g-range"]'), out = $(demo, 'output'), reset = $(demo, '[data-reset="g-range"]');
      const show = () => { out.textContent = range.value; reset.hidden = range.value === '3'; };
      range.addEventListener('input', show);
      reset.addEventListener('click', () => { range.value = '3'; show(); });
      range.value = '3';
      show();
    },
  },
  {
    id: 'stage', name: 'Movable picture',
    when: 'Drag, wheel, trackpad, pinch, <i>Fit</i> and the minimap for anything with a size. The page paints it; <code>grab</code> lets something in it be dragged instead. The picker has its own viewer.',
    html: '<div class="viewer gallery__stage" data-role="stage"><canvas class="viewer__canvas"></canvas></div>' + REPORT,
    code: "const stage = createPanZoom(viewer, canvas, { get: () => ({ key: picture, w, h, pixel: 1 }), paint(ctx, { scale, left, top }) {…}, onClick });\nstage.draw();   stage.fit();   stage.zoom(1.25);",
    run(demo) {
      const root = $(demo, '[data-role="stage"]');
      createPanZoom(root, $(root, 'canvas'), {
        get: () => ({ key: 'demo', w: 630, h: 880, pixel: 1 }),
        paint(ctx, { scale, left, top }) {
          const css = getComputedStyle(document.documentElement);
          ['--edge-top', '--edge-right', '--edge-bottom', '--edge-left'].forEach((name, i) => {
            ctx.fillStyle = css.getPropertyValue(name);
            ctx.fillRect(left + scale * i * 40, top + scale * i * 40, scale * (630 - i * 80), scale * (880 - i * 80));
          });
        },
        onClick: (p) => report(demo, `Click at ${Math.round(p.x)}, ${Math.round(p.y)}`),
      }).fit();
    },
  },
  {
    id: 'loupe', name: 'Magnifier',
    when: 'While something is dragged that has to be placed exactly. It stays beside the mouse, and above a finger. The page paints what is around the place; the crosshair marks it.',
    html: '<div class="viewer" style="height:190px" data-role="area"></div>',
    code: "const loupe = createLoupe(viewer, (ctx, size, dpr, place) => {…});\nloupe.place(pointer, e.pointerType, { w, h });   loupe.draw(place);   loupe.show(true);",
    run(demo) {
      const area = $(demo, '[data-role="area"]');
      const loupe = createLoupe(area, (ctx, size, _dpr, /** @type {{x: number, y: number}} */ p) => {
        ctx.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue('--color-accent');
        ctx.lineWidth = 3;
        for (let k = -4; k <= 4; k++) { const x = size / 2 + 40 * k - (4 * p.x) % 40; ctx.strokeRect(x, 40 - (4 * p.y) % 40, 40, size); }
      });
      area.addEventListener('pointermove', (/** @type {PointerEvent} */ e) => {
        const r = area.getBoundingClientRect(), p = { x: e.clientX - r.left, y: e.clientY - r.top };
        loupe.place(p, e.pointerType, { w: r.width, h: r.height });
        loupe.draw(p);
        loupe.show(true);
      });
      area.addEventListener('pointerleave', () => loupe.show(false));
    },
  },
  {
    id: 'measure', name: 'Measuring panel',
    when: 'The floating panel of the measuring tools, over the picture at the top left, shown and hidden by the ruler button of the toolbar. It writes its own content. The keys are the same in every app: <kbd>G</kbd>, <kbd>M</kbd>, <kbd>Z</kbd>, <kbd>X</kbd>, <kbd>C</kbd>. An app does not create it itself: <code>createMeasuring</code> in <code>ui/measure.js</code> does, with the drawing, the magnifier and the keys. Flat cards also have mm.',
    html: '<div class="viewer" style="height:190px"><section class="measure-panel" aria-label="Measuring"></section></div>' + REPORT,
    code: 'const measuring = createMeasuring(section, button, {…});\ncreatePanZoom(viewer, canvas, measuring.wrap({ get, paint, … }));',
    run(demo) {
      const panel = createMeasurePanel($(demo, '.measure-panel'), (action, _el, value) => report(demo, `${action}${value ? `: ${value}` : ''}`), { readout: 'Position under the pointer', off: 'clicks do nothing else' });
      panel.update({ measure: { on: true, mode: 'distance', points: [{ x: 10, y: 20 }, { x: 118, y: 65 }] }, grid: 'auto', loupe: false, cross: true, reference: { mmPerPx: 63 / 750 }, pointer: null, scale: 1 });
    },
  },
  {
    id: 'preview', name: 'Small preview',
    when: 'A small live picture of the result of what is done on the large one, such as the straightened card or the content of the selected box. It is moved by its header and folds. With <code>mini-preview--left</code> it is at the top left instead of the right, with <code>mini-preview--fitting</code> as wide as its picture, which lets clicks through.',
    html: `<div class="viewer" style="height:190px"><section class="mini-preview mini-preview--fitting mini-preview--left" aria-label="Live preview"><header class="mini-preview__header"><span class="mini-preview__title">Preview</span>
      <button type="button" class="mini-preview__toggle" title="Collapse" aria-label="Small preview" aria-expanded="true">▾</button></header>
      <canvas class="mini-preview__canvas"></canvas><p class="mini-preview__empty">nothing selected</p></section></div>`,
    code: 'const preview = createMiniPreview(root, (canvas) => {…; return true;});   // false: nothing to show, null: hidden\npreview.update();',
    run(demo) {
      createMiniPreview($(demo, '.mini-preview'), (canvas) => {
        canvas.width = 160;
        canvas.height = 90;
        const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
        ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--color-accent');
        ctx.fillRect(20, 20, 120, 50);
        return true;
      }).update();
    },
  },
  {
    id: 'files', name: 'Opening files',
    when: 'The file dialog, drop and paste in one call. The area needs the block <code>viewer</code>, which is marked while a file is over it.',
    html: '<div class="viewer" style="height:90px" data-role="area"><div class="viewer__empty"><p class="viewer__empty-title">Drop or paste a picture</p></div></div><input type="file" data-role="input" hidden>' + REPORT,
    code: "acceptFiles(viewer, input, (files) => openFile(files[0]));",
    run(demo) { acceptFiles($(demo, '[data-role="area"]'), $(demo, '[data-role="input"]'), (files) => report(demo, files.map((f) => f.name).join(', '))); },
  },
  {
    id: 'toast', name: 'Messages',
    when: 'For results: 3.5 s, longer for errors, 10 s with <i>Undo</i>. A decision needs a dialog, guidance the status bar.',
    html: ['info', 'ok', 'error'].map((k) => row(k, `<button type="button" class="toolbar__button" data-toast="${k}">Show</button>`)).join('') + row('with Undo', '<button type="button" class="toolbar__button" data-undo>Remove</button>') + REPORT,
    code: "const toasts = createToasts(root);\ntoasts.show('Saved card.png', 'ok');   toasts.show('Could not read card.png', 'error', 9000);\ntoasts.show('Removed card.png', 'info', 10000, { label: 'Undo', run: undo });",
    run(demo, { toasts }) {
      for (const b of $$(demo, '[data-toast]')) b.addEventListener('click', () => toasts.show(`A message of the kind “${b.dataset.toast}”`, b.dataset.toast));
      $(demo, '[data-undo]').addEventListener('click', () => { report(demo, 'Removed'); toasts.show('Removed', 'info', 10000, { label: 'Undo', run: () => report(demo, 'Brought back') }); });
    },
  },
  {
    id: 'dialog', name: 'Dialog',
    when: 'Only when a decision is needed, or for the help. Never open a dialog from a dialog. The focus returns to the button that opened it. With <code>html</code>, a question has more content; a button in it with a <code>value</code> is an answer too, <code>data-primary</code> gives it the focus.',
    html: row('ask, with more to choose, info, prompt, form', ['ask', 'choice', 'info', 'prompt', 'form'].map((k) => `<button type="button" class="toolbar__button" data-dialog="${k}">${k}</button>`).join('')) + REPORT,
    code: "const dialog = createDialog(element);\nconst answer = await dialog.ask({ title, message, buttons: [{ label: 'Download', value: 'yes', primary: true }, { label: 'Cancel', value: '' }] });\nawait dialog.info('Help', html);   await dialog.prompt({ title, message, confirm: 'Save' });\nconst { value, checked, texts } = await dialog.form({ title, html, buttons, check: ({ texts }) => (texts.name ? '' : 'It needs a name.') });   // also panel",
    run(demo, { dialog }) {
      const open = /** @type {Record<string, () => Promise<any>>} */ ({
        ask: () => dialog.ask({ title: 'Restore the points?', message: 'There are saved points for this picture.', warnings: ['They are older than the picture.'], buttons: [{ label: 'Restore', value: 'yes', primary: true }, { label: 'Start empty', value: 'no' }] }),
        choice: () => dialog.ask({ title: 'Open photo.jpg', html: '<p class="dialog__message"><button class="toolbar__button" value="one" data-primary>First app</button> <button class="toolbar__button" value="two">Second app</button></p>', buttons: [{ label: 'Cancel', value: '' }] }),
        info: () => dialog.info('Help', '<div class="help"><div class="help__column"><h3 class="help__heading">Keys</h3><ul class="help__list help__list--plain"><li><kbd>F</kbd> fits the picture</li></ul></div></div>'),
        prompt: () => dialog.prompt({ title: 'Note', message: 'What is unusual about this picture?', confirm: 'Save' }),
        form: async () => {
          const { value, checked, texts } = await dialog.form({ title: 'Save as', narrow: true, html: '<label class="preset-form__field">Name <input class="dialog__input" type="text" name="name" data-first></label><label class="preset-form__check"><input type="checkbox" name="notes" checked> <span>With the notes</span></label>',
            buttons: [{ label: 'Save', value: 'ok', primary: true }, { label: 'Cancel', value: '' }], check: (a) => (a.texts.name ? '' : 'It needs a name.') });
          return value && `${texts.name}${checked.has('notes') ? ', with the notes' : ''}`;
        },
      });
      for (const b of $$(demo, '[data-dialog]')) b.addEventListener('click', async () => report(demo, `Answer: ${(await open[b.dataset.dialog]()) || '(none)'}`));
    },
  },
  {
    id: 'presets', name: 'Presets',
    when: 'The settings of an app under a name, from <code>ui/presets.js</code>: the button stands left of <i>?</i> and <i>i</i>, and the key is <kbd>R</kbd>. The app says which settings it has, how a value reads, and how they are set; what belongs to one picture is never in them. What is only shown is kept apart, as a second choice when saving. If the settings are not steps of <i>Undo</i>, leave out <code>inHistory</code>: the message then has a button for it. The example keeps nothing.',
    html: row('button and window', '<button type="button" class="toolbar__button toolbar__button--icon" data-presets aria-label="Presets"><svg class="toolbar__icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h9M19 6h1M4 12h2M12 12h8M4 18h7M17 18h3" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><g fill="none" stroke="currentColor" stroke-width="2"><circle cx="16" cy="6" r="2.4"/><circle cx="9" cy="12" r="2.4"/><circle cx="14" cy="18" r="2.4"/></g></svg></button>')
      + row('the settings', '<label>Border <input type="number" name="border" min="0" max="20" value="4"></label> <label>Colour <input type="text" name="colour" value="black"></label> <label><input type="checkbox" name="grid"> Grid</label>') + REPORT,
    code: "const presets = createPresets(button, { app: 'bleed', name: 'Print bleed', dialog, toasts, fields, viewFields, defaults, builtIn, current, clean, apply, inHistory: true, maker, shown });\nconst others = await presets.takeFiles(files);   // before other files are opened",
    run(demo, { dialog, toasts }) {
      const field = (/** @type {string} */ name) => /** @type {HTMLInputElement} */ ($(demo, `[name="${name}"]`));
      const current = () => ({ settings: { border: field('border').valueAsNumber || 0, colour: field('colour').value }, view: { grid: field('grid').checked } });
      const kept = new Map(), defaults = current();
      createPresets($(demo, '[data-presets]'), {
        app: 'bleed', name: 'Example', dialog, toasts, defaults, current, maker: () => ({ version: '1.2.3' }), shown: 'The grid',
        fields: [{ name: 'border', label: 'Border', group: 'Size', text: (v) => `${v} px` }, { name: 'colour', label: 'Colour', group: 'Look', text: String }],
        viewFields: [{ name: 'grid', label: 'Grid', group: 'View', text: (v) => (v ? 'on' : 'off') }],
        builtIn: [{ name: 'Wide', note: 'For posters.', settings: { border: 12 } }],
        clean: (parts) => parts,
        apply({ settings, view }, label) {
          if (settings) { field('border').value = settings.border; field('colour').value = settings.colour; }
          if (view) field('grid').checked = view.grid;
          report(demo, `Set: ${label}`);
        },
      }, { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => { kept.set(key, value); } });
    },
  },
  {
    id: 'status', name: 'Status bar',
    when: 'What a click and the keys do right now. One line with a fixed height; the version stands on the right.',
    html: '<div class="status-bar"><span class="status-bar__text" data-role="status"></span><span class="about-meta">v1.2.3</span></div>',
    code: "createStatusBar(root).update([[{ text: 'drag: move' }], [{ kbd: 'F' }, { text: ' fit' }]]);",
    run(demo) { createStatusBar($(demo, '[data-role="status"]')).update([[{ text: 'drag: move' }], [{ text: 'wheel: zoom' }], [{ kbd: 'F' }, { text: ' fit' }]]); },
  },
  {
    id: 'keys', name: 'Key hints',
    when: 'A tap on <kbd>Alt</kbd> shows the keys on the buttons. The same table tells <code>buttonForKey</code> which button a key clicks. Here: tap <kbd>Alt</kbd> while the two buttons are in view.',
    html: '<div class="gallery__row"><button type="button" class="toolbar__button" data-key-demo="a">Aid</button><button type="button" class="toolbar__button" data-key-demo="s">Save</button></div>',
    code: "const KEYS = [{ button: '[data-combo=\"save\"]', key: 'Ctrl+S', press: 's' }];\nconst hints = createKeyHints(KEYS);   const button = buttonForKey(event, KEYS);",
    run() { createKeyHints([{ button: '[data-key-demo="a"]', key: 'A' }, { button: '[data-key-demo="s"]', key: 'Ctrl+S' }]); },
  },
];
