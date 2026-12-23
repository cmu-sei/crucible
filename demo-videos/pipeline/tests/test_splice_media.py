"""`demo-videos splice` with real ffmpeg (and headless Chromium for slides): a synthetic base
video (generated takes, sine narration), then one scene spliced in with new narration.
Marked `media`: scripts/test.sh skips these; run them with `uv run --extra record pytest -m media`."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from demo_videos import assemble, captions, cli, splice, testmedia
from demo_videos.manifest import load_video

pytestmark = pytest.mark.media
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "synthetic"
LONGER_INTRO = ("A view is one exercise, as its participants see it. Each team in the view sees its own "
                "applications. Those are the tools and pages that the team works in, from the first move "
                "to the last one.")


def need(*bins):
    for b in bins:
        if not shutil.which(b):
            pytest.skip(f"{b} not installed")


def ffprobe(path, *extra):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-show_chapters", *extra,
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def frames(t):
    return round(t * 30)


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """The synthetic video, assembled the normal way: the build that splice reuses."""
    need("ffmpeg", "ffprobe")
    pytest.importorskip("playwright")
    tmp = tmp_path_factory.mktemp("splice-base")
    video, _ = load_video(FIXTURE / "video.yaml")
    takes = {s.id: testmedia.synthetic_take(tmp / "takes", video, s) for s in video.scenes if s.kind == "app"}
    narr = {(s.id, b.id): testmedia.sine_narration(s, b, tmp / "cache" / "fake-tts") for s in video.scenes
            for b in s.beats}
    res = assemble.assemble_video(video, takes, narr, tmp / "base", work_dir=tmp / "work", parallel=2)
    return res


def edited_video(dest: Path, **texts) -> Path:
    """A copy of the synthetic video with new narration for the given scene ids."""
    shutil.copytree(FIXTURE, dest)
    doc = yaml.safe_load((dest / "video.yaml").read_text())
    for sc in doc["scenes"]:
        if sc["id"] in texts:
            sc["beats"][0]["text"] = texts[sc["id"]]
            if sc["id"] == "intro":
                sc["budget_s"] = 30  # the longer narration fits (budget_total_s is 80)
    (dest / "video.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return dest


def scene_range(timeline, sid):
    s = next(s for s in timeline["scenes"] if s["scene"] == sid)
    return frames(s["out_start"]), frames(s["out_end"])


def cues_in(cues, a, b):
    return [c for c in cues if a <= c.start < b]


def test_splice_one_slide_scene(base, tmp_path):
    base_tl = json.loads(base.timeline.read_text())
    vdir = edited_video(tmp_path / "videos" / "synthetic", intro=LONGER_INTRO)
    common = ["--video", str(vdir), "--base", str(base.mp4.parent), "--cache", str(tmp_path / "cache"),
              "--fake-narration"]

    # a reused scene whose narration changed is refused, before anything renders
    other = edited_video(tmp_path / "other" / "synthetic", intro=LONGER_INTRO, demo="The demo says something new.")
    assert cli.main(["splice", *common[:1], str(other), *common[2:], "--scene", "intro",
                     "--out", str(tmp_path / "refused")]) == 2
    assert not (tmp_path / "refused" / "assembly-check.mp4").exists()

    out = tmp_path / "out"
    assert cli.main(["splice", *common, "--scene", "intro", "--out", str(out)]) == 0
    mp4 = out / "assembly-check.mp4"
    tl = json.loads((out / "timeline.json").read_text())
    assert tl["splice"]["fresh"] == ["intro"]
    assert tl["splice"]["reused"] == {"title": "copy", "demo": "copy", "closing": "copy"}
    # release markers: assemble marks the synthetic take legacy, splice keeps the base's
    base_demo = next(s for s in base_tl["scenes"] if s["scene"] == "demo")
    assert base_demo["cut_from"] == {"legacy": True} and base_tl["released"] is True
    assert next(s for s in tl["scenes"] if s["scene"] == "demo")["cut_from"] == {"legacy": True}
    assert tl["cut_from"] == {} and tl["released"] is True

    # durations: only the intro changed length
    old_a, old_b = scene_range(base_tl, "intro")
    new_a, new_b = scene_range(tl, "intro")
    assert new_a == old_a and new_b - new_a > old_b - old_a
    delta = (new_b - new_a) - (old_b - old_a)
    total = frames(base_tl["duration_s"]) + delta
    assert frames(tl["duration_s"]) == total
    info = ffprobe(mp4)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    sub = next(s for s in info["streams"] if s["codec_type"] == "subtitle")
    assert int(v["nb_frames"]) == total
    assert (v["codec_name"], v["profile"], v["pix_fmt"], v["avg_frame_rate"]) == ("h264", "High", "yuv420p", "30/1")
    assert (a["codec_name"], a["sample_rate"], a["channels"]) == ("aac", "48000", 2)
    assert sub["codec_name"] == "mov_text" and sub["disposition"]["default"] == 0

    # scene boundaries: back to back, each on a keyframe; reused scenes are the base's packets
    t = 0
    for s in tl["scenes"]:
        assert frames(s["out_start"]) == t
        t = frames(s["out_end"])
    assert t == total
    out_pk = splice.video_packets(mp4)
    base_pk = splice.video_packets(base.mp4)
    keys = {p.frame for p in out_pk if p.key}
    assert {frames(s["out_start"]) for s in tl["scenes"]} <= keys
    for sid in ("title", "demo", "closing"):
        ba, bb = scene_range(base_tl, sid)
        oa, ob = scene_range(tl, sid)
        assert ob - oa == bb - ba
        assert splice.packets_in(out_pk, oa, ob) == splice.packets_in(base_pk, ba, bb), sid
    assert splice.packets_in(out_pk, new_a, new_b) != splice.packets_in(base_pk, old_a, old_b)

    # the timeline: reused entries shifted, the fresh one from its plan
    demo_seg = [s for s in tl["segments"] if s["scene"] == "demo"]
    base_demo_seg = [s for s in base_tl["segments"] if s["scene"] == "demo"]
    assert [round(s["out_start"] - delta / 30, 3) for s in demo_seg] == [round(s["out_start"], 3) for s in base_demo_seg]
    assert [s["src_start"] for s in demo_seg] == [s["src_start"] for s in base_demo_seg]
    narr = {(n["scene"], n["beat"]): n for n in tl["narration"]}
    for n in base_tl["narration"]:
        if n["scene"] == "demo":
            assert narr[("demo", n["beat"])]["out_start"] == pytest.approx(n["out_start"] + delta / 30, abs=1e-3)
            assert narr[("demo", n["beat"])]["cache_key"] == n["cache_key"]
    assert narr[("intro", "concepts")]["duration_s"] > next(n for n in base_tl["narration"] if n["scene"] == "intro")["duration_s"]

    # captions: the reused scenes' cues are the base's, shifted; the intro's are new
    old = captions.parse_cues(base.vtt.read_text())
    new = captions.parse_cues((out / "assembly-check.vtt").read_text())
    assert cues_in(new, 0, old_a / 30) == cues_in(old, 0, old_a / 30)
    od = cues_in(old, *(x / 30 for x in scene_range(base_tl, "demo")))
    nd = cues_in(new, *(x / 30 for x in scene_range(tl, "demo")))
    assert od and [c.lines for c in nd] == [c.lines for c in od]
    for o, n in zip(od, nd):
        assert n.start == pytest.approx(o.start + delta / 30, abs=0.0015)
        assert n.end == pytest.approx(o.end + delta / 30, abs=0.0015)
    assert "the tools and pages" in " ".join(" ".join(c.lines) for c in cues_in(new, new_a / 30, new_b / 30))
    srt = captions.parse_cues((out / "assembly-check.srt").read_text())
    assert [(c.start, c.end, c.lines) for c in srt] == [(c.start, c.end, c.lines) for c in new]

    # chapters, the caption track's flag, faststart, the poster
    assert [c["tags"]["title"] for c in info["chapters"]] == ["Title", "Concepts", "A synthetic demo", "Closing"]
    assert [round(float(c["start_time"]), 3) for c in info["chapters"]] == [round(s["out_start"], 3) for s in tl["scenes"]]
    assert [t for t in assemble.track_flags(mp4) if t[0] == "sbtl"] == [("sbtl", 2)]
    assert assemble.moov_before_mdat(mp4)
    assert (out / "poster.jpg").stat().st_size > 0
    assert (out / "assembly-check.md").read_text().count("the tools and pages that the team works in, from") == 1

    # the audio is as long as the video (decoded, give or take the last AAC frame's padding,
    # which the assembler's own output has too)
    assert float(a["duration"]) == pytest.approx(total / 30, abs=0.002)
    wav = tmp_path / "out.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-map", "0:a:0", "-c:a", "pcm_s16le", str(wav)], check=True)
    import wave

    with wave.open(str(wav)) as w:
        assert 0 <= w.getnframes() - total * assemble.SAMPLES_PER_FRAME < 1024

    # again: every scene comes from a cache
    before = {p: p.stat().st_mtime_ns for p in (out / ".work").rglob("video.mp4")}
    assert cli.main(["splice", *common, "--scene", "intro", "--out", str(out)]) == 0
    assert {p: p.stat().st_mtime_ns for p in (out / ".work").rglob("video.mp4")} == before


def test_splice_reencodes_scenes_that_dont_start_on_a_keyframe(base, tmp_path):
    """A base with one keyframe only (not what the assembler writes): every reused scene but
    the first starts off a keyframe, so each is re-encoded, and the output is still exact."""
    gop = tmp_path / "gop"
    gop.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(base.mp4), "-map", "0:v", "-map", "0:a", "-map", "0:s",
                    "-c", "copy", "-c:v", "libx264", "-preset", "ultrafast", "-x264-params",
                    "keyint=100000:min-keyint=100000:scenecut=0", "-pix_fmt", "yuv420p",
                    str(gop / base.mp4.name)], check=True)
    shutil.copy(base.timeline, gop / "timeline.json")
    video = load_video(edited_video(tmp_path / "videos" / "synthetic", intro=LONGER_INTRO) / "video.yaml")[0]
    narr = {(s.id, b.id): testmedia.sine_narration(s, b, tmp_path / "tts") for s in video.scenes for b in s.beats}
    keys = {k: {n.cache_key} for k, n in narr.items() if n.cache_key}
    res = splice.splice_video(video, splice.load_base(gop, video), ["intro"], {}, narr, tmp_path / "out", keys=keys)
    assert res.reused == {"title": "encode", "demo": "encode", "closing": "encode"}
    tl = json.loads(res.timeline.read_text())
    out_pk = splice.video_packets(res.mp4)
    assert len(out_pk) == frames(tl["duration_s"])
    assert {frames(s["out_start"]) for s in tl["scenes"]} <= {p.frame for p in out_pk if p.key}
    # the re-encoded demo shows the base's frames: compare a decoded frame from its middle
    base_tl = json.loads(base.timeline.read_text())
    ba, bb = scene_range(base_tl, "demo")
    oa, _ = scene_range(tl, "demo")
    mid = (bb - ba) // 2

    def frame_at(mp4, n):
        return subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-vf", f"select=eq(n\\,{n}),scale=64:36",
                               "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                              capture_output=True, check=True).stdout

    x, y = frame_at(base.mp4, ba + mid), frame_at(res.mp4, oa + mid)
    assert len(x) == len(y) == 64 * 36
    assert sum(abs(p - q) for p, q in zip(x, y)) / len(x) < 4  # the same picture, give or take the encode


def test_splice_marks_a_reused_scene_from_its_local_take(base, tmp_path):
    # a base cut before release markers: its demo scene has no cut_from, but names a take
    # that is still in the takes directory, so splice reads the releases from that take
    old = tmp_path / "old-base"
    shutil.copytree(base.mp4.parent, old)
    tl = json.loads((old / "timeline.json").read_text())
    demo = next(s for s in tl["scenes"] if s["scene"] == "demo")
    demo.pop("cut_from")
    (old / "timeline.json").write_text(json.dumps(tl))
    take = tmp_path / "takes" / tl["video"] / "demo" / demo["take"]
    take.mkdir(parents=True)
    (take / "meta.json").write_text(json.dumps({"format": 1, "ok": True}))
    (take / "fingerprint.json").write_text(json.dumps({"format": 1, "inputs": {"app/Caster.Ui": "3.10.0@abc"}}))
    vdir = edited_video(tmp_path / "videos" / "synthetic", intro=LONGER_INTRO)
    out = tmp_path / "out"
    assert cli.main(["splice", "--video", str(vdir), "--base", str(old), "--cache", str(tmp_path / "cache"),
                     "--fake-narration", "--takes", str(tmp_path / "takes"), "--scene", "intro",
                     "--out", str(out)]) == 0
    got = json.loads((out / "timeline.json").read_text())
    assert next(s for s in got["scenes"] if s["scene"] == "demo")["cut_from"] == {
        "Caster.Ui": {"tag": "3.10.0", "commit": "abc"}}
    assert got["cut_from"] == {"Caster.Ui": ["3.10.0"]}
