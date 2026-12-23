"""The recorder for real: Xvfb, openbox, Chromium, xdotool and ffmpeg (marked `media`; run
them where pipeline/bin/install-runtime.sh has been run)."""

import json
import shutil

import pytest

from demo_videos import events, stack
from demo_videos.manifest import load_video
from demo_videos.recorder import FixtureServer, RecordError, record_scene

pytestmark = pytest.mark.media

needs_tools = pytest.mark.skipif(not all(shutil.which(t) for t in ("Xvfb", "openbox", "xdotool", "ffmpeg")),
                                 reason="runtime tools not installed")


def test_keycloak_login_against_fixture(monkeypatch):
    from playwright.sync_api import sync_playwright

    from demo_videos.login import LoginFailed, keycloak_login

    s = stack.load(None)
    with FixtureServer() as fx, sync_playwright() as p:
        s.fixture_base = fx.base
        browser = p.chromium.launch()
        page = browser.new_page()
        monkeypatch.setenv("DEMO_VIDEOS_PASSWORD_PLANNER", "wrong")
        with pytest.raises(LoginFailed, match="Invalid username or password"):
            keycloak_login(page, s, "fixture", "planner", timeout_s=5)
        monkeypatch.setenv("DEMO_VIDEOS_PASSWORD_PLANNER", "fixture-password")
        assert keycloak_login(page, s, "fixture", "planner") is True
        assert "wt_user=planner" in page.evaluate("() => document.cookie")
        assert "/keycloak/" not in page.url
        browser.close()


def test_keycloak_login_clicks_sign_in_button(monkeypatch):
    """login_click: the app shows a landing page with a button instead of redirecting."""
    from playwright.sync_api import sync_playwright

    from demo_videos.login import keycloak_login

    s = stack.parse({"apps": {"landing": {"base_url": "fixture:", "client": "fixture",
                                          "login_path": "landing/index.html",
                                          "login_click": "#sign-in"}}})
    monkeypatch.setenv("DEMO_VIDEOS_PASSWORD_SOC_1", "fixture-password")
    with FixtureServer() as fx, sync_playwright() as p:
        s.fixture_base = fx.base
        browser = p.chromium.launch()
        page = browser.new_page()
        assert keycloak_login(page, s, "landing", "soc-1") is True
        assert page.url.endswith("/landing/index.html")
        assert "Signed in as soc-1" in page.inner_text("body")
        # Signed in already: no button and no form, so nothing to fill in.
        assert keycloak_login(page, s, "landing", "soc-1", form_wait_s=2) is False
        browser.close()


@needs_tools
def test_record_selftest_scene(repo, tmp_path):
    video, _ = load_video(repo / "videos" / "_selftest" / "video.yaml")
    take = record_scene(video, video.scene("shift-log"), tmp_path)
    meta = take.meta()
    assert meta["ok"] and not meta["dry_run"]
    cap = meta["capture"]
    assert cap["check_ok"] and cap["duplicated"] == 0 and cap["dropped"] == 0
    assert abs(cap["frames"] - cap["frames_expected"]) <= max(2, cap["frames_expected"] * 0.01)
    evs = take.events()
    assert events.check_events(evs, meta["duration_s"]) == []
    assert [e["beat"] for e in evs if e["action"] == "beat"] == ["overview", "add-entry", "result"]
    assert (tmp_path / "_selftest" / "shift-log" / "latest").resolve() == take.path.resolve()


@needs_tools
def test_dry_run_has_no_clip_and_skips_submits(repo, tmp_path):
    video, _ = load_video(repo / "videos" / "_selftest" / "video.yaml")
    take = record_scene(video, video.scene("shift-log"), tmp_path, dry_run=True)
    assert not take.clip.exists() and take.meta()["capture"] is None and take.meta()["dry_run"]
    clicks = [e for e in take.events() if e["action"] == "click"]
    assert clicks[0]["detail"]["skipped"] is True


@needs_tools
@pytest.mark.parametrize("scene, msg", [("covered", "covered by div.overlay"),
                                        ("slow", "visible wait over 3 s")])
def test_rules_fail_the_take(add_video, tmp_path, scene, msg):
    d = add_video("recorder-rules")
    video, _ = load_video(d / "video.yaml")
    with pytest.raises(RecordError, match=msg) as ei:
        record_scene(video, video.scene(scene), tmp_path)
    take = ei.value.take
    meta = take.meta()
    assert meta["ok"] is False and msg in meta["error"]
    fail = [e for e in take.events() if e["action"] == "fail"]
    assert len(fail) == 1 and msg in fail[0]["detail"]["message"]
    assert not (tmp_path / "recorder-rules" / scene / "latest").exists()


@needs_tools
def test_login_runs_off_camera(add_video, tmp_path, monkeypatch):
    d = add_video("recorder-rules")
    video, _ = load_video(d / "video.yaml")
    monkeypatch.setenv("DEMO_VIDEOS_PASSWORD_SOC_1", "fixture-password")
    take = record_scene(video, video.scene("login"), tmp_path, dry_run=True)
    assert take.meta()["ok"] and take.meta()["login"] == "soc-1"
    assert json.loads(take.events_path.read_text().splitlines()[0])["action"] == "beat"


def test_no_tooltips_script_moves_every_title():
    """Native title tooltips popped up on camera in videos/gallery (recorder.NO_TOOLTIPS_JS)."""
    from playwright.sync_api import sync_playwright

    from demo_videos.recorder import NO_TOOLTIPS_JS

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.context.add_init_script(NO_TOOLTIPS_JS)
        # a real navigation (set_content rewrites about:blank, where init scripts don't run again)
        page.route("http://wt.test/", lambda r: r.fulfill(
            content_type="text/html", body='<div title="card"><button title="Wall">W</button></div>'))
        page.goto("http://wt.test/")
        assert page.locator("[title]").count() == 0
        assert page.get_attribute("button", "data-wt-title") == "Wall"
        assert page.get_attribute("div", "data-wt-title") == "card"
        # added later, and changed later (what Angular does)
        page.evaluate("() => { const b = document.createElement('b'); b.title = 'new'; document.body.append(b);"
                      " document.querySelector('button').title = 'Archive'; }")
        page.wait_for_function("() => !document.querySelector('[title]')")
        assert page.get_attribute("b", "data-wt-title") == "new"
        assert page.get_attribute("button", "data-wt-title") == "Archive"
        browser.close()
