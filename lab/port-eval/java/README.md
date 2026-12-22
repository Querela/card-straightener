# Plan 13, phase 6: Java spike (about 1 hour, 2026-12-22)

Question: can a Java program reuse the unchanged Python pipeline, and how fast is it? Background and the native option (bytedeco OpenCV plus a hand port) are in `../research/C-sync-java.md`.

## JEP (CPython embedded in the JVM): works

`jep/run.sh [repeat] [image07 ...]` builds a venv with the project and `jep` 4.4.0 (`dist/port-eval/java/venv`), compiles `jep/JepSpike.java` against jep's jar, and runs the full pipeline (`portlab.run_full`, no depth, no OCR layout) on the baseline's images. Java decodes the PNG with ImageIO and hands the pixels over as an unsigned `NDArray` (a NumPy `uint8` array, no file), and gets the result as JSON. Results: `out/port-eval/java-jep/<stem>/full.json` and `out/port-eval/results/java-jep.jsonl`, compared by `bench/report.py` like the other variants.

- Same result as CPython: identical on the photos tried (same wheels: OpenCV 5.1.0, NumPy 2.5.5).
- Speed: CPython's (it is CPython). Interpreter start and imports inside the JVM: 0.46 s.
- Deployment traps met: JEP links the `libpython` it finds when it is built (here Ubuntu's `/lib/x86_64-linux-gnu/libpython3.12.so`), so the venv must use that same Python; with uv's standalone Python the import fails with `No module named '_contextvars'`. The editable install's `.pth` file is not read via `PYTHONPATH`, so `src/` goes into `JepConfig.addIncludePaths`. `java.library.path` must point at the `jep` package folder, and `PYTHONHOME` at the base Python.
- What it means: a Java application can call the pipeline today with full parity, but it ships a native CPython plus wheels per platform (not a single jar), and one interpreter per thread (`SharedInterpreter` shares modules; sub-interpreters do not work with NumPy).

## GraalPy: blocked by cv2

GraalPy 3.12.8 (GraalVM 25.0.3, installed with `uv python install graalpy-3.12`). Oracle's wheel index (`https://www.graalvm.org/python/wheels/`) has NumPy (2.2.4), Pillow, scikit-image, onnx and others, but no OpenCV, and PyPI has no GraalPy wheels for `opencv-python-headless`. NumPy works: same `default_rng(0).choice` output as CPython, import 0.7 s, a vectorised norm over a 1024×768×3 float32 array about 1.5× slower than CPython (0.39 s vs. 0.26 s for 10 runs). Building OpenCV from the sdist for GraalPy (C API emulation) was not tried within the time box: it is an hours-long build with an uncertain outcome, and it would still be a native library per platform, which removes GraalPy's advantage (pure JVM deployment).

## Conclusion

Reuse in Java: JEP, if a native Python runtime next to the JVM is acceptable. Pure-JVM deployment or performance beyond CPython: a hand port on bytedeco's `opencv-platform`, kept in sync with the same fixtures and port map as the JS port (the JS port's structure carries over almost line by line, since both call the same OpenCV functions).
