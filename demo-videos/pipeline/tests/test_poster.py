"""Posters: the frame time from timeline.json, ensure_poster(s), and the site's use of them."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from demo_videos import poster, render
from demo_videos.site import render_index_html


def _seg(scene, beat, kind, a, b):
    return {"scene": scene, "beat": beat, "kind": kind, "out_start": a, "out_end": b}


def _timeline(title_beats=(("entry", 0.0, 4.0), ("card", 4.5, 12.0)), duration=60.0):
    segs = []
    for i, (beat, a, b) in enumerate(title_beats):
        if i:  # the crossfade into this beat carries its id
            segs.append(_seg("title", beat, "fade", a - 0.5, a))
        segs.append(_seg("title", beat, "slide", a, b))
    end = segs[-1]["out_end"]
    segs.append(_seg("app", "overview", "footage", end, duration))
    return {"format": 1, "duration_s": duration,
            "scenes": [{"scene": "title", "kind": "slide", "out_start": 0.0, "out_end": end},
                       {"scene": "app", "kind": "app", "out_start": end, "out_end": duration}],
            "segments": segs}


def test_poster_time_is_the_middle_of_the_title_card():
    assert poster.poster_time(_timeline()) == pytest.approx((4.5 + 12.0) / 2)


def test_poster_time_skips_the_fade_in():
    # a card that starts the scene: the middle of what's left after the fade in
    tl = _timeline(title_beats=(("card", 0.0, 4.0),))
    assert poster.poster_time(tl) == pytest.approx((poster.FADE_IN_S + 4.0) / 2)


def test_poster_time_falls_back_to_the_first_slide_after_the_entry_slate():
    tl = _timeline(title_beats=(("entry", 0.0, 4.0), ("intro", 4.5, 10.5), ("more", 11.0, 15.0)))
    assert poster.poster_time(tl) == pytest.approx(7.5)


def test_poster_time_falls_back_to_a_tenth_of_the_duration():
    tl = _timeline(title_beats=(("entry", 0.0, 4.0),), duration=80.0)
    assert poster.poster_time(tl) == pytest.approx(8.0)
    assert poster.poster_time({"duration_s": 31.5}) == pytest.approx(3.15)
    assert poster.poster_time({}) is None
    assert poster.poster_time({"segments": "junk", "scenes": None, "duration_s": "x"}) is None


def test_poster_time_of_the_selftest_shape():
    # the FORMATS.md example: one title slide segment per beat, no `card` beat named
    tl = {"duration_s": 41.27, "scenes": [{"scene": "title", "out_start": 0.0, "out_end": 6.1}],
          "segments": [_seg("title", "card", "slide", 0.0, 6.1), _seg("s", "b", "footage", 6.1, 41.27)]}
    assert poster.poster_time(tl) == pytest.approx((0.8 + 6.1) / 2)


class FakeFfmpeg:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, argv):
        self.calls.append(argv)
        if self.fail:
            raise subprocess.CalledProcessError(1, argv, stderr=b"moov atom not found")
        Path(argv[-1]).write_bytes(b"\xff\xd8jpeg")


def _build(pub: Path, vid="v", h="abc", state="done", timeline=None) -> Path:
    d = pub / vid / h
    d.mkdir(parents=True)
    files = {"mp4": "v.mp4", "timeline": "timeline.json", "log": "build.log"}
    (d / "v.mp4").write_bytes(b"mp4")
    (d / "timeline.json").write_text(json.dumps(timeline or _timeline()))
    (d / "status.json").write_text(json.dumps({"state": state, "hash": h, "files": files if state == "done" else {}}))
    return d


def test_ensure_poster_extracts_one_frame_at_the_card(tmp_path):
    d = _build(tmp_path)
    ff = FakeFfmpeg()
    assert poster.ensure_poster(d, {"mp4": "v.mp4", "timeline": "timeline.json"}, runner=ff) == "poster.jpg"
    assert (d / "poster.jpg").read_bytes() == b"\xff\xd8jpeg"
    (argv,) = ff.calls
    assert argv[argv.index("-ss") + 1] == "8.250"
    assert argv[argv.index("-frames:v") + 1] == "1"
    assert "scale=1280:-2" in argv
    # present: skipped
    assert poster.ensure_poster(d, {"mp4": "v.mp4"}, runner=ff) == "poster.jpg"
    assert len(ff.calls) == 1
    assert not list(d.glob(".*part*"))


def test_ensure_posters_records_done_builds_only(tmp_path):
    done = _build(tmp_path, h="done1")
    failed = _build(tmp_path, h="bad1", state="failed")
    (tmp_path / "v" / "latest").symlink_to("done1")
    ff = FakeFfmpeg()
    assert poster.ensure_posters(tmp_path, runner=ff) == 1
    assert len(ff.calls) == 1
    st = json.loads((done / "status.json").read_text())
    assert st["files"]["poster"] == "poster.jpg" and st["files"]["mp4"] == "v.mp4"
    assert not (failed / "poster.jpg").exists()
    mp4 = (done / "v.mp4").read_bytes()
    assert poster.ensure_posters(tmp_path, runner=ff) == 0  # nothing left to do
    assert len(ff.calls) == 1
    assert (done / "v.mp4").read_bytes() == mp4  # the video is untouched


def test_a_poster_failure_is_logged_and_not_retried(tmp_path, capsys):
    d = _build(tmp_path)
    ff = FakeFfmpeg(fail=True)
    assert poster.ensure_posters(tmp_path, runner=ff) == 0
    assert "no poster" in capsys.readouterr().err
    assert not (d / "poster.jpg").exists()
    assert "moov atom" in (d / poster.FAILED).read_text()
    assert "poster" not in json.loads((d / "status.json").read_text())["files"]
    poster.ensure_posters(tmp_path, runner=ff)
    assert len(ff.calls) == 1  # remembered: no ffmpeg on every site write
    assert poster.ensure_poster(d, {"mp4": "v.mp4"}, runner=FakeFfmpeg(), retry_failed=True) == "poster.jpg"
    assert not (d / poster.FAILED).exists()


def test_a_missing_ffmpeg_or_timeline_never_raises(tmp_path, monkeypatch):
    d = _build(tmp_path)
    (d / "timeline.json").write_text("{not json")
    monkeypatch.setenv("FFMPEG", str(tmp_path / "no-such-ffmpeg"))
    assert poster.ensure_poster(d, {"mp4": "v.mp4", "timeline": "timeline.json"}) is None
    assert poster.ensure_poster(tmp_path, {}) is None  # no mp4: nothing to do, no marker
    assert not (tmp_path / poster.FAILED).exists()


def _index(files):
    b = {"hash": "abc", "state": "done", "path": "v/abc/", "files": files, "duration_s": 10.0}
    return {"videos": [{"id": "v", "title": "V", "in_repo": True, "hash": "abc", "state": "done",
                        "current": b, "latest": b, "builds": [b]}]}


def test_site_uses_the_poster_when_there_is_one():
    html = render_index_html(_index({"mp4": "v.mp4", "poster": "poster.jpg"}))
    assert '<video controls preload="none" poster="v/abc/poster.jpg" src="v/abc/v.mp4">' in html
    html = render_index_html(_index({"mp4": "v.mp4"}))
    assert '<video controls preload="none" src="v/abc/v.mp4">' in html
    assert "poster=" not in html


def test_index_lists_a_poster_on_disk(env_pub):
    root, pub = env_pub
    d = _build(pub, vid="_selftest", h="old1")
    (d / "poster.jpg").write_bytes(b"jpg")
    st = json.loads((d / "status.json").read_text())
    st["files"].pop("poster", None)
    (d / "status.json").write_text(json.dumps(st))
    index = render.build_index(root, pub)
    (v,) = [v for v in index["videos"] if v["id"] == "_selftest"]
    assert v["builds"][0]["files"]["poster"] == "poster.jpg"


def test_write_site_survives_a_poster_crash(env_pub, monkeypatch):
    root, pub = env_pub
    _build(pub, vid="_selftest", h="old1")

    def boom(*a, **k):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(render, "ensure_posters", boom)
    render.write_site(root, pub)
    assert (pub / "index.html").is_file()


def test_write_site_makes_posters_for_old_builds_without_changing_hashes(env_pub, monkeypatch):
    root, pub = env_pub
    from demo_videos.render import find_videos
    before = [c.hash for c in find_videos(root)]
    d = _build(pub, vid="_selftest", h="old1")
    render.set_latest(pub / "_selftest", "old1")
    ff = FakeFfmpeg()
    real = poster.ensure_posters
    monkeypatch.setattr(render, "ensure_posters", lambda pub: real(pub, runner=ff))
    render.write_site(root, pub)
    assert (d / "poster.jpg").is_file() and len(ff.calls) == 1
    assert 'poster="_selftest/old1/poster.jpg"' in (pub / "index.html").read_text()
    assert [c.hash for c in find_videos(root)] == before


@pytest.fixture
def env_pub(repo, tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("DEMO_VIDEOS_DATA", str(data))
    monkeypatch.delenv("DEMO_VIDEOS_PUBLISHED", raising=False)
    pub = data / "published"
    pub.mkdir(parents=True)
    return repo, pub


@pytest.mark.media
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_real_ffmpeg_poster(tmp_path):
    from demo_videos.testmedia import make_clip

    d = tmp_path / "b"
    make_clip(d / "v.mp4", 3.0, size="640x360")
    (d / "timeline.json").write_text(json.dumps({"duration_s": 3.0}))
    assert poster.ensure_poster(d, {"mp4": "v.mp4", "timeline": "timeline.json"}) == "poster.jpg"
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                          str(d / "poster.jpg")], capture_output=True, text=True, check=True).stdout.strip()
    assert out == "1280,720"


def test_poster_time_is_the_middle_of_the_given_title_beat():
    # the platform video's title is its entry slate, the first beat, which the default skips
    tl = _timeline(title_beats=(("entry", 0.0, 8.0), ("exercise", 8.5, 20.0)))
    for s in tl["segments"] + tl["scenes"]:
        s["scene"] = "opening" if s["scene"] == "title" else s["scene"]
    t = poster.poster_time(tl, beat=("opening", "entry"))
    assert t == round((poster.FADE_IN_S + 8.0) / 2, 3)


def test_poster_time_of_a_title_beat_the_timeline_lacks_is_none():
    assert poster.poster_time(_timeline(), beat=("opening", "entry"), fallback=False) is None


def test_ensure_poster_takes_the_frame_from_the_given_title_beat(tmp_path):
    d = _build(tmp_path)
    ff = FakeFfmpeg()
    poster.ensure_poster(d, {"mp4": "v.mp4", "timeline": "timeline.json"}, runner=ff, beat=("title", "entry"))
    (argv,) = ff.calls
    assert argv[argv.index("-ss") + 1] == "2.400"  # the middle of title/entry after the fade in, not the card
