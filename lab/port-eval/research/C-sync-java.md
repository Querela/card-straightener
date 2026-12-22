# C: Keeping ports in sync, and Java

Desk research, 2026-12-21. Claims dated after 2026-06 are marked **[post-cutoff]** with their source. Tier-3-only claims are marked (tier 3 only). Anything not checked is marked "not verified".

## TL;DR

- Keep Python canonical and guard each port with per-stage golden fixtures (the pattern the repo already uses for bend and bleed). Add a cheap "port map" check (a hash of each Python function recorded next to its port) so that a changed Python function forces a review. No off-the-shelf tool exists for this; every project found rolls its own small script (hash manifest or `upstream: path @ sha` tags).
- No transpiler handles NumPy plus cv2 code. Transcrypt only offers a small NumPy subset (Numscrypt); py2wasm has not been touched since 2024-06; Codon and SPy are subsets of Python without cv2; Brython runs a subset of packages. LLM-assisted translation works only with a differential oracle on real inputs, not just a ported unit test suite.
- A Rust or C++ core is the only true single-source route, but cv2 is the blocker: opencv-rust has no working wasm32 story (issue open about 2,400 days), imageproc has no LSD (Line Segment Detector) or grabCut. For this codebase that means rewriting ~60 cv2 calls, not wrapping them.
- Java: for performance with the least rewriting, bytedeco `opencv-platform` (JavaCPP presets) is the pragmatic Java target for a hand port; it exposes the full OpenCV C++ API through JNI-style bindings. Reusing the Python unchanged in the JVM is not credible today: GraalPy cannot use prebuilt cv2 wheels (API but not ABI compatible, cv2 not verified at all), JEP (Java Embedded Python) works with CPython plus its native wheels but needs a native Python install and is not a clean deployment, and Python-WASM-in-JVM (Chicory, GraalWasm) has no reported working numpy+cv2 setup.
- ONNX Runtime Java is the obvious route for any model, and is independent of the choice above.

## 1. Sync practice

**Fixture-based parity (what the repo already does).** The repo's pattern: Python tests produce `web/tests/bend-fixtures.json` and `bleed-fixtures.json`, fail when they are stale, and regenerate on an env flag (`UPDATE_BLEED_FIXTURES=1`); `node --test` then checks the JS against the same file (seen in the docstring of `tests/test_bleed.py`). This matches what other projects do:
- A Python/Rust project enforces compatibility through one shared `testvectors/v1.json`, with a CI job that regenerates the fixtures and fails if the bytes differ from those committed (arXiv 2605.13764, tier 3).
- identique/idnumbers vendors a parity corpus byte-for-byte and mirrors the seed expansion in both languages, so a change in Python validity on a shared vector fails a test (tier 3).
- Other small Python/JS pairs use shared JSON vectors plus pytest and Jest runners (Gole conformance suite, coinpopbit futures math; both tier 3).
- Recommended refinement for CV code: one fixture per pipeline stage (input image, then mask, line segments, quad candidates, final corners) rather than only the final output, so a mismatch is localised. Store intermediate arrays as base64 or small PNGs, as bleed already does.

**Property-based differential testing.** Hypothesis (Python) and fast-check (JS) use different random number generators and strategy engines, so they cannot share seeds. The working approaches in the examples found are: (1) generate inputs once with one language or a fixed-seed PRNG (for example Mulberry32), commit them as JSON; (2) both sides consume them; (3) CI drift check. fast-check prints a seed and path to replay failures (tier 3 only for all of these examples). For image code, a seeded generator of synthetic cards (random pose, noise, blur) shared as a committed corpus is more practical than per-language property generators.

**Floating-point tolerance.** Not covered by a specific authoritative source in my searches (not verified as a documented standard). Practical rules from the examples: compare integers and structure exactly (counts, indices, ordering), floats with a relative-plus-absolute tolerance, and images by a maximum per-pixel difference plus a fraction of differing pixels. For this project the larger risk is not float rounding but different OpenCV builds (opencv-python vs opencv.js vs Java) giving different LSD, grabCut or kmeans results; pin versions and record the OpenCV version in the fixtures.

**Source-hash "port maps".** No standard tool found. Patterns found (all tier 3, small repos):
- A hash manifest (`scripts/upstream-sources.json` with `sha256` per source, can address a single definition like `file.py#func`); CI opens an issue listing recorded hash, current hash and the local files that mirror it; updating the hash in the same commit as the port acknowledges the review (ivanusto/unmark-web and md-to-wordpress-converter).
- Inline tags `// upstream: <repo> <path> @ <sha>` with a script that greps tags and asks for newer commits (native-federation/angular-adapter issue 158, a proposal).
- Immutable byte-for-byte originals with hashes (plx/quiet-choir issue 101).
- For this repo the cheapest version: a `port-map.json` mapping `python module:function` to `js file:function` plus the AST-normalised hash of the Python function (use `ast.dump` so comment and formatting changes do not trigger), and a pytest that fails when the hash differs from the recorded one. Fixtures catch behaviour drift; the port map catches changes that the fixtures do not cover.

**Keeping the structure identical.** Same module and function names and the same stage boundaries make both fixtures and the port map line up one-to-one (the aboutcode port of ScanCode likewise kept "core algorithms, code organization, and data-driven architecture", tier 2). I found no authoritative guide for this; it is common sense rather than a documented practice.

**Real-world projects with several implementations.** Found: the shared-vector examples above (all small). Not verified: how scikit-image vs JS libraries, shapely vs turf, or rapidfuzz keep consistent. What I know without a source check: shapely and turf are independent implementations without shared fixtures, and rapidfuzz is a C++ core with Python bindings rather than two implementations. The arXiv paper 2604.11518 (Rust to Python, tier 3) describes an LLM-assisted diff-translate-test loop that keeps a Python port absorbing upstream Rust commits, validated by 2,621 unit tests mirroring the Rust suite plus benchmarks.

## 2. Automatic translation

| Tool | Status | NumPy / cv2 |
|---|---|---|
| Transcrypt | GitHub TranscryptOrg/Transcrypt, last push 2026-06-20 (GitHub API) | No real NumPy (C dependency). Numscrypt covers a small part with JS typed arrays: no views, slices always copy, no `matrix`. No cv2. |
| Brython | Active; PyPI 3.15.1 dated 2026-12-05 **[post-cutoff]** (PyPI listing via search) | Only packages compatible with JS translation (tier 3). |
| RapydScript-NG | Maintained upstream (0.8.7) | Python-like JS dialect, not real Python. |
| py2wasm (Wasmer) | Not archived, but last push 2024-06-05 (GitHub API); Nuitka-based, Python 3.11 only at launch | NumPy unconfirmed; Nuitka loads extension modules dynamically, which clashes with static WASM linking (HN commenter, tier 3). No cv2 evidence. |
| Codon (exaloop) | Active (push 2026-12-21, 16.9k stars; GitHub API) | Compiles a Python subset to LLVM; has its own NumPy-like library (not verified in this research); no cv2. WASM target not verified. |
| SPy (Cuni) | Pre-alpha: Oct 2025 post says nothing bigger than demos; Mar 2026 post: `dynamic` works only in the interpreter | Not a Python compiler by design; no NumPy support found. WASI/Emscripten targets exist. |
| p2w (PyPI 0.2.3, 2026-05-18) | Small subset to WASM GC | No NumPy mentioned. |
| Nuitka | Compiles to C for native; NumPy plugin deprecated but numpy supported (incl. numpy 2) | Native only; not a browser route. |

Conclusion: confirmed none handles NumPy plus cv2 code. Every route either requires real CPython (Pyodide, which is the Plan 13 candidate) or rewrites the numeric layer.

**LLM-assisted translation with tests as oracle.**
- AboutCode ScanCode Python-to-Rust (blog dated 2026-05-23, tier 2, written by the original maintainer and critical): an agent harness translated the codebase using the test suite as the guard rail; the port passes fewer tests than the original, its benchmark results were incorrect (missed detections, skipped files), and the claimed 10x to 100x speedups are disputed. No effort or cost numbers given.
- jimmytoan/rust-port-lab (tier 3 only): reports that a Python service ported to Rust passed 98% of ported tests while only 24% of production inputs matched; the lesson is that the old implementation must be the oracle on real inputs. This repo attributes the number to an Anthropic report; I did not verify the original.
- arXiv 2611.23839 **[post-cutoff]** (dated Nov 2026 by its ID; tier 3, preprint, only the search snippet read): re-tests LLM C-to-Rust translations against the original C; all eleven systems released defective translations that their own checks accepted.
- Practical CI guard (from the harnesses in paiml/aprender PR 4847 and similar, tier 3): freeze the Python as the oracle, run a differential harness over a committed corpus, report diffs by class, fail on any change; keep fixtures regenerated from Python only, never from the port. Add the port-map hash check so an LLM cannot silently edit one side only.

## 3. Single-source alternatives (Rust or C++)

- Pattern: keep the core in one pure crate and add thin binding crates: PyO3 with maturin for Python (abi3 supported), `wasm-bindgen` for the browser, UniFFI or `jni` crate or Panama for Java. UniFFI does not cover WASM, so the split is common (openai-oxide is cited as a real example; tier 3 via lib.rs and issue discussions).
- OpenCV in Rust: `opencv` crate (twistedfall) wraps a system OpenCV found via pkg-config, CMake or vcpkg and needs Clang for binding generation. Issue 124 "Add support for WASM target" reports the `wasm32-unknown-unknown` build failing in the build script, with no working example found; I could not tell from the snippet whether it was ever resolved (not verified). A 2026-era issue (shinyaoguri/typedcode 1274, tier 3) found no ready OpenCV C++ static libraries for `wasm32-wasip1` and hit exception-handling linker errors. Conclusion: Rust plus OpenCV in the browser means a custom Emscripten or WASI OpenCV build, which is what opencv.js already is.
- Pure-Rust alternatives: `imageproc` has no segment detector, only Hough lines at 1 degree resolution (RapidRAW PR 1845), and no grabCut found. `lsdetect` is an MIT/Apache Rust LSD (wasm32 build not verified). One internal crate in plancraft claims an LSD-style detector that compiles to wasm32, but it is project-internal. No pure-Rust grabCut found.
- C++ core: OpenCV itself is C++, so a C++ core could call OpenCV directly and compile with Emscripten (how opencv.js is made), expose Python via nanobind or pybind11, and Java via JNI or FFM. Not researched in depth; nanobind not verified in this pass.
- Trade-offs: one implementation to test, best Java performance via FFM (JEP 454, final since Java 22), and possibly wasm in-browser; but a full rewrite of ~3,500 lines of NumPy/cv2 idioms, losing Python iteration speed, and still a mismatch risk with the existing Python as a reference. A C++-with-OpenCV core is lower risk for algorithm parity than Rust but has a heavier toolchain.

## 4. Java options

**(a) OpenCV Java bindings.**
- Official: the OpenCV project ships a Java wrapper built from source (`opencv-NNN.jar` plus a native library); Maven Central has a directory `org/opencv/` containing one entry `opencv/` (checked via repo1.maven.org); I did not verify its version list or whether it is maintained by the OpenCV team (not verified).
- `org.openpnp:opencv`: latest 4.9.0-0, metadata last updated 2023-12-28 (repo1.maven.org); bundles natives for several platforms. Stale relative to OpenCV 4.14.
- `org.bytedeco:opencv-platform`: latest `4.14.0-1.5.14`, metadata last updated 2026-08-10 **[post-cutoff]** (repo1.maven.org maven-metadata.xml; mvnrepository listing agrees). Earlier: 4.13.0-1.5.13 (Feb 2026), 4.11.0-1.5.12 (Jun 2025). JavaCPP presets map the C++ API, so `createLineSegmentDetector`, `grabCut`, `kmeans`, `findContours`, `remap` should exist; I could not confirm each by name in the javadoc (page returned no index), so "should exist" is inference (not verified). Platform artifact pulls natives for Linux, macOS and Windows (supported platform list not re-checked this pass).
- NumPy replacements: plain `float[]`/`double[]` plus OpenCV `Mat` for image ops, EJML for linear algebra, ND4J as a heavy option (not researched here). Since most numeric work in this code is likely via cv2 or small array math, `Mat` plus plain arrays is the likely fit.
- Reuse of Python: none; hand port. Performance: native OpenCV speed, same as cv2 for heavy calls; JNI overhead is per-call. Deployment: one Maven dependency; the platform artifact is large. Maturity: high (long-lived project).

**(b) JEP (Java Embedded Python).**
- Latest 4.4.0 dated 2026-11-08 **[post-cutoff]** (repo1.maven.org); homepage lists Python 3.10 to 3.15 (search result).
- Works with NumPy, SciPy, pandas and others per its FAQ; CPython extensions and Cython modules "may or may not work depending on how they were written". That implies opencv-python wheels are plausible but no source says they were tested (not verified).
- Limits: Python threads must finish before Jep closes, and new Python threads cannot access Java; the FAQ does not discuss the GIL. Deployment: Maven supplies the jar but not the native `libjep`; you must install a matching CPython and set `PYTHONHOME` or library paths (FAQ). Only CPython is officially supported.
- Reuse of Python: full. Performance: CPython speed; interpreter-per-thread parallelism subject to the GIL (3.13+ free-threaded builds not verified with Jep). Deployment complexity: high (native lib plus Python install per platform). Maturity: moderate, stable niche project.

**(c) GraalPy.**
- Maven `org.graalvm.polyglot:python` latest `25.6.5.1`, 2026-11-24 **[post-cutoff]** (repo1.maven.org). Python 3.13 compliance since 25.3 (CHANGELOG); the CHANGELOG on master also lists 25.7 entries, which may be unreleased (not verified).
- Native extensions are "experimental": the API is supported but not the ABI, so prebuilt CPython wheels from PyPI do not work; packages must be built for GraalPy or taken from GraalPy's own wheel index (docs Native-Extensions.md). NumPy and PyTorch "work well for many use cases"; the 25.0.0 changelog added patches for NumPy < 2.3. Native access must be enabled (`allowNativeAccess`).
- opencv-python: no source mentions it for GraalPy; the official wheels are CPython ABI wheels, so it would need a source build or a GraalPy-specific wheel. I judge it unlikely to work out of the box (inference, not verified). Pyronaut issue 468 (tier 2/3): without `python.IsolateNativeModules`, GraalPy 25.4 lets only one context per process load the C API, so a second context fails to import NumPy.
- Pure Python is fast on Graal JIT (JIT presets in 25.1), but NumPy code runs mostly in native extension code, so the speed gain does not apply. Performance versus CPython for this code: not measured by anyone found.
- Reuse of Python: high for pure Python, low for cv2. Deployment: Maven or Gradle plugin; needs GraalVM or JDK with Truffle; native wheels per platform. Maturity: production-ready for pure Python, experimental for native extensions.

**(d) WASM Python on the JVM (Chicory, GraalWasm).**
- Chicory runtime latest 1.7.5 (2026-03-24, repo1.maven.org). Modes: interpreter, AOT to JVM bytecode, and a "Redline" native-code option (chicory.dev blog, tier 2).
- Reported benchmark (a LinkedIn post, tier 3, single microbenchmark): Wasmtime via FFM 1.00x, GraalWasm with libgraal JIT 1.31x, Chicory AOT about 9.4x, GraalWasm without libgraal 72x, Chicory interpreter 248x. GraalWasm on stock OpenJDK silently falls back to its interpreter. Chicory maintainer reports 10 to 40x for AOT over interpreter (InfoQ talk, tier 2/3).
- Pyodide is built with Emscripten and expects JS glue, so it does not fit a plain JVM runtime. A WASI CPython with numpy exists (wasiverse, `wasm32-wasip1`, tier 3) but needs WASM exception handling support in the host, and I found no cv2 build for WASI. No report of Chicory or GraalWasm running numpy+cv2 found. Verdict: feasible only as a research project; slower than native CPython; not recommended.

**(e) ONNX Runtime Java.** `com.microsoft.onnxruntime:onnxruntime` latest 1.32.0, 2026-11-13 **[post-cutoff]** (repo1.maven.org). Mature, official, runs the same ONNX models as the Python and JS (onnxruntime-web) sides; one model file serves all targets. Pre-/post-processing still has to be ported.

**Summary table.**

| Route | Reuses Python | Speed | Deployment | Maturity |
|---|---|---|---|---|
| Hand port on bytedeco OpenCV | no (port + fixtures) | native | one Maven dep, large | high |
| JEP | yes, full | CPython | native lib + Python install | moderate |
| GraalPy | pure Python yes; cv2 no | unknown for numpy | Maven, GraalVM-flavoured | experimental for native ext |
| Python WASM in JVM (Chicory/GraalWasm) | in theory | slow to medium | complex | research only |
| ONNX Runtime Java | models only | native | one Maven dep | high |

FFM (Java 22+) comparisons: FFM is on par with or faster than JNI for calls, largest gains for data marshalling (JEP 454, Baeldung, Java Code Geeks; the December 2026 Java Code Geeks article is **[post-cutoff]**, tier 3). JNI is restricted with warnings since Java 24 (same tier-3 source).

## 5. Recommendation inputs

- A sustainable plan for this codebase: keep Python canonical; port per stage with identical function names; per-stage fixtures regenerated only from Python and committed (extend the existing bend and bleed approach); add the port-map hash check; run the JS (and later Java) tests in CI against the same fixtures; pin OpenCV versions and store them in fixture metadata.
- Because cv2 results differ between builds, the fixture tolerances should be per stage and tested first against opencv.js vs cv2 on the same input to learn the realistic noise floor before the port is written.
- For Java later: a hand port on bytedeco OpenCV consuming the same JSON fixtures is the lowest-risk route and gets native speed; JEP is the only "reuse Python unchanged" route that plausibly works with cv2 but is heavy to deploy.
- Rust or C++ single core: would remove the sync problem but costs a full rewrite with no OpenCV-in-wasm shortcut beyond what opencv.js already offers; reasonable only if more targets than JS and Java are planned.
- Effort estimates from comparable projects: none found with reliable figures. The AboutCode post gives none; arXiv 2604.11518 reports test counts but I did not extract effort numbers (not verified). Treat any effort estimate here as unavailable rather than guessed.

## Sources

Tier 1 (official docs, repos, registries):
- https://github.com/oracle/graalpython/blob/master/docs/user/Native-Extensions.md
- https://github.com/oracle/graalpython/blob/master/CHANGELOG.md
- https://repo1.maven.org/maven2/org/graalvm/polyglot/python/maven-metadata.xml
- https://repo1.maven.org/maven2/org/bytedeco/opencv-platform/maven-metadata.xml
- https://repo1.maven.org/maven2/org/openpnp/opencv/maven-metadata.xml
- https://repo1.maven.org/maven2/org/opencv/
- https://repo1.maven.org/maven2/black/ninia/jep/maven-metadata.xml
- https://github.com/ninia/jep/wiki/FAQ and https://ninia.github.io/jep/
- https://repo1.maven.org/maven2/com/dylibso/chicory/runtime/maven-metadata.xml
- https://repo1.maven.org/maven2/com/microsoft/onnxruntime/onnxruntime/maven-metadata.xml
- https://github.com/twistedfall/opencv-rust and issue 124
- https://github.com/PyO3/maturin
- https://openjdk.org/jeps/454
- https://api.github.com/repos/wasmerio/py2wasm, exaloop/codon, TranscryptOrg/Transcrypt (push dates, archived flag)
- https://www.transcrypt.org/numscrypt/docs/html/what_why.html and https://pypi.org/project/brython/
- https://spylang.github.io/

Tier 2 (maintainers' blogs, issues, talks):
- https://antocuni.eu/2025/10/29/inside-spy-part-1-motivations-and-goals/ and https://antocuni.eu/2026/03/25/inside-spy-part-2-language-semantics/
- https://wasmer.io/posts/py2wasm-a-python-to-wasm-compiler
- https://chicory.dev/blog/chicory-1.0.0/ and https://chicory.dev/blog/chicory-redline/
- https://aboutcode.org/blog/agentic-scancode-port-case-study/
- https://github.com/micronaut-projects/pyronaut/pull/468
- https://github.com/native-federation/angular-adapter/issues/158

Tier 3 (third-party):
- https://github.com/jimmytoan/rust-port-lab
- https://arxiv.org/html/2604.11518v1, https://arxiv.org/pdf/2510.07604, https://arxiv.org/pdf/2611.23839, https://arxiv.org/pdf/2605.13764
- https://github.com/paiml/aprender/pull/4847
- https://github.com/ivanusto/unmark-web/issues/39, https://github.com/plx/quiet-choir/issues/101
- https://github.com/identique/idnumbers/pull/492, https://github.com/radoskoppl/sejmbench/issues/23, https://github.com/UplyTech/GameStatsFetcher/issues/36
- https://dev.to/coinpopbit/testing-a-jspython-futures-math-library-with-41-shared-vectors-19200-local-cases-and-trusted-1l38
- https://github.com/CyberTimon/RapidRAW/pull/1845, https://docs.rs/lsdetect/latest/lsdetect/
- https://github.com/ClayGendron/wasiverse
- https://news.ycombinator.com/item?id=40114567
- https://www.javacodegeeks.com/2026/12/foreign-function-and-memory-api-vs-jni-vs-jextract-safety-speed-and-a-real-example.html
- https://wasmruntime.com/en/compare/graalwasm-vs-chicory (rough estimates only, not used for conclusions)

## Search evidence

WebSearch queries: GraalPy 25 NumPy/native extensions/opencv; Python-to-WASM compilers (py2wasm, Codon, SPy); bytedeco opencv-platform versions; opencv-rust wasm32; imageproc/LSD/grabCut in Rust; Jep 4.4 and Python 3.14; Chicory vs GraalWasm performance; SPy status; LLM translation with tests as oracle; Rust core with PyO3/WASM/Java bindings; port-sync hash marker tools; Hypothesis and fast-check cross-language parity; py2wasm status and numpy; GraalPy cv2 import; Python-WASM in JVM; Transcrypt/Brython/RapydScript; FFM vs JNI.

Second route (not WebSearch): WebFetch of repo1.maven.org maven-metadata.xml files (bytedeco, openpnp, graalpy, jep, chicory, onnxruntime), GitHub pages (graalpython docs and CHANGELOG, jep wiki, opencv-rust) and the GitHub REST API for repo activity (py2wasm, codon, Transcrypt). A DuckDuckGo HTML query was blocked by a bot challenge; a Bing fetch returned only generic OpenCV pages. Local route: the repo's `tests/test_bleed.py` docstring for the fixture pattern.

Gaps: could not verify javadoc method names for bytedeco; opencv.js LSD availability not covered (topic A/B); effort estimates; Codon NumPy and wasm status; nanobind details.
