"""`demo-videos revoice` with real ffmpeg: the synthetic video (generated takes, sine
narration) as the base, one app beat and one slide beat given new narration.
Marked `media`: scripts/test.sh skips these; run them with `uv run --extra record pytest -m media`."""

import json
import shutil
import wave
from pathlib import Path

import pytest
import yaml

from demo_videos import assemble, cli, splice, testmedia
from demo_videos.manifest import load_video

pytestmark = pytest.mark.media

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "synthetic"


def need(*bins):
    for b in bins:
        if not shutil.which(b):
            pytest.skip(f"{b} not installed")


def scene_range(timeline, sid):
    s = next(s for s in timeline["scenes"] if s["scene"] == sid)
    return round(s["out_start"] * 30), round(s["out_end"] * 30)

LONGER_WAIT = ("The second beat has a frozen stretch, which is cut. Then it says a good deal more than it "
               "did before, so that its narration runs well past the room the beat had.")


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    need("ffmpeg", "ffprobe")
    pytest.importorskip("playwright")
    tmp = tmp_path_factory.mktemp("revoice-base")
    video, _ = load_video(FIXTURE / "video.yaml")
    takes = {s.id: testmedia.synthetic_take(tmp / "takes", video, s) for s in video.scenes if s.kind == "app"}
    narr = {(s.id, b.id): testmedia.sine_narration(s, b, tmp / "cache" / "fake-tts") for s in video.scenes
            for b in s.beats}
    return assemble.assemble_video(video, takes, narr, tmp / "base", work_dir=tmp / "work", parallel=2)


def edited(dest, beat_texts):
    shutil.copytree(FIXTURE, dest)
    doc = yaml.safe_load((dest / "video.yaml").read_text())
    for sc in doc["scenes"]:
        for b in sc.get("beats", []):
            if (sc["id"], b["id"]) in beat_texts:
                b["text"] = beat_texts[(sc["id"], b["id"])]
    (dest / "video.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return dest


def run(vdir, base_dir, tmp_path, out):
    return cli.main(["revoice", "--video", str(vdir), "--base", str(base_dir), "--cache", str(tmp_path / "cache"),
                     "--fake-narration", "--out", str(out)])


def test_revoice_holds_frames_for_longer_narration(base, tmp_path, capsys):
    base_tl = json.loads(base.timeline.read_text())
    vdir = edited(tmp_path / "videos" / "synthetic", {("demo", "wait"): LONGER_WAIT})
    out = tmp_path / "out"
    assert run(vdir, base.mp4.parent, tmp_path, out) == 0
    printed = capsys.readouterr().out
    assert "demo/wait" in printed and "held" in printed

    tl = json.loads((out / "timeline.json").read_text())
    assert tl["splice"]["revoice"] == {"demo": ["wait"]} and tl["splice"]["fresh"] == []
    old_a, old_b = scene_range(base_tl, "demo")
    new_a, new_b = scene_range(tl, "demo")
    added = (new_b - new_a) - (old_b - old_a)
    assert new_a == old_a and added > 0

    # every other scene is the base's video, packet for packet; the whole video is longer by `added`
    out_pk, base_pk = splice.video_packets(out / "assembly-check.mp4"), splice.video_packets(base.mp4)
    assert len(out_pk) == len(base_pk) + added
    for sid in ("title", "intro"):
        assert splice.packets_in(out_pk, *scene_range(tl, sid)) == splice.packets_in(base_pk, *scene_range(base_tl, sid))
    # the scene after the revoiced one starts `added` frames later
    later = [s["scene"] for s in tl["scenes"]][[s["scene"] for s in tl["scenes"]].index("demo") + 1:]
    for sid in later:
        assert scene_range(tl, sid)[0] == scene_range(base_tl, sid)[0] + added

    n = {(x["scene"], x["beat"]): x for x in tl["narration"]}
    b = {(x["scene"], x["beat"]): x for x in base_tl["narration"]}
    assert n[("demo", "wait")]["cache_key"] != b[("demo", "wait")]["cache_key"]
    assert n[("demo", "open")]["out_start"] == b[("demo", "open")]["out_start"]
    assert n[("demo", "result")]["out_start"] == pytest.approx(b[("demo", "result")]["out_start"] + added / 30, abs=1e-3)
    assert "runs well past the room" in " ".join((out / "assembly-check.vtt").read_text().split())


def test_revoice_audio_is_rebuilt_from_the_narration(base, tmp_path):
    # the reused scenes' audio comes from the narration cache too, so it is exactly what the
    # assembler mixed: decoding the revoiced MP4 gives the same samples as decoding the base
    vdir = edited(tmp_path / "videos" / "synthetic", {("demo", "wait"): LONGER_WAIT})
    out = tmp_path / "out"
    assert run(vdir, base.mp4.parent, tmp_path, out) == 0
    tl = json.loads((out / "timeline.json").read_text())
    base_tl = json.loads(base.timeline.read_text())
    splice.decode_audio(out / "assembly-check.mp4", tmp_path / "out.wav")
    splice.decode_audio(base.mp4, tmp_path / "base.wav")
    with wave.open(str(tmp_path / "out.wav")) as w:
        assert w.getnframes() >= len(splice.video_packets(out / "assembly-check.mp4")) * 1600 - 1600
    a, b = scene_range(tl, "intro")
    assert (a, b) == scene_range(base_tl, "intro")
    cut = {}
    for name in ("out", "base"):
        splice.cut_audio(tmp_path / f"{name}.wav", a * 1600, b * 1600, tmp_path / f"{name}-intro.wav")
        cut[name] = (tmp_path / f"{name}-intro.wav").read_bytes()
    assert cut["out"] == cut["base"]


def test_revoice_with_nothing_changed_writes_nothing(base, tmp_path, capsys):
    out = tmp_path / "out"
    assert run(FIXTURE, base.mp4.parent, tmp_path, out) == 0
    assert "nothing to revoice" in capsys.readouterr().out
    assert not out.exists()


def test_revoice_refuses_its_base_as_the_output(base, tmp_path):
    vdir = edited(tmp_path / "videos" / "synthetic", {("demo", "wait"): LONGER_WAIT})
    copy = tmp_path / "b"
    shutil.copytree(base.mp4.parent, copy)
    assert run(vdir, copy, tmp_path, copy) == 2


@pytest.mark.parametrize("reword", [False, True], ids=["only-removed", "with-a-changed-beat"])
def test_revoice_refuses_a_beat_the_video_no_longer_has(base, tmp_path, capsys, reword):
    vdir = edited(tmp_path / "videos" / "synthetic", {("demo", "wait"): LONGER_WAIT} if reword else {})
    doc = yaml.safe_load((vdir / "video.yaml").read_text())
    demo = next(s for s in doc["scenes"] if s["id"] == "demo")
    result = next(b for b in demo["beats"] if b["id"] == "result")
    result.pop("text"), result.pop("hold_min_s", None)
    result["cut"] = True
    (vdir / "video.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    out = tmp_path / "out"
    assert run(vdir, base.mp4.parent, tmp_path, out) == 2
    err = capsys.readouterr().err
    assert "demo" in err and "result" in err and "splice --scene demo" in err
    assert not out.exists()


def rms(path):
    import array

    with wave.open(str(path)) as w:
        s = array.array("h", w.readframes(w.getnframes()))
    return (sum(x * x for x in s) / max(1, len(s))) ** 0.5


def test_revoice_cuts_unchanged_beats_from_the_base_when_their_narration_isnt_cached(base, tmp_path):
    # on another machine the narration cache is cold: only the changed line is synthesized
    # ("wait"), "open" has no narration at all, and "result" came out 10 ms longer than the
    # base's, its sentences 0.2 s later. Their audio is cut from the base MP4 instead of
    # stopping the run, and so are their captions: the base's cues, moved with the beat.
    from dataclasses import replace

    from demo_videos import captions, revoice
    from demo_videos.narrate import Narration

    vdir = edited(tmp_path / "videos" / "synthetic", {("demo", "wait"): LONGER_WAIT})
    video, _ = load_video(vdir / "video.yaml")
    b = splice.load_base(base.mp4.parent, video)
    base_tl = b.timeline
    scene = video.scene("demo")
    beats = {x.id: x for x in scene.kept_beats}
    wait = testmedia.sine_narration(scene, beats["wait"], tmp_path / "fresh-tts")
    old = {x["beat"]: x for x in base_tl["narration"] if x["scene"] == "demo"}
    result = testmedia.sine_narration(scene, beats["result"], tmp_path / "fresh-tts", freq=500.0)
    marks = [replace(m, start_s=m.start_s + 0.2, end_s=m.end_s + 0.2) for m in result.marks]
    result = Narration("result", result.audio, round(float(old["result"]["duration_s"]) + 0.01, 3), marks,
                       cache_key=old["result"]["cache_key"])
    narrations = {("demo", "wait"): wait, ("demo", "result"): result}
    plan = revoice.plan_scene(next(s for s in base_tl["scenes"] if s["scene"] == "demo"),
                              [s for s in base_tl["segments"] if s["scene"] == "demo"],
                              [x for x in base_tl["narration"] if x["scene"] == "demo"],
                              {"wait": (wait.duration_s, wait.cache_key)}, {"result": 2.0})
    out = tmp_path / "out"
    res = splice.splice_video(video, b, [], {}, narrations, out, keys={}, revoiced={"demo": plan},
                              cache=tmp_path / "cold-cache", work_dir=tmp_path / "work")
    tl = json.loads(res.timeline.read_text())
    splice.decode_audio(res.mp4, tmp_path / "out.wav")
    splice.decode_audio(base.mp4, tmp_path / "base.wav")
    new = {x["beat"]: x for x in tl["narration"] if x["scene"] == "demo"}
    for beat in ("open", "result"):
        n = round(float(old[beat]["duration_s"]) * 48000)
        a_out, a_base = round(float(new[beat]["out_start"]) * 48000), round(float(old[beat]["out_start"]) * 48000)
        splice.cut_audio(tmp_path / "out.wav", a_out, a_out + n, tmp_path / f"out-{beat}.wav")
        splice.cut_audio(tmp_path / "base.wav", a_base, a_base + n, tmp_path / f"base-{beat}.wav")
        got, want = rms(tmp_path / f"out-{beat}.wav"), rms(tmp_path / f"base-{beat}.wav")
        assert want > 1000 and got == pytest.approx(want, rel=0.05), beat

    # the captions of "open" and "result" are the base's cues of those beats, where the beats are now
    got, want = captions.parse_cues(res.vtt.read_text()), captions.parse_cues(base.vtt.read_text())
    for beat in ("open", "result"):
        a = float(old[beat]["out_start"])
        by = float(new[beat]["out_start"]) - a
        end = a + float(old[beat]["duration_s"])
        exp = [(c.start + by, c.end + by, c.lines) for c in want if a - 1e-3 <= c.start < end]
        mine = [(c.start, c.end, c.lines) for c in got if a + by - 1e-3 <= c.start < end + by]
        assert exp and [x[2] for x in mine] == [x[2] for x in exp], beat
        assert [t for x in mine for t in x[:2]] == pytest.approx([t for x in exp for t in x[:2]], abs=2e-3), beat
    assert by > 0  # "result" moved with the longer "wait"
