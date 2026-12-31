// @ts-check
/* How the optional models are set up in this browser, for the backup of the library (plan 50): which are downloaded, which
 * version of them, and in which app they are switched on. Not the models themselves. Loading a backup does not use it yet
 * (docs/plans/todo.md). It asks for the manifest, but starts no worker.
 */
import { loadManifest, modelsFor, status } from './offline.js';

/** Where the apps keep which models are switched off, and what the models are for. @type {[string, 'detection' | 'lineart' | 'info', string][]} */
const APPS = [['picker', 'detection', 'cs.detect'], ['lineart', 'lineart', 'cs.lineart.engine'], ['info', 'info', 'cs.info.models']];

/** @typedef {{format: number, version?: string, saved: string, downloaded?: Record<string, {state: import('./offline.js').FileState, sha256: string[]}>, enabled: Record<string, Record<string, boolean>>}} ModelsSetup */

/**
 * @param {import('./engine.js').Manifest | null} manifest null: this copy has no models for the browser
 * @param {Record<string, import('./offline.js').FileState>} states of its models @param {Record<string, Record<string, boolean>>} use what each app keeps; false: switched off
 * @param {{version?: string | null, now?: Date}} [about] @returns {ModelsSetup}
 */
function describeModels(manifest, states, use, { version, now = new Date() } = {}) {
  const flags = (/** @type {any} */ v) => Object.entries(v && typeof v === 'object' ? v : {}).filter(([, on]) => typeof on === 'boolean');
  return {
    format: 1, ...(version ? { version } : {}), saved: now.toISOString(),
    ...(manifest ? { downloaded: Object.fromEntries(manifest.models.map((m) => [m.name, { state: states[m.name] || 'missing', sha256: m.files.map((f) => f.sha256) }])) } : {}),
    enabled: Object.fromEntries(APPS.map(([app, what]) => [app, { ...Object.fromEntries(modelsFor(manifest, what).map((m) => [m.name, true])), ...Object.fromEntries(flags(use[app])) }])),
  };
}

/** @param {string | null | undefined} version of the app @returns {Promise<ModelsSetup | null>} null: nothing is known about any model */
async function modelsSetup(version) {
  /** @type {Record<string, any>} */ const use = {};
  for (const [app, , key] of APPS) {
    try {
      const kept = JSON.parse(localStorage.getItem(key) || '{}');
      use[app] = app === 'info' ? kept : kept?.use; // card info has a key of its own for them
    } catch { /* all are used */ }
  }
  const base = new URL('./', document.baseURI), manifest = await loadManifest(base).catch(() => null);
  const setup = describeModels(manifest, manifest ? (await status(base, manifest)).models : {}, use, { version });
  return manifest || Object.values(setup.enabled).some((e) => Object.keys(e).length) ? setup : null;
}

export { describeModels, modelsSetup };
