// Plan 13: build the JS slice as a library, ESM (for other projects) and IIFE (a classic <script>
// the current picker could load as `CardDetect`). opencv.js stays a separate file (loaded at runtime).
import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';

export default defineConfig({
  build: {
    outDir: fileURLToPath(new URL('../../../dist/port-eval/lib', import.meta.url)),
    emptyOutDir: true,
    sourcemap: true,
    lib: {
      entry: fileURLToPath(new URL('src/index.mjs', import.meta.url)),
      name: 'CardDetect',
      formats: ['es', 'iife'],
      fileName: (format) => `card-detect.${format === 'es' ? 'mjs' : 'iife.js'}`,
    },
    rollupOptions: { external: [/^node:/] },
  },
});
