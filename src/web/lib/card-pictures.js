// @ts-check
/* Which picture shows a known card (plan 44): TCGdex first. Only if it has none at all, malie.io, which the user allows
 * separately; its addresses follow from set and number (checked with all 515 cards it adds). Only addresses for <img>, no DOM.
 */
import { pictureLanguage, pictureURL } from './tcgdex.js';

/** @typedef {import('./tcgdex.js').Printing & {id?: string, names?: Record<string, string>}} Shown */
/** @typedef {{tcgdex: boolean, malie: boolean}} Allowed malie: counts only together with tcgdex, as it only fills gaps */
/** @typedef {{low: string, high: string | null, language: string, from: 'TCGdex' | 'malie.io'}} CardPicture high: null if there is no larger one */

const MALIE = 'https://cdn.malie.io/file/malie-io/tcgl/cards/jpg/en';
/** Sets that malie.io names differently. @type {Record<string, string>} */
const SETS = { svp: 'svbsp', mep: 'mebsp', 'sv10.5w': 'rsv10-5', 'sv10.5b': 'zsv10-5', '30th': 'me5-5' };

/** The picture at malie.io: English cards since Scarlet & Violet. @param {Shown} card @returns {string | null} */
export function malieURL(card) {
  if (!['sv', 'me'].includes(card.serie) || !card.names?.en || !/^\d+$/.test(card.number)) return null;
  const m = /^(sv|me)0?(\d+)(?:\.(\d))?$/.exec(card.set);
  const set = SETS[card.set] || (m ? `${m[1]}${m[2]}${m[3] ? `-${m[3]}` : ''}` : ['sve', 'mee'].includes(card.set) ? card.set : null);
  return set && `${MALIE}/${set}/${set}_en_${card.number.padStart(3, '0')}_std.jpg`;
}

/** @param {Shown} card @param {string} lang of TCGdex @param {Allowed} allowed @returns {CardPicture | null} */
export function cardPicture(card, lang, allowed) {
  if (!allowed.tcgdex) return null;
  const language = pictureLanguage(card, lang), low = pictureURL(card, lang, 'low');
  if (language && low) return { low, high: pictureURL(card, lang, 'high'), language, from: 'TCGdex' };
  const url = allowed.malie ? malieURL(card) : null;
  return url ? { low: url, high: null, language: 'en', from: 'malie.io' } : null;
}

/** The card itself, else another printing with the same drawing that has a picture. @template {Shown} T @param {T} card @param {T[]} printings @param {string} lang @param {Allowed} allowed @returns {{card: T, picture: CardPicture} | null} */
export function pictureOfAny(card, printings, lang, allowed) {
  for (const c of [card, ...printings]) {
    const picture = cardPicture(c, lang, allowed);
    if (picture) return { card: c, picture };
  }
  return null;
}
