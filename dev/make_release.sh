#!/bin/bash
# Maintainer only (run on an Apple Silicon Mac with Homebrew whisper-cpp installed).
# Builds dist/raw-cut.zip: the repo + mac/tools + windows/tools + models/ggml-small.bin + raw-cut-skill.zip.
# Downloads are cached in _build/cache, so a second run fetches nothing.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
C="$ROOT/_build/cache"; D="$ROOT/dist/raw-cut"
PY_TAG="20261201"; PY_VER="3.12.16"; WHISPER_TAG="b5907"
mkdir -p "$C"; rm -rf "$ROOT/dist"; mkdir -p "$D"

get() { [ -s "$C/$2" ] || { echo "download $2"; curl -fL --retry 3 "$1" -o "$C/$2.part" && mv "$C/$2.part" "$C/$2"; }; }
get "https://github.com/astral-sh/python-build-standalone/releases/download/$PY_TAG/cpython-$PY_VER+$PY_TAG-aarch64-apple-darwin-install_only.tar.gz" py-mac.tar.gz
get "https://github.com/astral-sh/python-build-standalone/releases/download/$PY_TAG/cpython-$PY_VER+$PY_TAG-x86_64-pc-windows-msvc-install_only.tar.gz" py-win.tar.gz
get "https://ffmpeg.martin-riedl.de/redirect/latest/macos/arm64/snapshot/ffmpeg.zip" ffmpeg-mac.zip
get "https://ffmpeg.martin-riedl.de/redirect/latest/macos/arm64/snapshot/ffprobe.zip" ffprobe-mac.zip
get "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" ffmpeg-win.zip
get "https://github.com/ggml-org/whisper.cpp/releases/download/$WHISPER_TAG/whisper-bin-x64.zip" whisper-win.zip
get "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin" ggml-small.bin

echo "copy repo files"
(cd "$ROOT" && git ls-files -z 2>/dev/null || find . -type f -not -path './_*' -not -path './dist/*' -not -path './.git/*' -print0) \
  | (cd "$ROOT" && xargs -0 -I{} rsync -R "{}" "$D/")

echo "mac tools"
M="$D/mac/tools"; mkdir -p "$M/bin"
tar -xzf "$C/py-mac.tar.gz" -C "$M"
"$M/python/bin/python3" -m pip install --quiet --no-warn-script-location numpy pillow
unzip -o -q "$C/ffmpeg-mac.zip" -d "$M/bin"; unzip -o -q "$C/ffprobe-mac.zip" -d "$M/bin"
# whisper-cli from Homebrew, made self-contained: copy its libraries next to it and point it at them
W="$(brew --prefix whisper-cpp)"; G="$(brew --prefix ggml)"; O="$(brew --prefix libomp)"
cp "$W/bin/whisper-cli" "$M/bin/"
cp -L "$W/lib/libwhisper.1.dylib" "$G/lib/libggml.1.dylib" "$G/lib/libggml-base.1.dylib" "$O/lib/libomp.dylib" "$M/bin/"
cp "$G"/libexec/*.so "$M/bin/"
chmod u+w "$M/bin/"*
for f in "$M/bin/whisper-cli" "$M/bin/"*.dylib "$M/bin/"*.so; do
  for dep in $(otool -L "$f" | tail -n +2 | awk '{print $1}' | grep -E "^(/opt/homebrew|@rpath)" ); do
    install_name_tool -change "$dep" "@loader_path/$(basename "$dep")" "$f" 2>/dev/null || true
  done
  case "$f" in *.dylib) install_name_tool -id "@loader_path/$(basename "$f")" "$f" ;; esac
  codesign --force -s - "$f" 2>/dev/null
done
# ggml has Homebrew's backend folder compiled in: on a Mac that also has Homebrew ggml it would load both copies
# and crash. Point that path at a folder that never exists (same length), so only the bundled backends load.
"$M/python/bin/python3" - "$M/bin/libggml.1.dylib" <<'PY'
import re, sys
p = sys.argv[1]; b = open(p, "rb").read()
m = re.search(rb"/opt/homebrew/Cellar/ggml/[^\x00]*/libexec", b)
if m:
    old = m.group(0); new = (b"/var/empty/raw-cut-none/" + b"x" * len(old))[:len(old)]
    open(p, "wb").write(b.replace(old, new)); print("patched backend dir", old.decode())
PY
codesign --force -s - "$M/bin/libggml.1.dylib"
if otool -L "$M/bin/whisper-cli" "$M/bin/"*.dylib "$M/bin/"*.so | grep -q /opt/homebrew; then
  echo "ERROR: a Homebrew path is still linked"; otool -L "$M/bin/"* | grep /opt/homebrew; exit 1
fi

echo "windows tools"
WT="$D/windows/tools"; mkdir -p "$WT/bin"
tar -xzf "$C/py-win.tar.gz" -C "$WT"
"$M/python/bin/python3" -m pip install --quiet --no-warn-script-location --platform win_amd64 --python-version 3.12 \
  --implementation cp --only-binary=:all: --target "$WT/python/Lib/site-packages" numpy pillow
X="$ROOT/_build/x"; rm -rf "$X"; mkdir -p "$X"
unzip -o -q "$C/ffmpeg-win.zip" -d "$X/ff"; find "$X/ff" \( -name ffmpeg.exe -o -name ffprobe.exe \) -exec cp {} "$WT/bin/" \;
find "$X/ff" -maxdepth 2 -name "LICENSE*" -exec cp {} "$WT/FFMPEG_LICENSE.txt" \; -quit
unzip -o -q "$C/whisper-win.zip" -d "$X/wh"; find "$X/wh" \( -name "*.exe" -o -name "*.dll" \) -exec cp {} "$WT/bin/" \;
rm -rf "$X"
# keep only what raw-cut runs (whisper-cli + its DLLs, ffmpeg, ffprobe)
find "$WT/bin" -name "*.exe" ! -name whisper-cli.exe ! -name ffmpeg.exe ! -name ffprobe.exe -delete
rm -f "$WT/bin/llama.dll" "$WT/bin/parakeet.dll"

echo "model + claude.ai skill zip"
cp "$C/ggml-small.bin" "$D/models/"
S="$ROOT/_build/skill/raw-cut"; rm -rf "$ROOT/_build/skill"; mkdir -p "$S"
cp "$ROOT/SKILL.md" "$S/"
(cd "$ROOT/_build/skill" && zip -q -r "$D/raw-cut-skill.zip" raw-cut)

chmod +x "$D/mac/"*.command "$D/mac/install_tools.sh" "$M/bin/"*
echo "smoke test (mac bundle, Homebrew hidden from PATH)"
env -i HOME="$HOME" PATH="/usr/bin:/bin" "$M/python/bin/python3" -I "$D/engine/rawcut.py" doctor

echo "zips"
(cd "$ROOT/dist" && zip -q -r -y raw-cut.zip raw-cut)
(cd "$D" && zip -q -r -y "$ROOT/dist/raw-cut-mac-tools.zip" mac/tools && zip -q -r "$ROOT/dist/raw-cut-windows-tools.zip" windows/tools)
cp "$D/models/ggml-small.bin" "$ROOT/dist/ggml-small.bin"
cp "$D/raw-cut-skill.zip" "$ROOT/dist/raw-cut-skill.zip"
ls -lh "$ROOT/dist/"*.zip "$ROOT/dist/ggml-small.bin"
echo "Upload: gh release upload <tag> dist/raw-cut.zip dist/raw-cut-mac-tools.zip dist/raw-cut-windows-tools.zip dist/ggml-small.bin dist/raw-cut-skill.zip --clobber"
echo "The launchers in a plain Code > Download ZIP copy fetch raw-cut-*-tools.zip and ggml-small.bin from releases/latest."
