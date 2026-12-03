"""prepare: raw footage -> word-timed transcript, lines, take groups, fumble flags, speaker hints, stills.

Two kinds of input:
  clips  : one file, or several files from the same camera recorded one after another (takes, parts)
  angles : several cameras that recorded the SAME moment (podcast host cam + guest cam). They are
           synced by their audio, and the speaker of each line is estimated from which camera's mic
           is louder; when every camera has the same sound, the stills decide (see SKILL.md).
"""
import difflib
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

from rc_common import (VERSION, audio_mono, envelope_db, level_db, model_path, probe, read_json, run, tc, tool,
                       write_json)

SR = 16000
STEP = 0.01
FILLERS = {"um", "umm", "uh", "uhh", "uhm", "hmm", "hm", "erm", "er", "ah", "aa", "mm", "mmm"}
PROMPT_EN = "Umm, so, uh, I- I was, like, saying... Okay, let me say that again. Um, the the thing is,"
CONTRAST = {"but", "actually", "not", "don't", "doesn't", "didn't", "never", "only", "instead", "however", "yet",
            "nobody", "everyone", "everybody", "most", "always", "wrong", "secret", "truth", "crazy", "mistake",
            "stop", "worst", "best", "real", "really", "turns", "except", "without",
            "lekin", "par", "nahi", "nahin", "sirf", "kabhi", "sab", "koi", "galat", "sach"}
YOU = {"you", "your", "you're", "yourself", "aap", "aapko", "aapka", "tum", "tumhe"}
NUM = re.compile(r"^(\$?\d[\d,.]*%?|\d+(st|nd|rd|th)|one|two|three|four|five|six|seven|eight|nine|ten|hundred|"
                 r"thousand|million|billion|crore|lakh|lakhs|percent|first|second|third|number)$", re.I)
ROOM = re.compile(r"laugh|applause|cheer|clap", re.I)
SENT_END = re.compile(r"[.?!।॥]['\")\]]*$")      # . ? ! and the Devanagari danda


# ---------------------------------------------------------------- transcription
def dtw_preset(model):
    """whisper.cpp needs the model family for DTW word timing."""
    n = Path(model).name.lower()
    for key, preset in (("large-v3-turbo", "large.v3.turbo"), ("large-v3", "large.v3"), ("large-v2", "large.v2"),
                        ("large-v1", "large.v1"), ("medium.en", "medium.en"), ("medium", "medium"),
                        ("small.en", "small.en"), ("small", "small"), ("base.en", "base.en"), ("base", "base"),
                        ("tiny.en", "tiny.en"), ("tiny", "tiny")):
        if key in n:
            return preset
    return None


def transcribe(wav, lang, model, out_base, threads=4):
    """Word-timed transcript. DTW token timing (flash attention off) puts each word on its real onset;
    plain Whisper timestamps drift by up to a second, which would put cuts in the wrong place."""
    cmd = [tool("whisper-cli"), "-m", model, "-f", str(wav), "-l", lang, "-ojf", "-of", str(out_base),
           "-np", "-t", str(threads)]
    preset = dtw_preset(model)
    if preset:
        cmd += ["-nfa", "--dtw", preset]
    if lang in ("en", "auto"):
        cmd += ["--prompt", PROMPT_EN]
    sig = Path(str(out_base) + ".sig")
    js = Path(str(out_base) + ".json")
    key = " ".join(cmd[1:]) + f" | {Path(wav).stat().st_size}"
    if not (js.exists() and sig.exists() and sig.read_text(encoding="utf-8") == key):
        run(cmd)
        sig.write_text(key, encoding="utf-8")
    data = read_json(js)
    words = []
    for seg in data.get("transcription", []):
        seg_end = seg["offsets"]["to"] / 1000.0
        toks = [t for t in seg.get("tokens", []) if not t.get("text", "").startswith("[_")]
        for k, t in enumerate(toks):
            txt = t.get("text", "")
            dtw = t.get("t_dtw", -1)
            at = dtw / 100.0 if (preset and dtw is not None and dtw >= 0) else t["offsets"]["from"] / 1000.0
            nxt = None
            if k + 1 < len(toks):
                d2 = toks[k + 1].get("t_dtw", -1)
                nxt = d2 / 100.0 if (preset and d2 is not None and d2 >= 0) else toks[k + 1]["offsets"]["from"] / 1000.0
            starts_word = txt.startswith(" ") or not words or words[-1].get("_seg") is not seg
            if not starts_word or re.fullmatch(r"[^\w\u0900-\u097F]+", txt.strip() or "."):
                if words and words[-1].get("_seg") is seg:
                    words[-1]["w"] += txt.strip()
                    words[-1]["_ps"].append(t["p"])
                    if nxt is not None and re.fullmatch(r"[^\w\u0900-\u097F]+", txt.strip() or "."):
                        pass
                    else:
                        words[-1]["_end"] = nxt
                    continue
                if not txt.strip() or re.fullmatch(r"[^\w\u0900-\u097F]+", txt.strip()):
                    continue
            words.append({"w": txt.strip(), "start": at, "_end": nxt, "_ps": [t["p"]], "_seg": seg, "_segend": seg_end})
    out = []
    for n, w in enumerate(words):
        end = w["_end"]
        if end is None or end <= w["start"]:
            end = min(w["_segend"], w["start"] + 0.6) if w["_segend"] > w["start"] else w["start"] + 0.3
        end = min(end, w["start"] + 1.2)
        if n + 1 < len(words):
            end = min(end, max(w["start"] + 0.05, words[n + 1]["start"]))
        out.append({"w": w["w"], "start": round(w["start"], 3), "end": round(max(end, w["start"] + 0.05), 3),
                    "p": round(float(np.mean(w["_ps"])), 3)})
    detected = (data.get("result") or {}).get("language", lang)
    return [w for w in out if w["w"]], detected


def split_room(words):
    """[Laughter], (applause) and the like are the room, not speech: keep their times as hook material."""
    keep, room = [], []
    for w in words:
        if re.match(r"^[\[\(*].*[\]\)*][.,]?$", w["w"]) or (ROOM.search(w["w"]) and w["w"][:1] in "[(*"):
            if ROOM.search(w["w"]):
                room.append((w["start"], w["end"]))
            continue
        keep.append(w)
    return keep, room


def drop_hallucinations(words, pcm):
    """Whisper invents words on silence and room tone ("um", "thank you", "I don't know if you can hear me").
    Drop a word that is far quieter than the speech in the file, or one 'word' stretched over seconds."""
    if not words or len(pcm) == 0:
        return words
    env = envelope_db(pcm, SR, STEP)
    loud = float(np.percentile(env, 97))
    collapsed = set()                       # 4+ words squeezed into almost no time: a repeated hallucination
    k = 0
    while k < len(words):
        j = k
        while j + 1 < len(words) and words[j + 1]["start"] - words[k]["start"] < 0.12:
            j += 1
        if j - k + 1 >= 4:
            collapsed.update(range(k, j + 1))
        k = j + 1
    words = [w for n, w in enumerate(words) if n not in collapsed]
    keep = []
    for w in words:
        if w["end"] - w["start"] > 2.5 and len(norm_words(w["w"])) <= 1:
            continue
        a, b = max(0, int((w["start"] - 0.3) / STEP)), int((w["end"] + 0.3) / STEP) + 1
        peak = float(env[a:b].max()) if b > a and a < len(env) else -120.0   # word timings are loose: judge a window
        if peak < -50 or peak < loud - 30:
            continue
        keep.append(w)
    return keep


def norm_words(text):
    return [w for w in re.sub(r"[^\w\sऀ-ॿ]", " ", text.lower()).split() if w not in FILLERS]


# ---------------------------------------------------------------- lines
def make_lines(words, src):
    lines, cur = [], []

    def close():
        if cur:
            lines.append(cur[:])
            cur.clear()

    for i, w in enumerate(words):
        if cur and w["start"] - cur[-1]["end"] > 0.8:
            close()
        cur.append({**w, "i": i})
        if SENT_END.search(w["w"]):
            close()
        elif len(cur) >= 28 and (w["w"].endswith(",") or (i + 1 < len(words) and words[i + 1]["start"] - w["end"] > 0.35)):
            close()
    close()
    out = []
    for ln in lines:
        out.append({"src": src, "start": ln[0]["start"], "end": ln[-1]["end"], "w0": ln[0]["i"], "w1": ln[-1]["i"],
                    "text": " ".join(x["w"] for x in ln), "p_min": min(x["p"] for x in ln)})
    return out


def hidden_speech(pcm, words):
    """Stretches that sound like speech but have no transcribed word: often a fumble Whisper skipped."""
    env = envelope_db(pcm, SR, STEP)
    if not words:
        return []
    floor = float(np.percentile(env, 10))
    speech = float(np.median([level_db(pcm[int(w["start"] * SR):int(w["end"] * SR)]) for w in words]))
    thr = floor + 0.6 * (speech - floor)
    covered = np.zeros(len(env), bool)
    for w in words:
        covered[max(0, int(w["start"] / STEP) - 10):int(w["end"] / STEP) + 10] = True
    loud = (env > thr) & ~covered
    out, k = [], 0
    while k < len(loud):
        if loud[k]:
            j = k
            while j < len(loud) and loud[j]:
                j += 1
            if (j - k) * STEP >= 0.4:
                out.append((k * STEP, j * STEP))
            k = j
        else:
            k += 1
    return out


def hook_marks(ln, ws, room):
    toks = [w["w"] for w in ws]
    low = [re.sub(r"[^\w'$%.\u0900-\u097F]", "", t).lower().rstrip(".") for t in toks]
    m = ""
    if any(t in CONTRAST for t in low):
        m += "C"
    if any(NUM.match(t or "") for t in low):
        m += "N"
    if any(t[:1].isupper() for t in toks[1:] if t.lower().strip(",.") not in {"i", "i'm", "i've", "i'll", "i'd"}):
        m += "@"
    if any(t in YOU for t in low):
        m += "Y"
    if toks and toks[-1].endswith("?"):
        m += "?"
    if any(ln["start"] - 0.3 <= a <= ln["end"] + 2.0 for a, b in room):
        m += "R"
    return m


def flag_lines(lines, words_by_src, hidden_by_src, room_by_src=None):
    for n, ln in enumerate(lines):
        ln["_prev_text"] = lines[n - 1]["text"] if n and lines[n - 1]["src"] == ln["src"] else ""
        ws = words_by_src[ln["src"]][ln["w0"]:ln["w1"] + 1]
        toks = [re.sub(r"[^\wऀ-ॿ-]", "", w["w"].lower()) for w in ws]
        flags = []
        rep = [toks[k] for k in range(1, len(toks)) if toks[k] and toks[k] == toks[k - 1]]
        if rep:
            flags.append("repeat: " + ", ".join(sorted(set(rep))))
        fill = [t for t in toks if t in FILLERS]
        if fill:
            flags.append(f"filler x{len(fill)}")
        if any(w["w"].rstrip(",.").endswith("-") for w in ws):
            flags.append("broken word")
        low = [w["w"] for w in ws if w["p"] < 0.4]
        if low:
            flags.append("unsure: " + " ".join(low[:5]))
        first = ws[0]["w"] if ws else ""
        prev = ln.get("_prev_text", "")
        if first[:1].islower() and re.match(r"[a-z]", first) and (not prev or SENT_END.search(prev)) and len(ws) > 2:
            flags.append("starts mid-sentence (words missing before it?)")
        for a, b in hidden_by_src.get(ln["src"], []):
            if ln["start"] - 0.6 <= a <= ln["end"] + 0.3:
                flags.append(f"untranscribed sound {b - a:.1f}s at {tc(a)}")
        ln["flags"] = flags
        ln["hook"] = hook_marks(ln, ws, (room_by_src or {}).get(ln["src"], []))
        ln.pop("_prev_text", None)


# ---------------------------------------------------------------- take groups
def take_groups(lines, clips_mode):
    n = len(lines)
    parent = list(range(n))
    why = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    toks = [norm_words(l["text"]) for l in lines]
    for i in range(n):
        a = toks[i]
        if len(a) < 2:
            continue
        for j in range(i + 1, min(n, i + 40)):
            if not clips_mode and lines[j]["start"] - lines[i]["end"] > 180:
                break
            b = toks[j]
            if len(b) < 2:
                continue
            sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
            r = sm.ratio()
            kind = None
            short = min(len(a), len(b)) < 6
            if r >= (0.85 if short else 0.78) and len(a) >= 3:
                kind = "retake"
            else:
                m = sm.find_longest_match(0, len(a), 0, len(b))
                if len(a) <= len(b) and m.a == 0 and m.b == 0 and m.size >= max(2, int(0.6 * len(a))) \
                        and lines[j]["start"] - lines[i]["end"] < 20:
                    kind = "false start"
                elif len(a) <= len(b) and m.size >= max(4, int(0.75 * len(a))):
                    kind = "partial retake"
            if kind:
                parent[find(i)] = find(j)
                why[(i, j)] = kind
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    out = []
    for members in groups.values():
        if len(members) < 2:
            continue
        gid = f"G{len(out) + 1:02d}"
        for m in members:
            lines[m]["group"] = gid
        kinds = sorted({k for (i, j), k in why.items() if i in members and j in members})
        out.append({"id": gid, "lines": [lines[m]["id"] for m in members], "kind": ", ".join(kinds)})
    return out


# ---------------------------------------------------------------- multicam sync
def sync_offset(ref, other):
    """Seconds to add to a reference time to get the same moment in `other`, and a confidence 0-1."""
    def env(x):
        e = envelope_db(x, SR, STEP)
        e = np.clip(e - np.percentile(e, 20), 0, None)
        return (e - e.mean()) / (e.std() + 1e-9)
    a, b = env(ref), env(other)
    nfft = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.fft.rfft(a, nfft) * np.conj(np.fft.rfft(b, nfft)), nfft)
    c = np.concatenate([c[-(len(b) - 1):], c[:len(a)]])                  # lags -(len b - 1) .. len a - 1
    lags = np.arange(-(len(b) - 1), len(a))
    k = int(np.argmax(c))
    peak = c[k]
    mask = np.abs(lags - lags[k]) > 100
    second = c[mask].max() if mask.any() else 0
    conf = float(max(0.0, min(1.0, 1 - second / (peak + 1e-9)))) if peak > 0 else 0.0
    coarse = -lags[k] * STEP
    # refine to the sample on a loud 20 s window
    t0 = max(0.0, -coarse) + 1.0
    seg_a = ref[int(t0 * SR):int((t0 + 20) * SR)]
    s_b = int((t0 + coarse) * SR)
    pad = int(0.03 * SR)
    seg_b = other[max(0, s_b - pad):s_b + len(seg_a) + pad]
    if len(seg_a) > SR and len(seg_b) > len(seg_a):
        cc = np.correlate(seg_b.astype(np.float64), seg_a.astype(np.float64), mode="valid")
        fine = (int(np.argmax(cc)) - (s_b - max(0, s_b - pad))) / SR
        coarse += fine
    return round(coarse, 4), round(conf, 3)


def shift(pcm, offset_s, length):
    """Audio of an angle laid on the reference timeline (zeros where it didn't record)."""
    out = np.zeros(length, np.float32)
    s = int(round(offset_s * SR))
    a0, b0 = max(0, -s), max(0, s)
    n = min(length - a0, len(pcm) - b0)
    if n > 0:
        out[a0:a0 + n] = pcm[b0:b0 + n]
    return out


def motion(path, t0, t1):
    """How much the picture moves during a line (mouth, head, hands): mean frame difference on a tiny
    grey copy. The person talking usually moves more than the one listening."""
    dur = max(0.4, t1 - t0)
    cmd = [tool("ffmpeg"), "-v", "error", "-ss", f"{max(0.0, t0):.3f}", "-t", f"{dur:.3f}", "-i", str(path),
           "-vf", "fps=6,scale=48:85,format=gray", "-f", "rawvideo", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or len(r.stdout) < 2 * 48 * 85:
        return 0.0
    fr = np.frombuffer(r.stdout[:len(r.stdout) // (48 * 85) * 48 * 85], np.uint8).reshape(-1, 85, 48).astype(np.float32)
    return float(np.mean(np.abs(np.diff(fr, axis=0))))


# ---------------------------------------------------------------- stills
def grab(path, t, width):
    cmd = [tool("ffmpeg"), "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(path), "-frames:v", "1",
           "-vf", f"scale={width}:-2", "-q:v", "4", "-f", "image2pipe", "-vcodec", "mjpeg", "-"]
    r = subprocess.run(cmd, capture_output=True)
    return r.stdout if r.returncode == 0 and r.stdout else None


def sheet(rows, out, title, thumb_w):
    """rows: [{label: str, frames: [(caption, jpeg bytes|None)]}] -> one labelled JPG."""
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.load_default(size=15)
        small = ImageFont.load_default(size=13)
    except TypeError:
        font = small = ImageFont.load_default()
    thumbs = []
    th = 0
    for r in rows:
        ims = []
        for cap, b in r["frames"]:
            im = Image.open(BytesIO(b)).convert("RGB") if b else Image.new("RGB", (thumb_w, int(thumb_w * 0.5625)), (40, 40, 40))
            ims.append((cap, im))
            th = max(th, im.height)
        thumbs.append(ims)
    label_w = 380
    cols = max(len(r["frames"]) for r in rows)
    W = label_w + cols * (thumb_w + 8) + 8
    row_h = th + 26
    H = 40 + len(rows) * (row_h + 10)
    img = Image.new("RGB", (W, H), (18, 18, 18))
    d = ImageDraw.Draw(img)
    d.text((10, 10), title, fill=(255, 220, 120), font=font)
    y = 40
    for r, ims in zip(rows, thumbs):
        lines, cur = [], ""
        for word in r["label"].split(" "):
            if len(cur) + len(word) + 1 > 44:
                lines.append(cur)
                cur = word
            else:
                cur = (cur + " " + word).strip()
        lines.append(cur)
        for k, t in enumerate(lines[: max(1, row_h // 17)]):
            d.text((10, y + 4 + k * 17), t, fill=(235, 235, 235) if k else (120, 200, 255), font=small)
        x = label_w
        for cap, im in ims:
            img.paste(im, (x, y))
            d.rectangle([x, y + im.height, x + thumb_w, y + im.height + 22], fill=(0, 0, 0))
            d.text((x + 4, y + im.height + 4), cap, fill=(255, 255, 255), font=small)
            x += thumb_w + 8
        y += row_h + 10
    img.save(out, quality=72)


def line_frames(job, ln, angles_only=None):
    """(caption, jpeg) for the start, middle and end of a line, for every angle (or the clip)."""
    frames = []
    srcs = job["sources"]
    portrait = any(s.get("height", 0) > s.get("width", 1) for s in srcs.values())
    n_ang = len(srcs) if job["mode"] == "angles" else 1
    w = (150 if portrait else 240) if n_ang > 1 else (170 if portrait else 300)
    points = [("start", ln["start"] + 0.12), ("mid", (ln["start"] + ln["end"]) / 2), ("end", ln["end"] - 0.12)]
    if job["mode"] == "angles":
        for key, s in srcs.items():
            if angles_only and key not in angles_only:
                continue
            for cap, t in points:
                frames.append((f"{key} {cap}", grab(s["path"], t + s["offset_s"], w)))
    else:
        s = srcs[ln["src"]]
        for cap, t in points:
            frames.append((f"{cap} {tc(t)}", grab(s["path"], t, w)))
    return frames, w


def make_stills(job, job_dir, line_ids=None):
    sheets_dir = Path(job_dir) / "for_claude" / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    by_id = {l["id"]: l for l in job["lines"]}
    made = []

    def label(l):
        sp = f" · speaker {l['speaker']}" if l.get("speaker") else ""
        fl = (" · " + "; ".join(l["flags"])) if l.get("flags") else ""
        return f"{l['id']} {l['src']} {tc(l['start'])}{sp}{fl} | {l['text']}"

    if line_ids is None:                                     # default: every take group, then every line
        for g in job["groups"]:
            rows = []
            for lid in g["lines"]:
                fr, w = line_frames(job, by_id[lid])
                rows.append({"label": label(by_id[lid]), "frames": fr})
            out = sheets_dir / f"takes_{g['id']}.jpg"
            sheet(rows, out, f"Take group {g['id']} ({g['kind']}): which take? words + face + flow into the next cut", w)
            made.append(out.name)
        ids = [l["id"] for l in job["lines"]] if len(job["lines"]) <= 160 else []
        if not ids:
            print(f"  {len(job['lines'])} lines: too many for stills of every line. Pick candidates, then run "
                  f"'rawcut stills' with their ids (SKILL.md step 4).")
    else:
        ids = line_ids
    batch = 6
    for k in range(0, len(ids), batch):
        part = [by_id[i] for i in ids[k:k + batch] if i in by_id]
        rows = []
        for l in part:
            fr, w = line_frames(job, l)
            rows.append({"label": label(l), "frames": fr})
        if rows:
            out = sheets_dir / f"lines_{part[0]['id']}-{part[-1]['id']}.jpg"
            sheet(rows, out, f"Lines {part[0]['id']} to {part[-1]['id']}", w)
            made.append(out.name)
    return made


# ---------------------------------------------------------------- reports for Claude
def write_reports(job, job_dir):
    fc = Path(job_dir) / "for_claude"
    fc.mkdir(parents=True, exist_ok=True)
    md = [f"# raw-cut transcript: {job['name']}", "",
          f"raw-cut {VERSION} · mode **{job['mode']}** · language {job['language']} · target under {job['target_s']} s", ""]
    md.append("## Sources")
    for k, s in job["sources"].items():
        extra = f" · offset {s['offset_s']:+.3f} s (sync confidence {s['sync_conf']})" if job["mode"] == "angles" else ""
        md.append(f"- **{k}**: `{Path(s['path']).name}` · {s.get('width')}x{s.get('height')} @ {s.get('fps')} fps · "
                  f"{s['duration_s']:.1f} s{extra}")
    if job["mode"] == "angles":
        md += ["", f"Mics: {job['mic_note']}"]
    nw = sum(len(v) for v in job["words"].values())
    talk = sum(l["end"] - l["start"] for l in job["lines"]) or 1
    md += ["", f"Pace: {nw} words in {talk:.0f} s of speech = **{nw / talk:.2f} words/s** "
               f"(a {job['target_s']:.0f} s cut holds about {int(nw / talk * job['target_s'] * 0.92)} words).",
           "", "## Lines",
           "Hook = raw material for hooks: C contrast · N number/rank/money · @ name · Y you/your · ? question · "
           "R room reaction (laugh, applause) right after. Flags = things to check (fumbles). Both only point; you decide. "
           "Group = the same line said more than once.", "",
           "| Line | Time | Src | Speaker | Group | Hook | Text | Flags |", "|---|---|---|---|---|---|---|---|"]
    for l in job["lines"]:
        md.append(f"| {l['id']} | {tc(l['start'])}-{tc(l['end'])} | {l['src']} | {l.get('speaker', '')} | "
                  f"{l.get('group', '')} | {l.get('hook', '')} | {l['text'].replace('|', '/')} | {'; '.join(l.get('flags', []))} |")
    if job.get("room"):
        md += ["", "Room reactions: " + "; ".join(f"{k} {tc(a)}" for k, v in job["room"].items() for a, b in v)]
    (fc / "transcript.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    tk = ["# Take groups", "", "Each group is one line said more than once (retake, false start, partial retake).",
          "Do NOT default to the last take: pick on words AND face (stills in sheets/takes_Gxx.jpg) AND how it flows "
          "into the next kept line.", ""]
    by_id = {l["id"]: l for l in job["lines"]}
    for g in job["groups"]:
        tk.append(f"## {g['id']} ({g['kind']})")
        for lid in g["lines"]:
            l = by_id[lid]
            tk.append(f"- **{lid}** {l['src']} {tc(l['start'])} · {l['text']}" + (f"  _({'; '.join(l['flags'])})_" if l.get("flags") else ""))
        tk.append("")
    if not job["groups"]:
        tk.append("No repeated lines found. Fumbles may still be inside lines: read the flags.")
    (fc / "takes.md").write_text("\n".join(tk) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- main
def prepare(files, mode, out_dir, lang="auto", target=60, model=None, threads=4, stills=True, name=None):
    out_dir = Path(out_dir)
    work = out_dir / "work"
    work.mkdir(parents=True, exist_ok=True)
    model = model_path(model)
    infos = [probe(f) for f in files]
    for f, inf in zip(files, infos):
        if not inf["has_audio"]:
            raise SystemExit(f"raw-cut: {f} has no audio: the cut is made from speech, so every file needs sound.")
    job = {"raw_cut": VERSION, "name": name or Path(files[0]).stem, "mode": mode, "target_s": target,
           "language": lang, "sources": {}, "words": {}, "lines": [], "groups": []}
    all_lines, hidden, room = [], {}, {}
    if mode == "angles":
        keys = [chr(65 + k) for k in range(len(files))]
        pcms = [audio_mono(f, SR) for f in files]
        length = len(pcms[0])
        aligned = []
        for key, f, inf, pcm in zip(keys, files, infos, pcms):
            off, conf = (0.0, 1.0) if key == "A" else sync_offset(pcms[0], pcm)
            job["sources"][key] = {**inf, "offset_s": off, "sync_conf": conf}
            aligned.append(shift(pcm, off, length))
            print(f"  angle {key}: {Path(f).name} offset {off:+.3f}s (confidence {conf})")
            if key != "A" and conf < 0.3:
                print(f"  WARNING: angle {key} synced with low confidence: check the sync in Premiere.")
        mix = np.sum([a / (np.max(np.abs(a)) + 1e-9) for a in aligned], axis=0) / len(aligned)
        wav = work / "timeline_mix.wav"
        import wave
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
        print("  transcribing the synced mix ...")
        words, detected = transcribe(wav, lang, model, work / "timeline", threads)
        words, room["T"] = split_room(drop_hallucinations(words, mix))
        job["words"]["T"] = words
        lines = make_lines(words, "T")
        hidden["T"] = hidden_speech(mix, words)
        # speaker hint: whose mic is relatively loudest on the line
        meds = []
        for a in aligned:
            meds.append(np.median([level_db(a[int(w["start"] * SR):int(w["end"] * SR)]) for w in words]) if words else -60)
        spread_lines = 0
        for ln in lines:
            rel = [level_db(a[int(ln["start"] * SR):int(ln["end"] * SR)]) - m for a, m in zip(aligned, meds)]
            order = np.argsort(rel)[::-1]
            gap = rel[order[0]] - rel[order[1]] if len(rel) > 1 else 0
            if gap >= 4:
                ln["speaker"] = keys[order[0]]
                spread_lines += 1
            else:
                ln["speaker"] = "?"
        share = spread_lines / max(1, len(lines))
        if share < 0.3:                                      # one shared sound: use picture motion as the hint
            for ln in lines:
                mv = [motion(job["sources"][k]["path"], ln["start"] + job["sources"][k]["offset_s"],
                             ln["end"] + job["sources"][k]["offset_s"]) for k in keys]
                order = np.argsort(mv)[::-1]
                if len(mv) > 1 and mv[order[0]] > 1.4 * max(mv[order[1]], 0.05):
                    ln["speaker"] = keys[order[0]] + " (motion)"
                else:
                    ln["speaker"] = "?"
        job["mic_note"] = (f"each camera's mic favours its own speaker on {share:.0%} of lines: Speaker column is from "
                           f"the mics; '?' = decide from the stills" if share >= 0.3 else
                           "the cameras carry the same sound, so the Speaker column is a hint from picture motion "
                           "('(motion)'): confirm it on the stills (mouth open, face animated) and the transcript "
                           "(question vs answer); '?' = decide from the stills")
        all_lines = lines
    else:
        for k, (f, inf) in enumerate(zip(files, infos)):
            key = f"C{k + 1:02d}" if len(files) > 1 else "A"
            job["sources"][key] = inf
            wav = work / f"{key}.wav"
            pcm = audio_mono(f, SR, out_wav=wav)
            print(f"  transcribing {key}: {Path(f).name} ({inf['duration_s']:.1f}s) ...")
            words, detected = transcribe(wav, lang, model, work / key, threads)
            words, room[key] = split_room(drop_hallucinations(words, pcm))
            job["words"][key] = words
            if not words:
                print(f"  {key}: no speech found (B-roll or silence?)")
            all_lines += make_lines(words, key)
            hidden[key] = hidden_speech(pcm, words)
    if lang == "auto":
        job["language"] = f"auto ({detected})"
    for n, ln in enumerate(all_lines, 1):
        ln["id"] = f"L{n:03d}"
    job["lines"] = all_lines
    flag_lines(all_lines, job["words"], hidden, room)
    job["room"] = {k: v for k, v in room.items() if v}
    job["groups"] = take_groups(all_lines, mode == "clips")
    write_json(job, out_dir / "job.json")
    write_reports(job, out_dir)
    print(f"  {len(all_lines)} lines, {len(job['groups'])} take groups, "
          f"{sum(1 for l in all_lines if l['flags'])} lines with flags")
    if stills:
        print("  making stills ...")
        made = make_stills(job, out_dir)
        print(f"  {len(made)} sheets")
    (out_dir / "for_claude" / "NEXT.txt").write_text(
        "Give Claude everything in this for_claude folder (transcript.md, takes.md and the sheets).\n"
        "Claude replies with a cut.json. Save it in the job folder (next to job.json), then run Build.\n",
        encoding="utf-8")
    print(f"prepare done -> {out_dir}")
    return job
