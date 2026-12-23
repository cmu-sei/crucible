#!/usr/bin/env python3
"""Technical QA measurements for a rendered demo video MP4 (docs/video-qa-checklist.md).

    qa-measure.py PUBLISHED_DIR OUT_DIR [--cache /work/cache] [--every 3]

PUBLISHED_DIR holds <name>.mp4, .vtt and timeline.json. Writes OUT_DIR/qa.json and
OUT_DIR/frames/ (a frame every --every s, plus one just after every beat start and just
before every beat end), and OUT_DIR/sheets/ (contact sheets, 3x3). Standard library + ffmpeg.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess
from pathlib import Path


def run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.stdout + p.stderr


def boxes(f, start: int, end: int):
    f.seek(start)
    while start < end:
        f.seek(start)
        hdr = f.read(8)
        if len(hdr) < 8:
            return
        size, typ = struct.unpack(">I4s", hdr)
        hlen = 8
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
            hlen = 16
        elif size == 0:
            size = end - start
        yield typ.decode("latin1"), start, size, hlen
        start += size


def mp4_structure(mp4: Path) -> dict:
    """Top-level box order (faststart = moov before mdat) and each track's handler + tkhd enabled flag."""
    out = {"top": [], "tracks": []}
    with mp4.open("rb") as f:
        f.seek(0, 2)
        total = f.tell()
        for typ, s, size, h in boxes(f, 0, total):
            out["top"].append(typ)
            if typ == "moov":
                for t2, s2, z2, h2 in boxes(f, s + h, s + size):
                    if t2 != "trak":
                        continue
                    tr = {}
                    for t3, s3, z3, h3 in boxes(f, s2 + h2, s2 + z2):
                        if t3 == "tkhd":
                            f.seek(s3 + h3)
                            vf = f.read(4)
                            tr["tkhd_flags"] = int.from_bytes(vf[1:4], "big")
                            tr["enabled"] = bool(tr["tkhd_flags"] & 1)
                        if t3 == "mdia":
                            for t4, s4, z4, h4 in boxes(f, s3 + h3, s3 + z3):
                                if t4 == "hdlr":
                                    f.seek(s4 + h4 + 8)
                                    tr["handler"] = f.read(4).decode("latin1")
                    out["tracks"].append(tr)
    out["faststart"] = "moov" in out["top"] and "mdat" in out["top"] and out["top"].index("moov") < out["top"].index("mdat")
    return out


def ebur128(mp4: Path, start: float, dur: float) -> dict:
    txt = run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(mp4),
               "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    summ = txt[txt.rfind("Summary:"):]
    g = lambda pat: (float(m.group(1)) if (m := re.search(pat, summ, re.S)) else None)
    return {"I": g(r"I:\s+(-?[\d.]+|-inf) LUFS"), "LRA": g(r"LRA:\s+(-?[\d.]+) LU"),
            "true_peak": g(r"Peak:\s+(-?[\d.]+|-inf) dBFS")}


def astats(mp4: Path) -> dict:
    txt = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vn", "-af", "astats", "-f", "null", "-"])
    overall = txt[txt.rfind("Overall"):]
    peak = re.search(r"Peak level dB:\s+(-?[\d.]+|-inf)", overall)
    flat = re.search(r"Flat factor:\s+(-?[\d.]+)", overall)
    pc = re.search(r"Peak count:\s+(\d+)", overall)
    return {"peak_dbfs": float(peak.group(1)) if peak else None,
            "flat_factor": float(flat.group(1)) if flat else None,
            "peak_count": int(pc.group(1)) if pc else None}


def vtt_cues(vtt: Path) -> list[dict]:
    def ts(s):
        h, m, rest = (["0"] + s.split(":"))[-3:]
        return int(h) * 3600 + int(m) * 60 + float(rest)
    cues = []
    blocks = vtt.read_text().split("\n\n")
    for b in blocks:
        m = re.search(r"([\d:.]+) --> ([\d:.]+)", b)
        if m:
            text = " ".join(b[m.end():].strip().split())
            cues.append({"start": ts(m.group(1)), "end": ts(m.group(2)), "text": text})
    return cues


def silences(mp4: Path) -> list[tuple[float, float]]:
    txt = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vn", "-af", "silencedetect=noise=-40dB:d=0.12",
               "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", txt)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", txt)]
    return list(zip(starts, ends))


def freezes(mp4: Path, d: float = 3.0) -> list[tuple[float, float]]:
    txt = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-an", "-vf", f"freezedetect=n=0.00002:d={d}",
               "-f", "null", "-"])
    s = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", txt)]
    e = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", txt)]
    return [(a, b) for a, b in zip(s, e + [None] * (len(s) - len(e)))]


def frame(mp4: Path, t: float, out: Path, width: int = 960):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{max(t, 0):.3f}", "-i", str(mp4), "-frames:v", "1",
                    "-vf", f"scale={width}:-2,drawtext=text='{out.stem.replace(".", "_")}':x=8:y=8:fontsize=22:fontcolor=yellow:box=1:boxcolor=black@0.6",
                    "-q:v", "4", str(out)], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pub", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--cache", type=Path, default=Path("/work/cache"))
    ap.add_argument("--every", type=float, default=3.0)
    ap.add_argument("--no-frames", action="store_true")
    a = ap.parse_args()
    mp4 = next(a.pub.glob("*.mp4"))
    vtt = next(a.pub.glob("*.vtt"))
    tl = json.loads((a.pub / "timeline.json").read_text())
    a.out.mkdir(parents=True, exist_ok=True)
    res = {"mp4": mp4.name, "duration_s": tl["duration_s"]}
    res["ffprobe"] = json.loads(run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams",
                                     "-show_format", "-show_chapters", str(mp4)]))
    res["structure"] = mp4_structure(mp4)
    res["loudness"] = {"overall": ebur128(mp4, 0, tl["duration_s"])}
    for s in tl["scenes"]:
        if s["kind"] != "closing":
            res["loudness"][s["scene"]] = ebur128(mp4, s["out_start"], s["out_end"] - s["out_start"])
    # per narrated beat: the narration's own span
    res["beat_loudness"] = {}
    for n in tl["narration"]:
        if n["duration_s"] > 0:
            res["beat_loudness"][f"{n['scene']}/{n['beat']}"] = ebur128(mp4, n["out_start"], n["duration_s"])
    res["astats"] = astats(mp4)
    # captions vs speech: each sentence's start (narration out_start + mark start) vs the
    # first cue that starts at/after it, and vs detected speech onset (end of a silence)
    cues = vtt_cues(vtt)
    sil = silences(mp4)
    onsets = [e for _, e in sil]
    sentences = []
    for n in tl["narration"]:
        mk = a.cache / "tts"
        cand = list(mk.rglob(f"{n['cache_key']}/marks.json")) if mk.exists() else []
        if not cand:
            cand = list(a.cache.rglob(f"{n['cache_key']}/marks.json"))
        if not cand:
            continue
        marks = json.loads(cand[0].read_text())
        for m in marks["sentences"]:
            t = n["out_start"] + m["start_s"]
            cue = min(cues, key=lambda c: abs(c["start"] - t))
            onset = min(onsets, key=lambda o: abs(o - t)) if onsets else None
            sentences.append({"beat": f"{n['scene']}/{n['beat']}", "sentence": m["text"], "mark_out_s": round(t, 3),
                              "cue_start": cue["start"], "cue_text": cue["text"],
                              "cue_minus_mark": round(cue["start"] - t, 3),
                              "speech_onset": onset, "onset_minus_mark": round(onset - t, 3) if onset else None,
                              "first_word_match": cue["text"].split()[0].strip(",.").lower() == m["text"].split()[0].strip(",.").lower()})
    res["captions"] = {"cue_count": len(cues), "sentences": sentences,
                       "overlaps": sum(1 for x, y in zip(cues, cues[1:]) if y["start"] < x["end"] - 1e-3),
                       "last_cue_end": cues[-1]["end"] if cues else None}
    res["freezes"] = freezes(mp4)
    res["speeds"] = [{"beat": f"{s['scene']}/{s['beat']}", "speed": s["speed"], "dur": round(s["out_end"] - s["out_start"], 2)}
                     for s in tl["segments"] if s["kind"] == "footage" and s.get("speed") and s["speed"] > 1.5]
    res["holds"] = [{"beat": f"{s['scene']}/{s['beat']}", "at": s["out_start"], "dur": round(s["out_end"] - s["out_start"], 2)}
                    for s in tl["segments"] if s["kind"] == "hold" and s["out_end"] - s["out_start"] > 1.5]
    res["warnings"] = tl.get("warnings")
    (a.out / "qa.json").write_text(json.dumps(res, indent=1))
    if a.no_frames:
        return
    fr = a.out / "frames"
    fr.mkdir(exist_ok=True)
    t = 0.0
    while t < tl["duration_s"]:
        frame(mp4, t, fr / f"t{t:06.1f}.jpg")
        t += a.every
    seen = set()
    for s in tl["segments"]:
        if s.get("beat") is None or (s["scene"], s["beat"]) in seen:
            continue
        seen.add((s["scene"], s["beat"]))
    beats = {}
    for s in tl["segments"]:
        if s.get("beat") is None:
            continue
        k = (s["scene"], s["beat"])
        b = beats.setdefault(k, [s["out_start"], s["out_end"]])
        b[0], b[1] = min(b[0], s["out_start"]), max(b[1], s["out_end"])
    for (sc, bt), (st, en) in beats.items():
        frame(mp4, st + 0.15, fr / f"t{st + 0.15:06.1f}-{sc}-{bt}-start.jpg")
        frame(mp4, en - 0.15, fr / f"t{en - 0.15:06.1f}-{sc}-{bt}-end.jpg")
    sh = a.out / "sheets"
    sh.mkdir(exist_ok=True)
    files = sorted(fr.glob("*.jpg"))
    for i in range(0, len(files), 9):
        group = files[i:i + 9]
        inputs = sum([["-i", str(g)] for g in group], [])
        n = len(group)
        layout = "|".join(f"{(k % 3) * 960}_{(k // 3) * 540}" for k in range(n))
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex",
                        f"{''.join(f'[{k}:v]' for k in range(n))}xstack=inputs={n}:layout={layout}:fill=gray" if n > 1 else "null",
                        "-q:v", "4", str(sh / f"sheet-{i // 9:02d}.jpg")], check=True)
    print("qa-measure: done", len(files), "frames")


if __name__ == "__main__":
    main()
