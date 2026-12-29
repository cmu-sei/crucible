"""Seeding that survives a restarting stack, and the extra apps a video's seed ensures.

`demo-videos seed` and `demo-videos render`'s seed stage use `run()` here instead of
`seeding.run()`. Kept out of seeding.py on purpose: seeding.py is one of the recorder modules
of the footage fingerprint (fingerprint.RECORDER_MODULES), so a change there re-records every
scene of every video; nothing here changes what a take shows.

Why: a seed that runs while the stack restarts (the apps come back in waves, after
`seeding.wait_ready` saw them all up once) can get connection refused from one app once; with
nothing retrying it, the video's render failed at its seed stage.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import seeding, vmheal

#: Apps seeded (without `--reset`) after a video's own `seed:` apps, so that objects the
#: video's state relies on exist even though they're in no video's `seed:` list (and so in no
#: content hash). `demo-videos render` passes them as `demo-videos seed --ensure <app>`.
#: - player: the Player video's team SOC lists the VMs `seed/player_vms.py` deploys through
#:   Caster (in Caster's "Proxmox demo" project, `seed/caster_proxmox.py`). Without --reset
#:   player_vms changes nothing when its Caster state already has both VMs. Both skip (and
#:   succeed) when Caster has no Environment Set "Proxmox" (seed/README.md, "Proxmox").
SEED_ENSURE: dict[str, tuple[str, ...]] = {
    "player": ("caster_proxmox", "player_vms"),
}

#: The other apps an app's seed calls (by API), so a retry waits for them too.
SEED_TOUCHES: dict[str, tuple[str, ...]] = {
    "alloy": ("player", "caster", "steamfitter"),
    "blueprint": ("player", "gallery", "cite"),
    "gameboard": ("topomojo",),
    "player_vms": ("caster_proxmox",),
}


def ensure_for(apps: list[str]) -> list[str]:
    """The SEED_ENSURE apps of `apps` that aren't in `apps` themselves, in order."""
    out: list[str] = []
    for a in apps:
        for e in SEED_ENSURE.get(a, ()):
            if e not in apps and e not in out:
                out.append(e)
    return out


#: A seed failure worth retrying: the app (or Keycloak) wasn't answering, or answered 5xx,
#: as while the stack restarts. Anything else (a 4xx, a SeedError) fails at once.
TRANSIENT = re.compile(
    r"Connection refused|Connection reset|ConnectionResetError|ConnectionRefusedError|RemoteDisconnected"
    r"|BrokenPipe|IncompleteRead|timed out|TimeoutError|Temporary failure in name resolution"
    r"|Name or service not known|No route to host|URLError|HTTP 5\d\d\b")


def is_transient(error: str | None) -> bool:
    return bool(error) and bool(TRANSIENT.search(error))


#: Retry backoff (seconds): 5, 10, 20, 40, then 60 between attempts.
BACKOFF_S = (5.0, 10.0, 20.0, 40.0, 60.0)


def run(root: Path, stack: Any, apps: list[str] | None, reset: bool = False,
        log: Callable[[str], None] = print, transport: Any = None, *, ensure: list[str] | None = None,
        retry_s: float = 0.0, clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep) -> list[Any]:
    """Seed `apps` (default: every app), `reset` first if asked, then the `ensure` apps (never
    reset; skipped if in `apps`). One result per app.

    With `retry_s` > 0, an app whose seed fails with a transient error (`is_transient`:
    connection refused, a timeout, HTTP 5xx: an app or Keycloak restarting) is seeded again,
    after a backoff (BACKOFF_S) and `wait_ready` for it and the apps it calls (SEED_TOUCHES),
    until it succeeds, fails otherwise, or `retry_s` seconds of waiting have passed for it.
    The seeds are idempotent, so a retry finishes what the failed attempt started. The waiting
    of all apps together is bounded by 2 x `retry_s`.

    Seeds that deploy VMs through Caster first adopt orphan VMs (an apply cut off before it
    saved its state): demo_videos/vmheal.py."""
    pkg = seeding.package(root)
    with vmheal.installed(pkg):
        return _run(pkg, root, stack, apps, reset, log, transport, ensure=ensure, retry_s=retry_s,
                    clock=clock, sleep=sleep)


def _run(pkg: Any, root: Path, stack: Any, apps: list[str] | None, reset: bool, log: Callable[[str], None],
         transport: Any, *, ensure: list[str] | None, retry_s: float, clock: Callable[[], float],
         sleep: Callable[[float], None]) -> list[Any]:
    kw = {"transport": transport} if transport is not None else {}
    names = list(dict.fromkeys(apps)) if apps else pkg.available()
    extra = [a for a in dict.fromkeys(ensure or []) if a not in names]
    if retry_s <= 0 and not extra:
        return seeding.run(root, stack, names, reset=reset, log=log, **kw)
    unknown = [a for a in names + extra if a not in pkg.available()]
    if unknown:
        raise pkg.SeedError(f"no seed module for {', '.join(unknown)}; have: {', '.join(pkg.available()) or 'none'}")
    pkg.configure_tls(stack)  # as seeding.run does: a self-signed Keycloak (`verify_tls: false`)
    session = pkg.Session(stack, log=log, **kw)
    total_left = 2 * retry_s
    results = []
    for app, app_reset in [(a, reset) for a in names] + [(a, False) for a in extra]:
        res = session.seed(app, reset=app_reset)
        waited, attempt = 0.0, 0
        while not res.ok and is_transient(res.error):
            left = min(retry_s - waited, total_left)
            if left <= 0:
                if retry_s > 0:
                    log(f"seed {app}: still failing after {waited:.0f} s of retries; giving up")
                break
            delay = min(BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)], left)
            attempt += 1
            log(f"seed {app}: transient failure ({str(res.error)[:120]}); retry {attempt} in {delay:.0f} s, "
                f"once the stack answers")
            t0 = clock()
            sleep(delay)
            deps = [app, *[d for d in SEED_TOUCHES.get(app, ()) if d in pkg.available()]]
            seeding.wait_ready(root, stack, deps, max(0.0, left - (clock() - t0)), log=log, transport=transport,
                       clock=clock, sleep=sleep)
            spent = clock() - t0
            waited += spent
            total_left -= spent
            res = session.seed(app, reset=app_reset)
        results.append(res)
    return results
