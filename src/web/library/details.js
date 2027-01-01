// @ts-check
/* The details of the chosen picture, in the side panel (block: details). The elements stay, only their content changes, so
 * that a note is not disturbed while it is written.
 */
import { $, APPS, esc, htmlUpdater } from '../ui/components.js';
import { itemURL, opensSource } from '../ui/handover.js';
import { isCardShaped, pointsChanged, versionOf, when } from '../lib/library.js';
import { cleanMaker } from '../lib/maker.js';
import { ownTags } from './tags.js';
import { annotated, size } from './texts.js';

/** @typedef {import('../lib/library.js').Item} Item */
/** @typedef {{note: (id: string, text: string, start: {note?: string, previousNote?: string}) => Promise<any>, previousNote: (id: string) => void}} Notes */

const PAUSE = 700; // ms after the last key until a note is saved

/** @param {HTMLElement} root @param {Notes} notes */
function createDetails(root, notes) {
  root.innerHTML = `<p class="details__none" data-role="none">Click a picture to see its details.</p>
    <div class="details" data-role="one" hidden><img class="details__image" data-role="image" alt="">
    <h3 class="details__name" data-role="name"></h3><dl class="details__facts" data-role="facts"></dl>
    <h4 class="details__heading">Open in</h4><div class="open-in" data-role="open-in"></div>
    <h4 class="details__heading">Tags</h4><div data-role="tags"></div>
    <h4 class="details__heading"><label for="details-note">Note</label></h4>
    <textarea class="details__note" id="details-note" data-role="note" rows="2"></textarea>
    <p class="details__saved"><span data-role="saved">Saved automatically</span><button type="button" class="toolbar__button" data-role="previous" hidden>↺ Previous note</button></p>
    <h4 class="details__heading">File</h4><div class="details__actions">
      <button type="button" class="toolbar__button" data-action="download">Download picture</button>
      <button type="button" class="toolbar__button" data-action="remove" title="Remove this picture from the library. What was made from it stays. Can be undone. (Del)">Remove</button></div></div>`;
  const field = /** @type {HTMLTextAreaElement} */ ($(root, '[data-role="note"]')), saved = $(root, '[data-role="saved"]'), previous = $(root, '[data-role="previous"]'), setTags = htmlUpdater($(root, '[data-role="tags"]'));
  /** @type {Item | null} */ let item = null;
  /** @type {{id: string, note?: string, previousNote?: string} | null} the visit to the field, with what was there at its start */
  let visit = null;
  let unsaved = false;
  /** @type {ReturnType<typeof setTimeout> | undefined} */ let timer;

  /** Save what is typed, if it is not saved yet. */
  function flush() {
    clearTimeout(timer);
    if (!visit || !unsaved) return;
    unsaved = false;
    const { id, ...start } = visit;
    notes.note(id, field.value, start).then(() => { if (!unsaved) saved.textContent = 'Saved automatically'; }, () => { saved.textContent = 'Not saved'; });
  }
  field.addEventListener('focus', () => { if (item) visit = { id: item.id, note: item.note, previousNote: item.previousNote }; });
  field.addEventListener('input', () => {
    unsaved = true;
    saved.textContent = 'Saving…';
    clearTimeout(timer);
    timer = setTimeout(flush, PAUSE);
  });
  field.addEventListener('blur', () => { flush(); visit = null; });
  addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flush(); }); // the page may not come back
  previous.addEventListener('click', () => { if (item) notes.previousNote(item.id); });

  return {
    flush,
    /**
     * @param {Item | null} next @param {{thumb: string, parent?: Item, versions: Item[], annotations: import('../lib/library.js').Annotations,
     *   tags: {own: import('../lib/tags.js').Listed[], project: import('../lib/tags.js').Listed[], alone: boolean, filtered: Set<string>}}} more
     *   tags: of the picture and of its project; alone: it is the only picture there
     */
    update(next, { thumb, parent, versions, annotations, tags }) {
      if (next?.id !== item?.id) { flush(); visit = null; }
      item = next;
      $(root, '[data-role="none"]').hidden = !!item;
      $(root, '[data-role="one"]').hidden = !item;
      if (!item) return;
      const image = $(root, '[data-role="image"]');
      if (image.getAttribute('src') !== thumb) image.src = thumb;
      $(root, '[data-role="name"]').textContent = item.name;

      const own = annotated(annotations, item.attached), { made } = item, app = APPS.find((a) => a.id === made?.app);
      const facts = [
        ['Size', `${item.width} × ${item.height} px · ${size(item.size)}`],
        ...(made && parent ? [['Made from', parent.name + (pointsChanged(item, versions) ? ' (its points changed since)' : '')]] : made ? [['Made from', 'a picture that was removed']] : []),
        made ? ['With', [app?.name, cleanMaker(made.record?.maker)?.version].filter(Boolean).join(' ') + `, ${when(made.time)}`] : ['Added', when(item.added)],
        ...(versions.length > 1 ? [['Version', `${versionOf(versions, item)}${versions[0].id === item.id ? ', the newest' : ` (the newest is ${versionOf(versions, versions[0])})`}`]] : []),
        ...(made?.about ? [['Settings', made.about]] : []),
        ...own.map((a) => [APPS.find((x) => x.id === a.app)?.name || '', a.text]),
      ];
      $(root, '[data-role="facts"]').innerHTML = facts.map(([name, text]) => `<dt>${esc(name)}</dt><dd>${esc(text)}</dd>`).join('');

      // A flat card needs no straightening, so the picker is the last; on what it made itself, it changes the outline.
      const last = made || isCardShaped(item.width, item.height) ? 'picker' : '';
      const fits = new Set((item.attached || []).filter((a) => !a.used).map((a) => /** @type {string} */ (a.app)));
      $(root, '[data-role="open-in"]').innerHTML = [...APPS.filter((a) => a.id !== last), ...APPS.filter((a) => a.id === last)].map((a) =>
        `<a class="open-in__app${fits.has(a.id) ? ' open-in__app--fits' : ''}" href="${itemURL(a.page, item?.id || '')}" title="${esc(a.text)}"><img src="${a.icon}" width="26" height="26" alt="">`
        + `<span>${esc(a.name)}${item && opensSource(item, a.id) ? `<small>${a.id === 'picker' ? 'change its outline' : 'with its settings'}</small>` : fits.has(a.id) ? '<small>fits the attached JSON</small>' : ''}</span></a>`).join('');

      const project = ownTags(`project:${item.project}`, tags.project, tags.filtered);
      setTags(tags.alone && !tags.own.length ? project : `<div class="details__scopes"><span>This picture</span>${ownTags(`picture:${item.id}`, tags.own, tags.filtered)}<span>Project</span>${project}</div>`);

      if (!unsaved && document.activeElement !== field && field.value !== (item.note || '')) field.value = item.note || '';
      const before = item.previousNote;
      previous.hidden = !before;
      previous.title = before ? `Put back: “${before.length > 200 ? `${before.slice(0, 200)}…` : before}” (click again to swap back)` : '';
      $(root, '[data-action="download"]').title = `Save ${item.name} as a file on this device (the library keeps it too)`;
    },
  };
}

export { createDetails };
