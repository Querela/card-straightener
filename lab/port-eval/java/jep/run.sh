#!/usr/bin/env bash
# Plan 13, phase 6: JEP spike. Makes a venv with the project + jep (dist/port-eval/java/venv),
# compiles JepSpike.java against jep's jar and runs the full pipeline on the baseline's images.
#   lab/port-eval/java/jep/run.sh [repeat] [image07 ...]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
J=$ROOT/dist/port-eval/java
export JAVA_HOME=${JAVA_HOME:-$(dirname "$(dirname "$(readlink -f "$(command -v javac)")")")}
if [ ! -x "$J/venv/bin/python" ]; then
  # JEP links the libpython it finds at build time (Ubuntu: /lib/.../libpython3.12.so), so the venv must use
  # that same Python, not uv's standalone build (mixing them fails with "No module named _contextvars").
  uv venv -q --python /usr/bin/python3.12 "$J/venv"
  uv pip install -q --python "$J/venv/bin/python" -e "$ROOT" jep
fi
SP=$("$J/venv/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
JAR=$(ls "$SP"/jep/jep-*.jar)
mkdir -p "$J/classes"
javac -d "$J/classes" -cp "$JAR" "$(dirname "$0")/JepSpike.java"
REPEAT=${1:-3}; shift || true
STEMS=("$@"); [ ${#STEMS[@]} -gt 0 ] || STEMS=($(ls "$ROOT/out/port-eval/python"))
# libjep needs the venv's Python on the path and its own folder as java.library.path
export PYTHONHOME=$("$J/venv/bin/python" -c 'import sys; print(sys.base_prefix)')
export PYTHONPATH=$SP
java -Djava.library.path="$SP/jep" -cp "$J/classes:$JAR" JepSpike "$ROOT" "$REPEAT" "${STEMS[@]}"
