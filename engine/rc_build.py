"""build: cut.json (written by Claude) -> exact cut points -> MP4 at 100 % + Premiere XML.

cut.json
{
  "title": "seed-cycling-60s",
  "audio": "A",                  # angles only: the angle whose sound is used, or "mix" (all mics summed)
  "tighten_pauses": true,        # pauses longer than max_pause_s inside a kept line are cut out
  "max_pause_s": 0.45,
  "clips": [                     # timeline order = story order
    {"lines": ["L012"], "why": "hook: ...", "cam": "B",
     "from": "first words to keep", "to": "last words to keep",
     "cut_words": ["uh", "I I"],  # words removed from inside the clip (fumbles), first match each
     "tail_s": 0.8}               # keep this much after the last word (a laugh or reaction), never into the next word
  ]
}
Cut points: in = just before the first word, back to where the voice is quiet (40-150 ms);
out = after the last word, once it has decayed (25 dB under the speech level, at most 350 ms),
never into the next word. Nothing is ever cut on a transcript gap alone: the audio level decides.
"""
import math
import re
import subprocess
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

import numpy as np

from rc_common import VERSION, IS_WIN, audio_mono, level_db, read_json, read_wav, run, tc, tool, write_json

SR = 16000
STEP = 0.01
DECAY_DB = 25
IN_MIN, IN_MAX, OUT_MAX = 0.04, 0.15, 0.35


def toks(s):
    return [t for t in re.sub(r"[^\w\sऀ-ॿ]", " ", s.lower()).split()]


def find_seq(words, lo, hi, anchor, last=False):
    """Word-index range of `anchor` (a few words) inside words[lo..hi]. Compares token by token, so
    "pop-up" matches "pop up" and punctuation never matters."""
    a = toks(anchor)
    if not a:
        return None
    flat = [(t, i) for i in range(lo, hi + 1) for t in toks(words[i]["w"])]
    hits = []
    for k in range(len(flat) - len(a) + 1):
        if [t for t, _ in flat[k:k + len(a)]] == a:
            hits.append((flat[k][1], flat[k + len(a) - 1][1]))
    if not hits:
        return None
    return hits[-1] if last else hits[0]


class Audio:
    def __init__(self, job, job_dir):
        self.job, self.dir, self.cache = job, Path(job_dir), {}

    def pcm(self, src):
        if src not in self.cache:
            wav = self.dir / "work" / ("timeline_mix.wav" if src == "T" else f"{src}.wav")
            if wav.exists():
                x = read_wav(wav)
            else:
                x = audio_mono(self.job["sources"][src]["path"], SR)
            words = self.job["words"][src]
            sp = float(np.median([level_db(x[int(w["start"] * SR):int(w["end"] * SR)]) for w in words])) if words else -30
            self.cache[src] = (x, sp)
        return self.cache[src]

    def lvl(self, src, t0, t1):
        x, _ = self.pcm(src)
        return level_db(x[max(0, int(t0 * SR)):max(int(t1 * SR), int(t0 * SR) + 1)])


def resolve_clips(job, cut, au):
    by_id = {l["id"]: (n, l) for n, l in enumerate(job["lines"])}
    pieces = []
    tighten = cut.get("tighten_pauses", True)
    max_pause = float(cut.get("max_pause_s", 0.45))
    for ci, c in enumerate(cut["clips"], 1):
        ids = c.get("lines") or ([c["line"]] if c.get("line") else [])
        if not ids:
            raise SystemExit(f"cut.json clip {ci}: no 'lines'")
        missing = [i for i in ids if i not in by_id]
        if missing:
            raise SystemExit(f"cut.json clip {ci}: unknown line ids {missing}")
        ls = [by_id[i][1] for i in ids]
        src = ls[0]["src"]
        if any(l["src"] != src for l in ls):
            raise SystemExit(f"cut.json clip {ci}: lines come from different files; split them into separate clips")
        words = job["words"][src]
        lo, hi = min(l["w0"] for l in ls), max(l["w1"] for l in ls)
        if c.get("from"):
            r = find_seq(words, lo, hi, c["from"])
            if not r:
                raise SystemExit(f"cut.json clip {ci}: 'from' words not found in {ids}: {c['from']!r}")
            lo = r[0]
        if c.get("to"):
            r = find_seq(words, lo, hi, c["to"], last=True)
            if not r:
                raise SystemExit(f"cut.json clip {ci}: 'to' words not found in {ids}: {c['to']!r}")
            hi = r[1]
        keep = list(range(lo, hi + 1))
        for cw in c.get("cut_words", []):
            r = find_seq(words, lo, hi, cw)
            if not r:
                print(f"  note: clip {ci}: cut_words {cw!r} not found, ignored")
                continue
            keep = [k for k in keep if not (r[0] <= k <= r[1])]
        spans, cur = [], [keep[0]]
        for k in keep[1:]:
            gap = words[k]["start"] - words[cur[-1]]["end"]
            if k != cur[-1] + 1 or (tighten and gap > max_pause and au.lvl(src, words[cur[-1]]["end"] + 0.05, words[k]["start"] - 0.05) < au.pcm(src)[1] - 18):
                spans.append(cur)
                cur = [k]
            else:
                cur.append(k)
        spans.append(cur)
        for s in spans:
            pieces.append({"clip": ci, "src": src, "w0": s[0], "w1": s[-1], "cam": c.get("cam"),
                           "tail_s": float(c.get("tail_s", 0)) if s is spans[-1] else 0.0,
                           "why": c.get("why", ""), "text": " ".join(words[k]["w"] for k in s)})
    return pieces


def cut_points(job, pieces, au):
    for p in pieces:
        src, words = p["src"], job["words"][p["src"]]
        speech = au.pcm(src)[1]
        t_in, t_out = words[p["w0"]]["start"], words[p["w1"]]["end"]
        floor = words[p["w0"] - 1]["end"] + 0.02 if p["w0"] > 0 else 0.0
        # the next word's timed onset can be ~50 ms late: keep clear of it
        ceil = words[p["w1"] + 1]["start"] - 0.09 if p["w1"] + 1 < len(words) else t_out + OUT_MAX
        a = t_in - IN_MIN
        k = a
        while k > max(floor, t_in - IN_MAX):
            if au.lvl(src, k - STEP, k) < speech - DECAY_DB:
                a = k
                break
            k -= STEP
        a = max(floor, a)
        b = t_out
        k = t_out
        while k < min(ceil, t_out + OUT_MAX):
            if au.lvl(src, k, k + STEP) < speech - DECAY_DB:
                b = k + STEP
                break
            k += STEP
        else:
            b = min(ceil, t_out + OUT_MAX)
        if p.get("tail_s"):                      # keep the room's reaction (laugh) after the last word
            b = max(b, min(ceil, t_out + p["tail_s"]))
        p["t_in"], p["t_out"] = round(max(0.0, a), 3), round(max(a + 0.04, b), 3)
    return pieces


def video_key(job, p):
    if job["mode"] == "angles":
        cam = p.get("cam") or "A"
        if cam not in job["sources"]:
            raise SystemExit(f"cut.json: cam {cam!r} is not an angle ({', '.join(job['sources'])})")
        return cam
    return p["src"]


def frames(job, pieces, fps):
    """Source in/out frames per piece (exclusive out), on the video source it plays from."""
    for p in pieces:
        key = video_key(job, p)
        s = job["sources"][key]
        off = s.get("offset_s", 0.0) if job["mode"] == "angles" else 0.0
        p["vkey"] = key
        p["in_f"] = max(0, math.floor((p["t_in"] + off) * fps))
        p["out_f"] = min(s.get("nb_frames") or 10 ** 9, math.ceil((p["t_out"] + off) * fps))
        if p["out_f"] <= p["in_f"]:
            p["out_f"] = p["in_f"] + 1
    return pieces


# ---------------------------------------------------------------- render
def render(job, pieces, cut, out_mp4, fps, W, H):
    tmp = Path(out_mp4).parent / "_segments"
    tmp.mkdir(parents=True, exist_ok=True)
    listing = []
    audio_mode = cut.get("audio", "A") if job["mode"] == "angles" else None
    for n, p in enumerate(pieces, 1):
        s = job["sources"][p["vkey"]]
        t0 = p["in_f"] / fps
        nf = p["out_f"] - p["in_f"]
        dur = nf / fps
        cmd = [tool("ffmpeg"), "-v", "error", "-y", "-ss", f"{t0:.4f}", "-i", s["path"]]
        vf = f"fps={fps}"
        if (s["width"], s["height"]) != (W, H):                           # 100 %: crop or pad, never scale
            vf += f",crop='min(iw,{W})':'min(ih,{H})',pad={W}:{H}:(ow-iw)/2:(oh-ih)/2"
        af_in = []
        if job["mode"] == "angles":
            keys = list(job["sources"]) if audio_mode == "mix" else [audio_mode if audio_mode in job["sources"] else "A"]
            for k in keys:
                sk = job["sources"][k]
                cmd += ["-ss", f"{p['t_in'] + sk.get('offset_s', 0.0) - (p['t_in'] + s.get('offset_s', 0.0) - t0):.4f}", "-i", sk["path"]]
            ins = "".join(f"[{i + 1}:a]" for i in range(len(keys)))
            mixf = f"{ins}amix=inputs={len(keys)}:normalize=0," if len(keys) > 1 else f"{ins}anull,"
            fc = (f"[0:v]{vf}[v];{mixf}aformat=sample_rates=48000:channel_layouts=stereo,"
                  f"atrim=0:{dur:.4f},afade=t=in:d=0.008,afade=t=out:st={max(0, dur - 0.008):.4f}:d=0.008[a]")
        else:
            fc = (f"[0:v]{vf}[v];[0:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{dur:.4f},"
                  f"afade=t=in:d=0.008,afade=t=out:st={max(0, dur - 0.008):.4f}:d=0.008[a]")
        seg = tmp / f"seg_{n:03d}.mkv"
        cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-frames:v", str(nf),
                "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
                "-c:a", "pcm_s16le", str(seg)]
        run(cmd)
        listing.append(f"file '{seg.name}'")
    lst = tmp / "list.txt"
    lst.write_text("\n".join(listing) + "\n", encoding="utf-8")
    run([tool("ffmpeg"), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "copy",
         "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(out_mp4)])
    for f in tmp.iterdir():
        f.unlink()
    tmp.rmdir()


# ---------------------------------------------------------------- Premiere XML (FCP7 xmeml)
def rate_xml(fps):
    tb = int(round(fps))
    ntsc = "TRUE" if abs(fps - tb) > 0.01 else "FALSE"
    return f"<rate><timebase>{tb}</timebase><ntsc>{ntsc}</ntsc></rate>"


def pathurl(p):
    p = str(Path(p).resolve()).replace("\\", "/")
    if IS_WIN or re.match(r"^[A-Za-z]:/", p):
        return "file://localhost/" + quote(p, safe="/:")
    return "file://localhost" + quote(p, safe="/")


def write_xml(job, pieces, cut, out_xml, fps, W, H):
    rate = rate_xml(fps)
    srcs = job["sources"]
    seen = set()

    def file_el(key):
        s = srcs[key]
        fid = f"file-{key}"
        if fid in seen:
            return f'<file id="{fid}"/>'
        seen.add(fid)
        ch = s.get("channels", 2)
        return (f'<file id="{fid}"><name>{escape(Path(s["path"]).name)}</name><pathurl>{pathurl(s["path"])}</pathurl>'
                f'{rate_xml(s["fps"])}<duration>{s.get("nb_frames", 0)}</duration><media>'
                f'<video><samplecharacteristics>{rate_xml(s["fps"])}<width>{s["width"]}</width><height>{s["height"]}</height>'
                f'<pixelaspectratio>square</pixelaspectratio><anamorphic>FALSE</anamorphic></samplecharacteristics></video>'
                f'<audio><samplecharacteristics><depth>16</depth><samplerate>{s.get("sample_rate", 48000)}</samplerate>'
                f'</samplecharacteristics><channelcount>{ch}</channelcount></audio></media></file>')

    def src_frames(p, key):
        if job["mode"] != "angles":
            return p["in_f"], p["out_f"]
        off_v = srcs[p["vkey"]].get("offset_s", 0.0)
        off_k = srcs[key].get("offset_s", 0.0)
        shift = int(round((off_k - off_v) * fps))
        return p["in_f"] + shift, p["out_f"] + shift

    rec = 0
    for p in pieces:
        p["start"], p["end"] = rec, rec + (p["out_f"] - p["in_f"])
        rec = p["end"]
    total = rec

    def clipitem(cid, key, p, enabled, extra=""):
        i, o = src_frames(p, key)
        return (f'<clipitem id="{cid}"><name>{escape(Path(srcs[key]["path"]).name)}</name>'
                f'<enabled>{"TRUE" if enabled else "FALSE"}</enabled><duration>{srcs[key].get("nb_frames", 0)}</duration>'
                f'{rate}<start>{p["start"]}</start><end>{p["end"]}</end><in>{i}</in><out>{o}</out>'
                f'{file_el(key)}{extra}</clipitem>')

    vtracks, atracks = [], []
    if job["mode"] == "angles":
        keys = list(srcs)
        # V1 = the chosen angle; V2.. = every angle on its own track, switched off, for re-cutting in Premiere
        v1 = "".join(clipitem(f"v1-{n}", p["vkey"], p, True) for n, p in enumerate(pieces, 1))
        vtracks.append(v1)
        for k in keys:
            vtracks.append("".join(clipitem(f"v{k}-{n}", k, p, False) for n, p in enumerate(pieces, 1)))
        audio_mode = cut.get("audio", "A")
        for k in keys:
            on = audio_mode == "mix" or audio_mode == k
            for ch in range(1, min(2, srcs[k].get("channels", 2)) + 1):
                atracks.append("".join(clipitem(f"a{k}{ch}-{n}", k, p, on,
                                                f"<sourcetrack><mediatype>audio</mediatype><trackindex>{ch}</trackindex></sourcetrack>")
                                       for n, p in enumerate(pieces, 1)))
    else:
        vtracks.append("".join(clipitem(f"v1-{n}", p["vkey"], p, True) for n, p in enumerate(pieces, 1)))
        chans = min(2, max(s.get("channels", 2) for s in srcs.values()))
        for ch in range(1, chans + 1):
            atracks.append("".join(clipitem(f"a{ch}-{n}", p["vkey"], p, True,
                                            f"<sourcetrack><mediatype>audio</mediatype><trackindex>{ch}</trackindex></sourcetrack>")
                                   for n, p in enumerate(pieces, 1)))
    markers = "".join(f'<marker><name>{escape("clip " + str(p["clip"]))}</name><comment>{escape((p["why"] + " | " if p["why"] else "") + p["text"][:120])}</comment>'
                      f'<in>{p["start"]}</in><out>-1</out></marker>'
                      for n, p in enumerate(pieces) if n == 0 or pieces[n - 1]["clip"] != p["clip"])
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">'
           f'<sequence id="seq-1"><name>{escape(cut.get("title") or job["name"])} (raw-cut)</name><duration>{total}</duration>{rate}'
           f'<timecode>{rate}<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode>'
           '<media><video><format><samplecharacteristics>'
           f'{rate}<width>{W}</width><height>{H}</height><pixelaspectratio>square</pixelaspectratio>'
           '<anamorphic>FALSE</anamorphic><fielddominance>none</fielddominance></samplecharacteristics></format>'
           + "".join(f"<track>{t}</track>" for t in vtracks) +
           '</video><audio><numOutputChannels>2</numOutputChannels><format><samplecharacteristics><depth>16</depth>'
           '<samplerate>48000</samplerate></samplecharacteristics></format>'
           + "".join(f"<track>{t}</track>" for t in atracks) +
           f'</audio></media>{markers}</sequence></xmeml>\n')
    Path(out_xml).write_text(xml, encoding="utf-8")


# ---------------------------------------------------------------- main
def next_version(out_dir, stem):
    n = 1
    while (out_dir / f"{stem}_v{n:02d}.mp4").exists() or (out_dir / f"{stem}_v{n:02d}.xml").exists():
        n += 1
    return f"{stem}_v{n:02d}"


def build(job_dir, cut_path=None, no_mp4=False):
    job_dir = Path(job_dir)
    job = read_json(job_dir / "job.json")
    cut_path = Path(cut_path) if cut_path else job_dir / "cut.json"
    if not cut_path.exists():
        raise SystemExit(f"raw-cut: no cut file at {cut_path}. Claude writes it (SKILL.md step 5).")
    cut = read_json(cut_path)
    au = Audio(job, job_dir)
    pieces = resolve_clips(job, cut, au)
    pieces = cut_points(job, pieces, au)
    first = job["sources"][video_key(job, pieces[0])]
    fps = first["fps"]
    sizes = {(s["width"], s["height"]) for s in job["sources"].values()}
    W, H = first["width"], first["height"]
    pieces = frames(job, pieces, fps)
    out_dir = job_dir / "output"
    out_dir.mkdir(exist_ok=True)
    stem = next_version(out_dir, re.sub(r"[^\w.-]+", "_", cut.get("title") or job["name"]))
    xml = out_dir / f"{stem}.xml"
    write_xml(job, pieces, cut, xml, fps, W, H)
    total_s = sum(p["out_f"] - p["in_f"] for p in pieces) / fps
    rep = [f"# Cut report: {stem}", "", f"raw-cut {VERSION} · {len(cut['clips'])} clips -> {len(pieces)} cuts · "
           f"**{total_s:.2f} s** (target under {job['target_s']} s) · {W}x{H} @ {fps} fps, 100 % scale", ""]
    if total_s > job["target_s"]:
        rep.append(f"**OVER TARGET by {total_s - job['target_s']:.1f} s**: drop or trim a clip and build again.\n")
    if len(sizes) > 1:
        rep.append(f"Sources have different frame sizes {sorted(sizes)}: kept at 100 %, cropped or padded to {W}x{H}.\n")
    rep += ["| # | Timeline | Source | Src in-out | Text | Why |", "|---|---|---|---|---|---|"]
    rec = 0.0
    for n, p in enumerate(pieces, 1):
        d = (p["out_f"] - p["in_f"]) / fps
        rep.append(f"| {n} | {tc(rec)} | {p['vkey']} | {tc(p['in_f'] / fps)}-{tc(p['out_f'] / fps)} | {p['text']} | {p['why']} |")
        rec += d
    write_json({"stem": stem, "fps": fps, "width": W, "height": H, "total_s": total_s, "pieces": pieces}, out_dir / f"{stem}.pieces.json")
    (out_dir / f"{stem}_report.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print(f"  XML -> {xml}")
    if not no_mp4:
        mp4 = out_dir / f"{stem}.mp4"
        print(f"  rendering {len(pieces)} cuts at {W}x{H} ...")
        render(job, pieces, cut, mp4, fps, W, H)
        print(f"  MP4 -> {mp4}")
    print(f"build done: {total_s:.2f} s" + ("  (OVER TARGET)" if total_s > job["target_s"] else ""))
    return out_dir / stem
