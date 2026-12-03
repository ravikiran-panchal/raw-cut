"""raw-cut: raw talking-head or multicam footage -> a tight, engaging cut under a minute.

Commands (same on macOS and Windows):
  rawcut.py doctor                                   check the tools; prints READY
  rawcut.py prepare FILE [FILE ...] --out JOB [--angles] [--lang auto|en|hi|...] [--target 60]
  rawcut.py stills JOB --lines L004,L010,...         extra stills for chosen lines
  rawcut.py build JOB [--cut cut.json] [--no-mp4]    cut.json -> MP4 (100 %) + Premiere XML
  rawcut.py check JOB                                re-listen to the cut, join sheets for Claude

--angles: the files are cameras of the SAME moment (podcast cams). Without it, several files are
          clips/takes from one camera, in the order given.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rc_common import ROOT, VERSION, model_path, read_json, system_name, tool, utf8_console  # noqa: E402


def doctor(model=None):
    ok = True
    print(f"raw-cut {VERSION} on {system_name()}, Python {sys.version.split()[0]}")
    for t in ("ffmpeg", "ffprobe", "whisper-cli"):
        try:
            p = tool(t)
            print(f"  OK  {t}: {p}")
        except SystemExit as e:
            print(f"  MISSING {t}: {e}")
            ok = False
    try:
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
        print("  OK  numpy, Pillow")
    except ImportError as e:
        print(f"  MISSING Python package: {e.name}")
        ok = False
    try:
        print(f"  OK  model: {model_path(model)}")
    except SystemExit as e:
        print(f"  MISSING {e}")
        ok = False
    print("READY" if ok else "NOT READY: see SOP.txt, step 2")
    return ok


# ---------------------------------------------------------------- double-click wizard (launchers call this)
def _paths(text):
    import shlex
    text = text.strip()
    if not text:
        return []
    try:
        parts = shlex.split(text, posix=os.name != "nt")
    except ValueError:
        parts = [text]
    return [p.strip().strip('"').strip("'") for p in parts if p.strip()]


def _open(path):
    if os.environ.get("RAWCUT_NO_OPEN"):
        return
    try:
        if os.name == "nt":
            os.startfile(str(path))
        else:
            subprocess.run(["open", str(path)])
    except Exception:
        pass


def _ask(q, default=""):
    a = input(q + (f" [{default}]" if default else "") + ": ").strip()
    return a or default


def _job(last_file):
    last = last_file.read_text(encoding="utf-8").strip() if last_file.exists() else ""
    j = _paths(_ask("Job folder (drag it here, or press Enter for the last one)", last))
    if not j or not (Path(j[0]) / "job.json").exists():
        raise SystemExit("raw-cut: that folder has no job.json. Run 1 - Prepare first.")
    return Path(j[0])


def wizard(step):
    last_file = ROOT / ".last_job"
    print(f"raw-cut {VERSION}: {step}\n")
    if step == "prepare":
        files = _paths(input("Drag your video file(s) into this window, then press Enter:\n"))
        files = [f for f in files if Path(f).exists()]
        if not files:
            raise SystemExit("raw-cut: no video file found in what was dropped.")
        angles = False
        if len(files) > 1:
            angles = _ask("Are these cameras of the SAME moment, like podcast host and guest cams? (y/n)", "n").lower().startswith("y")
        lang = _ask("Language: auto (one language), en (English or Hinglish), hi, or another code", "auto")
        target = float(_ask("Target length in seconds", "60"))
        first = Path(files[0])
        job = first.parent / f"{first.stem}_rawcut"
        from rc_prepare import prepare
        prepare([str(Path(f).resolve()) for f in files], "angles" if angles else "clips", job, lang, target)
        last_file.write_text(str(job), encoding="utf-8")
        print(f"\nNext: give Claude everything in\n  {job / 'for_claude'}\nthen save Claude's cut.json in\n  {job}")
        _open(job / "for_claude")
    elif step == "stills":
        job = _job(last_file)
        ids = [i.strip() for i in input("Paste the line ids Claude gave you (L004, L010, ...):\n").replace(" ", ",").split(",") if i.strip()]
        from rc_prepare import make_stills
        made = make_stills(read_json(job / "job.json"), job, ids)
        print(f"{len(made)} sheets made. Upload them to Claude.")
        _open(job / "for_claude" / "sheets")
    elif step == "build":
        job = _job(last_file)
        cut = job / "cut.json"
        dl = Path.home() / "Downloads" / "cut.json"
        if dl.exists() and (not cut.exists() or dl.stat().st_mtime > cut.stat().st_mtime):
            if _ask(f"Use the cut.json in your Downloads folder ({dl})? (y/n)", "y").lower().startswith("y"):
                import shutil
                shutil.copy2(dl, cut)
        from rc_build import build
        build(job)
        _open(job / "output")
    elif step == "check":
        job = _job(last_file)
        from rc_check import check
        check(job)
        print("\nUpload the _check.md and the joins_*.jpg sheets from for_claude to Claude.")
        _open(job / "for_claude")
    last_file.write_text(str(job), encoding="utf-8")


def main():
    utf8_console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("doctor")
    d.add_argument("--model")
    p = sub.add_parser("prepare")
    p.add_argument("files", nargs="+")
    p.add_argument("--out", required=True)
    p.add_argument("--angles", action="store_true")
    p.add_argument("--lang", default="auto")
    p.add_argument("--target", type=float, default=60)
    p.add_argument("--model")
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--no-stills", action="store_true")
    p.add_argument("--name")
    s = sub.add_parser("stills")
    s.add_argument("job")
    s.add_argument("--lines", required=True, help="comma-separated line ids, or a file with them")
    b = sub.add_parser("build")
    b.add_argument("job")
    b.add_argument("--cut")
    b.add_argument("--no-mp4", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("job")
    c.add_argument("--model")
    c.add_argument("--lang")
    c.add_argument("--threads", type=int, default=4)
    w = sub.add_parser("wizard")
    w.add_argument("step", choices=["prepare", "stills", "build", "check"])
    a = ap.parse_args()
    if a.cmd == "wizard":
        try:
            wizard(a.step)
        except SystemExit as e:
            if e.code not in (0, None):
                print(f"\n{e}")
        except Exception as e:
            print(f"\nraw-cut stopped: {type(e).__name__}: {e}")
        input("\nPress Enter to close.")
        return

    if a.cmd == "doctor":
        sys.exit(0 if doctor(a.model) else 1)
    if a.cmd == "prepare":
        from rc_prepare import prepare
        missing = [f for f in a.files if not Path(f).exists()]
        if missing:
            raise SystemExit(f"raw-cut: file not found: {missing}")
        if a.angles and len(a.files) < 2:
            raise SystemExit("raw-cut: --angles needs two or more camera files")
        prepare([str(Path(f).resolve()) for f in a.files], "angles" if a.angles else "clips", a.out, a.lang,
                a.target, a.model, a.threads, not a.no_stills, a.name)
    elif a.cmd == "stills":
        from rc_prepare import make_stills
        src = Path(a.lines)
        ids = (src.read_text(encoding="utf-8") if src.exists() else a.lines).replace("\n", ",").split(",")
        ids = [i.strip() for i in ids if i.strip()]
        made = make_stills(read_json(Path(a.job) / "job.json"), a.job, ids)
        print(f"stills done: {len(made)} sheets in {Path(a.job) / 'for_claude' / 'sheets'}")
    elif a.cmd == "build":
        from rc_build import build
        build(a.job, a.cut, a.no_mp4)
    elif a.cmd == "check":
        from rc_check import check
        check(a.job, a.model, a.lang, a.threads)


if __name__ == "__main__":
    main()
