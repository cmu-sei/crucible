"""demo-videos/scripts/attach_videos.py: copies each committed timeline's MP4 from the draft
library release onto a draft docs release (deploy.yml), or checks they're all there (demo-videos.yml).

Never calls the real `gh`: every test injects FakeGh, which answers the few `gh api` calls the
script makes from an in-memory set of releases.
"""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from .conftest import REPO

SCRIPT = REPO / "scripts" / "attach_videos.py"
R = "owner/docs"
LIB_ID, DRAFT_ID = 7, 9
TAG = "12.23.2026-1"


def script():
    spec = importlib.util.spec_from_file_location("attach_videos", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def mp4(video_id: str) -> bytes:
    return f"mp4 bytes of {video_id}".encode() * 50


class FakeGh:
    """The GitHub releases API of one repository, through `gh api`."""

    def __init__(self, repo=R, *, library=True, draft=True, draft_is_draft=True):
        self.repo = repo
        self.calls: list[list[str]] = []
        self.blobs: dict[int, bytes] = {}
        self.uploads: dict[str, bytes] = {}
        self.deleted: list[int] = []
        self.fail_upload = False
        self.serve: dict[int, bytes] = {}  # asset id -> bytes to serve instead of the real ones
        self.releases = [{"id": 1, "tag_name": "12.22.2026-1", "draft": False, "assets": [],
                          "upload_url": self.upload_url(1)}]
        if library:
            self.releases.append({"id": LIB_ID, "tag_name": "demo-videos-library", "draft": True,
                                  "assets": [], "upload_url": self.upload_url(LIB_ID)})
        if draft:
            self.releases.append({"id": DRAFT_ID, "tag_name": TAG, "draft": draft_is_draft, "assets": [],
                                  "upload_url": self.upload_url(DRAFT_ID)})
        self._next = 100

    def upload_url(self, rid):
        return f"https://uploads.example.test/repos/{self.repo}/releases/{rid}/assets{{?name,label}}"

    def release(self, rid):
        return next(r for r in self.releases if r["id"] == rid)

    def add_asset(self, rid, name, data, digest=None):
        self._next += 1
        self.release(rid)["assets"].append({"id": self._next, "name": name, "size": len(data),
                                            "digest": digest if digest is not None else f"sha256:{sha(data)}"})
        self.blobs[self._next] = data
        return self._next

    def stage(self, video_id, data):
        return self.add_asset(LIB_ID, f"crucible-{video_id}-{sha(data)[:12]}.mp4", data)

    def visible(self):
        # a token without write access doesn't see drafts
        return self.releases

    def __call__(self, argv, sink=None):
        self.calls.append(list(argv))
        assert argv[0] == "api", argv
        a = argv[1:]
        base = f"repos/{self.repo}/releases"
        if a == [f"{base}?per_page=100", "--paginate"]:
            rel = [{k: v for k, v in r.items() if k != "assets"} for r in self.visible()]
            # two pages, the way `gh api --paginate` prints them: one JSON array after another
            return 0, json.dumps(rel[:1]) + json.dumps(rel[1:]), ""
        if len(a) == 2 and a[1] == "--paginate" and a[0].startswith(base + "/") and a[0].endswith("/assets?per_page=100"):
            rid = int(a[0][len(base) + 1:].split("/")[0])
            return 0, json.dumps(self.release(rid)["assets"]), ""
        if a[:2] == ["-H", "Accept: application/octet-stream"] and a[2].startswith(base + "/assets/"):
            aid = int(a[2].rsplit("/", 1)[1])
            assert sink is not None, "downloads stream to a sink"
            data = self.serve.get(aid, self.blobs[aid])
            for i in range(0, len(data), 64):
                sink(data[i:i + 64])
            return 0, "", ""
        if a[:2] == ["-X", "POST"]:
            assert "--input" in a and "Content-Type: application/octet-stream" in a, a
            if self.fail_upload:
                return 1, "", "HTTP 502: Bad Gateway"
            url = a[-1]
            rid = int(url.split("/releases/")[1].split("/")[0])
            name = url.split("?name=")[1]
            data = Path(a[a.index("--input") + 1]).read_bytes()
            self.uploads[name] = data
            aid = self.add_asset(rid, name, data)
            return 0, json.dumps({"id": aid, "name": name, "size": len(data), "digest": f"sha256:{sha(data)}"}), ""
        if a[:2] == ["-X", "DELETE"] and a[2].startswith(base + "/"):
            rid = int(a[2].rsplit("/", 1)[1])
            assert self.release(rid)["draft"], "never delete a published release"
            self.deleted.append(rid)
            self.releases = [r for r in self.releases if r["id"] != rid]
            return 0, "", ""
        raise AssertionError(f"unexpected gh call: {argv}")


class ReadOnlyGh(FakeGh):
    def visible(self):
        return [r for r in self.releases if not r["draft"]]


def docs_root(tmp_path, ids, *, without_mp4=()):
    """A docs repo with docs/assets/videos/<id>/timeline.json for each id; each with `mp4` of
    mp4(id) unless listed in without_mp4."""
    for i in ids:
        d = tmp_path / "docs" / "assets" / "videos" / i
        d.mkdir(parents=True)
        tl = {"format": 1, "video": i, "output": f"crucible-{i}.mp4", "scenes": []}
        if i not in without_mp4:
            tl["mp4"] = {"sha256": sha(mp4(i)), "size": len(mp4(i))}
        (d / "timeline.json").write_text(json.dumps(tl))
    return tmp_path


def run(argv, gh, root, capsys):
    rc = script().main(argv, gh=gh, root=root, sleep=lambda s: None)
    out, err = capsys.readouterr()
    return rc, out, err


def downloads(gh):
    return [c for c in gh.calls if "Accept: application/octet-stream" in c]


def uploads(gh):
    return [c for c in gh.calls if c[1:3] == ["-X", "POST"]]


FIX = "uv run demo-videos stage --video"
README = "Publish a Video to the Docs Site"


def test_attaches_every_video_to_the_draft_as_crucible_id_mp4(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha", "beta"])
    gh = FakeGh()
    gh.stage("alpha", mp4("alpha"))
    gh.stage("beta", mp4("beta"))
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 0, err
    assert gh.uploads == {"crucible-alpha.mp4": mp4("alpha"), "crucible-beta.mp4": mp4("beta")}
    assert all(f"/releases/{DRAFT_ID}/assets?name=" in c[-1] for c in uploads(gh))
    assert gh.deleted == []
    assert [a["name"] for a in gh.release(DRAFT_ID)["assets"]] == ["crucible-alpha.mp4", "crucible-beta.mp4"]
    assert len(gh.release(LIB_ID)["assets"]) == 2  # the library is only read


def test_an_asset_of_the_right_name_with_another_digest_is_ignored_and_reported_missing(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha", "beta"])
    gh = FakeGh()
    gh.stage("alpha", mp4("alpha"))
    # a re-staged cut: same name, other bytes
    gh.add_asset(LIB_ID, f"crucible-beta-{sha(mp4('beta'))[:12]}.mp4", b"another cut", digest=f"sha256:{sha(b'another cut')}")
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "beta" in err and "digest" in err
    assert "alpha:" not in err
    assert downloads(gh) == [] and uploads(gh) == []
    assert gh.deleted == [DRAFT_ID]


def test_one_missing_video_of_ten_lists_every_missing_one_and_deletes_the_draft(tmp_path, capsys):
    ids = [f"v{i}" for i in range(10)]
    root = docs_root(tmp_path, ids, without_mp4=["v3"])
    gh = FakeGh()
    for i in ids:
        if i not in ("v3", "v7"):
            gh.stage(i, mp4(i))
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "v3:" in err and "v7:" in err
    assert f"{FIX} v3" in err and f"{FIX} v7" in err and README in err
    assert uploads(gh) == [] and downloads(gh) == []  # nothing attached before every video is found
    assert gh.deleted == [DRAFT_ID]
    assert all(r["tag_name"] != TAG for r in gh.releases)


def test_a_timeline_without_mp4_is_reported_missing(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"], without_mp4=["alpha"])
    gh = FakeGh()
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "alpha:" in err and "no mp4" in err and f"{FIX} alpha" in err
    assert gh.deleted == [DRAFT_ID]


def test_a_download_that_doesnt_match_the_digest_stops_before_uploading(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha", "beta"])
    gh = FakeGh()
    gh.stage("alpha", mp4("alpha"))
    aid = gh.stage("beta", mp4("beta"))
    gh.serve[aid] = mp4("beta")[:-10]  # truncated
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "beta" in err and "SHA-256" in err
    assert uploads(gh) == []  # every download is checked before the first upload
    assert gh.deleted == [DRAFT_ID]


def test_an_upload_failure_deletes_the_draft(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])
    gh = FakeGh()
    gh.stage("alpha", mp4("alpha"))
    gh.fail_upload = True
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "502" in err
    assert gh.deleted == [DRAFT_ID]


def test_tag_fails_when_the_library_isnt_there(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])
    gh = FakeGh(library=False)
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "demo-videos-library" in err and "alpha:" in err
    assert "::warning::" not in out + err
    assert gh.deleted == [DRAFT_ID]


def test_tag_fails_with_a_read_only_token(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])
    gh = ReadOnlyGh()
    gh.stage("alpha", mp4("alpha"))
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 1
    assert TAG in err and "draft" in err
    assert uploads(gh) == [] and gh.deleted == []


def test_tag_never_touches_a_published_release(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"], without_mp4=["alpha"])
    gh = FakeGh(draft_is_draft=False)
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "not a draft" in err
    assert uploads(gh) == [] and gh.deleted == []


def test_check_passes_when_every_video_is_in_the_library(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha", "beta"])
    gh = FakeGh(draft=False)
    gh.stage("alpha", mp4("alpha"))
    gh.stage("beta", mp4("beta"))
    rc, out, err = run(["--check", "--repo", R], gh, root, capsys)
    assert rc == 0, err
    assert "::warning::" not in out + err
    assert "2 video(s)" in out
    assert downloads(gh) == [] and uploads(gh) == [] and gh.deleted == []


def test_check_lists_missing_videos_and_exits_1_when_the_library_is_visible(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha", "beta", "gamma"], without_mp4=["gamma"])
    gh = FakeGh(draft=False)
    gh.stage("alpha", mp4("alpha"))
    rc, out, err = run(["--check", "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "beta:" in err and "gamma:" in err and "alpha:" not in err
    assert f"{FIX} beta" in err and README in err
    assert uploads(gh) == [] and gh.deleted == []


def test_check_warns_and_passes_when_the_token_cant_see_the_library(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])
    gh = ReadOnlyGh(draft=False)
    gh.stage("alpha", mp4("alpha"))
    rc, out, err = run(["--check", "--repo", R], gh, root, capsys)
    assert rc == 0
    assert "::warning::" in out
    assert "maintainer" in out and README in out


def test_a_failed_release_listing_is_an_error_even_for_check(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])

    def gh(argv, sink=None):
        return 1, "", "HTTP 401: Bad credentials"

    rc, out, err = run(["--check", "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "401" in err


def test_repo_defaults_to_github_repository_then_cmu_sei_crucible(tmp_path, monkeypatch):
    mod = script()
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    assert mod.parse_args(["--check"]).repo == "cmu-sei/crucible"
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/fork")
    assert mod.parse_args(["--check"]).repo == "someone/fork"
    assert mod.parse_args(["--check", "--repo", "a/b"]).repo == "a/b"


def test_needs_exactly_one_of_tag_and_check(tmp_path):
    mod = script()
    with pytest.raises(SystemExit):
        mod.parse_args([])
    with pytest.raises(SystemExit):
        mod.parse_args(["--check", "--tag", TAG])


def test_the_committed_timelines_are_read_from_the_root(tmp_path, capsys):
    # the default root is the docs repo that holds the script
    assert script().ROOT == REPO.parent


def test_the_default_runner_streams_stdout_to_the_sink(tmp_path, monkeypatch):
    # a stand-in `gh` on PATH, never the real one
    fake = tmp_path / "bin" / "gh"
    fake.parent.mkdir()
    fake.write_text('#!/bin/sh\nhead -c 3000000 /dev/zero\necho "args: $*" >&2\nexit 3\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}:/usr/bin:/bin")
    got = []
    rc, out, err = script().run_gh(["api", "x"], sink=got.append)
    assert (rc, out, err.strip()) == (3, "", "args: api x")
    assert b"".join(got) == b"\0" * 3000000 and len(got) > 1
    assert script().run_gh(["api", "x"])[0] == 3
    monkeypatch.setenv("PATH", str(tmp_path / "nowhere"))  # no gh at all
    assert script().run_gh(["api", "x"])[0] == 127


class LaggyGh(FakeGh):
    """GitHub's release listing shows a just-created draft only after a moment."""

    def __init__(self, hidden_listings, **kw):
        super().__init__(**kw)
        self.hidden = hidden_listings

    def visible(self):
        if self.hidden > 0:
            self.hidden -= 1
            return [r for r in self.releases if r["tag_name"] != TAG]
        return self.releases


def test_tag_waits_for_a_just_created_draft_to_appear_in_the_listing(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])
    gh = LaggyGh(2)
    gh.stage("alpha", mp4("alpha"))
    waits = []
    rc = script().main(["--tag", TAG, "--repo", R], gh=gh, root=root, sleep=waits.append)
    err = capsys.readouterr().err
    assert rc == 0, err
    assert gh.uploads.keys() == {"crucible-alpha.mp4"} and len(waits) == 2


def test_tag_gives_up_on_a_draft_that_never_appears(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])
    gh = LaggyGh(10_000)
    gh.stage("alpha", mp4("alpha"))
    waits = []
    rc = script().main(["--tag", TAG, "--repo", R], gh=gh, root=root, sleep=waits.append)
    err = capsys.readouterr().err
    assert rc == 1 and TAG in err and uploads(gh) == []
    assert 0 < sum(waits) <= 60


def test_check_fails_for_a_never_staged_video_even_when_the_library_isnt_visible(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha", "beta"], without_mp4=("beta",))
    gh = ReadOnlyGh()
    gh.stage("alpha", mp4("alpha"))
    rc, out, err = run(["--check", "--repo", R], gh, root, capsys)
    assert rc == 1 and "beta" in err and "alpha" not in err.replace("alpha,", "")
    assert FIX in err


def test_check_with_require_library_fails_when_the_library_isnt_visible(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])
    gh = ReadOnlyGh()
    gh.stage("alpha", mp4("alpha"))
    rc, out, err = run(["--check", "--require-library", "--repo", R], gh, root, capsys)
    assert rc == 1 and "::error::" in err and "demo-videos-library" in err


def embed(root, page, video_id):
    """A docs page that embeds crucible-<id>.mp4 the way the real pages do."""
    url = f"https://github.com/cmu-sei/crucible/releases/latest/download/crucible-{video_id}.mp4"
    p = root / "docs" / page
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f'<video class="demo-video" controls preload="metadata" poster="../assets/videos/{video_id}/poster.jpg">\n'
                 f'  <source src="{url}" type="video/mp4">\n</video>\n\n'
                 f"If the video doesn't play in your browser, [download it]({url}).\n")


def test_tag_fails_when_a_page_embeds_a_video_whose_timeline_was_deleted(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])
    embed(root, "alpha/index.md", "alpha")
    embed(root, "beta/index.md", "beta")  # docs/assets/videos/beta/ is gone
    gh = FakeGh()
    gh.stage("alpha", mp4("alpha"))
    gh.stage("beta", mp4("beta"))
    rc, out, err = run(["--tag", TAG, "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "beta:" in err and "beta/index.md" in err and "timeline.json" in err and "alpha:" not in err
    assert uploads(gh) == [] and gh.deleted == [DRAFT_ID]


@pytest.mark.parametrize("gh_class", [FakeGh, ReadOnlyGh])
def test_check_fails_when_a_page_embeds_a_video_whose_timeline_was_deleted(tmp_path, capsys, gh_class):
    root = docs_root(tmp_path, ["alpha"])
    embed(root, "index.md", "beta")
    gh = gh_class(draft=False)
    gh.stage("alpha", mp4("alpha"))
    gh.stage("beta", mp4("beta"))
    rc, out, err = run(["--check", "--repo", R], gh, root, capsys)
    assert rc == 1
    assert "beta:" in err and "index.md" in err and "alpha:" not in err


def test_an_embedded_video_with_its_timeline_passes(tmp_path, capsys):
    root = docs_root(tmp_path, ["alpha"])
    embed(root, "alpha/index.md", "alpha")
    gh = FakeGh(draft=False)
    gh.stage("alpha", mp4("alpha"))
    rc, out, err = run(["--check", "--repo", R], gh, root, capsys)
    assert rc == 0, err


def embedded_without_a_staged_timeline(root):
    """The videos the pages under `root` embed that have no timeline.json with a valid mp4
    record (read_timelines lists a missing timeline too, with mp4 None and its problem)."""
    mod = script()
    staged = {v for v, m, problem in mod.read_timelines(root) if m is not None and not problem}
    return set(mod.embedded_videos(root)) - staged


def test_a_page_embedding_a_video_without_a_timeline_is_caught(tmp_path):
    root = docs_root(tmp_path, ["alpha", "gamma"], without_mp4=["gamma"])
    for v in ("alpha", "beta", "gamma"):
        embed(root, f"{v}/index.md", v)
    assert embedded_without_a_staged_timeline(root) == {"beta", "gamma"}


def test_the_committed_pages_embed_only_videos_with_timelines():
    embedded = script().embedded_videos(REPO.parent)
    assert embedded, "the docs pages embed no demo video: has the embed markup changed?"
    assert embedded_without_a_staged_timeline(REPO.parent) == set()


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("hang", ["exec sleep 30", "exec >&-\nexec sleep 30"], ids=["reading", "after-stdout-closes"])
def test_the_default_runner_gives_up_on_a_gh_call_that_hangs(tmp_path, monkeypatch, streaming, hang):
    """A hung transfer must fail (and so delete the draft) long before the job's timeout, also
    when gh closes its stdout and then stalls before exiting."""
    fake = tmp_path / "bin" / "gh"
    fake.parent.mkdir()
    fake.write_text(f"#!/bin/sh\n{hang}\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}:/usr/bin:/bin")
    mod = script()
    mod.GH_TIMEOUT_S = 0.5
    import time
    start = time.monotonic()
    rc, out, err = mod.run_gh(["api", "x"], sink=[].append if streaming else None)
    assert time.monotonic() - start < 10
    assert rc != 0 and "timed out" in err
