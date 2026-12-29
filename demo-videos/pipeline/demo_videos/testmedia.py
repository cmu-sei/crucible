"""Synthetic inputs for testing assembly without the recorder or Kokoro.

- `make_clip`: an ffmpeg `testsrc2` clip (1920x1080, 30 fps, the take's codec) with frozen
  stretches where asked;
- `make_take`: a whole take directory (clip.mkv, events.jsonl, meta.json, optional
  edits.json and the `latest` symlink);
- `synthetic_take`: a take for an app scene of a manifest, with a hidden span, a freeze, a
  `keep()` span over a freeze, and actions around them;
- `sine_narration`: a 24 kHz sine tone as long as the estimated narration, with sentence
  marks, in place of Kokoro.

`demo-videos assemble --synthetic-takes --fake-narration` uses them.
"""

from __future__ import annotations

import array
import hashlib
import json
import math
import re
import subprocess
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import paths
from .manifest import Beat, Scene, Video, estimate_narration_s
from .narrate import Narration, SentenceMark

FPS = 30


def make_clip(path: Path, duration_s: float, *, freezes: list[tuple[float, float]] = (), size: str = "1920x1080",
              ffmpeg: str | None = None) -> Path:
    # freezeframes replaces frames with one from its second input: here, the same stream
    graph, cur = [], "0:v"
    for i, (s, e) in enumerate(freezes):
        graph.append(f"[{cur}]split[f{i}a][f{i}b];[f{i}a][f{i}b]freezeframes="
                     f"first={int(s * FPS)}:last={int(e * FPS)}:replace={int(s * FPS)}[f{i}]")
        cur = f"f{i}"
    graph.append(f"[{cur}]null[out]")
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        ffmpeg or paths.ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={FPS}:duration={duration_s}",
        "-filter_complex", ";".join(graph), "-map", "[out]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-threads", "2", str(path),
    ], check=True)
    return path


def make_take(
    takes_dir: Path, video: str, scene: str, duration_s: float, events: list[dict[str, Any]], *,
    freezes: list[tuple[float, float]] = (), edits: dict[str, Any] | None = None, take_id: str | None = None,
    ffmpeg: str | None = None,
):
    """Write a complete take. `events` need `t_start`, `t_end`, `beat`, `action` (seq and
    detail are filled in)."""
    from .recorder import Take

    take_id = take_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + hashlib.sha1(
        f"{video}/{scene}/{duration_s}".encode()).hexdigest()[:6]
    d = takes_dir / video / scene / take_id
    d.mkdir(parents=True, exist_ok=True)
    make_clip(d / "clip.mkv", duration_s, freezes=list(freezes), ffmpeg=ffmpeg)
    evs = sorted(events, key=lambda e: e["t_start"])
    with open(d / "events.jsonl", "w") as f:
        for i, e in enumerate(evs):
            f.write(json.dumps({"seq": i, "detail": {}, **e}) + "\n")
    if edits:
        (d / "edits.json").write_text(json.dumps(edits))
    (d / "meta.json").write_text(json.dumps({
        "format": 1, "video": video, "scene": scene, "take_id": take_id, "dry_run": False, "ok": True,
        "error": None, "duration_s": duration_s, "synthetic": True,
        "screen": {"width": 1920, "height": 1080, "fps": FPS, "device_scale_factor": 1.25},
    }))
    latest = d.parent / "latest"
    if latest.is_symlink() or latest.exists():
        latest.unlink()
    latest.symlink_to(take_id)
    return Take(d)


def synthetic_take(takes_dir: Path, video: Video, scene: Scene, ffmpeg: str | None = None):
    """A testsrc take for an app scene: one window per beat, sized from its narration, with
    a 2 s hidden span in the first beat, a 3 s freeze in the second (to be cut), and a 2 s
    freeze inside a keep() span in the last (to be kept)."""
    events: list[dict[str, Any]] = []
    freezes: list[tuple[float, float]] = []
    t = 0.0
    beats = scene.kept_beats  # a cut beat has no window in a real take either
    n = len(beats)
    for i, b in enumerate(beats):
        want = max(b.hold_min_s, estimate_narration_s(b.text), 2.0)
        events.append({"t_start": round(t, 3), "t_end": round(t, 3), "beat": b.id, "action": "beat"})
        events.append({"t_start": round(t + 0.1, 3), "t_end": round(t + 1.0, 3), "beat": b.id, "action": "hover",
                       "detail": {"target": "synthetic", "x": 960, "y": 540, "dwell_s": 0.3}})
        length = want * 1.1
        if i == 0:
            events.append({"t_start": round(t + 1.5, 3), "t_end": round(t + 3.5, 3), "beat": b.id, "action": "hidden"})
            length += 2.0
        if i == 1 and n > 2:
            freezes.append((t + 2.5, t + 5.5))
            length += 3.0
        if i == n - 1 and n > 1:
            s = t + 2.4
            freezes.append((s, s + 2.0))
            events.append({"t_start": round(s - 0.1, 3), "t_end": round(s + 2.2, 3), "beat": b.id, "action": "keep"})
            length = max(length, 5.0)
        t += length
    return make_take(takes_dir, video.id, scene.id, round(t, 3), events, freezes=freezes, ffmpeg=ffmpeg)


_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])")


def sine_narration(scene: Scene, beat: Beat, out_dir: Path, *, freq: float = 330.0, rate: int = 24000) -> Narration:
    """A sine tone standing in for the beat's narration: as long as the estimate, one
    sentence mark per sentence, with a 0.25 s gap between sentences."""
    if beat.silent:
        return Narration(beat.id, None, 0.0)
    sentences = [s for s in _SENT.split(" ".join(beat.text.split())) if s]
    marks, t = [], 0.0
    for i, s in enumerate(sentences):
        d = max(0.6, estimate_narration_s(s) - 0.25)
        marks.append(SentenceMark(i, round(t, 3), round(t + d, 3), s, s))
        t += d + 0.25
    total = t
    key = hashlib.sha256(f"sine|{freq}|{rate}|{beat.text}".encode()).hexdigest()
    path = out_dir / key[:2] / key / "audio.wav"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        samples = array.array("h", bytes(2 * int(total * rate)))
        for m in marks:
            for k in range(int(m.start_s * rate), min(len(samples), int(m.end_s * rate))):
                x = (k - m.start_s * rate) / rate
                env = min(1.0, x / 0.02, (m.end_s - m.start_s - x) / 0.02)
                samples[k] = int(9000 * env * math.sin(2 * math.pi * freq * k / rate))
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(samples.tobytes())
    return Narration(beat.id, path, round(total, 3), marks, cache_key=key, cache_hit=False)
