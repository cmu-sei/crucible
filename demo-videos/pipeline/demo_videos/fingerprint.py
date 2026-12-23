"""Per-scene footage fingerprints, and the takes they address (pipeline/FORMATS.md section 11).

A scene's **footage fingerprint** hashes everything that can change what its take shows:

- `pipeline/*`: the pipeline version, `FOOTAGE_FORMAT`, `pipeline/uv.lock` (Playwright, so
  Chromium) and the source of the modules that drive a recording (`RECORDER_MODULES`);
- `scene/entry`: the scene's video.yaml entry minus what only narrates or assembles it (beat
  `text`, `hold_min_s`, `timelapse`, `template`, `vars`, `allow`; the scene's `title` and
  `budget_s`). Beat ids and `cut` stay: they mark and end the footage;
- `scene/script` and `helpers/...`: the scene script, the `_*` helper files next to it, and the
  scripts its `REUSES` names (and their helpers);
- `video/assets/...`, `video/edits/<scene>.json`: files a take uploads or copies;
- `shared/app-css/<app>.css`, `fixtures/...`: camera CSS and fixture pages it loads;
- `seed/...`: the seed framework and the seed module of every app the video seeds or records
  (`render.video_apps`, so `SHARED_STATE` included);
- `stack/common`, `stack/<app>`: the Crucible stack (`deploy/crucible/`) as the scene's apps
  see it: image tags, settings and config, without `resources` (sizing never changes pixels);
  for an app deployed elsewhere (`EXTRA_STACKS`: GraySpace, `deploy/grayspace/`, with its
  stack config fragment), its directory, only in that app's scenes;
- `app/<Repo>`: the release pin (`<tag>@<commit>`, `releases.yaml`) of every repository behind
  the scene's apps (`scene_apps`), and `app/<app>` = `unpinned` for an app with no entry, so a
  new release re-records exactly the scenes that show it (FORMATS.md section 12);
- `state/after`: the `after:` calls of the earlier app scenes of the video, in order (the
  only state a scene inherits: docs/video-authoring.md section 3, every `setup()` makes the
  rest of its own starting state).

Narration text, pronunciations, voices and slides are not in it: they re-voice and
re-assemble, never re-record. When unsure, an input goes in: a needless re-record costs
minutes, a stale take mixes old and new screens.

Takes are addressed by fingerprint: `<takes>/<video>/<scene>/by-fingerprint/<fp>` is a
symlink to the take recorded for it, and the take's `fingerprint.json` lists the inputs.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import __version__, paths
from .manifest import FIXTURE_PREFIX, Scene, Video, reused_scenes_dir, scan_script

#: Bump when the recorder changes footage in a way the inputs below don't capture.
FOOTAGE_FORMAT = 1
FP_LEN = 20
BY_FP = "by-fingerprint"
FP_FILE = "fingerprint.json"

#: Pipeline modules whose code shapes a take: recording, the browser, capture, the scene API,
#: sign-in, seed helpers and the stack config. A change to any re-records every scene.
RECORDER_MODULES = ("recorder.py", "scene_api.py", "browser.py", "capture.py", "cursor.py", "display.py",
                    "xdo.py", "login.py", "events.py", "seeding.py", "stack.py")

#: The apps of deploy/crucible, as video.yaml and seed/ name them; an image or settings file
#: whose name contains one belongs to it (`vm`, `console`: Player's VM parts).
STACK_APPS = ("alloy", "blueprint", "caster", "cite", "gallery", "gameboard", "ghosts", "player",
              "steamfitter", "topomojo")
STACK_ALIASES = {"vm": "player", "console": "player"}
#: deploy/crucible files that never reach a recording (docs, checks, the old Postgres).
STACK_SKIP = ("README.md", "check_stack.py", "generate.py", "make-secrets.sh", "postgres.yaml", "postgres/")
#: Apps deployed outside deploy/crucible/, each with a stack config fragment
#: (demo_videos/stackmerge.py): a scene of the app hashes its directory as `stack/<app>`, and
#: no other scene does, so adding one changes no existing fingerprint.
EXTRA_STACKS = {"grayspace": "deploy/grayspace"}
#: Files there that never reach a recording (docs, checks, the chart's render inputs, secrets).
EXTRA_STACK_SKIP = ("README.md", "check_grayspace.py", "render.sh", "make-secrets.sh", "values.yaml")
WORKLOAD_KINDS = ("Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob")
#: Init containers named so only wait for a dependency (Postgres, Keycloak) to answer: they
#: never change what an app shows, so a fix to one doesn't re-record anything.
WAIT_PREFIX = "wait-for-"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canon(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()


def _files(d: Path) -> list[Path]:
    if d.is_file():
        return [d]
    if not d.is_dir():
        return []
    return [p for p in sorted(d.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc")
            and not any(part.startswith(".") for part in p.relative_to(d).parts)]


@dataclass
class Fingerprint:
    """A scene's footage fingerprint and its inputs (label -> sha256)."""

    video: str
    scene: str
    value: str
    inputs: dict[str, str] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {"format": FOOTAGE_FORMAT, "video": self.video, "scene": self.scene,
                "fingerprint": self.value, "inputs": self.inputs}


def changed_inputs(old: dict[str, str] | None, new: dict[str, str]) -> list[str]:
    """Labels whose digest differs between two input maps (added or removed ones too)."""
    old = old or {}
    return sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))


# -- the stack ----------------------------------------------------------------------------


def _strip_resources(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_resources(v) for k, v in obj.items() if k != "resources"}
    if isinstance(obj, list):
        return [_strip_resources(v) for v in obj]
    return obj


def _app_of(name: str) -> str | None:
    n = name.lower()
    for app in STACK_APPS:
        if app in n:
            return app
    base = re.split(r"[/:]", n)
    for part in base:
        head = part.split("-")[0]
        if head in STACK_ALIASES:
            return STACK_ALIASES[head]
    return None


def stack_digests(root: Path) -> dict[str, str]:
    """`common` and one digest per app of deploy/crucible/ (none if it's missing)."""
    d = root / "deploy" / "crucible"
    if not d.is_dir():
        return {}
    parts: dict[str, list[tuple[str, Any]]] = {}

    def add(app: str | None, label: str, value: Any) -> None:
        parts.setdefault(app or "common", []).append((label, value))

    for p in _files(d):
        rel = p.relative_to(d).as_posix()
        if any(rel == s or (s.endswith("/") and rel.startswith(s)) for s in STACK_SKIP):
            continue
        if p.suffix in (".yaml", ".yml") and "/" not in rel and rel != "kustomization.yaml":
            try:
                docs = [x for x in yaml.safe_load_all(p.read_text(encoding="utf-8")) if isinstance(x, dict)]
            except yaml.YAMLError:
                add(None, rel, _sha(p.read_bytes()))
                continue
            for i, doc in enumerate(docs):
                kind = str(doc.get("kind"))
                name = str((doc.get("metadata") or {}).get("name") or "")
                label = f"{rel}#{i}:{kind}/{name}"
                tpl = (((doc.get("spec") or {}).get("jobTemplate") or {}).get("spec") or doc.get("spec") or {})
                pod = ((tpl.get("template") or {}).get("spec")) if isinstance(tpl, dict) else None
                if kind in WORKLOAD_KINDS and isinstance(pod, dict):
                    apps = set()
                    for key in ("initContainers", "containers"):
                        for c in pod.get(key) or []:
                            if key == "initContainers" and str(c.get("name") or "").startswith(WAIT_PREFIX):
                                continue
                            app = _app_of(str(c.get("image") or "")) or _app_of(str(c.get("name") or ""))
                            add(app, f"{label}:{key}/{c.get('name')}", _strip_resources(c))
                            if app:
                                apps.add(app)
                    rest = {k: v for k, v in pod.items() if k not in ("initContainers", "containers")}
                    for app in sorted(apps) or [None]:
                        add(app, f"{label}:pod", _strip_resources(rest))
                else:
                    add(_app_of(name), label, _strip_resources(doc))
        else:
            add(_app_of(p.stem) if rel.startswith("web/settings/") or rel.split("/")[0] in STACK_APPS else None,
                rel, _sha(p.read_bytes()))
    return {app: _sha(_canon(sorted(items, key=lambda x: x[0]))) for app, items in sorted(parts.items())}


def extra_stack_digest(root: Path, app: str) -> str | None:
    """One digest of an EXTRA_STACKS app's directory (None if it's missing): its manifests
    and kustomize patches without `resources`, every other file by its bytes."""
    d = root / EXTRA_STACKS[app]
    if not d.is_dir():
        return None
    items: list[tuple[str, Any]] = []
    for p in _files(d):
        rel = p.relative_to(d).as_posix()
        if rel in EXTRA_STACK_SKIP:
            continue
        if p.suffix in (".yaml", ".yml"):
            try:
                docs = list(yaml.safe_load_all(p.read_text(encoding="utf-8")))
            except yaml.YAMLError:
                items.append((rel, _sha(p.read_bytes())))
                continue
            for i, doc in enumerate(docs):
                if isinstance(doc, dict) and isinstance(doc.get("patches"), list):
                    doc = dict(doc)
                    doc["patches"] = [_parsed_patch(x) for x in doc["patches"]]
                items.append((f"{rel}#{i}", _strip_resources(doc)))
        else:
            items.append((rel, _sha(p.read_bytes())))
    return _sha(_canon(sorted(items, key=lambda x: x[0])))


def _parsed_patch(patch: Any) -> Any:
    """A kustomize patch with its inline `patch:` string parsed, so `resources` drop out."""
    if isinstance(patch, dict) and isinstance(patch.get("patch"), str):
        try:
            return {**patch, "patch": list(yaml.safe_load_all(patch["patch"]))}
        except yaml.YAMLError:
            return patch
    return patch


# -- a scene's inputs ---------------------------------------------------------------------


def footage_entry(scene: Scene) -> dict[str, Any]:
    """The part of a scene's video.yaml entry that can change its footage."""
    return {
        "id": scene.id, "kind": scene.kind, "app": scene.app, "start_url": scene.start_url,
        "script": scene.script, "login": scene.login, "expect": scene.expect, "lane": scene.lane,
        "before": [[c.app, c.call, c.args] for c in scene.before],
        "after": [[c.app, c.call, c.args] for c in scene.after],
        "beats": [[b.id, b.cut] for b in scene.beats],
    }


def _script_files(root: Path, video: Video, scene: Scene) -> list[tuple[str, Path]]:
    """The scene script, the `_*` helpers next to it, and REUSES scripts with their helpers."""
    script = video.script_path(scene)
    if script is None:
        return []
    out: list[tuple[str, Path]] = [("scene/script", script)]
    vids = paths.videos_dir(root)
    dirs: list[Path] = [script.parent]
    try:
        info = scan_script(script.read_text(encoding="utf-8"), str(script))
        reuses = info.reuses or []
    except (OSError, SyntaxError, ValueError):
        reuses = []
    for ref in sorted(set(reuses)):
        p = vids / ref
        out.append((f"reuses/{ref}", p))
        dirs.append(p.parent)
    seen: set[Path] = set()
    for d in dirs:
        if d in seen:
            continue
        seen.add(d)
        try:
            label = d.resolve().relative_to(vids.resolve()).as_posix()
        except (OSError, ValueError):
            label = d.name
        for p in _files(d):
            if p.parent == d and p.name.startswith("_"):
                out.append((f"helpers/{label}/{p.name}", p))
    return out


def _seed_apps(video: Video) -> list[str]:
    from .render import video_apps

    return sorted(set(video.seed) | set(video_apps(video)))


def _seed_files(root: Path, apps: list[str]) -> list[tuple[str, Path]]:
    from .seeding import hash_files, seed_dir

    # dot files (a .terraform/ a run leaves, editor files) never shape a take
    out = [(lbl, p) for lbl, p in hash_files(root, apps) if not any(x.startswith(".") for x in lbl.split("/"))]
    d = seed_dir(root)
    for app in apps:
        for p in sorted(d.glob(f"{app}_*.py")) if d.is_dir() else []:
            out.append((f"seed/{p.name}", p))
    return out


def scene_apps(scene: Scene) -> set[str]:
    """The stack apps a scene's take reads: its app, what that app shares (SHARED_STATE) and
    its before/after call apps."""
    from .render import SHARED_STATE

    apps = {a.lower() for a in [scene.app or ""] + [c.app for c in scene.before + scene.after] if a}
    for a in list(apps):
        apps |= SHARED_STATE.get(a, frozenset())
    apps.discard("fixture")
    return apps


def release_apps(scene: Scene) -> set[str]:
    """The apps whose release pins a scene's take shows: `scene_apps`, or none for a scene on
    a fixture page (it shows no stack app)."""
    if scene.start_url and scene.start_url.startswith(FIXTURE_PREFIX):
        return set()
    return scene_apps(scene)


class Fingerprinter:
    """Computes footage fingerprints for one tree (the stack and pipeline digests once)."""

    def __init__(self, root: Path, version: str = __version__):
        self.root = root
        self.version = version
        self._stack: dict[str, str] | None = None
        self._pipeline: dict[str, str] | None = None
        self._pins = None
        self._files: dict[Path, str] = {}

    def file(self, p: Path) -> str:
        if p not in self._files:
            try:
                self._files[p] = _sha(p.read_bytes())
            except OSError:
                self._files[p] = "missing"
        return self._files[p]

    def stack(self) -> dict[str, str]:
        if self._stack is None:
            self._stack = stack_digests(self.root)
            for app in EXTRA_STACKS:
                digest = extra_stack_digest(self.root, app)
                if digest is not None:
                    self._stack[app] = digest
        return self._stack

    def pins(self):
        """The release pins (releases.yaml; none in a tree without one)."""
        if self._pins is None:
            from .releases import load_pins

            self._pins = load_pins(self.root)
        return self._pins

    def pipeline(self) -> dict[str, str]:
        if self._pipeline is None:
            pkg = paths.PACKAGE_DIR
            out = {"pipeline/version": _sha(f"{self.version}|{FOOTAGE_FORMAT}".encode())}
            lock = pkg.parent / "uv.lock"
            if lock.is_file():
                out["pipeline/uv.lock"] = self.file(lock)
            for m in RECORDER_MODULES:
                if (pkg / m).is_file():
                    out[f"pipeline/{m}"] = self.file(pkg / m)
            self._pipeline = out
        return self._pipeline

    def inputs(self, video: Video, scene: Scene) -> dict[str, str]:
        root = self.root
        inp: dict[str, str] = dict(self.pipeline())
        inp["scene/id"] = _sha(f"{video.id}/{scene.id}".encode())
        inp["scene/entry"] = _sha(_canon(footage_entry(scene)))
        for label, p in _script_files(root, video, scene):
            inp[label] = self.file(p)
        for p in _files(video.directory / "assets"):
            inp[f"video/assets/{p.relative_to(video.directory / 'assets').as_posix()}"] = self.file(p)
        edits = video.directory / "edits" / f"{scene.id}.json"
        if edits.is_file():
            inp[f"video/edits/{scene.id}.json"] = self.file(edits)
        if scene.app:
            for name in sorted({scene.app, scene.app.lower()}):
                css = paths.shared_dir(root) / "app-css" / f"{name}.css"
                if css.is_file():
                    inp[f"shared/app-css/{name}.css"] = self.file(css)
        if scene.start_url and scene.start_url.startswith(FIXTURE_PREFIX):
            fx = paths.fixtures_dir()
            d = scene.start_url[len(FIXTURE_PREFIX):].lstrip("/").split("/")[0]
            for p in _files(fx / d):
                inp[f"fixtures/{p.relative_to(fx).as_posix()}"] = self.file(p)
        seed_apps = _seed_apps(video)
        if seed_apps:
            for label, p in _seed_files(root, seed_apps):
                inp[label] = self.file(p)
        if scene.start_url and release_apps(scene):
            pins = self.pins()
            for app in sorted(release_apps(scene)):
                if app not in pins.apps:
                    inp[f"app/{app}"] = "unpinned"
            for pin in pins.repos_for(release_apps(scene)):
                inp[f"app/{pin.repo}"] = f"{pin.tag}@{pin.commit}"
        stack = self.stack()
        if stack and scene.start_url and not scene.start_url.startswith(FIXTURE_PREFIX):
            inp["stack/common"] = stack.get("common", "none")
            for app in sorted(scene_apps(scene)):
                inp[f"stack/{app}"] = stack.get(app, "none")
        earlier = []
        for s in video.scenes:
            if s.id == scene.id:
                break
            if s.kind == "app" and s.after:
                earlier.append([s.id, [[c.app, c.call, c.args] for c in s.after]])
        if earlier:
            inp["state/after"] = _sha(_canon(earlier))
        return inp

    def scene(self, video: Video, scene: Scene) -> Fingerprint:
        inp = self.inputs(video, scene)
        # "walkthrough-footage": a fixed domain string from before the rename to demo-videos.
        # Changing it re-fingerprints every take (relink them with `link_take`).
        h = hashlib.sha256(f"walkthrough-footage|{FOOTAGE_FORMAT}\n".encode())
        for label in sorted(inp):
            h.update(f"{label}\0{inp[label]}\n".encode())
        return Fingerprint(video.id, scene.id, h.hexdigest()[:FP_LEN], inp)

    def video(self, video: Video) -> dict[str, Fingerprint]:
        """Scene id -> fingerprint, for every app scene, in order."""
        return {s.id: self.scene(video, s) for s in video.scenes if s.kind == "app"}


def fingerprints(root: Path, video: Video) -> dict[str, Fingerprint]:
    return Fingerprinter(root).video(video)


# -- takes by fingerprint -----------------------------------------------------------------


def scene_dir(takes_root: Path, video_id: str, scene_id: str) -> Path:
    return Path(takes_root) / video_id / scene_id


def take_ok(take_dir: Path) -> bool:
    """A usable take: meta.json says ok, not a dry run, and the clip is there."""
    try:
        meta = json.loads((take_dir / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool(meta.get("ok")) and not meta.get("dry_run") and (take_dir / "clip.mkv").is_file()


def find_take(takes_root: Path, video_id: str, scene_id: str, fp: str) -> Path | None:
    """The take recorded for fingerprint `fp`, if it's still there and usable."""
    link = scene_dir(takes_root, video_id, scene_id) / BY_FP / fp
    if not link.is_symlink() and not link.exists():
        return None
    target = link.resolve()
    return target if target.is_dir() and take_ok(target) else None


def link_take(take_dir: Path, fp: Fingerprint, how: str) -> None:
    """Address `take_dir` by `fp` (a relative symlink) and write its fingerprint.json."""
    take_dir = Path(take_dir)
    sdir = take_dir.parent
    d = sdir / BY_FP
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{fp.value}.{os.getpid()}"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(f"../{take_dir.name}")
    os.replace(tmp, d / fp.value)
    doc = {**fp.to_json(), "take": take_dir.name, "how": how}
    path = take_dir / FP_FILE
    part = take_dir / f".{FP_FILE}.{os.getpid()}"
    part.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(part, path)


def read_fingerprint(take_dir: Path) -> dict[str, Any] | None:
    try:
        return json.loads((Path(take_dir) / FP_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def unlink_missing(takes_root: Path, video_id: str) -> int:
    """Remove `by-fingerprint` links whose take is gone (after pruning)."""
    n = 0
    vdir = Path(takes_root) / video_id
    if not vdir.is_dir():
        return 0
    for d in vdir.glob(f"*/{BY_FP}"):
        for link in d.iterdir():
            if link.is_symlink() and not link.resolve().is_dir():
                link.unlink()
                n += 1
    return n


# -- the decision -------------------------------------------------------------------------


@dataclass
class ScenePlan:
    scene: str
    fingerprint: Fingerprint
    take: Path | None  # the take to reuse, or None: record

    @property
    def record(self) -> bool:
        return self.take is None


def plan_scenes(takes_root: Path | None, fps: dict[str, Fingerprint], *, rerecord: bool | list[str] = False,
                ) -> list[ScenePlan]:
    """For every app scene: reuse the take of its fingerprint, or record it. `rerecord`: True
    records every scene, a list records those scenes whatever their takes."""
    out = []
    for sid, fp in fps.items():
        force = rerecord is True or (isinstance(rerecord, list) and sid in rerecord)
        take = None if (force or takes_root is None) else find_take(takes_root, fp.video, sid, fp.value)
        out.append(ScenePlan(sid, fp, take))
    return out


# -- the published-takes manifest (bootstrap) ---------------------------------------------

#: The repo's snapshot of the published scenes: (video, scene) -> fingerprint and take id.
MANIFEST = paths.PACKAGE_DIR.parent / "published-takes.json"
MANIFEST_FORMAT = 1


def read_manifest(path: Path | None = None) -> dict[str, Any]:
    try:
        data = json.loads(Path(path or MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"format": MANIFEST_FORMAT, "videos": {}}
    return data if isinstance(data, dict) else {"format": MANIFEST_FORMAT, "videos": {}}


def bootstrap(takes_root: Path, video: Video, fps: dict[str, Fingerprint], manifest: dict[str, Any]) -> list[str]:
    """Link the manifest's takes of `video` whose fingerprint is the scene's current one and
    that have no take for it yet. Returns the scene ids linked. A scene whose inputs changed
    since the manifest was written has another fingerprint, so it is recorded again."""
    linked = []
    scenes = ((manifest.get("videos") or {}).get(video.id) or {}).get("scenes") or {}
    for sid, fp in fps.items():
        ent = scenes.get(sid) or {}
        if ent.get("fingerprint") != fp.value or not ent.get("take"):
            continue
        if find_take(takes_root, video.id, sid, fp.value) is not None:
            continue
        take = scene_dir(takes_root, video.id, sid) / str(ent["take"])
        if take.is_dir() and take_ok(take):
            link_take(take, fp, "bootstrap")
            linked.append(sid)
    return linked
