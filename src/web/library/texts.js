// @ts-check
/* What the library says about a picture or a project: text and icons. Pure. */
import { when } from '../lib/library.js';
import { recordPicks } from '../lib/records.js';
import { APPS, esc } from '../ui/components.js';

/** @typedef {import('../lib/library.js').Item} Item */
/** @typedef {import('../lib/library.js').Project} Project */
/** @typedef {import('../lib/library.js').Annotations} Annotations */

/** What an app makes, if the result has no label of its own. */
const RESULTS = { picker: 'straight', bleed: 'bleed', lineart: 'line art', info: 'art window' };

/** @param {number} n @param {string} word */
const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

/** "31 MB", "1.2 GB" @param {number} bytes */
function size(bytes) {
  const [n, unit] = bytes < 1e6 ? [bytes / 1e3, 'kB'] : bytes < 1e9 ? [bytes / 1e6, 'MB'] : [bytes / 1e9, 'GB'];
  return `${n.toFixed(n < 10 && unit !== 'kB' ? 1 : 0)} ${unit}`;
}

/** The cards of a photo that were straightened. @param {Project} project */
const cardsOf = (project) => new Set(project.items.flatMap((i) => (i.made?.app === 'picker' ? [i.made.card || 1] : []))).size;

/** The line below a picture. @param {Item} item @param {Project} project */
function label(item, project) {
  if (!item.made) return 'original';
  if (item.made.app === 'picker' && cardsOf(project) > 1) return `card ${item.made.card || 1}`;
  return item.made.label || RESULTS[item.made.app];
}

/** Which card it is, and the corrected boxes. Plain text. @param {string | undefined} card @param {number} corrections */
const infoText = (card, corrections) => [card, corrections && count(corrections, 'correction')].filter(Boolean).join(', ');

/** What JSON for one app holds, in words. @param {import('../lib/records.js').Attached[]} list */
function attachedText(list) {
  const [{ app, record }] = list;
  if (app === 'bleed' || app === 'lineart') return 'settings';
  if (app === 'info') {
    const n = Object.keys(record.edited || record.boxes || {}).length;
    const answer = record.card?.answer;
    return infoText(answer && (answer.card?.name || (answer.kind === 'custom' ? 'custom card' : 'artwork')), n) || 'the values of a card';
  }
  if (list.length > 1) return `the points of ${list.length} cards`;
  const picks = recordPicks(record);
  return !picks || picks.fromQuad ? 'four corners' : count(Object.values(picks.points).reduce((n, p) => n + p.length, 0) + Object.keys(picks.pinned).length, 'point');
}

/**
 * What there is for a picture, in words: saved by the apps, else in JSON that they have not taken over yet.
 * @param {Annotations} a @param {Item['attached']} [attached] @returns {{app: import('../lib/library.js').App, text: string}[]}
 */
const annotated = (a, attached = []) => /** @type {const} */ (['picker', 'bleed', 'lineart', 'info']).flatMap((app) => {
  const json = attached.filter((x) => x.app === app && !x.used);
  const text = app === 'picker' ? a.picker && count(a.picker.points, 'point') : app === 'info' ? a.info && infoText(a.info.card, a.info.corrections) : '';
  return text || json.length ? [{ app, text: text || `${attachedText(json)} from JSON` }] : [];
});

/** The same as icons on the border of a picture. @param {Annotations} a @param {Item['attached']} [attached] */
const icons = (a, attached) => `<span class="annotated">${annotated(a, attached).map(({ app: id, text }) => {
  const app = APPS.find((x) => x.id === id);
  return `<img src="${app?.icon}" alt="${app?.name}" title="${esc(`${app?.name}: ${text}`)}">`;
}).join('')}</span>`;

/** What a project says beside its name. @param {Project} project @param {Date} [now] */
function facts({ head, items, changed }, now) {
  const cards = cardsOf(/** @type {Project} */ ({ items }));
  return [cards > 1 ? `${cards} cards` : `${head.width} × ${head.height} px`, `changed ${when(changed, now)}`, (head.note || '').split('\n')[0]].filter(Boolean).join(' · ');
}

/**
 * What was made from an original, by app, for a project that shows only its original: "2 cards, 3 versions", "2 × line art".
 * @param {Project} project @returns {{app: import('../lib/library.js').Made['app'], text: string}[]}
 */
function madeOf({ head, items }) {
  const results = items.filter((i) => i !== head), cards = cardsOf(/** @type {Project} */ ({ items: results }));
  return /** @type {(keyof typeof RESULTS)[]} */ (Object.keys(RESULTS)).flatMap((app) => {
    const n = results.filter((i) => i.made?.app === app).length;
    if (!n) return [];
    return [{ app, text: app === 'picker' ? `${count(cards, 'card')}${n > cards ? `, ${count(n, 'version')}` : ''}` : `${n > 1 ? `${n} × ` : ''}${RESULTS[app]}` }];
  });
}

export { annotated, attachedText, count, facts, icons, label, madeOf, size };
