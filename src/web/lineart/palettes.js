// @ts-check
/* Palettes of pens for colour by numbers (plan 31): those of the backend (data/pens/) or, on a
 * static page, of the build (palettes.json), and those loaded from a file, which this browser keeps. The file format and the matching are in lineart/pens.py.
 */
import { esc } from '../ui/components.js';

/** @typedef {{code: string, hex: string, name?: string}} Pen */
/** @typedef {{id: string, name: string, brand?: string, series?: string, kind?: string, source?: string, url?: string, colors: Pen[]}} Palette */
/** @typedef {{number: number, color: string, share: number, pen?: string, pen_color?: string, difference?: number, poor?: boolean}} LegendColor */
/** @typedef {{colors: LegendColor[], poor_share: number}} Legend */

const KEY = 'cs.lineart.palettes';
const LONGEST_LABEL = 24; // these limits as in pens.py
const MOST = 1000;
const ABOUT = /** @type {const} */ (['brand', 'series', 'kind', 'source', 'url']);

/** A palette from the text of a file; an Error says what is wrong with it. @param {string} text @returns {Omit<Palette, 'id'>} */
export function parsePalette(text) {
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
const content = (p) => JSON.stringify([p.name.trim(), p.colors.map((c) => [c.code, c.hex.replace(/^#+/, '').toLowerCase(), c.name || '']).sort((a, b) => (a[0] < b[0] ? -1 : 1))]);

/**
 * The entries of a list to choose a palette from, after its own first ones. Palettes of this browser stand in a group of
 * their own, and say so in their name, too, if another one is called the same.
 * @param {Palette[]} all @param {string} chosen its id; a palette that is not here is listed as such
 */
export function paletteOptions(all, chosen) {
  const known = ['', 'names'].includes(chosen) || all.some((p) => p.id === chosen), mine = (/** @type {{id: string}} */ p) => p.id.startsWith('file:');
  const option = (/** @type {{id: string, name: string}} */ p) => `<option value="${esc(p.id)}">${esc(p.name)}${mine(p) && all.some((o) => !mine(o) && o.name === p.name) ? ' (in this browser)' : ''}</option>`;
  const group = (/** @type {string} */ label, /** @type {string} */ options) => (options ? `<optgroup label="${label}">${options}</optgroup>` : '');
  return group('Pens', all.filter((p) => !mine(p)).map(option).join(''))
    + group('Pens kept in this browser', all.filter(mine).map(option).join(''))
    + (known ? '' : `<option value="${esc(chosen)}">${esc(chosen.replace(/^file:/, ''))} (not here)</option>`)
    + '<option value="load">load a palette…</option>';
}

/**
 * @param {{fetch: () => Promise<{palettes: Palette[], errors: {file: string, error: string}[]}>, onError: (text: string) => void}} env
 *   fetch: the palettes of the backend or the build
 */
export function createPalettes(env) {
  /** @type {Palette[]} */ let remote = [];
  /** @type {{loaded: Palette[], missing: Record<string, string[]>}} missing: codes of the pens that somebody does not own, by palette */
  const kept = { loaded: [], missing: {} };
  try {
    const data = JSON.parse(localStorage.getItem(KEY) || '{}');
    if (Array.isArray(data.loaded)) kept.loaded = data.loaded;
    if (data.missing && typeof data.missing === 'object') kept.missing = data.missing;
  } catch { /* none */ }
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(kept)); } catch { env.onError('This browser could not keep the palette for the next visit.'); }
  }
  /** @param {string} id */
  const get = (id) => [...remote, ...kept.loaded].find((p) => p.id === id) || null;
  /** The same palette from the other place: a file that the backend has as well. @param {string} id */
  function twin(id) {
    const p = get(id);
    return (p && (id.startsWith('file:') ? remote : kept.loaded).find((o) => content(o) === content(p))) || null;
  }
  return {
    /** Ask the backend; its palettes stay known if it does not answer. */
    async refresh() {
      const answer = await env.fetch().catch(() => null);
      if (!answer) return;
      if (answer.palettes.length) remote = answer.palettes;
      for (const e of answer.errors) env.onError(`Palette ${e.file}: ${e.error}`);
    },
    /** Each once: of two that are the same the chosen one, else that of the backend. The copy stays stored, for a visit without the backend. @param {string} chosen its id */
    all(chosen) {
      const copies = new Set(kept.loaded.map((p) => p.id).filter((id) => twin(id))), other = copies.has(chosen) ? twin(chosen)?.id : null;
      return [...remote, ...kept.loaded].filter((p) => p.id === chosen || (p.id !== other && !copies.has(p.id)));
    },
    get,
    /** Without the pens that are not there. @param {string} id @returns {Pen[]} */
    pens(id) {
      const missing = new Set(kept.missing[id] || kept.missing[twin(id)?.id || ''] || []);
      return (get(id)?.colors || []).filter((c) => !missing.has(c.code));
    },
    /** @param {string} id @param {string[]} codes the pens that somebody does not own */
    setMissing(id, codes) {
      for (const k of [id, twin(id)?.id]) if (k) { if (codes.length) kept.missing[k] = codes; else delete kept.missing[k]; }
      save();
    },
    /** Add a palette, in place of a loaded one with the same name; one that the backend has too is not kept again. @param {string} text of the file @returns {Palette} */
    load(text) {
      const p = parsePalette(text), palette = { ...p, id: `file:${p.name}` }, there = remote.find((o) => content(o) === content(p));
      if (there) return there;
      kept.loaded = [...kept.loaded.filter((x) => x.id !== palette.id), palette];
      save();
      return palette;
    },
    /**
     * The palette with exactly these pens: the named one, else another one here, else they become a palette of their own, which
     * replaces none. @param {string} id @param {string} name @param {any} colors of saved settings, checked here
     * @returns {{id: string, added: string}} added: its name, if it is new here; rejects what is no list of pens
     */
    fitting(id, name, colors) {
      const pens = parsePalette(JSON.stringify({ name: name || 'Pens', colors })), key = (/** @type {Pen[]} */ list) => list.map((c) => `${c.code} ${c.hex}`).sort().join();
      const all = [...remote, ...kept.loaded], wanted = key(pens.colors);
      const found = [get(id), ...all].find((p) => p && key(this.pens(p.id)) === wanted);
      if (found) return { id: found.id, added: '' };
      let free = pens.name;
      for (let n = 2; all.some((p) => p.name === free); n++) free = `${pens.name} (${n})`;
      return { id: this.load(JSON.stringify({ ...pens, name: free })).id, added: free };
    },
    /** @param {string} id */
    remove(id) {
      kept.loaded = kept.loaded.filter((p) => p.id !== id);
      delete kept.missing[id];
      save();
    },
  };
}

/** The window with a palette: what it is, and its pens with a tick for those that are there.
 * @param {Palette} p @param {Set<string>} owned codes @param {Legend | null} legend of the drawing, to mark the pens it uses
 * @param {boolean} [numbered] the drawing shows its numbers */
export function paletteHTML(p, owned, legend, numbered = true) {
  /** @type {Map<string, number[]>} */ const numbers = new Map();
  for (const c of legend?.colors || []) if (c.pen) numbers.set(c.pen, [...(numbers.get(c.pen) || []), c.number]);
  const rows = [['Brand', p.brand], ['Series', p.series], ['Kind', p.kind], ['Pens', `<span data-role="pen-count">${countText(owned.size, p.colors.length)}</span>`], ['Colours from', p.source],
    ['Page', p.url && /^https?:\/\//i.test(p.url) ? `<a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${esc(p.url)}</a>` : p.url]];
  return `<div class="palette" data-palette="${esc(p.id)}">
    <dl class="palette__about">${rows.filter(([, v]) => v).map(([k, v]) => `<dt>${k}</dt><dd>${k === 'Pens' || (k === 'Page' && v?.startsWith('<a ')) ? v : esc(String(v))}</dd>`).join('')}</dl>
    <p class="palette__hint">Take the tick off pens that you do not have; the drawing then does without them. ${numbered ? 'A number shows where the current drawing uses a pen.' : 'A ✓ marks the pens that the current drawing uses.'} Colours on the screen only come close to those on paper.</p>
    <div class="palette__tools"><button type="button" class="dialog__button" data-pens="all">Tick all</button><button type="button" class="dialog__button" data-pens="none">Tick none</button>
      ${p.id.startsWith('file:') ? '<button type="button" class="dialog__button" data-pens="remove">Remove this palette</button>' : ''}</div>
    <div class="palette__pens">${p.colors.map((c) => {
      const used = numbers.get(c.code);
      return `<label class="pen${used ? ' pen--used' : ''}" title="${esc([c.code, c.name, `#${c.hex}`].filter(Boolean).join(' · '))}${used ? (numbered ? `, number ${used.join(', ')} in the drawing` : ', used in the drawing') : ''}">
        <span class="pen__color" style="background:#${c.hex}">${used ? `<b class="pen__number">${numbered ? used.join(', ') : '✓'}</b>` : ''}</span>
        <span class="pen__code"><input type="checkbox" data-pen="${esc(c.code)}"${owned.has(c.code) ? ' checked' : ''}> ${esc(c.code)}</span>${c.name ? `<span class="pen__name">${esc(c.name)}</span>` : ''}</label>`;
    }).join('')}</div></div>`;
}

/** @param {number} owned @param {number} all */
export const countText = (owned, all) => (owned === all ? `${all}` : `${owned} of ${all} ticked`);

/** What the section says about the legend. @param {Legend} legend @param {boolean} [numbered] the page shows its numbers; else only the pens are named */
export function legendNotes(legend, numbered = true) {
  const n = legend.colors.length, notes = [`${n} colour${n === 1 ? '' : 's'} on the page.`];
  if (!legend.colors.some((c) => c.pen)) return notes;
  const poor = legend.colors.filter((c) => c.poor);
  notes.push(poor.length ? `No good match (${Math.round(legend.poor_share * 100)} % of the picture): ${(numbered ? poor.map((c) => `${c.number} (${c.pen})`) : [...new Set(poor.map((c) => c.pen))]).join(', ')}.` : 'Every colour has a good match.');
  if (!numbered) return notes;
  /** @type {Map<string, number[]>} */ const by = new Map();
  for (const c of legend.colors) by.set(c.pen || '', [...(by.get(c.pen || '') || []), c.number]);
  const shared = [...by].filter(([, list]) => list.length > 1);
  if (shared.length) notes.push(`The same pen for: ${shared.map(([pen, list]) => `${list.join(' and ')} (${pen})`).join(', ')}.`);
  return notes;
}
