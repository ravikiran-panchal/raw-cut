"""check: listen to the finished cut again and look at every join.

- Duration against the target.
- A fresh transcription of the cut: any 3-word phrase said twice within 10 s (a fumble that slipped through),
  fillers, and words heard that the plan did not have (leftovers).
- A join sheet: the last frame before and the first frame after every cut, so Claude can judge whether the face
  and expression flow (eyes, blink, mouth mid-word, head jump) and swap a take if a join is bad.
"""
import difflib
import re
from pathlib import Path

from rc_common import VERSION, audio_mono, model_path, probe, read_json, tc
from rc_prepare import FILLERS, drop_hallucinations, grab, sheet, transcribe


def latest(out_dir):
    pj = sorted(Path(out_dir).glob("*.pieces.json"))
    if not pj:
        raise SystemExit("raw-cut: nothing built yet. Run build first.")
    return pj[-1]


def check(job_dir, model=None, lang=None, threads=4):
    job_dir = Path(job_dir)
    job = read_json(job_dir / "job.json")
    out_dir = job_dir / "output"
    pj = latest(out_dir)
    data = read_json(pj)
    stem, fps, pieces = data["stem"], data["fps"], data["pieces"]
    mp4 = out_dir / f"{stem}.mp4"
    if not mp4.exists():
        raise SystemExit(f"raw-cut: {mp4} is missing (built with --no-mp4?). Build the MP4 first.")
    info = probe(mp4)
    rep = [f"# Check: {stem}", "", f"raw-cut {VERSION} · `{mp4.name}` · {info['width']}x{info['height']} @ {info['fps']} fps · "
           f"**{info['duration_s']:.2f} s**", ""]
    problems = 0
    if info["duration_s"] > job["target_s"]:
        rep.append(f"- FAIL duration: {info['duration_s']:.1f} s is over the {job['target_s']} s target")
        problems += 1
    else:
        rep.append(f"- OK duration: under {job['target_s']} s")
    src0 = job["sources"][pieces[0]["vkey"]]
    if (info["width"], info["height"]) != (data["width"], data["height"]):
        rep.append("- FAIL frame size changed")
        problems += 1
    else:
        rep.append(f"- OK frame size {info['width']}x{info['height']} (100 %, same as the source {src0['width']}x{src0['height']})")
    # fresh transcription of the cut
    work = job_dir / "work"
    wav = work / f"{stem}_check.wav"
    pcm = audio_mono(mp4, 16000, out_wav=wav)
    lg = lang or (job["language"].split("(")[-1].rstrip(")") if job["language"].startswith("auto") else job["language"])
    words, _ = transcribe(wav, lg or "auto", model_path(model), work / f"{stem}_check", threads)
    words = drop_hallucinations(words, pcm)
    heard = [re.sub(r"[^\wऀ-ॿ]", "", w["w"].lower()) for w in words]
    planned_all = [re.sub(r"[^\w\u0900-\u097F]", "", t.lower()) for p in pieces for t in p["text"].replace("-", " ").split()]
    planned_all = [t for t in planned_all if t]
    def tri_count(seq):
        c = {}
        for i in range(len(seq) - 2):
            c[tuple(seq[i:i + 3])] = c.get(tuple(seq[i:i + 3]), 0) + 1
        return c
    plan_tri = tri_count(planned_all)
    heard_flat = [h for w in words for h in re.sub(r"[^\w\u0900-\u097F ]", "", w["w"].lower().replace("-", " ")).split()]
    heard_tri = tri_count(heard_flat)
    reps = []                                   # a phrase heard more often than the plan says it: a leftover take
    for tri, n in heard_tri.items():
        if n > plan_tri.get(tri, 0) and n >= 2:
            reps.append(f"\"{' '.join(tri)}\" heard {n}x, planned {plan_tri.get(tri, 0)}x")
    if reps:
        problems += len(reps)
        rep.append("- CHECK repeated phrases (fumble or a retake left in?): " + "; ".join(reps[:10]))
    else:
        rep.append("- OK no phrase heard more often than planned")
    fill = [f"{w['w']} at {tc(w['start'])}" for w, h in zip(words, heard) if h in FILLERS]
    rep.append(("- CHECK fillers heard: " + ", ".join(fill[:12])) if fill else "- OK no fillers heard")
    planned = [re.sub(r"[^\wऀ-ॿ]", "", t.lower()) for p in pieces for t in p["text"].split()]
    planned = [t for t in planned if t]
    heard_c = [h for h in heard if h]
    sm = difflib.SequenceMatcher(None, planned, heard_c, autojunk=False)
    extra = []
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        if op in ("insert", "replace") and b1 - b0 >= 2:
            extra.append(" ".join(heard_c[b0:b1]))
    rep.append(f"- Text match to the plan: {sm.ratio():.0%}" + (" (re-transcription differs a little on every pass; read the extras)" if sm.ratio() < 0.95 else ""))
    if extra:
        rep.append("- CHECK heard but not planned: " + " | ".join(extra[:10]))
    # join sheet
    rows = []
    t = 0.0
    portrait = info["height"] > info["width"]
    w = 200 if portrait else 340
    sheets_dir = job_dir / "for_claude" / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for n in range(len(pieces) - 1):
        t += (pieces[n]["out_f"] - pieces[n]["in_f"]) / fps
        a, b = pieces[n], pieces[n + 1]
        label = (f"cut {n + 1} at {tc(t)}: \"...{' '.join(a['text'].split()[-5:])}\" -> \"{' '.join(b['text'].split()[:5])}...\" "
                 f"({a['vkey']} -> {b['vkey']})")
        rows.append({"label": label, "frames": [("last frame before", grab(mp4, t - 1.0 / fps, w)),
                                                ("first frame after", grab(mp4, t + 0.5 / fps, w))]})
    for k in range(0, len(rows), 8):
        out = sheets_dir / f"joins_{stem}_{k // 8 + 1:02d}.jpg"
        sheet(rows[k:k + 8], out, f"{stem}: every join. Eyes, blink, mouth mid-word, head jump, expression flow?", w)
        made.append(out.name)
    rep += ["", f"Join sheets for Claude: {', '.join(made) if made else 'none (one clip only)'}",
            "", f"Heard in the cut: {' '.join(w['w'] for w in words)}"]
    out_md = out_dir / f"{stem}_check.md"
    out_md.write_text("\n".join(rep) + "\n", encoding="utf-8")
    (job_dir / "for_claude" / f"{stem}_check.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep[:12]))
    print(f"check done: {problems} item(s) to look at -> {out_md}")
    return problems
