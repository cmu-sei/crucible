"""Where things are: the repo root, videos/, videos/_shared/, bundled fixtures."""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


def fixtures_dir() -> Path:
    """Static pages bundled with the pipeline (start_url `fixture:<path>`)."""
    return PACKAGE_DIR / "fixtures"


def find_root(start: Path | None = None) -> Path:
    """The repo root: $DEMO_VIDEOS_ROOT, else the nearest ancestor of `start` (default: the
    current directory) that has a `videos/` directory, else the checkout this package is in."""
    env = os.environ.get("DEMO_VIDEOS_ROOT")
    if env:
        return Path(env).resolve()
    here = (start or Path.cwd()).resolve()
    for d in (here, *here.parents):
        if (d / "videos").is_dir():
            return d
    return PACKAGE_DIR.parent.parent


def videos_dir(root: Path) -> Path:
    return root / "videos"


def shared_dir(root: Path) -> Path:
    return videos_dir(root) / "_shared"


def display(path: Path, root: Path | None = None) -> str:
    """A path for messages: relative to the repo root (or cwd) when possible."""
    p = Path(path).resolve()
    for base in (root, Path.cwd()):
        if base is None:
            continue
        try:
            return str(p.relative_to(Path(base).resolve()))
        except ValueError:
            pass
    return str(path)


def cache_dir() -> Path:
    """The pipeline's cache root: $DEMO_VIDEOS_CACHE, else ~/.cache/demo-videos. The
    narration cache is `<cache>/tts/`."""
    env = os.environ.get("DEMO_VIDEOS_CACHE")
    return Path(env) if env else Path.home() / ".cache" / "demo-videos"


def ffmpeg_bin() -> str:
    """The ffmpeg every stage runs: $DEMO_VIDEOS_FFMPEG, else $FFMPEG (the older name), else
    `ffmpeg` from PATH."""
    return os.environ.get("DEMO_VIDEOS_FFMPEG") or os.environ.get("FFMPEG") or "ffmpeg"


def ffprobe_bin() -> str:
    """The ffprobe every stage runs: $DEMO_VIDEOS_FFPROBE, else $FFPROBE (the older name), else
    `ffprobe` from PATH."""
    return os.environ.get("DEMO_VIDEOS_FFPROBE") or os.environ.get("FFPROBE") or "ffprobe"


def data_dir(root: Path) -> Path:
    """Assembly outputs and published builds: $DEMO_VIDEOS_DATA, else `<root>/.data`
    (gitignored). Takes are in `recorder.default_takes_dir`, narration in
    `cache_dir()`."""
    env = os.environ.get("DEMO_VIDEOS_DATA")
    return Path(env).resolve() if env else root / ".data"


def out_dir(root: Path, video: str) -> Path:
    """Where `demo-videos assemble` writes a video's outputs (and its render cache, `.work/`)."""
    return data_dir(root) / "out" / video
