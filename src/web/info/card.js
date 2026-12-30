// @ts-check
/* The tab "Card" of the card info page (plan 44): which card it is, the user's answer, similar cards, why, and what is
 * known about it. Pictures and more data come from TCGdex, only while the user allows it; without that there is no place
 * for a picture at all. The state is kept in app.js.
 */
import { esc } from '../ui/components.js';
import { answerText, cardName, cardNumber, derived, KINDS, languageName, languagesOf, setName, tcgdexCode } from './answer.js';
import { paintPiece } from './panel.js';
import { pictureOfAny } from '../lib/card-pictures.js';
import { pageURL } from '../lib/tcgdex.js';

/** @typedef {import('./answer.js').KnownCard} KnownCard */
/** @typedef {import('./answer.js').Which} Which */
/** @typedef {import('./answer.js').Answer} Answer */
/** @typedef {import('./values.js').Box} Box */
/** @typedef {{kind: import('./answer.js').Kind | null, card: KnownCard | null}} Draft what would be confirmed now */
/**
 * @typedef {object} CardState
 * @property {ImageBitmap} image
 * @property {Which | null} which null: not recognised, as models are missing
 * @property {string[]} missing models that are not there: "identity", "print"
 * @property {'browser' | 'bridge' | null} source where the card was examined
 * @property {{label: string, value: string, dot: 'clear' | 'weak' | 'none', box: Box | null}[]} signs
 * @property {Draft} draft @property {Answer | null} answer
 * @property {boolean} online TCGdex is allowed
 * @property {boolean} malie and malie.io, for cards TCGdex has no picture of
 * @property {Set<string>} open the unfolded parts: "data", "links", "all"
 * @property {{id: string, state: 'loading' | 'failed' | 'none' | 'there', data: any} | null} more what TCGdex says about the first card
 */

const SHOWN = 6; // cards of a list, until all are asked for
const PIECE = { w: 124, h: 40 }; // px, as in the other tab

/** @param {string} action @param {string} text @param {string} [mod] @param {string} [title] */
const button = (action, text, mod = '', title = '') => `<button type="button" class="toolbar__button${mod}" data-card-action="${esc(action)}"${title ? ` title="${esc(title)}"` : ''}>${text}</button>`;
const heading = (/** @type {string} */ text) => `<h3 class="card-tab__heading">${text}</h3>`;
const hint = (/** @type {string} */ text) => `<p class="card-tab__hint">${text}</p>`;

/** A small picture, or that there is none; nothing at all while TCGdex is not allowed. @param {KnownCard} c @param {CardState} s @param {KnownCard[]} [others] printings that may stand in for it */
function thumb(c, s, others = []) {
  if (!s.online) return '';
  const found = pictureOfAny(c, others, tcgdexCode(s.which?.language || null), { tcgdex: s.online, malie: s.malie });
  return found ? `<img class="card-tab__picture" data-picture="${esc(c.id)}" src="${esc(found.picture.low)}"${found.card === c ? '' : ` title="Picture of another printing: ${esc(found.card.id)}"`} alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">`
    : '<span class="card-tab__picture card-tab__picture--none" title="There is no picture of this card">no picture</span>';
}

/** Is it the user's answer, or without one what would be confirmed? @param {KnownCard} c @param {CardState} s */
const isTaken = (c, s) => (s.answer ? s.answer.card?.id === c.id : s.draft.kind === 'official' && s.draft.card?.id === c.id);
const chooseButton = (/** @type {KnownCard} */ c) => button(`choose:${c.id}`, 'Choose', '', 'This is the card: take it as your answer');

/** Are the printings a question ("Which of these is it?")? Then the first one is in that list too. @param {Which} which */
const isOpen = (which) => which.sure.art && !which.sure.printing && which.matches.length > 1;

/** One card of a list. @param {KnownCard} c @param {CardState} s @param {string} [note] */
function option(c, s, note = '') {
  const lang = s.which?.language || null, on = isTaken(c, s);
  return `<li class="card-tab__option${on ? ' card-tab__option--on' : ''}${s.online ? '' : ' card-tab__option--bare'}" data-known="${esc(c.id)}">${thumb(c, s)}
    <span class="card-tab__about">${esc(cardName(c, lang))}<small>${esc(setName(c, lang))} · ${esc(cardNumber(c))}</small><small>${esc(note || [...new Set([c.date?.slice(0, 4), c.asian ? languagesOf(c).join(', ') : ''])].filter(Boolean).join(' · '))}</small></span>
    ${on && s.answer ? '<span class="card-tab__done" role="img" aria-label="Your answer" title="Your answer">✓</span>' : chooseButton(c)}</li>`;
}

/** @param {string} title @param {string} text @param {KnownCard[]} cards @param {CardState} s @param {(c: KnownCard) => string} [note] */
function list(title, text, cards, s, note) {
  if (!cards.length) return '';
  const all = s.open.has('all'), shown = all ? cards : cards.slice(0, SHOWN);
  return `${heading(title)}${hint(text)}<ul class="card-tab__list">${shown.map((c) => option(c, s, note?.(c))).join('')}</ul>
    ${cards.length > shown.length ? button('fold:all', `Show all ${cards.length}`) : ''}`;
}

/** What the page says at the top. @param {CardState & {which: Which}} s */
function head(s) {
  const { which } = s, first = which.matches[0], lang = which.language;
  if (!first || !which.sure.art) {
    const custom = which.reasons.length > 0;
    return `<div class="card-tab__head card-tab__head--none"><div><b class="card-tab__name">${custom ? 'Not a known card, possibly custom' : 'Not recognised for sure'}</b>
      ${custom ? `<ul class="card-tab__why">${which.reasons.map((r) => `<li>${esc(r[0].toUpperCase() + r.slice(1))}</li>`).join('')}</ul>${hint('A hint, not proof: the list does not have every official card, and not every one has a picture there.')}` : hint('Compare it with the closest cards below.')}</div></div>`;
  }
  const c = first.card, sure = which.sure.printing, listed = !lang || languagesOf(c).includes(languageName(lang));
  const inWords = lang ? `${esc(languageName(lang))}${which.sure.language ? '' : '?'}` : '', sets = [...new Set(which.matches.map((m) => setName(m.card, lang)))];
  const place = !listed ? `${inWords}, set not known<div class="card-tab__hint">The same card in ${esc(languagesOf(c)[0])}: ${esc(setName(c, lang))} · ${esc(cardNumber(c))}</div>`
    : [!sure && sets.length > 1 ? (sets.length === 2 ? sets.map(esc).join(' or ') : `One of ${sets.length} sets`) : `${esc(setName(c, lang))} · ${esc(cardNumber(c))}`, inWords].filter(Boolean).join(' · ');
  const say = sure ? 'Recognised' : !listed ? `Card recognised, but the ${esc(languageName(lang))} printing is not in the list` : which.printings > 1 ? 'Card recognised, but the set is uncertain' : 'Recognised, better check the set';
  return `<div class="card-tab__head card-tab__head--${sure ? 'clear' : 'weak'}" data-known="${esc(c.id)}">${thumb(c, s, which.matches.map((m) => m.card))}<div><b class="card-tab__name">${esc(cardName(c, lang))}</b>
    <div>${place}</div>
    ${derived(c, lang) ? `<div class="card-tab__hint">Set and number are those of the Japanese printing. The ${esc(languageName(lang))} one is not in the list; ${c.category === 'Pokemon' ? 'its number is nearly always the same' : 'trainers and energies often have another number'}, so check it.</div>` : ''}
    ${c.asian && c.english && c.english !== cardName(c, lang) ? `<div class="card-tab__hint">${esc(c.english)}</div>` : ''}
    <div class="card-tab__say"><span class="info-dot info-dot--${sure ? 'clear' : 'weak'}"></span>${say}</div>${isTaken(c, s) || isOpen(which) ? '' : `<div class="card-tab__back">${chooseButton(c)}</div>`}</div></div>`;
}

/** @param {CardState} s */
function answer(s) {
  if (s.answer) {
    return `${heading('Your answer')}<p class="card-tab__answer"><span class="card-tab__done">✓</span> ${esc(answerText(s.answer))}</p>
      ${hint('Kept in this browser. It goes along with <i>Save: Values</i> and into the library. It says nothing about the boxes.')}${button('change', 'Change')}`;
  }
  const { kind, card } = s.draft, what = kind === 'official' ? (card ? `${cardName(card, s.which?.language || null)}, ${card.id}` : '') : kind === 'custom' ? 'custom card' : kind === 'artwork' ? 'artwork, not a card' : '';
  return `${heading('Your answer')}${hint(kind ? 'Suggested by the recognition. It counts once you confirm it, also if you do not check the boxes.' : 'What is it?')}
    <div class="card-tab__kinds" role="group" aria-label="What it is">${KINDS.map((k) => `<button type="button" class="toolbar__button${k.value === kind ? ' toolbar__button--active' : ''}" data-card-action="kind:${k.value}" aria-pressed="${k.value === kind}" title="${esc(k.title)}">${k.label}</button>`).join('')}</div>
    ${what ? button('confirm', `✓ Confirm: ${esc(what)}`, ' toolbar__button--primary card-tab__confirm') : kind === 'official' ? hint('Which one? Choose it in a list below.') : ''}`;
}

/** What the recognition is based on. @param {CardState} s */
const why = (s) => `${heading('Why')}<ul class="info-group__list">${s.signs.map((x, i) => `<li class="info-row card-tab__sign" data-sign="${i}"><span class="info-row__main">
  <span class="info-row__piece">${x.box ? `<canvas data-sign-piece="${i}"></canvas>` : '–'}</span><span class="info-row__text"><span class="info-row__label">${x.label}</span><span class="info-row__value">${esc(x.value)}</span></span></span>
  <span class="info-row__mark"><span class="info-dot info-dot--${x.dot}"></span></span></li>`).join('')}</ul>`;

/** @param {string} name @param {string} title @param {CardState} s @param {() => string} content */
const fold = (name, title, s, content) => `<button type="button" class="card-tab__fold" data-card-action="fold:${name}" aria-expanded="${s.open.has(name)}">${s.open.has(name) ? '▾' : '▸'} ${title}</button>${s.open.has(name) ? content() : ''}`;

/** What the list knows, and with TCGdex the rest. @param {KnownCard} c @param {CardState} s */
function data(c, s) {
  const lang = s.which?.language || null, more = s.more?.id === c.id ? s.more : null, d = more?.state === 'there' ? more.data : null;
  const attacks = (d?.attacks || []).map((/** @type {any} */ a) => [a.name, a.damage].filter(Boolean).join(' ')).join(', ');
  const rows = /** @type {[string, string | number | null | undefined][]} */ ([
    ['Kind', [c.category === 'Pokemon' ? 'Pokémon' : c.category, c.kind, c.stage, c.suffix].filter(Boolean).join(', ')], ['Type', c.types.join(', ')], ['HP', d?.hp], ['Rarity', c.rarity],
    ['Set', [setName(c, lang), c.date].filter(Boolean).join(', ')], ['Series', c.serie_names?.en || Object.values(c.serie_names || {})[0]], ['Languages', languagesOf(c).join(', ')],
    ['Illustrator', d?.illustrator], ['Attacks', attacks], ['Effect', d?.effect], ['Text', d?.description], ['Regulation', d?.regulationMark]]);
  const note = c.source ? 'TCGdex does not have this card.' : !s.online ? 'More with <i>Load from TCGdex</i> below.' : !more || more.state === 'loading' ? 'Loading more from TCGdex…' : more.state === 'failed' ? 'TCGdex does not answer now, so this is only what the list has.'
    : more.state === 'none' ? 'TCGdex has no more about it.' : 'From TCGdex.';
  return `<dl class="card-tab__data">${rows.filter(([, v]) => v).map(([k, v]) => `<dt>${k}</dt><dd>${esc(String(v))}</dd>`).join('')}</dl>${hint(note)}`;
}

/** @param {KnownCard} c */
function links(c) {
  const name = (/** @type {Record<string, string> | null} */ n) => n?.en || Object.values(n || {})[0] || '';
  const url = pageURL(c, { serie: name(c.serie_names), set: name(c.set_names), card: c.names.en || name(c.names) });
  return `<p class="card-tab__links"><a href="${esc(url)}" target="_blank" rel="noopener noreferrer">TCGdex ↗</a></p>`;
}

/** @param {CardState} s */
function missing(s) {
  const both = s.missing.includes('identity');
  const where = s.source === 'browser' ? `They are in the menu <b>▾</b> beside the connection dot, under <i>Optional models…</i>. Your pictures stay on this device.</p><p>${button('models', 'Show me where')}`
    : 'The backend gets them once with <code>uv run card-straightener models identity print</code>.';
  return `<p class="hint hint--warn">⚠ ${both ? 'To recognise the card, models are missing.' : 'The model that reads number and language is missing, so the set is only a guess.'}</p>
    ${both ? '<p>With them, this tab shows which card it is: set, number and language, similar cards, and whether it may be a custom one. <i>Regions and Values</i> works without them.</p>' : ''}<p class="card-tab__hint">${where}</p>`;
}

/** @param {CardState} s */
function html(s) {
  const online = `${heading('Pictures and data')}<label class="card-tab__online"><input type="checkbox" data-role="online"${s.online ? ' checked' : ''}> Load from TCGdex</label>
    ${hint('Pictures of the cards and more data come from tcgdex.net. It then sees which cards are shown, never your picture. This browser remembers your choice.')}
    <label class="card-tab__online"><input type="checkbox" data-role="malie"${s.malie ? ' checked' : ''}${s.online ? '' : ' disabled'}> Missing pictures from malie.io</label>
    ${hint('Fills gaps of TCGdex: some English cards since Scarlet &amp; Violet.')}`;
  if (!s.which) return `${missing(s)}${answer(s)}`;
  const which = s.which, first = which.matches[0]?.card, known = which.sure.art, printings = which.matches.slice(1).map((m) => m.card);
  const lists = !known ? list('Closest known cards', 'For comparison. If it is one of them after all, choose it.', [...which.matches.slice(0, 1), ...which.similar].map((m) => m.card), s)
    : isOpen(which) ? list('Which of these is it?', 'They all have this picture. Compare the set symbol and the number.', [first, ...printings], s)
      : list(`The same card in other sets (${which.printings - 1})`, 'If the one above is wrong, choose the right one here.', printings, s);
  const drawn = known ? list('The same drawing on other cards', 'Different cards, for example of another type.', which.drawn, s, (c) => c.types.join(', ')) : '';
  return `${s.missing.length ? missing(s) : ''}${head(/** @type {any} */ (s))}${answer(s)}${lists}${drawn}${why(s)}
    ${known && first ? fold('data', 'Card data', s, () => data(first, s)) + (first.source ? '' : fold('links', 'More about this card', s, () => links(first))) : ''}${online}`;
}

/**
 * @param {HTMLElement} root
 * @param {{onKind: (kind: import('./answer.js').Kind) => void, onChoose: (id: string) => void, onConfirm: () => void, onChange: () => void, onFold: (name: string) => void, onModels: () => void,
 *   onOnline: (on: boolean) => void, onMalie: (on: boolean) => void, onPoint: (id: string | null) => void, onSign: (i: number) => void}} on
 *   onPoint: the mouse is at a known card; onSign: at a sign, -1: none
 */
export function createCardTab(root, on) {
  let built = '';
  /** @type {ImageBitmap | null} */ let builtOf = null;
  /** @type {Record<string, (value: string) => void>} */
  const actions = { kind: (v) => on.onKind(/** @type {any} */ (v)), choose: on.onChoose, confirm: on.onConfirm, change: on.onChange, fold: on.onFold, models: on.onModels };
  root.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-card-action]'));
    const [action, ...value] = (el?.dataset.cardAction || '').split(':');
    actions[action]?.(value.join(':'));
    if (action === 'models') e.stopPropagation(); // the click must not close the menu that it opens
  });
  root.addEventListener('change', (e) => { const el = /** @type {HTMLInputElement} */ (e.target); if (el.dataset.role === 'online') on.onOnline(el.checked); if (el.dataset.role === 'malie') on.onMalie(el.checked); });
  root.addEventListener('pointerover', (e) => {
    if (e.pointerType !== 'mouse') return;
    const el = /** @type {HTMLElement} */ (e.target);
    on.onPoint(/** @type {HTMLElement | null} */ (el.closest('[data-known]'))?.dataset.known || null);
    on.onSign(Number(/** @type {HTMLElement | null} */ (el.closest('[data-sign]'))?.dataset.sign ?? -1));
  });
  root.addEventListener('pointerleave', () => { on.onPoint(null); on.onSign(-1); });
  root.addEventListener('error', (e) => { // a picture that the list expects, but TCGdex does not have (any more)
    const img = /** @type {HTMLElement} */ (e.target);
    if (!img.dataset?.picture) return;
    img.outerHTML = '<span class="card-tab__picture card-tab__picture--none" title="The picture is not there, or the site does not answer">no picture</span>';
  }, true);
  return {
    /** @param {CardState | null} s null: nothing examined yet */
    update(s) {
      const next = s ? html(s) : '<p class="hint">Which card it is appears here: name, set, number and language, similar cards, and whether it may be a custom one.</p>';
      if (next === built && builtOf === (s?.image || null)) return; // a click needs the same button at press and release
      const focused = /** @type {HTMLElement | null} */ (root.contains(document.activeElement) ? document.activeElement : null)?.dataset.cardAction;
      built = next;
      builtOf = s?.image || null;
      root.innerHTML = next;
      if (focused) /** @type {HTMLElement | null} */ (root.querySelector(`[data-card-action="${CSS.escape(focused)}"]`))?.focus();
      if (s) for (const cv of /** @type {NodeListOf<HTMLCanvasElement>} */ (root.querySelectorAll('[data-sign-piece]'))) {
        const { box } = s.signs[Number(cv.dataset.signPiece)];
        if (box) paintPiece(cv, s.image, box, PIECE);
      }
    },
  };
}

/** The picture of a card for the comparison, and what it shows. @param {KnownCard} c @param {KnownCard[]} others printings that may stand in for it @param {string | null} lang @param {import('../lib/card-pictures.js').Allowed} allowed */
export function pictured(c, others, lang, allowed) {
  const found = pictureOfAny(c, others, tcgdexCode(lang), allowed), p = found?.picture;
  const of = !p ? '' : ` · picture: ${languageName(p.language)}${found.card === c ? '' : `, ${found.card.id}`}${p.from === 'TCGdex' ? '' : `, ${p.from}`}`;
  return { key: `${c.id} ${p?.low || ''}`, low: p?.low || null, high: p?.high || null, caption: `${cardName(c, lang)} · ${setName(c, lang)} ${cardNumber(c)}${of}` };
}
