"""demo-videos/scripts/check_posters.py: every committed poster is its video's title slide
(docs/video-authoring.md, Revision 3 rule 5), so lint.yml fails a pull request whose poster isn't.

The fixtures pair a temporary docs/assets/videos/<id>/ with the repo's real video.yaml files: Caster
(title slide `title`/`card`) and the platform video (title slide `opening`/`entry`).
"""

import hashlib
import importlib.util
import json

import pytest

from .conftest import REPO

SCRIPT = REPO / "scripts" / "check_posters.py"
JPEG = b"\xff\xd8 a title slide \xff\xd9"
TITLE_BEATS = {"caster": ("title", "card"), "platform": ("opening", "entry")}


def script():
    spec = importlib.util.spec_from_file_location("check_posters", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def docs_video(tmp_path, video_id, *, poster=None, jpeg=JPEG):
    """docs/assets/videos/<id>/ with a timeline whose title slide runs 0-10 s (poster at 5.4 s, the
    middle after the 0.8 s fade-in) and a 10-20 s scenario slide after it."""
    scene, beat = TITLE_BEATS[video_id]
    d = tmp_path / "docs" / video_id
    d.mkdir(parents=True)
    tl = {
        "format": 1, "video": video_id, "duration_s": 20.0,
        "scenes": [{"scene": scene, "kind": "slide", "out_start": 0.0, "out_end": 10.0},
                   {"scene": "scenario", "kind": "slide", "out_start": 10.0, "out_end": 20.0}],
        "segments": [{"scene": scene, "beat": beat, "kind": "slide", "out_start": 0.0, "out_end": 10.0},
                     {"scene": "scenario", "beat": "plant", "kind": "slide", "out_start": 10.0, "out_end": 20.0}],
    }
    if poster is not False:
        tl["poster"] = {"scene": scene, "beat": beat, "t": 5.4,
                        "sha256": hashlib.sha256(JPEG).hexdigest(), **(poster or {})}
    (d / "timeline.json").write_text(json.dumps(tl))
    if jpeg is not None:
        (d / "poster.jpg").write_bytes(jpeg)
    return d


def check(d):
    return script().check(d, REPO / "videos" / d.name / "video.yaml")


@pytest.mark.parametrize("video_id", ["caster", "platform"])
def test_a_poster_from_the_title_slide_passes(tmp_path, video_id):
    assert check(docs_video(tmp_path, video_id)) == []


def test_a_timeline_without_a_poster_record_fails(tmp_path):
    [err] = check(docs_video(tmp_path, "caster", poster=False))
    assert "no poster record" in err and "demo-videos stage --video caster" in err


def test_a_poster_from_another_slide_fails(tmp_path):
    # the platform poster once came from the scenario slide, not the Crucible title slate
    [err] = check(docs_video(tmp_path, "platform", poster={"scene": "scenario", "beat": "plant", "t": 15.4}))
    assert "scenario/plant" in err and "opening/entry" in err


def test_a_poster_off_the_middle_of_the_title_slide_fails(tmp_path):
    # inside the fade-in, the frame is still mostly black
    [err] = check(docs_video(tmp_path, "caster", poster={"t": 0.2}))
    assert "0.2" in err and "5.4" in err


def test_a_poster_image_that_isnt_the_recorded_frame_fails(tmp_path):
    [err] = check(docs_video(tmp_path, "caster", jpeg=b"\xff\xd8 a screenshot \xff\xd9"))
    assert "poster.jpg" in err and "sha256" in err


def test_a_missing_poster_image_fails(tmp_path):
    [err] = check(docs_video(tmp_path, "caster", jpeg=None))
    assert "poster.jpg" in err


def test_a_timeline_that_lacks_the_title_slide_fails(tmp_path):
    d = docs_video(tmp_path, "caster")
    tl = json.loads((d / "timeline.json").read_text())
    tl["segments"] = tl["segments"][1:]
    (d / "timeline.json").write_text(json.dumps(tl))
    [err] = check(d)
    assert "title/card" in err


def test_main_fails_on_a_docs_video_with_no_video_yaml(tmp_path, capsys):
    docs = docs_video(tmp_path, "caster").parent
    (docs / "nosuch").mkdir()
    (docs / "nosuch" / "timeline.json").write_text("{}")
    assert script().main(["--docs", str(docs), "--videos", str(REPO / "videos")]) == 1
    assert "nosuch" in capsys.readouterr().err


def test_main_passes_good_posters(tmp_path, capsys):
    docs_video(tmp_path, "caster")
    docs = docs_video(tmp_path, "platform").parent
    assert script().main(["--docs", str(docs), "--videos", str(REPO / "videos")]) == 0
    assert "2 poster(s)" in capsys.readouterr().out


def test_every_committed_poster_is_its_title_slide(capsys):
    assert script().main([]) == 0, capsys.readouterr().err


def test_main_fails_when_a_page_embeds_a_video_with_no_poster(tmp_path, capsys):
    docs = docs_video(tmp_path, "caster").parent
    pages = tmp_path / "pages"
    (pages / "platform").mkdir(parents=True)
    url = "https://github.com/cmu-sei/crucible/releases/latest/download/crucible-{}.mp4"
    (pages / "index.md").write_text(f'<source src="{url.format("caster")}" type="video/mp4">\n')
    (pages / "platform" / "index.md").write_text(f'<source src="{url.format("platform")}" type="video/mp4">\n')
    argv = ["--docs", str(docs), "--videos", str(REPO / "videos"), "--pages", str(pages)]
    assert script().main(argv) == 1
    err = capsys.readouterr().err
    assert "platform" in err and "platform/index.md" in err and "caster" not in err
