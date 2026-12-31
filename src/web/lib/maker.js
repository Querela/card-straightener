// @ts-check
/* What made a picture: the version of the app, the number of its output, and the models that were used (plan 39). It is saved
 * with settings and results, so that one can tell whether the same settings would give the same picture today. No DOM.
 */

/**
 * version, commit: of the app, for reading; output: see `OUTPUT`; where: 'browser' or 'backend'; models: that were used, by
 * name with the start of their SHA-256, only for line art
 * @typedef {{version?: string, commit?: string, output?: number, where?: string, models?: Record<string, string>}} Maker
 */

/**
 * A number for what an app draws. Raise it by one only if the same settings and points give another picture than before, not
 * for every version. tests/web/maker.test.js and tests/python/test_lineart.py compare reference pictures and say when.
 * Card info has none: it cuts out the box that is saved.
 */
const OUTPUT = Object.freeze(/** @type {Record<string, number>} */ ({ picker: 1, bleed: 1, lineart: 1 }));

const NAMES = /** @type {Record<string, string>} */ ({ picker: 'the corner picker', bleed: 'print bleed', lineart: 'line art' });
/** What the models of line art do, as the page names them; a Python test compares the keys. */
const MODEL_NAMES = /** @type {Record<string, string>} */ ({
  edges: 'edges', drawing: 'the drawn style', ocr: 'printed text', subject: 'the subject', figure: 'drawn figures', click: 'clicked objects', upscale: 'enlarging', depth: 'near and far',
});

/** @type {{version?: string | null, commit?: string | null}} */ let build = {};
/** Which copy this is, once about.json is loaded. @param {{version?: string | null, commit?: string | null} | null} about */
function setBuild(about) { build = about || {}; }

/** What makes the pictures of an app now. @param {string} app @param {{where?: string, models?: Record<string, string>}} [more] @returns {Maker} */
const maker = (app, more = {}) => ({ ...(build.version ? { version: build.version } : {}), ...(build.commit ? { commit: build.commit.slice(0, 7) } : {}),
  ...(OUTPUT[app] ? { output: OUTPUT[app] } : {}), ...more });

/**
 * The models that a drawing used, for `maker`. The browser has smaller copies of some, so there the hashes are those of its own files.
 * @param {Record<string, {index: number, sha256: string | null}[]>} used of the backend's answer (lineart/pictures.py)
 * @param {{name: string, files: {index?: number, sha256?: string}[]}[]} [own] the models of the browser, if it was drawn there
 * @returns {Record<string, string>} name -> the first 12 digits of the SHA-256 of each file
 */
const usedModels = (used, own) => Object.fromEntries(Object.entries(used || {}).map(([name, files]) => [name, files.map(({ index, sha256 }) => (
  (own ? own.find((m) => m.name === name)?.files.find((f) => f.index === index)?.sha256 : sha256) || 'unknown').slice(0, 12)).join('+')]));

/** From a file: only the fields that are valid. @param {any} raw @returns {Maker | null} */
function cleanMaker(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
  const short = (/** @type {any} */ v) => typeof v === 'string' && v.length <= 60;
  const models = raw.models && typeof raw.models === 'object' ? Object.entries(raw.models).filter(([name, hash]) => name in MODEL_NAMES && short(hash)) : null;
  return { ...(short(raw.version) ? { version: raw.version } : {}), ...(short(raw.commit) ? { commit: raw.commit } : {}), ...(Number.isInteger(raw.output) && raw.output > 0 ? { output: raw.output } : {}),
    ...(['browser', 'backend'].includes(raw.where) ? { where: raw.where } : {}), ...(models ? { models: /** @type {Record<string, string>} */ (Object.fromEntries(models)) } : {}) };
}

/**
 * Why the same settings may give another picture now, as parts of a sentence; empty: they give the same one, or it is not
 * known. Models are compared only if both say which they used. @param {string} app @param {any} then of a file @param {Maker} now
 * @param {boolean} [samePicture] false: another picture, which may need other models, so only another copy of the same model counts @returns {string[]}
 */
function differences(app, then, now, samePicture = true) {
  const was = cleanMaker(then);
  if (!was) return [];
  /** @type {string[]} */ const out = [];
  if (was.output && now.output && was.output < now.output) out.push(`${NAMES[app]} has changed since ${was.version ? `version ${was.version}` : 'then'}`);
  if (was.output && now.output && was.output > now.output) out.push(`it was made by a newer version of ${NAMES[app]}${was.version ? ` (${was.version})` : ''}`);
  if (was.models && now.models) {
    for (const [name, words] of Object.entries(MODEL_NAMES)) {
      const before = was.models[name], here = now.models[name];
      if (!before !== !here && !samePicture) continue;
      if (before && !here) out.push(`the model for ${words} is missing here`);
      else if (!before && here) out.push(`the model for ${words} was not used then`);
      else if (before !== here) out.push(`the model for ${words} is another one`);
    }
  }
  return out;
}

export { cleanMaker, differences, maker, MODEL_NAMES, OUTPUT, setBuild, usedModels };
