// @ts-check
/* Files that come from outside (docs/plans/19-share-target.md, 37-library.md): what kind they are, and the inbox of the
 * share target. public/share-target-sw.js puts shared files into a cache and opens the library with ?share-target, which
 * asks where they belong; the app that is chosen there takes them out.
 */

const CACHE = 'cs-share-target'; // also in public/share-target-sw.js
const PARAM = 'share-target';

/** By type or name, as the share sheet may give neither the right type nor any. @param {File} f */
const isImageFile = (f) => f.type.startsWith('image/') || /\.(avif|webp|jpe?g|png|gif|bmp)$/i.test(f.name);
/** @param {File} f */
const isJSONFile = (f) => !isImageFile(f) && (/json/.test(f.type) || /\.(json|jsonl|ndjson)$/i.test(f.name));

/** @param {File} f */
const isZipFile = (f) => /\bzip\b|x-zip/.test(f.type) || /\.zip$/i.test(f.name);

/** Whether the share target opened this page. @param {{search: string}} [location] @returns {'files' | 'error' | null} */
function sharedHere(location = globalThis.location) {
  const value = new URLSearchParams(location.search).get(PARAM);
  return value === null ? null : value === 'error' ? 'error' : 'files';
}

/** Take the share out of the address, so that a reload does not ask or open again. @param {Location} [location] @param {History} [history] */
function forgetShare(location = globalThis.location, history = globalThis.history) {
  const params = new URLSearchParams(location.search);
  params.delete(PARAM);
  history.replaceState(null, '', location.pathname + (params.size ? `?${params}` : '') + location.hash);
}

/**
 * The shared files, in the order they were shared.
 * @param {{take?: boolean, cachesApi?: CacheStorage}} [opts] take: they are removed from the inbox
 * @returns {Promise<File[]>}
 */
async function sharedFiles({ take = false, cachesApi = globalThis.caches } = {}) {
  if (!cachesApi) return []; // not a secure context
  const cache = await cachesApi.open(CACHE);
  const index = (/** @type {Request} */ r) => Number(/\/(\d+)$/.exec(new URL(r.url).pathname)?.[1] ?? Infinity);
  const keys = [...(await cache.keys())].sort((a, b) => index(a) - index(b));
  /** @type {File[]} */
  const files = [];
  for (const key of keys) {
    const res = await cache.match(key);
    if (take) await cache.delete(key);
    if (!res) continue;
    const name = decodeURIComponent(res.headers.get('x-file-name') || '') || 'shared image';
    const type = res.headers.get('content-type') || '';
    files.push(new File([await res.blob()], name, { type: type === 'application/octet-stream' ? '' : type }));
  }
  return files;
}

export { forgetShare, isImageFile, isJSONFile, isZipFile, sharedFiles, sharedHere };
