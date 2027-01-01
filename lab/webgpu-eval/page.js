// The page of the WebGPU trial: runs the models one after the other (worker.js) and shows times and differences.
// ?only=teed,u2netp runs a part of them; the names are parts of the file names. ?runs=1 for a quick check (default 5).
const $ = (/** @type {string} */ id) => /** @type {HTMLElement} */ (document.getElementById(id));
const seconds = (/** @type {number} */ ms) => ms < 100 ? `${ms.toFixed(0)} ms` : `${(ms / 1000).toFixed(2)} s`;
const query = new URLSearchParams(location.search);
const notes = [navigator.userAgent];
/** @type {string[][]} */
const table = [];

/** @param {string} backend @param {any} model @returns {Promise<any>} */
function measure(backend, model) {
  return new Promise((resolve) => {
    const worker = new Worker('./worker.js', { type: 'module' });
    const done = (/** @type {any} */ r) => { worker.terminate(); resolve(r); };
    worker.onmessage = (e) => done(e.data);
    worker.onerror = (e) => done({ error: e.message || 'the worker failed' });
    worker.postMessage({ backend, runs: Number(query.get('runs')) || 5, ...model });
  });
}

/** Largest and mean difference, relative to the range of the CPU's output. @param {Float32Array} a @param {Float32Array} b */
function difference(a, b) {
  let lo = Infinity, hi = -Infinity, most = 0, sum = 0;
  for (let i = 0; i < a.length; i++) {
    lo = Math.min(lo, a[i]); hi = Math.max(hi, a[i]);
    const d = Math.abs(a[i] - b[i]);
    if (!(d <= most)) most = d; // also NaN
    sum += d;
  }
  const range = hi - lo || 1;
  return `${(100 * most / range).toFixed(2)} % / ${(100 * sum / a.length / range).toFixed(3)} %`;
}

/** The output (1, channels, h, w), 0..1, as a picture. @param {string} title @param {any} r */
function picture(title, r) {
  const [, channels, h, w] = r.outDims;
  const canvas = Object.assign(document.createElement('canvas'), { width: w, height: h, title });
  const img = new ImageData(w, h);
  for (let i = 0; i < w * h; i++) {
    for (let c = 0; c < 3; c++) img.data[4 * i + c] = 255 * r.out[(channels === 3 ? c : 0) * w * h + i];
    img.data[4 * i + 3] = 255;
  }
  canvas.getContext('2d')?.putImageData(img, 0, 0);
  return canvas;
}

/** @param {string[]} cells @param {boolean} [failed] */
function addRow(cells, failed = false) {
  table.push(cells);
  const tr = document.createElement('tr');
  cells.forEach((text, i) => {
    const td = Object.assign(document.createElement('td'), { textContent: text });
    if (failed && i === cells.length - 1) { td.className = 'error'; td.colSpan = 7 - i; }
    tr.append(td);
  });
  $('rows').append(tr);
}

/** After a crash of the GPU the browser may give out none until it is started again. That is no result of the next model. */
async function gpuLeft() {
  const g = /** @type {any} */ (navigator).gpu;
  return !!(g && await g.requestAdapter().catch(() => null));
}

async function start() {
  /** @type {HTMLButtonElement} */ ($('start')).disabled = true;
  const only = query.get('only')?.split(',');
  const models = (await (await fetch('./inputs/inputs.json')).json()).filter((/** @type {any} */ m) => !only || only.some((o) => m.file.includes(o)));
  for (const [i, m] of models.entries()) {
    const title = `${m.title}, ${m.mb} MB`;
    $('status').textContent = `${i + 1} of ${models.length}: ${title}, CPU …`;
    const cpu = await measure('wasm', m);
    $('status').textContent = `${i + 1} of ${models.length}: ${title}, GPU …`;
    const gpu = await gpuLeft() ? await measure('webgpu', m) : { error: adapter ? 'not run, the browser gives out no GPU any more (restart it)' : 'not available' };
    if (cpu.error || gpu.error) {
      addRow([title, [cpu.error && `CPU: ${cpu.error}`, gpu.error && `GPU: ${gpu.error}`, !cpu.error && `CPU later runs ${seconds(cpu.later)}`, !gpu.error && `GPU later runs ${seconds(gpu.later)}`].filter(Boolean).join('; ')], true);
      continue;
    }
    addRow([title, `${seconds(cpu.load)} / ${seconds(gpu.load)}`, `${seconds(cpu.first)} / ${seconds(gpu.first)}`, `${seconds(cpu.later)} (${cpu.runs})`,
      `${seconds(gpu.later)} (${gpu.runs})`, `${(cpu.later / gpu.later).toFixed(1)}×`, difference(cpu.out, gpu.out)]);
    if (m.show) {
      const p = document.createElement('p');
      p.append(`${m.title}: CPU, then GPU`, document.createElement('br'), picture('CPU', cpu), picture('GPU', gpu));
      $('pictures').append(p);
    }
  }
  $('status').textContent = 'Done. In brackets: the number of runs of which this is the median.';
  /** @type {HTMLButtonElement} */ ($('copy')).disabled = false;
}

const markdown = () => [...notes, '', '| Model | Load, CPU / GPU | First run, CPU / GPU | Later runs, CPU | Later runs, GPU | Faster | Difference, largest / mean |',
  '| --- | --- | --- | --- | --- | --- | --- |', ...table.map((r) => `| ${[...r, ...Array(7 - r.length).fill('')].join(' | ').replace(/\n/g, ' ')} |`)].join('\n');

const gpu = /** @type {any} */ (navigator).gpu;
const adapter = gpu ? await gpu.requestAdapter().catch(() => null) : null;
const info = adapter?.info;
const missing = !isSecureContext ? 'not available, as this address is not secure (use http://localhost or https)'
  : !gpu ? 'not available, this browser does not have it or it is switched off'
    : 'the browser has it, but gives out no GPU (after a crash: close all its windows and start it again; Firefox: see about:support, Graphics)';
notes.push(adapter ? `WebGPU: ${[info?.vendor, info?.architecture, info?.description].filter(Boolean).join(', ') || 'yes, without details'}; 16-bit numbers: ${adapter.features.has('shader-f16') ? 'yes' : 'no'}` : `WebGPU: ${missing}`);
$('gpu').textContent = notes[1];
$('start').addEventListener('click', () => start().catch((e) => { $('status').textContent = `Failed: ${e.message}`; }));
$('copy').addEventListener('click', async () => {
  await navigator.clipboard.writeText(markdown());
  $('status').textContent = 'Copied.';
});
