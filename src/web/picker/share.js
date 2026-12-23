// Images shared to the installed app (docs/plans/19-share-target.md): public/share-target-sw.js stores
// them in a cache and redirects here with ?share-target; this module takes them out and opens the first.

const CACHE = 'cs-share-target'; // also in public/share-target-sw.js
const PARAM = 'share-target';

/** The shared files in the order they were shared, removed from the inbox (a reload opens nothing).
 * @param {CacheStorage | undefined} [cachesApi]
 * @returns {Promise<File[]>} */
export async function takeSharedFiles(cachesApi = globalThis.caches) {
  if (!cachesApi) return [];
  const cache = await cachesApi.open(CACHE);
  const index = (/** @type {Request} */ r) => Number(/\/(\d+)$/.exec(new URL(r.url).pathname)?.[1] ?? Infinity);
  const keys = [...(await cache.keys())].sort((a, b) => index(a) - index(b));
  /** @type {File[]} */
  const files = [];
  for (const key of keys) {
    const res = await cache.match(key);
    await cache.delete(key);
    if (!res) continue;
    const name = decodeURIComponent(res.headers.get('x-file-name') || '') || 'shared image';
    const type = res.headers.get('content-type') || '';
    files.push(new File([await res.blob()], name, { type: type === 'application/octet-stream' ? '' : type }));
  }
  return files;
}

/** At start-up: when the page was opened by the share target, clean the URL, take the shared files and
 * open the first image. Returns what it did (for the tests).
 * @param {{
 *   location?: Location, history?: History, cachesApi?: CacheStorage,
 *   openFile: (f: File) => Promise<void> | void,
 *   isImageFile: (f: File) => boolean,
 *   toast: (message: string, kind?: 'error' | 'info' | 'ok', ms?: number) => void,
 * }} deps
 * @returns {Promise<'none' | 'error' | 'empty' | 'no-image' | 'opened'>} */
export async function openShared({ location = globalThis.location, history = globalThis.history, cachesApi, openFile, isImageFile, toast }) {
  const params = new URLSearchParams(location.search);
  if (!params.has(PARAM)) return 'none';
  const failed = params.get(PARAM) === 'error';
  params.delete(PARAM);
  const rest = params.toString();
  history.replaceState(null, '', location.pathname + (rest ? `?${rest}` : '') + location.hash);
  if (failed) {
    toast('The shared picture could not be received.', 'error', 6000);
    return 'error';
  }
  /** @type {File[]} */
  let files;
  try {
    files = await takeSharedFiles(cachesApi);
  } catch {
    toast('The shared picture could not be received.', 'error', 6000);
    return 'error';
  }
  if (!files.length) return 'empty'; // the address opened again: nothing waiting
  const images = files.filter(isImageFile);
  if (!images.length) {
    toast(`Nothing to open: the share had no picture (${files[0].name}).`, 'error', 6000);
    return 'no-image';
  }
  if (images.length > 1) toast(`${images.length} pictures were shared; opened the first (${images[0].name}).`, 'info', 6000);
  await openFile(images[0]);
  return 'opened';
}
