// App icons for the PWA manifest (plan 16), made from the picker's favicon: npm run icons.
// Writes pwa-64x64.png, pwa-192x192.png, pwa-512x512.png, maskable-icon-512x512.png and
// apple-touch-icon-180x180.png next to it in src/web/public/; the PNGs are committed.
import { defineConfig } from '@vite-pwa/assets-generator/config';

const background = '#16171b'; // --color-bg in style.css, also the manifest's background_color

export default defineConfig({
  headLinkOptions: { preset: '2023' },
  preset: {
    transparent: { sizes: [64, 192, 512], favicons: [], padding: 0 }, // the SVG has its own rounded background
    maskable: { sizes: [512], resizeOptions: { background } },
    apple: { sizes: [180], resizeOptions: { background } },
  },
  images: ['src/web/public/favicon.svg'],
});
