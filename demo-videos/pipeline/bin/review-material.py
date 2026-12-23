#!/usr/bin/env python3
"""Review material for a rendered video: timings and frames, for self-review and for script
reviewers who can't watch the video (docs/video-authoring.md).

    review-material.py OUT_DIR MP4 [--timeline timeline.json] [--every 5] [--pick 12]
                       [--video-yaml videos/<video>/video.yaml]

Writes into OUT_DIR:
- timings.md: per scene and per beat, the output start, the duration, the narration length,
  the footage speed range and held (frozen) time, plus the timeline's warnings;
- frames/: a JPEG every `--every` seconds (t-0005.jpg ...) and at every beat start
  (b-<scene>-<beat>.jpg, 0.4 s in), 1280 px wide; for looking at, not for committing;
- transcript.md (with --video-yaml, which needs PyYAML: run it with the pipeline's venv):
  every beat's id, output time, duration and narration, and the slide text, per scene;
- picks/: `--pick` of the beat-start frames spread over the video (named by time, scene and
  beat), the set to commit as representative frames.

Needs ffmpeg ($DEMO_VIDEOS_FFMPEG, as every stage of the pipeline; default, the one on PATH).
Apart from --video-yaml, standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path


def mmss(t: float) -> str:
    tenths = round(t * 10)  # round first, so 179.97 s is "3:00.0", not "2:60.0"
    return f"{tenths // 600}:{tenths % 600 / 10:04.1f}"


def ffmpeg_bin() -> str:
    """The ffmpeg the pipeline runs, as demo_videos.paths.ffmpeg_bin finds it (this script runs
    without the package): $DEMO_VIDEOS_FFMPEG, else $FFMPEG, else `ffmpeg` from PATH."""
    return os.environ.get("DEMO_VIDEOS_FFMPEG") or os.environ.get("FFMPEG") or "ffmpeg"


def frame(mp4: Path, t: float, out: Path, width: int = 1280) -> None:
    subprocess.run([ffmpeg_bin(), "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", str(mp4), "-frames:v", "1",
                    "-vf", f"scale={width}:-2", "-q:v", "3", str(out)], check=True)


def beats(tl: dict) -> list[dict]:
    """One entry per (scene, beat) in output order: start, end, speeds, held time."""
    out: dict[tuple[str, str], dict] = {}
    for seg in tl["segments"]:
        if seg.get("beat") is None:
            continue
        key = (seg["scene"], seg["beat"])
        b = out.setdefault(key, {"scene": seg["scene"], "beat": seg["beat"], "start": seg["out_start"],
                                 "end": seg["out_end"], "speeds": [], "held": 0.0})
        b["start"] = min(b["start"], seg["out_start"])
        b["end"] = max(b["end"], seg["out_end"])
        if seg["kind"] == "footage" and seg.get("speed"):
            b["speeds"].append(seg["speed"])
        if seg["kind"] == "hold":
            b["held"] += seg["out_end"] - seg["out_start"]
    narr = {(n["scene"], n["beat"]): n for n in tl.get("narration", [])}
    res = sorted(out.values(), key=lambda b: b["start"])
    for b in res:
        n = narr.get((b["scene"], b["beat"]))
        b["narration_s"] = n["duration_s"] if n else 0.0
    return res


def timings_md(tl: dict, bs: list[dict]) -> str:
    lines = [f"# Timings: {tl['video']}", "",
             f"Total **{mmss(tl['duration_s'])}** ({tl['duration_s']:.1f} s), from `timeline.json`.", "",
             "## Scenes", "", "| Scene | Kind | Start | Duration |", "|---|---|---|---|"]
    for s in tl["scenes"]:
        lines.append(f"| {s['scene']} ({s['title']}) | {s['kind']} | {mmss(s['out_start'])} | "
                     f"{s['out_end'] - s['out_start']:.1f} s |")
    lines += ["", "## Beats", "",
              "Footage speed is the playback speed of the take (1 = real time, 2 = the cap); held is "
              "time spent on a still frame (a hold, or padding while the narration finishes).", "",
              "| Scene / beat | Start | Duration | Narration | Footage speed | Held |", "|---|---|---|---|---|---|"]
    for b in bs:
        sp = b["speeds"]
        speed = "" if not sp else (f"{sp[0]:.2f}x" if max(sp) - min(sp) < 0.01 else f"{min(sp):.2f}-{max(sp):.2f}x")
        lines.append(f"| {b['scene']} / {b['beat']} | {mmss(b['start'])} | {b['end'] - b['start']:.1f} s | "
                     f"{b['narration_s']:.1f} s | {speed} | {b['held']:.1f} s |")
    warn = tl.get("warnings") or []
    lines += ["", "## Warnings", ""] + ([f"- {w}" for w in warn] if warn else ["None."])
    return "\n".join(lines) + "\n"


def transcript_md(tl: dict, bs: list[dict], video_yaml: Path) -> str:
    import yaml  # the pipeline's venv has it

    v = yaml.safe_load(video_yaml.read_text())
    timing = {(b["scene"], b["beat"]): b for b in bs}
    words = 0
    lines = [f"# Transcript: {v['title']}", "",
             f"Total runtime {mmss(tl['duration_s'])}. Each beat: id, output start, duration, then "
             "the narration (and, for slides, the text on screen). Beat ids are the ids in "
             f"`videos/{v['id']}/video.yaml`.", ""]
    for sc in v["scenes"]:
        who = f", signed in as `{sc['login']}`" if sc.get("login") else ""
        lines += [f"## {sc['title']} (`{sc['id']}`, {sc['kind']}{who})", ""]
        for b in sc["beats"]:
            t = timing.get((sc["id"], b["id"]))
            when = f"{mmss(t['start'])}, {t['end'] - t['start']:.1f} s" if t else "not in the timeline"
            text = " ".join((b.get("text") or "").split())
            words += len(text.split())
            lines.append(f"**{b['id']}** ({when})")
            lines.append("")
            lines.append(text or "_(silent)_")
            vars_ = b.get("vars") or {}
            if vars_:
                shown = [vars_.get(k) for k in ("app", "kicker", "heading", "tagline") if vars_.get(k)]
                shown += [f"- {x}" for x in vars_.get("bullets") or []]
                shown += [f"- {x}" for x in vars_.get("recap") or []]
                lines += ["", "On the slide: " + " / ".join(x for x in shown if not x.startswith("- "))]
                lines += [x for x in shown if x.startswith("- ")]
            lines.append("")
    closing = v.get("closing")
    if closing:  # deprecated: Revision 3 videos end with slides/outro.html
        lines += ["## Closing card (silent)", "", " ".join((closing.get("text") or "").split()), ""]
    lines += [f"Narration: {words} words.", ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("mp4", type=Path)
    ap.add_argument("--timeline", type=Path, help="default: timeline.json next to the MP4")
    ap.add_argument("--every", type=float, default=5.0)
    ap.add_argument("--pick", type=int, default=12)
    ap.add_argument("--video-yaml", type=Path, help="also write transcript.md (beat ids, times, text)")
    a = ap.parse_args()
    tl = json.loads((a.timeline or a.mp4.with_name("timeline.json")).read_text())
    bs = beats(tl)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "timings.md").write_text(timings_md(tl, bs))
    if a.video_yaml:
        (a.out / "transcript.md").write_text(transcript_md(tl, bs, a.video_yaml))
    frames = a.out / "frames"
    shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir()
    t = 0.0
    while t < tl["duration_s"]:
        frame(a.mp4, t, frames / f"t-{int(t):04d}.jpg")
        t += a.every
    for b in bs:
        frame(a.mp4, b["start"] + 0.4, frames / f"b-{b['scene']}-{b['beat']}.jpg")
    picks = a.out / "picks"
    shutil.rmtree(picks, ignore_errors=True)
    picks.mkdir()
    if bs and a.pick > 0:
        step = max(1, len(bs) / a.pick)
        chosen = sorted({int(i * step) for i in range(min(a.pick, len(bs)))})
        for i in chosen:
            b = bs[i]
            # a little after the beat starts, once the action is under way
            at = min(b["start"] + 0.6 * (b["end"] - b["start"]), b["end"] - 0.2)
            frame(a.mp4, at, picks / f"{int(at // 60)}m{int(at % 60):02d}s-{b['scene']}-{b['beat']}.jpg")
    print(f"review-material: {a.out}: timings.md, {len(list(frames.iterdir()))} frames, "
          f"{len(list(picks.iterdir()))} picks")


if __name__ == "__main__":
    main()
