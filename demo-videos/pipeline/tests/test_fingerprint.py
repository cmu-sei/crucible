"""Per-scene footage fingerprints (demo_videos.fingerprint) and the renderer's per-scene
decision: which scenes it records, which takes it reuses (pipeline/FORMATS.md section 11).

The stages are a fake runner whose `record` writes takes the way the recorder does (a clip,
meta.json, and the take linked under its footage fingerprint), so no Chromium is needed."""

import dataclasses
import itertools
import json
import shutil
from pathlib import Path

import pytest
import yaml

from demo_videos import fingerprint as fpmod
from demo_videos import narrate, render
from demo_videos.fingerprint import Fingerprinter
from demo_videos.manifest import SeedCall, load_video
from demo_videos.shared import Pronunciation
from demo_videos.text import PronunciationTable

from .conftest import FIXTURES, REPO

SCENES = ["first", "second", "third"]
TAKE_NO = itertools.count(1)


@pytest.fixture
def multi(repo, tmp_path, monkeypatch):
    """A repo with videos/_multi (three app scenes), a published dir and takes."""
    shutil.copytree(FIXTURES / "_multi", repo / "videos" / "_multi")
    shutil.rmtree(repo / "videos" / "_selftest")
    data = tmp_path / "data"
    monkeypatch.setenv("DEMO_VIDEOS_DATA", str(data))
    monkeypatch.setenv("DEMO_VIDEOS_GIT_COMMIT", "abc123")
    monkeypatch.delenv("DEMO_VIDEOS_PUBLISHED", raising=False)
    return repo


def video(root):
    v, issues = load_video(root / "videos" / "_multi" / "video.yaml", root)
    assert v is not None, issues
    return v


def fps(root, v=None):
    return {k: f.value for k, f in Fingerprinter(root).video(v or video(root)).items()}


def edit_yaml(root, fn):
    vy = root / "videos" / "_multi" / "video.yaml"
    data = yaml.safe_load(vy.read_text())
    fn(data)
    vy.write_text(yaml.safe_dump(data, sort_keys=False))


def scene_of(data, sid):
    return next(s for s in data["scenes"] if s["id"] == sid)


# -- what changes a fingerprint, and what doesn't ------------------------------------------


def test_fingerprint_is_stable_and_per_scene(multi):
    a = fps(multi)
    assert list(a) == SCENES and len(set(a.values())) == 3
    assert all(len(v) == fpmod.FP_LEN for v in a.values())
    assert fps(multi) == a


@pytest.mark.parametrize("change", ["text", "hold", "title", "budget", "slide", "timelapse"])
def test_narration_and_assembly_edits_keep_every_fingerprint(multi, change):
    before = fps(multi)

    def fn(d):
        s = scene_of(d, "second")
        if change == "text":
            s["beats"][0]["text"] = "Completely new narration for the first beat."
        elif change == "hold":
            s["beats"][2]["hold_min_s"] = 5
        elif change == "title":
            s["title"] = "A new chapter title"
        elif change == "budget":
            s["budget_s"] = 45
        elif change == "slide":
            d["scenes"][0]["beats"][1]["text"] = "A new title card line."
        elif change == "timelapse":
            s["beats"][1]["timelapse"] = True

    edit_yaml(multi, fn)
    assert fps(multi) == before


def test_pronunciations_and_voices_keep_every_fingerprint(multi):
    before = fps(multi)
    shared = multi / "videos" / "_shared"
    p = shared / "pronunciations.yaml"
    p.write_text(p.read_text().replace("CITE: sight", "CITE: site") + "  Brightwater: Bright water\n")
    v = shared / "voices.yaml"
    v.write_text(v.read_text().replace("speed: 1.25", "speed: 1.2"))
    assert fps(multi) == before


def test_one_scene_script_changes_only_that_scene(multi):
    before = fps(multi)
    s = multi / "videos" / "_multi" / "scenes" / "second.py"
    s.write_text(s.read_text().replace("demo.pause(1.0)", "demo.pause(1.5)"))
    after = fps(multi)
    assert [k for k in SCENES if after[k] != before[k]] == ["second"]


@pytest.mark.parametrize("change", ["beat-id", "cut", "expect", "start_url", "login"])
def test_footage_fields_of_the_entry_change_that_scene(multi, change):
    before = fps(multi)
    v = video(multi)
    sc = v.scene("third")
    if change == "beat-id":
        sc = dataclasses.replace(sc, beats=[dataclasses.replace(sc.beats[0], id="intro")] + sc.beats[1:])
    elif change == "cut":
        sc = dataclasses.replace(sc, beats=sc.beats[:2] + [dataclasses.replace(sc.beats[2], cut=True, text="")])
    elif change == "expect":
        sc = dataclasses.replace(sc, expect="Something else.")
    elif change == "start_url":
        sc = dataclasses.replace(sc, start_url="fixture:selftest/index.html?x=1")
    elif change == "login":
        sc = dataclasses.replace(sc, login="planner")
    v.scenes = [sc if s.id == "third" else s for s in v.scenes]
    after = fps(multi, v)
    assert [k for k in SCENES if after[k] != before[k]] == ["third"]


def test_a_helper_next_to_the_scripts_changes_every_scene(multi):
    before = fps(multi)
    (multi / "videos" / "_multi" / "scenes" / "_helper.py").write_text("X = 2\n")
    after = fps(multi)
    assert all(after[k] != before[k] for k in SCENES)


def test_an_earlier_scenes_after_call_changes_the_later_scenes(multi):
    before = fps(multi)
    v = video(multi)
    v.scenes = [dataclasses.replace(s, after=[SeedCall("gallery", "set_move", [1])]) if s.id == "first" else s
                for s in v.scenes]
    after = fps(multi, v)
    assert after["first"] != before["first"]  # its own entry
    assert after["second"] != before["second"] and after["third"] != before["third"]


def test_scene_order_without_state_keeps_fingerprints(multi):
    before = fps(multi)
    v = video(multi)
    app = [s for s in v.scenes if s.kind == "app"]
    v.scenes = [v.scenes[0], app[2], app[0], app[1], v.scenes[-1]]
    assert fps(multi, v) == before


def test_seed_files_change_every_scene_of_a_seeded_video(multi):
    seed = multi / "seed"
    seed.mkdir()
    for f in ("__init__.py", "core.py", "ids.py", "gallery.py"):
        (seed / f).write_text("# seed\n")
    v = video(multi)
    v.seed = ["gallery"]
    before = fps(multi, v)
    (seed / "gallery.py").write_text("# seed v2\n")
    after = fps(multi, v)
    assert all(after[k] != before[k] for k in SCENES)
    (seed / ".terraform").mkdir()  # what a run leaves behind never counts
    (seed / "gallery" / ".x").parent.mkdir()
    (seed / "gallery" / ".x").write_text("state")
    assert fps(multi, v) == after


def test_version_and_recorder_code_change_every_scene(multi, monkeypatch, tmp_path):
    v = video(multi)
    before = fps(multi)
    assert {k: f.value for k, f in Fingerprinter(multi, version="9.9").video(v).items()} != before
    pkg = tmp_path / "pkg"
    shutil.copytree(fpmod.paths.PACKAGE_DIR, pkg, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(fpmod.paths.PACKAGE_DIR.parent / "uv.lock", tmp_path / "uv.lock")
    monkeypatch.setattr(fpmod.paths, "PACKAGE_DIR", pkg)
    base = fps(multi)
    (pkg / "scene_api.py").write_text((pkg / "scene_api.py").read_text() + "\n# a change\n")
    after = fps(multi)
    assert all(after[k] != base[k] for k in SCENES)


STACK = """\
apiVersion: apps/v1
kind: Deployment
metadata: {name: crucible-content}
spec:
  replicas: 1
  template:
    spec:
      initContainers:
        - name: wait-for-deps
          image: public.ecr.aws/docker/library/postgres:17.12-alpine
          command: [sh, -c, "until pg_isready; do sleep 3; done"]
      containers:
        - name: gallery-api
          image: docker.io/cmusei/gallery-api:1.13.0
          resources: {requests: {cpu: 100m}}
        - name: cite-api
          image: docker.io/cmusei/cite-api:1.14.0
        - name: db
          image: public.ecr.aws/docker/library/postgres:17.12-alpine
"""


def test_stack_digests_per_app_without_resources(multi):
    d = multi / "deploy" / "crucible"
    d.mkdir(parents=True)
    (d / "content.yaml").write_text(STACK)
    (d / "README.md").write_text("docs\n")
    base = fpmod.stack_digests(multi)
    assert {"gallery", "cite", "common"} <= set(base)
    (d / "content.yaml").write_text(STACK.replace("cpu: 100m", "cpu: 300m").replace("replicas: 1", "replicas: 2"))
    (d / "README.md").write_text("more docs\n")
    assert fpmod.stack_digests(multi) == base
    # a wait-for-* init container only waits: a fix to it changes nothing
    (d / "content.yaml").write_text(STACK.replace("until pg_isready;", "until pg_isready -U x;"))
    assert fpmod.stack_digests(multi) == base
    (d / "content.yaml").write_text(STACK.replace("gallery-api:1.13.0", "gallery-api:1.14.0"))
    new = fpmod.stack_digests(multi)
    assert new["gallery"] != base["gallery"] and new["cite"] == base["cite"] and new["common"] == base["common"]
    (d / "content.yaml").write_text(STACK.replace("postgres:17.12", "postgres:17.13"))
    assert fpmod.stack_digests(multi)["common"] != base["common"]


def test_a_scene_sees_its_apps_stack_only(multi):
    d = multi / "deploy" / "crucible"
    d.mkdir(parents=True)
    (d / "content.yaml").write_text(STACK)
    v = video(multi)
    v.scenes = [dataclasses.replace(s, app={"first": "gallery", "second": "cite"}.get(s.id, s.app),
                                    start_url="/") if s.id in ("first", "second") else s for s in v.scenes]
    before = fps(multi, v)
    assert "stack/gallery" in Fingerprinter(multi).scene(v, v.scene("first")).inputs
    assert not any(k.startswith("stack/") for k in Fingerprinter(multi).scene(v, v.scene("third")).inputs)
    (d / "content.yaml").write_text(STACK.replace("gallery-api:1.13.0", "gallery-api:1.14.0"))
    after = fps(multi, v)
    assert [k for k in SCENES if after[k] != before[k]] == ["first"]


GS_KUST = """apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources: [chart.yaml]
patches:
  - target: {kind: Deployment, name: grayspace}
    patch: |-
      apiVersion: apps/v1
      kind: Deployment
      metadata: {name: grayspace}
      spec:
        template:
          spec:
            containers:
              - name: grayspace
                resources:
                  requests: {cpu: 250m}
"""
GS_CHART = """apiVersion: apps/v1
kind: Deployment
metadata: {name: grayspace}
spec:
  template:
    spec:
      containers:
        - name: grayspace
          image: cmusei/grayspace:1.1.1
          resources: {requests: {cpu: 200m}}
"""


def test_grayspace_stack_is_only_in_grayspace_scenes(multi):
    """deploy/grayspace/ (fingerprint.EXTRA_STACKS) is `stack/grayspace` of GraySpace scenes
    only: a change there re-records no other scene, and its sizing and docs none at all."""
    crucible = multi / "deploy" / "crucible"
    crucible.mkdir(parents=True)
    (crucible / "content.yaml").write_text(STACK)
    gs = multi / "deploy" / "grayspace"
    gs.mkdir(parents=True)
    (gs / "kustomization.yaml").write_text(GS_KUST)
    (gs / "chart.yaml").write_text(GS_CHART)
    (gs / "stack.yaml").write_text("apps: {grayspace: {base_url: http://grayspace.test}}\n")
    (gs / "README.md").write_text("docs\n")
    v = video(multi)
    v.scenes = [dataclasses.replace(s, app={"first": "gallery", "second": "grayspace"}.get(s.id, s.app),
                                    start_url="/") if s.id in ("first", "second") else s for s in v.scenes]
    before = fps(multi, v)
    first = Fingerprinter(multi).scene(v, v.scene("first")).inputs
    second = Fingerprinter(multi).scene(v, v.scene("second")).inputs
    assert "stack/grayspace" not in first and "stack/grayspace" in second
    assert second["stack/grayspace"] != "none"
    # sizing (in the chart and in a kustomize patch string) and the README change nothing
    (gs / "kustomization.yaml").write_text(GS_KUST.replace("cpu: 250m", "cpu: 500m"))
    (gs / "chart.yaml").write_text(GS_CHART.replace("cpu: 200m", "cpu: 300m"))
    (gs / "README.md").write_text("more docs\n")
    assert fps(multi, v) == before
    for f, old, new in [("chart.yaml", "1.1.1", "1.1.2"), ("stack.yaml", "grayspace.test", "gs.test")]:
        text = (gs / f).read_text()
        (gs / f).write_text(text.replace(old, new))
        after = fps(multi, v)
        assert [k for k in SCENES if after[k] != before[k]] == ["second"], f
        (gs / f).write_text(text)
    # and without deploy/grayspace/ the other scenes are as they were
    shutil.rmtree(gs)
    assert fps(multi, v)["first"] == before["first"]


# -- the renderer's decision ----------------------------------------------------------------


class Runner:
    """Fake stages. `record` makes a take per recorded scene, linked by fingerprint as the
    recorder does; `assemble` writes the outputs and a timeline naming the takes."""

    def __init__(self, root, takes):
        self.root, self.takes = root, takes
        self.calls = []

    def __call__(self, argv, log, env):
        self.calls.append(argv)
        v = video(self.root)
        if argv[0] == "record":
            scenes = [argv[i + 1] for i, a in enumerate(argv) if a == "--scene"] or SCENES
            fper = Fingerprinter(self.root)
            for sid in scenes:
                d = self.takes / "_multi" / sid / f"20261203T{next(TAKE_NO):06d}Z-aaaaaa"
                d.mkdir(parents=True)
                (d / "clip.mkv").write_text("clip")
                (d / "meta.json").write_text(json.dumps({"ok": True, "dry_run": False}))
                link = d.parent / "latest"
                if link.is_symlink():
                    link.unlink()
                link.symlink_to(d.name)
                fpmod.link_take(d, fper.scene(v, v.scene(sid)), "record")
        if argv[0] == "assemble":
            out = Path(argv[argv.index("--out") + 1])
            out.mkdir(parents=True, exist_ok=True)
            for ext in ("mp4", "vtt", "srt", "md", "chapters.txt"):
                (out / f"demo-videos-multi.{ext}").write_text(ext)
            chosen = dict(a.split("=", 1) for a in argv[argv.index("--out"):] if "=" in a)
            (out / "timeline.json").write_text(json.dumps({
                "duration_s": 30, "warnings": [],
                "scenes": [{"scene": s, "take": chosen.get(s)} for s in SCENES]}))
        return 0

    def stages(self):
        return [c[0] for c in self.calls]

    def recorded(self):
        rec = [c for c in self.calls if c[0] == "record"]
        if not rec:
            return []
        named = [rec[0][i + 1] for i, a in enumerate(rec[0]) if a == "--scene"]
        return named or SCENES

    def assembled_takes(self):
        asm = [c for c in self.calls if c[0] == "assemble"][-1]
        return dict(asm[i + 1].split("=", 1) for i, a in enumerate(asm) if a == "--take")


def run(root, takes, **kw):
    r = Runner(root, takes)
    rc, builds = render.render(root, changed=not kw.get("video"), video=kw.get("video"),
                               opts=render.RenderOptions(runner=r, takes_dir=takes, rerecord=kw.get("rerecord", False)))
    assert rc == 0
    return r, builds


@pytest.fixture
def rendered(multi, tmp_path):
    """_multi rendered once: every scene recorded."""
    takes = tmp_path / "takes"
    r, (b,) = run(multi, takes)
    assert r.recorded() == SCENES and r.stages() == ["record", "narrate", "assemble"]
    assert "--scene" not in r.calls[0]  # every scene: no --scene list
    first = r.assembled_takes()
    assert sorted(first) == SCENES
    bj = json.loads((b.dir / "build.json").read_text())
    assert bj["recorded"] == SCENES and bj["scenes"]["first"]["take"] == first["first"]
    return multi, takes, first


def test_unchanged_renders_nothing(rendered):
    root, takes, _ = rendered
    r, builds = run(root, takes)
    assert builds == [] and r.calls == []


def test_narration_only_change_records_nothing(rendered):
    root, takes, first = rendered
    edit_yaml(root, lambda d: scene_of(d, "second")["beats"][0].update(text="New words for the overview."))
    r, (b,) = run(root, takes)
    assert r.recorded() == [] and r.stages() == ["narrate", "assemble"]  # no seed, no record
    assert r.assembled_takes() == first
    assert json.loads((b.dir / "build.json").read_text())["recorded"] == []


def test_pronunciation_only_change_records_nothing(rendered):
    root, takes, first = rendered
    p = root / "videos" / "_shared" / "pronunciations.yaml"
    # an entry the video never says: no new build at all
    p.write_text(p.read_text() + "  Zanzibar: Zan zi bar\n")
    r, builds = run(root, takes)
    assert builds == []
    # an entry the narration uses: a new build that re-voices and reassembles only
    p.write_text(p.read_text() + "  Brightwater: Bright water\n")
    r, (b,) = run(root, takes)
    assert r.stages() == ["narrate", "assemble"] and r.assembled_takes() == first


def test_one_scene_change_records_only_that_scene(rendered):
    root, takes, first = rendered
    s = root / "videos" / "_multi" / "scenes" / "third.py"
    s.write_text(s.read_text().replace("demo.pause(1.5)", "demo.pause(2.0)"))
    r, (b,) = run(root, takes)
    assert r.recorded() == ["third"]
    rec = [c for c in r.calls if c[0] == "record"][0]
    assert rec[rec.index("--scene") + 1] == "third" and rec.count("--scene") == 1
    got = r.assembled_takes()
    assert got["first"] == first["first"] and got["second"] == first["second"] and got["third"] != first["third"]
    log = (b.dir / "build.log").read_text()
    assert "third: record" in log and "changed: scene/script" in log and "first: reuse take" in log


def test_a_shared_input_change_records_every_scene(rendered):
    root, takes, first = rendered
    (root / "videos" / "_multi" / "scenes" / "_helper.py").write_text("X = 3\n")
    r, _ = run(root, takes)
    assert r.recorded() == SCENES
    assert all(r.assembled_takes()[k] != first[k] for k in SCENES)


def test_rerecord_records_every_scene(rendered):
    root, takes, _ = rendered
    r, _ = run(root, takes, video="_multi", rerecord=True)
    assert r.recorded() == SCENES
    r, _ = run(root, takes, video="_multi")  # --video alone rebuilds and reuses
    assert r.recorded() == []


def test_reverting_a_change_reuses_the_older_take(rendered):
    root, takes, first = rendered
    s = root / "videos" / "_multi" / "scenes" / "first.py"
    orig = s.read_text()
    s.write_text(orig + "\n# temp\n")
    run(root, takes)
    s.write_text(orig)
    r, _ = run(root, takes, video="_multi")  # (--changed: the old build is still done)
    assert r.recorded() == [] and r.assembled_takes() == first  # content-addressed: the old take


def test_a_lost_take_is_recorded_again(rendered):
    root, takes, first = rendered
    shutil.rmtree(takes / "_multi" / "second" / first["second"])
    edit_yaml(root, lambda d: scene_of(d, "first")["beats"][0].update(text="Other words."))
    r, _ = run(root, takes)
    assert r.recorded() == ["second"]


def test_pruning_keeps_the_takes_published_builds_use(rendered):
    root, takes, first = rendered
    for i in range(4):  # four newer takes of `first`, none published
        d = takes / "_multi" / "first" / f"20261204T00000{i}Z-bbbbbb"
        d.mkdir()
        (d / "meta.json").write_text("{}")
    pub = render.published_dir(root)
    protect = render.build_takes(pub, "_multi")
    assert protect["first"] == {first["first"]}
    render.prune_takes(takes, "_multi", keep=3, protect=protect)
    left = sorted(p.name for p in (takes / "_multi" / "first").iterdir() if p.name.startswith("2026"))
    assert first["first"] in left and len(left) == 4
    assert fpmod.find_take(takes, "_multi", "first", fps(root)["first"]) is not None


# -- takes from before fingerprints ---------------------------------------------------------


def test_takes_without_a_fingerprint_are_recorded_again(multi, tmp_path):
    takes = tmp_path / "takes"
    for i, sid in enumerate(SCENES):  # as the old recorder left them: no fingerprint.json, no link
        d = takes / "_multi" / sid / f"20261202T00000{i}Z-cccccc"
        d.mkdir(parents=True)
        (d / "clip.mkv").write_text("clip")
        (d / "meta.json").write_text(json.dumps({"ok": True, "dry_run": False}))
    r, _ = run(multi, takes)
    assert r.recorded() == list(SCENES)


def test_render_writes_no_takes_manifest(rendered):
    root, _, _ = rendered
    assert not (render.published_dir(root) / "takes.json").exists()


def test_cli_takes_lists_each_scenes_take(rendered, capsys):
    from demo_videos import cli

    root, takes, first = rendered
    assert cli.main(["takes", "--takes-dir", str(takes)]) == 0
    assert "3 of 3 app scene(s) have a take" in capsys.readouterr().out


def test_cli_recut_plan(rendered, capsys):
    from demo_videos import cli

    root, takes, _ = rendered
    s = root / "videos" / "_multi" / "scenes" / "second.py"
    s.write_text(s.read_text() + "\n# edit\n")
    assert cli.main(["recut", "_multi", "--plan", "--takes-dir", str(takes), "--scene", "first"]) == 0
    out = capsys.readouterr().out
    assert "1 of 3 app scene(s) reuse their take, 2 to record" in out
    assert "first: record" in out and "second: record" in out and "third: reuse take" in out


# -- narration: only the pronunciation entries a beat uses ----------------------------------


def test_cache_key_takes_only_the_entries_a_beat_uses(puck):
    from demo_videos.manifest import Beat

    t1 = PronunciationTable([Pronunciation("CITE", "sight"), Pronunciation("TopoMojo", "Topo Mojo")])
    t2 = PronunciationTable([Pronunciation("CITE", "sight"), Pronunciation("TopoMojo", "Toe po mo jo")])
    cite = Beat(id="b", text="Open CITE.")
    topo = Beat(id="b", text="Open TopoMojo.")
    assert narrate.beat_cache_key(cite, puck, t1)[0] == narrate.beat_cache_key(cite, puck, t2)[0]
    assert narrate.beat_cache_key(topo, puck, t1)[0] != narrate.beat_cache_key(topo, puck, t2)[0]
    assert t1.matching("Open CITE and TopoMojo's view.") == {"CITE": "sight", "TopoMojo": "Topo Mojo"}
    assert t1.matching("[TopoMojo](/x/) and CITES") == {}  # inline markup and other words don't count


def test_a_narration_cached_under_the_old_whole_table_key_is_a_hit(puck, tmp_path, monkeypatch):
    from demo_videos.manifest import Beat

    table = PronunciationTable([Pronunciation("CITE", "sight")])
    beat = Beat(id="b", text="Open CITE.")
    key, sents, version = narrate.beat_cache_key(beat, puck, table)
    old = narrate.cache_key(puck.engine, puck.voice, puck.speed, "Open sight.", version, puck.post,
                            narrate.LEGACY_TABLE_DIGESTS[0])
    assert narrate.legacy_cache_keys(sents, puck, version) == [old] and old != key
    entry = narrate.entry_dir(tmp_path, old)
    entry.mkdir(parents=True)
    (entry / "audio.wav").write_bytes(b"")
    (entry / "marks.json").write_text(json.dumps({"cache_key": old, "duration_s": 1.0, "audio": "audio.wav",
                                                 "sentences": []}))

    class NoEngine:
        def version(self, voice):
            return version

        def synthesize(self, *a, **k):
            raise AssertionError("synthesized a beat the old cache has")

    n = narrate.narrate_beat(beat, puck, table, tmp_path, engine=NoEngine())
    assert n.cache_hit and n.cache_key == old  # the old key, so the assembler's scene cache hits too


@pytest.fixture
def puck(repo):
    return narrate.load_preset(repo, "puck")


def test_real_videos_have_fingerprints_for_every_app_scene():
    from .conftest import REPO

    for c in render.find_videos(REPO):
        assert c.video is not None, c.errors
        assert set(c.fps) == {s.id for s in c.video.scenes if s.kind == "app"}, c.id


PINS = """format: 1
apps:
  caster: [Caster.Api, Caster.Ui]
  cite: [CITE.Api, CITE.Ui]
repos:
  Caster.Api: {github: cmu-sei/caster.api, path: caster/caster.api, tag: '3.9.0', commit: a1}
  Caster.Ui: {github: cmu-sei/caster.ui, path: caster/caster.ui, tag: '3.10.0', commit: b2}
  CITE.Api: {github: cmu-sei/cite.api, path: cite/cite.api, tag: '1.14.1', commit: c3}
  CITE.Ui: {github: cmu-sei/cite.ui, path: cite/cite.ui, tag: '1.14.1', commit: d4}
"""


def apps_video(root, apps):
    v = video(root)
    v.scenes = [dataclasses.replace(s, app=apps[s.id], start_url="/") if s.id in apps else s for s in v.scenes]
    return v


def test_pin_change_changes_only_that_apps_scenes(multi):
    (multi / "releases.yaml").write_text(PINS)
    v = apps_video(multi, {"first": "caster", "second": "cite"})
    inp = Fingerprinter(multi).scene(v, v.scene("first")).inputs
    assert inp["app/Caster.Ui"] == "3.10.0@b2" and inp["app/Caster.Api"] == "3.9.0@a1"
    assert not any(k.startswith("app/CITE") for k in inp)
    before = fps(multi, v)
    (multi / "releases.yaml").write_text(PINS.replace("tag: '3.10.0', commit: b2", "tag: '3.10.1', commit: b3"))
    after = fps(multi, v)
    assert [k for k in SCENES if after[k] != before[k]] == ["first"]


def test_an_app_without_pins_is_unpinned(multi):
    (multi / "releases.yaml").write_text(PINS)
    v = apps_video(multi, {"first": "topomojo"})
    assert Fingerprinter(multi).scene(v, v.scene("first")).inputs["app/topomojo"] == "unpinned"


def test_fixture_scene_has_no_app_inputs(multi):
    (multi / "releases.yaml").write_text(PINS)
    v = video(multi)
    assert not any(k.startswith("app/") for k in Fingerprinter(multi).scene(v, v.scene("first")).inputs)


def test_release_apps_skip_fixture_pages(multi):
    # the recorder checks the same apps the fingerprint pins: none for a fixture page
    from demo_videos.fingerprint import release_apps
    sc = video(multi).scenes[0]
    on_stack = dataclasses.replace(sc, app="caster", start_url="/projects")
    assert "caster" in release_apps(on_stack)
    assert release_apps(dataclasses.replace(on_stack, start_url="fixture:selftest/index.html")) == set()


# -- REUSES covers every scene file a scene loads ----------------------------------------------

def _loaded_scene_files(script: Path) -> set[str]:
    """The scene files (not `_*` helpers, which the fingerprint covers anyway) that `script`
    loads, relative to videos/: `Path(__file__).with_name("<file>.py")` (its own video), a path
    built as `... / "<video>" / "scenes" / "<file>.py"`, or any string that is exactly the name
    of a scene file next to it."""
    import ast

    video = script.parent.parent.name
    siblings = {p.name for p in script.parent.glob("*.py")}
    out: set[str] = set()
    for node in ast.walk(ast.parse(script.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in siblings:
            out.add(f"{video}/scenes/{node.value}")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            parts, n = [], node
            while isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div):
                parts.insert(0, n.right)
                n = n.left
            names = [p.value if isinstance(p, ast.Constant) and isinstance(p.value, str) else None for p in parts]
            if len(names) >= 3 and names[-2] == "scenes" and names[-3] and str(names[-1]).endswith(".py"):
                out.add(f"{names[-3]}/scenes/{names[-1]}")
    return {r for r in out if not Path(r).name.startswith("_") and r != f"{video}/scenes/{script.name}"}


def _undeclared_loads(videos: Path) -> dict[str, list[str]]:
    from demo_videos.manifest import scan_script

    out = {}
    for script in sorted(videos.glob("*/scenes/*.py")):
        declared = set(scan_script(script.read_text(encoding="utf-8")).reuses or [])
        missing = sorted(_loaded_scene_files(script) - declared)
        if missing:
            out[script.relative_to(videos).as_posix()] = missing
    return out


def test_every_scene_declares_the_scene_files_it_loads_in_reuses():
    """A scene that loads another scene file (its own video's or another's) without naming it
    in REUSES leaves that file out of its footage fingerprint: a change to it wouldn't re-record."""
    videos = REPO / "videos"
    # the detector sees the loads the committed scenes make (so an empty result means something)
    assert "player/scenes/vms.py" in _loaded_scene_files(videos / "player" / "scenes" / "participant.py")
    assert "gameboard/scenes/scoreboard.py" in _loaded_scene_files(videos / "gameboard" / "scenes" / "game.py")
    assert "gallery/scenes/participant.py" in _loaded_scene_files(videos / "platform" / "scenes" / "wall_feed.py")
    assert _loaded_scene_files(videos / "caster" / "scenes" / "edit.py") == set()  # loads only _tree.py
    assert _undeclared_loads(videos) == {}


def test_an_undeclared_scene_file_load_is_found(tmp_path):
    scenes = tmp_path / "videos" / "app" / "scenes"
    scenes.mkdir(parents=True)
    for name in ("a.py", "b.py", "_helper.py"):
        (scenes / name).write_text("def run(demo, vars):\n    pass\n")
    (scenes / "c.py").write_text(
        "from pathlib import Path\n"
        "B = Path(__file__).with_name('b.py')\n"
        "H = Path(__file__).with_name('_helper.py')\n"
        "O = Path(__file__).resolve().parents[2] / 'other' / 'scenes' / 'x.py'\n"
        "REUSES = ['other/scenes/x.py']\n")
    assert _undeclared_loads(tmp_path / "videos") == {"app/scenes/c.py": ["app/scenes/b.py"]}
