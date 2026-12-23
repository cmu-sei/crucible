"""Captions: line breaking, cue timing, SRT/VTT, transcript and chapters."""

import re
from pathlib import Path

import pytest

from demo_videos import captions as C
from demo_videos.manifest import load_video
from demo_videos.narrate import Narration, SentenceMark

TS = r"(\d\d):(\d\d):(\d\d)[.,](\d\d\d)"


def secs(m, i=0):
    h, mi, s, ms = (int(x) for x in m.groups()[i:i + 4])
    return h * 3600 + mi * 60 + s + ms / 1000


def parse_cues(text: str, vtt: bool):
    """(start, end, lines) per cue, checking the file's syntax on the way."""
    sep = r"\." if vtt else ","
    if vtt:
        assert text.startswith("WEBVTT\n\n")
        text = text[len("WEBVTT\n\n"):]
    cues = []
    for n, block in enumerate(text.strip("\n").split("\n\n"), 1):
        lines = block.split("\n")
        if not vtt:
            assert lines.pop(0) == str(n)
        m = re.fullmatch(TS.replace("[.,]", sep) + " --> " + TS.replace("[.,]", sep), lines[0])
        assert m, lines[0]
        cues.append((secs(m), secs(m, 4), lines[1:]))
    return cues


def check_cues(cues):
    prev_end = 0.0
    for start, end, lines in cues:
        assert 1 <= len(lines) <= 2, lines
        assert all(0 < len(line) <= 42 for line in lines), lines
        assert start < end
        assert start >= prev_end - 1e-9
        prev_end = end


def narration(beat, *sentences):
    """sentences: (start, end, text)"""
    marks = [SentenceMark(i, a, b, t, t) for i, (a, b, t) in enumerate(sentences)]
    return Narration(beat, audio=Path("audio.wav"), duration_s=sentences[-1][1] + 0.2, marks=marks, cache_key="k")


LONG = ("Each team gets its own workspace with workspace variables, and the planner can plan, "
        "review the plan output and apply it from the same page without leaving Caster.")


def test_wrap_lines():
    assert C.wrap_lines("Short line.") == ("Short line.",)
    two = C.wrap_lines("The page is a shift log for the fictional Brightwater Steel Works.")
    assert two == ("The page is a shift log for the", "fictional Brightwater Steel Works.")
    assert C.wrap_lines(LONG) is None
    # prefers a break after punctuation when it is about as balanced
    assert C.wrap_lines("It lists the morning's entries, newest at the bottom.")[0].endswith(",")


def test_split_text_fits_and_keeps_words():
    parts = C.split_text(LONG)
    assert len(parts) >= 2
    assert all(len(p) <= 2 and all(len(line) <= 42 for line in p) for p in parts)
    assert " ".join(" ".join(p) for p in parts) == LONG
    lens = [len(" ".join(p)) for p in parts]
    assert max(lens) - min(lens) < 30  # balanced, not one full cue and a stub


def test_split_text_long_word():
    url = "https://example.org/" + "a" * 80
    parts = C.split_text(f"See {url} now.")
    assert all(len(line) <= 42 for p in parts for line in p)


def test_sentence_cues_share_time_by_characters():
    cues = C.sentence_cues(LONG, 10.0, 20.0)
    assert cues[0].start == 10.0 and cues[-1].end == 20.0
    for a, b in zip(cues, cues[1:]):
        assert a.end == pytest.approx(b.start)
    total = sum(len(c.text.replace("\n", " ")) for c in cues)
    first = len(cues[0].text.replace("\n", " "))
    assert cues[0].end - cues[0].start == pytest.approx(10.0 * first / total)


def test_build_cues_places_and_never_overlaps():
    n1 = narration("a", (0.1, 2.0, "First sentence here."), (2.15, 4.0, "Second one."))
    n2 = narration("b", (0.0, 1.5, "Third, placed early so it overlaps."))
    cues = C.build_cues([(10.0, n1), (13.5, n2)])
    assert cues[0].start == pytest.approx(10.1)
    assert cues[0].end == pytest.approx(12.15)  # the tail is cut at the next cue
    assert cues[1].start == pytest.approx(12.15)
    for a, b in zip(cues, cues[1:]):
        assert a.end <= b.start
    assert cues[-1].end == pytest.approx(13.5 + 1.5 + C.CUE_TAIL_S)


def test_srt_and_vtt_validate():
    n1 = narration("a", (0.0, 3.0, LONG), (3.2, 5.0, "Then the plan runs."))
    n2 = narration("b", (0.05, 2.0, "The resources appear in the state view."))
    cues = C.build_cues([(61.0, n1), (66.5, n2)])
    srt = C.srt_text(cues)
    vtt = C.vtt_text(cues)
    check_cues(parse_cues(srt, vtt=False))
    check_cues(parse_cues(vtt, vtt=True))
    assert "00:01:01,000 --> " in srt and "00:01:01.000 --> " in vtt
    assert len(parse_cues(srt, vtt=False)) == len(cues)


def test_stamp_rounding():
    assert C._stamp(3661.2346, ",") == "01:01:01,235"
    assert C._stamp(59.9996, ".") == "00:01:00.000"


def test_transcript_and_chapters(repo):
    video, _ = load_video(repo / "videos/_selftest/video.yaml", repo)
    md = C.transcript_text(video)
    assert md.startswith("# Video pipeline self-test\n\n## Title\n\n")
    assert "## Adding a shift log entry\n\nThe page is a shift log for the fictional Brightwater Steel Works. It lists" in md
    assert md.count("\n\n") >= 6
    ch = C.chapters_text([("Title", 0.0, 6.1), ("A = b; #c", 6.1, 33.9)])
    assert ch.startswith(";FFMETADATA1\n")
    assert "[CHAPTER]\nTIMEBASE=1/1000\nSTART=6100\nEND=33900\ntitle=A \\= b\\; \\#c\n" in ch


def test_write_outputs_from_timeline(repo, tmp_path):
    video, _ = load_video(repo / "videos/_selftest/video.yaml", repo)
    narrs = {("shift-log", "overview"): narration("overview", (0.0, 3.0, "The page is a shift log."))}
    tl = {"scenes": [{"scene": "title", "title": "Title", "out_start": 0, "out_end": 6.1},
                     {"scene": "shift-log", "title": "Adding a shift log entry", "out_start": 6.1, "out_end": 30}],
          "narration": [{"scene": "shift-log", "beat": "overview", "out_start": 7.5}]}
    files = C.write_outputs(video, tl, narrs, tmp_path)
    assert files.srt.name == "demo-videos-selftest.srt"
    assert "00:00:07,500 --> 00:00:10,900" in files.srt.read_text()
    assert files.chapters.read_text().count("[CHAPTER]") == 2


def test_draft_timeline(repo):
    video, _ = load_video(repo / "videos/_selftest/video.yaml", repo)
    narrs = {("title", "card"): narration("card", (0.0, 3.0, "Hi."))}
    tl = C.draft_timeline(video, narrs)
    assert [s["scene"] for s in tl["scenes"]] == ["title", "shift-log", "outro"]
    # the card's narration starts after the silent entry slate (fade in, lead, 2.5 s hold)
    assert 0.8 + 0.6 + 2.5 < tl["narration"][0]["out_start"] < 0.8 + 0.6 + 2.5 + 1.0
    assert tl["scenes"][0]["out_end"] == tl["scenes"][1]["out_start"]


def test_chapters_merge_consecutive_scenes_with_one_title():
    tl = {"scenes": [{"title": "Opening", "out_start": 0, "out_end": 40},
                     {"title": "Plan", "out_start": 40, "out_end": 60},
                     {"title": "Plan", "out_start": 60, "out_end": 82.5},
                     {"title": "Build", "out_start": 82.5, "out_end": 110},
                     {"title": "Plan", "out_start": 110, "out_end": 120}]}
    assert C.chapters_from_timeline(tl) == [("Opening", 0.0, 40.0), ("Plan", 40.0, 82.5),
                                            ("Build", 82.5, 110.0), ("Plan", 110.0, 120.0)]


def test_chapters_one_per_scene_for_every_app_video(repo):
    """No app video repeats a scene title back to back, so their chapters stay one per scene."""
    for vy in sorted((repo / "videos").glob("*/video.yaml")):
        if vy.parent.name == "platform":
            continue
        video, _ = load_video(vy, repo)
        tl = {"scenes": [{"title": s.title, "out_start": i, "out_end": i + 1} for i, s in enumerate(video.scenes)]}
        assert len(C.chapters_from_timeline(tl)) == len(video.scenes), vy
