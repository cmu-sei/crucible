"""Screen capture with ffmpeg x11grab, and the capture check.

    cap = Capture(display=":90", out=take/"clip.mkv", log_dir=take/"logs").start()
    t0 = cap.first_frame       # time.monotonic() of the clip's first frame
    ...
    cap.stop()
    result = check_clip(clip, wall_s=cap.wall_s, progress=cap.progress())

The time of the first frame comes from the x11grab input's `start:` time in ffmpeg's log
(x11grab stamps frames with the clock at capture; ffmpeg re-zeroes the output at that
point). Newer ffmpeg uses the monotonic clock there and older ones the wall clock; both
are handled.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import paths

FPS = 30
WIDTH, HEIGHT = 1920, 1080
FRAME_TOLERANCE = 0.01  # 1%


class CaptureError(RuntimeError):
    pass


def ffmpeg_argv(display: str, out: Path, progress: Path, *, fps: int = FPS, width: int = WIDTH,
                height: int = HEIGHT) -> list[str]:
    return [
        paths.ffmpeg_bin(), "-hide_banner", "-loglevel", "info", "-y",
        "-progress", str(progress), "-stats_period", "1",
        "-thread_queue_size", "1024",
        "-f", "x11grab", "-draw_mouse", "1", "-framerate", str(fps),
        "-video_size", f"{width}x{height}", "-i", f"{display}.0+0,0",
        "-fps_mode", "cfr", "-r", str(fps),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-g", str(fps), "-an",
        str(out),
    ]


_START_RE = re.compile(r"Input #0, x11grab.*?\n\s*Duration: [^,]*, start: (\d+(?:\.\d+)?)", re.S)


def first_frame_monotonic(start: float, *, now_wall: float | None = None,
                          now_mono: float | None = None) -> float | None:
    """Convert x11grab's start time to time.monotonic(): it is either the wall clock (old
    ffmpeg) or the monotonic clock (new ffmpeg). None if it is neither."""
    now_wall = time.time() if now_wall is None else now_wall
    now_mono = time.monotonic() if now_mono is None else now_mono
    if abs(start - now_mono) < 600:
        return start
    if abs(start - now_wall) < 600:
        return start - now_wall + now_mono
    return None


def parse_progress(text: str) -> dict[str, int]:
    """The last block of ffmpeg's -progress output: frame, dup_frames, drop_frames."""
    out: dict[str, int] = {}
    for line in text.splitlines():
        k, _, v = line.partition("=")
        if k in ("frame", "dup_frames", "drop_frames"):
            try:
                out[k] = int(v.strip())
            except ValueError:
                pass
    return out


_DUPDROP_RE = re.compile(r"dup=\s*(\d+)\s+drop=\s*(\d+)")


def parse_stats(log: str) -> dict[str, int]:
    """dup=/drop= from the last stats line of ffmpeg's log (printed only when nonzero)."""
    m = None
    for m in _DUPDROP_RE.finditer(log):
        pass
    return {"dup_frames": int(m.group(1)), "drop_frames": int(m.group(2))} if m else {}


class Capture:
    def __init__(self, display: str, out: Path, log_dir: Path):
        self.display = display
        self.out = out
        self.log_path = log_dir / "ffmpeg.log"
        self.progress_path = log_dir / "ffmpeg-progress.txt"
        self._proc: subprocess.Popen | None = None
        self._log: list[str] = []
        self._reader: threading.Thread | None = None
        self._started = threading.Event()
        self.first_frame: float | None = None
        self.stopped_at: float | None = None
        self.messages: list[str] = []

    def _read(self) -> None:
        assert self._proc and self._proc.stderr
        with open(self.log_path, "w", encoding="utf-8") as fh:
            buf = ""
            for chunk in iter(lambda: self._proc.stderr.read1(4096), b""):  # type: ignore[union-attr]
                s = chunk.decode("utf-8", "replace")
                fh.write(s)
                fh.flush()
                self._log.append(s)
                if not self._started.is_set():
                    buf += s
                    m = _START_RE.search(buf)
                    if m:
                        self.first_frame = first_frame_monotonic(float(m.group(1)))
                        if self.first_frame is None:
                            self.messages.append(f"x11grab start time {m.group(1)} is on an unknown clock")
                            self.first_frame = time.monotonic()
                        self._started.set()

    def start(self, timeout_s: float = 15.0) -> Capture:
        if shutil.which(paths.ffmpeg_bin()) is None:
            raise CaptureError(f"ffmpeg is not installed: no {paths.ffmpeg_bin()} "
                               "(run pipeline/bin/install-runtime.sh, or set DEMO_VIDEOS_FFMPEG)")
        argv = ffmpeg_argv(self.display, self.out, self.progress_path)
        self._proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.PIPE, start_new_session=True)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        if not self._started.wait(timeout_s):
            self.stop()
            raise CaptureError(f"ffmpeg did not start capturing in {timeout_s:.0f} s: {self.log_tail()}")
        # wait until the first frame is in the past, so t=0 is never in the future
        while self.first_frame is not None and time.monotonic() < self.first_frame:
            time.sleep(0.005)
        return self

    def stop(self, timeout_s: float = 60.0) -> int:
        if self._proc is None:
            return 0
        self.stopped_at = time.monotonic()
        if self._proc.poll() is None:
            try:
                assert self._proc.stdin
                self._proc.stdin.write(b"q")
                self._proc.stdin.flush()
                self._proc.stdin.close()
            except (BrokenPipeError, OSError):
                pass
            try:
                self._proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                self._proc.terminate()
                self._proc.wait(timeout=10)
        if self._reader:
            self._reader.join(timeout=10)
        return self._proc.returncode

    @property
    def wall_s(self) -> float | None:
        if self.first_frame is None or self.stopped_at is None:
            return None
        return self.stopped_at - self.first_frame

    def log_text(self) -> str:
        return "".join(self._log)

    def log_tail(self, n: int = 8) -> str:
        return " | ".join(self.log_text().strip().splitlines()[-n:])

    def counters(self) -> dict[str, int]:
        c = parse_stats(self.log_text())
        if self.progress_path.exists():
            c.update(parse_progress(self.progress_path.read_text(encoding="utf-8", errors="replace")))
        return c


@dataclass
class CheckResult:
    frames: int
    frames_expected: int
    duplicated: int
    dropped: int
    check_ok: bool
    messages: list[str] = field(default_factory=list)
    width: int = 0
    height: int = 0
    duration_s: float = 0.0
    wall_s: float | None = None

    def as_meta(self) -> dict[str, Any]:
        return {"frames": self.frames, "frames_expected": self.frames_expected, "duplicated": self.duplicated,
                "dropped": self.dropped, "check_ok": self.check_ok, "messages": self.messages,
                "wall_s": None if self.wall_s is None else round(self.wall_s, 3)}


def probe(clip: Path) -> dict[str, Any]:
    r = subprocess.run([paths.ffprobe_bin(), "-v", "error", "-select_streams", "v:0", "-count_packets",
                        "-show_entries", "stream=codec_name,width,height,r_frame_rate,avg_frame_rate,nb_read_packets"
                        ":format=duration", "-of", "json", str(clip)], capture_output=True, text=True)
    if r.returncode != 0:
        raise CaptureError(f"ffprobe {clip}: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout)


def evaluate(*, width: int, height: int, frames: int, duration_s: float, rate: str,
             dup: int, drop: int, wall_s: float | None, fps: int = FPS) -> CheckResult:
    """The capture check (pure): size, frame count within 1% of 30 fps of the clip's length
    (and of the wall-clock capture time), and no dup/drop."""
    msgs: list[str] = []
    if (width, height) != (WIDTH, HEIGHT):
        msgs.append(f"size is {width}x{height}, expected {WIDTH}x{HEIGHT}")
    if rate not in (f"{fps}/1", str(fps)):
        msgs.append(f"frame rate is {rate}, expected {fps}/1")
    expected = round(duration_s * fps)
    tol = max(2, expected * FRAME_TOLERANCE)
    if abs(frames - expected) > tol:
        msgs.append(f"{frames} frames in {duration_s:.2f} s, expected {expected} (+-1%)")
    if wall_s is not None:
        wall_expected = round(wall_s * fps)
        # ffmpeg reads its keyboard (the 'q' that stops it) only every so often, so a few
        # frames after the stop request are normal: allow 1% or 10 frames.
        if abs(frames - wall_expected) > max(10, wall_expected * FRAME_TOLERANCE):
            msgs.append(f"{frames} frames for {wall_s:.2f} s of capture, expected {wall_expected} (+-1%)")
    if dup:
        msgs.append(f"ffmpeg duplicated {dup} frame(s)")
    if drop:
        msgs.append(f"ffmpeg dropped {drop} frame(s)")
    if frames == 0:
        msgs.append("the clip has no frames")
    return CheckResult(frames=frames, frames_expected=expected, duplicated=dup, dropped=drop,
                       check_ok=not msgs, messages=msgs, width=width, height=height,
                       duration_s=duration_s, wall_s=wall_s)


def check_clip(clip: Path, *, counters: dict[str, int] | None = None, wall_s: float | None = None) -> CheckResult:
    if not clip.exists():
        return CheckResult(0, 0, 0, 0, False, [f"{clip.name} is missing"])
    info = probe(clip)
    st = (info.get("streams") or [{}])[0]
    counters = counters or {}
    return evaluate(width=int(st.get("width", 0)), height=int(st.get("height", 0)),
                    frames=int(st.get("nb_read_packets", 0)),
                    duration_s=float(info.get("format", {}).get("duration", 0.0)),
                    rate=str(st.get("r_frame_rate", "")),
                    dup=counters.get("dup_frames", 0), drop=counters.get("drop_frames", 0), wall_s=wall_s)
