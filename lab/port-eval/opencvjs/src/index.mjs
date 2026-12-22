// Plan 13: the JS detection slice as a library entry (ESM and IIFE via Vite, see vite.config.mjs).
export { createDetector, toWorkBGR } from './detector.mjs';
export { loadOpenCV } from './cv.mjs';
export { computeSignals } from './signals.mjs';
export { generateCandidates, scoreQuad } from './candidates.mjs';
export { setBgProbKernel, bgProbPixels } from './signals.mjs';
export { loadBgProbWasm } from './bgprob-wasm.mjs';
