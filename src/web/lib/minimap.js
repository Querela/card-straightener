// @ts-check
/* The minimap at the bottom left of a picture: an overview with the visible area, the fit button and the
 * zoom factor. It knows nothing about the picture; the page describes it in units of its own
 * (`Overview`): the picker in image pixels, the line art in units of its stage.
 */

/**
 * @typedef {object} Overview what is shown at the moment
 * @property {unknown} key another one: the thumbnail is drawn again
 * @property {number} w size of the whole picture
 * @property {number} h
 * @property {[number, number, number, number]} visible x0, y0, x1, y1 of the window; may reach over the picture
 * @property {number} scale screen px per picture px, the shown zoom factor
 * @property {number} fitScale the scale at which all fits
 * @property {boolean} fitted nothing left to do for the fit button
 */
/**
 * @typedef {object} OverviewSource
 * @property {() => Overview | null} get null: no picture
 * @property {(ctx: CanvasRenderingContext2D, w: number, h: number) => void} paint the picture in this size
 * @property {(ctx: CanvasRenderingContext2D, k: number) => void} [over] drawn on top; k: overview px per unit
 * @property {() => void} fit
 * @property {(scale: number) => void} zoomTo
 * @property {(x: number, y: number) => void} centerOn
 */

/** @param {HTMLElement} root @param {OverviewSource} source */
export function createMinimap(root, source) {
  const MAX = 160;
  const el = document.createElement('div');
  el.className = 'minimap minimap--hidden'; // shown once there is an image: no fade-out flash on load
  el.innerHTML = `
    <canvas class="minimap__canvas"></canvas>
    <div class="minimap__bar">
      <button type="button" class="minimap__fit" data-action="fit" title="Fit the image (F)" aria-label="Fit the image"><svg class="minimap__icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" fill="none" stroke="currentColor" stroke-width="2"/></svg></button>
      <button type="button" class="minimap__zoom" data-action="zoom-preset" title="Zoom: fit / 100 % / 400 %">100 %</button>
      <button type="button" class="minimap__toggle" data-action="minimap-toggle" title="Collapse the overview" aria-label="Overview" aria-expanded="true">▾</button>
    </div>`;
  root.appendChild(el);
  const canvas = /** @type {HTMLCanvasElement} */ (el.querySelector('canvas'));
  const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
  const zoomBtn = /** @type {HTMLButtonElement} */ (el.querySelector('[data-action="zoom-preset"]'));
  const fitBtn = /** @type {HTMLButtonElement} */ (el.querySelector('[data-action="fit"]'));
  const toggleBtn = /** @type {HTMLButtonElement} */ (el.querySelector('[data-action="minimap-toggle"]'));
  /** @type {HTMLCanvasElement | null} */ let thumb = null;
  /** @type {unknown} */ let thumbFor = null;
  let collapsed = false;
  let size = { w: MAX, h: MAX, k: 1 };

  /** @param {Overview} o */
  function thumbnail(o) {
    if (thumbFor === o.key && thumb) return thumb;
    const k = Math.min(MAX / o.w, MAX / o.h);
    size = { w: Math.max(1, Math.round(o.w * k)), h: Math.max(1, Math.round(o.h * k)), k };
    thumb = document.createElement('canvas');
    thumb.width = size.w; thumb.height = size.h;
    source.paint(/** @type {CanvasRenderingContext2D} */ (thumb.getContext('2d')), size.w, size.h);
    thumbFor = o.key;
    return thumb;
  }

  function update() {
    const o = source.get();
    if (!o) { el.classList.add('minimap--hidden'); return; }
    const [x0, y0, x1, y1] = o.visible;
    const all = x0 <= 0 && y0 <= 0 && x1 >= o.w && y1 >= o.h;
    el.classList.remove('minimap--hidden');
    el.classList.toggle('minimap--fit', all); // overview not needed: only the zoom factor shows
    el.classList.toggle('minimap--collapsed', collapsed);
    toggleBtn.hidden = all;
    zoomBtn.textContent = `${Math.round(o.scale * 100)} %`;
    fitBtn.disabled = o.fitted;
    if (collapsed || all) return;
    const image = thumbnail(o);
    const r = window.devicePixelRatio || 1, k = size.k;
    canvas.width = Math.round(size.w * r); canvas.height = Math.round(size.h * r);
    canvas.style.width = `${size.w}px`; canvas.style.height = `${size.h}px`;
    ctx.setTransform(r, 0, 0, r, 0, 0);
    ctx.drawImage(image, 0, 0, size.w, size.h);
    if (source.over) source.over(ctx, k);
    ctx.fillStyle = 'rgba(0,0,0,0.45)';
    ctx.beginPath(); ctx.rect(0, 0, size.w, size.h); ctx.rect(x0 * k, y0 * k, (x1 - x0) * k, (y1 - y0) * k); ctx.fill('evenodd');
    ctx.strokeStyle = '#ffeb3b'; ctx.lineWidth = 1.5; ctx.strokeRect(x0 * k, y0 * k, (x1 - x0) * k, (y1 - y0) * k);
  }

  // click or drag in the overview: centre the view there
  let dragging = false;
  /** @param {PointerEvent} e */
  const centerAt = (e) => {
    const r = canvas.getBoundingClientRect();
    source.centerOn((e.clientX - r.left) / size.k, (e.clientY - r.top) / size.k);
  };
  canvas.addEventListener('pointerdown', (e) => { dragging = true; canvas.setPointerCapture(e.pointerId); centerAt(e); });
  canvas.addEventListener('pointermove', (e) => { if (dragging) centerAt(e); });
  canvas.addEventListener('pointerup', () => { dragging = false; });
  canvas.addEventListener('pointercancel', () => { dragging = false; });

  fitBtn.addEventListener('click', () => source.fit());
  zoomBtn.addEventListener('click', () => {
    const o = source.get();
    if (!o) return;
    const presets = [o.fitScale, 1, 4].sort((a, b) => a - b);
    const next = presets.find((p) => p > o.scale * 1.01);
    if (next === undefined || Math.abs(next - o.fitScale) < 1e-6) source.fit();
    else source.zoomTo(next);
  });
  toggleBtn.addEventListener('click', () => {
    collapsed = !collapsed;
    toggleBtn.textContent = collapsed ? '▴' : '▾';
    toggleBtn.setAttribute('aria-expanded', String(!collapsed));
    toggleBtn.title = collapsed ? 'Show the overview' : 'Collapse the overview';
    update();
  });

  return { update, element: el };
}
