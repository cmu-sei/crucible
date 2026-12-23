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
