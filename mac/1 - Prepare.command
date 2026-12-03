#!/bin/bash
# raw-cut launcher (macOS). Double-click to run. First time: right-click > Open (see SOP.txt).
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
PY="$HERE/tools/python/bin/python3"
if [ ! -x "$PY" ] && [ "$(uname -m)" = "arm64" ] || ! ls "$ROOT/models"/ggml-*.bin >/dev/null 2>&1; then
  bash "$HERE/install_tools.sh" || { echo; read -p "Setup failed (see above). Press Enter to close."; exit 1; }
fi
[ -x "$PY" ] || PY="$(command -v python3)"
export PATH="$HERE/tools/bin:$PATH"
"$PY" -I "$ROOT/engine/rawcut.py" wizard prepare
