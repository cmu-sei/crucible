"""Seeds that retry while the stack restarts, the Player video's VMs (`--ensure player_vms`),
and `render --changed` rendering failed videos again.

A seed that ran while caster-api restarted got connection refused once and nothing retried
it, so the video's render failed at its seed stage."""

import json
import urllib.error

import pytest
import yaml

from demo_videos import cli, render, seeding, seedretry
from demo_videos.manifest import check_video_file

from .conftest import REPO
from .test_seed import (  # noqa: F401
    STACK,
    Clock,
    FakeStack,
    StageRunner,
    render_env,
    seeded_repo,
    selftest,
)

REFUSED = urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))


class Flaky(FakeStack):
    """FakeStack whose Gallery API refuses (or answers `status`) the first `n` non-probe calls."""

    def __init__(self, n, status=None):
        super().__init__()
        self.n, self.status, self.failed = n, status, 0

    def __call__(self, method, url, headers, body):
        if "gallery-api.test" in url:
            if url.rstrip("/").endswith("gallery-api.test"):  # the readiness probe
                return 404, b""
            if self.failed < self.n:
                self.failed += 1
                if self.status:
                    return self.status, b"Service Unavailable"
                raise REFUSED
        return super().__call__(method, url, headers, body)


@pytest.mark.parametrize("err, transient", [
    ("URLError: <urlopen error [Errno 111] Connection refused>", True),
    ("HttpError: GET http://x/api -> HTTP 503: down", True),
    ("HttpError: GET http://x/api -> HTTP 502: Bad Gateway", True),
    ("TimeoutError: timed out", True),
    ("RemoteDisconnected: Remote end closed connection without response", True),
    ("HttpError: POST http://x/api -> HTTP 400: bad", False),
    ("HttpError: GET http://x/api -> HTTP 404: no", False),
    ("SeedError: no Caster project 'Proxmox demo'", False),
    (None, False),
])
def test_is_transient(err, transient):
    assert seedretry.is_transient(err) is transient


@pytest.mark.parametrize("status", [None, 503])
def test_seed_retries_with_backoff_until_the_app_answers(status):
    fake, clock, logs = Flaky(3, status), Clock(), []
    (r,) = seedretry.run(REPO, STACK, ["gallery"], transport=fake, log=logs.append, retry_s=120,
                       clock=clock, sleep=clock.sleep)
    assert r.ok and fake.failed == 3
    assert clock.sleeps[:3] == [5, 10, 20]   # backoff between attempts
    assert sum("transient failure" in line for line in logs) == 3
    assert logs[-1].startswith("seed gallery: OK")


def test_seed_retry_is_bounded():
    fake, clock, logs = Flaky(10_000), Clock(), []
    (r,) = seedretry.run(REPO, STACK, ["gallery"], transport=fake, log=logs.append, retry_s=60,
                       clock=clock, sleep=clock.sleep)
    assert not r.ok and "Connection refused" in r.error
    assert clock.t <= 60 + 1e-9 and "giving up" in logs[-1]


def test_seed_without_retry_fails_once():
    fake, clock = Flaky(1), Clock()
    (r,) = seedretry.run(REPO, STACK, ["gallery"], transport=fake, log=lambda m: None, clock=clock,
                       sleep=clock.sleep)
    assert not r.ok and clock.sleeps == [] and fake.failed == 1


def test_seed_does_not_retry_a_4xx():
    fake, clock = Flaky(1, status=400), Clock()
    (r,) = seedretry.run(REPO, STACK, ["gallery"], transport=fake, log=lambda m: None, retry_s=120,
                       clock=clock, sleep=clock.sleep)
    assert not r.ok and "HTTP 400" in r.error and clock.sleeps == []


def test_ensure_apps_run_after_without_reset(monkeypatch):
    pkg = seeding.package(REPO)
    seen = []
    monkeypatch.setattr(pkg.Session, "seed", lambda self, app, reset=False: seen.append((app, reset)) or
                        pkg.Result(app, True))
    seedretry.run(REPO, STACK, ["gallery", "player"], reset=True, ensure=["player", "player_vms"])
    assert seen == [("gallery", True), ("player", True), ("player_vms", False)]


def test_ensure_and_retry_configure_tls_like_a_plain_seed(monkeypatch):
    # `--ensure` (every Player render) and `--retry-s` take their own path; it skipped
    # configure_tls, so a self-signed Keycloak (`verify_tls: false`) failed every seed
    pkg = seeding.package(REPO)
    stacks = []
    monkeypatch.setattr(pkg, "configure_tls", stacks.append)
    monkeypatch.setattr(pkg.Session, "seed", lambda self, app, reset=False: pkg.Result(app, True))
    seedretry.run(REPO, STACK, ["player"], ensure=["player_vms"])
    seedretry.run(REPO, STACK, ["gallery"], retry_s=10)
    assert stacks == [STACK, STACK]


def test_player_ensures_player_vms():
    assert seedretry.ensure_for(["player"]) == ["caster_proxmox", "player_vms"]
    assert seedretry.ensure_for(["caster_proxmox", "player"]) == ["player_vms"]
    assert seedretry.ensure_for(["gallery"]) == []
    # the Player video itself: its render's seed stage ensures the VMs
    video, _ = check_video_file(REPO / "videos" / "player" / "video.yaml", REPO)
    assert "player" in video.seed and "player_vms" not in video.seed
    # and it never renders alongside a Caster video (the ensure runs a Caster apply)
    assert "caster" in render.video_apps(video)


def test_cli_seed_passes_ensure_and_retry(monkeypatch, tmp_path):
    stack_file = tmp_path / "stack.yaml"
    stack_file.write_text(yaml.safe_dump({"keycloak": {"url": "http://keycloak.test"},
                                          "apps": {"gallery": {"base_url": "http://gallery.test"}},
                                          "users": {"passwords": {"admin": "pw"}}}))
    got = []
    monkeypatch.setattr(seeding, "wait_ready", lambda *a, **kw: True)
    monkeypatch.setattr(seedretry, "run", lambda root, stack, apps, **kw: got.append((apps, kw)) or [])
    assert cli.main(["seed", "--reset", "--app", "player", "--ensure", "player_vms", "--ensure", "player",
                     "--wait-s", "300", "--stack-config", str(stack_file)]) == 0
    apps, kw = got[-1]
    assert apps == ["player"] and kw["ensure"] == ["player_vms"] and kw["retry_s"] == 300 and kw["reset"]
    assert cli.main(["seed", "--wait-s", "600", "--retry-s", "0", "--stack-config", str(stack_file)]) == 0
    assert got[-1][1]["retry_s"] == 0


class SeedFailsOnce(StageRunner):
    """The first seed stage fails (the stack restarting); later ones pass."""

    def __call__(self, argv, log, env):
        if argv[0] == "seed" and not getattr(self, "done_once", False):
            self.done_once = True
            self.calls.append(argv)
            return 1
        return super().__call__(argv, log, env)


def test_render_changed_retries_a_seed_failure_in_the_same_run(render_env):  # noqa: F811
    root, _ = render_env
    run_ = SeedFailsOnce()
    rc, builds = render.render(root, changed=True, opts=render.RenderOptions(runner=run_))
    assert rc == 0
    by = {b.cand.id: b.status for b in builds}
    assert by["_selftest"]["state"] == "done" and by["plain"]["state"] == "done"
    assert [c[0] for c in run_.calls].count("seed") == 2


def test_failed_video_is_rendered_again_with_an_unchanged_hash(render_env):  # noqa: F811
    """A video that failed at its seed, its hash unchanged since: the next `render --changed`
    renders it again."""
    root, pub = render_env
    rc, _ = render.render(root, changed=True,
                          opts=render.RenderOptions(runner=StageRunner(fail="seed"), retry_seed_failures=0))
    assert rc == 1
    (c,) = [c for c in render.find_videos(root) if c.id == "_selftest"]
    st = json.loads((render.build_dir(pub, c.id, c.hash) / "status.json").read_text())
    assert st["state"] == "failed" and st["stage"] == "seed"
    run_ = StageRunner()
    rc, builds = render.render(root, changed=True, opts=render.RenderOptions(runner=run_))
    assert rc == 0 and [b.cand.id for b in builds] == ["_selftest"]  # plain is done: skipped
    assert builds[0].cand.hash == c.hash and builds[0].status["state"] == "done"
