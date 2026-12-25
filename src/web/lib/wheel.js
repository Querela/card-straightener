// @ts-check
/* What a wheel event over a picture means, the same on every page: a trackpad pinch (the browser sends
 * it as Ctrl + wheel) and a mouse wheel zoom, a two-finger swipe on a trackpad moves the picture.
 */

/**
 * Mouse wheels scroll in whole notches (lines in Firefox; >= ~50 px and multiples of 120
 * in wheelDelta elsewhere) and never sideways; anything else is a trackpad swipe. With a scaled
 * display (125 %) the browser divides both numbers by the scale.
 * @param {WheelEvent} e
 */
export function isTrackpadSwipe(e) {
  if (e.deltaMode === 1 || e.deltaMode === 2) return false;
  if (e.deltaX !== 0) return true;
  const wd = /** @type {any} */ (e).wheelDeltaY, dpr = globalThis.devicePixelRatio || 1;
  const notches = (/** @type {number} */ by) => {
    if (Math.abs(e.deltaY) * by < 50) return false;
    if (typeof wd !== 'number' || wd === 0) return true;
    const n = Math.abs(wd) * by / 120;
    return Math.abs(n - Math.round(n)) < 0.01;
  };
  return !notches(1) && !notches(dpr);
}

/** One reader per canvas: it remembers a running swipe, whose fast part looks like a mouse wheel. */
export function createWheelReader() {
  let swipeUntil = 0;
  /** @param {WheelEvent} e @param {number} page height of the view, for wheels that scroll by pages @returns {{zoom: number} | {dx: number, dy: number}} a factor, or px to move */
  return (e, page) => {
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? page : 1;
    if (e.ctrlKey) return { zoom: Math.exp(-e.deltaY * unit * 0.01) };
    if (isTrackpadSwipe(e) || e.timeStamp < swipeUntil) {
      swipeUntil = e.timeStamp + 250;
      return { dx: -e.deltaX * unit, dy: -e.deltaY * unit };
    }
    return { zoom: Math.exp(-e.deltaY * unit * 0.0015) };
  };
}
