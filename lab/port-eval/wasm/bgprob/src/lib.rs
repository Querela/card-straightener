//! Plan 13 (docs/plans/13-port-eval.md, phase 5): the hottest pure-JS loop of the JS slice,
//! `background_probability`'s per-pixel part, as a WebAssembly kernel. No wasm-bindgen: plain
//! exports and the caller copies into the module's memory (see opencvjs/src/bgprob-wasm.mjs).
//!
//! Same float32 arithmetic as signals.mjs `bgProbPixels` (and NumPy on float32 arrays):
//! d = min over centres of |feat - c|, p = 1 / (1 + exp(-(d - t0) / width)).

use std::alloc::{Layout, alloc, dealloc};

#[unsafe(no_mangle)]
pub extern "C" fn alloc_f32(n: usize) -> *mut f32 {
    unsafe { alloc(Layout::array::<f32>(n.max(1)).unwrap()) as *mut f32 }
}

#[unsafe(no_mangle)]
pub extern "C" fn free_f32(ptr: *mut f32, n: usize) {
    unsafe { dealloc(ptr as *mut u8, Layout::array::<f32>(n.max(1)).unwrap()) }
}

/// feat: n * 3 float32 (weighted Lab), centers: k * 3, out: n float32 probabilities.
#[unsafe(no_mangle)]
pub extern "C" fn bg_prob(feat: *const f32, n: usize, centers: *const f32, k: usize, t0: f32, width: f32, out: *mut f32) {
    let feat = unsafe { std::slice::from_raw_parts(feat, n * 3) };
    let centers = unsafe { std::slice::from_raw_parts(centers, k * 3) };
    let out = unsafe { std::slice::from_raw_parts_mut(out, n) };
    for (px, o) in feat.chunks_exact(3).zip(out.iter_mut()) {
        let mut d = f32::INFINITY;
        for c in centers.chunks_exact(3) {
            let (a0, a1, a2) = (px[0] - c[0], px[1] - c[1], px[2] - c[2]);
            d = d.min((a0 * a0 + a1 * a1 + a2 * a2).sqrt());
        }
        *o = 1.0 / (1.0 + (-((d - t0) / width)).exp());
    }
}
