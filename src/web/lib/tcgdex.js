// @ts-check
/* Card pictures and card data from TCGdex (plan 44), only while the user allows it. Our own small client instead of
 * their SDK, as only two things are needed and the server should have little work with it:
 *
 * - Pictures are only addresses for <img>: TCGdex marks them as unchanging, so the browser keeps them. `low` is for lists,
 *   `high` for the comparison with one card.
 * - Card data changes once a day at most, but is sent as "do not store". So it is kept here for a day, and used longer if
 *   TCGdex does not answer. A card that is not there is remembered as well.
 * - The same question is asked once at a time, at most two different ones at once, and after "too many requests" or an
 *   error of the server there is a pause that gets longer.
 *
 * No DOM. The network, the clock and the storage come from outside, for the tests.
 */

const PICTURES = 'https://assets.tcgdex.net', DATA = 'https://api.tcgdex.net/v2', PAGES = 'https://tcgdex.net/database';
export const DAY = 24 * 3600 * 1000; // ms
const CACHE = 'card-straightener-tcgdex', DATE = 'x-kept-at';
const KEPT = 300; // answers
const AT_ONCE = 2;
const PAUSE = { first: 5000, most: 10 * 60 * 1000 }; // ms
const TIMEOUT = 12000; // ms

/**
 * A printing as the list of known cards has it. pictures: languages in which TCGdex has a picture of it.
 * @typedef {{serie: string, set: string, number: string, pictures: string[]}} Printing
 */
/** @typedef {{at: number, data: any}} Kept data: null if TCGdex does not have the card */
/** @typedef {{get(key: string): Promise<Kept | null>, put(key: string, kept: Kept): Promise<void>, clear(): Promise<void>}} Store */

/** The language to show a picture in: the card's own, else English, else any. @param {Printing} card @param {string} lang @returns {string | null} */
export function pictureLanguage(card, lang) {
  return [lang, lang.split('-')[0], 'en'].find((l) => card.pictures.includes(l)) || card.pictures[0] || null;
}

/** @param {Printing} card @param {string} lang @param {'low' | 'high'} quality low: 245 × 337 px, high: 600 × 825 px @returns {string | null} */
export function pictureURL(card, lang, quality) {
  const l = pictureLanguage(card, lang);
  return l && [PICTURES, ...[l, card.serie, card.set, card.number].map(encodeURIComponent), `${quality}.webp`].join('/');
}

/** The page of the card, for a link. Its address contains the English names. @param {Printing} card @param {{serie: string, set: string, card: string}} names */
export function pageURL(card, names) {
  const part = (/** @type {string} */ id, /** @type {string} */ name) => encodeURIComponent(`${id}-${name.toLowerCase().replace(/\s+/g, '-')}`);
  return [PAGES, part(card.serie, names.serie), part(card.set, names.set), part(card.number, names.card)].join('/');
}

/** Answers in the browser's cache storage; without it (http in the local network) only until the page closes. @returns {Store} */
export function createStore() {
  /** @type {Map<string, Kept>} */ const memory = new Map();
  const open = async () => { try { return typeof caches === 'undefined' ? null : await caches.open(CACHE); } catch { return null; } }; // private mode
  return {
    async get(key) {
      if (memory.has(key)) return memory.get(key) || null;
      try {
        const res = await (await open())?.match(key);
        return res ? { at: Number(res.headers.get(DATE)) || 0, data: await res.json() } : null;
      } catch { return null; }
    },
    async put(key, kept) {
      memory.set(key, kept);
      try {
        const cache = await open();
        if (!cache) return;
        await cache.put(key, new Response(JSON.stringify(kept.data), { headers: { 'content-type': 'application/json', [DATE]: String(kept.at) } }));
        const keys = await cache.keys(); // the oldest first
        for (const old of keys.slice(0, Math.max(0, keys.length - KEPT))) await cache.delete(old);
      } catch { /* full: asked again next time */ }
    },
    async clear() {
      memory.clear();
      try { await caches.delete(CACHE); } catch { /* there is none */ }
    },
  };
}

/** @param {{allowed: () => boolean, store?: Store, fetch?: typeof fetch, now?: () => number}} env allowed: asked before every request */
export function createTcgdex({ allowed, store = createStore(), fetch: load = (...a) => fetch(...a), now = Date.now }) {
  /** @type {Map<string, Promise<any>>} */ const asking = new Map();
  /** @type {(() => void)[]} */ const waiting = [];
  let running = 0, quietUntil = 0, pause = PAUSE.first;

  /** One request, when it is its turn. @param {string} url @returns {Promise<any>} null: not there; throws if there is no answer */
  async function request(url) {
    if (running >= AT_ONCE) await new Promise((go) => { waiting.push(() => go(undefined)); });
    else running++;
    try {
      if (!allowed()) throw new Error('Loading from TCGdex is switched off');
      if (now() < quietUntil) throw new Error('TCGdex is busy, please try again later');
      const res = await load(url, { signal: AbortSignal.timeout(TIMEOUT), credentials: 'omit', referrerPolicy: 'no-referrer' });
      if (res.status === 429 || res.status >= 500) {
        const asked = Number(res.headers.get('retry-after')) * 1000 || 0;
        quietUntil = now() + Math.min(PAUSE.most, Math.max(asked, pause));
        pause = Math.min(PAUSE.most, pause * 2);
        throw new Error(`TCGdex answered with ${res.status}`);
      }
      pause = PAUSE.first;
      if (res.status === 404) return null;
      if (!res.ok) throw new Error(`TCGdex answered with ${res.status}`);
      return await res.json();
    } finally {
      const next = waiting.shift(); // it takes over this place
      if (next) next(); else running--;
    }
  }

  /**
   * Flow: a younger answer than a day -> the same question that is already asked -> TCGdex -> if that fails, an older answer.
   * @param {string} url @returns {Promise<any>} null: TCGdex does not have it
   */
  function ask(url) {
    const same = asking.get(url);
    if (same) return same;
    const answer = (async () => {
      const kept = await store.get(url);
      if (kept && now() - kept.at < DAY) return kept.data;
      try {
        const data = await request(url);
        await store.put(url, { at: now(), data });
        return data;
      } catch (err) {
        if (kept?.data) return kept.data;
        throw err;
      }
    })().finally(() => asking.delete(url));
    asking.set(url, answer);
    return answer;
  }

  return {
    /** What TCGdex says about a printing, in the card's language, else in English. @param {Printing} card @param {string} lang @returns {Promise<any>} null: it does not have it */
    async card(card, lang) {
      if (!allowed()) return null;
      const url = (/** @type {string} */ l) => `${DATA}/${encodeURIComponent(l)}/cards/${encodeURIComponent(`${card.set}-${card.number}`)}`;
      return (await ask(url(lang))) || (lang === 'en' ? null : ask(url('en')));
    },
    /** Forget what was kept, e.g. when the user switches it off. */
    clear: () => store.clear(),
  };
}
