// Build of the web apps (plan 16): src/web/ -> dist/web/, deployed to GitHub Pages.
// The source runs unbuilt too (the Python bridge serves src/web/ as ES modules), so the app code uses
// relative imports only: no bare npm imports, no import.meta.env, no CSS imports.
import { defineConfig } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';
import { fileURLToPath } from 'node:url';

const web = (p) => fileURLToPath(new URL(`src/web/${p}`, import.meta.url));
const background = '#16171b'; // --color-bg in style.css

/** The installable app (PWA): manifest, service worker, offline. Only the build gets them: the plugin adds
 * the manifest link and registerSW.js to the built pages, so the unbuilt source (the bridge on
 * 127.0.0.1:8765) never registers a service worker. New versions wait until the user reloads
 * (registerType 'prompt'; lib/update.js offers it). */
const pwa = VitePWA({
  registerType: 'prompt',
  injectRegister: 'script',
  manifest: {
    id: './',
    name: 'Card straightener',
    short_name: 'Card straightener',
    description: 'Straighten photos of trading cards by their corners and edges, and add print bleed to flat card images.',
    start_url: './',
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
      { name: 'Corner picker', url: './', icons: [{ src: 'favicon.svg', sizes: 'any', type: 'image/svg+xml' }] },
      { name: 'Print bleed', url: './bleed.html', icons: [{ src: 'favicon-bleed.svg', sizes: 'any', type: 'image/svg+xml' }] },
    ],
  },
  workbox: {
    // everything the two pages need, precached on install (not the source maps)
    globPatterns: ['**/*.{html,js,css,svg,png,webmanifest}'],
    navigateFallback: null, // two real pages, no single-page routing
    cleanupOutdatedCaches: true,
    // Later, the Pyodide bundle (copied into dist/web/pyodide/ after the build; large, so cached on first use):
    // runtimeCaching: [{ urlPattern: /\/pyodide\//, handler: 'CacheFirst', options: { cacheName: 'pyodide' } }],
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
      input: { picker: web('index.html'), bleed: web('bleed.html') },
      // the code both pages use (lib/, style.css) as one chunk named for what it is. Rolldown keeps its
      // namespace helper (for the window.CS hook's `import * as`) in a tiny rolldown-runtime chunk of its own.
      output: { manualChunks: (id) => (id.includes('/src/web/lib/') || id.endsWith('.css') ? 'shared' : undefined) },
    },
  },
  plugins: [pwa],
  // For the Pyodide detection (later): a module worker, new Worker(new URL('./detect/worker.js', import.meta.url), {type: 'module'}).
  worker: { format: 'es' },
  // npm run dev: the API of a running `card-straightener picker` (default port 8765).
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
});
