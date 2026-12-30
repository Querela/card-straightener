// @ts-check
/* Which card it is, as the user says (plan 44): what the page suggests, what is kept and saved. No DOM. The answer stands
 * for itself: it says nothing about the boxes, and the corrections of the boxes say nothing about it.
 */

/** @typedef {'official' | 'custom' | 'artwork'} Kind */
/** @typedef {{id: string, serie: string, set: string, number: string, total: number | null, date: string | null, asian: boolean, names: Record<string, string>, english: string | null,
 *   set_names: Record<string, string>, serie_names: Record<string, string>, category: string, kind: string | null, stage: string | null, suffix: string | null, types: string[], rarity: string | null, pictures: string[], also?: string[], source?: string | null}} KnownCard a printing in the list (identity.py);
 *   also: languages the list does not have, but in which the card has the same set and number (Korean, by the Japanese one); source: where the card is from, if TCGdex does not have it */
/** @typedef {{card: KnownCard, score: number, likeness: number | null}} Match */
/** @typedef {{matches: Match[], printings: number, drawn: KnownCard[], similar: Match[], language: string | null, language_share: number, number: string | null,
 *   sure: {art: boolean, printing: boolean, language: boolean}, suggestion: 'official' | 'custom' | null, reasons: string[]}} Which `Identity.record` */
/** @typedef {{id: string, serie: string, set: string, number: string, name: string, language: string | null}} Chosen */
/** @typedef {{kind: Kind, card?: Chosen, at: string}} Answer card: only with "official"; at: when it was given */

/** @type {{value: Kind, label: string, title: string}[]} */
export const KINDS = [
  { value: 'official', label: 'Official', title: 'A card of the publisher, in any language' },
  { value: 'custom', label: 'Custom', title: 'Made by a fan: a proxy, a card of one’s own, or an altered one' },
  { value: 'artwork', label: 'Artwork', title: 'A picture without the parts of a card' },
];

const NAMES = /** @type {Record<string, string>} */ ({ en: 'English', fr: 'French', de: 'German', es: 'Spanish', it: 'Italian', pt: 'Portuguese', ja: 'Japanese', ko: 'Korean', 'zh-Hans': 'Simplified Chinese',
  'zh-Hant': 'Traditional Chinese', th: 'Thai', id: 'Indonesian', 'pt-br': 'Portuguese (Brazil)', 'es-mx': 'Spanish (Latin America)' });
/** The language models' codes -> those of TCGdex. */
const CODES = /** @type {Record<string, string>} */ ({ 'zh-Hans': 'zh-cn', 'zh-Hant': 'zh-tw' });

/** @param {string | null} lang */
export const languageName = (lang) => (lang ? NAMES[lang] || NAMES[Object.keys(CODES).find((k) => CODES[k] === lang) || ''] || lang : '');
/** @param {string | null} lang */
export const tcgdexCode = (lang) => (lang && CODES[lang]) || lang || 'en';

/** In a language, else in English, else in any. @param {Record<string, string> | null} names @param {string | null} lang */
const inLanguage = (names, lang) => names?.[tcgdexCode(lang)] || names?.en || Object.values(names || {})[0] || '';
/** @param {KnownCard} c @param {string | null} lang */
export const cardName = (c, lang) => c.names[tcgdexCode(lang)] || c.names.en || c.english || inLanguage(c.names, lang) || c.id;
/** @param {KnownCard} c @param {string | null} lang */
export const setName = (c, lang) => inLanguage(c.set_names, lang) || c.set;
/** As printed, e.g. "113/132". @param {KnownCard} c */
export const cardNumber = (c) => (c.total && /^\d+$/.test(c.number) ? `${c.number}/${c.total}` : c.number);

/** The languages the list knows a card in. @param {KnownCard} c */
export const languagesOf = (c) => [...new Set([...Object.keys(c.names), ...(c.also || [])].map(languageName))];

/** Does this language of the card only follow from another one? @param {KnownCard} c @param {string | null} lang */
export const derived = (c, lang) => !!lang && (c.also || []).includes(lang);

/** What an answer keeps of a card, so that it can be read without the list. @param {KnownCard} c @param {string | null} language @returns {Chosen} */
export const chosenCard = (c, language) => ({ id: c.id, serie: c.serie, set: c.set, number: c.number, name: cardName(c, language), language });

/**
 * What is preselected; it counts only once the user confirms it.
 * @param {Which | null} which null: without the models @param {any} record `CardInfo.record`
 * @returns {{kind: Kind, card: KnownCard | null} | null} null: no idea; card null: which one is for the user to choose
 */
export function suggested(which, record) {
  const bare = !record.era && !record.layout && !record.border; // nothing of a card's frame
  if (!which) return null;
  if (which.suggestion === 'custom') return { kind: bare ? 'artwork' : 'custom', card: null };
  const best = which.matches[0]?.card || null;
  return which.suggestion === 'official' ? { kind: 'official', card: which.sure.printing || which.printings === 1 ? best : null } : null;
}

/** @param {any} a stored or from a file @returns {Answer | null} */
export function usableAnswer(a) {
  if (!a || typeof a !== 'object' || !KINDS.some((k) => k.value === a.kind)) return null;
  const at = typeof a.at === 'string' ? a.at : '', c = a.card;
  if (a.kind !== 'official') return { kind: a.kind, at };
  if (!c || !['id', 'serie', 'set', 'number', 'name'].every((k) => typeof c[k] === 'string' && c[k].length < 200)) return null;
  return { kind: 'official', card: { id: c.id, serie: c.serie, set: c.set, number: c.number, name: c.name, language: typeof c.language === 'string' ? c.language : null }, at };
}

/** The same answer, whenever it was given? @param {Answer | null} a @param {Answer | null} b */
export const sameAnswer = (a, b) => a?.kind === b?.kind && a?.card?.id === b?.card?.id && a?.card?.language === b?.card?.language;

/** @param {Answer} a */
export const answerText = (a) => (a.kind === 'official' && a.card ? `${a.card.name}, ${a.card.id}${a.card.language ? `, ${languageName(a.card.language)}` : ''}` : a.kind === 'custom' ? 'Custom card' : 'Artwork, not a card');

/**
 * For the saved JSON: what was recognised, in short, and the user's answer. null: neither.
 * @param {Which | null | undefined} which @param {Answer | null} answer
 */
export function cardJSON(which, answer) {
  const short = (/** @type {KnownCard} */ c) => ({ id: c.id, name: cardName(c, which?.language || null) });
  if (!which && !answer) return null;
  return {
    recognised: which ? { suggestion: which.suggestion, sure: which.sure, language: which.language, number: which.number, reasons: which.reasons,
      candidates: which.matches.slice(0, 8).map((m) => ({ ...short(m.card), likeness: m.likeness })) } : null,
    answer, // null: the user has not said anything; `edited` holds the corrected boxes, which this does not judge
  };
}
