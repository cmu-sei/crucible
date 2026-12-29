"""`demo-videos revoice`: new narration over a built video's picture, by holding frames
(demo_videos.revoice). The planner is pure: base timeline entries in, frame operations and
the scene's new timeline entries out."""

import pytest

from demo_videos import revoice

S0 = 30  # the scene starts 1 s into the video


def t(f):
    return round((S0 + f) / 30, 4)


def seg(beat, a, b, kind="footage", src=0.0):
    return {"out_start": t(a), "out_end": t(b), "scene": "s", "beat": beat, "kind": kind, "take": "tk",
            "src_start": src, "src_end": src if kind == "hold" else src + (b - a) / 30,
            "speed": 0.0 if kind == "hold" else 1.0}


def narr(beat, start_f, dur_s, key):
    return {"beat": beat, "out_start": t(start_f), "cache_key": key, "duration_s": dur_s, "scene": "s"}


# beat a: frames 0-150 (footage 0-120, hold 120-150), narration from 42 (fade in + lead) for 3.6 s
# beat b: frames 150-300 (fade 150-158, footage 158-300, no hold), narration from 150 for 4.0 s
# beat c: frames 300-450 (fade 300-308, footage 308-400, hold 400-450), narration from 300 for 3.5 s;
#         the scene's last 24 frames (426-450) are its fade out
SCENE = {"scene": "s", "kind": "app", "out_start": t(0), "out_end": t(450)}
SEGMENTS = [seg("a", 0, 120), seg("a", 120, 150, "hold", 4.0),
            seg("b", 150, 158, "fade"), seg("b", 158, 300, src=5.0),
            seg("c", 300, 308, "fade"), seg("c", 308, 400, src=10.0), seg("c", 400, 450, "hold", 13.0)]
NARRATION = [narr("a", 42, 3.6, "ka"), narr("b", 150, 4.0, "kb"), narr("c", 300, 3.5, "kc")]


def plan(new, hold_min=None):
    return revoice.plan_scene(SCENE, SEGMENTS, NARRATION, new, hold_min or {})


def frames_of(p):
    return [(round(s["out_start"] * 30), round(s["out_end"] * 30), s["beat"], s["kind"]) for s in p.segments]


def test_unchanged_narration_keeps_every_frame():
    p = plan({})
    assert p.frames == 450 and p.ops == [("keep", 0, 450)]
    assert frames_of(p) == [(0, 120, "a", "footage"), (120, 150, "a", "hold"), (150, 158, "b", "fade"),
                            (158, 300, "b", "footage"), (300, 308, "c", "fade"), (308, 400, "c", "footage"),
                            (400, 450, "c", "hold")]
    assert [(n["beat"], n["out_start"]) for n in p.narration] == [("a", 1.4), ("b", 5.0), ("c", 10.0)]


def test_longer_narration_extends_the_beats_trailing_hold():
    # a: 42 + 6.0 s = 222 > 150: 72 frames more, held at the end of a's hold
    p = plan({"a": (6.0, "ka2")})
    assert p.frames == 450 + 72
    assert p.ops == [("keep", 0, 150), ("hold", 149, 72), ("keep", 150, 450)]
    assert frames_of(p)[:3] == [(0, 120, "a", "footage"), (120, 222, "a", "hold"), (222, 230, "b", "fade")]
    n = {x["beat"]: x for x in p.narration}
    assert (n["a"]["cache_key"], n["a"]["duration_s"], n["a"]["out_start"]) == ("ka2", 6.0, 1.4)
    assert n["b"]["out_start"] == round(222 / 30, 4) and n["c"]["out_start"] == round(372 / 30, 4)
    assert [(b.beat, b.frames) for b in p.beats] == [("a", 72)]


def test_longer_narration_without_a_hold_adds_one_after_the_footage():
    # b: 150 + 5.5 s = 315 > 300: 15 frames of b's last frame, as a new hold segment
    p = plan({"b": (5.5, "kb2")})
    assert p.ops == [("keep", 0, 300), ("hold", 299, 15), ("keep", 300, 450)]
    got = frames_of(p)
    assert got[3:6] == [(158, 300, "b", "footage"), (300, 315, "b", "hold"), (315, 323, "c", "fade")]
    held = p.segments[4]
    assert held["speed"] == 0.0 and held["src_start"] == held["src_end"] == p.segments[3]["src_end"]


def test_narration_that_fits_the_window_changes_no_frames():
    p = plan({"b": (4.9, "kb2")})  # ends at frame 297, before 300
    assert p.frames == 450 and p.ops == [("keep", 0, 450)]
    assert [(b.beat, b.frames) for b in p.beats] == [("b", 0)]


def test_shorter_narration_drops_held_frames_only():
    # a: 42 + 2.0 s = 102: up to 48 frames of slack, but a's hold is only 30 frames
    p = plan({"a": (2.0, "ka2")})
    assert p.frames == 420
    assert p.ops == [("keep", 0, 120), ("keep", 150, 450)]
    assert frames_of(p)[:2] == [(0, 120, "a", "footage"), (120, 128, "b", "fade")]  # the hold is gone
    assert [(b.beat, b.frames) for b in p.beats] == [("a", -30)]


def test_shorter_narration_keeps_hold_min():
    # a: 2.0 s would drop 30 frames; hold_min_s 4.5 s keeps the beat at least 135 frames
    p = plan({"a": (2.0, "ka2")}, {"a": 4.5})
    assert p.frames == 435 and p.ops == [("keep", 0, 135), ("keep", 150, 450)]


def test_shorter_narration_without_a_hold_keeps_the_picture():
    p = plan({"b": (2.0, "kb2")})
    assert p.frames == 450 and p.ops == [("keep", 0, 450)]
    assert {x["beat"]: x["duration_s"] for x in p.narration}["b"] == 2.0


def test_the_last_beat_holds_before_the_fade_out():
    # c: 300 + 5.0 s = 450 > 426 (the fade out starts there): 24 frames of frame 425
    p = plan({"c": (5.0, "kc2")})
    assert p.frames == 474
    assert p.ops == [("keep", 0, 426), ("hold", 425, 24), ("keep", 426, 450)]
    assert frames_of(p)[-1] == (400, 474, "c", "hold")


def test_the_last_beat_drops_hold_before_the_fade_out_only():
    # c: 300 + 1.0 s = 330: the hold before the fade out is 400-426, so 26 frames go
    p = plan({"c": (1.0, "kc2")})
    assert p.frames == 424 and p.ops == [("keep", 0, 400), ("keep", 426, 450)]
    assert frames_of(p)[-1] == (400, 424, "c", "hold")


def test_several_beats_shift_together():
    p = plan({"a": (6.0, "ka2"), "b": (5.5, "kb2")})
    assert p.frames == 450 + 72 + 15
    assert p.ops == [("keep", 0, 150), ("hold", 149, 72), ("keep", 150, 300), ("hold", 299, 15),
                     ("keep", 300, 450)]
    assert {x["beat"]: x["out_start"] for x in p.narration}["c"] == round((300 + 87) / 30, 4)


def test_a_beat_the_base_never_narrated_is_refused():
    with pytest.raises(revoice.RevoiceError, match="new"):
        plan({"new": (1.0, "kn")})


def test_cli_refuses_a_video_without_a_scene_of_the_base(tmp_path, capsys):
    # the base has a scene video.yaml no longer has: splice would cut it, revoice must not
    import json
    from pathlib import Path

    from demo_videos import cli, testmedia
    from demo_videos.manifest import load_video

    fixture = Path(__file__).resolve().parent / "fixtures" / "synthetic"
    video, _ = load_video(fixture / "video.yaml")
    ids = [s.id for s in video.scenes]
    ids = ids[:2] + ["gone"] + ids[2:] + ["closing"]
    scenes, narration = [], []
    for i, sid in enumerate(ids):
        scenes.append({"scene": sid, "kind": "slide", "out_start": float(i), "out_end": float(i + 1)})
        if sid in ("gone", "closing"):
            continue
        sc = video.scene(sid)
        scenes[-1]["kind"] = sc.kind
        for b in sc.kept_beats:
            n = testmedia.sine_narration(sc, b, tmp_path / "cache" / "fake-tts")
            narration.append({"scene": sid, "beat": b.id, "out_start": float(i), "duration_s": n.duration_s,
                              "cache_key": n.cache_key})
    scenes[-1]["kind"] = "closing"
    base = tmp_path / "base"
    base.mkdir()
    (base / "timeline.json").write_text(json.dumps({
        "format": 1, "fps": 30, "output": "assembly-check.mp4", "duration_s": float(len(ids)),
        "scenes": scenes, "segments": [], "narration": narration}))
    (base / "assembly-check.mp4").write_bytes(b"")
    out = tmp_path / "out"
    rc = cli.main(["revoice", "--video", str(fixture), "--base", str(base), "--cache", str(tmp_path / "cache"),
                   "--fake-narration", "--out", str(out)])
    err = capsys.readouterr().err
    assert rc == 2 and "gone" in err and "splice" in err
    assert not out.exists()


def test_cli_synthesizes_only_the_changed_beats(tmp_path, monkeypatch, capsys):
    # an unchanged beat of a revoiced scene needs no synthesis: its audio and captions come
    # from the cache when it has the base's WAV, else from the base
    import json
    import shutil
    from pathlib import Path

    import yaml

    from demo_videos import cli, narrate, paths, splice, testmedia
    from demo_videos.manifest import load_video

    fixture = Path(__file__).resolve().parent / "fixtures" / "synthetic"
    vdir = tmp_path / "videos" / "synthetic"
    shutil.copytree(fixture, vdir)
    video, _ = load_video(vdir / "video.yaml")
    keys = splice.narration_keys(video, paths.find_root())  # what the base spoke: the words as they are
    doc = yaml.safe_load((vdir / "video.yaml").read_text())
    demo = next(s for s in doc["scenes"] if s["id"] == "demo")
    next(b for b in demo["beats"] if b["id"] == "wait")["text"] = "The second beat now says something else."
    (vdir / "video.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    video, _ = load_video(vdir / "video.yaml")

    scenes, segments, narration = [], [], []
    for i, sc in enumerate(video.scenes):
        a = 10.0 * i
        scenes.append({"scene": sc.id, "kind": sc.kind, "out_start": a, "out_end": a + 10})
        beats = sc.kept_beats
        for j, b in enumerate(beats):
            s0, s1 = a + 10 * j / len(beats), a + 10 * (j + 1) / len(beats)
            segments.append({"scene": sc.id, "beat": b.id, "kind": "footage", "out_start": round(s0, 4),
                             "out_end": round(s1, 4), "speed": 1.0})
            if not b.silent:
                narration.append({"scene": sc.id, "beat": b.id, "out_start": round(s0, 4), "duration_s": 1.0,
                                  "cache_key": sorted(keys[(sc.id, b.id)])[0]})
    n = len(video.scenes)
    scenes.append({"scene": "closing", "kind": "closing", "out_start": 10.0 * n, "out_end": 10.0 * n + 5})
    base = tmp_path / "base"
    base.mkdir()
    (base / "timeline.json").write_text(json.dumps({
        "format": 1, "fps": 30, "output": "assembly-check.mp4", "duration_s": 10.0 * n + 5,
        "scenes": scenes, "segments": segments, "narration": narration}))
    (base / "assembly-check.mp4").write_bytes(b"")

    asked = []
    scene_of = {b.id: sc for sc in video.scenes for b in sc.kept_beats}

    def fake_narrate_beat(beat, voice, table, cache, engine=None):
        # the real narrate_video, with only the synthesis of one beat stubbed out
        asked.append((scene_of[beat.id].id, beat.id))
        return testmedia.sine_narration(scene_of[beat.id], beat, tmp_path / "tts")

    got = {}

    def fake_splice_video(video, base, fresh, takes, narrations, out, **kw):
        got.update(narrations=narrations, revoiced=kw["revoiced"])
        raise splice.SpliceError("stop here")

    monkeypatch.setattr(narrate, "narrate_beat", fake_narrate_beat)
    monkeypatch.setattr(splice, "splice_video", fake_splice_video)
    rc = cli.main(["revoice", "--video", str(vdir), "--base", str(base), "--cache", str(tmp_path / "cache"),
                   "--out", str(tmp_path / "out")])
    assert rc == 1 and "stop here" in capsys.readouterr().err
    assert asked == [("demo", "wait")]
    assert set(got["narrations"]) == {("demo", "wait")} and list(got["revoiced"]) == ["demo"]
