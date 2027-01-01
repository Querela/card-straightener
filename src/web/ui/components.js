// @ts-check
/* The components that the web apps share, one section each; the styles are in components.css under the
 * same names. A component is created on an element of the page (found via data-* hooks), is updated from
 * the outside, and reports what the user does through callbacks. It knows no app: what belongs to one
 * page only is in that page's folder.
 */
import { gridSteps } from '../lib/geometry.js';
import { libraryWaiting } from '../lib/library.js';
import { COPY_FORMATS, GRIDS, MEASURES, readoutText } from '../lib/measure.js';
import { menuIcon } from './icons.js';

/** @param {ParentNode} root @param {string} sel @returns {any} */
const $ = (root, sel) => root.querySelector(sel);
/** @param {ParentNode} root @param {string} sel @returns {any[]} */
const $$ = (root, sel) => [...root.querySelectorAll(sel)];
/** Text for HTML. @param {string} s */
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] || c);

// ==========================================================================
// Section: html — replacing the content of an area without disturbing the user
// ==========================================================================

/** The control that does the same as one that was there before its area was drawn again. @param {ParentNode} root @param {HTMLElement} el @returns {HTMLElement | undefined} */
function sameControl(root, { dataset: { action, panelAction, value } }) {
  return action || panelAction ? $$(root, '[data-action], [data-panel-action]').find((x) => x.dataset.action === action && x.dataset.panelAction === panelAction && x.dataset.value === value) : undefined;
}

/**
 * Sets the HTML of a panel with controls in it that is rebuilt on every state change (a backend ping, a
 * finished detection). A click needs the same element at press and release, so nothing is replaced when
 * the HTML is the same, nor while a pointer is down in the panel (then after the click). Open <details>
 * stay open, and the keyboard focus stays on its control.
 * `drawn` is called after each replacement, for what is not in the HTML (marks, scroll positions).
 * @param {HTMLElement} root @param {() => void} [drawn] @returns {(html: string) => void}
 */
function htmlUpdater(root, drawn = () => {}) {
  let shown = '';
  /** @type {string | null} the newest HTML that waits for the release */
  let waiting = null;
  let pressed = false;
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let releasing;

  /** @param {string} html */
  function set(html) {
    if (pressed) { waiting = html; return; }
    if (html === shown) return;
    shown = html;
    const open = $$(root, 'details').map((d) => /** @type {any} */ (d).open);
    const active = /** @type {HTMLElement | null} */ (root.contains(document.activeElement) ? document.activeElement : null);
    root.innerHTML = html;
    $$(root, 'details').forEach((d, i) => { /** @type {any} */ (d).open = !!open[i]; });
    if (active) sameControl(root, active)?.focus({ preventScroll: true });
    drawn();
  }

  /** @param {any} e */
  function release(e) {
    if (!pressed) return;
    clearTimeout(releasing);
    releasing = setTimeout(() => { // after the click, which on touch screens does not follow the release at once
      pressed = false;
      if (waiting !== null) { const html = waiting; waiting = null; set(html); }
    }, e.pointerType === 'mouse' ? 0 : 50);
  }
  root.addEventListener('pointerdown', () => { clearTimeout(releasing); pressed = true; });
  for (const type of ['pointerup', 'pointercancel']) window.addEventListener(type, release, true);
  return set;
}

// ==========================================================================
// Section: combo-button — click cycles through options, ▾ opens the list (block: combo-button)
// ==========================================================================

/** The ▾ lists that are open now (any combo button, the image list, the detection menu). */
const openPopups = new Set();

/** True while a ▾ list is open: a tap on the photo then only closes it, it places nothing. */
function anyPopupOpen() {
  return openPopups.size > 0;
}

/**
 * The ▾ list of a combo button. It lives in <body>: the toolbar scrolls horizontally on
 * phones and would clip it.
 * @param {HTMLElement} root the .combo-button (anchor) @param {HTMLElement} toggle the ▾ button
 * @param {string} label @param {(value: string) => void} onPick
 * @param {() => {value: string, label: string, text?: string, mod?: string, icon?: string, href?: string}[]} [itemsOnOpen] rebuild the items when opening
 * @param {HTMLElement} [head] fixed content above the items (e.g. filters); it stays when the list scrolls. A field in it with
 *   data-first gets the focus, but not on a touch screen, where the keyboard would cover the list
 * @param {boolean} [keepOpen] a checklist: picking flips an entry, the menu stays open with the items rebuilt
 * @param {() => HTMLElement} [at] what the list stands at, if not at `root`
 */
function createPopupMenu(root, toggle, label, onPick, itemsOnOpen, head, keepOpen, at = () => root) {
  const menu = document.createElement('div');
  menu.className = 'combo-button__menu';
  menu.setAttribute('role', 'menu');
  menu.setAttribute('aria-label', label);
  menu.dataset.combo = root.dataset.combo || '';
  menu.hidden = true;
  if (head) menu.appendChild(head);
  const list = document.createElement('div');
  list.className = 'combo-button__list';
  menu.appendChild(list);
  document.body.appendChild(menu);

  /**
   * Items; mod 'heading' is a group title and 'note' a line of text, both not choosable; mod 'disabled' is shown greyed out and cannot be
   * chosen (its text says why); `check` makes a checkbox entry; `icon` (HTML, from menuIcon) stands in front of the label;
   * `href` makes a real link, which also opens in a new tab; `tip` is a tooltip, instead of the text in a long list.
   * @param {{value: string, label: string, text?: string, tip?: string, mod?: string, check?: boolean, icon?: string, href?: string}[]} items
   */
  function setItems(items) {
    list.innerHTML = items.map((o) => o.mod === 'heading'
      ? `<div class="combo-button__heading" role="presentation">${o.icon || ''}${esc(o.label)}${o.text ? ` <span class="combo-button__heading-count">${esc(o.text)}</span>` : ''}</div>`
      : o.mod === 'note' ? `<div class="combo-button__note" role="presentation">${esc(o.label)}</div>`
      : o.href ? `<a class="combo-button__option${o.mod ? ` combo-button__option--${o.mod}` : ''}" role="menuitem" href="${esc(o.href)}" data-value="${esc(o.value)}"${o.mod === 'selected' ? ' aria-current="page"' : ''}>`
      + `${o.icon || ''}<span class="combo-button__option-label">${esc(o.label)}</span>${o.text ? `<span class="combo-button__option-text">${esc(o.text)}</span>` : ''}</a>`
      : `<button type="button" class="combo-button__option${o.mod ? ` combo-button__option--${o.mod}` : ''}"`
      + ` role="${o.check === undefined ? 'menuitemradio' : 'menuitemcheckbox'}" aria-checked="${!!o.check}" data-value="${esc(o.value)}"${o.tip ? ` title="${esc(o.tip)}"` : ''}${o.mod === 'disabled' ? ' disabled aria-disabled="true"' : ''}>`
      + `<span class="combo-button__option-label">${o.icon || ''}${esc(o.label)}</span>${o.text ? `<span class="combo-button__option-text">${esc(o.text)}</span>` : ''}</button>`).join('');
  }

  /** Below the button, or above it if the list does not fit below and there is more room. A longer list scrolls. */
  function place() {
    const r = at().getBoundingClientRect(), scrolled = menu.scrollTop;
    menu.style.left = `${Math.max(4, Math.min(r.left, innerWidth - menu.offsetWidth - 4))}px`;
    const GAP = 4, below = innerHeight - r.bottom - 2 * GAP, above = r.top - 2 * GAP;
    menu.style.maxHeight = '';
    const up = menu.scrollHeight + 2 > below && above > below; // 2: its border
    menu.style.maxHeight = `${Math.max(80, up ? above : below)}px`;
    menu.style.top = `${up ? r.top - GAP - menu.offsetHeight : r.bottom + GAP}px`;
    menu.scrollTop = scrolled;
  }

  const first = () => (matchMedia('(pointer: coarse)').matches ? null : /** @type {HTMLElement | null | undefined} */ (head?.querySelector('[data-first]')));

  /** @param {boolean} on */
  function open(on) {
    if (on) { // while a window is open, nothing outside of it can be clicked
      const host = at().closest('dialog[open]') || document.body;
      if (menu.parentElement !== host) host.append(menu);
      if (host !== document.body) host.addEventListener('close', () => open(false), { once: true });
    }
    if (on && itemsOnOpen) setItems(itemsOnOpen());
    menu.hidden = !on;
    if (on) openPopups.add(menu); else openPopups.delete(menu);
    toggle.setAttribute('aria-expanded', String(on));
    root.classList.toggle('combo-button--open', on);
    if (!on) return;
    menu.scrollTop = 0;
    place();
    if (first()) { first()?.focus(); return; }
    const sel = /** @type {HTMLElement | null} */ (menu.querySelector('.combo-button__option--selected') || menu.querySelector('[data-value]'));
    if (sel) sel.focus();
  }

  toggle.addEventListener('click', () => open(menu.hidden === true));
  menu.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement} */ (e.target).closest('[data-value]');
    if (!el || el.hasAttribute('disabled')) return;
    const v = /** @type {string} */ (/** @type {HTMLElement} */ (el).dataset.value);
    if (keepOpen && itemsOnOpen) { // flip it, show the new state, stay on the same entry
      onPick(v);
      setItems(itemsOnOpen());
      const again = first() || /** @type {HTMLElement | null} */ ([...list.querySelectorAll('[data-value]')].find((x) => /** @type {HTMLElement} */ (x).dataset.value === v) || null);
      if (again) again.focus();
      return;
    }
    open(false);
    toggle.focus(); // not the hidden item: its keydown handler would swallow Esc meant for the app
    onPick(v);
  });
  menu.addEventListener('mousedown', (e) => { // a click on plain text keeps the focus, so the arrow keys go on working
    if (/** @type {HTMLElement} */ (e.target).closest('.combo-button__note, .combo-button__heading')) e.preventDefault();
  });
  menu.addEventListener('keydown', (e) => {
    if (menu.hidden) return;
    const items = $$(menu, '[data-value]:not([disabled])');
    const i = items.indexOf(document.activeElement);
    if (e.key === 'Escape') { open(false); toggle.focus(); }
    else if (e.key === 'ArrowDown') items[(i + 1) % items.length].focus();
    else if (e.key === 'ArrowUp') items[(i - 1 + items.length) % items.length].focus();
    else return;
    e.preventDefault();
    e.stopPropagation();
  });
  // The menu's own button keeps it open (its click handler decides). Not all of `root`: the detection menu's
  // root is the whole backend group, where Adopt and Annotate have menus of their own.
  const own = toggle.closest('[data-combo], [data-history]') || toggle;
  document.addEventListener('pointerdown', (e) => {
    if (!menu.hidden && !menu.contains(/** @type {Node} */ (e.target)) && !own.contains(/** @type {Node} */ (e.target))) open(false);
  });
  addEventListener('resize', () => open(false));
  // The list is fixed to the window, so it has to follow its button when the page or a part of it (a toolbar on a phone) scrolls.
  addEventListener('scroll', (e) => {
    const area = e.target instanceof Element ? e.target : null; // null: the page
    if (menu.hidden || (area && !area.contains(at()))) return;
    const r = at().getBoundingClientRect(), a = area?.getBoundingClientRect() || { left: 0, top: 0, right: innerWidth, bottom: innerHeight };
    if (r.bottom <= a.top || r.top >= a.bottom || r.right <= a.left || r.left >= a.right) open(false); // out of sight
    else place();
  }, true);
  return { menu, open, setItems, place };
}

/** Words on a button give way to an icon, but only if the toolbar does not fit with them. After each change of a label. @param {HTMLElement} toolbar */
function fitToolbar(toolbar) {
  toolbar.classList.remove('toolbar--tight');
  if (toolbar.scrollWidth > toolbar.clientWidth) toolbar.classList.add('toolbar--tight');
}

/**
 * One menu for many objects, e.g. the ⋮ of the rows of a list, whose buttons may be drawn again at any time.
 * @param {string} name its data-combo @param {string} label
 * @param {(id: string) => Parameters<ReturnType<typeof createPopupMenu>['setItems']>[0]} items of an object
 * @param {(id: string, value: string) => void} onPick
 * @param {{head?: HTMLElement, keepOpen?: boolean}} [more] see `createPopupMenu`
 */
function createObjectMenu(name, label, items, onPick, { head, keepOpen = false } = {}) {
  const at = document.createElement('button'); // stands for the clicked button, without being seen
  let id = '', /** @type {HTMLElement | null} */ button = null, wasOpen = false;
  at.type = 'button';
  at.dataset.combo = name;
  at.className = 'object-menu-anchor';
  at.tabIndex = -1;
  at.setAttribute('aria-hidden', 'true');
  at.ariaLabel = label;
  document.body.append(at);
  /** The button, or the one that took its place when its area was drawn again. */
  const now = () => {
    if (button && !button.isConnected) button = sameControl(document, button) || null;
    return button || at;
  };
  const popup = createPopupMenu(at, at, label, (value) => onPick(id, value), () => items(id), head, keepOpen, now);
  at.addEventListener('focus', () => now().focus()); // the menu gives the focus back
  addEventListener('pointerdown', () => { wasOpen = !popup.menu.hidden; }, true); // this click closes it
  popup.menu.addEventListener('keydown', () => { wasOpen = false; });
  return {
    /** Open it at a button; a second click on the same one closes it. @param {HTMLElement} from @param {string} object */
    toggle(from, object) {
      if (wasOpen && object === id) { wasOpen = false; return; }
      [button, id] = [from, object];
      (from.closest('dialog[open]') || document.body).append(at); // it has to take the focus there
      popup.open(true);
    },
    /** Draw the open list again. */
    refresh() { if (!popup.menu.hidden) { popup.setItems(items(id)); popup.place(); } },
  };
}

/**
 * Undo or redo as a split button: the icon steps once (its data-action reaches the toolbar
 * handler), ▾ lists the history to jump several steps at once, or to either end.
 * @param {HTMLElement} root an empty .combo-button element with data-history="undo" | "redo"
 * @param {() => {label: string, icon?: string}[]} getSteps in order (the next one first), icon as HTML
 * @param {(steps: string) => void} onJump number of steps, or "all"
 */
function createHistoryButton(root, getSteps, onJump) {
  const undo = root.dataset.history === 'undo';
  const verb = undo ? 'Undo' : 'Redo';
  root.innerHTML = `<button type="button" class="combo-button__main combo-button__main--icon" data-role="main" data-action="${undo ? 'undo' : 'redo'}">${undo ? '↶' : '↷'}</button>`
    + `<button type="button" class="combo-button__toggle" data-role="toggle" aria-haspopup="menu" aria-expanded="false" title="${verb} several steps" aria-label="${verb} several steps">▾</button>`;
  const main = $(root, '[data-role="main"]');
  const toggle = $(root, '[data-role="toggle"]');
  const LIST = 25;
  const popup = createPopupMenu(root, toggle, `${verb} history`, onJump, () => {
    const steps = getSteps();
    /** @type {{value: string, label: string, text?: string, mod?: string, icon?: string}[]} */
    const items = steps.slice(0, LIST).map(({ label, icon }, i) => ({ value: String(i + 1), label, text: i ? `${i + 1} steps` : '1 step', icon }));
    if (steps.length > LIST) items.push({ value: '', label: `… ${steps.length - LIST} older`, mod: 'note' });
    items.push({ value: 'all', label: undo ? 'Back to the start' : 'Redo all', text: `all ${steps.length} steps`, mod: 'end', icon: menuIcon('history', undo ? 'start' : 'end') });
    return items;
  });

  /** @param {string[]} labels the next step first */
  function update(labels) {
    const n = labels.length;
    main.disabled = !n;
    toggle.disabled = !n;
    root.classList.toggle('combo-button--disabled', !n);
    main.title = n ? `${verb}: ${labels[0]} (${undo ? 'Ctrl+Z' : 'Ctrl+Y'})` : `Nothing to ${verb.toLowerCase()}`;
    main.setAttribute('aria-label', main.title);
    if (!n) popup.open(false);
  }
  return { update, open: popup.open, menu: popup.menu };
}

/**
 * Entries of a list from the options of a button. With `group` there is a heading above the first of the entries with the same one,
 * the `title` becomes a tooltip, and only a `note` stands below the name, so that a long list stays short.
 * @template {{value: string, label: string, title?: string, group?: string, note?: string}} T
 * @param {T[]} options @param {(option: T) => {mod?: string, check?: boolean, icon?: string}} look what else an entry has
 */
function listItems(options, look) {
  return options.flatMap((o, i) => {
    const item = { value: o.value, label: o.label, ...(o.group ? { tip: o.title, text: o.note } : { text: o.title }), ...look(o) };
    return o.group && o.group !== options[i - 1]?.group ? [{ value: '', label: o.group, mod: 'heading' }, item] : [item];
  });
}

/**
 * A button with a checklist: the button turns on the first entry, ▾ lists all entries with
 * their state (a check mark), and picking one switches it on or off, independently of the others.
 * @param {HTMLElement} root an empty .combo-button element
 * @param {{label: string, title: string, options: {value: string, label: string, title: string, group?: string, note?: string}[],
 *   isChecked: (value: string) => boolean, onMain?: () => void, onToggle: (value: string) => void,
 *   mainHTML?: string, mainAction?: string, keepOpen?: boolean, showValue?: boolean}} opts
 *   `group`, `note`: see `listItems`; `showValue`: the button says after its label what is on; `mainHTML`: an icon instead of the label; `mainAction`: the main part's data-action (the toolbar's handler runs it,
 *   instead of `onMain`); `keepOpen`: the list stays open while entries are switched
 */
function createCheckButton(root, opts) {
  const icon = opts.mainHTML !== undefined;
  root.innerHTML = `<button type="button" class="combo-button__main${icon ? ' combo-button__main--icon' : ''}" data-role="main"`
    + `${opts.mainAction ? ` data-action="${esc(opts.mainAction)}"` : ''}${icon ? ` aria-label="${esc(opts.label)}"` : ''}>${icon ? opts.mainHTML : esc(opts.label)}</button>`
    + `<button type="button" class="combo-button__toggle" data-role="toggle" aria-haspopup="menu" aria-expanded="false" title="${esc(opts.label)}: choose what" aria-label="${esc(opts.label)}: choose what">▾</button>`;
  const main = $(root, '[data-role="main"]');
  const toggle = $(root, '[data-role="toggle"]');
  main.title = opts.title;
  const popup = createPopupMenu(root, toggle, opts.label, opts.onToggle, () => listItems(opts.options, (o) => {
    const on = opts.isChecked(o.value);
    return { mod: on ? 'selected' : undefined, check: on, icon: menuIcon(root.dataset.combo || '', o.value) };
  }), undefined, opts.keepOpen);
  if (opts.onMain) main.addEventListener('click', opts.onMain);
  /** @param {boolean} off */
  function setDisabled(off) {
    main.disabled = off;
    toggle.disabled = off;
    root.classList.toggle('combo-button--disabled', off);
    if (off) popup.open(false);
  }
  let shown = '';
  /** Mark the button while any entry is on. */
  function update() {
    const on = opts.options.filter((o) => opts.isChecked(o.value)).map((o) => o.label);
    root.classList.toggle('combo-button--on', on.length > 0);
    if (!opts.showValue) return;
    const text = on.length ? on.map((l, i) => (i ? l.toLowerCase() : l)).join(', ') : 'Off';
    const html = `<span class="combo-button__label">${esc(opts.label)}:</span> ${esc(text)}`;
    if (html !== shown) { shown = html; main.innerHTML = html; }
  }
  return { setDisabled, update, open: popup.open, menu: popup.menu, main, toggle };
}

/**
 * Three kinds: a cycling toggle (click = next option); with `split`, a split button (click = run the shown
 * option; choosing one in the list runs it and makes it the default); with `list`, a choice in a side panel
 * that replaces a select to show icons (click = open the list; no label on the button, the row has it).
 * @param {HTMLElement} root an empty .combo-button element
 * @param {{label: string, options: {value: string, label: string, title?: string, group?: string, note?: string}[], onSelect: (value: string) => void, onMain?: (value: string) => void, key?: string, split?: boolean, list?: boolean, more?: string}} opts
 *   `group`, `note`: see `listItems`; `onMain`: the main part runs this instead (e.g. a toggle), the list still chooses
 */
function createComboButton(root, opts) {
  const keyHint = opts.key ? ` (${opts.key})` : '';
  if (opts.split) root.classList.add('combo-button--split');
  if (opts.list) root.classList.add('combo-button--list');
  root.innerHTML = `<button type="button" class="combo-button__main" data-role="main"></button>`
    + `<button type="button" class="combo-button__toggle" data-role="toggle" aria-haspopup="menu" aria-expanded="false" title="${esc(opts.label)}: all options" aria-label="${esc(opts.label)}: all options">▾</button>`;
  const main = $(root, '[data-role="main"]');
  const toggle = $(root, '[data-role="toggle"]');
  let value = opts.options[0].value;
  const popup = createPopupMenu(root, toggle, opts.label, (v) => {
    if (opts.split) set(v);
    opts.onSelect(v);
  });
  const { menu, open } = popup;
  const list = () => popup.setItems(listItems(opts.options, (o) => ({ icon: menuIcon(root.dataset.combo || '', o.value) })));
  list();

  main.addEventListener('click', () => {
    if (opts.list) { open(menu.hidden === true); return; }
    if (opts.onMain) { opts.onMain(value); return; } // the main part does something else than choosing (e.g. a toggle)
    if (opts.split) { opts.onSelect(value); return; }
    const i = opts.options.findIndex((o) => o.value === value);
    opts.onSelect(opts.options[(i + 1) % opts.options.length].value);
  });

  const name = opts.label; // on the button; `opts.label` can become longer
  let shownLabel = '', about = '';
  /** @param {string} v */
  function set(v) {
    value = v;
    const o = opts.options.find((x) => x.value === v) || opts.options[0];
    // only when it changes: replacing the label while the button is pressed loses the click
    const html = opts.list ? menuIcon(root.dataset.combo || '', o.value) + esc(o.label) : `<span class="combo-button__label${opts.split ? ' combo-button__label--keep' : ''}">${esc(name)}${about && ` ${about}`}${about ? '' : ':'}</span>${about ? `<span class="combo-button__words"><span class="combo-button__label">:</span> ${esc(o.label)}</span><span class="combo-button__state">${menuIcon(root.dataset.combo || '', o.value)}</span>` : ` ${esc(o.label)}`}`;
    if (html !== shownLabel) { shownLabel = html; main.innerHTML = html; }
    main.title = opts.list ? `${opts.label}: ${o.title || o.label}` : opts.split ? `${opts.label} ${o.label}: ${o.title || ''}${keyHint}. ▾ for ${opts.more || 'other options'}.`
      : `${opts.label}: ${o.title || o.label}. Click for the next option${keyHint}.`;
    for (const el of $$(menu, '[data-value]')) {
      const on = el.dataset.value === v;
      el.classList.toggle('combo-button__option--selected', on);
      el.setAttribute('aria-checked', String(on));
    }
  }
  /** @param {boolean} off */
  function setDisabled(off) {
    main.disabled = off;
    toggle.disabled = off;
    root.classList.toggle('combo-button--disabled', off);
    if (off) open(false);
  }
  /** Other entries, for a choice that depends on something else, and what that is.
   * @param {typeof opts.options} options @param {string} [label] for the tooltip @param {string} [icon] HTML, on the button after its label, which stays; if the toolbar is too narrow, the icon of the entry replaces its words (`fitToolbar`) */
  function setOptions(options, label = opts.label, icon = '') {
    if (label !== opts.label) {
      opts.label = label;
      about = icon;
      toggle.title = `${label}: all options`;
      toggle.setAttribute('aria-label', toggle.title);
      menu.setAttribute('aria-label', label);
      set(value);
    }
    if (options.length === opts.options.length && options.every((o, i) => o === opts.options[i])) return;
    opts.options = options;
    list();
    set(options.some((o) => o.value === value) ? value : options[0].value);
  }
  set(value);
  return { set, setOptions, open, setDisabled, menu, get value() { return value; } };
}

// ==========================================================================
// Section: mode-switch — two or three work modes of one app (block: mode-switch)
// ==========================================================================

/**
 * All modes are visible, and the page looks different in each, so that one always knows which is on.
 * @param {HTMLElement} root an empty .mode-switch element
 * @param {{label: string, options: {value: string, label: string, title: string}[], onSelect: (value: string) => void, key?: string}} opts key: takes the next mode, for the tooltips
 */
function createModeSwitch(root, { label, options, onSelect, key }) {
  root.setAttribute('role', 'radiogroup');
  root.setAttribute('aria-label', label);
  root.innerHTML = options.map((o) => `<button type="button" class="mode-switch__mode" role="radio" data-value="${o.value}" title="${esc(o.title)}${key ? ` (${key})` : ''}">${esc(o.label)}</button>`).join('');
  const buttons = $$(root, '[data-value]');
  let value = '';
  /** @param {string} v */
  function set(v) {
    value = v;
    for (const b of buttons) {
      const on = b.dataset.value === v;
      b.setAttribute('aria-checked', String(on));
      b.tabIndex = on ? 0 : -1; // Tab goes to the chosen one only, the arrow keys to the others
    }
  }
  /** @param {HTMLElement} b */
  const choose = (b) => { const v = b.dataset.value || ''; if (v !== value) { set(v); onSelect(v); } };
  root.addEventListener('click', (e) => { const b = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-value]')); if (b) choose(b); });
  root.addEventListener('keydown', (e) => {
    const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!by) return;
    e.preventDefault();
    const b = buttons[(buttons.findIndex((x) => x.dataset.value === value) + by + buttons.length) % buttons.length];
    choose(b);
    b.focus();
  });
  set(options[0].value);
  return { set, get value() { return value; } };
}

// ==========================================================================
// Section: app-switcher — the way to the other apps, the first button of each toolbar (block: app-switcher)
// ==========================================================================

/** The web apps, for the switcher. The paths are relative to the pages. */
const APPS = [
  { id: 'picker', page: 'picker.html', icon: 'favicon.svg', name: 'Corner picker', text: 'Straighten a photo of a card' },
  { id: 'bleed', page: 'bleed.html', icon: 'favicon-bleed.svg', name: 'Print bleed', text: 'Add a margin for printing and cutting' },
  { id: 'lineart', page: 'lineart.html', icon: 'favicon-lineart.svg', name: 'Line art', text: 'Turn a card into a drawing to colour in' },
  { id: 'info', page: 'info.html', icon: 'favicon-info.svg', name: 'Card info', text: 'See what a card shows, and where' },
];
/** The library is no app with a picture to work on: it has an entry of its own. */
const LIBRARY = { id: 'library', page: 'library.html', icon: 'favicon-library.svg', name: 'Library', text: 'Keep pictures and what you make from them' };
const HOME_ICON = '<svg class="app-switcher__icon" viewBox="0 0 30 30" aria-hidden="true"><path d="M6 15L15 7L24 15M9 13V23H21V13" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>';

/**
 * A button with the icon of this app; its list leads to the others and to the home screen.
 * @param {HTMLElement} root an empty .app-switcher element with data-combo="apps" @param {string} current the id of this app
 * @param {() => Promise<boolean>} [mayLeave] asked before this page is left, for what would be lost; not for a new tab
 */
function createAppSwitcher(root, current, mayLeave) {
  const app = /** @type {typeof APPS[number]} */ ([...APPS, LIBRARY].find((a) => a.id === current));
  let waiting = ''; // in the library
  /** @param {typeof APPS[number]} a */
  const icon = (a) => `<img class="app-switcher__icon" src="${a.icon}" alt="" width="26" height="26">`;
  root.innerHTML = `<button type="button" class="app-switcher__button" data-role="toggle" aria-haspopup="menu" aria-expanded="false"
    title="${esc(app.name)}: switch to another app" aria-label="${esc(app.name)}: switch to another app">${icon(app)}<span aria-hidden="true">▾</span></button>`;
  const popup = createPopupMenu(root, $(root, '[data-role="toggle"]'), 'Apps', () => {}, () => [...[...APPS, LIBRARY].map((a) =>
    ({ value: a.id, label: a.name, text: (a === LIBRARY && waiting) || a.text, href: a.page, icon: icon(a), mod: a === app ? 'selected' : undefined })),
  { value: 'home', label: 'Home', text: 'All apps with a short description', href: 'index.html', icon: HOME_ICON }]);
  $(root, '[data-role="toggle"]').addEventListener('click', async () => { // looked up now, and filled in: the list opens at once
    waiting = await libraryWaiting();
    const text = $(popup.menu, `[data-value="${LIBRARY.id}"] .combo-button__option-text`);
    if (text) text.textContent = waiting || LIBRARY.text;
  });
  popup.menu.addEventListener('click', async (e) => {
    const link = /** @type {HTMLAnchorElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('a[href]'));
    if (!link || e.ctrlKey || e.metaKey || e.shiftKey) return; // the browser opens a new tab or window
    if (link.dataset.value === current) { e.preventDefault(); return; }
    if (!mayLeave) return;
    e.preventDefault();
    const { href } = link; // the list is built again when it opens
    if (await mayLeave()) location.href = href;
  });
  return popup;
}

// ==========================================================================
// Section: backend-group — where the work is done: the backend's connection or this browser (block: backend-group)
// ==========================================================================

/**
 * The status chip: a dot in the colour of the connection, a short text, and a ▾ with the choices.
 * @param {HTMLElement} el the .backend-group element @param {HTMLElement} toggle its ▾
 * @param {{label: string, onCheck: () => void, onMenu: (value: string) => void,
 *   items: () => {value: string, label: string, text?: string, mod?: string, icon?: string}[]}} opts label: the menu's name
 */
function createBackendChip(el, toggle, opts) {
  const button = $(el, '.backend-group__status');
  const label = $(el, '.backend-group__label');
  button.addEventListener('click', opts.onCheck);
  const popup = createPopupMenu(el, toggle, opts.label, opts.onMenu, opts.items);
  return {
    popup,
    /** @param {{status: string, browser: boolean, text: string, title: string}} s status: connected, reconnecting, offline or static */
    update({ status, browser, text, title }) {
      for (const k of ['connected', 'reconnecting', 'offline', 'static']) el.classList.toggle(`backend-group--${k}`, status === k);
      el.classList.toggle('backend-group--browser', browser);
      label.textContent = text; // no progress in it: a changing text would move the buttons
      button.title = title;
    },
  };
}

/**
 * The ring around the chip's dot: a spinner, or with `pct` a progress ring.
 * @param {HTMLElement} el the .detect-busy element @param {{busy: boolean, pct: number | null, text?: string}} s
 */
function updateBusyRing(el, { busy, pct, text }) {
  el.hidden = !busy;
  el.classList.toggle('detect-busy--progress', pct !== null);
  if (pct !== null) el.style.setProperty('--busy-progress', `${pct}%`);
  else el.style.removeProperty('--busy-progress');
  if (text !== undefined) el.setAttribute('aria-label', text);
}

/**
 * The label on the picture: in words what the ring shows. Its place is in components.css (viewer__busy).
 * @param {HTMLElement} el the .viewer__busy element (hidden at first, anywhere in the .viewer)
 * @param {{busy: boolean, text: string, loading?: number | null}} s
 *   text: what is running ("Drawing…"); loading: 0..1 while the Python runtime loads into this browser, which goes first
 */
function updateBusyLabel(el, { busy, text, loading = null }) {
  el.hidden = !busy;
  if (busy) el.textContent = loading === null ? text : loading < 1 ? `Loading: ${Math.round(100 * loading)} %` : 'Starting…';
}

// ==========================================================================
// Section: opening files — the file dialog, drop and paste (block: viewer, viewer--drop)
// ==========================================================================

/**
 * Everything that brings files into the page, except the button that opens the dialog (a click on `input`).
 * @param {HTMLElement} area where files can be dropped @param {HTMLInputElement} input the hidden file input
 * @param {(files: File[]) => void} onFiles never empty; a paste brings one picture
 */
function acceptFiles(area, input, onFiles) {
  input.addEventListener('change', () => {
    const files = [...(input.files || [])];
    input.value = ''; // the same file can be chosen again
    if (files.length) onFiles(files);
  });
  area.addEventListener('dragover', (e) => { e.preventDefault(); area.classList.add('viewer--drop'); });
  area.addEventListener('dragleave', () => area.classList.remove('viewer--drop'));
  area.addEventListener('drop', (e) => {
    e.preventDefault();
    area.classList.remove('viewer--drop');
    const files = [...(e.dataTransfer?.files || [])];
    if (files.length) onFiles(files);
  });
  // beside the area: nothing happens. Without this the browser would leave the page and show the file.
  addEventListener('dragover', (e) => {
    if (e.defaultPrevented || !e.dataTransfer?.types.includes('Files')) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'none';
  });
  addEventListener('drop', (e) => { if (e.dataTransfer?.types.includes('Files')) e.preventDefault(); });
  addEventListener('paste', (e) => {
    const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith('image/'));
    if (f) onFiles([f]);
  });
}

// ==========================================================================
// Section: setting — rows of a side panel: label, control, value, ↺ and an explanation (blocks: setting, quick-settings)
// ==========================================================================

/**
 * @typedef {object} SettingField
 * @property {string} name of the control
 * @property {'range' | 'number' | 'check' | 'select'} kind
 * @property {string} label
 * @property {string} title the explanation: behind the `?`, and as tooltip; '' for none
 * @property {number} [min]
 * @property {number} [max]
 * @property {number | 'any'} [by] step
 * @property {string} [unit]
 * @property {string} [empty] number: what an empty box means
 * @property {[string, string][]} [options] select: value and label
 */

/**
 * The name of a setting with its `?`, which opens the explanation below the row, as a finger cannot reach a
 * tooltip. Goes into a .setting, with `settingHelp` at its end; `createSettingHelp` makes the `?` work.
 * @param {string} id of the control @param {string} label @param {string} [help]
 */
const settingName = (id, label, help) => {
  if (!help) return `<label class="setting__label" for="${id}">${esc(label)}</label>`;
  const cut = label.lastIndexOf(' ') + 1; // the ? stays with the last word
  return `<span class="setting__name">${cut ? `<label class="setting__label" for="${id}">${esc(label.slice(0, cut))}</label>` : ''}<span class="setting__last"><label class="setting__label" for="${id}">${esc(label.slice(cut))}</label>
    <button type="button" class="setting__ask" data-ask aria-expanded="false" aria-controls="${id}-help" title="What is this?" aria-label="What is ${esc(label)}?">?</button></span></span>`;
};
/** @param {string} id @param {string} [help] */
const settingHelp = (id, help) => (help ? `<p class="setting__help" id="${id}-help" hidden>${esc(help)}</p>` : '');

/** The row of a setting. @param {SettingField} f @returns {string} HTML */
function settingRow(f) {
  const id = `field-${f.name}`;
  const box = `id="${id}" name="${f.name}"`, limits = `min="${f.min}" max="${f.max}" step="${f.by}"`;
  const control = f.kind === 'range' ? `<input ${box} type="range" ${limits}><output for="${id}"></output>`
    : f.kind === 'number' ? `<span class="setting__number"><input ${box} class="field field--short" type="number" inputmode="decimal" ${limits}${f.empty ? ` placeholder="${esc(f.empty)}"` : ''}><span class="setting__unit" data-role="unit">${esc(f.unit || '')}</span></span>`
      : f.kind === 'check' ? `<input ${box} type="checkbox">`
        : `<select ${box} class="field-select setting__select">${(f.options || []).map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join('')}</select>`;
  return `<div class="setting setting--${f.kind}" title="${esc(f.title)}">${settingName(id, f.label, f.title)}${control}
    <button type="button" class="setting__reset" data-reset="${f.name}" title="Back to the default" aria-label="Reset ${esc(f.label)}" hidden>↺</button>${settingHelp(id, f.title)}</div>`;
}

/** Makes the `?` of all settings in `root` open and close their explanations. @param {HTMLElement} root */
function createSettingHelp(root) {
  root.addEventListener('click', (e) => {
    const ask = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-ask]'));
    const help = ask && /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (ask.closest('.setting')).querySelector('.setting__help'));
    if (!ask || !help) return;
    help.hidden = !help.hidden;
    ask.setAttribute('aria-expanded', String(!help.hidden));
  });
}

// ==========================================================================
// Section: status-bar — hints for what a click and the keys do now (block: status-bar)
// ==========================================================================

/**
 * The bar at the bottom of the page. `update` takes the segments of `picker.statusHint`.
 * @param {HTMLElement} root the .status-bar element
 */
function createStatusBar(root) {
  let last = '';
  return {
    /** @param {{text?: string, kbd?: string}[][]} segments */
    update(segments) {
      const html = segments.map((seg) => seg.map((x) => (x.kbd ? `<kbd>${esc(x.kbd)}</kbd>` : esc(x.text || ''))).join(''))
        .join('<span class="status-bar__sep"> · </span>');
      if (html === last) return;
      last = html;
      root.innerHTML = html;
      root.title = root.textContent || '';
    },
  };
}

// ==========================================================================
// Section: side-panel — tabs beside the picture (block: side-panel)
// ==========================================================================

/** The tabs and their sections get the roles that screen readers need; arrow keys, Home and End change the tab.
 * @param {HTMLElement} root @param {(tab: string) => void} onTab */
function createSidePanel(root, onTab) {
  let current = 'output';
  for (const b of $$(root, '[data-tab-button]')) {
    const section = $(root, `[data-tab="${b.dataset.tabButton}"]`);
    b.id ||= `tab-${b.dataset.tabButton}`;
    section.id ||= `tab-section-${b.dataset.tabButton}`;
    b.setAttribute('role', 'tab');
    b.setAttribute('aria-controls', section.id);
    section.setAttribute('role', 'tabpanel');
    section.setAttribute('aria-labelledby', b.id);
  }
  /** @param {string} tab */
  function mark(tab) {
    current = tab;
    for (const b of $$(root, '[data-tab-button]')) {
      const on = b.dataset.tabButton === tab;
      b.classList.toggle('side-panel__tab--active', on);
      b.setAttribute('aria-selected', String(on));
      b.tabIndex = on ? 0 : -1; // Tab goes to the chosen one only, the arrow keys to the others
    }
  }
  const first = $$(root, '[data-tab-button]').find((b) => b.matches('.side-panel__tab--active'));
  if (first) mark(/** @type {string} */ (first.dataset.tabButton)); // chosen in the page
  /** @param {string} tab */
  function show(tab) {
    mark(tab);
    for (const p of $$(root, '[data-tab]')) p.hidden = p.dataset.tab !== tab;
    onTab(tab);
  }
  const collapse = $(root, '[data-role="collapse"]');
  /** @param {boolean} [on] open or close; toggles without an argument */
  function toggle(on) {
    const open = on ?? root.classList.contains('side-panel--collapsed');
    root.classList.toggle('side-panel--collapsed', !open);
    collapse.title = open ? 'Hide the side panel (P)' : 'Show the side panel (P)';
    collapse.setAttribute('aria-label', open ? 'Hide the side panel' : 'Show the side panel');
    collapse.setAttribute('aria-expanded', String(open));
    onTab(open ? current : ''); // '' = nothing visible: the output stops re-rendering
  }
  root.addEventListener('click', (e) => {
    const t = /** @type {HTMLElement} */ (e.target);
    if (t.closest('[data-role="collapse"]')) { toggle(); return; }
    const b = /** @type {HTMLElement | null} */ (t.closest('[data-tab-button]'));
    if (!b) return;
    if (root.classList.contains('side-panel--collapsed')) { current = /** @type {string} */ (b.dataset.tabButton); toggle(true); }
    show(/** @type {string} */ (b.dataset.tabButton));
  });
  root.addEventListener('keydown', (e) => {
    const at = /** @type {HTMLElement} */ (e.target);
    if (!at.matches('[data-tab-button]') || e.ctrlKey || e.altKey || e.metaKey) return;
    const tabs = $$(root, '[data-tab-button]').filter((b) => b.offsetParent); // some are for phones only
    const n = tabs.length, i = tabs.indexOf(at);
    const to = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: n - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    e.stopPropagation(); // the arrow keys also move points
    const next = tabs[(to + n) % n];
    next.focus();
    if (!root.classList.contains('side-panel--collapsed')) show(/** @type {string} */ (next.dataset.tabButton));
  });
  return {
    show,
    toggle,
    get current() { return current; },
    get open() { return !root.classList.contains('side-panel--collapsed'); },
  };
}

// ==========================================================================
// Section: toast — short messages (block: toast)
// ==========================================================================

/** @param {HTMLElement} root the .toast-stack element */
function createToasts(root) {
  /**
   * @param {string} message @param {'info' | 'ok' | 'error'} [kind] @param {number} [ms]
   * @param {{label: string, run: () => void}} [action] a button, e.g. Undo: a click on it also removes the message
   */
  function show(message, kind = 'info', ms = 3500, action) {
    const el = document.createElement('div');
    el.className = `toast toast--${kind}`;
    el.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    el.textContent = message;
    const hide = () => { el.classList.remove('toast--visible'); setTimeout(() => el.remove(), 300); };
    if (action) {
      const button = Object.assign(document.createElement('button'), { type: 'button', className: 'toast__button toast__button--primary', textContent: action.label });
      button.addEventListener('click', () => { button.disabled = true; hide(); action.run(); });
      el.classList.add('toast--actions');
      el.append(button);
    }
    root.appendChild(el);
    requestAnimationFrame(() => el.classList.add('toast--visible'));
    setTimeout(hide, ms);
  }
  return { show };
}

// ==========================================================================
// Section: dialog — modal choices such as "restore points?" (block: dialog)
// ==========================================================================

/** What a form was answered with: the button ('' when dismissed), the names of the checked boxes, and the texts by name.
 * @typedef {{value: string, checked: Set<string>, texts: Record<string, string>}} FormAnswer */

/** One dialog at a time: a question that comes up while another dialog is open (the backend is gone while the help is
 * read) takes its place in the same window, and the one before counts as dismissed.
 * @param {HTMLDialogElement} el the .dialog element */
function createDialog(el) {
  /** @type {(() => void) | null} */ let dismiss = null;
  /** Call `done` once when this dialog closes or is replaced. @param {() => void} done */
  function whenClosed(done) {
    const end = () => { el.removeEventListener('close', onClose); dismiss = null; done(); };
    const onClose = () => { if (!el.open) end(); }; // the event comes late: it may be that of the dialog before
    el.addEventListener('close', onClose);
    dismiss = () => { if (el.open) el.returnValue = ''; end(); };
  }
  /**
   * @param {{title: string, message?: string, html?: string, warnings?: string[], buttons: {label: string, value: string, primary?: boolean}[]}} opts
   *   html: more content (trusted); a `<button value="…">` in it is an answer as well, one with `data-primary` gets the focus
   * @returns {Promise<string>} value of the chosen button ('' when dismissed)
   */
  function ask(opts) {
    if (dismiss) dismiss();
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <h2 class="dialog__title">${esc(opts.title)}</h2>
      ${opts.message ? `<p class="dialog__message">${esc(opts.message)}</p>` : ''}${opts.html || ''}
      ${(opts.warnings || []).map((w) => `<p class="dialog__warning">⚠ ${esc(w)}</p>`).join('')}
      <div class="dialog__buttons">${opts.buttons.map((b) =>
        `<button class="dialog__button${b.primary ? ' dialog__button--primary' : ''}" value="${esc(b.value)}">${esc(b.label)}</button>`).join('')}</div>
    </form>`;
    return new Promise((resolve) => {
      whenClosed(() => resolve(el.returnValue || ''));
      el.returnValue = '';
      if (!el.open) el.showModal();
      const primary = /** @type {HTMLElement | null} */ (el.querySelector('[data-primary], .dialog__button--primary'));
      if (primary) primary.focus();
    });
  }
  /** Show informational HTML (trusted, built by this file) with a close button. @param {string} title @param {string} html */
  function info(title, html) {
    if (dismiss) dismiss();
    el.classList.add('dialog--wide');
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <header class="dialog__header"><h2 class="dialog__title">${esc(title)}</h2>
        <button class="dialog__close" value="close" title="Close (Esc)" aria-label="Close">✕</button></header>
      <div class="dialog__content">${html}</div>
    </form>`;
    // a click on the backdrop (outside the form) closes it
    /** @param {MouseEvent} e */
    const onClick = (e) => { if (e.target === el) el.close(); };
    el.addEventListener('click', onClick);
    return new Promise((resolve) => {
      whenClosed(() => { el.removeEventListener('click', onClick); el.classList.remove('dialog--wide'); resolve(''); });
      if (!el.open) el.showModal();
      el.scrollTo(0, 0);
      /** @type {HTMLElement} */ (el.querySelector('.dialog__close')).focus({ preventScroll: true });
    });
  }
  /**
   * Ask for a line of text (e.g. a note). Enter or the primary button confirms; Shift+Enter makes a new line.
   * @param {{title: string, message: string, value?: string, placeholder?: string, confirm: string}} opts
   * @returns {Promise<string | null>} the text, or null when cancelled
   */
  function prompt(opts) {
    if (dismiss) dismiss();
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <h2 class="dialog__title">${esc(opts.title)}</h2>
      <p class="dialog__message">${esc(opts.message)}</p>
      <textarea class="dialog__input" rows="3" placeholder="${esc(opts.placeholder || '')}" aria-label="${esc(opts.title)}"></textarea>
      <div class="dialog__buttons">
        <button class="dialog__button dialog__button--primary" value="ok">${esc(opts.confirm)}</button>
        <button class="dialog__button" value="">Cancel</button>
      </div>
    </form>`;
    const input = /** @type {HTMLTextAreaElement} */ (el.querySelector('.dialog__input'));
    input.value = opts.value || '';
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); el.close('ok'); }
    });
    return new Promise((resolve) => {
      whenClosed(() => resolve(el.returnValue === 'ok' ? input.value.trim() : null));
      el.returnValue = '';
      if (!el.open) el.showModal();
      input.focus();
      input.select();
    });
  }
  /**
   * A question with trusted HTML content (e.g. a checklist built by the caller) and buttons.
   * @param {{title: string, html: string, buttons: {label: string, value: string, primary?: boolean}[], narrow?: boolean, check?: (answer: FormAnswer) => string}} opts
   *   check: why this answer cannot be taken, '' if it can; the dialog then stays open and says so
   * @returns {Promise<FormAnswer>}
   */
  function form(opts) {
    if (dismiss) dismiss();
    el.classList.toggle('dialog--wide', !opts.narrow);
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <h2 class="dialog__title">${esc(opts.title)}</h2>
      <div class="dialog__content">${opts.html}</div>
      <p class="dialog__warning" role="alert" data-role="check" hidden></p>
      <div class="dialog__buttons">${opts.buttons.map((b) =>
        `<button class="dialog__button${b.primary ? ' dialog__button--primary' : ''}" value="${esc(b.value)}">${esc(b.label)}</button>`).join('')}</div>
    </form>`;
    /** @param {string} value @returns {FormAnswer} */
    const answer = (value) => ({ value, checked: new Set(/** @type {HTMLInputElement[]} */ ($$(el, 'input[type="checkbox"]')).filter((c) => c.checked).map((c) => c.name)),
      texts: Object.fromEntries($$(el, 'input[type="text"], textarea').map((t) => [t.name, t.value.trim()])) });
    const { check } = opts;
    if (check) {
      const warning = $(el, '[data-role="check"]');
      $(el, 'form').addEventListener('submit', (/** @type {SubmitEvent} */ e) => {
        const value = /** @type {HTMLButtonElement | null} */ (e.submitter)?.value || '', problem = value ? check(answer(value)) : '';
        if (problem) e.preventDefault();
        warning.hidden = !problem;
        warning.textContent = problem;
      });
    }
    return new Promise((resolve) => {
      whenClosed(() => {
        el.classList.remove('dialog--wide');
        resolve(answer(el.returnValue || ''));
      });
      el.returnValue = '';
      if (!el.open) el.showModal();
      const first = /** @type {HTMLElement | null} */ (el.querySelector('[data-first]') || el.querySelector('.dialog__button--primary'));
      if (first) first.focus();
    });
  }
  /**
   * A panel that stays open while its buttons act: `render()` gives the trusted HTML, a click on an
   * element with data-panel-action (or a change of an input with it) calls `onAction`, then it renders again.
   * @param {{title: string, render: () => string, onAction: (action: string, el: HTMLElement) => Promise<void> | void}} opts
   * @returns {{done: Promise<void>, refresh: () => void}}
   */
  function panel(opts) {
    if (dismiss) dismiss();
    el.classList.add('dialog--wide');
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <header class="dialog__header"><h2 class="dialog__title">${esc(opts.title)}</h2>
        <button class="dialog__close" value="close" title="Close (Esc)" aria-label="Close">✕</button></header>
      <div class="dialog__content" data-role="panel"></div>
    </form>`;
    const body = /** @type {HTMLElement} */ (el.querySelector('[data-role="panel"]'));
    let shown = '';
    /** Only if something changed, as a menu may stand at one of the buttons; the keyboard focus stays on its control. */
    const refresh = () => {
      const html = el.open && body.isConnected ? opts.render() : shown;
      if (html === shown) return;
      const { panelAction, value, model } = /** @type {HTMLElement} */ (body.contains(document.activeElement) ? document.activeElement : body).dataset;
      shown = html;
      body.innerHTML = html;
      if (panelAction) $$(body, '[data-panel-action]').find((x) => x.dataset.panelAction === panelAction && x.dataset.value === value && x.dataset.model === model)?.focus({ preventScroll: true });
    };
    shown = opts.render();
    body.innerHTML = shown;
    /** @param {Event} e */
    const act = async (e) => {
      const t = /** @type {HTMLElement} */ (/** @type {HTMLElement} */ (e.target).closest('[data-panel-action]'));
      if (!t || (e.type === 'click' && t instanceof HTMLInputElement)) return;
      if (e.type === 'click') e.preventDefault();
      await opts.onAction(/** @type {string} */ (t.dataset.panelAction), t);
      refresh();
    };
    body.addEventListener('click', act);
    body.addEventListener('change', act);
    const done = new Promise((resolve) => {
      whenClosed(() => {
        body.removeEventListener('click', act);
        body.removeEventListener('change', act);
        el.classList.remove('dialog--wide');
        resolve(undefined);
      });
    });
    if (!el.open) el.showModal();
    /** @type {HTMLElement} */ (el.querySelector('.dialog__close')).focus({ preventScroll: true });
    return { done: /** @type {Promise<void>} */ (done), refresh };
  }
  return { ask, info, prompt, form, panel };
}

// ==========================================================================
// Section: loupe — a magnified view while something on the picture is dragged, or at the mouse (block: loupe)
// ==========================================================================

/**
 * @template {any[]} A
 * @param {HTMLElement} root the .viewer
 * @param {(ctx: CanvasRenderingContext2D, size: number, dpr: number, ...what: A) => void} paint what is around the exact place, with that
 *   in the middle; size: of the loupe in px. The transform is set for these px and stays so.
 * @param {{cross?: boolean}} [opts] cross: lines that point to the exact place (default); without them `paint` marks it itself
 */
function createLoupe(root, paint, { cross = true } = {}) {
  const SIZE = 140;
  const el = document.createElement('canvas');
  el.className = 'loupe';
  root.appendChild(el);
  const ctx = /** @type {CanvasRenderingContext2D} */ (el.getContext('2d'));

  return {
    /** @param {boolean} on */
    show(on) { el.classList.toggle('loupe--visible', on); },
    /** Next to the cursor; above the finger on touch, so the finger does not hide it.
     * @param {{x: number, y: number}} p px in the viewer @param {string} type of the pointer @param {{w: number, h: number}} box size of the viewer
     * @returns {{x: number, y: number}} the middle of its lower edge, for a label */
    place(p, type, box) {
      let x = type === 'touch' ? p.x - SIZE / 2 : p.x + 28;
      let y = type === 'touch' ? p.y - SIZE - 70 : p.y - SIZE - 28;
      if (x + SIZE > box.w - 4) x = p.x - SIZE - 28;
      if (y < 4) y = type === 'touch' ? p.y + 70 : p.y + 28;
      el.style.transform = `translate(${Math.max(4, x)}px, ${Math.max(4, y)}px)`;
      return { x: Math.max(4, x) + SIZE / 2, y: Math.max(4, y) + SIZE };
    },
    /** @param {A} what for `paint` */
    draw(...what) {
      const r = window.devicePixelRatio || 1;
      if (el.width !== Math.round(SIZE * r)) { el.width = Math.round(SIZE * r); el.height = Math.round(SIZE * r); }
      ctx.setTransform(r, 0, 0, r, 0, 0);
      ctx.clearRect(0, 0, SIZE, SIZE);
      paint(ctx, SIZE, r, ...what);
      if (!cross) return;
      ctx.strokeStyle = 'rgba(255,255,255,0.9)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(SIZE / 2, 0); ctx.lineTo(SIZE / 2, SIZE / 2 - 8); ctx.moveTo(SIZE / 2, SIZE / 2 + 8); ctx.lineTo(SIZE / 2, SIZE);
      ctx.moveTo(0, SIZE / 2); ctx.lineTo(SIZE / 2 - 8, SIZE / 2); ctx.moveTo(SIZE / 2 + 8, SIZE / 2); ctx.lineTo(SIZE, SIZE / 2);
      ctx.stroke();
    },
  };
}

/**
 * Move a floating panel by dragging `handle` (not its buttons), kept inside its positioned parent.
 * @param {HTMLElement} root the panel (position: absolute) @param {HTMLElement} handle
 */
function draggable(root, handle) {
  /** @type {{x: number, y: number, left: number, top: number} | null} */
  let drag = null;
  handle.addEventListener('pointerdown', (/** @type {PointerEvent} */ e) => {
    if (/** @type {HTMLElement} */ (e.target).closest('button')) return;
    const r = root.getBoundingClientRect(), pr = /** @type {HTMLElement} */ (root.offsetParent || document.body).getBoundingClientRect();
    drag = { x: e.clientX, y: e.clientY, left: r.left - pr.left, top: r.top - pr.top };
    handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener('pointermove', (/** @type {PointerEvent} */ e) => {
    if (!drag) return;
    const pr = /** @type {HTMLElement} */ (root.offsetParent || document.body).getBoundingClientRect();
    const left = Math.min(Math.max(0, drag.left + e.clientX - drag.x), pr.width - root.offsetWidth);
    const top = Math.min(Math.max(0, drag.top + e.clientY - drag.y), pr.height - root.offsetHeight);
    Object.assign(root.style, { left: `${left}px`, top: `${top}px`, right: 'auto' });
    root.dataset.moved = 'true'; // placed by hand: automatic placement leaves it alone
  });
  const stop = () => { drag = null; };
  handle.addEventListener('pointerup', stop);
  handle.addEventListener('pointercancel', stop);
}

/**
 * A small picture of what is worked on, in a floating panel that can be moved by its header and folded (block: mini-preview).
 * @param {HTMLElement} root the .mini-preview, inside the viewer; its markup: ../gallery/sections.js
 * @param {(canvas: HTMLCanvasElement) => boolean | null} paint in the next frame after `update`; false: there is nothing to show now, null: the panel goes away
 */
function createMiniPreview(root, paint) {
  const canvas = /** @type {HTMLCanvasElement} */ ($(root, '.mini-preview__canvas'));
  const toggle = $(root, '.mini-preview__toggle');
  let frame = 0;
  let collapsed = false;

  function render() {
    frame = 0;
    const shown = paint(canvas);
    root.classList.toggle('mini-preview--visible', shown !== null);
    root.classList.toggle('mini-preview--empty', shown === false);
  }

  function update() {
    if (!frame) frame = requestAnimationFrame(render);
  }

  toggle.addEventListener('click', () => {
    collapsed = !collapsed;
    root.classList.toggle('mini-preview--collapsed', collapsed);
    toggle.textContent = collapsed ? '▸' : '▾';
    toggle.setAttribute('aria-expanded', String(!collapsed));
    update();
  });
  draggable(root, $(root, '.mini-preview__header'));

  return { update };
}

// ==========================================================================
// Section: measure-panel — grid, measuring, loupe, copying, pointer readout (block: measure-panel)
// ==========================================================================

/**
 * The floating panel of the measuring tools; it writes its own content into the empty element. What measuring
 * does is in ../lib/measure.js, its drawing in measure.js.
 * @param {HTMLElement} root the .measure-panel, inside the viewer
 * @param {(action: string, el: HTMLElement, value?: string) => void} onAction grid, measure (▾, with a kind), measure-toggle,
 *   measure-remove-last, measure-clear, hover-loupe, cross-guides, measure-copy (with a format)
 * @param {{readout: string, off: string}} texts readout: tooltip of the position; off: what clicks do not do while measuring
 */
function createMeasurePanel(root, onAction, texts) {
  root.innerHTML = `<span class="measure-panel__grip" data-role="grip" title="Drag to move the panel" aria-hidden="true">⠿</span>
    <div class="combo-button" data-combo="grid" role="group" aria-label="Measuring grid"></div>
    <span class="measure-panel__step" data-role="step"></span>
    <div class="combo-button measure-panel__combo" data-combo="measure" role="group" aria-label="Measure"></div>
    <button type="button" class="measure-panel__button" data-action="measure-remove-last" title="Remove the last measure point (right click, Backspace)" hidden>Remove last</button>
    <button type="button" class="measure-panel__button" data-action="measure-clear" title="Remove all measure points (Esc)" hidden>Clear</button>
    <button type="button" class="measure-panel__button" data-action="hover-loupe" aria-pressed="false" title="Loupe: a magnified view follows the mouse, for placing points precisely while zoomed out (Z)">Loupe</button>
    <button type="button" class="measure-panel__button" data-action="cross-guides" aria-pressed="false" title="Crosshair: while measuring, dashed lines run horizontally and vertically through the pointer across the view, to line points up with the picture (X)">Crosshair</button>
    <div class="combo-button measure-panel__combo" data-combo="copy" role="group" aria-label="Copy the measurement" title="Copy the measurement, or the last pointer position (C copies the position under the pointer)"></div>
    <output class="measure-panel__readout" data-role="readout" title="${esc(texts.readout)}"></output>`;
  const readout = $(root, '[data-role="readout"]'), stepEl = $(root, '[data-role="step"]');
  const removeLast = $(root, '[data-action="measure-remove-last"]'), clear = $(root, '[data-action="measure-clear"]');
  const gridEl = $(root, '[data-combo="grid"]'), measureEl = $(root, '[data-combo="measure"]'), copyEl = $(root, '[data-combo="copy"]');
  const grid = createComboButton(gridEl, { label: 'Grid', key: 'G', options: GRIDS, onSelect: (v) => onAction('grid', gridEl, v) });
  const measure = createComboButton(measureEl, {
    label: 'Measure', split: true, more: 'the other kinds', options: MEASURES,
    onSelect: (v) => onAction('measure', measureEl, v), onMain: () => onAction('measure-toggle', measureEl),
  });
  createComboButton(copyEl, { label: 'Copy', split: true, more: 'the other format', options: COPY_FORMATS, onSelect: (v) => onAction('measure-copy', copyEl, v) });
  root.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('button[data-action]'));
    if (el) onAction(/** @type {string} */ (el.dataset.action), el);
  });
  draggable(root, $(root, '[data-role="grip"]'));
  /** @param {string} action @param {boolean} on */
  const press = (action, on) => {
    const el = $(root, `[data-action="${action}"]`);
    el.classList.toggle('measure-panel__button--active', on);
    el.setAttribute('aria-pressed', String(on));
  };

  return {
    /**
     * @param {{measure: import('../lib/measure.js').Measurement, grid: string, loupe: boolean, cross: boolean,
     *   reference: import('../lib/measure.js').Reference, pointer: {x: number, y: number} | null, scale: number} | null} s
     *   scale: screen px per px of the picture; null hides the panel
     */
    update(s) {
      root.hidden = !s;
      if (!s) return;
      const { on, mode, points } = s.measure;
      readout.textContent = readoutText(s.measure, s.reference, s.pointer).replace(/ (?=[−+]?\d|px|mm)/g, '\u00a0'); // a number stays with its name and unit
      grid.set(s.grid);
      const st = s.grid === 'off' ? null : gridSteps(s.scale, s.grid === 'auto' || s.grid === 'fine' ? s.grid : Number(s.grid));
      stepEl.textContent = !st ? '' : st.visible ? `${st.minor} px` : 'zoom in';
      measure.set(mode);
      measureEl.classList.toggle('measure-panel__combo--active', on);
      const main = $(measureEl, '[data-role="main"]');
      main.setAttribute('aria-pressed', String(on));
      main.title = on ? `Measuring (${mode}): click to stop (M). ▾ for the other kinds.` : `Measure a ${mode}: ${texts.off} (M). ▾ for the other kinds.`;
      removeLast.hidden = clear.hidden = !on || !points.length;
      press('hover-loupe', s.loupe);
      press('cross-guides', s.cross);
    },
  };
}

export { $, $$, esc, fitToolbar, htmlUpdater, LIBRARY, acceptFiles, anyPopupOpen, APPS, createAppSwitcher, createBackendChip, createCheckButton, createComboButton, createDialog, createHistoryButton, createLoupe,
  createMeasurePanel, createMiniPreview, createModeSwitch, createObjectMenu, createPopupMenu, createSidePanel, createStatusBar, createToasts, draggable, updateBusyLabel, updateBusyRing,
  createSettingHelp, settingHelp, settingName, settingRow };
