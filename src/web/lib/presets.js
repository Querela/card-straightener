// @ts-check
/* Named presets for the settings of the apps (plan 50, docs/library.md): one list for all apps, kept in this browser. Here is
 * what follows from the data, as pure functions, and the store over localStorage; the window is in ../ui/presets.js. Which
 * settings an app has, and which values are valid, is said by the app: values from a file are only checked for their shape.
 *
 * The defaults from the time of saving are kept, too, so that one can tell later what a preset changes. Presets with the same
 * defaults share one entry, which goes with the last of them.
 */
import { same } from './history.js';
import { cleanMaker } from './maker.js';
import { sha256 } from './storage.js';

/** @typedef {'picker' | 'bleed' | 'lineart' | 'info'} App */
/** @typedef {Record<string, any>} Values settings or a view, by name */
/** @typedef {{settings?: Values, view?: Values}} Parts settings: what changes the result; view: what is only shown */
/**
 * @typedef {Parts & {id: string, app: App, name: string, description: string, created: string, updated: string,
 *   maker?: import('./maker.js').Maker, defaults?: string}} Preset defaults: the id of an entry of the list of defaults
 */
/** @typedef {{id: string, app: App, version: string, values: Parts}} Defaults version: of the app that stored them first, for reading */
/** @typedef {{format: number, defaults: Defaults[], presets: Preset[]}} Presets as they are stored and saved to a file */
/**
 * A setting as the list shows it. text: the value in words; value: what is compared, if it is not just the value of this name
 * @typedef {{name: string, label: string, group: string, text: (value: any, all: Values) => string, value?: (all: Values) => any}} Field
 */

const KEY = 'cs.presets', FORMAT = 1;
const APPS = ['picker', 'bleed', 'lineart', 'info'];
const LONGEST_NAME = 80, LONGEST_TEXT = 1000, LARGEST = 200e3; // characters; the last one of the settings of one preset as JSON

// ==========================================================================
// Section: reading — nothing in a file or in the storage is trusted
// ==========================================================================

const isObject = (/** @type {any} */ v) => !!v && typeof v === 'object' && !Array.isArray(v);
const text = (/** @type {any} */ v, /** @type {number} */ most) => (typeof v === 'string' ? v.trim().slice(0, most) : '');
const time = (/** @type {any} */ v) => (typeof v === 'string' && Number.isFinite(Date.parse(v)) ? new Date(v).toISOString() : new Date(0).toISOString());
const isId = (/** @type {any} */ v) => typeof v === 'string' && /^[\w-]{6,64}$/.test(v);

/** @param {any} raw @returns {Parts} without what is no part */
function cleanParts(raw) {
  const fits = (/** @type {any} */ v) => isObject(v) && JSON.stringify(v).length <= LARGEST;
  return { ...(fits(raw?.settings) ? { settings: raw.settings } : {}), ...(fits(raw?.view) ? { view: raw.view } : {}) };
}

/** Whether a JSON file holds presets, and not the settings of a picture. @param {any} raw */
const isPresets = (raw) => isObject(raw) && Array.isArray(raw.presets) && !raw.app;

/** @returns {Presets} */
const none = () => ({ format: FORMAT, defaults: [], presets: [] });

/** Presets from the storage or a file; what is damaged is left out. @param {any} raw @returns {Presets} rejects a newer format */
function cleanPresets(raw) {
  if (!isPresets(raw)) return none();
  if (raw.format > FORMAT) throw new Error('it was saved by a newer version of the app');
  const ids = new Set(), known = (/** @type {any} */ e) => isObject(e) && isId(e.id) && APPS.includes(e.app);
  const defaults = (Array.isArray(raw.defaults) ? raw.defaults : []).filter((/** @type {any} */ d) => known(d) && isObject(d.values))
    .map((/** @type {any} */ d) => ({ id: d.id, app: d.app, version: text(d.version, 40), values: cleanParts(d.values) }));
  /** @type {Preset[]} */ const presets = [];
  for (const p of raw.presets) {
    const parts = known(p) ? cleanParts(p) : {}, name = text(p?.name, LONGEST_NAME);
    if (!name || ids.has(p.id) || (!parts.settings && !parts.view)) continue;
    ids.add(p.id);
    const maker = cleanMaker(p.maker);
    presets.push({ id: p.id, app: p.app, name, description: text(p.description, LONGEST_TEXT), created: time(p.created), updated: time(p.updated || p.created), ...(maker ? { maker } : {}),
      ...(defaults.some((/** @type {Defaults} */ d) => d.id === p.defaults && d.app === p.app) ? { defaults: p.defaults } : {}), ...parts });
  }
  return tidy({ format: FORMAT, defaults, presets });
}

// ==========================================================================
// Section: the list — each change gives a new one
// ==========================================================================

/** Without the defaults that no preset needs, and each only once. @param {Presets} data @returns {Presets} */
function tidy(data) {
  const used = new Set(data.presets.map((p) => p.defaults)), seen = new Set();
  return { ...data, defaults: data.defaults.filter((d) => used.has(d.id) && !seen.has(d.id) && seen.add(d.id)) };
}

/** The same text for the same values, whatever the order of their names. @param {any} v @returns {any} */
const ordered = (v) => (Array.isArray(v) ? v.map(ordered) : isObject(v) ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, ordered(v[k])])) : v);
/** @param {any} a @param {any} b */
const equal = (a, b) => same(ordered(a), ordered(b));

/**
 * An entry for the defaults. Its id follows from the values: a build in development may change a default without a new
 * version, and two browsers have the same id for the same defaults.
 * @param {App} app @param {string} version @param {Parts} values @returns {Promise<Defaults>}
 */
async function defaultsEntry(app, version, values) {
  const bytes = new TextEncoder().encode(JSON.stringify([app, ordered(values)]));
  return { id: (await sha256(/** @type {ArrayBuffer} */ (bytes.buffer))).slice(0, 16), app, version, values };
}

/** A name that no other preset of the app has: "Old cards (2)". @param {Preset[]} presets @param {App} app @param {string} name @param {string} [id] of the preset itself */
function freeName(presets, app, name, id) {
  const taken = new Set(presets.filter((p) => p.app === app && p.id !== id).map((p) => p.name.toLowerCase()));
  let free = name;
  for (let n = 2; taken.has(free.toLowerCase()); n++) free = `${name.slice(0, LONGEST_NAME - 6)} (${n})`;
  return free;
}

/** Add a preset, or put it in the place of the one with its id. @param {Presets} data @param {Preset} preset @param {Defaults} [defaults] @returns {Presets} */
function withPreset(data, preset, defaults) {
  const there = data.presets.some((p) => p.id === preset.id);
  return tidy({ ...data, defaults: defaults && !data.defaults.some((d) => d.id === defaults.id) ? [...data.defaults, defaults] : data.defaults,
    presets: there ? data.presets.map((p) => (p.id === preset.id ? preset : p)) : [...data.presets, preset] });
}

/** @param {Presets} data @param {string} id @returns {Presets} */
const withoutPreset = (data, id) => tidy({ ...data, presets: data.presets.filter((p) => p.id !== id) });

/** What a file holds: these presets and the defaults that they need. @param {Presets} data @param {Preset[]} presets @returns {Presets} */
const presetsFile = (data, presets) => tidy({ ...data, presets });

/**
 * The presets of a file on top of those that are here; nothing is replaced. One with the same name or id but another content
 * comes in addition. @param {Presets} data @param {Presets} file from `cleanPresets`
 * @returns {{data: Presets, added: Preset[], known: number}}
 */
function merged(data, file) {
  const content = (/** @type {Preset} */ p) => [p.app, p.description, p.settings || null, p.view || null];
  /** @type {Preset[]} */ const added = [];
  let now = data, known = 0;
  for (const p of file.presets) {
    if (now.presets.some((q) => equal(content(p), content(q)))) { known++; continue; }
    const preset = { ...p, id: now.presets.some((q) => q.id === p.id) ? newId() : p.id, name: freeName(now.presets, p.app, p.name) };
    now = withPreset(now, preset, file.defaults.find((d) => d.id === p.defaults));
    added.push(preset);
  }
  return { data: now, added, known };
}

/** Only a random name; `crypto.randomUUID` is missing without https. */
const newId = () => [...crypto.getRandomValues(new Uint8Array(12))].map((b) => b.toString(16).padStart(2, '0')).join('');

// ==========================================================================
// Section: values — what a preset changes, and applying only that
// ==========================================================================

/** What of a setting is compared. @param {Field} f @param {Values} all */
const valueOf = (f, all) => (f.value ? f.value(all) : all[f.name] ?? null);

/** The fields that differ. @param {Field[]} fields @param {Values} a @param {Values} b */
const changedFields = (fields, a, b) => fields.filter((f) => !equal(valueOf(f, a), valueOf(f, b)));

/**
 * Only the changed values of a preset over others. A setting that means something only together with others brings them along:
 * 0.25 without its unit could be mm instead of inches.
 * @param {Values} now @param {Values} preset @param {string[]} names of what is changed @param {string[][]} [together] names that belong together @returns {Values}
 */
function layered(now, preset, names, together = []) {
  const all = new Set(names);
  for (const group of together) if (group.some((n) => all.has(n))) group.forEach((n) => all.add(n));
  const out = { ...now };
  for (const n of all) if (preset[n] === undefined) delete out[n]; else out[n] = preset[n];
  return out;
}

// ==========================================================================
// Section: store — localStorage, shared with the other tabs
// ==========================================================================

/**
 * @param {() => void} [onChange] another tab changed the list
 * @param {Pick<Storage, 'getItem' | 'setItem'>} [storage] of the tests
 */
function createPresetStore(onChange = () => {}, storage) {
  const place = () => storage || localStorage;
  if (!storage) addEventListener('storage', (e) => { if (e.key === KEY || e.key === null) onChange(); });
  return {
    /** Read each time, so that nothing of another tab is overwritten. @returns {Presets} */
    get data() { try { return cleanPresets(JSON.parse(place().getItem(KEY) || 'null')); } catch { return none(); } },
    /** Throws if the browser cannot keep it. @param {Presets} data */
    set(data) {
      try {
        // A list of a newer version that this one cannot read is not written over.
        if (JSON.parse(place().getItem(KEY) || 'null')?.format > FORMAT) throw new Error('the presets here are from a newer version of the app; reload the page');
        place().setItem(KEY, JSON.stringify(data));
      } catch (err) {
        throw err instanceof DOMException ? new Error('this browser has no room for it, or allows no storage') : err;
      }
    },
  };
}

export { changedFields, cleanPresets, createPresetStore, defaultsEntry, freeName, isPresets, layered, LONGEST_NAME, merged, newId, none, presetsFile, withoutPreset, withPreset };
