"""`demo-videos stage`: a build's MP4 into the library draft release (by checksum), and its
captions, poster and timeline (with `mp4`) into docs/assets/videos/<id>/. GitHub is a fake
`gh` runner; the frame count comes from an injected prober."""

import dataclasses
import hashlib
import json
import re
from pathlib import Path

import pytest

from demo_videos import cli, stage
from demo_videos.manifest import load_video

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "synthetic"
REPO = "owner/crucible"
MP4 = b"not really an mp4, but its bytes are what is hashed"
SHA = hashlib.sha256(MP4).hexdigest()
FRAMES = 1740  # 58 s at 30 fps


class FakeGitHub:
    """Enough of `gh api` for stage: the repo's permissions, its releases, a library's assets,
    creating a release and uploading an asset. Every call is kept in `calls`."""

    def __init__(self, releases=None, push=True, fail=None):
        self.releases = releases if releases is not None else []
        self.push = push
        self.fail = fail or {}  # (method, path) -> (returncode, stdout, stderr)
        self.calls: list[list[str]] = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        assert argv[:1] == ["api"], argv  # gh's arguments, without gh itself
        method, endpoint, fields, inp, i = "GET", None, {}, None, 1
        while i < len(argv):
            a = argv[i]
            if a in ("-X", "--method"):
                method, i = argv[i + 1], i + 2
            elif a in ("-f", "-F", "--field", "--raw-field"):
                k, _, v = argv[i + 1].partition("=")
                fields[k] = {"true": True, "false": False}.get(v, v) if a in ("-F", "--field") else v
                i += 2
            elif a == "--input":
                inp, i = argv[i + 1], i + 2
            elif a == "-H":
                i += 2
            elif a.startswith("-"):
                i += 1
            else:
                endpoint, i = a, i + 1
        path = endpoint.split("?")[0]
        if (method, path) in self.fail:
            return self.fail[(method, path)]
        if method == "GET" and path == f"repos/{REPO}":
            return 0, json.dumps({"full_name": REPO, "permissions": {"admin": False, "push": self.push,
                                                                     "pull": True}}), ""
        if method == "GET" and path == f"repos/{REPO}/releases":
            visible = [r for r in self.releases if self.push or not r["draft"]]
            # --paginate: one JSON array per page, back to back
            pages = [visible[:1], visible[1:]] if len(visible) > 1 else [visible]
            return 0, "".join(json.dumps([{k: v for k, v in r.items()} for r in p]) for p in pages), ""
        m = re.fullmatch(rf"repos/{REPO}/releases/(\d+)/assets", path)
        if method == "GET" and m:
            return 0, json.dumps(self.release(int(m.group(1)))["assets"]), ""
        if method == "POST" and path == f"repos/{REPO}/releases":
            if not self.push:
                return 1, "", "gh: Resource not accessible by personal access token (HTTP 403)"
            rid = 100 + len(self.releases)
            r = {"id": rid, "tag_name": fields["tag_name"], "name": fields.get("name"), "body": fields.get("body"),
                 "draft": bool(fields.get("draft")), "assets": [],
                 "upload_url": f"https://uploads.github.com/repos/{REPO}/releases/{rid}/assets{{?name,label}}"}
            self.releases.append(r)
            return 0, json.dumps(r), ""
        m = re.fullmatch(rf"https://uploads\.github\.com/repos/{REPO}/releases/(\d+)/assets", path)
        if method == "POST" and m:
            name = endpoint.split("?name=")[1]
            data = Path(inp).read_bytes()
            a = {"id": 900 + len(self.uploads()), "name": name, "size": len(data), "state": "uploaded",
                 "digest": f"sha256:{hashlib.sha256(data).hexdigest()}"}
            self.release(int(m.group(1)))["assets"].append(a)
            return 0, json.dumps(a), ""
        raise AssertionError(f"unexpected gh call: {argv}")

    def release(self, rid):
        return next(r for r in self.releases if r["id"] == rid)

    def uploads(self):
        return [c for c in self.calls if "--input" in c]

    def mutations(self):
        return [c for c in self.calls if "-X" in c]


def library(assets=(), draft=True, rid=7):
    return {"id": rid, "tag_name": stage.LIBRARY_TAG, "name": stage.LIBRARY_TITLE, "draft": draft,
            "assets": list(assets),
            "upload_url": f"https://uploads.github.com/repos/{REPO}/releases/{rid}/assets{{?name,label}}"}


def docs_release():
    return {"id": 3, "tag_name": "12.01.2026-1", "name": "12.01.2026-1", "draft": False, "assets": [],
            "upload_url": f"https://uploads.github.com/repos/{REPO}/releases/3/assets{{?name,label}}"}


@pytest.fixture
def video():
    v, issues = load_video(FIXTURE / "video.yaml")
    assert v is not None and not [i for i in issues if i.level == "error"]
    return dataclasses.replace(v, output_name="crucible-synthetic")


@pytest.fixture
def tree(tmp_path):
    """A docs checkout (demo-videos/ and docs/) and a build of the synthetic video."""
    root = tmp_path / "demo-videos"
    root.mkdir()
    (tmp_path / "docs" / "assets" / "videos").mkdir(parents=True)
    build = tmp_path / "build"
    build.mkdir()
    (build / "crucible-synthetic.mp4").write_bytes(MP4)
    (build / "crucible-synthetic.vtt").write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nHello\n")
    (build / "crucible-synthetic.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n")
    (build / "poster.jpg").write_bytes(b"\xff\xd8poster")
    timeline = {"format": 1, "video": "synthetic", "output": "crucible-synthetic.mp4", "duration_s": 58.0,
                "fps": 30, "scenes": [{"scene": "title", "kind": "slide", "out_start": 0.0, "out_end": 10.0}],
                "segments": [{"scene": "title", "beat": "card", "kind": "slide", "out_start": 0.0, "out_end": 10.0}],
                "narration": [], "warnings": [], "released": True}
    (build / "timeline.json").write_text(json.dumps(timeline, indent=2) + "\n")
    return root, build, tmp_path / "docs" / "assets" / "videos" / "synthetic"


POSTER = b"\xff\xd8the title card"


class FakeFrame:
    """poster.extract_frame: writes POSTER and remembers the time asked for."""

    def __init__(self):
        self.calls = []

    def __call__(self, mp4, t, out):
        self.calls.append((Path(mp4).name, t))
        Path(out).write_bytes(POSTER)


def run(tree, video, gh, **kw):
    root, build, _ = tree
    kw.setdefault("sleep", lambda s: None)
    kw.setdefault("poster_frame", FakeFrame())
    return stage.stage_video(root, video, build, REPO, gh=gh, probe=lambda p: FRAMES, **kw)


def test_library_asset_is_named_by_the_first_12_hex_digits():
    assert stage.library_asset("caster", SHA) == f"crucible-caster-{SHA[:12]}.mp4"


def test_stage_uploads_under_the_checksum_name_and_writes_mp4_into_the_committed_timeline(tree, video):
    root, build, docs = tree
    gh = FakeGitHub([docs_release(), library()])
    res = run(tree, video, gh)
    assert res.asset == f"crucible-synthetic-{SHA[:12]}.mp4"
    assert (res.sha256, res.size, res.uploaded) == (SHA, len(MP4), True)
    [up] = gh.uploads()
    assert f"https://uploads.github.com/repos/{REPO}/releases/7/assets?name={res.asset}" in up
    assert [a["name"] for a in gh.release(7)["assets"]] == [res.asset]
    assert gh.release(3)["assets"] == []  # never the docs release
    assert sorted(p.name for p in res.copied) == ["crucible-synthetic.vtt", "poster.jpg", "timeline.json"]
    assert all(p.parent == docs for p in res.copied)
    committed = json.loads((docs / "timeline.json").read_text())
    built = json.loads((build / "timeline.json").read_text())
    t = round((0.8 + 10.0) / 2, 3)  # the middle of the title card, after its fade in
    assert committed == {**built, "mp4": {"sha256": SHA, "size": len(MP4)},
                         "poster": {"scene": "title", "beat": "card", "t": t,
                                    "sha256": hashlib.sha256(POSTER).hexdigest()}}
    # the poster is made from the title card, never the build's own poster.jpg
    assert (docs / "poster.jpg").read_bytes() == POSTER
    assert (docs / "crucible-synthetic.vtt").read_text() == (build / "crucible-synthetic.vtt").read_text()
    assert "mp4" not in built  # the build's own timeline is left alone


def test_stage_creates_the_library_as_a_draft_when_missing(tree, video):
    gh = FakeGitHub([docs_release()])
    res = run(tree, video, gh)
    [lib] = [r for r in gh.releases if r["tag_name"] == stage.LIBRARY_TAG]
    assert lib["draft"] is True and lib["name"] == "Demo video library (draft; never publish)"
    assert lib["body"] and lib["body"].isascii()
    assert [a["name"] for a in lib["assets"]] == [res.asset] and res.uploaded


def test_stage_skips_the_upload_when_the_same_digest_is_there(tree, video):
    asset = stage.library_asset("synthetic", SHA)
    gh = FakeGitHub([library([{"id": 5, "name": asset, "state": "uploaded", "digest": f"sha256:{SHA}"}])])
    res = run(tree, video, gh)
    assert res.uploaded is False and gh.uploads() == [] and gh.mutations() == []
    assert len(res.copied) == 3 and json.loads((tree[2] / "timeline.json").read_text())["mp4"]["sha256"] == SHA


def test_stage_refuses_an_asset_of_that_name_with_another_digest(tree, video):
    asset = stage.library_asset("synthetic", SHA)
    other = "0" * 64
    gh = FakeGitHub([library([{"id": 5, "name": asset, "state": "uploaded", "digest": f"sha256:{other}"}])])
    with pytest.raises(stage.StageError, match=rf"(?s){re.escape(asset)}.*sha256:{other[:12]}"):
        run(tree, video, gh)
    assert gh.uploads() == [] and not tree[2].exists()


def test_stage_refuses_a_library_that_was_published(tree, video):
    gh = FakeGitHub([library(draft=False)])
    with pytest.raises(stage.StageError, match="(?s)published.*draft"):
        run(tree, video, gh)
    assert gh.mutations() == [] and not tree[2].exists()


def test_stage_dry_run_uploads_and_copies_nothing(tree, video):
    gh = FakeGitHub([library()])
    res = run(tree, video, gh, dry_run=True)
    assert (res.asset, res.sha256, res.size) == (stage.library_asset("synthetic", SHA), SHA, len(MP4))
    assert res.uploaded is False and res.copied == []
    assert gh.calls == [] and not tree[2].exists()


@pytest.mark.parametrize("missing", ["crucible-synthetic.vtt", "crucible-synthetic.mp4", "timeline.json"])
def test_stage_refuses_a_build_missing_its_poster_or_captions(tree, video, missing):
    (tree[1] / missing).unlink()
    gh = FakeGitHub([library()])
    with pytest.raises(stage.StageError, match=re.escape(missing)):
        run(tree, video, gh)
    assert gh.calls == [] and not tree[2].exists()


def test_stage_refuses_an_mp4_whose_frame_count_isnt_the_timelines(tree, video):
    root, build, docs = tree
    gh = FakeGitHub([library()])
    with pytest.raises(stage.StageError, match="(?s)1739 frames.*1740"):
        stage.stage_video(root, video, build, REPO, gh=gh, probe=lambda p: FRAMES - 1)
    assert gh.calls == [] and not docs.exists()


def test_stage_refuses_a_video_whose_output_name_isnt_crucible_id(tree, video):
    with pytest.raises(stage.StageError, match="crucible-synthetic"):
        run(tree, dataclasses.replace(video, output_name="assembly-check"), FakeGitHub([library()]))


@pytest.mark.parametrize("case", ["no gh", "no push", "404 on the repo", "403 on create"])
def test_stage_without_gh_says_a_maintainer_must_stage_it(tree, video, case):
    if case == "no gh":
        gh = lambda argv: (127, "", "gh: not found")  # noqa: E731
    elif case == "no push":
        gh = FakeGitHub([library()], push=False)
    elif case == "404 on the repo":
        gh = FakeGitHub([library()], fail={("GET", f"repos/{REPO}"): (1, "", "gh: Not Found (HTTP 404)")})
    else:  # the repo doesn't say (no permissions object), and creating the library is refused
        gh = FakeGitHub([], fail={("GET", f"repos/{REPO}"): (0, json.dumps({"full_name": REPO}), ""),
                                  ("POST", f"repos/{REPO}/releases"): (1, "", "gh: Forbidden (HTTP 403)")})
    with pytest.raises(stage.StageError, match=r"(?s)maintainer.*uv run demo-videos stage --video synthetic"
                                              r".*Publish a Video to the Docs Site"):
        run(tree, video, gh)
    assert not tree[2].exists()
    if isinstance(gh, FakeGitHub):
        assert gh.uploads() == []


def test_stage_cli_defaults_to_the_splice_build_then_the_published_one(add_video, repo, monkeypatch, capsys):
    add_video("synthetic")
    monkeypatch.delenv("DEMO_VIDEOS_DATA", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    seen = []

    def fake(root, video, build, repo_name, *, dry_run=False, upload=True):
        seen.append((build, repo_name, dry_run))
        return stage.StageResult(stage.library_asset(video.id, SHA), SHA, 3, False, [])

    monkeypatch.setattr(stage, "stage_video", fake)
    assert cli.main(["stage", "--video", "synthetic", "--dry-run"]) == 0
    assert seen[-1] == (repo / ".data" / "published" / "synthetic" / "latest", "cmu-sei/crucible", True)
    (repo / ".data" / "splice" / "synthetic").mkdir(parents=True)
    monkeypatch.setenv("GITHUB_REPOSITORY", "fork/crucible")
    assert cli.main(["stage", "--video", "synthetic"]) == 0
    assert seen[-1] == (repo / ".data" / "splice" / "synthetic", "fork/crucible", False)
    assert cli.main(["stage", "--video", "synthetic", "--build", str(repo / "b"), "--repo", "x/y"]) == 0
    assert seen[-1] == (repo / "b", "x/y", False)
    out = capsys.readouterr().out
    assert "draft pull request" in out


def test_stage_cli_no_upload_tells_the_stage_not_to_upload(add_video, repo, monkeypatch, capsys):
    add_video("synthetic")
    seen = []

    def fake(root, video, build, repo_name, *, dry_run=False, upload=True):
        seen.append(upload)
        return stage.StageResult(stage.library_asset(video.id, SHA), SHA, 3, False, [])

    monkeypatch.setattr(stage, "stage_video", fake)
    assert cli.main(["stage", "--video", "synthetic", "--no-upload"]) == 0
    assert seen == [False]
    out = capsys.readouterr().out
    assert "was not uploaded" in out and "uploaded to" not in out


def test_stage_cli_reports_a_refusal(add_video, repo, monkeypatch, capsys):
    add_video("synthetic")

    def fake(*a, **kw):
        raise stage.StageError("no build at somewhere")

    monkeypatch.setattr(stage, "stage_video", fake)
    assert cli.main(["stage", "--video", "synthetic"]) == 1
    assert "demo-videos stage: no build at somewhere" in capsys.readouterr().err


@pytest.mark.parametrize("released", [False, None])
def test_stage_refuses_a_draft_cut(tree, video, released):
    """The library is permanent and its MP4s are published on merge: a cut recorded from
    unreleased code (`released: false`) or with no release markers never goes in."""
    _, build, docs = tree
    tl = json.loads((build / "timeline.json").read_text())
    if released is None:
        tl.pop("released")
    else:
        tl["released"] = released
    (build / "timeline.json").write_text(json.dumps(tl))
    gh = FakeGitHub([library()])
    with pytest.raises(stage.StageError, match="release"):
        run(tree, video, gh)
    assert gh.uploads() == [] and not docs.exists()


class LaggyGitHub(FakeGitHub):
    """GitHub lists a just-created draft only after a moment: the first `hidden` listings
    leave the library out."""

    def __init__(self, *a, hidden=2, **kw):
        super().__init__(*a, **kw)
        self.hidden = hidden

    def __call__(self, argv):
        if self.hidden and argv[:2] == ["api", f"repos/{REPO}/releases?per_page=100"]:
            self.hidden -= 1
            kept, self.releases = self.releases, [r for r in self.releases if r["tag_name"] != stage.LIBRARY_TAG]
            try:
                return super().__call__(argv)
            finally:
                self.releases = kept
        return super().__call__(argv)


def test_stage_waits_for_a_just_created_library_instead_of_making_a_second(tree, video):
    gh = LaggyGitHub([library()], hidden=2)
    waits = []
    run(tree, video, gh, sleep=waits.append)
    assert not [c for c in gh.mutations() if c[-1] == "draft=true"], "created a second library"
    assert len(waits) == 2 and len(gh.uploads()) == 1


def test_stage_creates_the_library_after_waiting_when_there_really_is_none(tree, video):
    gh = FakeGitHub([])
    waits = []
    run(tree, video, gh, sleep=waits.append)
    assert waits and sum(waits) <= 30
    assert [r for r in gh.releases if r["tag_name"] == stage.LIBRARY_TAG and r["draft"]]


def test_stage_refuses_a_timeline_without_the_title_slide(tree, video):
    _, build, docs = tree
    tl = json.loads((build / "timeline.json").read_text())
    tl["segments"] = [{"scene": "intro", "beat": "concepts", "kind": "slide", "out_start": 0.0, "out_end": 10.0}]
    (build / "timeline.json").write_text(json.dumps(tl))
    gh = FakeGitHub([library()])
    with pytest.raises(stage.StageError, match="title/card"):
        run(tree, video, gh)
    assert gh.uploads() == [] and not docs.exists()


def test_stage_no_upload_writes_the_docs_files_and_never_calls_github(tree, video):
    _, _, docs = tree
    gh = FakeGitHub([library()])
    res = run(tree, video, gh, upload=False)
    assert gh.calls == [] and res.uploaded is False
    committed = json.loads((docs / "timeline.json").read_text())
    assert committed["mp4"]["sha256"] == SHA and committed["poster"]["beat"] == "card"
    assert (docs / "poster.jpg").read_bytes() == POSTER


def _with_mp4_record(build, sha, size):
    tl = json.loads((build / "timeline.json").read_text())
    tl["mp4"] = {"sha256": sha, "size": size}
    (build / "timeline.json").write_text(json.dumps(tl))


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("record", ["sha", "size"])
def test_stage_refuses_an_mp4_that_isnt_the_one_its_timeline_already_records(tree, video, record, dry_run):
    """The fork handoff: the build directory holds the pull request's committed timeline, whose
    `mp4` (from `stage --no-upload`) names the MP4 the contributor staged. Another revision with
    the same frame count must not be uploaded or overwrite that checksum."""
    _, build, docs = tree
    _with_mp4_record(build, "0" * 64 if record == "sha" else SHA, len(MP4) if record == "sha" else len(MP4) + 1)
    gh = FakeGitHub([library()])
    with pytest.raises(stage.StageError, match=r"(?s)mp4.*another build"):
        run(tree, video, gh, dry_run=dry_run)
    assert gh.uploads() == [] and not docs.exists()


def test_stage_accepts_the_mp4_its_timeline_already_records(tree, video):
    _, build, docs = tree
    _with_mp4_record(build, SHA, len(MP4))
    gh = FakeGitHub([library()])
    res = run(tree, video, gh)
    assert res.uploaded and json.loads((docs / "timeline.json").read_text())["mp4"] == {"sha256": SHA,
                                                                                        "size": len(MP4)}


def test_stage_refuses_a_scene_whose_releases_are_unknown(tree, video):
    """`{"legacy": true}` (no release metadata) keeps `released` true for local previews, but
    footage of unknown origin never goes into the permanent library."""
    _, build, docs = tree
    tl = json.loads((build / "timeline.json").read_text())
    tl["scenes"].append({"scene": "teams", "kind": "app", "out_start": 10.0, "out_end": 58.0,
                         "cut_from": {"legacy": True}})
    (build / "timeline.json").write_text(json.dumps(tl))
    gh = FakeGitHub([library()])
    with pytest.raises(stage.StageError, match=r"(?s)teams.*legacy"):
        run(tree, video, gh, dry_run=True)
    with pytest.raises(stage.StageError, match=r"(?s)teams.*legacy"):
        run(tree, video, gh)
    assert gh.uploads() == [] and not docs.exists()


@pytest.mark.parametrize("cut_from", ["missing", None, {}, "draft", {"source": "a stack"},
                                      {"Caster.Ui": {"commit": "abc"}}],
                         ids=["missing", "null", "empty", "a-string", "no-release", "no-tag"])
def test_stage_refuses_an_app_scene_without_a_release_marker(tree, video, cut_from):
    """Every app scene must name the releases it shows, as scripts/check_markers.py requires of
    a committed timeline: an unmarked scene is refused before anything is uploaded."""
    _, build, docs = tree
    tl = json.loads((build / "timeline.json").read_text())
    scene = {"scene": "teams", "kind": "app", "out_start": 10.0, "out_end": 58.0}
    if cut_from != "missing":
        scene["cut_from"] = cut_from
    tl["scenes"].append(scene)
    (build / "timeline.json").write_text(json.dumps(tl))
    gh = FakeGitHub([library()])
    with pytest.raises(stage.StageError, match=r"(?s)teams.*release"):
        run(tree, video, gh, dry_run=True)
    with pytest.raises(stage.StageError, match=r"(?s)teams.*release"):
        run(tree, video, gh)
    assert gh.uploads() == [] and gh.calls == [] and not docs.exists()


def test_default_build_finds_a_render_published_under_demo_videos_published(tmp_path, monkeypatch):
    root = tmp_path / "demo-videos"
    monkeypatch.delenv("DEMO_VIDEOS_DATA", raising=False)
    monkeypatch.setenv("DEMO_VIDEOS_PUBLISHED", str(tmp_path / "elsewhere"))
    assert stage.default_build(root, "gallery") == tmp_path / "elsewhere" / "gallery" / "latest"
    (root / ".data" / "splice" / "gallery").mkdir(parents=True)
    assert stage.default_build(root, "gallery") == root / ".data" / "splice" / "gallery"
