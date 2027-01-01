// One model with one backend, in a worker of its own, so that nothing is left from the model before. WebAssembly runs as
// in the apps: the plain build, one thread. WebGPU needs another build of onnxruntime-web.
const ENOUGH_MS = 20_000; // the slow models on WebAssembly: fewer runs, but at least one

self.onmessage = async ({ data: { backend, file, input, dims, runs } }) => {
  try {
    const gpu = backend === 'webgpu';
    const ort = await import(gpu ? './ort/ort.webgpu.min.mjs' : './ort/ort.wasm.min.mjs');
    ort.env.wasm.numThreads = 1;
    ort.env.wasm.wasmPaths = new URL('./ort/', self.location.href).href;
    const get = async (/** @type {string} */ url) => {
      const res = await fetch(url);
      if (!res.ok) throw new Error(`${url}: ${res.status}`);
      return res.arrayBuffer();
    };
    const [model, raw] = await Promise.all([get(`./models/${file}`), get(`./inputs/${input}`)]);

    let t = performance.now();
    const took = () => { const now = performance.now(), ms = now - t; t = now; return ms; };
    const session = await ort.InferenceSession.create(new Uint8Array(model), {
      executionProviders: [backend], logSeverityLevel: 3, enableCpuMemArena: false, enableMemPattern: false });
    const load = took();

    // the output is read back each time, as the pipeline needs it on the CPU
    const run = async () => {
      const out = await session.run({ [session.inputNames[0]]: new ort.Tensor('float32', new Float32Array(raw), dims) });
      const first = out[session.outputNames[0]];
      return { data: await first.getData(), dims: first.dims };
    };
    took();
    let out = await run();
    const first = took();
    const later = [];
    for (let spent = 0; later.length < runs && (!later.length || spent < ENOUGH_MS);) {
      out = await run();
      later.push(took());
      spent += /** @type {number} */ (later.at(-1));
    }
    later.sort((a, b) => a - b);
    self.postMessage({ load, first, later: later[later.length >> 1], runs: later.length, out: Float32Array.from(out.data), outDims: [...out.dims] });
  } catch (e) {
    self.postMessage({ error: String(/** @type {any} */ (e)?.message || e).slice(0, 300) });
  }
};
