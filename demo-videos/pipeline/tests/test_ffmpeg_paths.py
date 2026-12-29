"""$DEMO_VIDEOS_FFMPEG and $DEMO_VIDEOS_FFPROBE: every module runs the binaries they name
(paths.ffmpeg_bin / paths.ffprobe_bin), else $FFMPEG / $FFPROBE, else the ones on PATH."""

import subprocess
from pathlib import Path

import pytest

from demo_videos import assemble, audio, capture, paths, poster, slides, testmedia

FF, FP = "/opt/ff/bin/ffmpeg", "/opt/ff/bin/ffprobe"


@pytest.fixture
def env(monkeypatch):
    for k in ("FFMPEG", "FFPROBE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DEMO_VIDEOS_FFMPEG", FF)
    monkeypatch.setenv("DEMO_VIDEOS_FFPROBE", FP)
    return monkeypatch


class Ran(Exception):
    pass


def _record(seen):
    def run(argv, *a, **k):
        seen.append(argv[0])
        raise Ran()
    return run


def test_every_module_uses_the_configured_binaries(env, tmp_path):
    assert (paths.ffmpeg_bin(), paths.ffprobe_bin()) == (FF, FP)
    assert (assemble.ffmpeg_bin(), assemble.ffprobe_bin()) == (FF, FP)
    assert audio.ffmpeg_bin() == FF
    assert capture.ffmpeg_argv(":99", tmp_path / "o.mkv", tmp_path / "p.txt")[0] == FF
    seen: list[str] = []
    env.setattr(subprocess, "run", _record(seen))
    with pytest.raises(Ran):
        capture.probe(tmp_path / "clip.mkv")
    with pytest.raises(Ran):
        testmedia.make_clip(tmp_path / "clip.mkv", 1.0)
    with pytest.raises(Exception):
        poster.extract_frame(tmp_path / "v.mp4", 1.0, tmp_path / "p.jpg", runner=lambda argv: seen.append(argv[0]))
    assert seen == [FP, FF, FF]
    assert slides.SlideRenderer(tmp_path).ffmpeg == FF


def test_older_names_and_path(monkeypatch):
    for k in ("DEMO_VIDEOS_FFMPEG", "DEMO_VIDEOS_FFPROBE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("FFMPEG", "/old/ffmpeg")
    monkeypatch.setenv("FFPROBE", "/old/ffprobe")
    assert (paths.ffmpeg_bin(), paths.ffprobe_bin()) == ("/old/ffmpeg", "/old/ffprobe")
    monkeypatch.delenv("FFMPEG")
    monkeypatch.delenv("FFPROBE")
    assert (paths.ffmpeg_bin(), paths.ffprobe_bin()) == ("ffmpeg", "ffprobe")


def _script(name):
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "bin" / name
    spec = importlib.util.spec_from_file_location(name.replace("-", "_").removesuffix(".py"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("names", [("DEMO_VIDEOS_FFMPEG", "DEMO_VIDEOS_FFPROBE"), ("FFMPEG", "FFPROBE"), None],
                         ids=["new-names", "older-names", "path"])
def test_the_standalone_scripts_find_the_binaries_as_the_pipeline_does(monkeypatch, tmp_path, names):
    # bin/qa-measure.py and bin/review-material.py run without the package, so they mirror
    # paths.ffmpeg_bin and paths.ffprobe_bin
    for k in ("DEMO_VIDEOS_FFMPEG", "DEMO_VIDEOS_FFPROBE", "FFMPEG", "FFPROBE"):
        monkeypatch.delenv(k, raising=False)
    if names:
        monkeypatch.setenv(names[0], FF)
        monkeypatch.setenv(names[1], FP)
    qa, rm = _script("qa-measure.py"), _script("review-material.py")
    want = (paths.ffmpeg_bin(), paths.ffprobe_bin())
    assert want == ((FF, FP) if names else ("ffmpeg", "ffprobe"))
    assert (qa.ffmpeg_bin(), qa.ffprobe_bin()) == want and rm.ffmpeg_bin() == want[0]
    seen: list[str] = []
    monkeypatch.setattr(subprocess, "run", _record(seen))
    for call in (lambda: qa.frame(tmp_path / "v.mp4", 1.0, tmp_path / "f.jpg"), lambda: qa.freezes(tmp_path / "v.mp4"),
                 lambda: qa.mp4_ffprobe(tmp_path / "v.mp4"), lambda: rm.frame(tmp_path / "v.mp4", 1.0, tmp_path / "f.jpg")):
        with pytest.raises(Ran):
            call()
    assert seen == [want[0], want[0], want[1], want[0]]
