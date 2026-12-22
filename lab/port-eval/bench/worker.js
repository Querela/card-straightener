// Plan 13 browser bench worker: a module worker for Pyodide (it refuses classic workers), a classic
// worker for opencv.js (a UMD script for importScripts). Detectors load by dynamic import().
let det = null;
self.onmessage = async ({ data: msg }) => {
  try {
    if (msg.type === 'init') {
      const t = performance.now();
      if (msg.variant === 'pyodide') {
        const dir = `/dist/port-eval/${msg.build || 'pyodide'}/`; // build: e.g. pyodide-cv51 (phase 5b)
        const { createDetector } = await import(`${dir}detector.mjs`);
        det = await createDetector({ baseURL: new URL(dir, self.location.href) });
      } else {
        const cvURL = `/dist/port-eval/${msg.build || 'opencvjs-simd'}/bin/opencv.js`;
        const { createDetector } = await import('/lab/port-eval/opencvjs/src/detector.mjs');
        det = await createDetector({ cvURL: new URL(cvURL, self.location.href) });
      }
      self.postMessage({ type: 'ready', init_s: (performance.now() - t) / 1000, init: det.init });
    } else if (msg.type === 'detect') {
      const t = performance.now();
      const out = await det.detect(msg.image, { stage: msg.stage, name: msg.name });
      self.postMessage({ type: 'result', wall_s: (performance.now() - t) / 1000, out });
    }
  } catch (e) {
    self.postMessage({ type: 'error', error: String(e && e.stack || e) });
  }
};
