# Prompt 14: faster `candidates.sample`

The item from [todo.md](todo.md) (section 13), selected in the editor:

> Speed of the pipeline in every runtime (plan 13, phase 5c): `np.intp` instead of int64 indices and float32 in `candidates.sample` (the top function, 2.5× slower in Pyodide), scoring many candidates per call instead of thousands of small NumPy calls; guarded by `scripts/regression.py check`.

> What are the consequences, can the pipeline still be easily iterated on?

Answers to the planning questions:
- Scope: "For now only 1 (np.intp) and 2 (float32)", i.e. not the batch scoring of many candidates per call.
- Numbers: tiny numerical changes are fine as long as `scripts/regression.py check` (0.01 px on the 23 photos) and the benchmark pass.

Comment on the plan (on checking callers that might rely on a float64 result):

> Are the other functions keeping float64 or are they also adjusted? Is there any negative from switching from float64 to float32? (Library, interface usage, etc.)

Answer, now phase 3 of the plan: the other functions keep float64 (their arrays are float64 and NumPy promotes float32 × float64 to float64); only `sample`'s inside goes to float32 and its result is cast back to float64 once, so no caller changes. The negatives are small: float32 rounding (~1e-7 relative) can flip near-ties, cross-runtime differences may grow slightly, and the JS port needs `Math.fround`; `sample` is not public API.

Added during the work (after phase 3):

> Can you mock up how the vectorized `line_quads` would look?

> Evaluate it please but do not integrate it as I find the looped version a bit easier to understand. So put it in plan 14.

Answer to the question after phase 3 (float32 gained only 1–2%): "Drop float32".
