"""Map a time in a published video back to its source, from timeline.json.

`demo-videos locate <video> mm:ss` prints the scene, take, beat and source time, so a review
note ("at 1:42 the dialog is cut off") can be turned into an edits.json entry or a script fix.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Location:
    scene: str
    beat: str | None
    take: str | None  # None for slides, holds and fades with no source footage
    source_s: float | None  # time in the take's clip.mkv
    beat_offset_s: float | None  # source time minus the beat's start (what edits.json uses)
    segment_kind: str
    t: float = 0.0  # the output time asked for
    scene_title: str | None = None
    speed: float | None = None
    out_start: float = 0.0  # the segment's span in the output
    out_end: float = 0.0


def parse_time(s: str) -> float:
    """"90", "1:30", "1:30.5" or "0:01:30" -> seconds."""
    if not re.fullmatch(r"\d+(:\d{1,2}){0,2}(\.\d+)?", s):
        raise ValueError(f"not a time: {s!r} (use mm:ss, hh:mm:ss or seconds)")
    total = 0.0
    for part in s.split(":"):
        total = total * 60 + float(part)
    return total


def format_time(t: float) -> str:
    m, sec = divmod(t, 60)
    return f"{int(m)}:{sec:06.3f}"


def locate_in(timeline: dict[str, Any], t: float) -> Location:
    """Find the segment of a loaded timeline.json containing output time `t`."""
    dur = float(timeline["duration_s"])
    if t < 0 or t > dur:
        raise ValueError(f"{format_time(t)} is outside the video (0:00.000 to {format_time(dur)})")
    segs = timeline["segments"]
    seg = next((s for s in segs if s["out_start"] <= t < s["out_end"]), None)
    if seg is None and segs and t >= segs[-1]["out_start"]:
        seg = segs[-1]
    if seg is None:
        raise ValueError(f"no segment at {format_time(t)}")
    titles = {s["scene"]: s.get("title") for s in timeline.get("scenes", [])}
    src = offset = None
    if seg["kind"] == "footage" and seg.get("src_start") is not None:
        src = seg["src_start"] + (t - seg["out_start"]) * (seg.get("speed") or 1.0)
        if seg.get("src_end") is not None:
            src = min(src, seg["src_end"])
    elif seg["kind"] == "hold":
        src = seg.get("src_start")
    elif seg["kind"] == "slide" and seg.get("src_start") is not None:
        src = seg["src_start"] + (t - seg["out_start"])
    if src is not None and seg.get("beat_src_start") is not None:
        offset = src - seg["beat_src_start"]
    return Location(
        scene=seg["scene"], beat=seg.get("beat"), take=seg.get("take"),
        source_s=None if src is None else round(src, 3),
        beat_offset_s=None if offset is None else round(offset, 3),
        segment_kind=seg["kind"], t=t, scene_title=titles.get(seg["scene"]), speed=seg.get("speed"),
        out_start=seg["out_start"], out_end=seg["out_end"],
    )


def locate(timeline: Path, t: float) -> Location:
    """Find the segment of `timeline` containing output time `t`."""
    return locate_in(json.loads(Path(timeline).read_text(encoding="utf-8")), t)


def describe(loc: Location) -> str:
    """The human-facing answer of `demo-videos locate`."""
    lines = [f"{format_time(loc.t)}  scene {loc.scene}" + (f" ({loc.scene_title})" if loc.scene_title else "")
             + (f", beat {loc.beat}" if loc.beat else "")]
    span = f"output {format_time(loc.out_start)}-{format_time(loc.out_end)}"
    if loc.segment_kind == "footage":
        lines.append(f"  footage from take {loc.take} at {loc.source_s:.3f} s in clip.mkv, speed {loc.speed:g}x ({span})")
    elif loc.segment_kind == "hold":
        lines.append(f"  a still of take {loc.take} at {loc.source_s:.3f} s ({span})")
    elif loc.segment_kind == "slide":
        lines.append(f"  slide, {loc.source_s:.3f} s into the slide clip ({span})")
    else:
        lines.append(f"  a crossfade into beat {loc.beat} ({span}); try a moment later")
    if loc.beat_offset_s is not None:
        lines.append(f"  beat offset {loc.beat_offset_s:.3f} s; for videos/<video>/edits/{loc.scene}.json:")
        lines.append(f'    {{"beat": "{loc.beat}", "start": {loc.beat_offset_s:.2f}, "end": {loc.beat_offset_s + 1:.2f}, "reason": "..."}}')
    return "\n".join(lines)
