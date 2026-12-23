"""`demo-videos render`: record, narrate, assemble and publish videos.

For each video it computes a content hash (FORMATS.md section 10): the video's directory,
`videos/_shared` (of the pronunciation table, only the entries its narration uses; of the
scoped files, `SCOPED_SHARED`, only those its slides use), the
bundled fixtures the video's scenes start on, the `scenes/` directory of every other video
whose scene scripts it reuses, the pipeline's version and its lockfile, and the footage
fingerprints of its app scenes. A build is published to `<published>/<video>/<hash>/`, where
`<published>` is `$DEMO_VIDEOS_PUBLISHED`, else `$DEMO_VIDEOS_DATA/published` (by default
`<root>/.data/published`).

Per scene (FORMATS.md section 11, demo_videos.fingerprint): a build records only the app
scenes that have no usable take for their footage fingerprint (`render --rerecord`: all of
them), and assembles the others from their existing takes; a narration- or
pronunciation-only change records nothing. The takes that the optional manifest
`pipeline/published-takes.json` vouches for are linked to their fingerprints first (bootstrap;
no manifest, or an empty one, links nothing).

`render --changed` renders every video whose hash has no finished (`done`) build, so a build
that failed is rendered again by the next `--changed` even when its hash is unchanged; within
one run, a video that failed at stage
`seed` is rendered once more after the others (`RenderOptions.retry_seed_failures`);
`render --video <id>` renders one video whatever its state.

`render --changed --apps A,B` (or `$DEMO_VIDEOS_SEED_APPS`) renders only the videos that need
it and whose apps (`video_apps`) are all among the apps that are up, for a stack that has only
some of the apps; the others are held: not queued, their status left as it was (no failure, no
retry), so they render once a run with their apps up.
`render --changed --dry-run` prints what a `--changed` run would render, hold or skip, and
why, and changes nothing (no lock, no status, no takes linked). Each build writes `status.json`
as it goes (queued, rendering, failed or done), and `<published>/index.json` and the local
page `<published>/index.html` (site.py) are regenerated after every change, so the page shows
progress.

`render --jobs N` renders up to N videos at once, but never two that share an app: a video's
apps are its `seed:` apps and its scenes' apps, plus the apps their seeds and scenes change on
the side (`SHARED_STATE`, from seed/README.md). Each video seeds only its own apps, so videos
with disjoint apps can't disturb each other's starting state. Scenes within a video still run
in order (`--parallel` is the scene-level option, `demo-videos record --parallel`).

`render --stop-file F` starts no further video once `F` exists: the videos already rendering
finish, the ones not started go back to their earlier state, and it returns: a long batch can
be stopped cleanly between videos.

A video with `seed: [<app>, ...]` first runs `demo-videos seed --reset --app <app>...`
(stage `seed`), so its recording starts from the seeded state; a seed failure fails that
video's build, not the others.

The stages run as subprocesses (`python -m demo_videos seed|record|narrate|assemble`), with their
output appended to the build's `build.log`. That keeps Chromium, ffmpeg and Kokoro output in
one log, and gives every stage a fresh process.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import __version__, paths
from . import fingerprint as fpmod
from .fingerprint import Fingerprint, Fingerprinter, ScenePlan, plan_scenes
from .manifest import FIXTURE_PREFIX, Video, check_video_file, discover
from .poster import FAILED as POSTER_FAILED
from .poster import POSTER, ensure_poster, ensure_posters

BUILD_FORMAT = 1
INDEX_FORMAT = 1
KEEP_BUILDS = 3
KEEP_TAKES = 3
HASH_LEN = 16
LOG_TAIL_LINES = 40

STATES = ("queued", "rendering", "failed", "done")


# -- where things are ---------------------------------------------------------------------


def published_dir(root: Path) -> Path:
    """$DEMO_VIDEOS_PUBLISHED, else `$DEMO_VIDEOS_DATA/published` (`<root>/.data/published`)."""
    env = os.environ.get("DEMO_VIDEOS_PUBLISHED")
    return Path(env) if env else paths.data_dir(root) / "published"


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# -- content hash -------------------------------------------------------------------------


def _files(d: Path) -> Iterator[Path]:
    if d.is_file():
        yield d
        return
    if not d.is_dir():
        return
    for p in sorted(d.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc"):
            yield p


PRONUNCIATIONS = "pronunciations.yaml"

#: Files in videos/_shared/ that only the videos using them hash: a slide beat's `template`, or
#: its `vars.logo` under slides/logos/. Every other shared file is in every video's content hash,
#: so adding a file for one video would rebuild all of them; a file listed here leaves the
#: others' hashes as they were. Only for files added for one video (or a few): moving an
#: existing file here changes the hash of every video that doesn't use it.
SCOPED_SHARED = frozenset({
    "slides/entry-alongside.html",  # GraySpace's entry slate: it works alongside Crucible
    "slides/logos/grayspace.svg",
})


def uses_shared(video: Video | None, rel: str) -> bool:
    """True if a slide beat of the video uses the shared file `rel` (its template or logo)."""
    if video is None:
        return False
    for s in video.scenes:
        for b in s.beats:
            if b.template == rel:
                return True
            logo = (b.vars or {}).get("logo") if b.template else None
            if isinstance(logo, str) and rel == f"slides/logos/{logo}":
                return True
    return False


def video_pronunciations(root: Path, video: Video) -> bytes:
    """The pronunciation entries that can touch the video's narration (canonical JSON): what
    stands for `videos/_shared/pronunciations.yaml` in its content hash, so a change to an
    entry the video never says doesn't rebuild it."""
    from .narrate import load_table

    try:
        table = load_table(root)
    except ValueError as e:  # an invalid table: hash its error (validate reports it)
        return f"invalid: {e}".encode()
    text = "\n".join(b.text for s in video.scenes for b in s.kept_beats if b.text)
    return json.dumps(table.matching(" ".join(text.split())), sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode()


def hash_inputs(root: Path, video_dir: Path, video: Video | None = None,
                fps: dict[str, Any] | None = None) -> list[tuple[str, Path | bytes]]:
    """The (label, path or bytes) inputs of a video's content hash, in a stable order."""
    inputs: list[tuple[str, Path | bytes]] = []
    for p in _files(video_dir):
        inputs.append((f"video/{p.relative_to(video_dir).as_posix()}", p))
    shared = paths.shared_dir(root)
    for p in _files(shared):
        rel = p.relative_to(shared).as_posix()
        if rel in SCOPED_SHARED and not uses_shared(video, rel):
            continue
        if rel == PRONUNCIATIONS and video is not None:
            inputs.append((f"shared/{rel}", video_pronunciations(root, video)))
            continue
        inputs.append((f"shared/{rel}", p))
    if video is not None:
        fx = paths.fixtures_dir()
        dirs = sorted({s.start_url[len(FIXTURE_PREFIX):].lstrip("/").split("/")[0]
                       for s in video.scenes if s.start_url and s.start_url.startswith(FIXTURE_PREFIX)})
        for d in dirs:
            for p in _files(fx / d):
                inputs.append((f"fixtures/{p.relative_to(fx).as_posix()}", p))
    if video is not None:
        # scenes that run another video's scene scripts (script: ../<video>/scenes/..., or
        # REUSES): that video's whole scenes/ directory, helpers included. Nothing for a
        # video that reuses nothing, so every app video hashes as before.
        from .manifest import reused_videos

        vids = paths.videos_dir(root)
        for other in reused_videos(video, root):
            d = vids / other / "scenes"
            for p in _files(d):
                inputs.append((f"reused/{other}/scenes/{p.relative_to(d).as_posix()}", p))
    if video is not None and video.seed:
        from .seeding import hash_files

        inputs += hash_files(root, video.seed)
    lock = paths.PACKAGE_DIR.parent / "uv.lock"
    if lock.is_file():
        inputs.append(("pipeline/uv.lock", lock))
    if fps:
        # the footage fingerprints (FORMATS.md section 11): a change to what a take shows, the
        # stack and the recorder included, makes a new build that re-records those scenes
        inputs.append(("scenes/fingerprints", json.dumps({k: getattr(v, "value", v) for k, v in fps.items()},
                                                         sort_keys=True).encode()))
    return inputs


def content_hash(root: Path, video_dir: Path, video: Video | None = None, version: str = __version__,
                 fps: dict[str, Any] | None = None) -> str:
    """sha256 over the pipeline version and every input's label and bytes; first 16 hex."""
    h = hashlib.sha256()
    # "walkthrough-render": a fixed domain string from before the rename to demo-videos.
    # Changing it changes every build hash, so `render --changed` rebuilds every video.
    h.update(f"walkthrough-render|{BUILD_FORMAT}|{version}\n".encode())
    for label, p in hash_inputs(root, video_dir, video, fps):
        data = p if isinstance(p, bytes) else p.read_bytes()
        h.update(f"{label}\0{len(data)}\0".encode())
        h.update(data)
    return h.hexdigest()[:HASH_LEN]


# -- the commit ---------------------------------------------------------------------------


def commit_info(root: Path) -> dict[str, str | None]:
    """$DEMO_VIDEOS_GIT_COMMIT / _SUBJECT / _DATE (set them when rendering from a copy that
    isn't a git checkout), else `git log -1`."""
    sha = os.environ.get("DEMO_VIDEOS_GIT_COMMIT")
    subject = os.environ.get("DEMO_VIDEOS_GIT_SUBJECT")
    date = os.environ.get("DEMO_VIDEOS_GIT_DATE")
    if not sha:
        try:
            r = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%H%n%cI%n%s"],
                               capture_output=True, text=True, timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                lines = r.stdout.splitlines() + ["", "", ""]
                sha, date, subject = lines[0], lines[1] or None, lines[2] or None
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {"sha": sha or None, "subject": subject or None, "date": date or None}


# -- a video's builds ---------------------------------------------------------------------


@dataclass
class Candidate:
    """A video found under videos/: loaded (or not) and hashed."""

    id: str
    yaml: Path
    video: Video | None
    errors: list[str]
    hash: str
    fps: dict[str, Fingerprint] = field(default_factory=dict)  # app scene id -> footage fingerprint

    @property
    def title(self) -> str:
        return self.video.title if self.video else self.id


def find_videos(root: Path, only: str | None = None) -> list[Candidate]:
    out: list[Candidate] = []
    fper = Fingerprinter(root)
    for f in discover(root):
        vid = f.parent.name
        if only and vid != only:
            continue
        video, issues = check_video_file(f, root)
        errors = [str(i) for i in issues if i.level == "error"]
        fps = fper.video(video) if video is not None and not errors else {}
        out.append(Candidate(vid, f, video if not errors else None, errors,
                             content_hash(root, f.parent, video, fps=fps), fps))
    return out


def video_dir(pub: Path, video_id: str) -> Path:
    return pub / video_id


def build_dir(pub: Path, video_id: str, h: str) -> Path:
    return pub / video_id / h


def read_status(bdir: Path) -> dict[str, Any] | None:
    return _read_json(bdir / "status.json")


def list_builds(vdir: Path) -> list[Path]:
    """Build directories of a video, newest first (by `created` in status.json)."""
    if not vdir.is_dir():
        return []
    builds = [d for d in vdir.iterdir() if d.is_dir() and not d.is_symlink() and (d / "status.json").is_file()]

    def created(d: Path) -> str:
        st = read_status(d) or {}
        return str(st.get("created") or "")

    return sorted(builds, key=lambda d: (created(d), d.name), reverse=True)


def latest_target(vdir: Path) -> str | None:
    link = vdir / "latest"
    if link.is_symlink():
        return os.readlink(link)
    return None


def set_latest(vdir: Path, h: str) -> None:
    tmp = vdir / f".latest-{os.getpid()}"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(h)
    os.replace(tmp, vdir / "latest")


def prune_builds(vdir: Path, keep: int = KEEP_BUILDS, protect: set[str] | None = None) -> list[str]:
    """Delete all but the `keep` newest builds; the `latest` target and `protect` stay."""
    keep_names = set(protect or ()) | {t for t in [latest_target(vdir)] if t}
    removed: list[str] = []
    for i, d in enumerate(list_builds(vdir)):
        if i < keep or d.name in keep_names:
            continue
        shutil.rmtree(d, ignore_errors=True)
        removed.append(d.name)
    return removed


def build_takes(pub: Path, video_id: str) -> dict[str, set[str]]:
    """Scene id -> the take ids the video's published builds use (their timeline.json)."""
    out: dict[str, set[str]] = {}
    for d in list_builds(video_dir(pub, video_id)):
        tl = _read_json(d / "timeline.json") or {}
        for sc in tl.get("scenes") or []:
            if isinstance(sc, dict) and sc.get("take"):
                out.setdefault(str(sc.get("scene")), set()).add(str(sc["take"]))
    return out


def prune_takes(takes_root: Path, video_id: str, keep: int = KEEP_TAKES,
                protect: dict[str, set[str]] | None = None) -> int:
    """Keep the `keep` newest takes per scene, whatever `latest` points to, and the takes in
    `protect` (scene id -> take ids: those the published builds use). Then drop the
    `by-fingerprint` links whose take is gone."""
    vdir = takes_root / video_id
    n = 0
    if not vdir.is_dir():
        return 0
    protect = protect or {}
    for sdir in vdir.iterdir():
        if not sdir.is_dir():
            continue
        latest = os.readlink(sdir / "latest") if (sdir / "latest").is_symlink() else None
        takes = sorted((d for d in sdir.iterdir() if d.is_dir() and not d.is_symlink() and d.name != fpmod.BY_FP),
                       key=lambda d: d.name, reverse=True)  # take ids sort by time
        keep_names = protect.get(sdir.name, set()) | {latest}
        for i, d in enumerate(takes):
            if i >= keep and d.name not in keep_names:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
    fpmod.unlink_missing(takes_root, video_id)
    return n


def log_tail(path: Path, lines: int = LOG_TAIL_LINES) -> str:
    try:
        with path.open("rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 64 * 1024))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    return "\n".join(data.splitlines()[-lines:])


# -- status -------------------------------------------------------------------------------


class Build:
    """One build directory and its status.json."""

    def __init__(self, pub: Path, cand: Candidate, commit: dict[str, Any]):
        self.pub = pub
        self.cand = cand
        self.dir = build_dir(pub, cand.id, cand.hash)
        self.log = self.dir / "build.log"
        self.commit = commit
        self.status: dict[str, Any] = {}

    def set(self, state: str, **kw: Any) -> None:
        assert state in STATES
        st = read_status(self.dir) or {}
        if not self.status:
            self.status = st
        self.status.update({
            "format": BUILD_FORMAT, "video": self.cand.id, "title": self.cand.title, "hash": self.cand.hash,
            "commit": self.commit, "pipeline_version": __version__,
        })
        self.status.setdefault("created", now_iso())
        self.status["state"] = state
        self.status["updated"] = now_iso()
        self.status.update(kw)
        _write_json(self.dir / "status.json", self.status)

    def logline(self, msg: str) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        with self.log.open("a", encoding="utf-8") as f:
            f.write(f"[render {now_iso()}] {msg}\n")


# -- the stages ---------------------------------------------------------------------------

#: A stage runner: (argv for `demo-videos`, log file, env) -> exit code.
Runner = Callable[[list[str], Path, dict[str, str]], int]


#: Stages that only use CPU (no capture): they run at this nice level, so that with
#: `--jobs` another video's recording wins the CPU and its capture check stays clean.
BACKGROUND_STAGES = ("narrate", "assemble")
BACKGROUND_NICE = 10


def _lower_priority() -> None:
    try:
        os.nice(BACKGROUND_NICE)
    except OSError:
        pass


def subprocess_runner(argv: list[str], log: Path, env: dict[str, str]) -> int:
    background = bool(argv) and argv[0] in BACKGROUND_STAGES
    with log.open("ab") as f:
        f.flush()
        p = subprocess.run([sys.executable, "-m", "demo_videos", *argv], stdout=f, stderr=subprocess.STDOUT,
                           stdin=subprocess.DEVNULL, env=env, preexec_fn=_lower_priority if background else None)
    return p.returncode


@dataclass
class RenderOptions:
    takes_dir: Path | None = None
    stack_config: str | None = None
    record_parallel: int = 1
    jobs: int = 1  # videos rendered at once (never two that share an app)
    runner: Runner = subprocess_runner
    on_change: Callable[[], None] | None = None  # after each status change (regenerates the page)
    stop_file: Path | None = None  # once it exists, start no further video (render --stop-file)
    rerecord: bool | list[str] = False  # True: record every app scene; a list: those scenes too
    # `render --changed`: videos that failed at stage seed (the stack restarting, say) are
    # rendered once more at the end of the run, after the others
    retry_seed_failures: int = 1
    # `render --changed --apps`: the apps that are up; a video needing any other is held (not
    # rendered, its status untouched). None: every app is up (the full stack)
    apps: frozenset[str] | None = None


#: How long a render's seed stage waits for the stack to answer (it may be restarting).
SEED_WAIT_S = 300


def _stages(c: Candidate, opts: RenderOptions, record: list[str] | None = None) -> list[tuple[str, list[str]]]:
    """The stages before assembly: `seed` and `record` only when a scene is recorded
    (`record`: the app scenes to record; None: every app scene), then `narrate`."""
    assert c.video is not None
    app_scenes = [s.id for s in c.video.scenes if s.kind == "app"]
    record = app_scenes if record is None else [s for s in app_scenes if s in record]
    st: list[tuple[str, list[str]]] = []
    if c.video.seed and record:
        # a fresh starting state for every recording: delete and recreate the seeded objects
        seed = ["seed", "--reset", "--wait-s", str(SEED_WAIT_S)]
        for app in c.video.seed:
            seed += ["--app", app]
        from .seedretry import ensure_for

        for app in ensure_for(list(c.video.seed)):  # e.g. the Player video's VMs (player_vms)
            seed += ["--ensure", app]
        if opts.stack_config:
            seed += ["--stack-config", opts.stack_config]
        st.append(("seed", seed))
    if record:
        rec = ["record", "--video", c.id, "--parallel", str(opts.record_parallel)]
        if record != app_scenes:
            for sid in record:
                rec += ["--scene", sid]
        if opts.takes_dir:
            rec += ["--takes-dir", str(opts.takes_dir)]
        if opts.stack_config:
            rec += ["--stack-config", opts.stack_config]
        st.append(("record", rec))
    st.append(("narrate", ["narrate", "--video", c.id]))
    return st


def _assemble_stage(c: Candidate, opts: RenderOptions, out_dir: Path, takes: dict[str, str]) -> list[str]:
    asm = ["assemble", "--video", c.id, "--out", str(out_dir)]
    if opts.takes_dir:
        asm += ["--takes", str(opts.takes_dir)]
    for sid, take in takes.items():
        asm += ["--take", f"{sid}={take}"]
    return asm


def takes_root(root: Path, opts: RenderOptions) -> Path:
    from .recorder import default_takes_dir

    return Path(opts.takes_dir) if opts.takes_dir else default_takes_dir(root)


def explain(tr: Path, plan: list[ScenePlan]) -> list[str]:
    """One line per scene: reused (which take) or recorded, and why (the inputs that changed
    since the scene's latest take, from its fingerprint.json)."""
    lines = []
    for p in plan:
        fp = p.fingerprint
        if not p.record:
            lines.append(f"{p.scene}: reuse take {p.take.name} (footage {fp.value})")  # type: ignore[union-attr]
            continue
        latest = fpmod.scene_dir(tr, fp.video, p.scene) / "latest"
        old = fpmod.read_fingerprint(latest) if latest.is_symlink() else None
        if not latest.is_symlink():
            why = "no take yet"
        elif old is None:
            why = "its latest take has no fingerprint"
        else:
            ch = fpmod.changed_inputs(old.get("inputs"), fp.inputs)
            why = ("changed: " + ", ".join(ch[:8]) + (f" and {len(ch) - 8} more" if len(ch) > 8 else "")
                   if ch else "asked to (--rerecord / --scene)")
        lines.append(f"{p.scene}: record (footage {fp.value}; {why})")
    return lines


def output_files(output_name: str) -> dict[str, str]:
    """Published file kind -> file name."""
    return {
        "mp4": f"{output_name}.mp4",
        "vtt": f"{output_name}.vtt",
        "srt": f"{output_name}.srt",
        "transcript": f"{output_name}.md",
        "chapters": f"{output_name}.chapters.txt",
        "timeline": "timeline.json",
    }


def render_one(root: Path, pub: Path, cand: Candidate, commit: dict[str, Any], opts: RenderOptions) -> Build:
    """Render one video to `pub/<video>/<hash>/`; returns the Build (state done or failed)."""
    b = Build(pub, cand, commit)
    b.dir.mkdir(parents=True, exist_ok=True)
    if b.log.exists():  # a rerun (interrupted or failed before, or --video): start the log over
        b.log.rename(b.dir / "build.log.prev")
    for stale in (POSTER, POSTER_FAILED):  # a rerun gets a poster of its own video
        (b.dir / stale).unlink(missing_ok=True)
    t_start = time.monotonic()
    b.set("rendering", started=now_iso(), finished=None, stage=None, error=None, log_tail=None, timings={},
          files={})
    b.logline(f"render {cand.id} {cand.hash} at commit {commit.get('sha') or '?'} (pipeline {__version__})")
    changed = opts.on_change or (lambda: None)
    changed()

    def fail(msg: str) -> Build:
        b.logline(f"FAILED: {msg}")
        b.set("failed", finished=now_iso(), error=msg, log_tail=log_tail(b.log),
              timings={**b.status.get("timings", {}), "total_s": round(time.monotonic() - t_start, 2)})
        changed()
        return b

    if cand.video is None:
        for e in cand.errors:
            b.logline(e)
        return fail("video.yaml is not valid (demo-videos validate): " + "; ".join(cand.errors[:3]))

    env = dict(os.environ, DEMO_VIDEOS_ROOT=str(root), PYTHONUNBUFFERED="1")
    if commit.get("sha"):
        env["DEMO_VIDEOS_GIT_COMMIT"] = str(commit["sha"])
    out_dir = paths.data_dir(root) / "out" / cand.id
    timings: dict[str, float] = {}
    tr = takes_root(root, opts)
    plan = plan_scenes(tr, cand.fps, rerecord=opts.rerecord)
    to_record = [p.scene for p in plan if p.record]
    b.logline(f"scenes: {len(plan) - len(to_record)} of {len(plan)} app scene(s) reuse their take, "
              f"{len(to_record)} to record")
    for line in explain(tr, plan):
        b.logline("  " + line)

    def stage(name: str, argv: list[str]) -> int:
        b.set("rendering", stage=name)
        changed()
        b.logline(f"stage {name}: demo-videos {' '.join(argv)}")
        t0 = time.monotonic()
        try:
            rc = opts.runner(argv, b.log, env)
        except Exception as e:  # noqa: BLE001
            rc, err = -1, f"{type(e).__name__}: {e}"
            b.logline(err)
        timings[f"{name}_s"] = round(time.monotonic() - t0, 2)
        b.status["timings"] = timings
        b.logline(f"stage {name}: exit {rc} after {timings[f'{name}_s']:.1f} s")
        return rc

    for name, argv in _stages(cand, opts, to_record):
        rc = stage(name, argv)
        if rc != 0:
            return fail(f"stage {name} failed (exit {rc})")

    # the take of every app scene: the reused one, or the one just recorded for its fingerprint
    takes: dict[str, str] = {}
    scenes: dict[str, dict[str, Any]] = {}
    for p in plan:
        take = p.take
        if take is None:
            take = fpmod.find_take(tr, cand.id, p.scene, p.fingerprint.value)
            if take is None:
                latest = fpmod.scene_dir(tr, cand.id, p.scene) / "latest"
                if latest.is_symlink() and fpmod.take_ok(latest.resolve()):
                    take = latest.resolve()
                    b.logline(f"{p.scene}: no take for footage {p.fingerprint.value} after recording "
                              f"(the tree changed meanwhile?); using the latest, {take.name}")
        if take is not None:
            takes[p.scene] = take.name
        scenes[p.scene] = {"fingerprint": p.fingerprint.value, "take": take.name if take else None,
                           "recorded": p.record}
    rc = stage("assemble", _assemble_stage(cand, opts, out_dir, takes))
    if rc != 0:
        return fail(f"stage assemble failed (exit {rc})")

    # publish: move the outputs into the build directory
    names = output_files(cand.video.output_name)
    files: dict[str, str] = {}
    for kind, fname in names.items():
        src = out_dir / fname
        if src.is_file():
            shutil.copy2(src, b.dir / f".{fname}.part")
            os.replace(b.dir / f".{fname}.part", b.dir / fname)
            files[kind] = fname
    for need in ("mp4", "vtt", "transcript"):
        if need not in files:
            return fail(f"assembly finished but {names[need]} is missing in {out_dir}")
    if ensure_poster(b.dir, files, beat=cand.video.title_beat):  # never fails the build: no poster, none shown
        files["poster"] = POSTER
    files["log"] = "build.log"
    timeline = _read_json(b.dir / "timeline.json") or {}
    timings["total_s"] = round(time.monotonic() - t_start, 2)
    build = {
        "format": BUILD_FORMAT, "video": cand.id, "title": cand.title, "hash": cand.hash,
        "commit": commit, "pipeline_version": __version__, "started": b.status.get("started"),
        "finished": now_iso(), "timings": timings, "duration_s": timeline.get("duration_s"),
        "warnings": timeline.get("warnings") or [], "files": files, "scenes": scenes,
        "recorded": [sid for sid, sc in scenes.items() if sc["recorded"]],
        "sizes": {k: (b.dir / v).stat().st_size for k, v in files.items() if (b.dir / v).is_file()},
    }
    _write_json(b.dir / "build.json", build)
    files["build"] = "build.json"
    b.logline(f"published {cand.id}/{cand.hash}: {build['duration_s']} s of video in {timings['total_s']:.0f} s; "
              f"recorded {len(build['recorded'])} of {len(scenes)} app scene(s)")
    b.set("done", finished=build["finished"], stage=None, timings=timings, files=files,
          duration_s=build["duration_s"], warnings=build["warnings"], log_tail=None, error=None,
          scenes=scenes, recorded=build["recorded"])
    set_latest(video_dir(pub, cand.id), cand.hash)
    prune_builds(video_dir(pub, cand.id))
    if opts.takes_dir:
        protect = build_takes(pub, cand.id)
        for sid, take in takes.items():
            protect.setdefault(sid, set()).add(take)
        prune_takes(opts.takes_dir, cand.id, protect=protect)
    changed()
    return b


# -- videos at once -----------------------------------------------------------------------

#: Apps whose state an app's seed or scenes change besides its own (seed/README.md). Two
#: videos whose app sets (with these added) overlap never render at the same time.
SHARED_STATE: dict[str, frozenset[str]] = {
    # every Alloy seed run ends and deletes events and what launches left in Player
    # (view copies), Caster (workspaces) and Steamfitter (scenarios); the video launches one
    "alloy": frozenset({"player", "caster", "steamfitter"}),
    # a push (and the seed's removal of one) writes into Player, Gallery and CITE
    "blueprint": frozenset({"player", "gallery", "cite"}),
    # games deploy TopoMojo gamespaces (the gameboard.engine service user)
    "gameboard": frozenset({"topomojo"}),
    # the Player view's Gallery and CITE tabs show those apps' seeded state; its seed stage
    # also ensures the SOC team's VMs (seeding.SEED_ENSURE: player_vms, a Caster run)
    "player": frozenset({"gallery", "cite", "caster"}),
}


def video_apps(video: Video | None) -> frozenset[str]:
    """The apps a video's render reads or changes: its seed apps, its scenes' apps, and
    what those change on the side (SHARED_STATE). Fixture-only videos have none."""
    if video is None:
        return frozenset()
    apps = {a.lower() for a in video.seed} | {s.app.lower() for s in video.scenes if s.app and s.kind == "app"}
    apps.discard("fixture")
    for a in list(apps):
        apps |= SHARED_STATE.get(a, frozenset())
    return frozenset(apps)


def schedule(todo: list[Candidate], jobs: int, work: Callable[[Candidate], Any],
             apps: Callable[[Candidate], frozenset[str]] | None = None,
             stop: Callable[[], bool] | None = None) -> list[Any]:
    """Run `work(c)` for every candidate, up to `jobs` at once, never two whose apps overlap;
    each start takes the first waiting candidate (in `todo` order) that fits. Once `stop()`
    is true no further candidate starts (the running ones finish), and those not started
    get None. Returns the results in `todo` order."""
    apps = apps or (lambda c: video_apps(c.video))
    stop = stop or (lambda: False)
    if jobs <= 1 or len(todo) <= 1:
        out: list[Any] = []
        for c in todo:
            out.append(None if stop() else work(c))
        return out
    results: dict[int, Any] = {}
    waiting = list(range(len(todo)))
    running: dict[int, frozenset[str]] = {}
    cv = threading.Condition()
    errors: list[BaseException] = []

    def run(i: int) -> None:
        try:
            results[i] = work(todo[i])
        except BaseException as e:  # noqa: BLE001 - re-raised in the caller
            errors.append(e)
        finally:
            with cv:
                running.pop(i, None)
                cv.notify_all()

    threads: list[threading.Thread] = []
    with cv:
        while waiting and not errors:
            if stop():
                break
            busy = frozenset().union(*running.values()) if running else frozenset()
            pick = next((i for i in waiting if len(running) < jobs and not (apps(todo[i]) & busy)), None)
            if pick is None:
                cv.wait(timeout=5)  # wakes on a finish, or to look at stop() again
                continue
            waiting.remove(pick)
            running[pick] = apps(todo[pick])
            t = threading.Thread(target=run, args=(pick,), name=f"render-{todo[pick].id}", daemon=True)
            threads.append(t)
            t.start()
    for t in threads:
        t.join()
    if errors:
        raise errors[0]
    return [results.get(i) for i in range(len(todo))]


# -- the index ----------------------------------------------------------------------------


def build_index(root: Path, pub: Path, cands: list[Candidate] | None = None) -> dict[str, Any]:
    """index.json: every video under videos/. A published video whose directory is gone from
    videos/ is left out (its builds stay on disk under `pub`), so the page stops listing it."""
    cands = cands if cands is not None else find_videos(root)
    by_id = {c.id: c for c in cands}
    ids = list(by_id)
    videos = []
    for vid in ids:
        vdir = video_dir(pub, vid)
        c = by_id.get(vid)
        builds = []
        for d in list_builds(vdir):
            st = read_status(d) or {}
            entry = {k: st.get(k) for k in ("hash", "state", "stage", "created", "started", "finished",
                                            "commit", "timings", "duration_s", "error", "warnings")}
            entry["hash"] = d.name
            entry["path"] = f"{vid}/{d.name}/"
            entry["files"] = st.get("files") or {}
            if "log" not in entry["files"] and (d / "build.log").is_file():
                entry["files"]["log"] = "build.log"
            if st.get("state") == "done" and "poster" not in entry["files"] and (d / POSTER).is_file():
                entry["files"]["poster"] = POSTER
            if st.get("state") == "failed":
                entry["log_tail"] = st.get("log_tail") or log_tail(d / "build.log")
            builds.append(entry)
        latest = latest_target(vdir)
        current_hash = c.hash if c else None
        current = next((b for b in builds if b["hash"] == current_hash), None)
        if c and current is None:
            current = {"hash": current_hash, "state": "queued", "path": f"{vid}/{current_hash}/", "files": {}}
        videos.append({
            "id": vid,
            "title": c.title if c else ((next((b for b in builds), {}) or {}).get("title") or vid),
            "in_repo": c is not None,
            "hash": current_hash,
            "state": current["state"] if current else "removed",
            "current": current,
            "latest": next((b for b in builds if b["hash"] == latest), None) if latest else None,
            "builds": builds,
        })
    return {"format": INDEX_FORMAT, "generated": now_iso(), "commit": commit_info(root),
            "pipeline_version": __version__, "videos": videos}


def write_index(root: Path, pub: Path, cands: list[Candidate] | None = None) -> dict[str, Any]:
    """Posters for done builds that lack one, and `index.json` (the list of every video and its
    builds). `write_site` adds the local page."""
    try:  # posters for done builds that have none yet (old builds: no re-render)
        ensure_posters(pub)
    except Exception as e:  # noqa: BLE001: never fail the site over a poster
        print(f"demo-videos: posters skipped: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    index = build_index(root, pub, cands)
    _write_json(pub / "index.json", index)
    return index


def write_site(root: Path, pub: Path, cands: list[Candidate] | None = None) -> dict[str, Any]:
    """`write_index`, then the local page into the same directory (`site.write_page`):
    `<published>/index.html`, to open in a browser (`demo-videos render --site-only` too)."""
    from .site import write_page

    index = write_index(root, pub, cands)
    write_page(root, pub, index)
    return index


@contextmanager
def render_lock(pub: Path) -> Iterator[None]:
    """One render at a time per published directory (a second waits)."""
    pub.mkdir(parents=True, exist_ok=True)
    with (pub / ".render.lock").open("w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("demo-videos render: another render is running; waiting for it", file=sys.stderr, flush=True)
            fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def needs_render(pub: Path, c: Candidate) -> bool:
    st = read_status(build_dir(pub, c.id, c.hash)) or {}
    return st.get("state") != "done"


def _unqueue(bdir: Path, previous: dict[str, Any] | None) -> None:
    """Put back a build's status from before `render` queued it (none: remove the queued
    status, and the directory if nothing else is in it)."""
    if previous is not None:
        _write_json(bdir / "status.json", previous)
        return
    (bdir / "status.json").unlink(missing_ok=True)
    try:
        bdir.rmdir()
    except OSError:
        pass


def parse_apps(value: str | None) -> frozenset[str] | None:
    """`--apps` / $DEMO_VIDEOS_SEED_APPS: comma- or space-separated app names. None stays None
    (every app up); an empty string is the empty set (no app up)."""
    if value is None:
        return None
    return frozenset(a.strip().lower() for a in value.replace(",", " ").split() if a.strip())


def missing_apps(c: Candidate, apps: frozenset[str] | None) -> frozenset[str]:
    """The apps video `c` needs (`video_apps`) that aren't up (none when `apps` is None)."""
    if apps is None:
        return frozenset()
    return video_apps(c.video) - apps


def changed_plan(pub: Path, cands: list[Candidate], apps: frozenset[str] | None = None,
                 ) -> list[tuple[Candidate, str, str]]:
    """What `render --changed` does with each video: (candidate, action, why), action one of
    `render`, `hold` (it needs a render, but an app it needs isn't up) or `skip` (up to date:
    its content hash has a finished build). Reads only status.json."""
    out = []
    for c in cands:
        bdir = build_dir(pub, c.id, c.hash)
        st = (read_status(bdir) or {}).get("state")
        if not needs_render(pub, c):
            out.append((c, "skip", f"up to date: build {c.hash} is done"))
            continue
        why = f"build {c.hash} is {st}" if st else f"no build of {c.hash} yet"
        down = missing_apps(c, apps)
        if down:
            out.append((c, "hold", f"{why}, but needs app(s) not up: {', '.join(sorted(down))}"))
        else:
            out.append((c, "render", why))
    return out


def dry_run(root: Path, *, video: str | list[str] | None = None, changed: bool = False,
            opts: RenderOptions | None = None) -> int:
    """`render --dry-run`: print the plan of `render` (per video, and per app scene whether
    a take is reused), change nothing."""
    opts = opts or RenderOptions()
    pub = published_dir(root)
    wanted = [video] if isinstance(video, str) else list(video or [])
    cands = [c for c in find_videos(root) if not wanted or c.id in wanted]
    if wanted:
        plan = [(c, "render", "named with --video") for c in cands]
    else:
        plan = changed_plan(pub, cands, opts.apps)
    tr = takes_root(root, opts)
    apps = "every app" if opts.apps is None else (", ".join(sorted(opts.apps)) or "none")
    print(f"demo-videos render --dry-run: {len(cands)} video(s), published {pub}, takes {tr}, apps up: {apps}")
    for c, action, why in plan:
        print(f"  {c.id} {c.hash}: {action}: {why}")
        if action == "render" and c.video is not None:
            scenes = plan_scenes(tr, c.fps, rerecord=opts.rerecord)
            n = sum(p.record for p in scenes)
            print(f"    {len(scenes) - n} of {len(scenes)} app scene(s) reuse a take, {n} to record")
    counts = {a: sum(1 for _, x, _ in plan if x == a) for a in ("render", "hold", "skip")}
    print(f"demo-videos render --dry-run: {counts['render']} to render, {counts['hold']} held "
          f"(apps not up), {counts['skip']} up to date")
    return 0


def render(root: Path, *, video: str | list[str] | None = None, changed: bool = False,
           opts: RenderOptions | None = None) -> tuple[int, list[Build]]:
    """Render `video` (an id or a list of ids), or every video that needs it (`changed`),
    up to `opts.jobs` at once. Returns (exit code, builds)."""
    opts = opts or RenderOptions()
    pub = published_dir(root)
    commit = commit_info(root)
    wanted = [video] if isinstance(video, str) else list(video or [])
    with render_lock(pub):
        cands = [c for c in find_videos(root) if not wanted or c.id in wanted]
        missing = [v for v in wanted if v not in {c.id for c in cands}]
        if missing:
            print(f"demo-videos render: no video {', '.join(map(repr, missing))} under {paths.videos_dir(root)}",
                  file=sys.stderr)
            return 2, []
        tr = takes_root(root, opts)
        manifest = fpmod.read_manifest()
        for c in cands:  # the published takes the repo's manifest vouches for (FORMATS.md 11)
            if c.video is not None:
                linked = fpmod.bootstrap(tr, c.video, c.fps, manifest)
                if linked:
                    print(f"demo-videos render: {c.id}: {len(linked)} published take(s) kept for their "
                          f"fingerprints (pipeline/published-takes.json): {', '.join(linked)}", flush=True)
        held: list[tuple[Candidate, str]] = []
        if wanted:
            todo = cands
        else:
            todo = []
            for c, action, why in changed_plan(pub, cands, opts.apps):
                if action == "render":
                    todo.append(c)
                elif action == "hold":
                    held.append((c, why))
        before = {c.id: read_status(build_dir(pub, c.id, c.hash)) for c in todo}
        site_lock = threading.Lock()

        def site() -> None:
            with site_lock:
                write_site(root, pub, find_videos(root) if wanted else cands)

        opts.on_change = site
        for c in todo:
            b = Build(pub, c, commit)
            b.set("queued", queued=now_iso(), stage=None, error=None, log_tail=None)
        site()
        held_ids = {c.id for c, _ in held}
        skipped = [c.id for c in cands if c not in todo and c.id not in held_ids]
        print(f"demo-videos render: {len(todo)} video(s) to render"
              + (f", up to {opts.jobs} at once" if opts.jobs > 1 and len(todo) > 1 else "")
              + (f": {', '.join(c.id + '@' + c.hash for c in todo)}" if todo else "")
              + (f"; up to date: {', '.join(skipped)}" if skipped else ""), flush=True)
        for c, why in held:
            print(f"demo-videos render: {c.id} held: {why} (apps up: {', '.join(sorted(opts.apps or ())) or 'none'}); "
                  "it renders in a mode that runs them", flush=True)

        def one(c: Candidate) -> Build:
            print(f"demo-videos render: {c.id} {c.hash}: rendering (log {build_dir(pub, c.id, c.hash) / 'build.log'})",
                  flush=True)
            b = render_one(root, pub, c, commit, opts)
            st = b.status
            extra = (f"{st.get('duration_s')} s of video in {st['timings'].get('total_s', 0):.0f} s"
                     if st["state"] == "done" else st.get("error"))
            print(f"demo-videos render: {c.id} {c.hash}: {st['state']}: {extra}", flush=True)
            if st["state"] == "failed" and st.get("log_tail"):
                print("  " + "\n  ".join(st["log_tail"].splitlines()[-15:]), file=sys.stderr, flush=True)
            return b

        stop_file = opts.stop_file

        def stop() -> bool:
            return stop_file is not None and stop_file.exists()

        t0 = time.monotonic()
        results = schedule(todo, opts.jobs, one, stop=stop)
        for attempt in range(opts.retry_seed_failures if not wanted else 0):
            again = [i for i, b in enumerate(results)
                     if b is not None and b.status.get("state") == "failed" and b.status.get("stage") == "seed"]
            if not again or stop():
                break
            print(f"demo-videos render: {len(again)} video(s) failed at stage seed; rendering them again "
                  f"(retry {attempt + 1}): {', '.join(todo[i].id for i in again)}", flush=True)
            for i in again:
                Build(pub, todo[i], commit).set("queued", queued=now_iso(), stage=None, error=None)
            site()
            redo = schedule([todo[i] for i in again], opts.jobs, one, stop=stop)
            for i, b in zip(again, redo):
                if b is not None:
                    results[i] = b
                else:  # stopped before it started: it stays failed, the next render retries it
                    _write_json(results[i].dir / "status.json", results[i].status)
        builds: list[Build] = [b for b in results if b is not None]
        if len(todo) > 1:
            print(f"demo-videos render: {len(builds)} video(s) in {time.monotonic() - t0:.0f} s", flush=True)
        left = [c for c, b in zip(todo, results) if b is None]
        if left:
            for c in left:  # back to how they were before this run queued them
                _unqueue(build_dir(pub, c.id, c.hash), before.get(c.id))
            print(f"demo-videos render: {stop_file} exists, so {len(left)} video(s) not started: "
                  + ", ".join(c.id for c in left), flush=True)
        site()
        write_takes_manifest(pub, cands)
    failed = [b for b in builds if b.status.get("state") != "done"]
    return (1 if failed else 0), builds


def takes_manifest(pub: Path, cands: list[Candidate]) -> dict[str, Any]:
    """The published-takes manifest (FORMATS.md section 11): per video, its `latest` build and
    each app scene's footage fingerprint and take, from that build's build.json."""
    videos: dict[str, Any] = {}
    for c in cands:
        latest = latest_target(video_dir(pub, c.id))
        bj = _read_json(build_dir(pub, c.id, latest) / "build.json") if latest else None
        scenes = (bj or {}).get("scenes") or {}
        if not scenes:
            continue
        videos[c.id] = {"build": latest, "commit": ((bj or {}).get("commit") or {}).get("sha"),
                        "scenes": {sid: {"fingerprint": sc.get("fingerprint"), "take": sc.get("take")}
                                   for sid, sc in scenes.items() if sc.get("fingerprint") and sc.get("take")}}
    return {"format": fpmod.MANIFEST_FORMAT, "videos": videos}


def write_takes_manifest(pub: Path, cands: list[Candidate]) -> None:
    """`<published>/takes.json`: the live manifest (served with the builds)."""
    try:
        _write_json(pub / "takes.json", {**takes_manifest(pub, cands), "generated": now_iso()})
    except OSError as e:
        print(f"demo-videos render: takes.json not written: {e}", file=sys.stderr, flush=True)
