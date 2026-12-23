"""Real ffmpeg post chain and real Kokoro synthesis (marked `media`; ci/test.sh skips them).

Kokoro needs its venv (pipeline/bin/install-kokoro.sh; DEMO_VIDEOS_KOKORO_VENV) and the
weights (downloaded on first use into DEMO_VIDEOS_KOKORO_MODELS).
"""

import shutil
import wave

import pytest

from demo_videos import audio, narrate
from demo_videos.manifest import Beat, load_video
from demo_videos.tts import kokoro

from .conftest import REPO
from .test_narrate import write_tone

pytestmark = pytest.mark.media
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


def kokoro_available() -> bool:
    try:
        kokoro.python_for_worker()
        return True
    except kokoro.EngineError:
        return False


needs_kokoro = pytest.mark.skipif(not kokoro_available(), reason="needs the Kokoro venv")


@needs_ffmpeg
def test_post_chain_keeps_length_and_rate(tmp_path):
    preset = narrate.load_preset(REPO, "puck")
    n = write_tone(tmp_path / "in.wav", 0.8, 0.1)
    audio.apply_post_chain(tmp_path / "in.wav", tmp_path / "out.wav", preset.post, 24000)
    _, m, rate = audio.read_wav(tmp_path / "out.wav")
    assert (m, rate) == (n, 24000)


@needs_ffmpeg
@needs_kokoro
def test_kokoro_narrates_selftest(repo, tmp_path):
    video, _ = load_video(repo / "videos/_selftest/video.yaml", repo)
    r1 = narrate.narrate_video(video, repo, tmp_path)
    assert r1.misses == sum(1 for s in video.scenes for b in s.beats if b.text.strip())
    for n in r1.narrations.values():
        if n.silent:  # the entry slate
            continue
        with wave.open(str(n.audio)) as w:
            assert (w.getframerate(), w.getnchannels()) == (24000, 1)
        assert 0 <= n.marks[0].start_s < n.marks[-1].end_s <= n.duration_s
        for a, b in zip(n.marks, n.marks[1:]):
            assert a.end_s <= b.start_s
    r2 = narrate.narrate_video(video, repo, tmp_path)
    assert r2.misses == 0 and r2.hits == r1.misses


@needs_ffmpeg
@needs_kokoro
@pytest.mark.parametrize("off", ["passage", "lead_in", "onset_pitch", "all"])
def test_kokoro_options_can_be_turned_off(tmp_path, off):
    preset = narrate.load_preset(REPO, "puck")
    for name, opt in preset.prosody.items():
        if off in (name, "all"):
            opt["enabled"] = False
    beat = Beat(id="b", text="Gallery shows the cards, one per source. Teams read them.")
    n = narrate.narrate_beat(beat, preset, narrate.load_table(REPO), tmp_path)
    assert len(n.marks) == 2 and n.duration_s > 1.0
