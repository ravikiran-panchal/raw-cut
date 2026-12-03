#!/bin/bash
# raw-cut launcher (macOS). Double-click to run. First time: right-click > Open (see SOP.txt).
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
PY="$HERE/tools/python/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
export PATH="$HERE/tools/bin:$PATH"
"$PY" -I "$ROOT/engine/rawcut.py" wizard prepare
