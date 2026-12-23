import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A temporary repo root with the real videos/_shared and fixtures/_selftest (copied to videos/_selftest)."""
    videos = tmp_path / "videos"
    shutil.copytree(REPO / "videos" / "_shared", videos / "_shared")
    shutil.copytree(FIXTURES / "_selftest", videos / "_selftest")
    monkeypatch.setenv("DEMO_VIDEOS_ROOT", str(tmp_path))
    return tmp_path


@pytest.fixture
def add_video(repo):
    def add(name: str, source: Path | None = None) -> Path:
        dest = repo / "videos" / name
        shutil.copytree(source or FIXTURES / name, dest)
        return dest

    return add
