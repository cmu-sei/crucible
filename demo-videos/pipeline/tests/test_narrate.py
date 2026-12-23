"""Narration: cache keys, the cache layout and narrate_beat with a fake engine (no Kokoro,
no ffmpeg)."""

import hashlib
import json
import math
import struct
import wave
from pathlib import Path

import pytest

from demo_videos import audio, narrate, tts
from demo_videos.manifest import Beat
from demo_videos.shared import Pronunciation
from demo_videos.text import PronunciationTable
from demo_videos.tts import SynthResult, SynthSentence
from demo_videos.tts.kokoro import DEFAULT_REVISION, engine_version

from .conftest import REPO

RATE = 24000


@pytest.fixture
def puck():
    return narrate.load_preset(REPO, "puck")


def write_tone(path: Path, speech_s: float, pad_s: float) -> int:
    """pad_s of silence, speech_s of a 220 Hz tone, pad_s of silence."""
    n_pad, n_sp = int(pad_s * RATE), int(speech_s * RATE)
    frames = [0] * n_pad + [int(8000 * math.sin(2 * math.pi * 220 * i / RATE)) for i in range(n_sp)] + [0] * n_pad
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{len(frames)}h", *frames))
    return len(frames)


class FakeEngine:
    name = "kokoro"
    startup_s = 0.0

    def __init__(self):
        self.calls = []

    def version(self, preset):
        return engine_version(preset)

    def synthesize(self, sentences, preset, work_dir):
        self.calls.append(list(sentences))
        out = []
        for i, s in enumerate(sentences):
            p = work_dir / f"s{i}.wav"
            n = write_tone(p, 0.02 * len(s), 0.1)
            out.append(SynthSentence(p, n, 0.1, 0.1 + 0.02 * len(s)))
        return SynthResult(out, [], 0.01)

    def close(self):
        pass


@pytest.fixture
def no_ffmpeg(monkeypatch):
    calls = []

    def fake_post(src, dst, chain, rate):
        calls.append(list(chain))
        Path(dst).write_bytes(Path(src).read_bytes())

    monkeypatch.setattr(audio, "apply_post_chain", fake_post)
    return calls


def test_cache_key_formula():
    key = narrate.cache_key("kokoro", "am_puck", 1.25, "Hi.", "v1", ["a=1", "b=2"], "p" * 64)
    expected = hashlib.sha256("kokoro|am_puck|1.25|Hi.|v1|a=1,b=2|".encode() + b"p" * 64).hexdigest()
    assert key == expected
    assert narrate.cache_key("kokoro", "am_puck", 1, "Hi.", "v1", [], "x") == \
        narrate.cache_key("kokoro", "am_puck", 1.0, "Hi.", "v1", [], "x")  # repr(float)


@pytest.mark.parametrize("field", range(7))
def test_cache_key_every_field_matters(field):
    base = ["kokoro", "am_puck", 1.25, "Hi.", "v1", ["a"], "x"]
    changed = list(base)
    changed[field] = {0: "other", 1: "af_x", 2: 1.0, 3: "Hello.", 4: "v2", 5: ["b"], 6: "y"}[field]
    assert narrate.cache_key(*base) != narrate.cache_key(*changed)


def test_engine_version_lists_enabled_options(puck):
    v = engine_version(puck)
    assert v.startswith(f"kokoro-0.9.4@{DEFAULT_REVISION[:12]}/cut3+passage(510),lead_in(Okay.),lead_words(3),")
    assert "onset_pitch(0.35,0.72)" in v
    puck.prosody["onset_pitch"]["enabled"] = False
    assert "onset_pitch" not in engine_version(puck)
    for opt in puck.prosody.values():
        opt["enabled"] = False
    assert engine_version(puck) == f"kokoro-0.9.4@{DEFAULT_REVISION[:12]}/cut3"


def test_beat_key_depends_on_text_table_and_options(puck):
    table = PronunciationTable([Pronunciation("CITE", "sight")])
    beat = Beat(id="b", text="Open CITE. Score it.")
    k1, sents, _ = narrate.beat_cache_key(beat, puck, table)
    assert sents == [("Open CITE.", "Open sight."), ("Score it.", "Score it.")]
    assert narrate.beat_cache_key(Beat(id="other", text="Open  CITE.\nScore it."), puck, table)[0] == k1
    assert narrate.beat_cache_key(beat, puck, PronunciationTable([Pronunciation("CITE", "site")]))[0] != k1
    assert narrate.beat_cache_key(Beat(id="b", text="Open CITE, score it."), puck, table)[0] != k1
    puck.prosody["comma_ms"]["value"] = 200
    assert narrate.beat_cache_key(beat, puck, table)[0] != k1


def test_narrate_beat_fills_and_hits_cache(tmp_path, puck, no_ffmpeg):
    eng = FakeEngine()
    table = PronunciationTable([Pronunciation("CITE", "sight")])
    beat = Beat(id="intro", text="CITE scores incidents. Teams compare their scores.")
    n1 = narrate.narrate_beat(beat, puck, table, tmp_path, engine=eng)
    assert not n1.cache_hit and n1.audio is not None and n1.audio.name == "audio.wav"
    entry = n1.audio.parent
    assert entry == tmp_path / "tts" / n1.cache_key[:2] / n1.cache_key
    assert sorted(p.name for p in entry.iterdir()) == ["audio.wav", "marks.json"]
    assert not [p for p in entry.parent.iterdir() if p.name.startswith(".tmp")]
    assert eng.calls == [["sight scores incidents.", "Teams compare their scores."]]
    assert no_ffmpeg == [puck.post, puck.post]  # the post chain runs per sentence

    marks = json.loads((entry / "marks.json").read_text())
    assert marks["format"] == 1 and marks["sample_rate"] == RATE and marks["voice"] == "am_puck"
    assert [s["text"] for s in marks["sentences"]] == ["CITE scores incidents.", "Teams compare their scores."]
    assert marks["sentences"][0]["spoken"] == "sight scores incidents."
    with wave.open(str(n1.audio)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2)
        assert abs(w.getnframes() / RATE - n1.duration_s) < 0.001
    s0, s1 = n1.marks
    # speech bounds come from the audio: 0.1 s of silence, then the tone
    assert abs(s0.start_s - 0.1) < 0.012 and abs(s0.end_s - (0.1 + 0.02 * 23)) < 0.012
    assert s0.end_s < s1.start_s < s1.end_s <= n1.duration_s

    n2 = narrate.narrate_beat(beat, puck, table, tmp_path, engine=eng)
    assert n2.cache_hit and n2.cache_key == n1.cache_key and n2.marks == n1.marks
    assert len(eng.calls) == 1


def test_silent_beat(tmp_path, puck):
    n = narrate.narrate_beat(Beat(id="quiet", text="  "), puck, [], tmp_path, engine=FakeEngine())
    assert n.silent and n.duration_s == 0 and n.marks == [] and n.cache_key is None
    assert not (tmp_path / "tts").exists()


def test_narrate_video_reports(repo, no_ffmpeg, tmp_path):
    from demo_videos.manifest import load_video

    video, _ = load_video(repo / "videos/_selftest/video.yaml", repo)
    eng = FakeEngine()
    r1 = narrate.narrate_video(video, repo, tmp_path / "cache", engine=eng)
    beats = sum(not b.silent for s in video.scenes for b in s.beats)  # the entry slate is silent
    assert (r1.hits, r1.misses) == (0, beats) and r1.rtf is not None
    r2 = narrate.narrate_video(video, repo, tmp_path / "cache", engine=eng)
    assert (r2.hits, r2.misses, r2.rtf) == (beats, 0, None)
    assert set(r2.narrations) == {(s.id, b.id) for s in video.scenes for b in s.beats}


def test_cli_narrate(repo, no_ffmpeg, tmp_path, monkeypatch, capsys):
    from demo_videos import cli

    monkeypatch.setattr(tts, "get_engine", lambda name: FakeEngine())
    rc = cli.main(["narrate", "--video", "_selftest", "--cache-dir", str(tmp_path / "c"),
                   "--captions", str(tmp_path / "out"), "--json", str(tmp_path / "r.json")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "0 hit(s), 5 miss(es)" in out and "real-time factor" in out
    assert (tmp_path / "out/demo-videos-selftest.vtt").read_text().startswith("WEBVTT\n")
    assert json.loads((tmp_path / "r.json").read_text())["misses"] == 5
    assert cli.main(["narrate", "--video", "_selftest", "--cache-dir", str(tmp_path / "c")]) == 0
    assert "5 hit(s), 0 miss(es)" in capsys.readouterr().out


def test_post_filter():
    f = audio.post_filter(["highpass=f=70", "alimiter=limit=0.95"], 1234)
    assert f == "highpass=f=70,alimiter=limit=0.95,apad,atrim=end_sample=1234"
