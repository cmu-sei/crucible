"""Pipeline support for a cross-app video (videos/platform; docs/reviews/platform/design.md,
section 3, G1-G7): reusing another video's scene scripts, cut beats, before/after seed calls,
the runtime rule, the platform entry slate, the seed order and recording lanes. Every option
is opt-in: the last tests check that no video in the repo changes."""

import json
import random
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml

from demo_videos import cli, events, render, rules, seeding
from demo_videos import timeline as tl
from demo_videos.manifest import (
    SeedCall,
    check_video_file,
    discover,
    parse_video,
    reused_videos,
    validate_video,
)
from demo_videos.scene_api import Demo, TakeEnded

from .conftest import FIXTURES, REPO
from .test_recorder_units import Clock, FakePage, FakeXDo


# -- a repo with an app video and a platform video that reuses it ---------------------------

APP_SCRIPT = '''\
def setup(demo, vars):
    pass


def run(demo, vars):
    demo.beat("list")
    demo.beat("open")
    demo.beat("read")
    demo.beat("search")
'''


def _selftest_slides():
    d = yaml.safe_load((FIXTURES / "_selftest/video.yaml").read_text())
    return d["scenes"][0], d["scenes"][-1]  # the entry slate + title card, and the outro


def app_video(name="gallery"):
    title, outro = _selftest_slides()
    return {
        "id": name, "title": "Gallery", "voice": "puck", "output_name": name, "budget_total_s": 90,
        "scenes": [title, {
            "id": "wall", "title": "The wall", "kind": "app", "app": "fixture",
            "start_url": "fixture:selftest/index.html", "script": "scenes/wall.py", "budget_s": 40,
            "expect": "the wall", "beats": [{"id": b, "text": f"The {b} beat."} for b in ("list", "open", "read", "search")],
        }, outro],
    }


def platform_video(**scene):
    sc = {
        "id": "gallery-wall", "title": "The wall", "kind": "app", "app": "fixture",
        "start_url": "fixture:selftest/index.html", "script": "../gallery/scenes/wall.py", "budget_s": 30,
        "expect": "the wall",
        "beats": [{"id": "list", "text": "The wall lists the articles."}, {"id": "open", "text": "One opens."},
                  {"id": "read", "cut": True}, {"id": "search", "cut": True}],
    }
    sc.update(scene)
    title, outro = _selftest_slides()
    return {"id": "platform", "title": "Crucible", "voice": "puck", "output_name": "crucible-platform",
            "budget_total_s": 100, "seed": ["gallery", "player"], "scenes": [title, sc, outro]}


def write(repo, name, data, scripts=None):
    d = repo / "videos" / name
    (d / "scenes").mkdir(parents=True, exist_ok=True)
    (d / "video.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    for fname, src in (scripts or {}).items():
        (d / "scenes" / fname).write_text(src)
    return d / "video.yaml"


@pytest.fixture
def xrepo(repo):
    shutil.copytree(REPO / "seed", repo / "seed", ignore=shutil.ignore_patterns("__pycache__"))
    write(repo, "gallery", app_video(), {"wall.py": APP_SCRIPT, "_helper.py": "X = 1\n"})
    return repo


def errs(issues):
    return [str(i) for i in issues if i.level == "error"]


def check(repo, data, scripts=None):
    vy = write(repo, "platform", data, scripts)
    return check_video_file(vy, repo)


# -- G1: another video's scene script ----------------------------------------------------------


def test_reused_script_is_accepted_and_its_beats_checked(xrepo):
    video, issues = check(xrepo, platform_video())
    assert errs(issues) == []
    assert reused_videos(video, xrepo) == ["gallery"]
    # a beat the reused script never starts
    data = platform_video()
    data["scenes"][1]["beats"].append({"id": "nope", "cut": True})
    _, issues = check(xrepo, data)
    assert any("beat 'nope' is never started in videos/gallery/scenes/wall.py" in e for e in errs(issues))
    # a demo.beat() of the reused script that the scene doesn't list
    data = platform_video()
    data["scenes"][1]["beats"].pop()
    _, issues = check(xrepo, data)
    assert any('demo.beat("search") has no beat' in e for e in errs(issues))


@pytest.mark.parametrize("script", [
    "../../pipeline/x.py",
    "../_shared/slides/x.py",
    "../_selftest/scenes/shift_log.py",
    "../gallery/wall.py",  # not in scenes/
    "../../../etc/passwd",
])
def test_reused_script_outside_another_videos_scenes_is_rejected(xrepo, script):
    (xrepo / "pipeline").mkdir(exist_ok=True)
    (xrepo / "pipeline" / "x.py").write_text(APP_SCRIPT)
    (xrepo / "videos" / "_shared" / "slides" / "x.py").write_text(APP_SCRIPT)
    (xrepo / "videos" / "gallery" / "wall.py").write_text(APP_SCRIPT)
    _, issues = check(xrepo, platform_video(script=script))
    assert any("must be inside the video directory, or in another video's scenes/" in e for e in errs(issues)), issues


def test_missing_reused_script_is_an_error(xrepo):
    _, issues = check(xrepo, platform_video(script="../gallery/scenes/nope.py"))
    assert any("script '../gallery/scenes/nope.py' not found" in e for e in errs(issues))


def hashed(repo, name="platform"):
    (c,) = [c for c in render.find_videos(repo) if c.id == name]
    return c, [lbl for lbl, _ in render.hash_inputs(repo, c.yaml.parent, c.video)]


def test_hash_includes_the_reused_scenes_and_changes_with_them(xrepo):
    check(xrepo, platform_video())
    c, labels = hashed(xrepo)
    assert {"reused/gallery/scenes/wall.py", "reused/gallery/scenes/_helper.py"} <= set(labels)
    assert not any(lbl.startswith("reused/") and "video.yaml" in lbl for lbl in labels)
    h1 = c.hash
    # the app video's manifest is not an input: only its scenes/
    gy = xrepo / "videos" / "gallery" / "video.yaml"
    gy.write_text(gy.read_text() + "# edited\n")
    assert hashed(xrepo)[0].hash == h1
    (xrepo / "videos" / "gallery" / "scenes" / "_helper.py").write_text("X = 2\n")
    assert hashed(xrepo)[0].hash != h1
    # the app video itself reuses nothing
    assert not any(lbl.startswith("reused/") for lbl in hashed(xrepo, "gallery")[1])


def test_reuses_declares_a_helper_of_another_video(xrepo):
    own = APP_SCRIPT.replace("def setup", 'REUSES = ["gallery/scenes/_helper.py"]\n\n\ndef setup')
    data = platform_video(script="scenes/own.py")
    data["seed"] = []
    video, issues = check(xrepo, data, {"own.py": own})
    assert errs(issues) == []
    assert reused_videos(video, xrepo) == ["gallery"]
    assert "reused/gallery/scenes/_helper.py" in hashed(xrepo)[1]
    for bad, msg in [('REUSES = ["../pipeline/x.py"]', "must be <video>/scenes/<file>"),
                     ('REUSES = ["_shared/slides/entry.html"]', "must be <video>/scenes/<file>"),
                     ('REUSES = ["gallery/scenes/nope.py"]', "no such file"),
                     ("REUSES = [NAME]", "must be a literal list")]:
        _, issues = check(xrepo, data, {"own.py": APP_SCRIPT.replace("def setup", bad + "\n\n\ndef setup")})
        assert any(msg in e for e in errs(issues)), (bad, issues)


# -- G2: cut beats -----------------------------------------------------------------------------


def test_cut_beat_properties(xrepo):
    video, issues = check(xrepo, platform_video())
    scene = video.scenes[1]
    assert [b.id for b in scene.kept_beats] == ["list", "open"]
    assert scene.trailing_cut == ["read", "search"]
    # the budget estimate skips cut beats
    assert scene.estimated_s() == pytest.approx(2.2 + sum(b.estimated_s() for b in scene.kept_beats))


@pytest.mark.parametrize("extra, msg", [
    ({"text": "Narrated."}, "it takes no 'text'"),
    ({"hold_min_s": 2}, "it takes no 'hold_min_s'"),
    ({"timelapse": True}, "it takes no 'timelapse'"),
    ({"cut": "yes"}, "'cut' must be true or false"),
])
def test_cut_beat_takes_no_narration(xrepo, extra, msg):
    data = platform_video()
    data["scenes"][1]["beats"][2].update(extra)
    video, issues = check(xrepo, data)
    assert any(msg in e for e in errs(issues)), issues


def test_scene_with_only_cut_beats_is_an_error(xrepo):
    data = platform_video()
    for b in data["scenes"][1]["beats"]:
        b.pop("text", None)
        b["cut"] = True
    _, issues = check(xrepo, data)
    assert any("a scene must keep at least one beat" in e for e in errs(issues))


def test_cut_beat_on_a_slide_is_an_error():
    d = yaml.safe_load((FIXTURES / "_selftest/video.yaml").read_text())
    d["scenes"][0]["beats"][0] = {"id": "entry", "template": "slides/entry.html", "cut": True}
    video, parsed = parse_video(d, "video.yaml", FIXTURES / "_selftest/video.yaml")
    assert any("'cut' only applies to app scenes" in e for e in errs(validate_video(video, REPO, "video.yaml")))


@pytest.fixture
def demo_env(tmp_path):
    def make(beats, cut=(), end_at=None):
        clock = Clock()
        demo = Demo(FakePage(clock), xdo=FakeXDo(), beats=beats, cut=cut, end_at=end_at, rng=random.Random(1),
                    clock=clock, sleep=clock.sleep)
        log = events.EventLog(tmp_path / f"events-{len(beats)}.jsonl", origin=clock(), clock=clock)
        demo.start_logging(log)
        return demo, clock, log
    return make


def test_middle_cut_beat_is_hidden_and_has_no_window(demo_env):
    demo, clock, log = demo_env(["a", "b", "c"], cut=["b"])
    demo.beat("a")
    clock.sleep(2)
    demo.beat("b")
    assert demo.offcamera  # waits in a cut beat don't count towards the visible-wait limit
    clock.sleep(3)
    demo.beat("c")
    assert not demo.offcamera
    clock.sleep(2)
    evs = sorted(log.events, key=lambda e: (e["t_start"], e["seq"]))
    assert events.check_events(evs) == []
    assert [e["beat"] for e in evs if e["action"] == "beat"] == ["a", "c"]
    (hid,) = [e for e in evs if e["action"] == "hidden"]
    assert (hid["t_start"], hid["t_end"], hid["beat"]) == (2.0, 5.0, "b")
    # the planned scene has no footage from the cut beat's span
    plan = tl.plan_app_scene("s", "S", "take", evs, 7.0, [tl.BeatSpec("a", 1.5), tl.BeatSpec("c", 1.5)])
    footage = [(p.src_start, p.src_end) for p in plan.pieces if p.kind == "footage"]
    assert footage and all(e <= 2.0 + 1e-6 or s >= 5.0 - 1e-6 for s, e in footage), footage
    assert {n["beat"] for n in plan.narration} <= {"a", "c"}


def test_leading_cut_beat_runs_off_camera(demo_env):
    demo, clock, log = demo_env(["start", "a"], cut=["start"])
    demo.beat("start")
    clock.sleep(4)
    demo.beat("a")
    clock.sleep(1)
    assert [e["beat"] for e in log.events if e["action"] == "beat"] == ["a"]
    windows = tl.beat_windows(log.events, 5.0)
    assert [(w.beat, w.start) for w in windows] == [("a", 4.0)]


def test_trailing_cut_ends_the_take_before_later_actions(demo_env):
    demo, clock, log = demo_env(["a", "b", "c"], cut=["b", "c"], end_at="b")
    done = []

    def run():
        demo.beat("a")
        try:
            demo.beat("b")
            done.append("save")  # the cut beat's action: must not run
            demo.beat("c")
        except Exception:  # a script's own broad except doesn't swallow the end of the take
            done.append("swallowed")

    with pytest.raises(TakeEnded):
        run()
    assert done == []
    assert [e["beat"] for e in log.events if e["action"] == "beat"] == ["a"]


# -- G2 + G3 in the recorder (browser, display and seed calls faked) ----------------------------

REC_SCRIPT = '''\
from pathlib import Path
ORDER = Path(__file__).with_name("order.txt")


def note(s):
    with ORDER.open("a") as f:
        f.write(s + "\\n")


def setup(demo, vars):
    note("setup")


def run(demo, vars):
    note("run")
    demo.beat("a")
    demo.beat("b")
    note("after-b")
    FAIL
'''


@pytest.fixture
def fake_recorder(repo, monkeypatch):
    from demo_videos import browser, display, login, xdo

    vdir = repo / "videos" / "rec"
    order = vdir / "scenes" / "order.txt"

    def note(s):
        with order.open("a") as f:
            f.write(s + "\n")

    class FakeDisplay:
        name = ":99"

        def __init__(self, *a, **k):
            pass

        def env(self):
            return {}

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

    class Ctx:
        def add_init_script(self, js):
            pass

    class BPage:
        context = Ctx()

        def set_default_timeout(self, ms):
            pass

        def goto(self, url, **kw):
            note("goto")

        def evaluate(self, *a):
            raise RuntimeError("no page")

    class FakeBrowser:
        version, flags, page = "fake", [], BPage()

        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

    def fake_calls(calls, stack, root=None, *, log_path=None, **kw):
        for c in calls:
            note(f"{'before' if c.call.startswith('set') else 'after'}:{c.app}.{c.call}")
        return [{"app": c.app, "call": c.call, "ok": True} for c in calls]

    monkeypatch.setattr(display, "Display", FakeDisplay)
    monkeypatch.setattr(browser, "Browser", FakeBrowser)
    monkeypatch.setattr(login, "keycloak_login", lambda *a, **k: note("login"))
    monkeypatch.setattr(xdo, "XDo", lambda *a, **k: FakeXDo())
    monkeypatch.setattr(seeding, "run_seed_calls", fake_calls)

    def record(script_src, beats, **scene):
        from demo_videos.recorder import RecordError, record_scene

        sc = {"id": "s", "title": "S", "kind": "app", "app": "fixture", "start_url": "fixture:selftest/index.html",
              "script": "scenes/s.py", "budget_s": 30, "beats": beats,
              "before": [{"app": "gallery", "call": "set_move", "args": [1, 1]}],
              "after": [{"app": "alloy", "call": "delete_events"}], **scene}
        data = {"id": "rec", "title": "R", "voice": "puck", "output_name": "rec", "budget_total_s": 60,
                "seed": ["gallery", "alloy"], "scenes": [sc]}
        vy = write(repo, "rec", data, {"s.py": script_src})
        if order.exists():
            order.unlink()
        video, issues = parse_video(yaml.safe_load(vy.read_text()), "video.yaml", vy.resolve())
        assert errs(issues) == []
        try:
            take, err = record_scene(video, video.scenes[0], repo / "takes", dry_run=True), None
        except RecordError as e:
            take, err = e.take, e
        return order.read_text().split(), take, err

    return record


def test_before_runs_before_the_page_and_setup_after_runs_last(fake_recorder):
    order, take, err = fake_recorder(REC_SCRIPT, [{"id": "a", "text": "A."}, {"id": "b", "cut": True}])
    # b is a trailing cut beat: the take ends there, so "after-b" and the NameError never run
    assert err is None, err
    assert order == ["before:gallery.set_move", "goto", "setup", "run", "after:alloy.delete_events"]
    meta = take.meta()
    assert meta["ok"] and meta["before"][0]["call"] == "set_move" and meta["after"][0]["call"] == "delete_events"
    assert [e["beat"] for e in take.events() if e["action"] == "beat"] == ["a"]


def test_after_runs_after_a_failed_take(fake_recorder):
    order, take, err = fake_recorder(REC_SCRIPT, [{"id": "a", "text": "A."}, {"id": "b", "text": "B."}])
    assert err is not None and "NameError" in str(err)
    assert order[-2:] == ["after-b", "after:alloy.delete_events"]
    assert take.meta()["ok"] is False


# -- G3: validating before/after ---------------------------------------------------------------


@pytest.mark.parametrize("call, msg", [
    ({"app": "cite", "call": "set_move"}, "app 'cite' is not in the video's seed: list"),
    ({"app": "gallery", "call": "nope"}, "seed/gallery.py defines no function 'nope'"),
    ({"app": "gallery", "call": "_private"}, "must be the name of a public function"),
    ({"app": "gallery", "call": "set_move", "args": [1, 2, 3]}, "takes 3 positional argument(s)"),
    ({"app": "gallery", "call": "set_move", "args": 1}, "'args' must be a list"),
    ({"app": "gallery"}, "missing required key 'call'"),
])
def test_seed_call_errors(xrepo, call, msg):
    _, issues = check(xrepo, platform_video(before=[call]))
    assert any(msg in e for e in errs(issues)), issues


def test_seed_calls_valid_and_parsed(xrepo):
    video, issues = check(xrepo, platform_video(before=[{"app": "gallery", "call": "set_move", "args": [1, 1]}],
                                                after=[{"app": "player", "call": "seed"}]))
    assert errs(issues) == []
    sc = video.scenes[1]
    assert sc.before == [SeedCall("gallery", "set_move", [1, 1])] and sc.after == [SeedCall("player", "seed", [])]


def test_run_seed_calls_against_the_fake_stack(tmp_path):
    from .test_seed import STACK, FakeStack

    seed = seeding.package(REPO)
    from seed import gallery

    fake = FakeStack()
    assert all(r.ok for r in seed.run(STACK, ["gallery"], transport=fake, log=lambda m: None))
    recs = seeding.run_seed_calls([SeedCall("gallery", "set_move", [2, 1])], STACK, REPO, transport=fake,
                                  log_path=tmp_path / "seed-calls.log")
    assert recs[0]["ok"] and fake.table("exhibits")[gallery.EXHIBIT_ID]["currentMove"] == 2
    assert "gallery.set_move(2, 1)" in (tmp_path / "seed-calls.log").read_text()
    with pytest.raises(RuntimeError, match="seed call gallery.delete_article failed"):
        seeding.run_seed_calls([SeedCall("gallery", "delete_article", [])], STACK, REPO, transport=fake)


# -- G4: max_runtime_s and rule `runtime` --------------------------------------------------------


def runtime_findings(d, strict=False):
    video, parsed = parse_video(d, "video.yaml", FIXTURES / "_selftest/video.yaml")
    found = parsed + validate_video(video, REPO, "video.yaml")
    return [i for i in (cli.strict(found) if strict else found) if i.rule == "runtime"]


def test_runtime_rule():
    d = yaml.safe_load((FIXTURES / "_selftest/video.yaml").read_text())
    assert runtime_findings(d) == []  # no max_runtime_s, no rule
    d["max_runtime_s"] = 600
    assert runtime_findings(d, strict=True) == []
    d["max_runtime_s"] = 20  # the selftest's estimate is about 30 s
    d["budget_total_s"] = 20
    for s in d["scenes"]:
        s["budget_s"] = 5
    (w,) = [f for f in runtime_findings(d) if "estimated runtime" in f.message]
    assert w.level == "warning"
    (e,) = [f for f in runtime_findings(d, strict=True) if "estimated runtime" in f.message]
    assert e.level == "error"
    d["budget_total_s"] = 30
    assert any(f.level == "error" and "budget_total_s 30 s is over max_runtime_s 20 s" in f.message
               for f in runtime_findings(d))
    d["max_runtime_s"] = 0
    video, parsed = parse_video(d, "video.yaml", FIXTURES / "_selftest/video.yaml")
    assert any("max_runtime_s: error: must be greater than 0" in e for e in errs(validate_video(video, REPO, "video.yaml")))


# -- G5: the platform entry slate ------------------------------------------------------------


def platform_slides(entry_vars=None, where=0):
    d = yaml.safe_load((FIXTURES / "_selftest/video.yaml").read_text())
    title = d["scenes"][0]
    entry = {"id": "entry", "template": rules.PLATFORM_ENTRY_TEMPLATE, "hold_min_s": 3,
             "vars": {"tagline": "One exercise, from plan to training"} if entry_vars is None else entry_vars}
    title["beats"] = [entry] if where == 0 else [{"id": "x", "template": "slides/intro.html",
                                                  "vars": {"heading": "H"}}, entry]
    return d


def structure(d):
    video, _ = parse_video(d, "video.yaml", FIXTURES / "_selftest/video.yaml")
    return [f for f in rules.check(video)[0] if f.rule in ("entry-slate", "title-card")]


def test_platform_entry_is_entry_slate_and_title_card():
    assert structure(platform_slides()) == []
    found = structure(platform_slides(where=1))
    assert any(f.error and "must be the first beat" in f.message for f in found)
    assert {f.rule for f in found} == {"entry-slate", "title-card"}  # a misplaced one counts as neither


def test_platform_entry_needs_a_tagline(repo):
    (repo / "videos/_shared" / rules.PLATFORM_ENTRY_TEMPLATE).write_text("<html></html>")
    vy = repo / "videos/_selftest/video.yaml"
    vy.write_text(yaml.safe_dump(platform_slides(entry_vars={}), sort_keys=False))
    _, issues = check_video_file(vy, repo)
    assert any("platform-entry.html needs vars.tagline" in e for e in errs(issues))
    vy.write_text(yaml.safe_dump(platform_slides(), sort_keys=False))
    _, issues = check_video_file(vy, repo)
    assert [e for e in errs(cli.strict(issues))] == []


# -- G6: seed order --------------------------------------------------------------------------

PLATFORM_SEED = ["player", "gallery", "cite", "caster", "steamfitter", "blueprint", "alloy", "ghosts",
                 "topomojo", "gameboard"]


def test_seed_order_table():
    assert seeding.order_problems(PLATFORM_SEED) == []
    assert seeding.order_problems(["alloy", "steamfitter"]) == [(0, "alloy", "steamfitter")]
    assert seeding.order_problems(["gameboard", "topomojo"]) == [(0, "gameboard", "topomojo")]
    assert seeding.order_problems(["alloy"]) == [] and seeding.order_problems(["gallery", "player"]) == []
    for app, firsts in seeding.SEED_AFTER.items():
        assert (REPO / "seed" / f"{app}.py").is_file() and all((REPO / "seed" / f"{a}.py").is_file() for a in firsts)


def test_seed_order_warns_and_strict_fails(xrepo):
    data = platform_video()
    data["seed"] = ["alloy", "steamfitter", "gallery"]
    _, issues = check(xrepo, data)
    (w,) = [i for i in issues if i.rule == "seed-order"]
    assert w.level == "warning" and "'alloy' before 'steamfitter'" in w.message
    assert [i.level for i in cli.strict(issues) if i.rule == "seed-order"] == ["error"]
    data["seed"] = PLATFORM_SEED
    _, issues = check(xrepo, data)
    assert not [i for i in issues if i.rule == "seed-order"]


def test_render_seeds_in_list_order(xrepo):
    check(xrepo, {**platform_video(), "seed": PLATFORM_SEED})
    c, _ = hashed(xrepo)
    (seed_stage,) = [argv for name, argv in render._stages(c, render.RenderOptions()) if name == "seed"]
    assert [seed_stage[i + 1] for i, a in enumerate(seed_stage) if a == "--app"] == PLATFORM_SEED


def test_alloy_after_steamfitter_then_alphabetical_is_0_changes():
    """Why alloy follows steamfitter: a Steamfitter reset recreates the scenario template with a
    new id, and Alloy links it by name. In the platform order Alloy picks up the new id; the
    plain `demo-videos seed` after it (alphabetical: alloy first) then changes nothing."""
    from .test_seed_alloy import SCENARIO_TEMPLATE, FakeAlloy, run as alloy_seed

    from seed import alloy

    fake = FakeAlloy()
    alloy_seed(fake)
    new_id = "0d7c1d2e-0000-4000-8000-000000000001"
    # the platform order: steamfitter (reset: a new template id), then alloy
    fake.scenario_templates = [{"id": new_id, "name": fake.scenario_templates[0]["name"]}]
    alloy_seed(fake)
    assert fake.templates[alloy.TEMPLATE_ID]["scenarioTemplateId"] == new_id
    # then every app, alphabetical: alloy runs before steamfitter, whose template is unchanged
    fake.calls.clear()
    s = alloy_seed(fake)
    assert (s.stats.created, s.stats.updated, s.stats.deleted) == (0, 0, 0) and fake.writes() == []
    # the wrong order would leave Alloy pointing at the deleted template until its next seed
    fake2 = FakeAlloy()
    alloy_seed(fake2)
    fake2.scenario_templates = [{"id": new_id, "name": fake2.scenario_templates[0]["name"]}]
    assert fake2.templates[alloy.TEMPLATE_ID]["scenarioTemplateId"] == SCENARIO_TEMPLATE != new_id


# -- G7: recording lanes ---------------------------------------------------------------------


def test_lanes_never_overlap_and_solo_runs_first_and_alone():
    lock = threading.Lock()
    running: dict[str, int] = {}
    spans: list[tuple[str, str | None, float, float]] = []
    lanes = {"s1": "solo", "s2": "solo", "b1": "b", "b2": "b", "b3": "b", "c1": "c", "c2": "c", "n1": None, "n2": None}
    peak = [0]

    def job(name):
        t0 = time.monotonic()
        with lock:
            running[name] = 1
            peak[0] = max(peak[0], len(running))
        time.sleep(0.05)
        with lock:
            running.pop(name)
        spans.append((name, lanes[name], t0, time.monotonic()))
        return name

    with ThreadPoolExecutor(max_workers=3) as ex:
        out = list(cli.run_lanes([(lane, n) for n, lane in lanes.items()], 3, lambda n: ex.submit(job, n)))
    assert sorted(out) == sorted(lanes) and out[:2] == ["s1", "s2"]
    assert peak[0] <= 3
    solo_end = max(e for n, lane, s, e in spans if lane == "solo")
    assert all(s >= solo_end for n, lane, s, e in spans if lane != "solo")
    for a in spans:
        for b in spans:
            if a is not b and a[1] is not None and a[1] == b[1]:
                assert a[3] <= b[2] or b[3] <= a[2], (a, b)  # same lane: no overlap


def test_lane_is_validated(xrepo):
    _, issues = check(xrepo, platform_video(lane="Lane B"))
    assert any("lane 'Lane B' must be lowercase" in e for e in errs(issues))
    video, issues = check(xrepo, platform_video(lane="b"))
    assert errs(issues) == [] and video.scenes[1].lane == "b"


# -- no existing video changes -----------------------------------------------------------------


def test_repo_videos_use_none_of_the_new_options():
    for f in discover(REPO):
        if f.parent.name == "platform":
            continue  # the platform video (task `draft`) is the one that opts in
        video, found = check_video_file(f, REPO)
        assert video is not None, f
        assert not [i for i in found if i.rule in ("runtime", "seed-order")], f
        assert video.max_runtime_s is None and reused_videos(video, REPO) == []
        for s in video.scenes:
            after = s.after
            if (f.parent.name, s.id) == ("caster", "run"):
                # the real-VMs run scene destroys what its take built (plan caster-real-vms)
                assert [(c.app, c.call) for c in after] == [("caster", "destroy_demo_vms")]
                after = []
            if (f.parent.name, s.id) == ("caster", "register"):
                # the plan-only scene takes its Planned run away (plan q-recut-the-caster-video-...)
                assert [(c.app, c.call) for c in after] == [("caster", "reset_demo_vms")]
                after = []
            if (f.parent.name, s.id) == ("grayspace", "failure"):
                # the failure scene's take discards the core change it made (plan grayspace-sim-video)
                assert [(c.app, c.call) for c in after] == [("grayspace", "reset_core")]
                after = []
            assert not (s.before or after or s.lane) and s.kept_beats == s.beats, (f, s.id)
        labels = [lbl for lbl, _ in render.hash_inputs(REPO, f.parent, video)]
        assert not any(lbl.startswith("reused/") for lbl in labels), f
