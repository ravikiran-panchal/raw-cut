#!/bin/bash
# raw-cut: install the tools into mac/tools (macOS). Not needed when you used the Releases zip.
# Downloads: standalone Python 3.12 (+ numpy, Pillow), static ffmpeg + ffprobe (Apple Silicon),
# the Whisper small model (~490 MB). whisper-cli comes from Homebrew.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
T="$HERE/tools"
mkdir -p "$T/bin" "$ROOT/models"
ARCH="$(uname -m)"
PY_TAG="20261201"
PY_VER="3.12.16"

if [ ! -x "$T/python/bin/python3" ]; then
  if [ "$ARCH" = "arm64" ]; then PY_ARCH="aarch64-apple-darwin"; else PY_ARCH="x86_64-apple-darwin"; fi
  echo "Python $PY_VER ($PY_ARCH) ..."
  curl -fL "https://github.com/astral-sh/python-build-standalone/releases/download/$PY_TAG/cpython-$PY_VER+$PY_TAG-$PY_ARCH-install_only.tar.gz" -o "$T/py.tar.gz"
  tar -xzf "$T/py.tar.gz" -C "$T" && rm "$T/py.tar.gz"
fi
"$T/python/bin/python3" -m pip install --quiet --upgrade numpy pillow

if [ ! -x "$T/bin/ffmpeg" ] && ! command -v ffmpeg >/dev/null; then
  if [ "$ARCH" = "arm64" ]; then
    for t in ffmpeg ffprobe; do
      echo "$t (static, Apple Silicon) ..."
      curl -fL "https://ffmpeg.martin-riedl.de/redirect/latest/macos/arm64/snapshot/$t.zip" -o "$T/$t.zip"
      unzip -o -q "$T/$t.zip" -d "$T/bin" && rm "$T/$t.zip"
    done
  elif command -v brew >/dev/null; then
    brew install ffmpeg
  else
    echo "Intel Mac without Homebrew: install Homebrew (https://brew.sh), then run: brew install ffmpeg"; exit 1
  fi
fi

if [ ! -x "$T/bin/whisper-cli" ] && ! command -v whisper-cli >/dev/null; then
  if command -v brew >/dev/null; then
    brew install whisper-cpp
  else
    echo "whisper-cli: install Homebrew (https://brew.sh) and run 'brew install whisper-cpp',"
    echo "or download raw-cut.zip from the GitHub Releases page (it has whisper-cli inside)."; exit 1
  fi
fi

if ! ls "$ROOT/models"/ggml-*.bin >/dev/null 2>&1; then
  echo "Whisper small model (~490 MB) ..."
  curl -fL "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin" -o "$ROOT/models/ggml-small.bin"
fi

xattr -dr com.apple.quarantine "$ROOT" 2>/dev/null || true
chmod +x "$HERE"/*.command "$T/bin/"* 2>/dev/null || true
"$T/python/bin/python3" -I "$ROOT/engine/rawcut.py" doctor
