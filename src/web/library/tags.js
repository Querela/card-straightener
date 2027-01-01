// @ts-check
/* Tags on the library page (plan 55): how they are drawn (block: tag, tags), the list to add them, and the list below the search
 * field. What a tag is: lib/tags.js; the window for names and colours: tag-window.js.
 *
 * What a button works on is in its data-value: "project:<id>" or "picture:<id>", before a "/" and the key if it is about one tag.
 */
import { createObjectMenu, esc } from '../ui/components.js';
import { cleanName, fallbackColor, MOST, newWords, openTag, ranked, readable, tagKey, together } from '../lib/tags.js';
import { count } from './texts.js';

/** @typedef {import('../lib/tags.js').Listed} Listed */
/** @typedef {import('../lib/library.js').Project} Project */
/** What the lists need. tags: all, the most used first. @typedef {{tags: () => Listed[], projects: () => Project[]}} Source */

const ICON = '<svg class="tags__icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h7.2L20.4 13.2 13.2 20.4 4 11.2z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><circle cx="8.3" cy="8.3" r="1.6" fill="currentColor"/></svg>';
const SUGGESTED = ['favourite', 'full art', 'holo', 'to print', 'gift']; // while there are no tags at all
const MOST_LISTED = 12, MOST_ON_PICTURE = 4, MOST_IN_SMALL = 6;

// ==========================================================================
// Section: drawing
// ==========================================================================

/** A tag that only a project has, without a definition. @param {string} name @returns {Listed} */
const unknownTag = (name) => ({ name, key: tagKey(name), color: fallbackColor(name), description: '', created: '', projects: 0, pictures: 0 });
/** Where a tag is, "2 projects · 6 pictures"; '' if it is not used. @param {Listed} tag @param {string} [between] */
const usedBy = ({ projects, pictures }, between = ' · ') => [projects && count(projects, 'project'), pictures && count(pictures, 'picture')].filter(Boolean).join(between);

/** @param {Pick<Listed, 'color'>} tag */
const look = ({ color }) => `style="--tag:${color};--tag-text:${readable(color).text}"`;
/** A tag to look at, also inside of a button. @param {Listed} tag */
const plainChip = (tag) => `<span class="tag" ${look(tag)}${tag.description ? ` title="${esc(tag.description)}"` : ''}>${esc(tag.name)}</span>`;

/** @param {Listed} tag @param {boolean} on it is in the search */
const tip = (tag, on) => esc(`${tag.description ? `${tag.description}\n` : ''}${on ? 'Click: no longer only projects with this tag' : 'Click: only projects with this tag'}`);
/** A tag whose click filters by it. @param {Listed} tag @param {boolean} on */
const chip = (tag, on) => `<button type="button" class="tag${on ? ' tag--on' : ''}" ${look(tag)} data-action="tag-filter" data-value="${esc(tag.key)}" aria-pressed="${on}" title="${tip(tag, on)}">${esc(tag.name)}</button>`;

/** @param {string} target @param {string} [words] */
const addButton = (target, words) => `<button type="button" class="tags__add" data-action="tag-add" data-value="${esc(target)}" aria-haspopup="menu" title="Add or remove tags${target.startsWith('picture') ? ' of this picture' : ' of the project'}"${words ? '' : ' aria-label="Add or remove tags"'}>${ICON}${words || '+'}</button>`;

/** The tags of a project in the list, with a place for how many do not fit: in a small one a fixed number does, else see `fitTags`. @param {Project} project @param {Listed[]} tags @param {Set<string>} on @param {boolean} small @returns {string} */
const projectTags = (project, tags, on, small, left = small ? Math.max(0, tags.length - MOST_IN_SMALL) : 0) => `<span class="tags">${tags.slice(0, tags.length - left).map((t) => chip(t, on.has(t.key))).join('')}<button type="button" class="tags__more" data-action="details" data-value="${project.head.id}" title="Show all tags in the details"${left ? '' : ' hidden'}>+${left}</button>${addButton(`project:${project.id}`)}</span>`;

/** The tags below a picture, which is a button itself. @param {Listed[]} tags */
const pictureTags = (tags) => (tags.length ? `<span class="tags tags--picture">${tags.slice(0, MOST_ON_PICTURE).map(plainChip).join('')}${tags.length > MOST_ON_PICTURE ? `<span class="tags__more">+${tags.length - MOST_ON_PICTURE}</span>` : ''}</span>` : '');

/** All tags in the details, each with a × to take it off. @param {string} target @param {Listed[]} tags @param {Set<string>} on */
const ownTags = (target, tags, on) => `<div class="tags tags--all">${tags.map((t) => `<span class="tag tag--off${on.has(t.key) ? ' tag--on' : ''}" ${look(t)}><button type="button" class="tag__name" data-action="tag-filter" data-value="${esc(t.key)}" aria-pressed="${on.has(t.key)}" title="${tip(t, on.has(t.key))}">${esc(t.name)}</button>`
  + `<button type="button" class="tag__off" data-action="tag-off" data-value="${esc(`${target}/${t.key}`)}" title="Take ${esc(t.name)} off" aria-label="Take ${esc(t.name)} off">×</button></span>`).join('')}${addButton(target, 'Add tag')}</div>`;

/** @param {string} value of a button @returns {{project?: string, picture?: string, key: string}} */
function targetOf(value) {
  const at = value.indexOf('/'), [kind, id] = (at < 0 ? value : value.slice(0, at)).split(':');
  return { [kind]: id, key: at < 0 ? '' : value.slice(at + 1) };
}

/** In the head of a wide row: as many tags as fit beside its name, at least one, and how many more there are. First all is measured, then changed. @param {HTMLElement} root */
function fitTags(root) {
  const found = [...root.querySelectorAll('.project__head > .tags')].map((el) => /** @type {HTMLElement} */ (el)).filter((el) => el.querySelector('.tag'));
  const parts = (/** @type {HTMLElement} */ el) => ({ chips: /** @type {HTMLElement[]} */ ([...el.querySelectorAll('.tag')]), more: /** @type {HTMLElement} */ (el.querySelector('.tags__more')) });
  for (const el of found) { const { chips, more } = parts(el); more.hidden = true; for (const c of chips) c.hidden = false; }
  const shown = found.map((el) => {
    const head = /** @type {HTMLElement} */ (el.parentElement), name = /** @type {HTMLElement} */ (head.querySelector('.project__name')), { chips } = parts(el);
    if (getComputedStyle(el).flexWrap === 'wrap') return chips.length; // on a phone they have a line of their own
    const GAP = 8, MORE = 34, FACTS = 150; // FACTS: what stays for them, so that a part can be read
    const others = [...head.children].filter((c) => c !== el && c !== name).reduce((n, c) => n + (c.matches('.project__facts') ? Math.min(c.scrollWidth, FACTS) : c.getBoundingClientRect().width) + GAP, 0);
    const room = head.clientWidth - others - 60, widths = chips.map((c) => c.offsetWidth + 4); // 60: the button to add one, and gaps
    const left = room - Math.min(name.scrollWidth + GAP, room / 2);
    let n = 0, used = 0;
    while (n < widths.length && used + widths[n] + (n < widths.length - 1 ? MORE : 0) <= left) used += widths[n++];
    return Math.max(1, n);
  });
  for (const [i, el] of found.entries()) {
    const { chips, more } = parts(el), hidden = chips.slice(shown[i]);
    for (const c of hidden) c.hidden = true;
    more.hidden = !hidden.length;
    more.textContent = `+${hidden.length}`;
  }
}

// ==========================================================================
// Section: picker — the list to add and remove tags (data-combo: tags)
// ==========================================================================

/**
 * @param {Source & {has: (target: string) => {own: string[], project: string[], words: string[]}, set: (target: string, name: string, on: boolean) => Promise<void>, full: () => void}} env
 *   has: names of the tags that the target has; project: of a picture, those that its project has; words: that fit the card;
 *   set: also makes a tag that is new; full: there are too many
 */
function createTagPicker({ tags, projects, has, set, full }) {
  const head = document.createElement('div');
  head.className = 'tags__field';
  head.innerHTML = '<input type="text" data-first maxlength="60" autocomplete="off" placeholder="Find or create a tag" aria-label="Find or create a tag">';
  const field = /** @type {HTMLInputElement} */ (head.firstElementChild);
  let target = '';
  /** Switched on, as the list shows it before the library has stored it. @type {Set<string>} */ let on = new Set();
  /** Those that stand first: what was on when the list was opened, and what was made since, so that nothing moves. @type {string[]} */ let first = [];
  let waiting = 0; // changes that are not stored yet

  function read() { on = new Set(has(target).own.map(tagKey)); }

  /** @returns {any[]} */
  function items() {
    const all = tags(), byKey = new Map(all.map((t) => [t.key, t])), { project, words } = has(target), covered = new Set(project.map(tagKey)), typed = cleanName(field.value);
    const entry = (/** @type {Listed} */ t, /** @type {string} */ text = usedBy(t) || 'not used') => ({ value: t.name, label: '', icon: plainChip(t), check: on.has(t.key),
      ...(covered.has(t.key) && !on.has(t.key) ? { text: 'on the whole project', mod: 'disabled' } : { text, mod: on.has(t.key) ? 'selected' : undefined }) });
    const fresh = (/** @type {string} */ name, /** @type {string} */ text) => entry(unknownTag(name), text);
    const group = (/** @type {string} */ label, /** @type {any[]} */ list) => (list.length ? [{ value: '', label, mod: 'heading' }, ...list] : []);

    if (typed) {
      const keys = new Set(byKey.keys()), found = ranked(all, typed).slice(0, MOST_LISTED), key = tagKey(typed);
      const more = [...words.filter((w) => tagKey(w).includes(key)), ...newWords(typed, keys)].filter((w, i, list) => tagKey(w) !== key && !keys.has(tagKey(w)) && list.findIndex((x) => tagKey(x) === tagKey(w)) === i);
      return [...found.map((t) => entry(t)), ...group('New', [...(key && !keys.has(key) ? [fresh(typed, 'create this tag')] : []), ...more.map((w) => fresh(w, words.includes(w) ? 'this card' : 'from the word list'))])];
    }
    const mine = first.flatMap((k) => byKey.get(k) || []), often = together(first, projects()).filter((k) => !first.includes(k)).flatMap((k) => byKey.get(k) || []).slice(0, 4);
    const rest = all.filter((t) => !mine.includes(t) && !often.includes(t)).slice(0, Math.max(3, MOST_LISTED - mine.length - often.length));
    const card = words.filter((w) => !byKey.has(tagKey(w))).map((w) => fresh(w, 'this card'));
    return [...group(target.startsWith('picture') ? 'On this picture' : 'On this project', mine.map((t) => entry(t))), ...group('Often together with them', often.map((t) => entry(t))), ...group(mine.length || often.length ? 'Most used' : 'Your tags', rest.map((t) => entry(t))),
      ...group('New', [...card, ...(all.length ? [] : SUGGESTED.map((w) => fresh(w, 'from the word list')))])];
  }

  /** @param {string} name */
  function pick(name) {
    const key = tagKey(name), now = !on.has(key);
    if (!key) return;
    if (now && on.size >= MOST) { full(); return; }
    if (now) on.add(key); else on.delete(key);
    if (now && !first.includes(key)) first.push(key);
    field.value = '';
    waiting++;
    set(target, tags().find((t) => t.key === key)?.name || name, now).finally(() => { waiting--; refresh(); });
  }

  const menu = createObjectMenu('tags', 'Tags', items, (_, name) => pick(name), { head, keepOpen: true });
  function refresh() { if (target && !waiting) { read(); menu.refresh(); } }
  field.addEventListener('input', () => menu.refresh());
  field.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' || e.isComposing) return;
    e.preventDefault();
    if (cleanName(field.value)) /** @type {HTMLElement | null} */ (head.parentElement?.querySelector('[data-value]:not([disabled])'))?.click();
  });
  return {
    /** @param {HTMLElement} button @param {string} value its target */
    toggle(button, value) {
      target = value;
      field.value = '';
      read();
      first = [...on];
      menu.toggle(button, value);
    },
    /** The tags or projects have changed. */
    refresh,
  };
}

// ==========================================================================
// Section: search — the tags that fit, below the field, while one is typed
// ==========================================================================

/** @param {HTMLInputElement} input @param {() => Listed[]} tags */
function createTagSearch(input, tags) {
  const menu = document.createElement('div');
  menu.className = 'combo-button__menu tag-search';
  menu.id = 'tag-search';
  menu.setAttribute('role', 'listbox');
  menu.setAttribute('aria-label', 'Tags');
  menu.hidden = true;
  document.body.append(menu);
  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-controls', menu.id);
  input.setAttribute('aria-autocomplete', 'list');
  /** @type {Listed[]} */ let found = [];
  let at = 0;

  function close() { menu.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); }

  function draw() {
    menu.innerHTML = found.map((t, i) => `<div class="combo-button__option${i === at ? ' tag-search__at' : ''}" role="option" id="tag-search-${i}" aria-selected="${i === at}" data-key="${esc(t.key)}">${plainChip(t)}<span class="combo-button__option-text">${usedBy(t) || 'not used'}</span></div>`).join('');
    menu.hidden = !found.length;
    input.setAttribute('aria-expanded', String(!!found.length));
    input.setAttribute('aria-activedescendant', `tag-search-${at}`);
    const r = input.getBoundingClientRect();
    menu.style.top = `${r.bottom + 4}px`;
    menu.style.left = `${Math.max(4, Math.min(r.left, innerWidth - menu.offsetWidth - 4))}px`;
  }

  function update() {
    const typed = document.activeElement === input && input.selectionStart === input.value.length ? openTag(input.value) : null;
    found = typed ? ranked(tags(), typed.key).filter((t) => t.key !== typed.key).slice(0, 8) : []; // a complete name needs no list
    at = 0;
    if (found.length) draw(); else close();
  }

  /** @param {string} key */
  function take(key) {
    const typed = openTag(input.value);
    if (!typed) return;
    input.value = `${typed.before}${typed.minus}#${key} `;
    close();
    input.dispatchEvent(new Event('input'));
  }

  input.addEventListener('input', update);
  input.addEventListener('blur', close);
  input.addEventListener('keydown', (e) => {
    if (menu.hidden) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { at = (at + (e.key === 'ArrowDown' ? 1 : found.length - 1)) % found.length; draw(); }
    else if (e.key === 'Enter' || e.key === 'Tab') take(found[at].key);
    else if (e.key === 'Escape') close(); // only the list; the next Esc clears the field
    else return;
    e.preventDefault();
  });
  menu.addEventListener('pointerdown', (e) => e.preventDefault()); // the field keeps the focus
  menu.addEventListener('click', (e) => { const el = /** @type {HTMLElement} */ (e.target).closest('[data-key]'); if (el) take(/** @type {HTMLElement} */ (el).dataset.key || ''); });
  addEventListener('resize', close);
  addEventListener('scroll', (e) => { if (e.target !== input && e.target !== menu) close(); }, true);
  return { update };
}

export { createTagPicker, createTagSearch, fitTags, ownTags, pictureTags, plainChip, projectTags, targetOf, unknownTag, usedBy };
