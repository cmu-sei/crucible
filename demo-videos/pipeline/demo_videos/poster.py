"""Posters: one still per build, the docs page's thumbnail and the review site's `<video poster=…>`.

The poster is the frame in the middle of the video's title card (`Video.title_beat`: scene
`title`, beat `card` in an app video, after its fade in), which shows the app's logo next to
the Crucible logo; the platform video's is its Crucible slate (Revision 3 rule 5). There's no
other choice: a build without a title card gets no poster. The time comes from the build's
`timeline.json` (FORMATS.md, section 7), never from fixed offsets. `demo-videos render` and
`splice` make the build's poster, `demo-videos stage` makes the committed one, and
`scripts/check_posters.py` checks it.

`ensure_poster` extracts that frame from the MP4 with ffmpeg (one frame, 1280 px wide, JPEG) to
`<build dir>/poster.jpg`. It never re-renders and never touches the video, so content hashes
stay as they are. A failure is logged, never raised; the build then has no poster.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

from . import paths
from .timeline import FADE_IN_S  # every scene fades in from black

POSTER = "poster.jpg"
WIDTH = 1280
JPEG_QSCALE = 3  # ffmpeg mjpeg -q:v, 2 (best) .. 31: 3 is about quality 85-90
TIMEOUT_S = 60

Runner = Callable[[list[str]], None]


def _span(segs: list[dict[str, Any]]) -> tuple[float, float] | None:
    try:
        return min(float(s["out_start"]) for s in segs), max(float(s["out_end"]) for s in segs)
    except (KeyError, TypeError, ValueError):
        return None


def poster_time(timeline: dict[str, Any], beat: tuple[str, str] | None) -> float | None:
    """Output time of the poster frame: the middle of the video's title card `beat` (its
    `Video.title_beat`), after its scene's fade in. None when the timeline lacks it."""
    if beat is None:
        return None
    segs = [s for s in timeline.get("segments") or [] if isinstance(s, dict)]
    scenes = {s.get("scene"): s for s in timeline.get("scenes") or [] if isinstance(s, dict)}
    scene_id, beat_id = beat
    # the beat's own pieces (a fade segment carries the beat it fades into, so leave those out:
    # they're half the previous slide)
    span = _span([s for s in segs if s.get("scene") == scene_id and s.get("beat") == beat_id
                  and s.get("kind") != "fade"])
    if span is None:
        return None
    start, end = span
    try:
        start = max(start, float((scenes.get(scene_id) or {}).get("out_start", start)) + FADE_IN_S)
    except (TypeError, ValueError):
        pass
    if end <= start:
        return None
    return round((start + end) / 2, 3)


def _ffmpeg_runner(argv: list[str]) -> None:
    subprocess.run(argv, check=True, capture_output=True, timeout=TIMEOUT_S)


def extract_frame(mp4: Path, t: float, out: Path, *, ffmpeg: str | None = None, runner: Runner | None = None) -> None:
    """One frame at `t` s of `mp4`, 1280 px wide, as a JPEG at `out` (atomically)."""
    tmp = out.with_name(f".{out.name}.{os.getpid()}.part.jpg")
    argv = [ffmpeg or paths.ffmpeg_bin(), "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
            "-ss", f"{t:.3f}", "-i", str(mp4), "-frames:v", "1", "-vf", f"scale={WIDTH}:-2",
            "-q:v", str(JPEG_QSCALE), "-f", "image2", str(tmp)]
    try:
        (runner or _ffmpeg_runner)(argv)
        if not tmp.is_file() or tmp.stat().st_size == 0:
            raise RuntimeError("ffmpeg wrote no frame")
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)


def ensure_poster(bdir: Path, files: dict[str, str], beat: tuple[str, str] | None, *,
                  runner: Runner | None = None) -> str | None:
    """`poster.jpg` for the build in `bdir` (with published `files`), from its title card `beat`:
    made if missing. Returns the file name, or None (no MP4, no title card, or it failed:
    logged, never raised)."""
    out = bdir / POSTER
    if out.is_file():
        return POSTER
    mp4 = bdir / files["mp4"] if files.get("mp4") else None
    if mp4 is None or not mp4.is_file():
        return None
    try:
        try:
            timeline = json.loads((bdir / files.get("timeline", "timeline.json")).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            timeline = {}
        t = poster_time(timeline if isinstance(timeline, dict) else {}, beat)
        if t is None:
            print(f"demo-videos: no poster for {bdir}: its timeline has no title card "
                  f"({'/'.join(beat) if beat else 'none in video.yaml'})", file=sys.stderr, flush=True)
            return None
        extract_frame(mp4, t, out, runner=runner)
        return POSTER
    except Exception as e:  # noqa: BLE001: a poster never fails a build
        msg = f"{type(e).__name__}: {e}"
        if isinstance(e, subprocess.CalledProcessError) and e.stderr:
            msg += ": " + (e.stderr.decode(errors="replace") if isinstance(e.stderr, bytes) else str(e.stderr))[-500:]
        print(f"demo-videos: no poster for {bdir}: {msg}", file=sys.stderr, flush=True)
        return None
