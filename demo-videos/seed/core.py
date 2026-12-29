"""The seed framework: HTTP, tokens, idempotent create-or-update, change counting.

An app's seed module (`seed/<app>.py`, see seed/README.md) gets an `AppSeed` and declares
the objects it wants with `ensure()`. `ensure()` creates what's missing, updates what
differs and leaves the rest alone, counting each. A second run therefore reports 0 changes.
`delete()` and `prune()` remove objects (for `reset()`, and for leftovers inside seeded
containers).

Nothing here knows about a particular app. The HTTP layer is a plain function
(`Transport`), so tests replace it with a fake (pipeline/tests/test_seed.py).
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import ssl
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

#: (method, url, headers, body) -> (status, response body). Raises OSError on network errors.
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]

#: Who the seed signs in as (docs/scenario.md): the stack's Administrator.
SEED_USER = "admin"


class SeedError(RuntimeError):
    pass


class HttpError(SeedError):
    def __init__(self, method: str, url: str, status: int, body: bytes):
        self.method, self.url, self.status, self.body = method, url, status, body
        text = body.decode("utf-8", "replace").strip().replace("\n", " ")
        super().__init__(f"{method} {url} -> HTTP {status}: {text[:300]}")


#: The TLS context for https calls (Keycloak with a private CA): configure_tls() sets it.
_TLS_CONTEXT: ssl.SSLContext | None = None


def configure_tls(stack: Any) -> None:
    """Trust the stack config's `keycloak.ca_file`, or skip verification if `keycloak.verify_tls`
    is false (a local development stack with a self-signed certificate)."""
    global _TLS_CONTEXT
    ca = getattr(stack, "keycloak_ca_file", None)
    if not getattr(stack, "keycloak_verify_tls", True):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        _TLS_CONTEXT = ctx
    elif ca:
        ctx = ssl.create_default_context()
        ctx.load_verify_locations(cafile=ca)
        _TLS_CONTEXT = ctx
    else:
        _TLS_CONTEXT = None


def urllib_transport(method: str, url: str, headers: dict[str, str], body: bytes | None,
                     timeout: float = 60) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_TLS_CONTEXT) as r:  # noqa: S310
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class StackLike(Protocol):
    """What the framework needs from `demo_videos.stack.StackConfig`."""

    keycloak_url: str | None
    keycloak_realm: str
    apps: dict[str, Any]

    def password(self, user: str) -> str: ...


# -- comparing desired and actual values ------------------------------------------------

_DT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


def _as_datetime(v: str) -> datetime | None:
    if not _DT_RE.match(v):
        return None
    s = v.replace("Z", "+00:00")
    # .NET writes up to 7 fractional digits; fromisoformat takes at most 6
    s = re.sub(r"(\.\d{6})\d+", r"\1", s)
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def _as_uuid(v: str) -> uuid.UUID | None:
    if len(v) != 36:
        return None
    try:
        return uuid.UUID(v)
    except ValueError:
        return None


def same(desired: Any, actual: Any) -> bool:
    """Whether an API's value matches the seed's. Lenient where APIs normalise: None and ""
    are equal, UUIDs compare case-insensitively, timestamps by instant, enum strings
    case-insensitively, mappings on the desired keys only."""
    if desired in (None, "") and actual in (None, ""):
        return True
    if isinstance(desired, bool) or isinstance(actual, bool):
        return desired is actual
    if isinstance(desired, (int, float)) and isinstance(actual, (int, float)):
        return float(desired) == float(actual)
    if isinstance(desired, str) and isinstance(actual, str):
        if desired == actual:
            return True
        du, au = _as_uuid(desired), _as_uuid(actual)
        if du and au:
            return du == au
        dd, ad = _as_datetime(desired), _as_datetime(actual)
        if dd and ad:
            return dd == ad
        return desired.lower() == actual.lower() and desired.isalpha()
    if isinstance(desired, dict) and isinstance(actual, dict):
        return all(same(v, actual.get(k)) for k, v in desired.items())
    if isinstance(desired, (list, tuple)) and isinstance(actual, (list, tuple)):
        return len(desired) == len(actual) and all(same(d, a) for d, a in zip(desired, actual))
    return desired == actual


def differences(desired: dict[str, Any], actual: dict[str, Any], keys: Iterable[str] | None = None) -> list[str]:
    """The keys (of `keys`, default every desired key) whose values differ."""
    return [k for k in (keys if keys is not None else desired) if not same(desired.get(k), actual.get(k))]


def _short(v: Any) -> str:
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else repr(v)
    return s if len(s) <= 40 else s[:37] + "..."


# -- counting ---------------------------------------------------------------------------


@dataclass
class Stats:
    created: int = 0
    updated: int = 0
    deleted: int = 0
    unchanged: int = 0

    @property
    def changes(self) -> int:
        return self.created + self.updated + self.deleted

    def summary(self) -> str:
        return (f"{self.changes} change(s): {self.created} created, {self.updated} updated, "
                f"{self.deleted} deleted, {self.unchanged} unchanged")


@dataclass
class Result:
    """One app's seed run."""

    app: str
    ok: bool
    stats: Stats = field(default_factory=Stats)
    error: str | None = None
    seconds: float = 0.0
    reset: bool = False

    def to_json(self) -> dict[str, Any]:
        return {"app": self.app, "ok": self.ok, "error": self.error, "reset": self.reset,
                "seconds": round(self.seconds, 2), "changes": self.stats.changes,
                "created": self.stats.created, "updated": self.stats.updated,
                "deleted": self.stats.deleted, "unchanged": self.stats.unchanged}


# -- HTTP and tokens --------------------------------------------------------------------


class Api:
    """JSON calls to one app's API, with a bearer token."""

    def __init__(self, base_url: str, token: Callable[[], str], transport: Transport):
        self.base_url = base_url.rstrip("/")
        self._token = token
        self._transport = transport

    def url(self, path: str) -> str:
        return path if re.match(r"^https?://", path) else self.base_url + "/" + path.lstrip("/")

    def request(self, method: str, path: str, body: Any = None, *, missing_ok: bool = False,
                headers: dict[str, str] | None = None) -> Any:
        """Returns the parsed JSON (None for an empty body). With `missing_ok`, a 404 returns
        None instead of raising. `headers` are sent as well (GHOSTS's client API names the
        machine in a header)."""
        url = self.url(path)
        token = self._token()
        extra = headers or {}
        headers = {"Accept": "application/json", **extra}
        if token:  # an empty token: the app has no sign-in
            headers["Authorization"] = f"Bearer {token}"
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        status, raw = self._transport(method, url, headers, data)
        if status == 404 and missing_ok:
            return None
        if status >= 400:
            raise HttpError(method, url, status, raw)
        if not raw.strip():
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return raw.decode("utf-8", "replace")

    def get(self, path: str) -> Any:
        return self.request("GET", path)

    def find(self, path: str) -> Any:
        """GET, or None when the API answers 404."""
        return self.request("GET", path, missing_ok=True)

    def post(self, path: str, body: Any = None) -> Any:
        return self.request("POST", path, body if body is not None else {})

    def put(self, path: str, body: Any = None) -> Any:
        return self.request("PUT", path, body if body is not None else {})

    def delete(self, path: str) -> None:
        """DELETE; an object that is already gone (404) is not an error."""
        self.request("DELETE", path, missing_ok=True)


class Tokens:
    """Password-grant tokens from Keycloak, cached per (client, scope) until shortly before
    they expire."""

    def __init__(self, stack: StackLike, transport: Transport, user: str = SEED_USER):
        self.stack, self.transport, self.user = stack, transport, user
        self._cache: dict[tuple[str, str], tuple[str, float]] = {}

    def endpoint(self) -> str:
        if not self.stack.keycloak_url:
            raise SeedError("the stack config has no keycloak.url")
        return (f"{self.stack.keycloak_url.rstrip('/')}/realms/{self.stack.keycloak_realm}"
                "/protocol/openid-connect/token")

    def get(self, client: str, scope: str) -> str:
        key = (client, scope)
        hit = self._cache.get(key)
        if hit and hit[1] > time.monotonic():
            return hit[0]
        form = urllib.parse.urlencode({
            "grant_type": "password", "client_id": client,
            "username": getattr(self.stack, "login_name", lambda u: u)(self.user),
            "password": self.stack.password(self.user), "scope": scope,
        }).encode()
        status, raw = self.transport("POST", self.endpoint(),
                                     {"Content-Type": "application/x-www-form-urlencoded"}, form)
        if status != 200:
            # the body never contains the password; Keycloak answers with an error code
            raise HttpError("POST", self.endpoint(), status, raw)
        data = json.loads(raw)
        token = data["access_token"]
        self._cache[key] = (token, time.monotonic() + max(10.0, float(data.get("expires_in", 300)) - 30))
        return token


# -- what a seed module works with -----------------------------------------------------


class AppSeed:
    """Handed to a seed module's `seed()` and `reset()`: the app's API, plus idempotent
    helpers that count what they change and log it."""

    def __init__(self, app: str, api: Api, log: Callable[[str], None] = print, stack: StackLike | None = None):
        self.app = app
        self.api = api
        self.stats = Stats()
        self._log = log
        self.stack = stack

    def ui_url(self, app: str) -> str:
        """Another app's UI base URL from the stack config (for links between apps)."""
        if self.stack is None or app not in self.stack.apps:
            raise SeedError(f"the stack config has no app {app!r}")
        return self.stack.apps[app].base_url.rstrip("/")

    def log(self, msg: str) -> None:
        self._log(f"seed {self.app}: {msg}")

    # -- create or update -----------------------------------------------------------

    def ensure(self, kind: str, label: str, body: dict[str, Any], *, existing: dict[str, Any] | None,
               create: str, update: str | None = None, compare: Iterable[str] | None = None,
               update_method: str = "PUT", recreate: str | None = None) -> dict[str, Any]:
        """Make one object match `body`.

        - `existing`: the object as the API has it now, or None if it doesn't exist;
        - `create`: path to POST `body` to when it's missing;
        - `update`: path to PUT `body` to when it differs (on the keys in `compare`, default
          every key of `body`);
        - `recreate`: for objects the API can't update: path to DELETE before creating it
          again when it differs.

        Returns the object (the API's answer after a create or update)."""
        if existing is None:
            self.log(f"+ {kind} {label}")
            self.stats.created += 1
            return self.api.post(create, body) or body
        diff = differences(body, existing, compare)
        if not diff:
            self.stats.unchanged += 1
            return existing
        detail = ", ".join(f"{k} {_short(existing.get(k))} -> {_short(body.get(k))}" for k in diff[:4])
        if update:
            self.log(f"~ {kind} {label}: {detail}")
            self.stats.updated += 1
            return self.api.request(update_method, update, body) or {**existing, **body}
        if recreate:
            self.log(f"~ {kind} {label} (recreated): {detail}")
            self.api.request("DELETE", recreate, missing_ok=True)
            self.stats.updated += 1
            return self.api.post(create, body) or body
        raise SeedError(f"{kind} {label} differs ({detail}) but can't be updated")

    def ensure_by_id(self, kind: str, label: str, body: dict[str, Any], *, path: str, create: str,
                     update: bool = True, compare: Iterable[str] | None = None) -> dict[str, Any]:
        """`ensure()` for objects with a client-chosen id: GET `path` (404 = missing), POST to
        `create`, PUT to `path` when it differs (or delete and recreate, with update=False)."""
        existing = self.api.find(path)
        return self.ensure(kind, label, body, existing=existing, create=create,
                           update=path if update else None, recreate=None if update else path,
                           compare=compare)

    # -- delete --------------------------------------------------------------------

    def delete(self, kind: str, label: str, path: str, *, check: bool = True) -> bool:
        """DELETE one object. With `check`, a GET first, so an object that's already gone
        counts as no change. Returns whether something was deleted."""
        if check and self.api.find(path) is None:
            return False
        self.api.request("DELETE", path, missing_ok=True)
        self.log(f"- {kind} {label}")
        self.stats.deleted += 1
        return True

    def prune(self, kind: str, items: Iterable[dict[str, Any]], keep: Iterable[str], path: str,
              label: Callable[[dict[str, Any]], str] | str = "name") -> int:
        """Delete every item whose id isn't in `keep`: leftovers in a seeded container, such
        as an article a scene created on camera. `path` is formatted with the item (for
        example "/api/articles/{id}")."""
        keep_ids = {str(k).lower() for k in keep}
        n = 0
        for item in items:
            if str(item.get("id", "")).lower() in keep_ids:
                continue
            name = label(item) if callable(label) else str(item.get(label) or item.get("id"))
            self.api.request("DELETE", path.format(**item), missing_ok=True)
            self.log(f"- {kind} {name} (not in the seed)")
            self.stats.deleted += 1
            n += 1
        return n
