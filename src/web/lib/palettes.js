// @ts-check
/* The palettes of pens that this browser keeps, and the pens that somebody does not have (plan 31). Line art uses them
 * (../lineart/palettes.js), and the library puts them into its backup. The file format is that of lineart/pens.py. No DOM.
 */

/** @typedef {{code: string, hex: string, name?: string}} Pen */
/** @typedef {{id: string, name: string, brand?: string, series?: string, kind?: string, source?: string, url?: string, colors: Pen[]}} Palette */
/** @typedef {{loaded: Palette[], missing: Record<string, string[]>}} Kept missing: codes of the pens that somebody does not own, by the id of the palette; also of palettes that come with the app */

const KEY = 'cs.lineart.palettes';
const LONGEST_LABEL = 24; // these limits as in pens.py
const MOST = 1000;
const ABOUT = /** @type {const} */ (['brand', 'series', 'kind', 'source', 'url']);

/** A palette from the text of a file; an Error says what is wrong with it. @param {string} text @returns {Omit<Palette, 'id'>} */
function parsePalette(text) {
  /** @type {any} */ let data;
  try { data = JSON.parse(text); } catch { throw new Error('the file is not JSON'); }
  if (!data || typeof data !== 'object' || typeof data.name !== 'string' || !data.name.trim()) throw new Error('it has no "name"');
  if (!Array.isArray(data.colors) || !data.colors.length || data.colors.length > MOST) throw new Error(`"colors" must be a list of 1 to ${MOST} colours`);
  const colors = data.colors.map((/** @type {any} */ c) => {
    if (!c || typeof c.code !== 'string' || typeof c.hex !== 'string' || (c.name !== undefined && typeof c.name !== 'string')) throw new Error('every colour needs "code" and "hex" as text');
    const code = c.code.trim(), name = (c.name || '').trim(), hex = c.hex.trim().replace(/^#+/, '').toLowerCase();
    if (!code || code.length > LONGEST_LABEL || name.length > LONGEST_LABEL) throw new Error(`a code is missing, or a code or name has more than ${LONGEST_LABEL} characters`);
    if (!/^[0-9a-f]{6}$/.test(hex)) throw new Error(`${code}: "hex" must be six hex digits`);
    return { code, hex, ...(name ? { name } : {}) };
  });
  if (new Set(colors.map((/** @type {Pen} */ c) => c.code)).size < colors.length) throw new Error('two colours have the same code');
  return { name: data.name.trim().slice(0, 200), ...Object.fromEntries(ABOUT.filter((k) => data[k]).map((k) => [k, String(data[k]).slice(0, 200)])), colors };
}

/** Name and pens as text, to tell whether two palettes are the same; the order of the pens does not matter. @param {{name: string, colors: Pen[]}} p */
const paletteContent = (p) => JSON.stringify([p.name.trim(), p.colors.map((c) => [c.code, c.hex.replace(/^#+/, '').toLowerCase(), c.name || '']).sort((a, b) => (a[0] < b[0] ? -1 : 1))]);

/** @returns {Kept} */
function readKept() {
  /** @type {Kept} */ const kept = { loaded: [], missing: {} };
  try {
    const data = JSON.parse(localStorage.getItem(KEY) || '{}');
    if (Array.isArray(data.loaded)) kept.loaded = data.loaded;
    if (data.missing && typeof data.missing === 'object') kept.missing = data.missing;
  } catch { /* none */ }
  return kept;
}

/** Throws if the browser cannot keep it. @param {Kept} kept */
function writeKept(kept) { localStorage.setItem(KEY, JSON.stringify(kept)); }

/** Another tab changed them. @param {() => void} run */
const onKeptElsewhere = (run) => { globalThis.addEventListener?.('storage', (e) => { if (/** @type {StorageEvent} */ (e).key === KEY) run(); }); };

/**
 * The palettes of a backup on top of those that are here; nothing is replaced. One with the same name but other pens comes in
 * addition, and the pens that are missing count only for palettes that have no such list here.
 * @param {Kept} here @param {{palettes: Omit<Palette, 'id'>[], missing: Record<string, string[]>}} backup @returns {{kept: Kept, added: string[], known: number, ticks: number}} added: names
 */
function mergedPalettes(here, { palettes, missing }) {
  const kept = { loaded: [...here.loaded], missing: { ...here.missing } }, added = /** @type {string[]} */ ([]), renamed = new Map();
  let known = 0, ticks = 0;
  for (const p of palettes) {
    // one that came as "Name (2)" before is the same, too
    const there = kept.loaded.find((q) => q.name.replace(/ \(\d+\)$/, '') === p.name.replace(/ \(\d+\)$/, '') && paletteContent({ ...q, name: '' }) === paletteContent({ ...p, name: '' }));
    if (there) { known++; renamed.set(`file:${p.name}`, there.id); continue; }
    let name = p.name;
    for (let n = 2; kept.loaded.some((q) => q.name === name); n++) name = `${p.name} (${n})`;
    kept.loaded.push({ ...p, name, id: `file:${name}` });
    renamed.set(`file:${p.name}`, `file:${name}`);
    added.push(name);
  }
  for (const [old, codes] of Object.entries(missing)) {
    const id = renamed.get(old) || old;
    if (kept.missing[id] || !codes.length) continue;
    kept.missing[id] = codes;
    ticks++;
  }
  return { kept, added, known, ticks };
}

export { mergedPalettes, onKeptElsewhere, paletteContent, parsePalette, readKept, writeKept };
