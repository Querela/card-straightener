// Time and memory of one model in onnxruntime-web as the page runs it: WebAssembly, one thread (static hosting has no
// cross-origin isolation). One model per process:
//   node lab/lineart-eval/web-timing.mjs <file in .models/> <dims, e.g. 1,3,1024,728>
import { readFileSync } from 'node:fs';
import * as ort from 'onnxruntime-web/wasm';

const [file, dimsText] = process.argv.slice(2);
const dims = dimsText.split(',').map(Number);
ort.env.wasm.numThreads = 1;
const t0 = performance.now();
const s = await ort.InferenceSession.create(readFileSync(`.models/${file}`), { executionProviders: ['wasm'], logSeverityLevel: 3, enableCpuMemArena: false, enableMemPattern: false });
const t1 = performance.now();
const x = Float32Array.from({ length: dims.reduce((a, b) => a * b, 1) }, (_, i) => ((i * 7919) % 256) / 255);
await s.run({ [s.inputNames[0]]: new ort.Tensor('float32', x, dims) });
console.log(`${file} ${dimsText}: start ${((t1 - t0) / 1000).toFixed(1)} s, run ${((performance.now() - t1) / 1000).toFixed(1)} s, peak ${(process.resourceUsage().maxRSS / 1e6).toFixed(1)} GB`);
