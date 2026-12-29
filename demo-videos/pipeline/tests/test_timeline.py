"""Timeline math with synthetic events and freeze lists (no ffmpeg)."""

import json

import pytest

from demo_videos import timeline as tl
from demo_videos.locate import locate, locate_in

FPS = tl.FPS
LEAD = tl.FADE_IN_S + tl.LEAD_S  # before the first narration


def ev(t0, t1, beat, action, **detail):
    return {"t_start": t0, "t_end": t1, "beat": beat, "action": action, "detail": detail}


def with_seq(events):
    return [{"seq": i, **e} for i, e in enumerate(events)]


def footage(plan, beat=None):
    return [p for p in plan.pieces if p.kind == "footage" and (beat is None or p.beat == beat)]


def kept_spans(plan, beat=None):
    return [(p.src_start, p.src_end) for p in footage(plan, beat)]


def one_beat(duration, narration_s, events=(), timelapse=False, hold_min_s=0.0, **kw):
    evs = with_seq([ev(0.0, 0.0, "b", "beat"), *events])
    return tl.plan_app_scene("s", "S", "take1", evs, duration, [tl.BeatSpec("b", narration_s, hold_min_s, timelapse)], **kw)


# --- spans ------------------------------------------------------------------------------

def test_span_arithmetic():
    assert tl.merge_spans([(3, 4), (0, 1), (0.5, 2), (5, 5)]) == [(0, 2), (3, 4)]
    assert tl.subtract_spans([(0, 10)], [(2, 3), (2.5, 4), (9, 12)]) == [(0, 2), (4, 9)]
    assert tl.clip_spans([(-1, 2), (8, 12)], 0, 10) == [(0, 2), (8, 10)]


def test_beat_windows_end_at_next_beat_and_duration():
    evs = with_seq([ev(0.5, 0.5, "a", "beat"), ev(0.6, 1.0, "a", "click"), ev(4.0, 4.0, "b", "beat")])
    assert tl.beat_windows(evs, 9.0) == [tl.BeatWindow("a", 0.5, 4.0), tl.BeatWindow("b", 4.0, 9.0)]


# --- fit: speed-up, clamping, padding ---------------------------------------------------

def test_speed_up_to_fit_narration():
    # 20 s of footage, 8 s narration: target = 8 + 1.4 lead + 0.8 fade out = 10.2 s -> ~1.96x
    plan = one_beat(20.0, 8.0)
    (p,) = footage(plan)
    assert p.speed == pytest.approx(20.0 / 10.2, rel=0.01)
    assert plan.frames == tl.frames(10.2)
    assert not plan.warnings


def test_speed_up_clamped_at_2x_with_warning():
    plan = one_beat(40.0, 5.0)
    (p,) = footage(plan)
    assert p.speed == tl.MAX_SPEED
    assert plan.frames == tl.frames(20.0)  # longer than the narration
    assert any("clamped to 2x" in w for w in plan.warnings)


def test_timelapse_allows_8x():
    plan = one_beat(40.0, 5.0, timelapse=True)
    (p,) = footage(plan)
    assert p.speed == pytest.approx(40.0 / 7.2, rel=0.01)
    assert not plan.warnings
    plan = one_beat(100.0, 5.0, timelapse=True)
    assert footage(plan)[0].speed == tl.MAX_SPEED_TIMELAPSE
    assert any("clamped to 8x" in w for w in plan.warnings)


def test_short_footage_is_padded_with_last_frame():
    plan = one_beat(3.0, 6.0)
    (p,) = footage(plan)
    assert p.speed == 1.0
    pad = plan.pieces[-1]
    assert pad.kind == "hold" and pad.pad
    assert pad.src_start == pytest.approx(3.0 - 1 / FPS, abs=1e-3)
    assert plan.frames == tl.frames(6.0 + LEAD + tl.FADE_OUT_S)


def test_hold_min_s_wins_over_shorter_narration():
    plan = one_beat(2.0, 1.0, hold_min_s=5.0)
    assert plan.frames == tl.frames(5.0 + LEAD + tl.FADE_OUT_S)


def test_silent_beat_keeps_natural_length():
    plan = one_beat(12.0, 0.0)
    assert footage(plan)[0].speed == 1.0
    assert plan.frames == tl.frames(12.0)
    assert plan.narration == []


def test_narration_placement_and_beat_crossfades():
    evs = with_seq([ev(0, 0, "a", "beat"), ev(5, 5, "b", "beat")])
    beats = [tl.BeatSpec("a", 3.0), tl.BeatSpec("b", 4.0)]
    plan = tl.plan_app_scene("s", "S", "t", evs, 10.0, beats)
    a, b = plan.narration
    assert a["out_start"] == pytest.approx(LEAD)
    # beat b starts with a 0.25 s crossfade, after beat a's narration ends
    first_b = next(p for p in plan.pieces if p.beat == "b")
    assert first_b.join == "xfade" and first_b.overlap == tl.frames(tl.BEAT_FADE_S)
    assert b["out_start"] == pytest.approx(first_b.out_frame / FPS)
    assert b["out_start"] >= a["out_start"] + 3.0 - 1e-6
    assert plan.frames / FPS >= b["out_start"] + 4.0 + tl.FADE_OUT_S - 1e-6


# --- removals: hidden, cuts, freezes, keep, settle -------------------------------------

def test_hidden_span_removed_with_xfade():
    plan = one_beat(10.0, 0.0, [ev(3.0, 5.0, "b", "hidden")])
    assert kept_spans(plan) == [(0.0, 3.0), (5.0, 10.0)]
    second = footage(plan)[1]
    assert second.join == "xfade" and second.overlap == tl.frames(tl.XFADE_CUT_S)


def test_freeze_removed_with_hard_cut():
    plan = one_beat(10.0, 0.0, freezes=[(3.0, 6.0)])
    assert kept_spans(plan) == [(0.0, 3.0), (6.0, 10.0)]
    assert footage(plan)[1].join == "hard" and footage(plan)[1].overlap == 0


def test_freeze_inside_keep_span_is_kept():
    plan = one_beat(10.0, 0.0, [ev(2.5, 7.0, "b", "keep")], freezes=[(3.0, 6.0)])
    assert kept_spans(plan) == [(0.0, 10.0)]


def test_freeze_partly_in_keep_span_cut_outside_only():
    plan = one_beat(12.0, 0.0, [ev(2.0, 4.0, "b", "keep")], freezes=[(3.0, 9.0)])
    assert kept_spans(plan) == [(0.0, 4.0), (9.0, 12.0)]


def test_settle_time_around_actions_is_exempt():
    # a click ending at 4.0 protects the freeze until 5.2; the rest of the freeze goes
    plan = one_beat(12.0, 0.0, [ev(3.5, 4.0, "b", "click")], freezes=[(4.0, 9.0)])
    assert kept_spans(plan) == [(0.0, 5.2), (9.0, 12.0)]
    # a wait is not an action that needs settling
    plan = one_beat(12.0, 0.0, [ev(3.5, 9.0, "b", "wait")], freezes=[(4.0, 9.0)])
    assert kept_spans(plan) == [(0.0, 4.0), (9.0, 12.0)]


def test_edits_cut_and_hold_are_beat_relative():
    evs = [ev(2.0, 2.0, "c", "beat")]
    edits = {"cuts": [{"beat": "c", "start": 1.0, "end": 2.0}],
             "holds": [{"beat": "c", "at": 4.0, "duration_s": 1.5}, {"beat": "zzz", "at": 0, "duration_s": 1}]}
    full = with_seq([ev(0.0, 0.0, "b", "beat"), *evs])
    beats = [tl.BeatSpec("b"), tl.BeatSpec("c")]
    plan = tl.plan_app_scene("s", "S", "t", full, 10.0, beats, edits=edits)
    assert kept_spans(plan, "c") == [(2.0, 3.0), (4.0, 6.0), (6.0, 10.0)]
    hold = next(p for p in plan.pieces if p.kind == "hold" and not p.pad)
    assert hold.src_start == pytest.approx(6.0) and hold.frames == tl.frames(1.5)
    assert any("zzz" in w for w in plan.warnings)


def test_footage_shorter_than_min_piece_dropped():
    plan = one_beat(10.0, 2.0, [ev(0.1, 9.9, "b", "hidden")])
    # both 0.1 s scraps are dropped: the narration plays over a still
    assert footage(plan) == []
    assert {p.kind for p in plan.pieces} == {"hold"}
    assert plan.frames == tl.frames(2.0 + LEAD + tl.FADE_OUT_S)
    # a silent beat with nothing left disappears
    assert one_beat(10.0, 0.0, [ev(0.1, 9.9, "b", "hidden")]).pieces == []


def test_speed_counts_only_kept_footage():
    # 30 s window, 12 s hidden: 18 s left for a 8 s narration
    plan = one_beat(30.0, 8.0, [ev(5.0, 17.0, "b", "hidden")])
    target = 8.0 + LEAD + tl.FADE_OUT_S
    xf = tl.XFADE_CUT_S
    assert footage(plan)[0].speed == pytest.approx(18.0 / (target + xf), rel=0.02)


# --- slides and timeline.json ----------------------------------------------------------

def test_slide_scene_crossfades_and_minimum():
    slides = [(tl.BeatSpec("one", 2.0), {"template": "t"}), (tl.BeatSpec("two"), {"template": "t"})]
    plan = tl.plan_slide_scene("intro", "Intro", slides)
    one, two = plan.pieces
    assert two.overlap == tl.frames(tl.SLIDE_XFADE_S)
    assert one.slide == {"template": "t"}
    assert plan.frames == tl.frames(2.0 + LEAD + tl.SLIDE_MIN_S + tl.FADE_OUT_S)


def test_closing_length():
    assert tl.plan_closing({"template": "slides/closing.html", "vars": {}}).frames == tl.frames(tl.CLOSING_S)


def _video_timeline():
    title = tl.plan_slide_scene("title", "Title", [(tl.BeatSpec("card", 3.0), {"template": "x"})])
    evs = with_seq([ev(0, 0, "a", "beat"), ev(2.0, 4.0, "a", "hidden"), ev(6, 6, "b", "beat")])
    app = tl.plan_app_scene("app", "App", "take1", evs, 14.0, [tl.BeatSpec("a", 2.0), tl.BeatSpec("b", 3.0)],
                            freezes=[(9.0, 11.0)])
    closing = tl.plan_closing({"template": "c", "vars": {}})
    return tl.build_timeline("vid", "vid.mp4", [title, app, closing])


def test_timeline_covers_without_gaps():
    t = _video_timeline()
    assert [s["scene"] for s in t["scenes"]] == ["title", "app", "closing"]
    assert t["scenes"][0]["out_start"] == 0 and t["scenes"][-1]["out_end"] == t["duration_s"]
    for a, b in zip(t["scenes"], t["scenes"][1:]):
        assert a["out_end"] == b["out_start"]
    segs = t["segments"]
    assert segs[0]["out_start"] == 0 and segs[-1]["out_end"] == pytest.approx(t["duration_s"])
    for a, b in zip(segs, segs[1:]):
        assert a["out_end"] == pytest.approx(b["out_start"], abs=1e-3)
        assert b["out_end"] > b["out_start"]
    kinds = {s["kind"] for s in segs}
    assert {"slide", "footage", "fade"} <= kinds
    json.dumps(t)


def test_footage_segments_follow_src_formula():
    t = _video_timeline()
    for s in t["segments"]:
        if s["kind"] == "footage":
            dur = s["out_end"] - s["out_start"]
            assert s["src_end"] - s["src_start"] == pytest.approx(dur * s["speed"], abs=0.05)
            assert s["src_start"] >= s["beat_src_start"]


def test_locate(tmp_path):
    t = _video_timeline()
    p = tmp_path / "timeline.json"
    tl.write_timeline(p, t)
    seg = next(s for s in t["segments"] if s["kind"] == "footage" and s["beat"] == "b")
    mid = (seg["out_start"] + seg["out_end"]) / 2
    loc = locate(p, mid)
    assert (loc.scene, loc.beat, loc.take, loc.segment_kind) == ("app", "b", "take1", "footage")
    assert loc.source_s == pytest.approx(seg["src_start"] + (mid - seg["out_start"]) * seg["speed"], abs=1e-3)
    assert loc.beat_offset_s == pytest.approx(loc.source_s - 6.0, abs=1e-3)
    assert locate_in(t, 0.5).segment_kind == "slide"
    assert locate_in(t, t["duration_s"]).scene == "closing"
    with pytest.raises(ValueError):
        locate_in(t, t["duration_s"] + 1)


@pytest.mark.parametrize("newest", ["out", "splice", "published", "docs"])
def test_cli_locate_reads_the_newest_timeline(tmp_path, monkeypatch, capsys, newest):
    import os

    from demo_videos import cli

    root = tmp_path / "demo-videos"
    (root / "videos").mkdir(parents=True)
    monkeypatch.setenv("DEMO_VIDEOS_ROOT", str(root))
    monkeypatch.setenv("DEMO_VIDEOS_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("DEMO_VIDEOS_PUBLISHED", str(tmp_path / "pub"))
    where = {"out": tmp_path / "data" / "out" / "v", "splice": tmp_path / "data" / "splice" / "v",
             "published": tmp_path / "pub" / "v" / "latest", "docs": tmp_path / "docs" / "assets" / "videos" / "v"}
    for i, (name, d) in enumerate(where.items()):
        d.mkdir(parents=True)
        tl.write_timeline(d / "timeline.json", _video_timeline())
        t = 2_000_000_000 if name == newest else 1_000_000_000 + i
        os.utime(d / "timeline.json", (t, t))
    assert cli.main(["locate", "v", "0:01"]) == 0
    out = capsys.readouterr().out
    assert str(where[newest] / "timeline.json") in out
    assert "scene" in out
