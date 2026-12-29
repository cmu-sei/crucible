"""The stack config: where the Crucible apps are, how to sign in, and extra Chromium flags.

A YAML file (format in pipeline/FORMATS.md, section 9; an example for an existing Crucible
deployment is deploy/stack/stack.example.yaml). `demo-videos record --stack-config <file>` or
`$DEMO_VIDEOS_STACK_CONFIG` points at it. Without one, `DEFAULT` serves only the bundled
fixtures (`app: fixture`), which is all the self-test fixture (`pipeline/tests/fixtures/_selftest`) needs.

The special prefix `fixture:` in any URL here means "the recorder's local fixture server",
so the fixture app and its stand-in Keycloak page work with no stack at all.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

FIXTURE_PREFIX = "fixture:"

DEFAULT: dict[str, Any] = {
    "format": 1,
    "chromium": {"flags": [], "host_resolver_rules": None, "insecure_origins_as_secure": []},
    "keycloak": {"url": "fixture:keycloak/", "realm": "crucible"},
    "apps": {
        "fixture": {
            "base_url": "fixture:",
            "client": "fixture",
            "login_url": "fixture:keycloak/realms/{realm}/login.html?client_id={client}&redirect_uri={redirect_uri}",
        },
    },
    "users": {},
}


class StackConfigError(ValueError):
    pass


@dataclass
class AppConfig:
    name: str
    base_url: str
    client: str | None = None
    login_path: str = "/"
    login_url: str | None = None  # template: {keycloak} {realm} {client} {redirect_uri} {base_url}
    login_click: str | None = None  # Playwright selector clicked to start the sign-in, if any
    vars: dict[str, Any] = field(default_factory=dict)


@dataclass
class StackConfig:
    chromium_flags: list[str] = field(default_factory=list)
    host_resolver_rules: str | None = None
    insecure_origins_as_secure: list[str] = field(default_factory=list)
    keycloak_url: str | None = None
    keycloak_realm: str = "crucible"
    keycloak_ca_file: str | None = None  # a PEM file to trust for keycloak.url (a private CA)
    keycloak_verify_tls: bool = True
    apps: dict[str, AppConfig] = field(default_factory=dict)
    passwords_file: str | None = None
    password_env_prefix: str = "DEMO_VIDEOS_PASSWORD_"
    passwords: dict[str, str] = field(default_factory=dict)  # tests only; never commit real ones
    usernames: dict[str, str] = field(default_factory=dict)  # seed user -> Keycloak login name
    source_root: str | None = None  # where the app clones are (releases.yaml paths are relative to it)
    source: str = "<default>"
    fixture_base: str | None = None  # set by the recorder once its fixture server runs

    # -- URLs --------------------------------------------------------------------------

    def resolve(self, url: str) -> str:
        """Expand a `fixture:` URL to the fixture server."""
        if url.startswith(FIXTURE_PREFIX):
            if self.fixture_base is None:
                raise StackConfigError("fixture: URL used but no fixture server is running")
            return self.fixture_base.rstrip("/") + "/" + url[len(FIXTURE_PREFIX):].lstrip("/")
        return url

    def app(self, name: str) -> AppConfig:
        try:
            return self.apps[name]
        except KeyError:
            raise StackConfigError(f"{self.source}: no app {name!r} in the stack config "
                                   f"(known: {', '.join(sorted(self.apps)) or 'none'})") from None

    def start_url(self, app: str, start_url: str) -> str:
        """A scene's start_url: `fixture:<file>`, an absolute URL, or a path on the app."""
        if start_url.startswith(FIXTURE_PREFIX) or re.match(r"^https?://", start_url):
            return self.resolve(start_url)
        base = self.resolve(self.app(app).base_url)
        return base.rstrip("/") + "/" + start_url.lstrip("/")

    def chromium_args(self) -> list[str]:
        args = list(self.chromium_flags)
        if self.host_resolver_rules:
            args.append(f"--host-resolver-rules={self.host_resolver_rules}")
        if self.insecure_origins_as_secure:
            args.append("--unsafely-treat-insecure-origin-as-secure=" + ",".join(self.insecure_origins_as_secure))
        return args

    def url_prefix(self, app: str) -> str:
        """`app`'s base URL with a trailing slash: what its pages' URLs start with."""
        return self.resolve(self.app(app).base_url).rstrip("/") + "/"

    def frame_selector(self, app: str) -> str:
        """A CSS selector for the iframe that shows `app` inside another app (Player's tabs),
        from the app's base URL, so scenes don't depend on a stack's host names."""
        prefix = self.url_prefix(app)
        return f'iframe[src^="{prefix}"], iframe[src="{prefix[:-1]}"]'

    # -- users -------------------------------------------------------------------------

    def login_name(self, user: str) -> str:
        """The Keycloak username a seed user signs in with: `users.usernames`, else the seed name.
        Lets the seed users coexist with a realm that already has, say, an `admin` of its own."""
        return str(self.usernames.get(user) or user)

    def password(self, user: str) -> str:
        env = self.password_env_prefix + re.sub(r"[^A-Za-z0-9]", "_", user).upper()
        if os.environ.get(env):
            return os.environ[env]
        if self.passwords_file:
            p = Path(self.passwords_file)
            if p.is_file():
                data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
                if isinstance(data, dict) and user in data:
                    return str(data[user])
        if user in self.passwords:
            return self.passwords[user]
        raise StackConfigError(f"no password for user {user!r}: set ${env} or add it to "
                               f"users.passwords_file ({self.passwords_file or 'not set'})")


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def parse(data: dict[str, Any], source: str = "<dict>") -> StackConfig:
    if not isinstance(data, dict):
        raise StackConfigError(f"{source}: the stack config must be a mapping")
    data = _merge(DEFAULT, data)  # the fixture app is always there
    ch = data.get("chromium") or {}
    kc = data.get("keycloak") or {}
    users = data.get("users") or {}
    apps: dict[str, AppConfig] = {}
    for name, a in (data.get("apps") or {}).items():
        if not isinstance(a, dict) or not a.get("base_url"):
            raise StackConfigError(f"{source}: apps.{name}: base_url is required")
        known = {"base_url", "client", "login_path", "login_url", "login_click", "vars"}
        extra = set(a) - known
        if extra:
            raise StackConfigError(f"{source}: apps.{name}: unknown keys {sorted(extra)}")
        apps[name] = AppConfig(name=name, base_url=str(a["base_url"]), client=a.get("client"),
                               login_path=str(a.get("login_path") or "/"), login_url=a.get("login_url"),
                               login_click=a.get("login_click") or None,
                               vars=dict(a.get("vars") or {}))
    flags = ch.get("flags") or []
    if not isinstance(flags, list) or not all(isinstance(f, str) and f.startswith("--") for f in flags):
        raise StackConfigError(f"{source}: chromium.flags must be a list of --flags")
    return StackConfig(
        chromium_flags=flags,
        host_resolver_rules=ch.get("host_resolver_rules") or None,
        insecure_origins_as_secure=list(ch.get("insecure_origins_as_secure") or []),
        keycloak_url=kc.get("url"),
        keycloak_realm=str(kc.get("realm") or "crucible"),
        keycloak_ca_file=kc.get("ca_file") or None,
        keycloak_verify_tls=bool(kc.get("verify_tls", True)),
        apps=apps,
        passwords_file=users.get("passwords_file"),
        password_env_prefix=str(users.get("password_env_prefix") or "DEMO_VIDEOS_PASSWORD_"),
        passwords=dict(users.get("passwords") or {}),
        usernames={str(k): str(v) for k, v in (users.get("usernames") or {}).items()},
        source_root=str(data["source_root"]) if data.get("source_root") else None,
        source=source,
    )


def load(path: str | Path | None = None) -> StackConfig:
    """Load the stack config from `path`, else $DEMO_VIDEOS_STACK_CONFIG, else the default."""
    path = path or os.environ.get("DEMO_VIDEOS_STACK_CONFIG")
    if not path:
        return parse({}, "<default>")
    p = Path(path)
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except OSError as e:
        raise StackConfigError(f"{p}: {e.strerror}") from None
    cfg = parse(data, str(p))
    if cfg.passwords_file and not Path(cfg.passwords_file).is_absolute():
        cfg.passwords_file = str(p.parent / cfg.passwords_file)  # relative to the config file
    if cfg.source_root and not Path(cfg.source_root).is_absolute():
        cfg.source_root = str(p.parent / cfg.source_root)
    if cfg.keycloak_ca_file and not Path(cfg.keycloak_ca_file).is_absolute():
        cfg.keycloak_ca_file = str(p.parent / cfg.keycloak_ca_file)
    return cfg
