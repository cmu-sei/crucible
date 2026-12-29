#!/usr/bin/env python3
"""Write the Brightwater seed users as a Keycloak partial-import file, at their fixed ids.

The seed (seed/) refers to its users by their Keycloak ids (the `sub` of their tokens), so the
users must exist in your realm with exactly the ids `seed/ids.py` `user_id()` computes. Keycloak
keeps the ids of a partial import, so import this file once into the realm your stack config
names (`keycloak.realm`):

    python3 deploy/stack/seed-users.py --passwords deploy/stack/passwords.yaml \\
        --out deploy/stack/seed-users.json
    # Keycloak admin console: realm > Realm settings > Action > Partial import, or:
    kcadm.sh create partialImport -r crucible -f deploy/stack/seed-users.json

Passwords: `$DEMO_VIDEOS_PASSWORD_<USER>` (for example `$DEMO_VIDEOS_PASSWORD_SOC_1`) if set,
else the entry in the `--passwords` file (a YAML mapping `user: password`, the stack config's
`users.passwords_file`), else a new random one, which is added to that file (mode 600). The
recorder and the seed read the same environment variables and file, so they sign in with
what was imported. Run from the demo-videos/ directory; only the standard library and PyYAML
(the pipeline's venv has it) are needed.

Also in the file: the realm roles `Administrator` (for `admin`) and `Content Developer` (for
`planner` and `facilitator`), and the groups SOC, Plant OT, Incident Command and White Cell.
`ifResourceExists` is SKIP: an existing user, role or group of the same name is left as it is,
so check that an existing seed user has the right id (deploy/README.md).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # demo-videos/
sys.path.insert(0, str(ROOT))

from seed import ids  # noqa: E402

#: username -> (first name, last name, realm roles, groups). The names are ids.USERS split in
#: two; all fictional, e-mail addresses on the reserved .example domain.
USERS = {
    "admin": ("Exercise", "Admin", ["Administrator"], []),
    "planner": ("Exercise", "Planner", ["Content Developer"], []),
    "facilitator": ("Exercise", "Facilitator", ["Content Developer"], ["White Cell"]),
    "soc-1": ("SOC", "Analyst 1", [], ["SOC"]),
    "soc-2": ("SOC", "Analyst 2", [], ["SOC"]),
    "ot-1": ("Plant OT", "Engineer 1", [], ["Plant OT"]),
    "ot-2": ("Plant OT", "Engineer 2", [], ["Plant OT"]),
    "ic-1": ("Incident Command", "Lead 1", [], ["Incident Command"]),
    "ic-2": ("Incident Command", "Member 2", [], ["Incident Command"]),
}
GROUPS = ["SOC", "Plant OT", "Incident Command", "White Cell"]
REALM_ROLES = ["Administrator", "Content Developer"]
ENV_PREFIX = "DEMO_VIDEOS_PASSWORD_"


def env_name(user: str, prefix: str = ENV_PREFIX) -> str:
    """The recorder's variable for `user` (demo_videos/stack.py StackConfig.password)."""
    return prefix + re.sub(r"[^A-Za-z0-9]", "_", user).upper()


def _random_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(24))


def passwords(path: Path | None) -> tuple[dict[str, str], list[str]]:
    """Every user's password, and the users whose password was made here (and must be saved)."""
    saved: dict[str, str] = {}
    if path is not None and path.is_file():
        import yaml

        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            raise SystemExit(f"seed-users: {path} must be a mapping user: password")
        saved = {str(k): str(v) for k, v in data.items()}
    out, made = {}, []
    for user in USERS:
        if os.environ.get(env_name(user)):
            out[user] = os.environ[env_name(user)]
        elif user in saved:
            out[user] = saved[user]
        elif path is not None:
            out[user] = _random_password()
            made.append(user)
        else:
            raise SystemExit(f"seed-users: no password for {user}: set ${env_name(user)} or pass --passwords FILE")
    return out, made


def save_passwords(path: Path, pw: dict[str, str], made: list[str]) -> None:
    import yaml

    data = {}
    if path.is_file():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    data.update({u: pw[u] for u in made})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600, exist_ok=True)
    os.chmod(path, 0o600)
    path.write_text("# Seed users' passwords (deploy/stack/seed-users.py). Never commit this file.\n"
                    + yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def stack_usernames(path: Path | None) -> dict[str, str]:
    """`users.usernames` of a stack config: seed user -> the Keycloak username to import."""
    if not path:
        return {}
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(k): str(v) for k, v in ((data.get("users") or {}).get("usernames") or {}).items()}


def partial_import(pw: dict[str, str], realm: str, usernames: dict[str, str] | None = None) -> dict:
    users = []
    usernames = usernames or {}
    for user, (first, last, roles, groups) in USERS.items():
        users.append({
            "id": ids.user_id(user),
            "username": usernames.get(user, user),
            "enabled": True,
            "emailVerified": True,
            "firstName": first,
            "lastName": last,
            "email": f"{user}@arcrt.example",
            "credentials": [{"type": "password", "value": pw[user], "temporary": False}],
            "realmRoles": [f"default-roles-{realm}", *roles],
            "groups": [f"/{g}" for g in groups],
        })
    return {
        "ifResourceExists": "SKIP",
        "roles": {"realm": [{"name": r, "composite": False} for r in REALM_ROLES]},
        "groups": [{"name": g, "path": f"/{g}", "subGroups": []} for g in GROUPS],
        "users": users,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, help="the partial-import JSON to write (default: stdout)")
    ap.add_argument("--passwords", type=Path,
                    help="the passwords file (users.passwords_file); missing passwords are generated into it")
    ap.add_argument("--realm", default="crucible", help="the realm name (for its default-roles-<realm> role)")
    ap.add_argument("--list", action="store_true", help="print each seed user and their fixed id, and exit")
    ap.add_argument("--stack-config", type=Path,
                    help="a stack config whose users.usernames renames seed users in Keycloak "
                         "(for a realm that already has a user of the same name, such as admin)")
    args = ap.parse_args(argv)
    assert set(USERS) == set(ids.USERS), "USERS must list exactly seed/ids.py USERS"
    if args.list:
        for user in USERS:
            print(f"{user}\t{ids.user_id(user)}")
        return 0
    pw, made = passwords(args.passwords)
    if made:
        save_passwords(args.passwords, pw, made)
        print(f"seed-users: new passwords for {', '.join(made)} written to {args.passwords}", file=sys.stderr)
    text = json.dumps(partial_import(pw, args.realm, stack_usernames(args.stack_config)), indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.touch(mode=0o600, exist_ok=True)
        os.chmod(args.out, 0o600)
        args.out.write_text(text, encoding="utf-8")
        print(f"seed-users: wrote {len(USERS)} users to {args.out} (it holds their passwords: delete it "
              "after the import)", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
