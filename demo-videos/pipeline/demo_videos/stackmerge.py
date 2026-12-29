"""Stack config fragments: apps that aren't part of the Crucible deployment (GraySpace).

The stack config (pipeline/FORMATS.md section 9) describes the Crucible deployment the
recorder signs in to. An app deployed elsewhere ships a **fragment** instead (for GraySpace,
`deploy/stack/grayspace.example.yaml`), which is merged into the base config:

    demo-videos stack-merge --out /tmp/stack.yaml deploy/stack/stack.yaml \
        deploy/stack/grayspace.yaml

A relative `users.passwords_file` in the base is made absolute (relative to the base file), so
the merged file can go anywhere.

Only the fragment's scenes hash it (`fingerprint.EXTRA_STACKS`), so the other videos keep
their fingerprints. A fragment may only **add**: new `apps` (a name the base already has is
an error) and `chromium.insecure_origins_as_secure` entries. Anything else in it (Keycloak,
users, flags, resolver rules) is an error, because it would change how every other app is
recorded without being in their fingerprints.

This module is not a recorder module (`fingerprint.RECORDER_MODULES`): the merged file is
what `demo_videos.stack` reads, as before.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

FRAGMENT_KEYS = {"format", "apps", "chromium", "about"}
FRAGMENT_CHROMIUM_KEYS = {"insecure_origins_as_secure"}


class StackMergeError(ValueError):
    pass


def _load(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as e:
        raise StackMergeError(f"{path}: {e.strerror}") from None
    except yaml.YAMLError as e:
        raise StackMergeError(f"{path}: not YAML: {e}") from None
    if not isinstance(data, dict):
        raise StackMergeError(f"{path}: a stack config must be a mapping")
    return data


def check_fragment(frag: dict[str, Any], source: str = "<fragment>") -> None:
    extra = set(frag) - FRAGMENT_KEYS
    if extra:
        raise StackMergeError(f"{source}: a fragment may only add apps and insecure origins; "
                              f"unexpected keys {sorted(extra)}")
    ch = frag.get("chromium") or {}
    if not isinstance(ch, dict) or set(ch) - FRAGMENT_CHROMIUM_KEYS:
        raise StackMergeError(f"{source}: chromium: only insecure_origins_as_secure may be added")
    apps = frag.get("apps") or {}
    if not isinstance(apps, dict) or not apps:
        raise StackMergeError(f"{source}: apps: a fragment adds at least one app")
    for name, a in apps.items():
        if not isinstance(a, dict) or not a.get("base_url"):
            raise StackMergeError(f"{source}: apps.{name}: base_url is required")


def merge(base: dict[str, Any], fragments: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    """The base config with each fragment's apps and insecure origins added, in order."""
    out = dict(base)
    apps = dict(out.get("apps") or {})
    ch = dict(out.get("chromium") or {})
    origins = list(ch.get("insecure_origins_as_secure") or [])
    for source, frag in fragments:
        check_fragment(frag, source)
        for name, a in frag["apps"].items():
            if name in apps:
                raise StackMergeError(f"{source}: apps.{name} is already in the base stack config")
            apps[name] = a
        for o in (frag.get("chromium") or {}).get("insecure_origins_as_secure") or []:
            if o not in origins:
                origins.append(o)
    out["apps"] = apps
    if origins or "chromium" in out:
        ch["insecure_origins_as_secure"] = origins
        out["chromium"] = ch
    return out


def merge_files(base: Path | None, fragments: list[Path]) -> dict[str, Any]:
    data = _load(base) if base else {}
    users = data.get("users")
    if base and isinstance(users, dict) and users.get("passwords_file"):
        pf = Path(str(users["passwords_file"]))
        if not pf.is_absolute():  # relative to the base file, wherever the merged file goes
            data = {**data, "users": {**users, "passwords_file": str(Path(base).resolve().parent / pf)}}
    return merge(data, [(str(p), _load(p)) for p in fragments])


def write(out: Path, data: dict[str, Any], sources: list[str]) -> None:
    head = ("# Merged by `demo-videos stack-merge` (pipeline/demo_videos/stackmerge.py) from:\n"
            + "".join(f"#   {s}\n" for s in sources))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(head + yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    tmp.replace(out)
