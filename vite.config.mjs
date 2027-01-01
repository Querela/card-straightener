// Build of the web apps (plan 16): src/web/ -> dist/web/, deployed to GitHub Pages.
// The source runs unbuilt too (the Python bridge serves src/web/ as ES modules), so the app code uses
// relative imports only: no bare npm imports, no import.meta.env, no CSS imports.
import { defineConfig } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';
import { fileURLToPath } from 'node:url';
import { cpSync, existsSync, readFileSync, statSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { extname, join, normalize } from 'node:path';

const web = (p) => fileURLToPath(new URL(`src/web/${p}`, import.meta.url));
const offlineDir = fileURLToPath(new URL('dist/offline', import.meta.url));
const OFFLINE = /^\/(offline\.json|pyodide\/|ort\/|models\/)/;
const TYPES = { '.json': 'application/json', '.mjs': 'text/javascript', '.js': 'text/javascript', '.wasm': 'application/wasm', '.zip': 'application/zip' };

/** Detection in the browser (plan 17): the bundle of scripts/build_offline.py (dist/offline/, large and
 * generated, so not in public/) is served by `npm run dev` and copied into the build. Without it the
 * pages simply offer no detection in the browser. */
const offlineBundle = {
  name: 'card-straightener-offline-bundle',
  configureServer(server) {
    server.middlewares.use((req, res, next) => {
      const path = (req.url || '').split('?')[0];
      if (!OFFLINE.test(path)) return next();
      const file = normalize(join(offlineDir, decodeURIComponent(path)));
      if (!file.startsWith(offlineDir) || !existsSync(file) || !statSync(file).isFile()) { res.statusCode = 404; res.end('not in the browser bundle'); return; }
      res.setHeader('Content-Type', TYPES[extname(file)] || 'application/octet-stream');
      res.end(readFileSync(file));
    });
  },
  closeBundle() {
    if (existsSync(offlineDir)) cpSync(offlineDir, fileURLToPath(new URL('dist/web', import.meta.url)), { recursive: true });
    else this.warn('dist/offline/ is missing (uv run scripts/build_offline.py): the build has no detection in the browser');
  },
};
/** The `[section]` of a TOML file as text (enough for pyproject.toml's plain string keys). @param {string} toml @param {string} name */
const tomlSection = (toml, name) => {
  const at = toml.indexOf(`\n[${name}]\n`);
  if (at < 0) return '';
  const rest = toml.slice(at + name.length + 4);
  const end = rest.search(/^\[/m);
  return end < 0 ? rest : rest.slice(0, end);
};
/** @param {string} section @param {string} key */
const tomlString = (section, key) => (section.match(new RegExp(`^${key}\\s*=\\s*"([^"]*)"`, 'm')) || [])[1] || null;

/** Version, commit, repository and public address of this build (plan 17), for the status bar, the About dialog and the QR code.
 * The repository is `[project.urls] Repository` of pyproject.toml; CS_REPOSITORY_URL overrides it (empty: no
 * GitHub link). The public address is `Homepage` there, overridden by CS_PUBLIC_URL (plan 38). The commit is GITHUB_SHA in GitHub Actions, else the checkout's HEAD. */
function aboutInfo() {
  const toml = '\n' + readFileSync(fileURLToPath(new URL('pyproject.toml', import.meta.url)), 'utf8');
  const urls = tomlSection(toml, 'project.urls');
  const url = (/** @type {string} */ key, /** @type {string | undefined} */ env) => (env !== undefined ? env || null : tomlString(urls, key));
  let commit = process.env.GITHUB_SHA || null;
  if (!commit) {
    try { commit = execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim(); } catch { commit = null; }
  }
  return {
    version: tomlString(tomlSection(toml, 'project'), 'version'),
    commit,
    date: new Date().toISOString(),
    repository: url('Repository', process.env.CS_REPOSITORY_URL),
    homepage: url('Homepage', process.env.CS_PUBLIC_URL),
  };
}

/** about.json: written into the build, served by `npm run dev` (the bridge serves its own, live). */
const about = {
  name: 'card-straightener-about',
  configureServer(server) {
    server.middlewares.use((req, res, next) => {
      if ((req.url || '').split('?')[0] !== '/about.json') return next();
      res.setHeader('Content-Type', 'application/json');
      res.end(JSON.stringify(aboutInfo()));
    });
  },
  generateBundle() {
    this.emitFile({ type: 'asset', fileName: 'about.json', source: JSON.stringify(aboutInfo(), null, 2) + '\n' });
  },
};

/** palettes.json: the pens for colour by numbers that the project ships, in the form of the backend's /api/palettes.
 * By name, so a palette that somebody only has locally in data/pens/ never gets into a build. */
const PALETTES = ['ohuhu-kahuku-120'];
const palettesInfo = () => JSON.stringify({
  palettes: PALETTES.map((id) => ({ id, ...JSON.parse(readFileSync(fileURLToPath(new URL(`data/pens/${id}.json`, import.meta.url)), 'utf8')) })), errors: [],
});
const palettes = {
  name: 'card-straightener-palettes',
  generateBundle() { this.emitFile({ type: 'asset', fileName: 'palettes.json', source: palettesInfo() }); },
};

/** The example app of the component gallery is a page in a folder that has the paths of a page in src/web/, with a `<base>`.
 * Vite ignores that tag: it looks for the files beside the page and writes their addresses from there. So the paths lead out
 * of the folder while it reads the page, and start at the base again in the result. */
const EXAMPLE = 'gallery/layout.html';
/** @param {'pre' | 'post'} order @param {(html: string) => string} change */
const examplePaths = (order, change) => ({
  name: `card-straightener-example-${order}`,
  apply: 'build',
  transformIndexHtml: { order, handler: (html, ctx) => (ctx.path.endsWith(EXAMPLE) ? change(html) : html) },
});
const example = [
  examplePaths('pre', (html) => html.replace(/ (href|src)="((?:ui|gallery)\/|favicon)/g, ' $1="../$2')),
  examplePaths('post', (html) => html.replace(/ (href|src)="\.\.\/(?=[\w.])/g, ' $1="./')),
];

const background = '#16171b'; // --color-bg in ui/base.css

/** The installable app (PWA): manifest, service worker, offline. Only the build gets them: the plugin adds
 * the manifest link and registerSW.js to the built pages, so the unbuilt source (the bridge on
 * 127.0.0.1:8765) never registers a service worker. New versions wait until the user reloads
 * (registerType 'prompt'; lib/update.js offers it). */
const pwa = VitePWA({
  registerType: 'prompt',
  injectRegister: 'script',
  manifest: {
    id: './',
    name: 'Card Straightener',
    short_name: 'Card Straightener',
    description: 'Straighten photos of trading cards by their corners and edges, add print bleed to flat card images, turn them into line art to colour in, see what a card shows, and keep everything in a library.',
    start_url: './', // the home screen
    scope: './',
    display: 'standalone',
    background_color: background,
    theme_color: background,
    icons: [
      { src: 'pwa-64x64.png', sizes: '64x64', type: 'image/png' },
      { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
      { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
      { src: 'maskable-icon-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
    shortcuts: [
      { name: 'Corner picker', url: './picker.html', icons: [{ src: 'favicon.svg', sizes: 'any', type: 'image/svg+xml' }] },
      { name: 'Print bleed', url: './bleed.html', icons: [{ src: 'favicon-bleed.svg', sizes: 'any', type: 'image/svg+xml' }] },
      { name: 'Line art', url: './lineart.html', icons: [{ src: 'favicon-lineart.svg', sizes: 'any', type: 'image/svg+xml' }] },
      { name: 'Card info', url: './info.html', icons: [{ src: 'favicon-info.svg', sizes: 'any', type: 'image/svg+xml' }] },
      { name: 'Library', url: './library.html', icons: [{ src: 'favicon-library.svg', sizes: 'any', type: 'image/svg+xml' }] },
    ],
    // The Android share sheet (installed app): shared pictures, and JSON that the apps saved, are received by
    // public/share-target-sw.js; the library asks for the app (docs/plans/37-library.md). No */*: the app would be offered for every file.
    share_target: {
      action: './share-target',
      method: 'POST',
      enctype: 'multipart/form-data',
      params: { files: [{ name: 'image', accept: ['image/*'] }, { name: 'json', accept: ['application/json', '.json', '.jsonl'] }] },
    },
  },
  workbox: {
    // everything the pages need, precached on install (not the source maps, not the browser detection)
    globPatterns: ['**/*.{html,js,css,svg,png,webmanifest,json,txt}'], // json, txt: about, offline.json, palettes.json, third-party list, license texts
    globIgnores: ['pyodide/**', 'ort/**', 'models/**', 'components.html', 'gallery/**', 'assets/{components,layout}-*'], // the gallery is for developers, online only
    navigateFallback: null, // real pages, no single-page routing
    cleanupOutdatedCaches: true,
    // The share target's POST handler, before Workbox's routes. With its hash in the address: otherwise a phone could
    // get the new sw.js with an old copy of it, and later install the same release once more.
    importScripts: [`share-target-sw.js?v=${createHash('sha256').update(readFileSync(web('public/share-target-sw.js'))).digest('hex').slice(0, 12)}`],
    // the share target redirects to ./library.html?share-target: served from the precache too (offline), as the pictures of the library, picker.html?item=…; utm_, fbclid: Workbox's default
    ignoreURLParametersMatching: [/^utm_/, /^fbclid$/, /^share-target$/, /^item$/],
    // The detection in the browser (Pyodide, onnxruntime-web, models; tens of MB): downloaded only when the
    // user agrees, into this cache by detect/offline.js, which also removes old versions. The rule serves
    // the modules the worker imports from there (pyodide.mjs, the onnxruntime-web glue), so the detection
    // works offline; the engine answers Pyodide's own fetches itself.
    runtimeCaching: [{ urlPattern: /\/(pyodide|ort|models)\//, handler: 'CacheFirst', options: { cacheName: 'cs-offline' } }],
  },
});

export default defineConfig({
  root: web(''),
  base: './', // relative URLs: Pages serves the site under /<repo>/
  publicDir: web('public'), // favicons, app icons: copied to the root of the build
  build: {
    outDir: fileURLToPath(new URL('dist/web', import.meta.url)),
    emptyOutDir: true,
    sourcemap: true,
    modulePreload: { polyfill: false }, // every current browser has modulepreload
    rollupOptions: {
      input: { index: web('index.html'), picker: web('picker.html'), bleed: web('bleed.html'), lineart: web('lineart.html'), info: web('info.html'), library: web('library.html'),
        components: web('components.html'), layout: web(EXAMPLE) }, // the component gallery, linked from no app
      // the code that the pages share (lib/, ui/ with its styles) as one chunk named for what it is. Rolldown keeps its
      // namespace helper (for the window.CS hook's `import * as`) in a tiny rolldown-runtime chunk of its own.
      output: { manualChunks: (id) => (/\/src\/web\/(lib|ui)\//.test(id) ? 'shared' : undefined) },
    },
  },
  plugins: [about, palettes, offlineBundle, ...example, pwa],
  // the detection worker: new Worker(new URL('./worker.js', import.meta.url), {type: 'module'}) in detect/client.js
  worker: { format: 'es' },
  // npm run dev: the API of a running `card-straightener webapp` (default port 8765).
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
});
