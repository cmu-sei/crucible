"""`demo-videos splice` without media: the plan, scene matching, the narration check, the
published base and the helpers that need no ffmpeg."""

import json
import wave
from pathlib import Path

import pytest

from demo_videos import captions as C
from demo_videos import splice
from demo_videos.manifest import load_video

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "synthetic"


@pytest.fixture
def video():
    v, issues = load_video(FIXTURE / "video.yaml")
    assert v is not None and not [i for i in issues if i.level == "error"]
    return v


def base_timeline(ids=("title", "intro", "demo", "closing"), kinds=None, frames=(240, 420, 900, 180)):
    kinds = kinds or {"title": "slide", "intro": "slide", "demo": "app", "closing": "closing"}
    scenes, t = [], 0
    for sid, n in zip(ids, frames):
        scenes.append({"scene": sid, "kind": kinds.get(sid, "slide"), "title": sid.title(), "take": None,
                       "out_start": round(t / 30, 4), "out_end": round((t + n) / 30, 4)})
        t += n
    return {"format": 1, "video": "synthetic", "output": "assembly-check.mp4", "duration_s": round(t / 30, 4),
            "fps": 30, "scenes": scenes, "segments": [], "narration": [], "warnings": []}


def narration_of(video, timeline, keys):
    """Base narration entries: one per narrated beat, with the given key per (scene, beat)."""
    for s in video.scenes:
        for b in s.kept_beats:
            if not b.silent:
                timeline["narration"].append({"scene": s.id, "beat": b.id, "out_start": 1.0,
                                              "cache_key": keys[(s.id, b.id)], "duration_s": 3.0})
    return timeline


def all_keys(video):
    return {(s.id, b.id): f"key-{s.id}-{b.id}" for s in video.scenes for b in s.kept_beats if not b.silent}


# --- the plan ------------------------------------------------------------------------------

def test_plan_reuses_every_scene_but_the_named_ones(video):
    parts = splice.plan_splice(video, base_timeline(), ["intro"])
    assert [(p.scene, p.fresh) for p in parts] == [("title", False), ("intro", True), ("demo", False),
                                                   ("closing", False)]
    assert parts[2].span == (660, 1560)
    assert parts[3].span == (1560, 1740)


def test_plan_allows_a_new_scene_only_with_scene(video):
    tl = base_timeline(ids=("title", "demo", "closing"), frames=(240, 900, 180))
    with pytest.raises(splice.SpliceError, match=r"intro aren't in the base build.*--scene intro"):
        splice.plan_splice(video, tl, [])
    parts = splice.plan_splice(video, tl, ["intro"])
    assert [(p.scene, p.fresh, p.base is None) for p in parts][1] == ("intro", True, True)


def test_plan_cuts_a_scene_the_manifest_lost(video):
    """A scene taken out of video.yaml is cut: the others keep their base spans."""
    tl = base_timeline(ids=("title", "intro", "extra", "demo", "closing"), frames=(240, 420, 90, 900, 180))
    parts = splice.plan_splice(video, tl, ["intro"])
    assert [p.scene for p in parts] == ["title", "intro", "demo", "closing"]
    assert parts[2].span == (750, 1650)  # demo, after the cut scene in the base
    assert splice.dropped_scenes(video, tl) == ["extra"]
    assert splice.dropped_scenes(video, base_timeline()) == []


def test_plan_rejects_another_order(video):
    tl = base_timeline(ids=("intro", "title", "demo", "closing"))
    with pytest.raises(splice.SpliceError, match="another order"):
        splice.plan_splice(video, tl, ["intro"])


def test_plan_rejects_unknown_scenes_and_kind_changes(video):
    with pytest.raises(splice.SpliceError, match="no scene 'nope'"):
        splice.plan_splice(video, base_timeline(), ["nope"])
    tl = base_timeline(kinds={"title": "slide", "intro": "app", "demo": "app", "closing": "closing"})
    with pytest.raises(splice.SpliceError, match="intro is of kind slide now and was app in the base: add --scene intro"):
        splice.plan_splice(video, tl, [])
    assert splice.plan_splice(video, tl, ["intro"])[1].fresh  # re-assembled: its kind may change


def test_plan_rejects_a_timeline_with_gaps_or_another_rate(video):
    tl = base_timeline()
    tl["scenes"][2]["out_start"] = 23.0
    with pytest.raises(splice.SpliceError, match="back to back"):
        splice.plan_splice(video, tl, ["intro"])
    tl = base_timeline()
    tl["fps"] = 25
    with pytest.raises(splice.SpliceError, match="25 fps"):
        splice.plan_splice(video, tl, ["intro"])


# --- the narration check ---------------------------------------------------------------------

def test_narration_check_passes_when_keys_match(video):
    keys = all_keys(video)
    tl = narration_of(video, base_timeline(), keys)
    parts = splice.plan_splice(video, tl, ["intro"])
    now = {k: {v} for k, v in keys.items()}
    assert splice.check_narration(video, parts, tl, now) == ([], [])
    # a legacy key (FORMATS.md section 6) is the same narration
    now[("demo", "open")] = {"current-key", keys[("demo", "open")]}
    assert splice.check_narration(video, parts, tl, now) == ([], [])


def test_narration_check_names_the_changed_scene(video):
    keys = all_keys(video)
    tl = narration_of(video, base_timeline(), keys)
    parts = splice.plan_splice(video, tl, ["intro"])
    now = {k: {v} for k, v in keys.items()}
    now[("demo", "wait")] = {"new-text-key"}
    now[("intro", "concepts")] = {"also-changed"}  # re-assembled: not checked
    errors, warnings = splice.check_narration(video, parts, tl, now)
    assert len(errors) == 1 and not warnings
    assert "scene demo" in errors[0] and "wait" in errors[0] and "add --scene demo" in errors[0]
    parts = splice.plan_splice(video, tl, ["intro", "demo"])
    assert splice.check_narration(video, parts, tl, now) == ([], [])


def test_narration_check_warns_on_an_older_cut_of_the_same_words(video):
    keys = all_keys(video)
    tl = narration_of(video, base_timeline(), keys)
    parts = splice.plan_splice(video, tl, ["intro"])
    now = {k: {"recut-" + v} for k, v in keys.items()}  # every key moved with the cut revision
    old = {k: {v} for k, v in keys.items()}
    errors, warnings = splice.check_narration(video, parts, tl, now, old)
    assert not errors and len(warnings) == 2  # scenes title and demo are reused
    assert any("scene demo" in w and "older narration cut" in w and "--scene demo" in w for w in warnings)
    # and points at the way to re-voice it without a take
    assert any("demo-videos revoice --video synthetic --scene demo" in w for w in warnings)
    # without the older keys it is a change, which revoice can take on as well
    errors, _ = splice.check_narration(video, parts, tl, now)
    assert errors and any("demo-videos revoice --video synthetic" in e for e in errors)


def test_older_cut_keys_are_the_keys_before_the_cut_revision():
    from demo_videos import paths
    from demo_videos.narrate import beat_cache_key, load_preset, load_table, older_cut_keys
    from demo_videos.tts import prosody

    root = paths.find_root(FIXTURE)
    video, _ = load_video(FIXTURE / "video.yaml")
    voice, table = load_preset(root, video.voice), load_table(root)
    beat = video.scene("demo").beats[0]
    old = older_cut_keys(beat, voice, table)
    key, _, _ = beat_cache_key(beat, voice, table)
    assert key not in old and len(old) == 2 * (prosody.CUT_REVISION - 1)  # each with its legacy key
    assert splice.older_cut_keys(video, root, ["demo"])[("demo", "open")] == old


def test_narration_check_catches_added_and_silenced_beats(video):
    keys = all_keys(video)
    tl = narration_of(video, base_timeline(), keys)
    tl["narration"] = [n for n in tl["narration"] if n["beat"] != "result"]  # the base had it silent
    tl["narration"].append({"scene": "title", "beat": "gone", "cache_key": "x", "out_start": 1, "duration_s": 1})
    parts = splice.plan_splice(video, tl, ["intro"])
    errors, _ = splice.check_narration(video, parts, tl, {k: {v} for k, v in keys.items()})
    assert any("scene title" in e and "gone" in e for e in errors)
    assert any("scene demo" in e and "result" in e for e in errors)


def test_narration_check_compares_text_when_the_base_has_it(video):
    tl = base_timeline()
    for s in video.scenes:
        for b in s.kept_beats:
            tl["narration"].append({"scene": s.id, "beat": b.id, "out_start": 1, "text": "  " + b.text})
    parts = splice.plan_splice(video, tl, ["intro"])
    assert splice.check_narration(video, parts, tl, {}) == ([], [])
    tl["narration"][0]["text"] = "Something else entirely."
    errors, _ = splice.check_narration(video, parts, tl, {})
    assert len(errors) == 1 and "scene title" in errors[0]


def test_narration_check_warns_when_the_base_says_nothing(video):
    tl = base_timeline()
    tl["narration"] = [{"scene": s.id, "beat": b.id, "out_start": 1, "duration_s": 2}
                       for s in video.scenes for b in s.kept_beats]
    errors, warnings = splice.check_narration(video, splice.plan_splice(video, tl, ["intro"]), tl, {})
    assert not errors and len(warnings) == 2  # title and demo
    assert all("reused without checking" in w for w in warnings)


def test_narration_keys_match_the_narrators():
    from demo_videos import paths
    from demo_videos.narrate import beat_cache_key, load_preset, load_table

    root = paths.find_root(FIXTURE)
    video, _ = load_video(FIXTURE / "video.yaml")
    keys = splice.narration_keys(video, root, ["demo"])
    assert set(keys) == {("demo", "open"), ("demo", "wait"), ("demo", "result")}
    beat = video.scene("demo").beats[0]
    key, _, _ = beat_cache_key(beat, load_preset(root, video.voice), load_table(root))
    assert key in keys[("demo", "open")] and len(keys[("demo", "open")]) == 2  # current and legacy


# --- the base ----------------------------------------------------------------------------------

def test_load_base_finds_the_mp4_and_captions(tmp_path, video):
    (tmp_path / "timeline.json").write_text(json.dumps(base_timeline()))
    with pytest.raises(splice.SpliceError, match="no assembly-check.mp4"):
        splice.load_base(tmp_path, video)
    (tmp_path / "assembly-check.mp4").write_bytes(b"")
    (tmp_path / "assembly-check.vtt").write_text("WEBVTT\n")
    base = splice.load_base(tmp_path, video)
    assert base.mp4 == tmp_path / "assembly-check.mp4" and base.captions == tmp_path / "assembly-check.vtt"


def test_published_base_downloads_once_from_the_release(tmp_path, video, monkeypatch):
    root = tmp_path / "demo-videos"
    docs = tmp_path / "docs" / "assets" / "videos" / "synthetic"
    docs.mkdir(parents=True)
    root.mkdir()
    with pytest.raises(splice.SpliceError, match="no published timeline.*--base DIR"):
        splice.published_base(root, video, cache=tmp_path / "cache")
    tl = base_timeline()
    (docs / "timeline.json").write_text(json.dumps(tl))
    frames = {"n": 1740}
    monkeypatch.setattr(splice, "video_frames", lambda p: frames["n"] if p.is_file() else None)
    got = []

    def fetch(url, dest):
        got.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"mp4")

    monkeypatch.delenv(splice.RELEASE_URL_ENV, raising=False)
    base = splice.published_base(root, video, cache=tmp_path / "cache", download=fetch)
    assert got == [f"{splice.DEFAULT_RELEASE_URL}/assembly-check.mp4"]
    assert base.mp4 == tmp_path / "cache" / "published" / "synthetic" / "assembly-check.mp4"
    assert base.timeline == tl and base.source == got[0]
    splice.published_base(root, video, cache=tmp_path / "cache", download=fetch)
    assert len(got) == 1  # cached, and it matches the timeline
    monkeypatch.setenv(splice.RELEASE_URL_ENV, "https://example.invalid/fork/")
    splice.published_base(root, video, cache=tmp_path / "cache", download=fetch, refresh=True)
    assert got[-1] == "https://example.invalid/fork/assembly-check.mp4"
    splice.published_base(root, video, url="https://flag.invalid/x", cache=tmp_path / "cache", download=fetch,
                          refresh=True)
    assert got[-1] == "https://flag.invalid/x/assembly-check.mp4"
    frames["n"] = 1000  # the Release has another build than the docs' timeline (no `mp4`: frame count)
    with pytest.raises(splice.SpliceError, match="out of step"):
        splice.published_base(root, video, cache=tmp_path / "cache", download=fetch)


def test_the_default_base_is_the_latest_docs_release():
    assert splice.DEFAULT_RELEASE_URL == "https://github.com/cmu-sei/crucible/releases/latest/download"


def test_published_base_checks_the_download_against_the_committed_checksum(tmp_path, video, monkeypatch):
    import hashlib

    root = tmp_path / "demo-videos"
    docs = tmp_path / "docs" / "assets" / "videos" / "synthetic"
    docs.mkdir(parents=True)
    root.mkdir()
    good = b"the staged cut"
    tl = {**base_timeline(), "mp4": {"sha256": hashlib.sha256(good).hexdigest(), "size": len(good)}}
    (docs / "timeline.json").write_text(json.dumps(tl))
    monkeypatch.setattr(splice, "video_frames", lambda p: None)  # the checksum decides, not the frame count
    monkeypatch.delenv(splice.RELEASE_URL_ENV, raising=False)
    body = {"bytes": b"another cut"}
    got = []

    def fetch(url, dest):
        got.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body["bytes"])

    with pytest.raises(splice.SpliceError, match=r"(?s)sha256.*update your checkout.*--base DIR"):
        splice.published_base(root, video, cache=tmp_path / "cache", download=fetch)
    body["bytes"] = good
    base = splice.published_base(root, video, cache=tmp_path / "cache", download=fetch)
    assert base.mp4.read_bytes() == good and len(got) == 2
    splice.published_base(root, video, cache=tmp_path / "cache", download=fetch)
    assert len(got) == 2  # the cached copy has the committed checksum
    base.mp4.write_bytes(b"a stale cached cut")
    splice.published_base(root, video, cache=tmp_path / "cache", download=fetch)
    assert len(got) == 3 and base.mp4.read_bytes() == good


# --- helpers --------------------------------------------------------------------------------

def test_seek_rounds_up_to_the_microsecond():
    assert splice._seek_arg(0) == []
    assert splice._seek_arg(415) == ["-ss", "13.833334"]  # 13.8333333...: never below the frame
    assert splice._seek_arg(2093) == ["-ss", "69.766667"]
    assert splice._seek_arg(30) == ["-ss", "1.000000"]


def test_packets_in_is_relative_and_in_decode_order():
    pk = [splice.Packet(f, k, f"h{f}") for f, k in [(0, True), (2, False), (1, False), (3, True), (5, False), (4, False)]]
    assert splice.packets_in(pk, 3, 6) == [(0, "h3"), (2, "h5"), (1, "h4")]


def test_cut_audio_is_sample_exact_and_pads(tmp_path):
    src = tmp_path / "a.wav"
    with wave.open(str(src), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(b"".join(i.to_bytes(2, "little", signed=True) * 2 for i in range(5000)))
    out = tmp_path / "b.wav"
    assert splice.cut_audio(src, 1600, 3200, out) == 0
    with wave.open(str(out)) as w:
        assert w.getnframes() == 1600
        data = w.readframes(2)
    assert int.from_bytes(data[:2], "little", signed=True) == 1600
    assert splice.cut_audio(src, 3200, 6400, out) == 1400  # 1400 samples past the end: silence
    with wave.open(str(out)) as w:
        assert w.getnframes() == 3200


def test_parse_cues_reads_what_srt_and_vtt_write():
    cues = [C.Cue(1.41, 5.64, ("Gallery is part of Crucible,", "a framework.")), C.Cue(3661.5, 3662.0, ("x --> y",))]
    srt = C.parse_cues(C.srt_text(cues))
    assert srt == cues
    vtt = C.parse_cues(C.vtt_text(cues))
    assert [(c.start, c.end) for c in vtt] == [(1.41, 5.64), (3661.5, 3662.0)] and vtt[1].lines == ("x -> y",)
    crlf = "1\r\n00:00:01,410 --> 00:00:05,640\r\nA,\r\nB.\r\n\r\n"  # as ffmpeg writes a mov_text track
    assert C.parse_cues(crlf) == [C.Cue(1.41, 5.64, ("A,", "B."))]


def test_tidy_cues_trims_overlaps():
    cues = C.tidy_cues([C.Cue(5.0, 7.0, ("b",)), C.Cue(1.0, 5.4, ("a",)), C.Cue(7.0, 7.0, ("empty",))])
    assert cues == [C.Cue(1.0, 5.0, ("a",)), C.Cue(5.0, 7.0, ("b",))]


def test_the_timeline_names_only_a_public_base():
    # a private mirror's address (DEMO_VIDEOS_RELEASE_URL) or a local path never goes into the
    # timeline that `stage` commits to the public docs; the cmu-sei/crucible release does
    from demo_videos.splice import public_base

    gh = "https://github.com/cmu-sei/crucible/releases/latest/download/crucible-gallery.mp4"
    assert public_base(gh, "crucible-gallery.mp4") == gh
    assert public_base("https://mirror.internal.example/videos/crucible-gallery.mp4",
                       "crucible-gallery.mp4") == "crucible-gallery.mp4"
    assert public_base("https://github.com/someone/crucible/releases/download/x/crucible-gallery.mp4",
                       "crucible-gallery.mp4") == "crucible-gallery.mp4"
    assert public_base("/home/me/.data/base/gallery/crucible-gallery.mp4",
                       "crucible-gallery.mp4") == "crucible-gallery.mp4"
