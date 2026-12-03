#!/bin/bash
# raw-cut: fetch the tools into mac/tools and the Whisper model into models/ (macOS).
# The launchers run this by themselves the first time, so a plain "Code > Download ZIP" copy works.
# Apple Silicon: one download of the ready-made tools from this project's GitHub release (~100 MB)
# plus the Whisper small model (~490 MB). Intel Macs: Homebrew installs the tools instead.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
REL="https://github.com/ravikiran-panchal/raw-cut/releases/latest/download"
mkdir -p "$ROOT/models"
echo "raw-cut: first-time setup (needs internet, about 600 MB). This happens only once."

if [ "$(uname -m)" = "arm64" ]; then
  if [ ! -x "$HERE/tools/python/bin/python3" ] || [ ! -x "$HERE/tools/bin/whisper-cli" ]; then
    echo "Downloading the tools (ffmpeg, whisper.cpp, Python) ..."
    curl -fL# "$REL/raw-cut-mac-tools.zip" -o "$ROOT/_tools.zip"
    rm -rf "$HERE/tools"
    unzip -o -q "$ROOT/_tools.zip" -d "$ROOT" && rm "$ROOT/_tools.zip"
  fi
  PY="$HERE/tools/python/bin/python3"
else
  echo "Intel Mac: installing the tools with Homebrew."
  if ! command -v brew >/dev/null; then
    echo "Install Homebrew first (https://brew.sh), then double-click the launcher again."; exit 1
  fi
  brew install ffmpeg whisper-cpp python
  PY="$(command -v python3)"
  "$PY" -m pip install --quiet --user numpy pillow || "$PY" -m pip install --quiet --break-system-packages numpy pillow
fi

if ! ls "$ROOT/models"/ggml-*.bin >/dev/null 2>&1; then
  echo "Downloading the Whisper small model (~490 MB) ..."
  curl -fL# "$REL/ggml-small.bin" -o "$ROOT/models/ggml-small.bin.part" \
    || curl -fL# "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin" -o "$ROOT/models/ggml-small.bin.part"
  mv "$ROOT/models/ggml-small.bin.part" "$ROOT/models/ggml-small.bin"
fi

xattr -dr com.apple.quarantine "$ROOT" 2>/dev/null || true
chmod +x "$HERE"/*.command "$HERE"/*.sh "$HERE/tools/bin/"* 2>/dev/null || true
"$PY" -I "$ROOT/engine/rawcut.py" doctor
