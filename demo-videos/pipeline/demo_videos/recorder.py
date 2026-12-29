"""Recording one scene into a take.

A take is a directory (layout and file formats in pipeline/FORMATS.md):

    <takes>/<video>/<scene>/<take-id>/
        clip.mkv       # x11grab capture, 1920x1080, 30 fps, libx264 ultrafast CRF 18
        events.jsonl   # one line per demo action
        meta.json      # what was recorded, how, and the capture check result
        edits.json     # optional: hand-written cuts and holds (copied from videos/<video>/edits/)

`record_scene` (implemented by the recorder task):

1. starts a private `Xvfb :N -screen 0 1920x1080x24` and `openbox`;
2. launches Playwright's Chromium in `--kiosk --window-size=1920,1080`, device scale factor
   1.25, plus the stack's extra flags (host resolver rules, insecure origins as secure), and
   attaches over CDP;
3. signs in as `scene.login` and runs the script's `setup` off camera;
4. opens `scene.start_url`, starts the capture, runs `run(demo, vars)`, stops the capture;
5. runs the capture check (size, frame count within 1% of 30 fps, no dup/drop in ffmpeg's log)
   and writes meta.json. A failed check or a `TakeFailed` raises after the take directory has
   been written, so the evidence is kept.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
import http.server
import importlib.util
import json
import os
import random
import secrets
import shutil
import subprocess
import threading
import time
import traceback
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import __version__, paths
from .manifest import Scene, Video


@dataclass(frozen=True)
class Take:
    """A recorded take: a directory with the files above."""

    path: Path

    @property
    def id(self) -> str:
        return self.path.name

    @property
    def clip(self) -> Path:
        return self.path / "clip.mkv"

    @property
    def events_path(self) -> Path:
        return self.path / "events.jsonl"

    @property
    def meta_path(self) -> Path:
        return self.path / "meta.json"

    @property
    def edits_path(self) -> Path | None:
        p = self.path / "edits.json"
        return p if p.is_file() else None

    def meta(self) -> dict[str, Any]:
        return json.loads(self.meta_path.read_text(encoding="utf-8"))

    def events(self) -> list[dict[str, Any]]:
        """events.jsonl, sorted by t_start (then seq)."""
        lines = self.events_path.read_text(encoding="utf-8").splitlines()
        evs = [json.loads(line) for line in lines if line.strip()]
        return sorted(evs, key=lambda e: (e["t_start"], e["seq"]))

    def edits(self) -> dict[str, Any] | None:
        p = self.edits_path
        return json.loads(p.read_text(encoding="utf-8")) if p else None


class CaptureCheckFailed(Exception):
    """The clip has the wrong size, frame rate or dropped/duplicated frames."""

    def __init__(self, message: str, take: Take | None = None):
        super().__init__(message)
        self.take = take


class RecordError(RuntimeError):
    """The take failed (a TakeFailed in the script, or the browser/display/capture broke).
    `take` is the take directory, with meta.json written (`ok: false`)."""

    def __init__(self, message: str, take: Take | None = None):
        super().__init__(message)
        self.take = take


# -- helpers ------------------------------------------------------------------------------

SCREEN = {"width": 1920, "height": 1080, "fps": 30, "device_scale_factor": 1.25}
#: Where the cursor rests when the capture starts (bottom right, out of the way).
PARK = (1500, 880)
#: Footage kept after `run` returns, so the last beat ends on a settled frame.
TAIL_S = 0.5

#: Installed in every document of a take (an init script): every `title` attribute is moved
#: to `data-wt-title` as soon as it appears (a MutationObserver), so Chromium never shows a
#: native tooltip over the footage. The Crucible UIs put titles on most headings, badges and
#: buttons, and a dwell of about half a second was enough to pop one up on camera. Scene
#: scripts select such elements with `[data-wt-title="..."]`, not `[title="..."]`, and the
#: title no longer gives an icon-only button its accessible name (docs/video-authoring.md).
NO_TOOLTIPS_JS = """(() => {
  if (window.__wtNoTips) return; window.__wtNoTips = true;
  const move = el => {
    const t = el.getAttribute('title');
    if (t !== null) { el.setAttribute('data-wt-title', t); el.removeAttribute('title'); }
  };
  const sweep = root => {
    if (root.nodeType !== 1) return;
    move(root);
    root.querySelectorAll('[title]').forEach(move);
  };
  const start = () => {
    sweep(document.documentElement);
    new MutationObserver(ms => ms.forEach(m => {
      if (m.type === 'attributes') move(m.target); else m.addedNodes.forEach(sweep);
    })).observe(document.documentElement, {subtree: true, childList: true, attributes: true, attributeFilter: ['title']});
  };
  if (document.documentElement) start(); else document.addEventListener('DOMContentLoaded', start);
})();"""


#: Per-app camera CSS: `videos/_shared/app-css/<app>.css`, if it exists, is added to every
#: document of that app's takes (an init script that appends a <style> element). It is for
#: working around an app's own layout bugs on camera (fixed-width controls that clip their
#: labels), never for restyling: each rule names the upstream issue it works around
#: (docs/video-authoring.md, "Camera CSS"). It's under videos/_shared/, so it is part of
#: every video's content hash.
APP_CSS_DIR = "app-css"


def app_css(root: Path, app: str | None) -> str | None:
    """The app's camera CSS, or None."""
    if not app:
        return None
    f = paths.shared_dir(root) / APP_CSS_DIR / f"{app}.css"
    return f.read_text(encoding="utf-8") if f.is_file() else None


def css_init_js(css: str) -> str:
    """An init script that adds `css` as a <style id="wt-app-css"> once per document."""
    return """(() => {
  const css = %s;
  const add = () => {
    if (document.getElementById('wt-app-css')) return;
    const st = document.createElement('style'); st.id = 'wt-app-css'; st.textContent = css;
    (document.head || document.documentElement).appendChild(st);
  };
  if (document.documentElement) add();
  document.addEventListener('DOMContentLoaded', add);  // and again if the page replaced <html>
})();""" % json.dumps(css)


def new_take_id(now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    return now.strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(3)


def default_takes_dir(root: Path) -> Path:
    return Path(os.environ.get("DEMO_VIDEOS_TAKES_DIR") or root / ".takes")


def canonical_sha256(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                                     default=str).encode()).hexdigest()


def scene_sha256(scene: Scene) -> str:
    return canonical_sha256(dataclasses.asdict(scene))


def git_commit(root: Path) -> str | None:
    env = os.environ.get("DEMO_VIDEOS_GIT_COMMIT")
    if env:
        return env
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def load_script(path: Path):
    spec = importlib.util.spec_from_file_location(f"demo_videos_scene_{abs(hash(str(path)))}", path)
    if spec is None or spec.loader is None:
        raise RecordError(f"cannot load scene script {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, "run", None)):
        raise RecordError(f"{path}: no run(demo, vars) function")
    return mod


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class FixtureServer:
    """Serves pipeline/demo_videos/fixtures/ on 127.0.0.1 (a free port) for `fixture:` URLs."""

    def __init__(self, directory: Path | None = None):
        handler = functools.partial(_QuietHandler, directory=str(directory or paths.fixtures_dir()))
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def __enter__(self) -> FixtureServer:
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def _update_latest(scene_dir: Path, take_dir: Path) -> None:
    link = scene_dir / "latest"
    tmp = scene_dir / f".latest-{os.getpid()}"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(take_dir.name)
    os.replace(tmp, link)


def _write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


# -- record_scene -------------------------------------------------------------------------


def record_scene(
    video: Video,
    scene: Scene,
    takes_dir: Path,
    *,
    stack_config: dict[str, Any] | None = None,
    dry_run: bool = False,
    display: int | None = None,
    unreleased: bool = False,
) -> Take:
    """Record `scene` of `video` into a new take under `takes_dir/<video>/<scene>/`.

    `stack_config`: base URLs per app, Keycloak settings and extra Chromium flags (from the
    `demo-videos-stack` ConfigMap; a default serves the bundled fixtures). A dict in the
    stack config format (FORMATS.md section 9), or a `demo_videos.stack.StackConfig`.
    `dry_run`: no capture and `submits=True` actions skipped; the take has events.jsonl and
    meta.json (with `"dry_run": true`) but no clip.mkv.
    `display`: the X display number; default picks a free one, so takes can run in parallel.
    `unreleased`: record even when the app clones aren't at their release pins
    (releases.yaml); the take is a draft (`"draft": true`), never linked to its fingerprint.

    Only app scenes are recorded here; slide scenes are rendered by the assembler.

    Returns the Take when `meta.json.ok` is true. Otherwise raises RecordError (the script
    or the recording failed) or CaptureCheckFailed, each carrying `.take`.
    """
    from . import stack as stackmod
    from .browser import Browser, goto_when_up, public_flags
    from .capture import Capture, CaptureError, check_clip
    from .display import Display
    from .events import EventLog
    from .login import keycloak_login
    from .scene_api import Demo, TakeEnded, TakeFailed
    from .seeding import run_seed_calls
    from .xdo import XDo

    if scene.kind != "app":
        raise ValueError(f"scene {scene.id!r} is a {scene.kind} scene: only app scenes are recorded")
    script_path = video.script_path(scene)
    assert script_path is not None and scene.start_url and scene.app
    if isinstance(stack_config, stackmod.StackConfig):
        stack = stack_config
    elif stack_config is None:
        stack = stackmod.load()
    else:
        stack = stackmod.parse(stack_config, "<stack_config>")

    root = paths.find_root(video.directory)
    try:  # scene setup calls the apps' APIs through the seed's HTTP layer: same TLS settings
        from .seeding import package as seed_package
        seed_package(root).core.configure_tls(stack)
    except ImportError:
        pass
    from .fingerprint import release_apps
    from .releases import ReleaseError, release_gate

    try:  # before anything starts, so a refused scene costs no recording
        apps_meta, draft = release_gate(root, release_apps(scene), clones_root(stack),
                                        unreleased=unreleased or dry_run)
    except ReleaseError as e:
        raise RecordError(f"{scene.id}: {e}") from None
    created = datetime.now(UTC)
    take_id = new_take_id(created)
    scene_dir = Path(takes_dir) / video.id / scene.id
    take_dir = scene_dir / take_id
    logs = take_dir / "logs"
    logs.mkdir(parents=True)
    take = Take(take_dir)
    edits_src = video.directory / "edits" / f"{scene.id}.json"
    if edits_src.is_file():
        shutil.copyfile(edits_src, take_dir / "edits.json")

    meta: dict[str, Any] = {
        "format": 1,
        "video": video.id,
        "scene": scene.id,
        "take_id": take_id,
        "created": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dry_run": dry_run,
        "ok": False,
        "error": None,
        "git_commit": git_commit(root),
        "pipeline_version": __version__,
        "script_sha256": hashlib.sha256(script_path.read_bytes()).hexdigest(),
        "manifest_sha256": scene_sha256(scene),
        "login": scene.login,
        "start_url": scene.start_url,
        "duration_s": 0.0,
        "screen": dict(SCREEN),
        "chromium": {"version": None, "flags": []},
        "capture": None,
        "apps": apps_meta,
        "draft": draft and not dry_run,
    }
    fp = _footage_fingerprint(root, video, scene)
    meta["footage_fingerprint"] = fp.value if fp else None
    error: str | None = None
    check = None
    log: EventLog | None = None
    rng = random.Random(take_id)
    started = time.monotonic()
    try:
        module = load_script(script_path)
        with FixtureServer() as fixtures, Display(display, log_dir=logs) as disp:
            stack.fixture_base = fixtures.base
            with Browser(disp.env(), stack.chromium_args(), log_path=logs / "chromium.log") as br:
                meta["chromium"] = {"version": br.version, "flags": public_flags(br.flags)}
                page = br.page
                page.context.add_init_script(NO_TOOLTIPS_JS)
                css = app_css(root, scene.app)
                if css:
                    page.context.add_init_script(css_init_js(css))
                meta["app_css"] = bool(css)
                page.set_default_timeout(15000)
                xdo = XDo(disp.name, rng=rng)
                xdo.warp(*PARK)
                if scene.login:
                    keycloak_login(page, stack, scene.app, scene.login)
                if scene.before:  # cross-app state, so the first frame is right (video.yaml `before:`)
                    meta["before"] = run_seed_calls(scene.before, stack, root, log_path=logs / "seed-calls.log")
                url = stack.start_url(scene.app, scene.start_url)
                goto_when_up(page, url, wait_until="load", timeout=60000)
                app_cfg = stack.apps.get(scene.app)
                vars_: dict[str, Any] = {
                    "video": video.id, "scene": scene.id, "app": scene.app, "user": scene.login,
                    "base_url": stack.resolve(app_cfg.base_url) if app_cfg else None,
                    "start_url": url, "dry_run": dry_run, "stack": stack,
                    **(app_cfg.vars if app_cfg else {}),
                }
                trailing = scene.trailing_cut
                demo = Demo(page, xdo=xdo, beats=[b.id for b in scene.beats], dry_run=dry_run, rng=rng,
                            cut=[b.id for b in scene.beats if b.cut], end_at=trailing[0] if trailing else None)
                demo.calibrate()
                if callable(getattr(module, "setup", None)):
                    module.setup(demo, vars_)
                xdo.move(*PARK, duration=0.3)
                time.sleep(0.4)  # let hover effects from setup fade

                cap = None
                if dry_run:
                    origin = time.monotonic()
                else:
                    cap = Capture(disp.name, take.clip, logs).start()
                    origin = cap.first_frame
                    if cap.messages:
                        (logs / "capture-warnings.txt").write_text("\n".join(cap.messages) + "\n")
                log = EventLog(take.events_path, origin=origin)
                demo.start_logging(log)
                try:
                    module.run(demo, vars_)
                except TakeEnded:
                    pass  # the scene's trailing beats are cut: the take ends at the first of them
                except TakeFailed as e:
                    error = str(e)
                except Exception as e:
                    error = f"run() raised {type(e).__name__}: {str(e).strip().splitlines()[0][:300] if str(e).strip() else ''}"
                    (logs / "traceback.txt").write_text(traceback.format_exc())
                    if demo.failed is None:
                        seq, t = log.begin()
                        log.write(seq, t, "fail", demo._beat, {"message": error, "failed_action": None})
                demo.close_cut()
                if demo.beats is not None and error is None:
                    missing = [b for b in demo.beats if b not in demo._started and b not in trailing]
                    if missing:
                        error = f"run() finished without starting beat(s) {', '.join(missing)}"
                time.sleep(TAIL_S)
                run_end = log.now()
                if cap is not None:
                    rc = cap.stop()
                    if rc not in (0, 255):
                        error = error or f"ffmpeg exited {rc}: {cap.log_tail()}"
                    check = check_clip(take.clip, counters=cap.counters(), wall_s=cap.wall_s)
                    meta["capture"] = check.as_meta()
                    meta["duration_s"] = round(check.duration_s, 3)
                else:
                    meta["duration_s"] = round(run_end, 3)
    except (TakeFailed, CaptureError, RecordError) as e:
        error = error or str(e)
    except Exception as e:  # display, browser, login, ...
        error = error or f"{type(e).__name__}: {str(e).strip().splitlines()[0][:300] if str(e).strip() else ''}"
        (logs / "traceback.txt").write_text(traceback.format_exc())
    finally:
        if log is not None:
            log.close()
    if scene.after:  # off camera, whether the take passed or failed (video.yaml `after:`)
        try:
            meta["after"] = run_seed_calls(scene.after, stack, root, log_path=logs / "seed-calls.log")
        except Exception as e:  # noqa: BLE001 - the state the next scene needs isn't there
            error = error or f"after: {type(e).__name__}: {str(e).strip()[:300]}"
    if not take.events_path.exists():
        take.events_path.write_text("")
    meta["record_s"] = round(time.monotonic() - started, 1)
    if error is None and check is not None and not check.check_ok:
        error = "capture check failed: " + "; ".join(check.messages)
        meta["error"] = error
        _write_json(take.meta_path, meta)
        raise CaptureCheckFailed(error, take)
    meta["ok"] = error is None
    meta["error"] = error
    _write_json(take.meta_path, meta)
    if error is not None:
        raise RecordError(error, take)
    if not dry_run:
        _update_latest(scene_dir, take_dir)
        if should_link(dry_run=dry_run, draft=draft, fp=fp):
            from .fingerprint import link_take

            link_take(take_dir, fp, "record")
    return take


def clones_root(stack) -> Path | None:
    """Where the app clones are, for the release gate: $DEMO_VIDEOS_SOURCE_ROOT, else the stack
    config's `source_root`."""
    src = os.environ.get("DEMO_VIDEOS_SOURCE_ROOT") or stack.source_root
    return Path(src) if src else None


def release_preflight(root: Path, video: Video, scene_ids: list[str], stack_config: str | None = None) -> list[str]:
    """Before `render` or `recut` resets any demo data: the release gate that `record_scene`
    runs for each scene (`releases.release_gate`: each clone at its pin, and its build newer
    than its checkout), for every scene in `scene_ids`. One problem per scene the recorder
    would refuse; [] when all of them can record. `record_scene` still checks each scene."""
    from . import stack as stackmod
    from .fingerprint import release_apps
    from .releases import ReleaseError, release_gate

    apps = {sid: release_apps(video.scene(sid)) for sid in scene_ids}
    src = None
    if any(apps.values()):  # a scene on a fixture page shows no app: nothing to check, no stack needed
        try:
            src = clones_root(stackmod.load(stack_config))
        except stackmod.StackConfigError as e:
            return [str(e)]
    problems = []
    for sid, a in apps.items():
        try:
            release_gate(root, a, src, unreleased=False)
        except ReleaseError as e:
            problems.append(f"{sid}: {e}")
    return problems


def should_link(*, dry_run: bool, draft: bool, fp) -> bool:
    """Whether a finished take is addressed by its footage fingerprint, so render, recut and
    takes reuse it: only release takes (not dry runs or drafts) that have a fingerprint."""
    return fp is not None and not dry_run and not draft


def _footage_fingerprint(root: Path, video: Video, scene: Scene):
    """The scene's footage fingerprint (demo_videos.fingerprint), computed as the take starts;
    None if it can't be (the take is still recorded, just not addressed by fingerprint)."""
    try:
        from .fingerprint import Fingerprinter

        return Fingerprinter(root).scene(video, scene)
    except Exception as e:  # noqa: BLE001
        print(f"demo-videos record: {scene.id}: no footage fingerprint: {type(e).__name__}: {e}", flush=True)
        return None
