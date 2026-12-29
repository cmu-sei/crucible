"""Recorder parts that need no display: cursor paths, typing timing, xdotool scripts, the
event log, the hit test and the scene API rules (against a fake page), the capture check
and the stack config."""

import json
import math
import random
from urllib.parse import urlsplit

import pytest

from demo_videos import capture, cursor, events, login, scene_api, stack, xdo
from demo_videos.scene_api import Demo, TakeFailed

# -- cursor -------------------------------------------------------------------------------


@pytest.mark.parametrize("start, end", [((100, 100), (1500, 900)), ((1800, 50), (20, 1000)), ((960, 540), (961, 540))])
def test_path_ends_on_target_and_stays_on_screen(start, end):
    steps = cursor.path(start, end, random.Random(1))
    assert (steps[-1].x, steps[-1].y) == end
    assert all(0 <= s.x < 1920 and 0 <= s.y < 1080 for s in steps)
    assert steps[-1].dt == 0.0


def test_path_is_eased_and_monotonic_along_the_line():
    start, end = (100, 500), (1700, 500)
    steps = cursor.path(start, end, random.Random(7))
    xs = [s.x for s in steps]
    assert xs == sorted(xs)  # never goes backwards
    # minimum-jerk easing: slow at both ends, fast in the middle
    n = len(steps)
    first, mid, last = xs[n // 10] - start[0], xs[n // 2 + n // 10] - xs[n // 2], end[0] - xs[-n // 10 - 1]
    assert mid > 2 * first and mid > 2 * last
    # a gentle arc, never far off the straight line
    assert max(abs(s.y - 500) for s in steps) <= 0.08 * 1600 / 2 + 2


def test_path_duration_grows_with_distance_within_bounds():
    d_short = cursor.move_duration(30)
    d_long = cursor.move_duration(1800)
    assert cursor.MOVE_MIN_S <= d_short < d_long <= cursor.MOVE_MAX_S
    steps = cursor.path((0, 0), (1800, 0), random.Random(3))
    assert math.isclose(cursor.path_duration(steps), d_long, rel_tol=0.05)
    assert len(steps) >= d_long * cursor.PATH_HZ * 0.8


def test_ease_endpoints():
    assert cursor.ease_in_out(0) == 0 and cursor.ease_in_out(1) == 1
    assert math.isclose(cursor.ease_in_out(0.5), 0.5)


def test_dwell_range():
    rng = random.Random(5)
    ds = [cursor.dwell(rng) for _ in range(500)]
    assert min(ds) >= 0.15 and max(ds) <= 0.30


@pytest.mark.parametrize("seed", range(20))
def test_typing_rate_is_12_to_18_cps_with_jitter(seed):
    text = "Hot strip mill moved to manual control"
    d = cursor.typing_delays(text, random.Random(seed))
    assert len(d) == len(text)
    cps = len(text) / sum(d)
    assert 12.0 <= cps <= 18.0
    assert len({round(x, 4) for x in d}) > len(text) // 2  # jittered, not a fixed delay
    assert all(x > 0 for x in d)


def test_typing_is_deterministic_per_seed():
    assert cursor.typing_delays("abc def", random.Random(9)) == cursor.typing_delays("abc def", random.Random(9))
    assert cursor.typing_delays("", random.Random(1)) == []


# -- xdotool scripts ------------------------------------------------------------------------


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, stdin):
        self.calls.append((argv, stdin))


def test_xdo_move_and_type_scripts():
    rec = Recorder()
    x = xdo.XDo(":99", runner=rec, rng=random.Random(2))
    x.move(1200, 700)
    argv, script = rec.calls[-1]
    assert argv == ["xdotool", "-"]
    lines = script.strip().splitlines()
    assert lines[-1] == "mousemove 1200 700"
    assert any(l.startswith("sleep ") for l in lines)
    assert x.pos == (1200, 700)
    x.type('A "b", 7?', delays=[0.05] * 9)
    lines = rec.calls[-1][1].strip().splitlines()
    keys = [l for l in lines if l.startswith("key ")]
    assert keys == ["key A", "key space", "key quotedbl", "key b", "key quotedbl", "key comma", "key space",
                    "key 7", "key question"]
    assert xdo.keysym("é") == "U00E9"


def test_xdo_click_wheel_key():
    rec = Recorder()
    x = xdo.XDo(runner=rec, rng=random.Random(0))
    x.click()
    assert rec.calls[-1][1].splitlines()[0] == "mousedown 1"
    x.wheel(-3)
    assert rec.calls[-1][1].count("click 4") == 3
    x.key("ctrl+a Return")
    assert rec.calls[-1][1].splitlines() == ["key --clearmodifiers ctrl+a", "key --clearmodifiers Return"]


# -- event log ------------------------------------------------------------------------------


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += max(0.0, s)


def test_event_log_orders_by_start_and_writes_lines(tmp_path):
    clock = Clock()
    p = tmp_path / "events.jsonl"
    log = events.EventLog(p, origin=1000.0, clock=clock)
    outer, t_outer = log.begin()  # a keep span starts
    clock.sleep(0.5)
    inner, t_inner = log.begin()  # an action inside it
    clock.sleep(1.25)
    log.write(inner, t_inner, "hover", "b1", {"target": "x", "x": 1, "y": 2, "dwell_s": 0.6})
    log.write(outer, t_outer, "keep", "b1")
    log.close()
    lines = [json.loads(l) for l in p.read_text().splitlines()]
    assert [e["seq"] for e in lines] == [1, 0]  # appended in order of completion
    assert lines[0] == {"seq": 1, "t_start": 0.5, "t_end": 1.75, "beat": "b1", "action": "hover",
                        "detail": {"target": "x", "x": 1, "y": 2, "dwell_s": 0.6}}
    assert lines[1]["t_start"] == 0.0 and lines[1]["t_end"] == 1.75 and lines[1]["detail"] == {}
    assert events.check_events(lines, duration_s=2.0) == []


def test_event_log_rejects_unknown_action():
    log = events.EventLog(None, origin=0.0, clock=lambda: 1.0)
    seq, t = log.begin()
    with pytest.raises(ValueError):
        log.write(seq, t, "teleport", None)


def test_check_events_finds_problems():
    bad = [{"seq": 0, "t_start": 2.0, "t_end": 1.0, "beat": None, "action": "click", "detail": {"x": 5000, "y": 3}},
           {"seq": 2, "t_start": 0.0, "t_end": 0.1, "beat": "a", "action": "beat", "detail": {}}]
    probs = events.check_events(bad)
    assert any("gapless" in p for p in probs)
    assert any("t_end < t_start" in p for p in probs)
    assert any("off screen" in p for p in probs)
    assert any("beat event" in p for p in probs)


# -- a fake page for hit testing and the scene API ------------------------------------------


class FakeLoc:
    def __init__(self, page, name, *, box=(100, 100, 200, 40), n=1, visible=True, covered_by=None,
                 boxes=None, appears_at=None, text=""):
        self.page, self.name = page, name
        self.box, self.n, self.visible, self.covered_by = box, n, visible, covered_by
        self.boxes = list(boxes or [])
        self.appears_at = appears_at  # clock time when it becomes visible
        self.text = text
        self.hits = []

    def __str__(self):
        return f"<Locator frame=<Frame name= url='about:blank'> selector='internal:role=button[name=\"{self.name}\"i]'>"

    def _present(self):
        return self.appears_at is None or self.page.clock() >= self.appears_at

    def count(self):
        return self.n if self._present() else 0

    def is_visible(self):
        return self.visible and self._present()

    def bounding_box(self):
        b = self.boxes.pop(0) if self.boxes else self.box
        return dict(zip(("x", "y", "width", "height"), b))

    def evaluate(self, js, arg):
        assert js == scene_api.HIT_TEST_JS
        self.hits.append(arg)
        return {"ok": self.covered_by is None, "covering": self.covered_by}

    @property
    def first(self):
        return self

    def all_inner_texts(self):
        return [self.text] if self._present() else []

    def wait_for(self, state="visible", timeout=30000):
        deadline = self.page.clock() + timeout / 1000
        while not self.is_visible():
            if self.page.clock() >= deadline:
                raise TimeoutError(f"Timeout {timeout}ms exceeded")
            self.page.clock.sleep(0.1)


class FakePage:
    def __init__(self, clock):
        self.clock = clock

    def evaluate(self, js, arg=None):
        if js == scene_api.VIEWPORT_JS:
            return [1536, 864]
        return 0  # scroll position

    def locator(self, sel):
        raise AssertionError("tests pass locators")


class FakeXDo:
    def __init__(self):
        self.screen = (1920, 1080)
        self.pos = (960, 540)
        self.calls = []

    def move(self, x, y, duration=None):
        self.calls.append(("move", x, y))
        self.pos = (x, y)

    def warp(self, x, y):
        self.move(x, y)

    def click(self, button=1, double=False):
        self.calls.append(("click", button, double))

    def down(self, button=1):
        self.calls.append(("down",))

    def up(self, button=1):
        self.calls.append(("up",))

    def key(self, keys):
        self.calls.append(("key", keys))

    def type(self, text, delays=None):
        self.calls.append(("type", text))

    def wheel(self, ticks):
        self.calls.append(("wheel", ticks))


@pytest.fixture
def env(tmp_path):
    clock = Clock()
    page = FakePage(clock)
    x = FakeXDo()
    demo = Demo(page, xdo=x, beats=["one", "two"], rng=random.Random(4), clock=clock, sleep=clock.sleep)
    log = events.EventLog(tmp_path / "events.jsonl", origin=clock(), clock=clock)
    demo.start_logging(log)
    return demo, page, x, clock, log


def resolve(page, loc, budget=3.0):
    return scene_api.resolve_point(page, loc, rng=random.Random(1), budget_s=budget, clock=page.clock,
                                   sleep=page.clock.sleep)


def test_hit_test_ok_aims_inside_the_middle():
    page = FakePage(Clock())
    loc = FakeLoc(page, "Save", box=(100, 200, 200, 40))
    x, y, _ = resolve(page, loc)
    assert 170 <= x <= 230 and 214 <= y <= 226
    assert loc.hits[-1] == [x, y]


@pytest.mark.parametrize("kw, reason", [
    ({"n": 0}, "not found"),
    ({"n": 3}, "matches 3 elements"),
    ({"visible": False}, "not visible"),
    ({"box": (100, 900, 200, 40)}, "off screen"),
    ({"box": (-50, 100, 200, 40)}, "off screen"),
    ({"covered_by": 'div.modal-backdrop "Confirm"'}, 'covered by div.modal-backdrop "Confirm"'),
])
def test_hit_test_failures(kw, reason):
    page = FakePage(Clock())
    with pytest.raises(TakeFailed, match=reason):
        resolve(page, FakeLoc(page, "Save", **kw))
    # and it waited the whole budget before giving up
    assert page.clock() == pytest.approx(1003.0, abs=0.11)


def test_hit_test_waits_for_a_moving_target_to_settle():
    page = FakePage(Clock())
    loc = FakeLoc(page, "Save", boxes=[(100, 300, 200, 40), (100, 250, 200, 40), (100, 200, 200, 40)],
                  box=(100, 200, 200, 40))
    x, y, _ = resolve(page, loc)
    assert 214 <= y <= 226  # aimed at the final position


def test_hit_test_big_target_needs_half_the_viewport():
    page = FakePage(Clock())
    resolve(page, FakeLoc(page, "List", box=(0, -400, 800, 1600)))  # tall list, covers the viewport
    with pytest.raises(TakeFailed, match="off screen"):
        resolve(page, FakeLoc(page, "List", box=(0, 600, 800, 1600)))  # only 264 px of 864 visible


def test_in_view_and_describe():
    assert scene_api.in_view(scene_api.Box(0, 0, 1536, 864), 1536, 864)[0]
    assert not scene_api.in_view(scene_api.Box(1500, 0, 100, 20), 1536, 864)[0]
    assert scene_api.describe(FakeLoc(None, "Add entry")) == 'role=button[name="Add entry"]'


def read_events(log):
    log.close()
    return [json.loads(l) for l in log.path.read_text().splitlines()]


def test_click_moves_dwells_presses_and_logs_device_pixels(env):
    demo, page, x, clock, log = env
    demo.beat("one")
    demo.click(FakeLoc(page, "Save", box=(100, 200, 200, 40)))
    assert [c[0] for c in x.calls] == ["move", "click"]
    _, sx, sy = x.calls[0]
    assert 170 * 1.25 <= sx <= 230 * 1.25 and 214 * 1.25 <= sy <= 226 * 1.25
    evs = read_events(log)
    assert [e["action"] for e in evs] == ["beat", "click"]
    click = evs[1]
    assert click["beat"] == "one" and click["detail"]["x"] == sx and click["detail"]["y"] == sy
    assert click["detail"]["submits"] is False and click["detail"]["skipped"] is False
    assert 0.15 <= click["t_end"] - click["t_start"] <= 0.31  # the dwell (moves are instant here)
    assert events.check_events(evs) == []


def test_dry_run_skips_submits_but_still_aims(env):
    demo, page, x, clock, log = env
    demo.dry_run = True
    demo.beat("one")
    demo.click(FakeLoc(page, "Delete"), submits=True)
    demo.click(FakeLoc(page, "Tab"))
    assert [c[0] for c in x.calls] == ["move", "move", "click"]
    evs = read_events(log)
    assert evs[1]["detail"]["skipped"] is True and evs[2]["detail"]["skipped"] is False


def test_visible_wait_over_3s_fails_and_logs_fail(env):
    demo, page, x, clock, log = env
    demo.beat("one")
    slow = FakeLoc(page, "Report", appears_at=clock() + 5)
    with pytest.raises(TakeFailed, match="visible wait over 3 s"):
        demo.wait(slow, timeout_s=30)
    evs = read_events(log)
    fail = evs[-1]
    assert fail["action"] == "fail" and fail["detail"]["failed_action"] == 1
    assert "beat 'one'" in fail["detail"]["message"]


def test_wait_inside_hidden_may_take_longer(env):
    demo, page, x, clock, log = env
    demo.beat("one")
    slow = FakeLoc(page, "Report", appears_at=clock() + 5)
    with demo.hidden():
        demo.wait(slow, timeout_s=30)
    demo.wait(slow)  # already there: fine on camera
    evs = read_events(log)
    hidden = [e for e in evs if e["action"] == "hidden"][0]
    assert hidden["t_end"] - hidden["t_start"] >= 5
    waits = [e for e in evs if e["action"] == "wait"]
    assert waits[0]["detail"]["waited_s"] >= 5 and waits[0]["seq"] > hidden["seq"]


def test_visible_wait_under_3s_is_fine(env):
    demo, page, x, clock, log = env
    demo.beat("one")
    appears = clock() + 2
    demo.wait(FakeLoc(page, "Report", appears_at=appears))
    assert clock() >= appears  # it waited for the locator to appear
    answers = [False, False, True]
    calls = []

    def ready():
        calls.append(clock())
        return answers[len(calls) - 1]

    demo.wait(ready)
    assert len(calls) == 3  # polled through its first True, and no further
    assert calls[-1] > calls[0]  # with time passing between polls


def test_target_appearing_late_on_camera_fails_the_click(env):
    demo, page, x, clock, log = env
    demo.beat("one")
    with pytest.raises(TakeFailed, match="not found"):
        demo.click(FakeLoc(page, "Late", appears_at=clock() + 4))
    demo.click(FakeLoc(page, "Soon", appears_at=clock() + 1))


def test_covered_target_fails_without_clicking(env):
    demo, page, x, clock, log = env
    demo.beat("one")
    with pytest.raises(TakeFailed, match="covered by div.overlay"):
        demo.click(FakeLoc(page, "Save", covered_by="div.overlay"))
    assert not [c for c in x.calls if c[0] == "click"]


def test_beats_must_be_known_and_started_once(env):
    demo, page, x, clock, log = env
    demo.beat("one")
    with pytest.raises(TakeFailed, match="started twice"):
        demo.beat("one")
    demo.failed = None
    with pytest.raises(TakeFailed, match="not a beat"):
        demo.beat("three")


def test_keep_and_hidden_spans_and_secret_typing(env):
    demo, page, x, clock, log = env
    demo.beat("one")
    with demo.keep():
        demo.pause(1.5)
    demo.beat("two")
    demo.type(FakeLoc(page, "Password"), "hunter2", secret=True)
    demo.type(None, "plain", clear=True)
    evs = read_events(log)
    keep = [e for e in evs if e["action"] == "keep"][0]
    assert keep["beat"] == "one" and keep["t_end"] - keep["t_start"] == pytest.approx(1.5)
    types = [e for e in evs if e["action"] == "type"]
    assert types[0]["detail"]["redacted"] is True and "text" not in types[0]["detail"]
    assert types[1]["detail"]["text"] == "plain" and types[1]["detail"]["target"] is None
    assert ("key", "ctrl+a") in x.calls and ("type", "hunter2") in x.calls
    assert events.check_events(sorted(evs, key=lambda e: (e["t_start"], e["seq"]))) == []


def test_expect_text_and_count(env):
    demo, page, x, clock, log = env
    demo.beat("one")
    demo.expect(FakeLoc(page, "status", text="Entry  added.\n"), text="Entry added.")
    with pytest.raises(TakeFailed, match="text 'Saved' not found"):
        demo.expect(FakeLoc(page, "status", text="Entry added."), text="Saved")
    evs = read_events(log)
    exp = [e for e in evs if e["action"] == "expect"]
    assert [e["detail"]["ok"] for e in exp] == [True, False]
    assert exp[1]["t_end"] - exp[1]["t_start"] == pytest.approx(scene_api.EXPECT_SETTLE_S, abs=0.11)


def test_setup_is_not_logged_and_has_no_wait_limit(tmp_path):
    clock = Clock()
    page = FakePage(clock)
    demo = Demo(page, xdo=FakeXDo(), clock=clock, sleep=clock.sleep)
    demo.wait(FakeLoc(page, "Slow", appears_at=clock() + 8))
    demo.click(FakeLoc(page, "Late", appears_at=clock() + 5))
    with pytest.raises(TakeFailed, match="setup"):
        demo.beat("one")


# -- capture check --------------------------------------------------------------------------


def test_capture_check_passes_a_good_clip():
    r = capture.evaluate(width=1920, height=1080, frames=362, duration_s=12.066, rate="30/1", dup=0, drop=0,
                         wall_s=11.99)
    assert r.check_ok and r.frames_expected == 362 and r.messages == []
    assert set(r.as_meta()) >= {"frames", "frames_expected", "duplicated", "dropped", "check_ok", "messages"}


@pytest.mark.parametrize("kw, msg", [
    ({"width": 1280, "height": 720}, "size is 1280x720"),
    ({"frames": 330}, "expected 362"),
    ({"dup": 2}, "duplicated 2"),
    ({"drop": 1}, "dropped 1"),
    ({"rate": "25/1"}, "frame rate"),
    ({"wall_s": 13.0}, "of capture"),
    ({"frames": 362, "duration_s": 12.066, "wall_s": 12.4}, None),
])
def test_capture_check_rejects(kw, msg):
    args = dict(width=1920, height=1080, frames=362, duration_s=12.066, rate="30/1", dup=0, drop=0, wall_s=12.0)
    args.update(kw)
    r = capture.evaluate(**args)
    if msg is None:  # a few frames past the stop request are tolerated
        assert r.check_ok, r.messages
    else:
        assert not r.check_ok and any(msg in m for m in r.messages)


def test_ffmpeg_argv_and_log_parsing():
    argv = capture.ffmpeg_argv(":91", "clip.mkv", "p.txt")
    s = " ".join(argv)
    for part in ("-f x11grab", "-framerate 30", "-video_size 1920x1080", "-draw_mouse 1", "-i :91.0+0,0",
                 "-preset ultrafast", "-crf 18", "libx264"):
        assert part in s
    assert capture.parse_progress("frame=10\ndup_frames=0\ndrop_frames=0\nprogress=continue\n"
                                  "frame=20\ndup_frames=1\ndrop_frames=3\nprogress=end\n") == \
        {"frame": 20, "dup_frames": 1, "drop_frames": 3}
    assert capture.parse_stats("frame=  100 fps= 30 q=-1.0 size= 1kB time=00:00:03.33 bitrate= dup=2 drop=5 speed=1x") \
        == {"dup_frames": 2, "drop_frames": 5}
    assert capture.first_frame_monotonic(500.0, now_wall=1.7e9, now_mono=501.0) == 500.0
    assert capture.first_frame_monotonic(1.7e9 - 1, now_wall=1.7e9, now_mono=501.0) == pytest.approx(500.0)
    assert capture.first_frame_monotonic(42.0, now_wall=1.7e9, now_mono=99999.0) is None


# -- stack config and login URL ---------------------------------------------------------------


def test_default_stack_serves_fixtures():
    s = stack.load(None)
    s.fixture_base = "http://127.0.0.1:5000"
    assert s.start_url("fixture", "fixture:selftest/index.html") == "http://127.0.0.1:5000/selftest/index.html"
    assert s.chromium_args() == []
    url = login.login_url(s, "fixture")
    assert url.startswith("http://127.0.0.1:5000/keycloak/realms/crucible/login.html?client_id=fixture&redirect_uri=http%3A%2F%2F")


def test_stack_file_flags_apps_and_passwords(tmp_path, monkeypatch):
    pw = tmp_path / "passwords.yaml"
    pw.write_text("planner: from-file\n")
    cfg = tmp_path / "stack.yaml"
    cfg.write_text(f"""
chromium:
  flags: [--disable-web-security-not-really]
  host_resolver_rules: "MAP *.crucible.internal 10.0.0.1"
  insecure_origins_as_secure: [http://player.crucible.internal, http://keycloak.crucible.internal]
keycloak: {{url: http://keycloak.crucible.internal, realm: crucible}}
apps:
  player: {{base_url: http://player.crucible.internal, client: player-ui}}
users: {{passwords_file: {pw}}}
""")
    s = stack.load(cfg)
    assert s.start_url("player", "/view/1") == "http://player.crucible.internal/view/1"
    args = s.chromium_args()
    assert "--host-resolver-rules=MAP *.crucible.internal 10.0.0.1" in args
    assert ("--unsafely-treat-insecure-origin-as-secure=http://player.crucible.internal,"
            "http://keycloak.crucible.internal") in args
    assert "fixture" in s.apps  # always present
    assert s.password("planner") == "from-file"
    monkeypatch.setenv("DEMO_VIDEOS_PASSWORD_SOC_1", "from-env")
    assert s.password("soc-1") == "from-env"
    with pytest.raises(stack.StackConfigError, match="no password"):
        s.password("nobody")
    with pytest.raises(stack.StackConfigError, match="no app 'cite'"):
        s.app("cite")
    assert login.login_url(s, "player") == "http://player.crucible.internal/"
    assert s.app("player").login_click is None
    s2 = stack.parse({"apps": {"topomojo": {"base_url": "http://t", "client": "t.ui",
                                            "login_click": "button[aria-label='identity provider']"}}})
    assert s2.app("topomojo").login_click == "button[aria-label='identity provider']"
    assert login._on_keycloak("http://keycloak.crucible.internal/realms/crucible/protocol/openid-connect/auth?x", s)
    # the app's OIDC callback (Gameboard stores its tokens only after it): wait it out
    assert login._on_callback("http://gameboard.x/oidc?state=ab12&session_state=s&iss=http%3A%2F%2Fk&code=4ce9")
    assert not login._on_callback("http://gameboard.x/home")
    assert not login._on_callback("http://gallery.x/?exhibit=1&section=wall")


class _FakeLocator:
    def __init__(self, page, sel):
        self.page, self.sel = page, sel

    def wait_for(self, **_):
        pass

    def is_visible(self):
        return True

    def fill(self, value):
        self.page.filled.append((self.sel, value))

    def click(self):
        self.page.clicked.append(self.sel)

    def all_inner_texts(self):
        return []


class _FakePage:
    """A page that lands on a sign-in form wherever it is sent: `url` is where it ends up."""

    def __init__(self, url):
        self.url, self.filled, self.clicked = url, [], []

    def goto(self, url, **_):
        pass

    def locator(self, sel):
        return _FakeLocator(self, sel)

    def wait_for_timeout(self, ms):
        pass

    def wait_for_load_state(self, *_):
        pass


@pytest.mark.parametrize("url", [
    "https://evil.example/realms/crucible/protocol/openid-connect/auth?client_id=player-ui",
    "https://keycloak.crucible.example.com.evil.example/realms/crucible/login-actions/authenticate",
    "http://keycloak.crucible.example.com/realms/crucible/protocol/openid-connect/auth",  # not https
    "https://keycloak.crucible.example.com/realms/master/protocol/openid-connect/auth",  # another realm
    "https://keycloak.crucible.example.com/realms/crucible-evil/login-actions/authenticate",
    "https://keycloak.crucible.example.com/admin/master/console/",  # no realm
])
def test_login_fills_no_credentials_off_the_configured_keycloak(url):
    s = stack.parse({"keycloak": {"url": "https://keycloak.crucible.example.com"},
                     "apps": {"player": {"base_url": "https://player.crucible.example.com", "client": "player-ui"}},
                     "users": {"passwords": {"planner": "secret"}}})
    page = _FakePage(url)
    with pytest.raises(login.LoginFailed, match="not the configured Keycloak"):
        login.keycloak_login(page, s, "player", "planner", timeout_s=1)
    assert page.filled == [] and page.clicked == []
    # on the configured Keycloak, it signs in
    page = _FakePage("https://keycloak.crucible.example.com/realms/crucible/protocol/openid-connect/auth?x=1")
    with pytest.raises(login.LoginFailed, match="did not finish"):  # the fake page never leaves the form
        login.keycloak_login(page, s, "player", "planner", timeout_s=0.3)
    assert ("#password", "secret") in page.filled


@pytest.mark.parametrize("kc_url,page_url", [
    ("https://keycloak.crucible.example.com:443", "https://keycloak.crucible.example.com/realms/crucible/protocol/x"),
    ("https://keycloak.crucible.example.com", "https://keycloak.crucible.example.com:443/realms/crucible/protocol/x"),
    ("http://keycloak.crucible.example.com:80/auth/", "http://keycloak.crucible.example.com/auth/realms/crucible/x"),
    ("https://KeyCloak.crucible.example.com:8443/", "https://keycloak.crucible.example.com:8443/realms/crucible/x"),
])
def test_the_configured_keycloak_matches_with_or_without_its_default_port(kc_url, page_url):
    s = stack.parse({"keycloak": {"url": kc_url, "realm": "crucible"}, "apps": {}})
    assert login._on_configured_keycloak(page_url, s)
    assert not login._on_configured_keycloak(page_url.replace("/realms/crucible/", "/realms/other/"), s)
    host = urlsplit(page_url).hostname
    assert not login._on_configured_keycloak(page_url.replace(urlsplit(page_url).netloc, f"{host}:9999"), s)


def test_stack_config_errors(tmp_path):
    with pytest.raises(stack.StackConfigError, match="base_url"):
        stack.parse({"apps": {"cite": {"client": "x"}}})
    with pytest.raises(stack.StackConfigError, match="flags"):
        stack.parse({"chromium": {"flags": ["no-dashes"]}})
    with pytest.raises(stack.StackConfigError, match="unknown keys"):
        stack.parse({"apps": {"cite": {"base_url": "http://x", "bogus": 1}}})


def test_profile_prefs_turn_off_the_password_manager(tmp_path):
    """Chromium's "Save password?" bubble after the Keycloak sign-in showed up on camera and
    swallowed clicks in the top right corner (found recording videos/gallery)."""
    import json

    from demo_videos import browser

    path = browser.write_profile_prefs(tmp_path)
    assert path == tmp_path / "Default" / "Preferences"
    prefs = json.loads(path.read_text())
    assert prefs["credentials_enable_service"] is False
    assert prefs["profile"]["password_manager_enabled"] is False
    assert prefs["browser"]["enable_spellchecking"] is False


def test_app_css(tmp_path):
    """Per-app camera CSS: read from videos/_shared/app-css/<app>.css, None when absent."""
    from demo_videos.recorder import app_css, css_init_js

    d = tmp_path / "videos" / "_shared" / "app-css"
    d.mkdir(parents=True)
    (d / "gallery.css").write_text(".x { width: 1px; }\n")
    assert app_css(tmp_path, "gallery") == ".x { width: 1px; }\n"
    assert app_css(tmp_path, "cite") is None
    assert app_css(tmp_path, None) is None
    js = css_init_js('a::after { content: "</style>"; }')
    assert '"a::after { content: \\"</style>\\"; }"' in js  # JSON-quoted, not spliced raw
    assert "wt-app-css" in js


def test_gallery_app_css_names_its_upstream_issue():
    """Every rule block in the shipped camera CSS is preceded by an "Upstream:" comment."""
    import re

    from demo_videos import paths

    for f in (paths.shared_dir(paths.find_root(paths.PACKAGE_DIR)) / "app-css").glob("*.css"):
        text = f.read_text()
        blocks = re.findall(r"(/\*(?:(?!\*/).)*\*/)\s*([^/{]+)\{", text, re.S)
        assert blocks, f
        for comment, _sel in blocks:
            assert "Upstream:" in comment, (f.name, comment)


def test_record_one_retries_capture_check_once(monkeypatch):
    """A capture-check failure (ffmpeg duplicated a frame) is recorded again once; a script
    failure isn't retried."""
    from types import SimpleNamespace

    from demo_videos import cli, manifest, recorder, stack

    video = SimpleNamespace(scene=lambda sid: sid)
    monkeypatch.setattr(manifest, "load_video", lambda p: (video, []))
    monkeypatch.setattr(stack, "load", lambda cfg=None: None)
    calls = []

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise recorder.CaptureCheckFailed("capture check failed: ffmpeg duplicated 1 frame(s)")
        return SimpleNamespace(path="/takes/advance/2")

    monkeypatch.setattr(recorder, "record_scene", flaky)
    assert cli._record_one("v.yaml", "advance", "/takes", None, False) == ("advance", True, "/takes/advance/2", None)
    assert len(calls) == 2

    calls.clear()
    monkeypatch.setattr(recorder, "record_scene",
                        lambda *a, **k: (calls.append(1), (_ for _ in ()).throw(recorder.CaptureCheckFailed("dup")))[1])
    scene, ok, _, err = cli._record_one("v.yaml", "advance", "/takes", None, False)
    assert (scene, ok, err) == ("advance", False, "dup") and len(calls) == cli.CAPTURE_ATTEMPTS

    calls.clear()

    def broken(*a, **k):
        calls.append(1)
        raise recorder.RecordError("beat 'observe': click: target not found")

    monkeypatch.setattr(recorder, "record_scene", broken)
    assert cli._record_one("v.yaml", "advance", "/takes", None, False)[1] is False
    assert len(calls) == 1


class CalibrationPage:
    """A page that sees every cursor warp as a mousemove (CSS px, at the given scale and
    viewport offset), and runs the calibration listener like a browser would: the first
    move after the listener is added is the one it records."""

    def __init__(self, xdo, scale=1.25, offset=(0, 0)):
        self.scale, self.offset, self.listening, self.seen = scale, offset, False, None
        orig = xdo.warp

        def warp(x, y):
            orig(x, y)
            if self.listening:
                self.seen = [(x - offset[0]) / scale, (y - offset[1]) / scale]
                self.listening = False
        xdo.warp = warp

    def evaluate(self, js, arg=None):
        if "addEventListener('mousemove'" in js:
            self.listening, self.seen = True, None
            return None
        if js == "() => window.__wt_m":
            return self.seen
        if js == "() => window.devicePixelRatio":
            return self.scale
        raise AssertionError(js)


@pytest.mark.parametrize("offset", [(0, 0), (12, 30)])
def test_calibrate_reads_the_move_to_the_centre(offset):
    clock = Clock()
    x = FakeXDo()
    page = CalibrationPage(x, offset=offset)
    demo = Demo(page, xdo=x, rng=random.Random(1), clock=clock, sleep=clock.sleep)
    demo.calibrate()
    assert demo.scale == 1.25
    assert demo.offset == pytest.approx(offset)  # the first warp's point would give offset + (9, 9)
    assert demo._screen(200, 700) == (round(offset[0] + 250), round(offset[1] + 875))


class LaggyScrollPage(FakePage):
    """A page whose scroll position starts following the wheel only after `lag_s` (a busy
    renderer), then moves 100 px per tick, up to `max_pos`."""

    def __init__(self, clock, xdo, *, lag_s, max_pos=10_000):
        super().__init__(clock)
        self.xdo, self.lag_s, self.max_pos = xdo, lag_s, max_pos
        self.t0 = None

    def evaluate(self, js, arg=None):
        if js == scene_api.VIEWPORT_JS:
            return [1536, 864]
        ticks = [c for c in self.xdo.calls if c[0] == "wheel"]
        if self.t0 is None and ticks:
            self.t0 = self.clock()
        if self.t0 is None or self.clock() - self.t0 < self.lag_s:
            return 0
        return min(self.max_pos, 100 * len(ticks))


def _scroll_demo(tmp_path, lag_s, max_pos=10_000):
    clock = Clock()
    x = FakeXDo()
    page = LaggyScrollPage(clock, x, lag_s=lag_s, max_pos=max_pos)
    demo = Demo(page, xdo=x, beats=["one"], rng=random.Random(4), clock=clock, sleep=clock.sleep)
    demo.start_logging(events.EventLog(tmp_path / "events.jsonl", origin=clock(), clock=clock))
    demo.beat("one")
    return demo, page, x


def test_scroll_by_waits_out_a_slow_first_wheel_tick(tmp_path):
    # blueprint/injects on the site: the first ticks took ~0.5 s to land and the scroll gave up at 0 px
    demo, page, x = _scroll_demo(tmp_path, lag_s=0.8)
    demo.scroll(FakeLoc(page, "Editor"), by=600)
    ev = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert [e for e in ev if e["action"] == "scroll"][0]["detail"]["scrolled"] >= 570


def test_scroll_by_still_stops_at_the_end_of_the_page(tmp_path):
    demo, page, x = _scroll_demo(tmp_path, lag_s=0.0, max_pos=200)
    demo.scroll(FakeLoc(page, "Editor"), by=600)
    ticks = [c for c in x.calls if c[0] == "wheel"]
    assert len(ticks) < 30  # gave up about SCROLL_STUCK_S after the page stopped moving
    ev = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert [e for e in ev if e["action"] == "scroll"][0]["detail"]["scrolled"] == 200


def test_scroll_ticks_turns_the_wheel_exactly(tmp_path):
    # Caster's run output (xterm.js 6) scrolls without a scrollTop the page can read: by= would
    # see no movement and wheel on for SCROLL_STUCK_S; ticks= turns the wheel a set amount
    demo, page, x = _scroll_demo(tmp_path, lag_s=0.0, max_pos=0)
    demo.scroll(FakeLoc(page, "Output"), ticks=-4)
    assert [c for c in x.calls if c[0] == "wheel"] == [("wheel", -1)] * 4
    ev = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert [e for e in ev if e["action"] == "scroll"][0]["detail"]["ticks"] == -4
    with pytest.raises(scene_api.TakeFailed):
        demo.scroll(FakeLoc(page, "Output"), by=100, ticks=2)


def test_centering_direction():
    """scroll(center=True) wheels a target toward the middle of the screen: down while it's
    low, up while it's high, and a box taller than half the screen by its top."""
    B, vh = scene_api.Box, 864
    assert scene_api.centering_direction(B(0, 800, 100, 40), vh) == 1      # on the bottom edge
    assert scene_api.centering_direction(B(0, 20, 100, 40), vh) == -1      # under the header
    assert scene_api.centering_direction(B(0, 360, 100, 40), vh) == 0      # middle
    assert scene_api.centering_direction(B(0, 400, 100, 600), vh) == 1     # tall: top too low
    assert scene_api.centering_direction(B(0, 100, 100, 600), vh) == 0    # tall: top near the top
