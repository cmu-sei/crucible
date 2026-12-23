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
