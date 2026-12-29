#!/usr/bin/env python3
"""Import the seed users into the crucible realm of the crucible-development Aspire stack.

Run once per Keycloak database, from demo-videos/pipeline/ (any later run is a no-op):

    uv run python ../deploy/stack/aspire-setup.py

It writes the seed users (deploy/stack/seed-users.py, with the usernames of aspire.yaml) and
their passwords (deploy/stack/passwords.yaml, mode 600, gitignored), then imports them with
Keycloak's partial import, which skips any user, role or group that already exists. It signs
in to Keycloak's master realm as the bootstrap admin: $KEYCLOAK_ADMIN_USER and
$KEYCLOAK_ADMIN_PASSWORD, default admin/admin, which is what the Crucible.AppHost sets.

Afterwards it checks that each seed user exists at its fixed id, and fails if one was skipped
because a user of the same name with another id was already there.

Then it connects Gameboard to TopoMojo, its game engine. The AppHost configures client
credentials through the public `topomojo.api` client, which can't issue them, so Gameboard
can't start a challenge. Instead, this gives a TopoMojo user "Gameboard Engine"
(an administrator) an API key, and writes it as Core:GameEngineClientName and
Core:GameEngineClientSecret into Gameboard's appsettings.Development.json (gitignored in the
Gameboard repo; --gameboard-settings, default the dev container's checkout), which Gameboard
prefers over client credentials. Restart the `gameboard` resource afterwards. An existing key
that still works is kept. --skip-gameboard leaves Gameboard alone.
"""

from __future__ import annotations

import argparse
import json
import os
import ssl
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # demo-videos/
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "pipeline"))  # demo_videos, when it isn't installed

import yaml  # noqa: E402

from seed import ids  # noqa: E402

CONFIG = HERE / "aspire.yaml"
GAMEBOARD_SETTINGS = Path("/mnt/data/crucible/gameboard/gameboard/src/Gameboard.Api/appsettings.Development.json")
ENGINE_ID = ids.seed_id("topomojo", "user", "gameboard-engine")
ENGINE_NAME = "Gameboard Engine"


def _ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # Aspire's Keycloak certificate is self-signed (localhost only)
    return ctx


def _call(method: str, url: str, token: str | None = None, body: bytes | None = None,
          ctype: str = "application/json") -> tuple[int, bytes]:
    headers = {"Content-Type": ctype}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60, context=_ctx()) as r:  # noqa: S310
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _user_token(kc: str, realm: str, client: str, scope: str, username: str, password: str) -> str:
    form = urllib.parse.urlencode({"grant_type": "password", "client_id": client, "username": username,
                                   "password": password, "scope": scope}).encode()
    status, raw = _call("POST", f"{kc}/realms/{realm}/protocol/openid-connect/token", body=form,
                        ctype="application/x-www-form-urlencoded")
    if status != 200:
        raise SystemExit(f"aspire-setup: {username} can't sign in to {client} (HTTP {status})")
    return json.loads(raw)["access_token"]


def admin_password(config: Path | None = None) -> str:
    """The seed admin's password, found as the recorder finds it (StackConfig.password): its
    $DEMO_VIDEOS_PASSWORD_ADMIN, else its entry in the stack config's passwords file.
    seed-users.py writes no password to the file for a user whose variable is set."""
    from demo_videos.stack import StackConfigError, load  # noqa: PLC0415

    try:
        return load(config or CONFIG).password("admin")
    except StackConfigError as e:
        raise SystemExit(f"aspire-setup: {e}") from None


def gameboard_engine(cfg: dict, settings: Path) -> int:
    """Give Gameboard a TopoMojo API key (see the module docstring)."""
    topo = cfg["apps"]["topomojo"]["vars"]["api_url"].rstrip("/")
    current = {}
    if settings.is_file():
        current = json.loads(settings.read_text(encoding="utf-8") or "{}")
    key = ((current.get("Core") or {}).get("GameEngineClientSecret")) or ""
    if key:
        req = urllib.request.Request(f"{topo}/api/user/{ENGINE_ID}", headers={"x-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
                if r.status == 200:
                    print(f"aspire-setup: Gameboard's TopoMojo key in {settings} works; kept it")
                    return 0
        except urllib.error.URLError:
            pass
    login = ((cfg.get("users") or {}).get("usernames") or {}).get("admin", "admin")
    token = _user_token(cfg["keycloak"]["url"].rstrip("/"), cfg["keycloak"]["realm"], "topomojo.ui",
                        "openid topomojo", login, admin_password())
    body = json.dumps({"id": ENGINE_ID, "name": ENGINE_NAME, "role": "Administrator"}).encode()
    status, raw = _call("POST", f"{topo}/api/user", token, body)
    if status != 200:
        print(f"aspire-setup: can't add the TopoMojo user {ENGINE_NAME} (HTTP {status}): {raw[:200]!r}",
              file=sys.stderr)
        return 1
    status, raw = _call("POST", f"{topo}/api/apikey/{ENGINE_ID}", token, b"")
    if status != 200:
        print(f"aspire-setup: can't create the TopoMojo API key (HTTP {status}): {raw[:200]!r}", file=sys.stderr)
        return 1
    key = json.loads(raw)["value"]
    core = dict(current.get("Core") or {})
    core.update({"GameEngineClientName": "gameboard-engine", "GameEngineClientSecret": key})
    current["Core"] = core
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.touch(mode=0o600, exist_ok=True)
    settings.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    print(f"aspire-setup: wrote Gameboard's TopoMojo key to {settings}; restart the gameboard resource "
          "(aspire resource gameboard restart)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--gameboard-settings", type=Path, default=GAMEBOARD_SETTINGS,
                    help="Gameboard's appsettings.Development.json (default: %(default)s)")
    ap.add_argument("--skip-gameboard", action="store_true", help="don't connect Gameboard to TopoMojo")
    args = ap.parse_args()
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    kc = cfg["keycloak"]["url"].rstrip("/")
    realm = cfg["keycloak"]["realm"]
    usernames = (cfg.get("users") or {}).get("usernames") or {}

    out = HERE / "seed-users.json"
    subprocess.run([sys.executable, str(HERE / "seed-users.py"), "--passwords", str(HERE / "passwords.yaml"),
                    "--realm", realm, "--stack-config", str(CONFIG), "--out", str(out)], check=True)
    try:
        form = urllib.parse.urlencode({
            "grant_type": "password", "client_id": "admin-cli",
            "username": os.environ.get("KEYCLOAK_ADMIN_USER", "admin"),
            "password": os.environ.get("KEYCLOAK_ADMIN_PASSWORD", "admin"),
        }).encode()
        status, raw = _call("POST", f"{kc}/realms/master/protocol/openid-connect/token", body=form,
                            ctype="application/x-www-form-urlencoded")
        if status != 200:
            print(f"aspire-setup: Keycloak admin sign-in failed (HTTP {status}); set KEYCLOAK_ADMIN_USER and "
                  "KEYCLOAK_ADMIN_PASSWORD", file=sys.stderr)
            return 1
        token = json.loads(raw)["access_token"]
        status, raw = _call("POST", f"{kc}/admin/realms/{realm}/partialImport", token, out.read_bytes())
        if status != 200:
            print(f"aspire-setup: partial import failed (HTTP {status}): {raw[:300]!r}", file=sys.stderr)
            return 1
        result = json.loads(raw)
        print(f"aspire-setup: added {result.get('added', 0)}, skipped {result.get('skipped', 0)} "
              f"(users, roles and groups that already existed)")
    finally:
        out.unlink(missing_ok=True)  # it holds the passwords

    bad = []
    for user in ids.USERS:
        name = usernames.get(user, user)
        status, raw = _call("GET", f"{kc}/admin/realms/{realm}/users?exact=true&username="
                            f"{urllib.parse.quote(name)}", token)
        found = json.loads(raw) if status == 200 else []
        if not found or found[0].get("id") != ids.user_id(user):
            bad.append(f"{name} (want id {ids.user_id(user)}, have {found[0]['id'] if found else 'none'})")
    if bad:
        print("aspire-setup: these users don't have their fixed ids; rename the existing user in Keycloak "
              "or map the seed user to another name in aspire.yaml users.usernames:\n  " + "\n  ".join(bad),
              file=sys.stderr)
        return 1
    print(f"aspire-setup: all {len(ids.USERS)} seed users are in realm {realm} at their fixed ids")
    if args.skip_gameboard:
        return 0
    return gameboard_engine(cfg, args.gameboard_settings)


if __name__ == "__main__":
    sys.exit(main())
