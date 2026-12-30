// @ts-check
/* The files for detection in the browser (plan 17), kept in the Cache API: the manifest
 * (offline.json, from scripts/build_offline.py), what is downloaded, downloads with progress and a
 * sha256 check, and removal. Used by the page (status, the download dialog) and by the worker
 * (`fetchFile`: from the cache, else download and keep). The service worker of the installed app
 * serves the same cache to Pyodide's own fetches (vite.config.mjs, runtimeCaching), so everything
 * works offline once downloaded. Nothing is downloaded unless the user asked for it.
 */
import { fileURL } from './engine.js';

/** @typedef {import('./engine.js').OfflineFile} OfflineFile @typedef {import('./engine.js').Manifest} Manifest */
/** @typedef {'complete' | 'partial' | 'missing' | 'outdated'} FileState */

export const CACHE = 'cs-offline';

/** Cache API available (secure contexts: https, localhost). */
const hasCaches = () => typeof caches !== 'undefined';

/** @param {URL} base @returns {Promise<Manifest | null>} the manifest; null when this build has none */
export async function loadManifest(base) {
  const url = new URL('offline.json', base).href;
  try {
    const res = await fetch(url, { cache: 'no-store' });
    if (res.ok) {
      const manifest = await res.clone().json();
      if (hasCaches()) (await caches.open(CACHE)).put(url, res).catch(() => {});
      return manifest;
    }
    if (res.status === 404) return null;
  } catch { /* offline: the copy from the last visit */ }
  if (!hasCaches()) return null;
  const hit = await (await caches.open(CACHE)).match(url);
  return hit ? hit.json() : null;
}

/** @param {Uint8Array} data */
async function sha256(data) {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', /** @type {BufferSource} */ (data)));
  return Array.from(digest, (b) => b.toString(16).padStart(2, '0')).join('');
}

/**
 * A file of the bundle: from the cache, else downloaded (progress in bytes), checked against its
 * sha256 and kept. @param {URL} base @returns {import('./engine.js').FetchFile}
 */
export function cachedFetch(base) {
  return async (f, onBytes) => {
    const url = fileURL(base, f);
    const cache = hasCaches() ? await caches.open(CACHE) : null;
    const hit = cache && (await cache.match(url));
    if (hit) return new Uint8Array(await hit.arrayBuffer());
    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok || !res.body) throw new Error(`${f.path}: HTTP ${res.status}`);
    const parts = [];
    let n = 0;
    const reader = res.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      parts.push(value);
      n += value.length;
      if (onBytes) onBytes(n);
    }
    const data = new Uint8Array(n);
    let at = 0;
    for (const p of parts) { data.set(p, at); at += p.length; }
    if ((await sha256(data)) !== f.sha256) throw new Error(`${f.path}: checksum mismatch (download again)`);
    if (cache) await cache.put(url, new Response(data, { headers: { 'Content-Type': res.headers.get('Content-Type') || 'application/octet-stream' } }));
    return data;
  };
}

/**
 * What is downloaded: the runtime, onnxruntime-web and each model (complete, partial, missing, or
 * outdated: an older version is cached, the new one is not).
 * @param {URL} base @param {Manifest} manifest
 */
export async function status(base, manifest) {
  const keys = hasCaches() ? new Set((await (await caches.open(CACHE)).keys()).map((r) => r.url)) : new Set();
  const bare = new Set([...keys].map((u) => u.split('?')[0]));
  /** @param {OfflineFile[]} files @returns {FileState} */
  const state = (files) => {
    const have = files.filter((f) => keys.has(fileURL(base, f))).length;
    if (have === files.length && files.length) return 'complete';
    if (have > 0) return 'partial';
    return files.some((f) => bare.has(fileURL(base, f).split('?')[0])) ? 'outdated' : 'missing';
  };
  const rt = manifest.runtime;
  return {
    runtime: state([...rt.files, rt.package]),
    ort: manifest.ort ? state(manifest.ort.files) : /** @type {FileState} */ ('missing'),
    /** @type {Record<string, FileState>} */
    models: Object.fromEntries(manifest.models.map((m) => [m.name, state(m.files)])),
  };
}

/** Bytes still to download for these files. @param {URL} base @param {OfflineFile[]} files */
export async function missingBytes(base, files) {
  if (!hasCaches()) return files.reduce((n, f) => n + f.size, 0);
  const cache = await caches.open(CACHE);
  let n = 0;
  for (const f of files) if (!(await cache.match(fileURL(base, f)))) n += f.size;
  return n;
}

/** The models for the card detection or for the line art; some serve both. @param {Manifest | null} manifest @param {'detection' | 'lineart' | 'info'} use */
export const modelsFor = (manifest, use) => (manifest ? manifest.models.filter((m) => !m.uses || m.uses.includes(use)) : []);

/** The files of a model plus onnxruntime-web, which every model needs. @param {Manifest} manifest @param {string} name */
export function modelFiles(manifest, name) {
  const m = manifest.models.find((x) => x.name === name);
  return [...(m ? m.files : []), ...(manifest.ort ? manifest.ort.files : [])];
}

/**
 * Download files that are not cached yet (a retry continues where an interrupted one stopped).
 * @param {URL} base @param {OfflineFile[]} files @param {(loaded: number, total: number) => void} [onProgress]
 */
export async function download(base, files, onProgress) {
  const get = cachedFetch(base);
  const cache = hasCaches() ? await caches.open(CACHE) : null;
  const todo = [];
  for (const f of files) if (!cache || !(await cache.match(fileURL(base, f)))) todo.push(f);
  const total = todo.reduce((n, f) => n + f.size, 0);
  let done = 0;
  for (const f of todo) {
    await get(f, (n) => { if (onProgress) onProgress(done + n, total); });
    done += f.size;
  }
  if (onProgress) onProgress(total, total);
  persist();
}

/** Remove a model's files; onnxruntime-web goes with the last model. @param {URL} base @param {Manifest} manifest @param {string} name */
export async function removeModel(base, manifest, name) {
  if (!hasCaches()) return;
  const cache = await caches.open(CACHE);
  const m = manifest.models.find((x) => x.name === name);
  const paths = new Set((m ? m.files : []).map((f) => f.path));
  for (const req of await cache.keys()) {
    const path = new URL(req.url).pathname;
    if ([...paths].some((p) => path.endsWith(`/${p}`))) await cache.delete(req);
  }
  const st = await status(base, manifest);
  if (manifest.ort && Object.values(st.models).every((s) => s === 'missing')) {
    for (const f of manifest.ort.files) await cache.delete(fileURL(base, f));
  }
}

/** Delete cached files of older builds that this manifest no longer names (runtime and ort; old model
 * versions stay until the user downloads the new one or removes the model). @param {URL} base @param {Manifest} manifest */
export async function cleanup(base, manifest) {
  if (!hasCaches()) return;
  const cache = await caches.open(CACHE);
  const current = new Set([...manifest.runtime.files, manifest.runtime.package, ...(manifest.ort ? manifest.ort.files : [])]
    .map((f) => fileURL(base, f)));
  const root = new URL('./', base).pathname;
  for (const req of await cache.keys()) {
    const path = new URL(req.url).pathname;
    if (!path.startsWith(root)) continue;
    const rel = path.slice(root.length);
    if (/^(pyodide|ort)\//.test(rel) && !current.has(req.url)) await cache.delete(req);
  }
}

/** Ask the browser not to evict the downloads under storage pressure (it may say no). */
function persist() {
  if (typeof navigator !== 'undefined' && navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
}

/** @param {number} bytes */
export const megabytes = (bytes) => `${(bytes / 1e6).toFixed(bytes < 1e7 ? 1 : 0)} MB`;
