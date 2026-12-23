"""Posters: one still per published build, for the review site's `<video poster=…>`.

The poster is the frame in the middle of the video's title card (`Video.title_beat`: scene
`title`, beat `card` in an app video, after its fade in), which shows the app's logo next to
the Crucible logo; the platform video's is its Crucible slate (Revision 3 rule 5). `demo-videos
stage` takes the committed poster that way only (`fallback=False`), and
`scripts/check_posters.py` checks it. For builds on the review site, without a title card, the
first slide beat that isn't the entry slate; without that, 10% of the duration. The time comes from the build's `timeline.json` (FORMATS.md, section 7), never
from fixed offsets.

`ensure_poster` extracts that frame from the published MP4 with ffmpeg (one frame, 1280 px
wide, JPEG) to `<build dir>/poster.jpg`. It never re-renders and never touches the video, so
content hashes stay as they are. A failure is logged and remembered in `.poster-failed` (no
retry on every site write for that build); the site then shows the video without a poster.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

from .timeline import FADE_IN_S  # every scene fades in from black

POSTER = "poster.jpg"
FAILED = ".poster-failed"
WIDTH = 1280
JPEG_QSCALE = 3  # ffmpeg mjpeg -q:v, 2 (best) .. 31: 3 is about quality 85-90
TIMEOUT_S = 60

Runner = Callable[[list[str]], None]


def _span(segs: list[dict[str, Any]]) -> tuple[float, float] | None:
    try:
        return min(float(s["out_start"]) for s in segs), max(float(s["out_end"]) for s in segs)
    except (KeyError, TypeError, ValueError):
        return None


def poster_time(timeline: dict[str, Any], beat: tuple[str, str] | None = None,
                fallback: bool = True) -> float | None:
    """Output time of the poster frame: the middle of the video's title slide (`beat`, its
    `Video.title_beat`; by default the title card, `title`/`card`), else of the first slide
    beat that isn't the entry slate, else 10% of the duration (None: no usable timeline).
    With fallback=False, only the title slide: None when the timeline doesn't have it."""
    segs = [s for s in timeline.get("segments") or [] if isinstance(s, dict)]
    scenes = {s.get("scene"): s for s in timeline.get("scenes") or [] if isinstance(s, dict)}
    try:
        duration = float(timeline.get("duration_s") or 0) or None
    except (TypeError, ValueError):
        duration = None

    def beat_mid(scene: str, beat: str) -> float | None:
        # the beat's own pieces (a fade segment carries the beat it fades into, so leave those
        # out: they're half the previous slide)
        span = _span([s for s in segs if s.get("scene") == scene and s.get("beat") == beat
                      and s.get("kind") != "fade"])
        if span is None:
            return None
        start, end = span
        sc = scenes.get(scene) or {}
        try:
            start = max(start, float(sc.get("out_start", start)) + FADE_IN_S)
        except (TypeError, ValueError):
            pass
        if end <= start:
            return None
        return round((start + end) / 2, 3)

    t = beat_mid(*(beat or ("title", "card")))
    if t is None and not fallback:
        return None
    if t is None:
        # the entry slate is the video's first beat
        first = next(((s.get("scene"), s.get("beat")) for s in segs if s.get("beat")), None)
        seen: set[tuple[Any, Any]] = set()
        for s in segs:
            key = (s.get("scene"), s.get("beat"))
            if s.get("kind") != "slide" or not key[1] or key == first or key in seen:
                continue
            seen.add(key)
            t = beat_mid(*key)
            if t is not None:
                break
    if t is None and duration:
        t = round(duration * 0.1, 3)
    if t is not None and duration:
        t = min(t, max(duration - 0.05, 0.0))
    return t


def _ffmpeg_runner(argv: list[str]) -> None:
    subprocess.run(argv, check=True, capture_output=True, timeout=TIMEOUT_S)


def extract_frame(mp4: Path, t: float, out: Path, *, ffmpeg: str | None = None, runner: Runner | None = None) -> None:
    """One frame at `t` s of `mp4`, 1280 px wide, as a JPEG at `out` (atomically)."""
    tmp = out.with_name(f".{out.name}.{os.getpid()}.part.jpg")
    argv = [ffmpeg or os.environ.get("FFMPEG", "ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
            "-ss", f"{t:.3f}", "-i", str(mp4), "-frames:v", "1", "-vf", f"scale={WIDTH}:-2",
            "-q:v", str(JPEG_QSCALE), "-f", "image2", str(tmp)]
    try:
        (runner or _ffmpeg_runner)(argv)
        if not tmp.is_file() or tmp.stat().st_size == 0:
            raise RuntimeError("ffmpeg wrote no frame")
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)


def ensure_poster(bdir: Path, files: dict[str, str], *, runner: Runner | None = None,
                  retry_failed: bool = False, beat: tuple[str, str] | None = None) -> str | None:
    """`poster.jpg` for the build in `bdir` (with published `files`): made if missing.
    Returns the file name, or None (no MP4, or it failed: logged, never raised)."""
    out = bdir / POSTER
    if out.is_file():
        return POSTER
    failed = bdir / FAILED
    if failed.exists() and not retry_failed:
        return None
    mp4 = bdir / files["mp4"] if files.get("mp4") else None
    if mp4 is None or not mp4.is_file():
        return None
    try:
        try:
            timeline = json.loads((bdir / files.get("timeline", "timeline.json")).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            timeline = {}
        t = poster_time(timeline if isinstance(timeline, dict) else {}, beat)
        extract_frame(mp4, t if t is not None else 1.0, out, runner=runner)
        failed.unlink(missing_ok=True)
        return POSTER
    except Exception as e:  # noqa: BLE001: a poster never fails a build or the site
        msg = f"{type(e).__name__}: {e}"
        if isinstance(e, subprocess.CalledProcessError) and e.stderr:
            msg += ": " + (e.stderr.decode(errors="replace") if isinstance(e.stderr, bytes) else str(e.stderr))[-500:]
        print(f"demo-videos: no poster for {bdir}: {msg}", file=sys.stderr, flush=True)
        try:
            failed.write_text(msg + "\n", encoding="utf-8")
        except OSError:
            pass
        return None


def ensure_posters(pub: Path, *, runner: Runner | None = None) -> int:
    """A poster for every done build under `pub` that has none yet, recorded in its
    status.json `files`. Returns how many were made."""
    made = 0
    if not pub.is_dir():
        return 0
    for status_path in sorted(pub.glob("*/*/status.json")):
        bdir = status_path.parent
        if bdir.parent.name.startswith(".") or bdir.is_symlink():
            continue
        try:
            st = json.loads(status_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(st, dict) or st.get("state") != "done":
            continue
        files = st.get("files") or {}
        if files.get("poster") and (bdir / files["poster"]).is_file():
            continue
        had = (bdir / POSTER).is_file()
        name = ensure_poster(bdir, files, runner=runner)
        if name is None:
            continue
        made += not had
        try:  # record it (re-read: keep whatever changed meanwhile)
            st = json.loads(status_path.read_text(encoding="utf-8"))
            if st.get("state") == "done":
                st["files"] = {**(st.get("files") or {}), "poster": name}
                tmp = status_path.with_name(f".status.json.{os.getpid()}.tmp")
                tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                os.replace(tmp, status_path)
        except (OSError, ValueError) as e:
            print(f"demo-videos: poster for {bdir} not recorded: {e}", file=sys.stderr, flush=True)
    return made
