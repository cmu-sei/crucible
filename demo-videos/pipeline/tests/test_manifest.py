import shutil
import copy
import textwrap
from pathlib import Path

import pytest
import yaml

from demo_videos import cli
from demo_videos.manifest import check_video_file, discover, parse_video, scan_script

from .conftest import FIXTURES, REPO


def errors(issues):
    return [str(i) for i in issues if i.level == "error"]


def selftest_data():
    return yaml.safe_load((FIXTURES / "_selftest/video.yaml").read_text())


# -- the real videos -------------------------------------------------------------------


def test_every_repo_video_validates():
    files = discover(REPO)
    assert files and not any(f.parent.name == "_selftest" for f in files)  # a test fixture now
    for f in files:
        video, issues = check_video_file(f, REPO)
        assert video is not None
        assert errors(issues) == [], f


def test_selftest_shape():
    video, _ = check_video_file(FIXTURES / "_selftest/video.yaml", REPO)
    assert [s.kind for s in video.scenes] == ["slide", "app", "slide"]
    app = video.scene("shift-log")
    assert app.start_url.startswith("fixture:")
    assert [b.template for b in video.scene("title").beats] == ["slides/entry.html", "slides/title.html"]
    assert video.scene("outro").beats[-1].template == "slides/outro.html"
    assert video.closing is None


def test_cli_validate_ok(repo, capsys):
    assert cli.main(["validate"]) == 0
    assert "OK: 1 video(s)" in capsys.readouterr().out


# -- the broken fixture ----------------------------------------------------------------


def test_cli_validate_broken_fixture(add_video, capsys):
    add_video("broken")
    assert cli.main(["validate"]) == 1
    captured = capsys.readouterr()
    out = captured.err
    assert "FAILED: 2 video(s), 1 valid" in captured.out
    expected = [
        "videos/broken/video.yaml: voice: error: unknown voice preset 'nobody'",
        "budget_total_s: error: the scenes' budget_s add up to 18 s, more than budget_total_s 10 s",
        "closing.links[0]: error: url 'ftp://example.org' must start with http:// or https://",
        "scenes[0] (title).beats[0] (card): error: slide beats need a 'template'",
        "scenes[1] (demo): error: over budget: narration and holds need about",
        "scenes[1] (demo): error: beat 'never-started' is never started in videos/broken/scenes/demo.py: add demo.beat(\"never-started\")",
        "videos/broken/scenes/demo.py: error: demo.beat(\"not-in-manifest\") has no beat 'not-in-manifest' in scene 'demo'",
        "scenes[2] (demo): error: duplicate scene id 'demo'",
        "scenes[2] (demo): error: unknown app 'nonsense'",
        "scenes[2] (demo): error: start_url 'fixture:missing.html': no such file",
        "scenes[2] (demo): error: script 'scenes/missing.py' not found",
    ]
    for e in expected:
        assert e in out, f"missing message: {e}\n--- got:\n{out}"


def test_validate_paths_argument(add_video, repo, capsys):
    add_video("broken")
    assert cli.main(["validate", str(repo / "videos/_selftest")]) == 0
    assert cli.main(["validate", str(repo / "videos/broken/video.yaml")]) == 1


def test_beat_missing_from_script(repo):
    script = repo / "videos/_selftest/scenes/shift_log.py"
    script.write_text(script.read_text().replace('demo.beat("result")', "pass"))
    _, issues = check_video_file(repo / "videos/_selftest/video.yaml", repo)
    assert any("beat 'result' is never started" in e for e in errors(issues))


def test_script_syntax_error(repo):
    (repo / "videos/_selftest/scenes/shift_log.py").write_text("def run(demo, vars)\n    pass\n")
    _, issues = check_video_file(repo / "videos/_selftest/video.yaml", repo)
    assert any("syntax error" in e for e in errors(issues))


def test_script_needs_run(repo):
    (repo / "videos/_selftest/scenes/shift_log.py").write_text(
        'def go(demo, vars):\n    demo.beat("overview")\n    demo.beat("add-entry")\n    demo.beat("result")\n'
    )
    _, issues = check_video_file(repo / "videos/_selftest/video.yaml", repo)
    assert any("must define run(demo, vars)" in e for e in errors(issues))


def test_duplicate_beat_and_bad_yaml(repo):
    path = repo / "videos/_selftest/video.yaml"
    data = selftest_data()
    data["scenes"][1]["beats"].append({"id": "result"})
    path.write_text(yaml.safe_dump(data))
    _, issues = check_video_file(path, repo)
    assert any("duplicate beat id 'result'" in e for e in errors(issues))
    path.write_text("id: [unclosed\n")
    _, issues = check_video_file(path, repo)
    assert any("invalid YAML" in e for e in errors(issues))


def test_video_id_must_match_directory(repo):
    path = repo / "videos/_selftest/video.yaml"
    path.write_text(path.read_text().replace("id: _selftest", "id: other"))
    _, issues = check_video_file(path, repo)
    assert any("must match its directory name '_selftest'" in e for e in errors(issues))


# -- structural parsing ----------------------------------------------------------------


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.update(budget=3), "unknown key 'budget'"),
        (lambda d: d.pop("voice"), "missing required key 'voice'"),
        (lambda d: d["scenes"][0].update(kind="video"), "kind must be 'slide' or 'app', got 'video'"),
        (lambda d: d["scenes"][1]["beats"][0].update(hold_min_s="long"), "'hold_min_s' must be a number"),
        (lambda d: d["scenes"][1]["beats"][0].update(timelapse="yes"), "'timelapse' must be true or false"),
        (lambda d: d["scenes"][1]["beats"][0].update(duration=3), "unknown key 'duration'"),
        (lambda d: d["scenes"][1].update(beats={"a": 1}), "'beats' must be a list"),
        (lambda d: d.update(closing="bye"), "'closing' must be a mapping"),
    ],
)
def test_structural_errors(mutate, message):
    data = copy.deepcopy(selftest_data())
    mutate(data)
    video, issues = parse_video(data, "video.yaml", FIXTURES / "_selftest/video.yaml")
    if "kind must be" in message:
        from demo_videos.manifest import validate_video

        issues = issues + validate_video(video, REPO, "video.yaml")
    assert any(message in e for e in errors(issues)), errors(issues)


def test_slide_scene_rejects_script_and_app_beat_rejects_template():
    data = selftest_data()
    data["scenes"][0]["script"] = "scenes/shift_log.py"
    data["scenes"][1]["beats"][0]["template"] = "slides/title.html"
    from demo_videos.manifest import validate_video

    video, issues = parse_video(data, "video.yaml", FIXTURES / "_selftest/video.yaml")
    issues += validate_video(video, REPO, "video.yaml")
    errs = errors(issues)
    assert any("slide scenes take no 'script'" in e for e in errs)
    assert any("'template' and 'vars' only apply to slide scenes" in e for e in errs)


# -- script scanning -------------------------------------------------------------------


def test_scan_script_order_and_dynamic():
    src = textwrap.dedent(
        """
        def setup(demo, vars):
            pass

        def run(demo, vars):
            demo.beat("b")
            if vars.get("x"):
                demo.beat("a")
            for name in vars["names"]:
                demo.beat(name)
            demo.beat(id="c")
        """
    )
    info = scan_script(src)
    assert info.beat_ids == ["b", "a", "c"]
    assert info.dynamic_beats == 1
    assert info.functions == {"setup": 2, "run": 2}


# -- Revision 3 slides -----------------------------------------------------------------


def _r3_issues(mutate):
    from demo_videos.manifest import validate_video

    data = copy.deepcopy(selftest_data())
    mutate(data)
    video, issues = parse_video(data, "video.yaml", FIXTURES / "_selftest/video.yaml")
    return [str(i) for i in issues + validate_video(video, REPO, "video.yaml")]


def test_revision_3_selftest_is_clean():
    assert _r3_issues(lambda d: None) == []


def _beat(d, scene, beat):
    return next(b for b in next(s for s in d["scenes"] if s["id"] == scene)["beats"] if b["id"] == beat)


@pytest.mark.parametrize("mutate, level, message", [
    (lambda d: d.update(closing={"text": "Bye."}), "error", "[closing-card] the closing card is deprecated"),
    (lambda d: _beat(d, "title", "card")["vars"].update(logo="nope.svg"), "error", "vars.logo 'nope.svg' is not a file"),
    (lambda d: _beat(d, "title", "card")["vars"].update(logo="../theme.css"), "error", "is not a file in videos/_shared/slides/logos/"),
    (lambda d: _beat(d, "title", "card")["vars"].pop("logo"), "error", "[title-card] beat title/card: the title card needs vars.logo"),
    (lambda d: _beat(d, "title", "entry")["vars"].pop("app"), "error", "slides/entry.html needs vars.app"),
    (lambda d: _beat(d, "outro", "outro")["vars"].update(recap=["one", "two"]), "warning", "[outro-text] beat outro/outro: the outro is the Crucible logo and its built-in caption \"Crucible Framework\", with no other text: remove vars recap"),
    (lambda d: _beat(d, "outro", "outro")["vars"].update(docs_url="example.org"), "warning", "remove vars docs_url"),
    (lambda d: d["scenes"].pop(), "error", "[outro] the video has no Crucible outro"),
    (lambda d: d["scenes"].insert(0, d["scenes"].pop(1)), "error", "[entry-slate] the first beat of the video must be the Crucible entry slate"),
])
def test_revision_3_checks(mutate, level, message):
    issues = _r3_issues(mutate)
    assert any(f"{level}: " in i and message in i for i in issues), issues


def test_outro_without_recap_is_valid():
    """The logo-only outro (reviewer, Revision 3): recap absent or empty is fine."""
    assert _r3_issues(lambda d: _beat(d, "outro", "outro")["vars"].pop("recap", None)) == []
    assert _r3_issues(lambda d: _beat(d, "outro", "outro")["vars"].update(recap=[])) == []


def test_old_videos_with_closing_still_validate():
    """Videos not moved to Revision 3 yet keep the closing card, with deprecation warnings."""
    def old(d):
        d["scenes"] = [s for s in d["scenes"] if s["id"] != "outro"]
        title = d["scenes"][0]
        title["beats"] = [b for b in title["beats"] if b["id"] != "entry"]
        title["beats"][0]["vars"].pop("logo")
        d["closing"] = {"text": "Bye.", "links": [{"label": "Docs", "url": "https://cmu-sei.github.io/crucible/"}]}

    issues = _r3_issues(old)
    assert not [i for i in issues if ": error: " in i], issues
    for rule in ("closing-card", "entry-slate", "title-card", "outro"):
        assert any(f"warning: [{rule}]" in i for i in issues), (rule, issues)


# -- the title beat: the video's poster (docs/video-authoring.md, Revision 3 rule 5) ----


def test_an_app_videos_title_beat_is_its_title_card():
    video, _ = check_video_file(FIXTURES / "_selftest/video.yaml", REPO)
    assert video.title_beat == ("title", "card")


def test_the_platform_videos_title_beat_is_its_entry_slate():
    video, _ = check_video_file(REPO / "videos/platform/video.yaml", REPO)
    assert video.title_beat == ("opening", "entry")


def test_every_repo_video_has_a_title_beat():
    for f in discover(REPO):
        video, _ = check_video_file(f, REPO)
        assert video.title_beat is not None, f


@pytest.mark.parametrize("change", ["none", "two"])
def test_validate_needs_exactly_one_title_beat(tmp_path, change):
    data = selftest_data()
    title = next(s for s in data["scenes"] if s["id"] == "title")
    card = next(b for b in title["beats"] if b["id"] == "card")
    if change == "none":
        title["beats"] = [b for b in title["beats"] if b["id"] != "card"]
    else:
        title["beats"].append({**copy.deepcopy(card), "id": "card2"})
    d = tmp_path / "videos" / "_selftest"
    shutil.copytree(FIXTURES / "_selftest", d)
    (d / "video.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    _, issues = check_video_file(d / "video.yaml", REPO)
    assert any("title" in e and "poster" in e for e in errors(issues)), errors(issues)
