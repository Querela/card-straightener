// @ts-check
/* The Layers tab: the photo (the base layer, on and opaque by default, so it can be dimmed to
 * see the lines or the layers on their own), the width of the drawn lines, and the debug layers
 * from the pipeline (bridge only) under group headings (signals, outline, masks), as overlay
 * images the viewer draws over the photo. Layers are fetched lazily on first enable. Rows are
 * drawn bottom to top in list order. Without a backend (file://) only the photo and the lines.
 */
(function (CS) {
  'use strict';

  const esc = CS.ui.esc;
  const PHOTO = { name: 'photo', info: 'the photo itself; lower its opacity to see the lines, guides and layers better' };
  /** @type {Record<string, string>} */
  const GROUP_TITLES = { signals: 'Signals', outline: 'Outline', masks: 'Masks' };

  // ==========================================================================
  // Section: layer-panel — checkboxes and opacity per layer (block: layer-panel)
  // ==========================================================================

  /**
   * @param {HTMLElement} root the .layer-panel element
   * @param {any} store
   * @param {any} bridge client from storage.createBridge
   * @param {{onChange: () => void, onError: (msg: string) => void, onNeedBridge: () => Promise<boolean>}} env
   */
  function createLayerPanel(root, store, bridge, env) {
    /** @type {Map<string, {img: HTMLImageElement, ready: boolean, failed: boolean}>} key: path|name */
    const cache = new Map();
    /** @type {any} */
    let renderedFor = null;

    /** @param {string} path @param {string} name */
    const key = (path, name) => `${path}|${name}`;

    /** @param {string} path @param {string} name */
    function load(path, name) {
      const k = key(path, name);
      if (cache.has(k)) return;
      const img = new Image();
      const entry = { img, ready: false, failed: false };
      cache.set(k, entry);
      img.onload = () => { entry.ready = true; render(); env.onChange(); };
      img.onerror = () => {
        entry.failed = true;
        cache.delete(k); // allow a retry
        store.dispatch({ type: 'setLayer', name, patch: { on: false } });
        env.onError(`Layer "${name}" could not be loaded.`);
      };
      img.src = bridge.layerURL(path, name);
      render();
    }

    /** Overlays for the viewer: enabled and loaded layers of the current image. */
    function overlays() {
      const s = store.getState();
      const path = s.image && s.image.path;
      if (!path || !s.hint || !s.hint.layers) return [];
      /** @type {{img: HTMLImageElement, opacity: number}[]} */
      const out = [];
      for (const l of s.hint.layers) {
        const st = s.layers[l.name];
        const entry = cache.get(key(path, l.name));
        if (st && st.on && entry && entry.ready) out.push({ img: entry.img, opacity: st.opacity });
      }
      return out;
    }

    /** @param {{name: string, info: string}} l @param {{on: boolean, opacity: number}} st @param {boolean} loading */
    function row(l, st, loading) {
      return `<div class="layer-panel__row${st.on ? ' layer-panel__row--on' : ''}${loading ? ' layer-panel__row--loading' : ''}">
          <label class="layer-panel__label"><input type="checkbox" class="layer-panel__check" data-layer="${esc(l.name)}"${st.on ? ' checked' : ''}>
            <span class="layer-panel__name">${esc(l.name)}</span></label>
          <input type="range" class="layer-panel__opacity" data-layer-opacity="${esc(l.name)}" min="0" max="1" step="0.05" value="${st.opacity}"
            aria-label="Opacity of ${esc(l.name)}"${st.on ? '' : ' disabled'}>
          <p class="layer-panel__info">${esc(l.info)}</p>
        </div>`;
    }

    function render() {
      const s = store.getState();
      renderedFor = { hint: s.hint, layers: s.layers, bridge: s.bridge.status };
      const path = s.image && s.image.path;
      if (!s.image) { root.innerHTML = '<p class="layer-panel__empty">No image loaded.</p>'; return; }
      const photo = `<p class="layer-panel__hint">Drawn in this order, bottom to top: later rows cover earlier ones.</p>`
        + row(PHOTO, s.layers.photo || { on: true, opacity: 1 }, false) + linesRow(s);
      /** @param {string} msg */
      const only = (msg) => { root.innerHTML = photo + `<p class="layer-panel__empty">${msg}</p>`; };
      if (!path) {
        only(s.bridge.status === 'connected' ? 'Sending the picture to the backend…'
          : s.bridge.status === 'unavailable' ? 'Debug layers need the backend (card-straightener picker): this page was opened from disk (file://).'
            : 'Debug layers need the backend (the pipeline runs on the server).');
        return;
      }
      if (!s.hint) { only('Waiting for the detection…'); return; }
      if (!s.hint.layers || !s.hint.layers.length) { only('No layers for this image.'); return; }
      let html = photo, group = null;
      for (const l of s.hint.layers) {
        if (l.group && l.group !== group) {
          group = l.group;
          html += `<h4 class="layer-panel__group">${esc(GROUP_TITLES[group] || group)}</h4>`;
        }
        const st = s.layers[l.name] || { on: false, opacity: 0.6 };
        const entry = cache.get(key(path, l.name));
        html += row(l, st, st.on && (!entry || !entry.ready));
      }
      root.innerHTML = html + legend(s.hint);
    }

    /** The width of the drawn lines (not a layer: always drawn, over the photo and the layers). @param {any} s */
    function linesRow(s) {
      const L = CS.picker.LINE_SCALE, k = s.lineScale || 1;
      return `<div class="layer-panel__row layer-panel__row--lines">
          <span class="layer-panel__label"><span class="layer-panel__name">Lines</span>
            <output class="layer-panel__value" data-role="line-scale-value">${fmtScale(k)}</output>
            <button type="button" class="layer-panel__reset" data-action="line-scale-reset" title="Back to the normal width (1×)" aria-label="Reset the line width to 1×"${k === 1 ? ' disabled' : ''}>↺</button></span>
          <input type="range" class="layer-panel__opacity" data-line-scale min="${L.min}" max="${L.max}" step="${L.step}" value="${k}" aria-label="Width of the drawn lines">
          <p class="layer-panel__info">width of the edge lines, bend curves, corner arcs and outlines (the points keep their size), e.g. thinner when zoomed in</p>
        </div>`;
    }
    /** @param {number} k */
    const fmtScale = (k) => `${k.toFixed(2).replace(/\.?0+$/, '')}×`;

    /** @param {number} value */
    function setLineScale(value) {
      store.dispatch({ type: 'setLineScale', value });
      const k = store.getState().lineScale;
      const out = root.querySelector('[data-role="line-scale-value"]');
      if (out) out.textContent = fmtScale(k);
      const reset = /** @type {HTMLButtonElement | null} */ (root.querySelector('[data-action="line-scale-reset"]'));
      if (reset) reset.disabled = k === 1;
      const range = /** @type {HTMLInputElement | null} */ (root.querySelector('[data-line-scale]'));
      if (range && +range.value !== k) range.value = String(k);
      env.onChange();
    }

    /** @param {any} hint */
    function legend(hint) {
      if (!hint.candidates || !hint.candidates.length) return '';
      const note = CS.ui.candidateNote(hint.candidates);
      return `<h4 class="layer-panel__heading">Candidate outlines</h4>
        <p class="layer-panel__hint">The detector's best guesses, drawn by the <b>candidates</b> layer: rank · score (higher = better) · generator. #0 is the outline that was refined into the result. Hover a row for its score parts.</p>
        ${note ? `<p class="layer-panel__hint layer-panel__hint--note">${esc(note)}</p>` : ''}
        <ul class="layer-panel__legend">${hint.candidates.map((/** @type {any} */ c) =>
        `<li class="layer-panel__legend-item" title="${esc(CS.ui.candidateTitle(c))}"><span class="layer-panel__swatch" style="background:${esc(c.color)}"></span>
          #${c.rank} ${c.score.toFixed(3)} ${esc(c.source)}</li>`).join('')}</ul>`;
    }

    root.addEventListener('change', async (e) => {
      const t = /** @type {HTMLInputElement} */ (e.target);
      const name = t.dataset.layer;
      if (!name) return;
      const s = store.getState();
      if (name === PHOTO.name) { // drawn from the loaded image: no backend needed
        store.dispatch({ type: 'setLayer', name, patch: { on: t.checked } });
        env.onChange();
        return;
      }
      if (t.checked && !bridge.connected && !(await env.onNeedBridge())) { t.checked = false; return; }
      store.dispatch({ type: 'setLayer', name, patch: { on: t.checked } });
      if (t.checked && s.image && s.image.path) load(s.image.path, name);
      env.onChange();
    });
    root.addEventListener('click', (e) => {
      if (/** @type {HTMLElement} */ (e.target).closest('[data-action="line-scale-reset"]')) setLineScale(1);
    });
    root.addEventListener('input', (e) => {
      const t = /** @type {HTMLInputElement} */ (e.target);
      if (t.dataset.lineScale !== undefined) { setLineScale(parseFloat(t.value)); return; }
      const name = t.dataset.layerOpacity;
      if (!name) return;
      store.dispatch({ type: 'setLayer', name, patch: { opacity: parseFloat(t.value) } });
      env.onChange();
    });

    /** @param {any} s */
    function update(s) {
      // re-render only when something the panel shows changed (keeps the slider usable)
      if (!renderedFor || renderedFor.hint !== s.hint || renderedFor.bridge !== s.bridge.status || Object.keys(renderedFor.layers).some((k) => renderedFor.layers[k].on !== (s.layers[k] || {}).on)
        || Object.keys(s.layers).some((k) => !renderedFor.layers[k])) render();
    }

    function clear() {
      cache.clear();
      renderedFor = null;
    }

    return { update, overlays, clear };
  }

  CS.layers = { createLayerPanel };
})(/** @type {any} */ (globalThis).CS ??= {});
