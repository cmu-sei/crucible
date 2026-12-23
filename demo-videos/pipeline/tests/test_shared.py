from demo_videos.shared import load_pronunciations, load_voices

from .conftest import REPO


def test_puck_preset():
    presets, issues = load_voices(REPO / "videos/_shared/voices.yaml")
    assert issues == []
    puck = presets["puck"]
    assert (puck.engine, puck.voice, puck.speed, puck.sample_rate) == ("kokoro", "am_puck", 1.25, 24000)
    for opt in ("passage", "lead_in", "lead_words", "style_len", "sentence_pause_ms", "comma_ms",
                "phrase_stretch", "onset_pitch"):
        assert puck.prosody_enabled(opt), opt
    assert puck.prosody["style_len"]["value"] == 250
    assert puck.prosody["onset_pitch"]["value"] == 0.35
    assert puck.post[0] == "highpass=f=70" and puck.post[-1] == "alimiter=limit=0.95"


def test_pronunciations_longest_first():
    entries, issues = load_pronunciations(REPO / "videos/_shared/pronunciations.yaml")
    assert issues == []
    table = {e.written: e.spoken for e in entries}
    assert table["CITE"] == "sight"
    assert table["MSEL"] == "measle"
    assert table["GHOSTS"] == "ghosts"
    assert table["HMI"] == "H M I"
    assert table["Monongahela"].startswith("[Monongahela](/")
    lengths = [len(e.written) for e in entries]
    assert lengths == sorted(lengths, reverse=True)


def test_voices_errors(tmp_path):
    p = tmp_path / "voices.yaml"
    p.write_text("presets:\n  x: {engine: espeak, voice: v, speed: 1, prosody: {passage: {}}}\n")
    _, issues = load_voices(p)
    msgs = [str(i) for i in issues]
    assert any("unknown engine 'espeak'" in m for m in msgs)
    assert any("needs 'enabled: true|false'" in m for m in msgs)
