"""`demo-videos revoice`: new narration over a built video's picture.

A beat's narration changed (its text, a pronunciation, the voice), and the footage didn't.
`revoice` keeps the base build's picture and fits it to the new narration by holding frames,
so it needs no takes and no stack: only the base MP4 and its `timeline.json`.

- **Changed beats:** a beat whose narration cache key now isn't the base timeline's.
- **Room:** a beat's narration may run to where the next beat starts (the last beat: the
  scene's end minus the fade out), or to where the old narration ended when that was later.
- **Longer narration** gets copies of the frame just before that point, so the picture holds
  while the extra words play (the assembler pads a beat the same way).
- **Shorter narration** drops frames of the beat's trailing hold (identical frames, so no
  visible cut), never footage, and never below the beat's `hold_min_s`. A beat without one
  ends in silence.
- Everything after an added or dropped frame shifts with it: later beats, segments,
  narration entries and scenes.

`plan_scene` is pure (timeline entries in, frame operations out); `render_scene` turns a plan
into the scene's `video.mp4` (re-encoded once from the base) and `audio.wav` (mixed from the
narration cache; `revoiced_audio` cuts an unchanged beat the cache doesn't have from the
base's audio, and splice gives that beat the base's captions). `demo-videos revoice` (cli.py) hands the plans to `splice.splice_video`, which
reuses every other scene of the base and writes the outputs. See pipeline/FORMATS.md
section 7 and the README (Swap New Narration into the Published Video).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import timeline as tl

if TYPE_CHECKING:
    from .narrate import Narration

#: the frames at a scene's end that fade out: the last beat's narration ends before them
FADE_OUT_F = tl.frames(tl.FADE_OUT_S)


class RevoiceError(RuntimeError):
    pass


@dataclass(frozen=True)
class BeatChange:
    beat: str
    old_s: float
    new_s: float
    frames: int  # frames held (positive) or dropped (negative); 0 when the narration fits as it is


@dataclass
class ScenePlan:
    scene: str
    #: ("keep", a, b): the base scene's frames [a, b); ("hold", f, k): k copies of its frame f
    ops: list[tuple[str, int, int]]
    frames: int
    segments: list[dict[str, Any]]  # the scene's timeline segments, times from the scene's start
    narration: list[dict[str, Any]]  # its narration entries, times from the scene's start
    beats: list[BeatChange] = field(default_factory=list)


def _f(seconds: float) -> int:
    return tl.frames(seconds)


def plan_scene(scene: dict[str, Any], segments: list[dict[str, Any]], narration: list[dict[str, Any]],
               new: dict[str, tuple[float, str]], hold_min: dict[str, float]) -> ScenePlan:
    """The plan of one scene: `scene`, `segments` and `narration` are its base timeline entries;
    `new` maps each changed beat to its new narration (duration in seconds, cache key);
    `hold_min` holds the beats' `hold_min_s`."""
    sid = scene["scene"]
    s0 = _f(float(scene["out_start"]))
    n = _f(float(scene["out_end"])) - s0
    segs = sorted(({**s, "_a": _f(float(s["out_start"])) - s0, "_b": _f(float(s["out_end"])) - s0}
                   for s in segments), key=lambda s: (s["_a"], s["_b"]))
    order: list[str] = []
    start: dict[str, int] = {}
    for s in segs:
        if s["beat"] not in start:
            start[s["beat"]] = s["_a"]
            order.append(s["beat"])
    narr = {x["beat"]: x for x in narration}
    unknown = sorted(b for b in new if b not in narr or b not in start)
    if unknown:
        raise RevoiceError(f"{sid}: the base build has no narration for {', '.join(unknown)}: a beat that "
                           "is new, or was silent, changes what the footage needs; re-assemble the scene "
                           "from a take (demo-videos splice --scene)")

    edits: list[tuple[int, int]] = []  # (pos, +k): k copies of frame pos-1 at pos; (pos, -r): drop [pos-r, pos)
    changes: list[BeatChange] = []
    for i, b in enumerate(order):
        if b not in new:
            continue
        dur, _ = new[b]
        old = float(narr[b]["duration_s"])
        last = i == len(order) - 1
        end = n - FADE_OUT_F if last else start[order[i + 1]]
        ns = float(narr[b]["out_start"]) - float(scene["out_start"])
        room = max(end / tl.FPS, ns + old)
        k = 0
        if ns + dur > room + 1e-6:
            k = math.ceil((ns + dur - room) * tl.FPS - 1e-6)
            edits.append((end, k))
        elif dur < old:
            hold = next((s for s in segs if s["beat"] == b and s["kind"] == "hold" and s["_a"] < end <= s["_b"]),
                        None)
            if hold is not None:
                slack = math.floor((end / tl.FPS - (ns + dur)) * tl.FPS + 1e-6)
                window = (n if last else end) - start[b]
                by_min = window - math.ceil(float(hold_min.get(b) or 0) * tl.FPS - 1e-6)
                r = max(0, min(end - hold["_a"], slack, by_min))
                if r:
                    k = -r
                    edits.append((end, -r))
        changes.append(BeatChange(b, old, float(dur), k))

    edits.sort()
    ops: list[tuple[str, int, int]] = []
    cur = 0
    for pos, k in edits:
        if k > 0:
            ops.append(("keep", cur, pos))
            ops.append(("hold", pos - 1, k))
        else:
            ops.append(("keep", cur, pos + k))
        cur = pos
    ops.append(("keep", cur, n))
    ops = [o for o in ops if o[0] == "hold" or o[2] > o[1]]
    frames = n + sum(k for _, k in edits)

    for pos, k in sorted(edits, reverse=True):  # later edits first: earlier boundaries stay put
        segs = _apply(segs, pos, k)

    def shift_at(f: int) -> int:
        return sum(k for pos, k in edits if pos <= f)

    out_narr = []
    for x in narration:
        e = dict(x)
        rel = float(x["out_start"]) - float(scene["out_start"])
        e["out_start"] = round(rel + shift_at(_f(rel)) / tl.FPS, 4)
        if x["beat"] in new:
            e["duration_s"], e["cache_key"] = float(new[x["beat"]][0]), new[x["beat"]][1]
            e.pop("text", None)
        out_narr.append(e)
    out_segs = []
    for s in segs:
        e = {k: v for k, v in s.items() if not k.startswith("_")}
        e["out_start"], e["out_end"] = round(s["_a"] / tl.FPS, 4), round(s["_b"] / tl.FPS, 4)
        out_segs.append(e)
    return ScenePlan(sid, ops, frames, out_segs, out_narr, changes)


def _src_at(s: dict[str, Any], f: int) -> float | None:
    if s.get("src_start") is None:
        return None
    if s["kind"] == "hold":
        return s["src_start"]
    return round(float(s["src_start"]) + (f - s["_a"]) / tl.FPS * float(s.get("speed") or 1.0), 4)


def _apply(segs: list[dict[str, Any]], pos: int, k: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in segs:
        a, b = s["_a"], s["_b"]
        if k > 0:
            if a >= pos:
                out.append({**s, "_a": a + k, "_b": b + k})
            elif b >= pos:  # holds frame pos-1, which this segment shows
                if s["kind"] == "hold":
                    out.append({**s, "_b": b + k})
                else:
                    src = _src_at(s, pos)
                    out.append({**s, "_b": pos, **({"src_end": src} if src is not None else {})})
                    out.append({**s, "_a": pos, "_b": pos + k, "kind": "hold", "speed": 0.0,
                                "src_start": src, "src_end": src})
                    if b > pos:
                        out.append({**s, "_a": pos + k, "_b": b + k, "src_start": src})
            else:
                out.append(s)
        else:
            r = -k
            if a >= pos:
                out.append({**s, "_a": a - r, "_b": b - r})
            elif b > pos - r:  # the hold the frames come out of
                nb = b - r
                if nb > a:
                    out.append({**s, "_b": nb})
            else:
                out.append(s)
    return out


# --- media -------------------------------------------------------------------------------

def _cached_narration(e: dict[str, Any], narrations: dict, cache: Path | None, scene: str) -> Narration | None:
    """The Narration of a timeline entry, from `narrations` ((scene, beat) -> Narration) or the
    narration cache, when its cache key and duration are the entry's and its WAV exists; else None."""
    from .narrate import entry_dir, load_narration

    key, dur = e.get("cache_key"), float(e.get("duration_s") or 0)
    if not key or dur <= 0:
        return None
    nr = narrations.get((scene, e["beat"]))
    if nr is None or nr.cache_key != key:
        nr = None
        if cache is not None and (entry_dir(cache, key) / "marks.json").is_file():
            nr = load_narration(e["beat"], entry_dir(cache, key))
    if nr is None or nr.audio is None or not Path(nr.audio).is_file() or abs(nr.duration_s - dur) > 0.002:
        return None
    return nr


def _cached_wav(e: dict[str, Any], narrations: dict, cache: Path | None, scene: str) -> Path | None:
    """The narration WAV of a timeline entry (`_cached_narration`), or None."""
    nr = _cached_narration(e, narrations, cache, scene)
    return Path(nr.audio) if nr is not None else None


def scene_audio(entries: list[dict[str, Any]], scene_start: float, narrations: dict, cache: Path | None,
                scene: str) -> list[tuple[Path, float]] | None:
    """The narration WAVs of a scene's timeline entries, at their scene-relative starts: from
    `narrations` ((scene, beat) -> Narration) or the narration cache, when each one's cache key
    and duration are the entry's. None when any is missing (the caller decodes the base's
    audio instead)."""
    out: list[tuple[Path, float]] = []
    for e in entries:
        wav = _cached_wav(e, narrations, cache, scene)
        if wav is None:
            return None
        out.append((wav, float(e["out_start"]) - scene_start))
    return out


@dataclass
class RevoicedAudio:
    audio: list[tuple[Path, float]]  # the narration WAVs, at their starts in the plan
    spoken: dict[str, Narration]  # beat -> the Narration its WAV is (its captions come from its marks)
    from_base: list[str]  # the beats whose audio was cut from the base (their captions are the base's)


def revoiced_audio(plan: ScenePlan, base_entries: list[dict[str, Any]], narrations: dict, cache: Path | None,
                   base_wav: Callable[[], Path], work: Path) -> RevoicedAudio:
    """The narration of a revoiced scene. A changed beat must be synthesized (in `narrations`
    or the cache). An unchanged one comes from there when its WAV is the base's (same cache
    key, same duration within 2 ms); otherwise (a cold cache, a synthesis on another machine
    that came out a few ms off, a base entry under an older key) it is cut from the base's
    audio (`base_wav`, 48 kHz stereo) at the base entry's `out_start`, for its `duration_s`,
    into `work`. A beat's captions must come from where its audio does: `spoken` or the base."""
    from .assemble import AUDIO_RATE
    from .splice import cut_audio

    changed = {b.beat for b in plan.beats}
    old = {e["beat"]: e for e in base_entries}
    out: list[tuple[Path, float]] = []
    spoken: dict[str, Narration] = {}
    missing: list[str] = []
    from_base: list[str] = []
    for e in plan.narration:
        nr = _cached_narration(e, narrations, cache, plan.scene)
        wav = Path(nr.audio) if nr is not None else None
        if nr is not None:
            spoken[e["beat"]] = nr
        elif e["beat"] not in changed and e["beat"] in old:
            b = old[e["beat"]]
            dur = float(b.get("duration_s") or 0)
            if dur > 0:
                work.mkdir(parents=True, exist_ok=True)
                a = round(float(b["out_start"]) * AUDIO_RATE)
                wav = work / f"{e['beat']}.wav"
                cut_audio(base_wav(), a, a + round(dur * AUDIO_RATE), wav)
                from_base.append(e["beat"])
        if wav is None:
            missing.append(e["beat"])
            continue
        out.append((wav, float(e["out_start"])))
    if missing:
        raise RevoiceError(f"{plan.scene}: the new narration of {', '.join(missing)} isn't synthesized")
    return RevoicedAudio(out, spoken, from_base)


def render_scene(base_mp4: Path, start: int, plan: ScenePlan, audio: list[tuple[Path, float]], dest: Path) -> None:
    """The revoiced scene's `video.mp4` (the base's frames from `start` on, per `plan.ops`,
    re-encoded) and `audio.wav` (the narration, mixed) in `dest`."""
    import shutil
    import tempfile

    from .assemble import VIDEO_ENCODE, mix_narration, run_ffmpeg
    from .splice import SpliceError, video_frames

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-", dir=dest.parent))
    try:
        inputs, graph = [], []
        for i, (op, a, b) in enumerate(plan.ops):
            first = start + a
            inputs += ["-ss", f"{(first - 0.5) / tl.FPS:.6f}"] if first > 0 else []
            inputs += ["-i", str(base_mp4)]
            if op == "keep":
                graph.append(f"[{i}:v]trim=end_frame={b - a},setpts=N/({tl.FPS}*TB)[v{i}]")
            else:  # ("hold", f, k): k copies of frame f
                graph.append(f"[{i}:v]trim=end_frame=1,loop=loop={b - 1}:size=1:start=0,setpts=N/({tl.FPS}*TB)[v{i}]")
        ins = "".join(f"[v{i}]" for i in range(len(plan.ops)))
        graph.append(f"{ins}concat=n={len(plan.ops)}:v=1:a=0,setpts=N/({tl.FPS}*TB)[vout]")
        script = tmp / "graph.txt"
        script.write_text(";\n".join(graph))
        run_ffmpeg([*inputs, "-filter_complex_script", str(script), "-map", "[vout]", "-frames:v", str(plan.frames),
                    *VIDEO_ENCODE, "-an", "-map_metadata", "-1", "-fflags", "+bitexact", str(tmp / "video.mp4")],
                   f"scene {plan.scene} video (revoiced)")
        got = video_frames(tmp / "video.mp4")
        if got != plan.frames:
            raise SpliceError(f"scene {plan.scene}: revoiced {got} frames, wanted {plan.frames}")
        mix_narration(audio, plan.frames, tmp / "audio.wav", f"scene {plan.scene} audio (revoiced)")
        if dest.exists():
            shutil.rmtree(dest)
        tmp.rename(dest)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
