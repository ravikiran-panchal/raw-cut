# raw-cut: setup and run notes for Claude

You are Claude (Claude Code, or another agent that can run commands). This folder is a skill: `SKILL.md` is the method; this file is how to get the tools running and how to call them. The human's guide is `SOP.txt`.

## 1. Is it already installed?
Run doctor with the bundled Python:

| system | command |
|---|---|
| macOS (Apple Silicon) | `mac/tools/python/bin/python3 -I engine/rawcut.py doctor` |
| Windows | `windows\tools\python\python.exe -I engine\rawcut.py doctor` |

It prints `READY` when ffmpeg, ffprobe, whisper-cli, numpy, Pillow and a Whisper model are all found. The download from the GitHub **Releases** page already contains everything, so doctor should say READY straight away. A `git clone` doesn't (the tools are too big for git), so install them:

## 2. Install the tools (only if doctor is not READY)
Ask the user first. This downloads about 300–800 MB from the tools' official sources.
- **macOS:** `bash mac/install_tools.sh`. It fetches a standalone Python 3.12 with numpy and Pillow, static ffmpeg and ffprobe, and the Whisper small model. whisper-cli comes from Homebrew (`brew install whisper-cpp`) when Homebrew is there; otherwise the script says to use the Releases download. Apple Silicon is tested; Intel Macs use Homebrew for everything.
- **Windows:** `powershell -ExecutionPolicy Bypass -File windows\install_tools.ps1`. It fetches a standalone Python 3.12 with numpy and Pillow, ffmpeg (gyan.dev essentials build), whisper.cpp (`whisper-bin-x64`) and the Whisper small model.
- macOS only: if a tool is blocked as "unidentified developer", run `xattr -dr com.apple.quarantine <this folder>` (the install script does this).
- Then run doctor again. Don't continue until it says READY.

Tools are found in `mac/tools/bin` or `windows\tools\bin` first, then on PATH, so a system ffmpeg or whisper-cli also works. The model is any `models/ggml-*.bin` (small first), or set the `RAWCUT_MODEL` environment variable.

## 3. Install as a Claude Code skill (optional)
Copy or link this whole folder to `~/.claude/skills/raw-cut` (Windows: `%USERPROFILE%\.claude\skills\raw-cut`). Claude Code then loads `SKILL.md` when the user asks for a raw cut. Commands still run from this folder.

## 4. Run
Follow `SKILL.md` steps 0–8. The commands (`PY` = the bundled Python above, run from this folder):
```
PY -I engine/rawcut.py prepare "<file>" [more files] --out "<job folder>" [--angles] [--lang auto] [--target 60]
PY -I engine/rawcut.py stills "<job folder>" --lines L004,L010
PY -I engine/rawcut.py build  "<job folder>"            # reads <job folder>/cut.json
PY -I engine/rawcut.py check  "<job folder>"
```
- Put the job folder next to the user's footage (for example `<footage folder>/<name>_rawcut`), never inside this skill folder.
- Read `for_claude/transcript.md`, `takes.md` and the sheet images with your file and image tools. Write `cut.json` into the job folder yourself.
- A 1-hour podcast takes a few minutes to transcribe on Apple Silicon and longer on a CPU-only PC. Run it in the background if your harness allows, and say so.
- On Windows, quote paths with spaces using double quotes.
- Re-running prepare reuses the transcription when the audio and settings haven't changed.

## 5. What each file is
| file | job |
|---|---|
| `engine/rawcut.py` | command line + the double-click wizard |
| `engine/rc_prepare.py` | transcription (whisper.cpp, DTW word timing), lines, take groups, fumble flags, multicam sync, speaker hints, stills and sheets |
| `engine/rc_build.py` | cut.json to frame-exact cut points to MP4 (100 %) and Premiere XML |
| `engine/rc_check.py` | re-transcribes the cut, finds leftovers, makes join sheets |
| `mac/*.command`, `windows/*.bat` | double-click launchers for people without Claude Code |

## 6. Known limits (tell the user when they matter)
- Whisper sometimes smooths over a fumble (it writes the clean sentence). The `untranscribed sound` and `starts mid-sentence` flags, and the check pass, are there to catch it. Listen to doubtful joins.
- Speaker detection with one shared sound for all cameras comes from picture motion plus the stills. It's a hint, not a fact.
- Frame sizes that differ between files are kept at 100 % and cropped or padded to the first file's size, never scaled.
- Variable-frame-rate phone video is conformed to its average frame rate in the MP4. The XML points at the original files.
