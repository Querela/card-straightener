// @ts-check
/* Debug layers from the pipeline (bridge only): a map-style layer panel and the overlay
 * images the viewer draws over the photo. Layers are fetched lazily on first enable.
 */
(function (CS) {
  'use strict';

  const esc = CS.ui.esc;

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

    function render() {
      const s = store.getState();
      renderedFor = { hint: s.hint, layers: s.layers };
      const path = s.image && s.image.path;
      if (!s.image) { root.innerHTML = '<p class="layer-panel__empty">No image loaded.</p>'; return; }
      if (!path) {
        root.innerHTML = s.bridge.status === 'connected'
          ? '<p class="layer-panel__empty">Sending the picture to the backend…</p>'
          : '<p class="layer-panel__empty">Debug layers need the backend (the pipeline runs on the server).</p>';
        return;
      }
      if (!s.hint) { root.innerHTML = '<p class="layer-panel__empty">Waiting for the detection…</p>'; return; }
      if (!s.hint.layers || !s.hint.layers.length) { root.innerHTML = '<p class="layer-panel__empty">No layers for this image.</p>'; return; }
      root.innerHTML = s.hint.layers.map((/** @type {any} */ l) => {
        const st = s.layers[l.name] || { on: false, opacity: 0.6 };
        const entry = cache.get(key(path, l.name));
        const loading = st.on && (!entry || !entry.ready);
        return `<div class="layer-panel__row${st.on ? ' layer-panel__row--on' : ''}${loading ? ' layer-panel__row--loading' : ''}">
          <label class="layer-panel__label"><input type="checkbox" class="layer-panel__check" data-layer="${esc(l.name)}"${st.on ? ' checked' : ''}>
            <span class="layer-panel__name">${esc(l.name)}</span></label>
          <input type="range" class="layer-panel__opacity" data-layer-opacity="${esc(l.name)}" min="0" max="1" step="0.05" value="${st.opacity}"
            aria-label="Opacity of ${esc(l.name)}"${st.on ? '' : ' disabled'}>
          <p class="layer-panel__info">${esc(l.info)}</p>
        </div>`;
      }).join('') + legend(s.hint);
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
      if (t.checked && !bridge.connected && !(await env.onNeedBridge())) { t.checked = false; return; }
      store.dispatch({ type: 'setLayer', name, patch: { on: t.checked } });
      if (t.checked && s.image && s.image.path) load(s.image.path, name);
      env.onChange();
    });
    root.addEventListener('input', (e) => {
      const t = /** @type {HTMLInputElement} */ (e.target);
      const name = t.dataset.layerOpacity;
      if (!name) return;
      store.dispatch({ type: 'setLayer', name, patch: { opacity: parseFloat(t.value) } });
      env.onChange();
    });

    /** @param {any} s */
    function update(s) {
      // re-render only when something the panel shows changed (keeps the slider usable)
      if (!renderedFor || renderedFor.hint !== s.hint || Object.keys(renderedFor.layers).some((k) => renderedFor.layers[k].on !== (s.layers[k] || {}).on)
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
