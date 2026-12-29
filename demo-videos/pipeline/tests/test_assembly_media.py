"""Assembly with real ffmpeg (and headless Chromium for slides), on generated testsrc takes
and sine narration. Marked `media`: ci/test.sh skips these; run them where ffmpeg and
Playwright's Chromium are installed: `uv run pytest -m media`."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from demo_videos import assemble, testmedia
from demo_videos.locate import locate
from demo_videos.manifest import load_video

pytestmark = pytest.mark.media
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "synthetic"


def need(*bins):
    for b in bins:
        if not shutil.which(b):
            pytest.skip(f"{b} not installed")


def ffprobe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-show_chapters",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_freezedetect_finds_frozen_span(tmp_path):
    need("ffmpeg")
    clip = testmedia.make_clip(tmp_path / "c.mkv", 8.0, freezes=[(2.0, 5.0)])
    spans = assemble.detect_freezes(clip, 8.0)
    assert len(spans) == 1
    s, e = spans[0]
    assert s == pytest.approx(2.0, abs=0.1) and e == pytest.approx(5.0, abs=0.15)


def test_synthetic_assembly(tmp_path):
    need("ffmpeg", "ffprobe")
    pytest.importorskip("playwright")
    video, issues = load_video(FIXTURE / "video.yaml")
    assert video is not None and not [i for i in issues if i.level == "error"]
    takes = {s.id: testmedia.synthetic_take(tmp_path / "takes", video, s) for s in video.scenes if s.kind == "app"}
    narr = {(s.id, b.id): testmedia.sine_narration(s, b, tmp_path / "tts") for s in video.scenes for b in s.beats}
    out = tmp_path / "out"
    res = assemble.assemble_video(video, takes, narr, out, parallel=2)

    info = ffprobe(res.mp4)
    v = [s for s in info["streams"] if s["codec_type"] == "video"]
    a = [s for s in info["streams"] if s["codec_type"] == "audio"]
    sub = [s for s in info["streams"] if s["codec_type"] == "subtitle"]
    assert (v[0]["codec_name"], v[0]["width"], v[0]["height"], v[0]["avg_frame_rate"]) == ("h264", 1920, 1080, "30/1")
    assert v[0]["pix_fmt"] == "yuv420p"
    assert (a[0]["codec_name"], a[0]["sample_rate"], a[0]["channels"]) == ("aac", "48000", 2)
    assert sub[0]["codec_name"] == "mov_text" and sub[0]["disposition"]["default"] == 0
    assert [t for t in assemble.track_flags(res.mp4) if t[0] == "sbtl"] == [("sbtl", 2)]
    assert assemble.moov_before_mdat(res.mp4)
    assert [c["tags"]["title"] for c in info["chapters"]] == ["Title", "Concepts", "A synthetic demo", "Closing"]
    assert float(info["format"]["duration"]) == pytest.approx(res.duration_s, abs=0.1)
    assert int(v[0]["nb_frames"]) == round(res.duration_s * 30)

    timeline = json.loads(res.timeline.read_text())
    demo = next(s for s in timeline["scenes"] if s["scene"] == "demo")
    loc = locate(res.timeline, (demo["out_start"] + demo["out_end"]) / 2)
    assert loc.scene == "demo" and loc.take == takes["demo"].id
    assert res.srt.read_text().startswith("1\n") and res.vtt.read_text().startswith("WEBVTT")

    # unchanged inputs: every scene comes from the render cache
    before = {p: p.stat().st_mtime_ns for p in (out / ".work" / "scenes").rglob("video.mp4")}
    assemble.assemble_video(video, takes, narr, out, parallel=2)
    after = {p: p.stat().st_mtime_ns for p in (out / ".work" / "scenes").rglob("video.mp4")}
    assert before == after
