"""Small audio helpers: the ffmpeg post chain and mono s16le WAV files (stdlib `wave`)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import wave
from array import array
from pathlib import Path

from . import paths
from .tts import prosody


def ffmpeg_bin() -> str:
    exe = paths.ffmpeg_bin()
    if not shutil.which(exe) and not os.environ.get("DEMO_VIDEOS_FFMPEG"):
        raise RuntimeError("ffmpeg not found (install it, or set DEMO_VIDEOS_FFMPEG)")
    return exe


def post_filter(chain: list[str], samples: int) -> str:
    """The -af graph: the preset's chain, then pad/trim back to `samples`, so filters with
    lookahead (alimiter) never change a sentence's length and the marks stay exact."""
    parts = [f for f in chain if f.strip()]
    parts += ["apad", f"atrim=end_sample={samples}"]
    return ",".join(parts)


def apply_post_chain(src: Path, dst: Path, chain: list[str], sample_rate: int) -> None:
    samples = read_wav(src)[1]
    if samples == 0 or not chain:
        shutil.copyfile(src, dst)
        return
    cmd = [ffmpeg_bin(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
           "-af", post_filter(chain, samples), "-ar", str(sample_rate), "-ac", "1",
           "-c:a", "pcm_s16le", "-f", "wav", str(dst)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg post chain failed: {res.stderr.strip()}")


def read_wav(path: Path) -> tuple[bytes, int, int]:
    """(s16le frames, sample count, sample rate) of a mono 16-bit WAV."""
    with wave.open(str(path), "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError(f"{path}: expected mono 16-bit PCM")
        n = w.getnframes()
        return w.readframes(n), n, w.getframerate()


def write_wav(path: Path, frames: bytes, sample_rate: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(frames)


def speech_bounds(frames: bytes, sample_rate: int) -> tuple[float, float]:
    """Start and end (seconds) of the speech in mono s16le `frames`, from 10 ms RMS windows
    every 5 ms (thresholds in `prosody.speech_bounds`)."""
    samples = array("h")
    samples.frombytes(frames)
    if sys.byteorder == "big":
        samples.byteswap()
    hop = max(1, sample_rate // 200)
    energy = prosody.rms_hops(samples, hop, 2 * hop)
    start, end = prosody.speech_bounds(energy, hop / sample_rate)
    return start, min(end, len(samples) / sample_rate)
