"""demo-videos render: content hashes, status files, publishing, pruning, the index and site.

The stages are replaced by a fake runner, so no ffmpeg, Chromium or Kokoro is needed."""

import json
import os
import shutil
from pathlib import Path

import pytest

from demo_videos import cli, render
from demo_videos.site import render_index_html

from .conftest import FIXTURES


@pytest.fixture
def env(repo, tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("DEMO_VIDEOS_DATA", str(data))
    monkeypatch.setenv("DEMO_VIDEOS_GIT_COMMIT", "abc123def4567890")
    monkeypatch.setenv("DEMO_VIDEOS_GIT_SUBJECT", "Add the self-test")
    monkeypatch.delenv("DEMO_VIDEOS_PUBLISHED", raising=False)
    return repo, data / "published"


class FakeRunner:
    """Records the stage argv and writes fake assembly outputs."""

    def __init__(self, fail: str | None = None):
        self.calls: list[list[str]] = []
        self.fail = fail
        self.states: list[str] = []

    def __call__(self, argv, log, env):
        self.calls.append(argv)
        pub = Path(env["DEMO_VIDEOS_DATA"]) / "published"
        st = json.loads((pub / argv[2] / os.listdir(pub / argv[2])[0] / "status.json").read_text())
        self.states.append(st["state"])
        with log.open("a") as f:
            f.write(f"fake {argv[0]}\n")
        if argv[0] == self.fail:
            with log.open("a") as f:
                f.write("Traceback: boom\n")
            return 3
        if argv[0] == "assemble":
            out = Path(argv[argv.index("--out") + 1])
            out.mkdir(parents=True, exist_ok=True)
            for ext in ("mp4", "vtt", "srt", "md", "chapters.txt"):
                (out / f"demo-videos-selftest.{ext}").write_text(ext)
            (out / "timeline.json").write_text(json.dumps({"duration_s": 31.5, "warnings": ["w1"]}))
        return 0


def opts(runner, takes=None):
    return render.RenderOptions(runner=runner, takes_dir=takes)


def test_hash_is_stable_and_tracks_inputs(env):
    root, _ = env
    vd = root / "videos" / "_selftest"
    (c,) = render.find_videos(root)
    h1 = c.hash
    assert len(h1) == 16 and render.find_videos(root)[0].hash == h1
    labels = [lbl for lbl, _ in render.hash_inputs(root, vd, c.video)]
    assert "video/video.yaml" in labels and "shared/voices.yaml" in labels
    assert any(lbl.startswith("fixtures/selftest/") for lbl in labels)
    assert "pipeline/uv.lock" in labels
    (vd / "video.yaml").write_text((vd / "video.yaml").read_text() + "\n# edit\n")
    h2 = render.find_videos(root)[0].hash
    assert h2 != h1
    (root / "videos" / "_shared" / "voices.yaml").write_text(
        (root / "videos" / "_shared" / "voices.yaml").read_text() + "\n")
    assert render.find_videos(root)[0].hash != h2
    assert render.content_hash(root, vd, c.video, version="9.9") != render.content_hash(root, vd, c.video)


def test_render_publishes_and_skips_when_unchanged(env, tmp_path):
    root, pub = env
    run = FakeRunner()
    rc, builds = render.render(root, changed=True, opts=opts(run, tmp_path / "takes"))
    assert rc == 0
    assert [c[0] for c in run.calls] == ["record", "narrate", "assemble"]
    assert "--takes-dir" in run.calls[0] and "--takes" in run.calls[2]
    assert set(run.states) == {"rendering"}
    (b,) = builds
    d = pub / "_selftest" / b.cand.hash
    for f in ("demo-videos-selftest.mp4", "demo-videos-selftest.vtt", "demo-videos-selftest.srt",
              "demo-videos-selftest.md", "demo-videos-selftest.chapters.txt", "build.log", "build.json",
              "status.json", "timeline.json"):
        assert (d / f).is_file(), f
    bj = json.loads((d / "build.json").read_text())
    assert bj["commit"]["sha"] == "abc123def4567890"
    assert bj["duration_s"] == 31.5 and bj["warnings"] == ["w1"]
    assert set(bj["timings"]) == {"record_s", "narrate_s", "assemble_s", "total_s"}
    assert json.loads((d / "status.json").read_text())["state"] == "done"
    assert os.readlink(pub / "_selftest" / "latest") == b.cand.hash
    idx = json.loads((pub / "index.json").read_text())
    (v,) = idx["videos"]
    assert v["state"] == "done" and v["latest"]["files"]["mp4"] == "demo-videos-selftest.mp4"
    assert "Video pipeline self-test" in (pub / "index.html").read_text()   # the local page, kept current
    html = render_index_html(idx)
    assert "Video pipeline self-test" in html
    assert f'src="_selftest/{b.cand.hash}/demo-videos-selftest.mp4"' in html
    assert '<track kind="captions"' in html and "abc123def456" in html

    run2 = FakeRunner()
    rc, builds = render.render(root, changed=True, opts=opts(run2))
    assert rc == 0 and builds == [] and run2.calls == []
    # --video renders even when up to date
    rc, builds = render.render(root, video="_selftest", opts=opts(run2))
    assert rc == 0 and len(builds) == 1 and len(run2.calls) == 3


def test_failed_build_reports_and_retries(env):
    root, pub = env
    rc, (b,) = render.render(root, changed=True, opts=opts(FakeRunner(fail="narrate")))
    assert rc == 1
    st = json.loads((b.dir / "status.json").read_text())
    assert st["state"] == "failed" and st["stage"] == "narrate" and "narrate failed (exit 3)" in st["error"]
    assert "Traceback: boom" in st["log_tail"]
    assert not (pub / "_selftest" / "latest").exists()
    html = render_index_html(json.loads((pub / "index.json").read_text()))
    assert "s-failed" in html and "Traceback: boom" in html and "build.log" in html
    # failed builds are retried by --changed; the old log is kept as build.log.prev
    run = FakeRunner()
    rc, _ = render.render(root, changed=True, opts=opts(run))
    assert rc == 0 and len(run.calls) == 3 and (b.dir / "build.log.prev").is_file()


def test_interrupted_build_is_rendered_again(env):
    root, pub = env
    (c,) = render.find_videos(root)
    b = render.Build(pub, c, {"sha": None})
    b.set("rendering", stage="record")
    assert render.needs_render(pub, c)
    run = FakeRunner()
    assert render.render(root, changed=True, opts=opts(run))[0] == 0 and len(run.calls) == 3


def test_invalid_video_fails_without_stages(env):
    root, pub = env
    vy = root / "videos" / "_selftest" / "video.yaml"
    vy.write_text(vy.read_text().replace("voice: puck", "voice: nobody"))
    run = FakeRunner()
    rc, (b,) = render.render(root, changed=True, opts=opts(run))
    assert rc == 1 and run.calls == []
    assert "not valid" in b.status["error"]


def test_prune_keeps_three_and_latest(tmp_path):
    vdir = tmp_path / "v"
    for i in range(6):
        d = vdir / f"h{i}"
        d.mkdir(parents=True)
        (d / "status.json").write_text(json.dumps({"created": f"2026-01-0{i + 1}T00:00:00Z"}))
    render.set_latest(vdir, "h0")
    removed = render.prune_builds(vdir)
    assert sorted(removed) == ["h1", "h2"]
    assert sorted(p.name for p in vdir.iterdir() if not p.is_symlink()) == ["h0", "h3", "h4", "h5"]


def test_prune_takes(tmp_path):
    sdir = tmp_path / "takes" / "vid" / "scene"
    for i in range(5):
        (sdir / f"2026010{i}T000000Z").mkdir(parents=True)
    (sdir / "latest").symlink_to("20260100T000000Z")
    assert render.prune_takes(tmp_path / "takes", "vid") == 1
    assert sorted(p.name for p in sdir.iterdir() if not p.is_symlink()) == [
        "20260100T000000Z", "20260102T000000Z", "20260103T000000Z", "20260104T000000Z"]


def test_index_drops_videos_no_longer_in_the_repo(env):
    root, pub = env
    for vid in ("gone", "_selftest"):  # published once, then removed from videos/
        (pub / vid / "h1").mkdir(parents=True)
        (pub / vid / "h1" / "status.json").write_text(json.dumps({"state": "done", "title": vid, "files": {}}))
    shutil.rmtree(root / "videos" / "_selftest")
    shutil.copytree(FIXTURES / "synthetic", root / "videos" / "synthetic")
    idx = render.write_site(root, pub)
    assert {v["id"]: v["state"] for v in idx["videos"]} == {"synthetic": "queued"}
    assert json.loads((pub / "index.json").read_text())["videos"][0]["id"] == "synthetic"
    html = (pub / "index.html").read_text()
    assert 'id="synthetic"' in html and 'id="gone"' not in html and 'id="_selftest"' not in html
    assert 'http-equiv="refresh"' in html
    assert (pub / "gone" / "h1" / "status.json").is_file()  # the old builds stay on disk
    assert (pub / "_selftest" / "h1" / "status.json").is_file()


def test_site_escapes():
    html = render_index_html({"videos": [{"id": "x", "title": "<b>T</b>", "state": "failed",
                                           "current": {"error": "<script>", "log_tail": "a<b", "path": "x/h/"},
                                           "builds": []}]})
    assert "<b>T</b>" not in html and "&lt;script&gt;" in html and "a&lt;b" in html


def test_cli_render_site_only(env, capsys):
    root, pub = env
    assert cli.main(["render", "--site-only"]) == 0
    assert (pub / "index.html").is_file() and (pub / "index.json").is_file()
    (pub / "index.html").unlink()
    assert cli.main(["render", "--index-only"]) == 0
    assert (pub / "index.json").is_file() and not (pub / "index.html").exists()
    assert cli.main(["render"]) == 2


# -- render --jobs: videos at once ------------------------------------------------------------


def _real_video_apps():
    from tests.conftest import FIXTURES, REPO
    from demo_videos.manifest import check_video_file, discover

    out = {}
    for f in discover(REPO):
        video, _ = check_video_file(f, REPO)
        out[f.parent.name] = render.video_apps(video)
    assert "_selftest" not in out  # a test fixture now (tests/fixtures/_selftest), not a video
    video, _ = check_video_file(FIXTURES / "_selftest" / "video.yaml", REPO)
    out["_selftest"] = render.video_apps(video)
    return out


def test_video_apps_of_the_real_videos():
    apps = _real_video_apps()
    assert apps["_selftest"] == frozenset()
    assert apps["ghosts"] == {"ghosts"} and apps["caster"] == {"caster"}
    assert apps["gallery"] >= {"gallery", "player"}
    assert apps["alloy"] >= {"alloy", "player", "caster", "steamfitter"}
    assert apps["blueprint"] >= {"blueprint", "player", "gallery", "cite"}
    assert apps["gameboard"] >= {"gameboard", "topomojo"}
    # videos that seed or change the same app never overlap
    for a, b in [("gallery", "player"), ("steamfitter", "player"), ("alloy", "caster"), ("blueprint", "cite"),
                 ("gameboard", "topomojo"), ("player", "cite"), ("alloy", "steamfitter")]:
        assert apps[a] & apps[b], (a, b)
    for a, b in [("ghosts", "caster"), ("topomojo", "cite"), ("ghosts", "gallery"), ("_selftest", "player")]:
        assert not apps[a] & apps[b], (a, b)


class _C:
    def __init__(self, id, apps):
        self.id, self.apps = id, frozenset(apps)


def test_schedule_bounds_jobs_and_never_overlaps_apps():
    import threading
    import time

    todo = [_C("a", {"x"}), _C("b", {"x", "y"}), _C("c", {"z"}), _C("d", set()), _C("e", {"y"})]
    lock = threading.Lock()
    running: dict[str, frozenset] = {}
    peak = [0]
    order = []

    def work(c):
        with lock:
            for other in running.values():
                assert not (other & c.apps), (c.id, running)
            running[c.id] = c.apps
            peak[0] = max(peak[0], len(running))
            order.append(c.id)
        time.sleep(0.05)
        with lock:
            del running[c.id]
        return c.id.upper()

    out = render.schedule(todo, 3, work, apps=lambda c: c.apps)
    assert out == ["A", "B", "C", "D", "E"]  # results in todo order
    assert peak[0] == 3 and order[:3] == ["a", "c", "d"]  # b waits for a (both use x)
    assert render.schedule(todo, 1, lambda c: c.id, apps=lambda c: c.apps) == ["a", "b", "c", "d", "e"]


def test_schedule_reraises_worker_errors():
    def work(c):
        raise RuntimeError(f"boom {c.id}")

    with pytest.raises(RuntimeError, match="boom"):
        render.schedule([_C("a", set()), _C("b", set())], 2, work, apps=lambda c: c.apps)


def test_render_jobs_renders_several_videos(env, add_video):
    import shutil

    root, pub = env
    shutil.copytree(root / "videos" / "_selftest", root / "videos" / "_selftest2")
    vy = root / "videos" / "_selftest2" / "video.yaml"
    vy.write_text(vy.read_text().replace("id: _selftest\n", "id: _selftest2\n", 1))
    run = FakeRunner()
    o = opts(run)
    o.jobs = 2
    rc, builds = render.render(root, changed=True, opts=o)
    assert rc == 0 and sorted(b.cand.id for b in builds) == ["_selftest", "_selftest2"]
    assert all(b.status["state"] == "done" for b in builds) and len(run.calls) == 6
    idx = json.loads((pub / "index.json").read_text())
    assert {v["id"]: v["state"] for v in idx["videos"]} == {"_selftest": "done", "_selftest2": "done"}
    # --video is repeatable; an unknown one is a usage error
    rc, builds = render.render(root, video=["_selftest2", "_selftest"], opts=o)
    assert rc == 0 and len(builds) == 2
    assert render.render(root, video=["_selftest", "nope"], opts=o)[0] == 2


def test_cli_render_jobs_option(env, monkeypatch):
    seen = {}

    def fake_render(root, *, video=None, changed=False, opts=None):
        seen.update(video=video, changed=changed, jobs=opts.jobs, parallel=opts.record_parallel)
        return 0, []

    monkeypatch.setattr(render, "render", fake_render)
    assert cli.main(["render", "--changed", "--jobs", "3", "--parallel", "2"]) == 0
    assert seen == {"video": None, "changed": True, "jobs": 3, "parallel": 2}
    assert cli.main(["render", "--video", "a", "--video", "b"]) == 0
    assert seen["video"] == ["a", "b"] and seen["jobs"] == 1
    assert cli.main(["render", "--changed", "--jobs", "0"]) == 2


def test_subprocess_runner_lowers_cpu_stages_only(tmp_path, monkeypatch):
    seen = []

    def fake_run(cmd, **kw):
        seen.append((cmd[3], kw.get("preexec_fn")))

        class P:
            returncode = 0
        return P()

    monkeypatch.setattr(render.subprocess, "run", fake_run)
    for stage in ("seed", "record", "narrate", "assemble"):
        assert render.subprocess_runner([stage, "--video", "x"], tmp_path / "log", {}) == 0
    assert [(s, f is not None) for s, f in seen] == [
        ("seed", False), ("record", False), ("narrate", True), ("assemble", True)]


def test_schedule_stop_starts_nothing_more():
    import threading

    started: list[str] = []
    flag = threading.Event()

    def work(c):
        started.append(c.id)
        flag.set()  # the first video asks to stop while it renders
        return c.id.upper()

    todo = [_C("a", {"x"}), _C("b", {"x"}), _C("c", {"x"})]
    assert render.schedule(todo, 2, work, apps=lambda c: c.apps, stop=flag.is_set) == ["A", None, None]
    assert started == ["a"]
    flag.clear()
    started.clear()
    assert render.schedule(todo, 1, work, apps=lambda c: c.apps, stop=flag.is_set) == ["A", None, None]
    assert started == ["a"]


def test_render_stop_file_finishes_the_running_video_and_unqueues_the_rest(env, tmp_path):
    import shutil

    root, pub = env
    shutil.copytree(root / "videos" / "_selftest", root / "videos" / "_selftest2")
    vy = root / "videos" / "_selftest2" / "video.yaml"
    vy.write_text(vy.read_text().replace("id: _selftest\n", "id: _selftest2\n", 1))
    stop = tmp_path / "next" / ".ready"
    inner = FakeRunner()

    def run(argv, log, env_):
        if argv[0] == "assemble":  # a deploy's new code arrives while the first video renders
            stop.parent.mkdir(parents=True, exist_ok=True)
            stop.touch()
        return inner(argv, log, env_)

    o = opts(run)
    o.stop_file = stop  # one at a time (test_schedule_stop_starts_nothing_more covers --jobs 2)
    rc, builds = render.render(root, changed=True, opts=o)
    assert rc == 0 and len(builds) == 1 and builds[0].status["state"] == "done"
    left = ({"_selftest", "_selftest2"} - {builds[0].cand.id}).pop()
    vdir = pub / left
    assert not any(vdir.glob("*/status.json")), "the video not started has no queued status left"
    idx = {v["id"]: v["state"] for v in json.loads((pub / "index.json").read_text())["videos"]}
    assert idx[builds[0].cand.id] == "done" and idx[left] == "queued"  # no build yet
    # with the new code in place, the next run renders the one left
    stop.unlink()
    rc, builds = render.render(root, changed=True, opts=o)
    assert rc == 0 and [b.cand.id for b in builds] == [left]


def test_render_stop_file_restores_an_earlier_failed_status(env, tmp_path):
    root, pub = env
    rc, builds = render.render(root, changed=True, opts=opts(FakeRunner(fail="record")))
    assert rc == 1 and builds[0].status["state"] == "failed"
    bdir = builds[0].dir
    failed = json.loads((bdir / "status.json").read_text())
    stop = tmp_path / "stop"
    stop.touch()
    o = opts(FakeRunner())
    o.stop_file = stop
    rc, builds = render.render(root, changed=True, opts=o)
    assert rc == 0 and builds == []
    assert json.loads((bdir / "status.json").read_text()) == failed


def test_cli_render_stop_file_option(env, monkeypatch):
    seen = {}

    def fake_render(root, *, video=None, changed=False, opts=None):
        seen["stop_file"] = opts.stop_file
        return 0, []

    monkeypatch.setattr(render, "render", fake_render)
    assert cli.main(["render", "--changed", "--stop-file", "/src/next/.ready"]) == 0
    assert seen["stop_file"] == Path("/src/next/.ready")
    assert cli.main(["render", "--changed"]) == 0 and seen["stop_file"] is None


# -- render --changed --apps (the `record` deploy mode) and --dry-run ----------------------


@pytest.fixture
def needs_player(monkeypatch):
    """Make the self-test video need app `player` (its one app scene is a fixture)."""
    monkeypatch.setattr(render, "video_apps", lambda video: frozenset({"player"}) if video else frozenset())


def test_parse_apps():
    assert render.parse_apps(None) is None
    assert render.parse_apps("") == frozenset() == render.parse_apps(" , ")
    assert render.parse_apps("GraySpace, player steamfitter") == {"grayspace", "player", "steamfitter"}


def test_changed_holds_a_video_whose_apps_are_down(env, needs_player, capsys):
    root, pub = env
    (c,) = render.find_videos(root)
    run = FakeRunner()
    o = opts(run)
    o.apps = frozenset({"grayspace"})
    rc, builds = render.render(root, changed=True, opts=o)
    assert rc == 0 and builds == [] and run.calls == []
    assert not (pub / "_selftest" / c.hash).exists()  # never queued: no status written
    assert "_selftest held: no build of" in capsys.readouterr().out
    # the same video renders once its app is up, and with no --apps (the full stack)
    o.apps = frozenset({"player", "grayspace"})
    rc, (b,) = render.render(root, changed=True, opts=o)
    assert rc == 0 and b.status["state"] == "done" and len(run.calls) == 3


def test_held_failed_build_is_neither_retried_nor_touched(env, needs_player):
    root, pub = env
    rc, (b,) = render.render(root, changed=True, opts=opts(FakeRunner(fail="narrate")))
    assert rc == 1
    before = (b.dir / "status.json").read_text()
    run = FakeRunner()
    o = opts(run)
    o.apps = frozenset()
    rc, builds = render.render(root, changed=True, opts=o)
    assert rc == 0 and builds == [] and run.calls == []
    assert (b.dir / "status.json").read_text() == before
    # without --apps it's retried, as before
    rc, _ = render.render(root, changed=True, opts=opts(run))
    assert rc == 0 and len(run.calls) == 3


def test_up_to_date_video_is_skipped_whatever_the_apps(env, needs_player):
    root, pub = env
    rc, _ = render.render(root, changed=True, opts=opts(FakeRunner()))
    assert rc == 0
    plan = render.changed_plan(pub, render.find_videos(root), frozenset())
    assert [(c.id, a) for c, a, _ in plan] == [("_selftest", "skip")]


def test_dry_run_changes_nothing(env, needs_player, tmp_path, capsys):
    root, pub = env
    o = opts(FakeRunner(), tmp_path / "takes")
    o.apps = frozenset()
    assert render.dry_run(root, changed=True, opts=o) == 0
    out = capsys.readouterr().out
    assert "_selftest" in out and ": hold: no build of" in out and "needs app(s) not up: player" in out
    assert "0 to render, 1 held (apps not up), 0 up to date" in out
    o.apps = None
    assert render.dry_run(root, changed=True, opts=o) == 0
    out = capsys.readouterr().out
    assert ": render: no build of" in out and "1 to render, 0 held" in out
    assert not pub.exists() and not (tmp_path / "takes").exists()


def test_cli_render_dry_run_and_apps(env, needs_player, capsys):
    root, pub = env
    assert cli.main(["render", "--changed", "--dry-run", "--apps", ""]) == 0
    assert "1 held" in capsys.readouterr().out
    assert cli.main(["render", "--video", "_selftest", "--apps", "player"]) == 2
    assert not pub.exists()


def test_scoped_shared_files_are_hashed_only_by_the_videos_using_them(env):
    """render.SCOPED_SHARED: a shared file added for one video leaves every other video's hash as
    it was; the video whose slides use it (its template, or vars.logo) hashes it."""
    root, _ = env
    vd = root / "videos" / "_selftest"
    shared = root / "videos" / "_shared"
    for rel in render.SCOPED_SHARED:
        assert (shared / rel).is_file(), rel
    (c,) = render.find_videos(root)
    labels = {lbl for lbl, _ in render.hash_inputs(root, vd, c.video)}
    assert not labels & {f"shared/{rel}" for rel in render.SCOPED_SHARED}
    h1 = c.hash
    (shared / "slides" / "entry-alongside.html").write_text("changed")
    (shared / "slides" / "logos" / "grayspace.svg").write_text("<svg/>")
    assert render.find_videos(root)[0].hash == h1
    # a video that uses them hashes them
    y = (vd / "video.yaml").read_text()
    y = y.replace("template: slides/entry.html", "template: slides/entry-alongside.html", 1)
    (vd / "video.yaml").write_text(y)
    (c2,) = render.find_videos(root)
    labels = {lbl for lbl, _ in render.hash_inputs(root, vd, c2.video)}
    assert "shared/slides/entry-alongside.html" in labels
    assert "shared/slides/logos/grayspace.svg" not in labels
    h2 = c2.hash
    (shared / "slides" / "entry-alongside.html").write_text("changed again")
    assert render.find_videos(root)[0].hash != h2


def _refuse_releases(monkeypatch):
    from demo_videos import releases

    seen = []

    def gate(root, apps, source_root, *, unreleased):
        seen.append(unreleased)
        raise releases.ReleaseError("not at the pinned releases (releases.yaml): Player.Ui is at 0123abcd")

    monkeypatch.setattr(releases, "release_gate", gate)
    return seen


def test_render_checks_the_release_pins_before_it_resets_any_data(env, tmp_path, monkeypatch):
    # a clone off its pin must refuse the build before the seed stage resets the demo data
    root, pub = env
    seen = _refuse_releases(monkeypatch)
    (c,) = render.find_videos(root)
    c.video.seed = ["player"]
    run = FakeRunner()
    b = render.render_one(root, pub, c, {}, opts(run, tmp_path / "takes"))
    assert run.calls == [] and seen == [False]
    assert b.status["state"] == "failed" and "Player.Ui is at 0123abcd" in b.status["error"]
    assert "shift-log" in b.status["error"]


def test_recut_checks_the_release_pins_before_it_resets_any_data(env, tmp_path, monkeypatch, capsys):
    root, _ = env
    seen = _refuse_releases(monkeypatch)
    video = cli._load_video(root, "_selftest")
    video.seed = ["player"]
    monkeypatch.setattr(cli, "_load_video", lambda root, ref: video)
    calls = []
    monkeypatch.setattr(cli, "main", lambda argv: calls.append(argv) or 0)
    args = cli.build_parser().parse_args(["recut", "_selftest", "--takes-dir", str(tmp_path / "takes")])
    assert cli.cmd_recut(args) == 1
    assert calls == [] and seen == [False]
    err = capsys.readouterr().err
    assert "shift-log" in err and "Player.Ui is at 0123abcd" in err


def test_cli_render_changed_takes_the_apps_from_the_environment(env, monkeypatch):
    seen = {}

    def fake_render(root, *, video=None, changed=False, opts=None):
        seen["apps"] = opts.apps
        return 0, []

    monkeypatch.setattr(render, "render", fake_render)
    monkeypatch.setenv("DEMO_VIDEOS_SEED_APPS", "player, gallery")
    assert cli.main(["render", "--changed"]) == 0
    assert seen["apps"] == {"player", "gallery"}
    assert cli.main(["render", "--changed", "--apps", "cite"]) == 0  # --apps wins
    assert seen["apps"] == {"cite"}
    assert cli.main(["render", "--video", "_selftest"]) == 0  # --video renders whatever its apps
    assert seen["apps"] is None
    monkeypatch.delenv("DEMO_VIDEOS_SEED_APPS")
    assert cli.main(["render", "--changed"]) == 0
    assert seen["apps"] is None
