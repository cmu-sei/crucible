"""The bridge to the repo's `seed/` package: `demo-videos seed`, and seed access for scenes.

The seed data lives at the repo root (`seed/<app>.py`, see seed/README.md), next to
`videos/`, so this module puts the repo root on `sys.path` and imports it from there.

    demo-videos seed                       # every app with a seed module
    demo-videos seed --app gallery --reset # delete gallery's seeded objects, then seed again

In a scene script's setup():

    from demo_videos import seeding
    def setup(demo, vars):
        gallery = seeding.app(vars["stack"], "gallery")   # an AppSeed, signed in as admin
        seeding.module("gallery").set_move(gallery)        # or seeding.reset(vars["stack"], "gallery")
        demo.page.reload()
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

from . import paths

RESULT_FORMAT = 1


#: Seed order: an app's seed links objects of these apps (looked up by name or deleted by
#: name), so in a video's `seed:` list it comes after them. Only pairs where both apps are
#: listed count: `[alloy]` alone is fine. `demo-videos validate` warns (rule `seed-order`, an
#: error under --strict); `demo-videos render` seeds in list order, and `demo-videos seed`
#: with no `--app` seeds every app in `seed_order()`.
#: - alloy links Steamfitter's scenario template by name (a Steamfitter reset gives it a new
#:   id), Player's view template and Caster's directory;
#: - gameboard's challenge spec points to TopoMojo's workspace (re-imported on reset);
#: - blueprint's pull deletes its pushed objects in Player, Gallery and CITE by name.
SEED_AFTER: dict[str, tuple[str, ...]] = {
    "alloy": ("player", "caster", "steamfitter"),
    "gameboard": ("topomojo",),
    "blueprint": ("player", "gallery", "cite"),
}


def order_problems(apps: list[str]) -> list[tuple[int, str, str]]:
    """(index, app, the app it must follow) for each app listed before one it links to."""
    out = []
    for i, app in enumerate(apps):
        for first in SEED_AFTER.get(app, ()):
            if first in apps[i + 1:]:
                out.append((i, app, first))
    return out


def seed_order(apps: list[str]) -> list[str]:
    """`apps` (duplicates dropped) with each app after the listed apps it links to
    (SEED_AFTER), and otherwise in the given order: at each step, the first app left whose
    SEED_AFTER apps have all run."""
    left = list(dict.fromkeys(apps))
    out: list[str] = []
    while left:
        ready = next((a for a in left if all(b in out or b not in left for b in SEED_AFTER.get(a, ()))),
                     left[0])  # a cycle (none today): keep the given order
        out.append(ready)
        left.remove(ready)
    return out


def seed_dir(root: Path) -> Path:
    return root / "seed"


def package(root: Path | None = None) -> ModuleType:
    """The `seed` package of the repo at `root` (default: paths.find_root())."""
    root = (root or paths.find_root()).resolve()
    if not (seed_dir(root) / "__init__.py").is_file():
        raise ImportError(f"no seed package at {seed_dir(root)}")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import seed  # noqa: PLC0415

    if Path(seed.__file__).resolve().parent != seed_dir(root):
        raise ImportError(f"'seed' was imported from {seed.__file__}, not {seed_dir(root)}")
    return seed


def available(root: Path) -> list[str]:
    """Apps with a seed module, without importing anything (for the validator)."""
    d = seed_dir(root)
    if not (d / "__init__.py").is_file():
        return []
    return sorted(p.stem for p in d.glob("*.py") if p.stem not in {"__init__", "core", "ids"}
                  and not p.stem.startswith("_"))


def hash_files(root: Path, apps: list[str]) -> list[tuple[str, Path]]:
    """(label, path) of the seed files a video with `seed: apps` depends on: the framework
    files and each app's module (plus its `seed/<app>/` data directory, if any)."""
    d = seed_dir(root)
    if not apps or not d.is_dir():
        return []
    out: list[tuple[str, Path]] = []
    for name in ("__init__.py", "core.py", "ids.py"):
        if (d / name).is_file():
            out.append((f"seed/{name}", d / name))
    for app in sorted(set(apps)):
        f = d / f"{app}.py"
        if f.is_file():
            out.append((f"seed/{app}.py", f))
        sub = d / app
        if sub.is_dir():
            for p in sorted(sub.rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc"):
                    out.append((f"seed/{p.relative_to(d).as_posix()}", p))
    return out


def module(app: str, root: Path | None = None) -> ModuleType:
    return package(root).module(app)


def app(stack: Any, app_name: str, log: Callable[[str], None] = print, root: Path | None = None):
    """An `AppSeed` for one app, signed in as admin (for scene setup helpers)."""
    return package(root).Session(stack, log=log).app(app_name)


def reset(stack: Any, app_name: str, log: Callable[[str], None] = print, root: Path | None = None):
    """Delete and recreate one app's seeded objects. Raises if it fails."""
    res = package(root).Session(stack, log=log).seed(app_name, reset=True)
    if not res.ok:
        raise RuntimeError(f"seed {app_name} --reset failed: {res.error}")
    return res


def not_in_stack(root: Path, stack: Any, apps: list[str] | None) -> dict[str, str]:
    """{app: why} for each of `apps` (default: every app with a seed module) whose API the
    stack config can't give: no seed module, or no entry for its stack app."""
    pkg = package(root)
    out: dict[str, str] = {}
    for name in (list(dict.fromkeys(apps)) if apps else pkg.available()):
        try:
            pkg.api_url(stack, getattr(pkg.module(name), "STACK_APP", name))
        except Exception as e:  # noqa: BLE001 - a SeedError
            out[name] = str(e)
    return out


def not_ready(root: Path, stack: Any, apps: list[str] | None, transport: Any = None) -> list[str]:
    """Why the stack can't be seeded yet: one line per app that isn't answering. Empty when
    every app can be signed in to (a Keycloak token for its client) and its API answers
    with a status below 500. An app the stack config doesn't have (`not_in_stack`) is
    skipped: no wait brings it, and its seed fails and says why. Never raises."""
    pkg = package(root)
    transport = transport or pkg.urllib_transport
    tokens = pkg.Tokens(stack, transport)
    out: list[str] = []
    for name in (list(dict.fromkeys(apps)) if apps else pkg.available()):
        try:
            mod = pkg.module(name)
            url = pkg.api_url(stack, getattr(mod, "STACK_APP", name))
        except Exception:  # noqa: BLE001 - not in the stack config: nothing to wait for
            continue
        try:
            client, scope = pkg.client_scope(stack, name, mod)  # the stack config may rename them
            token = None if client is None else tokens.get(client, scope)
        except Exception as e:  # noqa: BLE001 - connection refused, 404 realm, 503, ...
            out.append(f"{name}: no token yet ({type(e).__name__}: {str(e)[:120]})")
            continue
        try:
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            status, _ = transport("GET", url + "/", headers, None)
        except Exception as e:  # noqa: BLE001
            out.append(f"{name}: API {url} not answering ({type(e).__name__}: {str(e)[:120]})")
            continue
        if status >= 500:
            out.append(f"{name}: API {url} answers HTTP {status}")
    return out


def wait_ready(root: Path, stack: Any, apps: list[str] | None, timeout_s: float,
               log: Callable[[str], None] = print, transport: Any = None, interval_s: float = 5.0,
               clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> bool:
    """Wait up to `timeout_s` for `not_ready()` to be empty, so a seed right after the stack
    (Keycloak and the apps) restarted doesn't run against a stack that isn't up yet
    (connection refused). True when ready. An app the stack config doesn't have is logged
    once, and not waited for."""
    for name, why in not_in_stack(root, stack, apps).items():
        log(f"demo-videos seed: not waiting for {name}: {why}")
    deadline = clock() + timeout_s
    last: list[str] = []
    while True:
        waiting = not_ready(root, stack, apps, transport)
        if not waiting:
            return True
        if waiting != last:
            for line in waiting:
                log(f"demo-videos seed: waiting for the stack: {line}")
            last = waiting
        if clock() >= deadline:
            log(f"demo-videos seed: the stack is still not ready after {timeout_s:.0f} s; seeding anyway")
            return False
        sleep(min(interval_s, max(0.0, deadline - clock())))


def run(root: Path, stack: Any, apps: list[str] | None, reset: bool = False,
        log: Callable[[str], None] = print, transport: Any = None) -> list[Any]:
    pkg = package(root)
    kw = {"transport": transport} if transport is not None else {}
    return pkg.run(stack, apps or seed_order(pkg.available()), reset=reset, log=log, **kw)


def results_json(results: list[Any], reset: bool) -> dict[str, Any]:
    return {"format": RESULT_FORMAT, "reset": reset, "ok": all(r.ok for r in results),
            "changes": sum(r.stats.changes for r in results), "apps": [r.to_json() for r in results]}


def read_results(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def run_seed_calls(calls: list[Any], stack: Any, root: Path | None = None, *, log_path: Path | None = None,
                   transport: Any = None, clock: Callable[[], float] = time.monotonic) -> list[dict[str, Any]]:
    """Run a scene's `before:` or `after:` calls (demo_videos.manifest.SeedCall), in order:
    `seed/<app>.py`'s `call(<AppSeed signed in as admin>, *args)`. Returns one record per
    call for the take's meta.json; raises on the first failure (after logging it)."""
    pkg = package(root)
    lines: list[str] = []

    def log(msg: str) -> None:
        lines.append(msg)
        if log_path is not None:
            with log_path.open("a", encoding="utf-8") as f:
                f.write(msg + "\n")

    kw = {"transport": transport} if transport is not None else {}
    session = pkg.Session(stack, log=log, **kw)
    out: list[dict[str, Any]] = []
    for c in calls:
        t0 = clock()
        rec: dict[str, Any] = {"app": c.app, "call": c.call, "args": list(c.args)}
        log(f"seed call: {c.app}.{c.call}({', '.join(map(repr, c.args))})")
        try:
            fn = getattr(pkg.module(c.app), c.call)
            fn(session.app(c.app), *c.args)
        except Exception as e:
            rec.update(ok=False, error=f"{type(e).__name__}: {str(e)[:300]}", s=round(clock() - t0, 2))
            log(f"seed call: {c.app}.{c.call} FAILED: {rec['error']}")
            out.append(rec)
            raise RuntimeError(f"seed call {c.app}.{c.call} failed: {rec['error']}") from e
        rec.update(ok=True, error=None, s=round(clock() - t0, 2))
        out.append(rec)
    return out
