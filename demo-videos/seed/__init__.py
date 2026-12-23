"""The Brightwater scenario seed: fixed demo data in the Crucible stack's apps.

`demo-videos seed [--app <app>...] [--reset]` runs it (pipeline/demo_videos/seeding.py).
One module per app, `seed/<app>.py`; the framework is `core.py`, the shared ids `ids.py`.
How to write an app's module: seed/README.md.
"""

from __future__ import annotations

import importlib
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

from .core import SEED_USER, AppSeed, Api, Result, SeedError, StackLike, Tokens, Transport, configure_tls, urllib_transport

SEED_DIR = Path(__file__).resolve().parent

#: Framework files: in every seeded video's content hash (with the video's seed/<app>.py).
FRAMEWORK_FILES = ("__init__.py", "core.py", "ids.py")
_NOT_APPS = {"__init__", "core", "ids"}


def available() -> list[str]:
    """Every app with a seed module, alphabetically. That isn't always the order to run them
    in: some apps link another app's objects by name (Alloy links Steamfitter's template,
    which a Steamfitter reset recreates with a new id), so they must run after it. `demo-videos
    seed` with no `--app` runs them in `demo_videos.seeding.seed_order()` (its SEED_AFTER)."""
    return sorted(p.stem for p in SEED_DIR.glob("*.py") if p.stem not in _NOT_APPS and not p.stem.startswith("_"))


def module(app: str) -> ModuleType:
    if app not in available():
        raise SeedError(f"no seed module for {app!r} (seed/{app}.py); have: {', '.join(available()) or 'none'}")
    return importlib.import_module(f"{__name__}.{app}")


def files_for(app: str) -> list[Path]:
    """The files of one app's seed (its module, plus a `seed/<app>/` data directory if any)."""
    out = [SEED_DIR / f"{app}.py"]
    d = SEED_DIR / app
    if d.is_dir():
        out += sorted(p for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return out


def api_url(stack: StackLike, app: str) -> str:
    """The app's API base URL: `apps.<app>.vars.api_url` in the stack config, else the UI's
    host with `-api` appended to its first label (http://gallery.x -> http://gallery-api.x)."""
    cfg = stack.apps.get(app)
    if cfg is None:
        raise SeedError(f"the stack config has no app {app!r}")
    url = (getattr(cfg, "vars", None) or {}).get("api_url")
    if url:
        return str(url).rstrip("/")
    scheme, _, rest = cfg.base_url.partition("://")
    host, _, path = rest.partition("/")
    first, dot, domain = host.partition(".")
    return f"{scheme}://{first}-api{dot}{domain}"


def client_scope(stack: StackLike | None, app: str, mod: ModuleType | None = None) -> tuple[str | None, str | None]:
    """The OIDC client and scope the seed signs in to `app`'s API with: the module's `CLIENT`
    and `SCOPE`, unless the stack config overrides them for the module's stack app
    (`apps.<app>.vars.seed_client`, `apps.<app>.vars.seed_scope`: a deployment that names its
    clients differently, such as `player-ui` for `player.ui`). A module with `CLIENT = None`
    (no sign-in) stays token-less whatever the config says."""
    mod = mod or module(app)
    client, scope = mod.CLIENT, mod.SCOPE
    if client is None or stack is None:
        return client, scope
    cfg = (getattr(stack, "apps", None) or {}).get(getattr(mod, "STACK_APP", app))
    v = (getattr(cfg, "vars", None) or {}) if cfg is not None else {}
    return str(v.get("seed_client") or client), str(v.get("seed_scope") or scope)


class Session:
    """Signed in to the stack as the seed user; hands out one `AppSeed` per app."""

    def __init__(self, stack: StackLike, transport: Transport = urllib_transport,
                 log: Callable[[str], None] = print, user: str = SEED_USER):
        self.stack = stack
        self.transport = transport
        self.log = log
        self.tokens = Tokens(stack, transport, user)

    def app(self, app: str) -> AppSeed:
        mod = module(app)
        stack_app = getattr(mod, "STACK_APP", app)
        client, scope = client_scope(self.stack, app, mod)
        # CLIENT = None: an app with no sign-in (GHOSTS); its API gets no token
        token = (lambda: "") if client is None else (lambda: self.tokens.get(client, scope))
        api = Api(api_url(self.stack, stack_app), token, self.transport)
        return AppSeed(app, api, self.log, self.stack)

    def seed(self, app: str, reset: bool = False) -> Result:
        """Seed one app (reset first if asked). Never raises: failures are in the Result."""
        t0 = time.monotonic()
        s: AppSeed | None = None
        try:
            mod = module(app)
            s = self.app(app)
            if reset:
                s.log("reset: deleting the seeded objects")
                mod.reset(s)
            mod.seed(s)
            res = Result(app, True, s.stats, reset=reset)
        except Exception as e:  # noqa: BLE001 - one app's failure must not stop the others
            tb = traceback.format_exc().strip().splitlines()
            self.log(f"seed {app}: FAILED: {type(e).__name__}: {e}")
            for line in tb[-6:]:
                self.log(f"seed {app}:   {line}")
            res = Result(app, False, s.stats if s else Result(app, False).stats,
                         error=f"{type(e).__name__}: {e}", reset=reset)
        res.seconds = time.monotonic() - t0
        state = "OK" if res.ok else "FAILED"
        self.log(f"seed {app}: {state}: {res.stats.summary()} ({res.seconds:.1f} s)")
        return res


def run(stack: StackLike, apps: list[str] | None = None, reset: bool = False,
        transport: Transport = urllib_transport, log: Callable[[str], None] = print) -> list[Result]:
    """Seed `apps` (default: every app with a module, alphabetically), in the given order. One
    result per app. `demo-videos seed` passes them in SEED_AFTER order (see `available`)."""
    names = list(dict.fromkeys(apps)) if apps else available()
    unknown = [a for a in names if a not in available()]
    if unknown:
        raise SeedError(f"no seed module for {', '.join(unknown)}; have: {', '.join(available()) or 'none'}")
    configure_tls(stack)
    session = Session(stack, transport, log)
    return [session.seed(a, reset=reset) for a in names]
