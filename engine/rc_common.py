"""Shared helpers for raw-cut: finding the bundled tools, probing media, reading audio, JSON, timecodes.

Tools are looked for in this order:
  1. the bundled folder next to the engine: <root>/mac/tools/bin or <root>/windows/tools/bin
  2. the system PATH
The Whisper model is looked for in <root>/models/ (ggml-small.bin first), or set RAWCUT_MODEL.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent.parent
IS_WIN = os.name == "nt"
PLAT_DIR = ROOT / ("windows" if IS_WIN else "mac") / "tools" / "bin"
EXE = ".exe" if IS_WIN else ""


def utf8_console():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def tool(name):
    """Full path of a tool (ffmpeg, ffprobe, whisper-cli). Bundled copy first, then PATH."""
    p = PLAT_DIR / (name + EXE)
    if p.exists():
        return str(p)
    found = shutil.which(name)
    if found:
        return found
    if name == "whisper-cli":                      # older whisper.cpp builds call it "main" or "whisper"
        for alt in ("whisper-cpp", "whisper"):
            found = shutil.which(alt)
            if found:
                return found
    raise SystemExit(f"raw-cut: can't find {name}. Run the installer for your system "
                     f"({'windows/install_tools.ps1' if IS_WIN else 'mac/install_tools.sh'}) or see SOP.txt.")


def model_path(explicit=None):
    if explicit:
        p = Path(explicit)
        if not p.exists():
            raise SystemExit(f"raw-cut: model not found: {p}")
        return str(p)
    if os.environ.get("RAWCUT_MODEL"):
        return model_path(os.environ["RAWCUT_MODEL"])
    # a bigger model the user added on purpose wins over the bundled small one
    for name in ("ggml-large-v3-turbo.bin", "ggml-large-v3.bin", "ggml-medium.bin", "ggml-small.bin", "ggml-small-q5_1.bin"):
        p = ROOT / "models" / name
        if p.exists():
            return str(p)
    any_model = sorted((ROOT / "models").glob("ggml-*.bin"))
    if any_model:
        return str(any_model[0])
    raise SystemExit("raw-cut: no Whisper model in models/. Run the installer or see SOP.txt (step 2).")


def run(cmd, quiet=True):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-6:]
        raise SystemExit(f"raw-cut: command failed: {Path(cmd[0]).name}\n" + "\n".join(tail))
    if not quiet:
        print(r.stdout)
    return r.stdout


def probe(path):
    out = run([tool("ffprobe"), "-v", "error", "-show_entries",
               "format=duration:stream=index,codec_type,width,height,r_frame_rate,avg_frame_rate,nb_frames,channels,sample_rate",
               "-of", "json", str(path)])
    d = json.loads(out)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    dur = float(d.get("format", {}).get("duration") or 0)
    info = {"path": str(Path(path).resolve()), "duration_s": dur, "has_video": bool(v), "has_audio": bool(a)}
    if v:
        num, den = (v.get("r_frame_rate") or v.get("avg_frame_rate") or "30/1").split("/")
        fps = float(num) / float(den or 1)
        info.update(width=int(v["width"]), height=int(v["height"]), fps=round(fps, 3),
                    nb_frames=int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else int(round(dur * fps)))
    if a:
        info.update(channels=int(a.get("channels") or 2), sample_rate=int(a.get("sample_rate") or 48000))
    return info


def audio_mono(path, sr=16000, out_wav=None):
    """Decode a file's audio to mono float32 at sr. Optionally also writes a 16-bit WAV (for Whisper)."""
    cmd = [tool("ffmpeg"), "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr)]
    if out_wav:
        run(cmd + ["-y", "-map_metadata", "-1", "-c:a", "pcm_s16le", str(out_wav)])
        return read_wav(out_wav)
    r = subprocess.run(cmd + ["-f", "f32le", "-"], capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"raw-cut: could not read audio from {path}")
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def read_wav(path):
    import wave
    with wave.open(str(path), "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            x = x.reshape(-1, w.getnchannels()).mean(axis=1)
    return x


def level_db(x):
    if len(x) == 0:
        return -120.0
    return float(20 * np.log10(np.sqrt(np.mean(np.square(x, dtype=np.float64))) + 1e-9))


def envelope_db(pcm, sr, step=0.01):
    """Level in dB every `step` seconds."""
    n = int(sr * step)
    k = len(pcm) // n
    if k == 0:
        return np.array([-120.0])
    x = pcm[:k * n].reshape(k, n).astype(np.float64)
    return 20 * np.log10(np.sqrt(np.mean(x * x, axis=1)) + 1e-9)


def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def write_json(obj, p):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def tc(t):
    t = max(0.0, float(t))
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}" if h else f"{int(m):02d}:{s:06.3f}"


def system_name():
    return f"{platform.system()} {platform.machine()}"
