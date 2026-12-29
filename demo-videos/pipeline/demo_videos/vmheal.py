"""Self-healing for seeds that create real VMs through Caster: orphan VMs adopted before an apply.

Why: a Caster run of `player-vms/player` that clones VMs 12201 `pl-demo-desktop` and 12202
`pl-demo-server` on Proxmox can be cut off before Terraform saves its state. Every later apply
then fails with
"unable to create VM 12201: config file already exists", and so does the seed stage of every
video that ensures `player_vms` (gallery, platform, player, steamfitter).

What it does, before `seed/player_vms.py`'s `deploy()` plans an apply: for each of the seed's
VMs (`VM_IDS`, named `VM_PREFIX + key`, VMIDs in `VMIDS`) whose
`proxmox_virtual_environment_vm` address is missing from the workspace's state, it asks Caster
to `terraform import` it (`POST /api/workspaces/{id}/resources/actions/import`, id
`<node>/<vmid>`). Then:

- no such VM on Proxmox: the import fails, nothing changed, the apply creates it as usual;
- imported, and the state's attributes say it's ours (the expected name and VMID, not a
  template): it's tainted, so the apply replaces it, destroying the orphan and cloning a
  fresh VM from the template with the workspace's config (a half-made clone isn't kept);
- imported but not ours (another name, a template): it's removed from the state again
  (`state rm` leaves the VM alone) and the seed fails with a message. Nothing is deleted.

Only the seed's own addresses and VMIDs are ever imported, so no other name or range is
touched.

Why through Caster and not the Proxmox API: Caster already holds the Proxmox token (the
Environment Set "Proxmox", seed/README.md) and is what manages these VMs, so the machine
that runs the seed needs no Proxmox credentials of its own (the optional backstop,
`$PROXMOX_CREDENTIALS_DIR`, is never needed here). An import is also the Terraform way
to reconcile: after it the VM is in the state, and the next destroy (a seed `--reset`) removes
it together with its Player registration.

Kept out of `seed/` and `seeding.py` on purpose: `seed/player_vms.py` is in the footage
fingerprint of every video that seeds `player` (fingerprint._seed_files globs `seed/player_*.py`),
and `seeding.py` is a recorder module; this file is in neither, so no content hash changes.
`seedretry.run()` (what `demo-videos seed` and the render's seed stage run) installs the hook
for the duration of a seed with `installed()`.
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import ModuleType
from typing import Any

#: Seed modules whose `deploy(s, w)` gets the orphan check, and the Terraform resource type
#: and name of their VMs (`<type>.<name>["<key>"]`, keyed as the module's VM_IDS).
HEALED: dict[str, tuple[str, str]] = {
    "player_vms": ("proxmox_virtual_environment_vm", "vm"),
}

DEFAULT_NODE = "pve"


def vm_address(kind: str, name: str, key: str) -> str:
    return f'{kind}.{name}["{key}"]'


def node_of(mod: ModuleType, caster: ModuleType) -> str:
    """The Proxmox node the workspace's VMs are on: `node` in the module's tfvars, else the
    default of `variable "node"` in the demo-vms files, else "pve"."""
    tfvars = getattr(mod, "TFVARS", "") or ""
    m = re.search(r'^\s*node\s*=\s*"([^"]+)"', tfvars, re.M)
    if m:
        return m.group(1)
    try:
        variables = caster.demo_files().get("variables.tf", "")
    except Exception:  # noqa: BLE001 - the files are read from disk; fall back to the default
        variables = ""
    m = re.search(r'variable\s+"node"\s*\{[^}]*?default\s*=\s*"([^"]+)"', variables, re.S)
    return m.group(1) if m else DEFAULT_NODE


def _attributes(s: Any, workspace_id: str, address: str) -> dict[str, Any]:
    """A state resource's attributes (Caster answers a single resource with them)."""
    r = s.api.get(f"/api/workspaces/{workspace_id}/resources/{urllib.parse.quote(address, safe='')}") or {}
    attrs = r.get("attributes")
    return attrs if isinstance(attrs, dict) else {}


def _is_ours(attrs: dict[str, Any], name: str, vmid: int) -> str | None:
    """None when the imported VM is the seed's own, else why not."""
    if str(attrs.get("name") or "") != name:
        return f"named {attrs.get('name')!r}, not {name!r}"
    try:
        if int(attrs.get("vm_id")) != vmid:
            return f"VMID {attrs.get('vm_id')!r}, not {vmid}"
    except (TypeError, ValueError):
        return f"VMID {attrs.get('vm_id')!r}, not {vmid}"
    if attrs.get("template") in (True, 1, "1", "true"):
        return "a template"
    return None


def adopt_orphans(s: Any, w: dict[str, Any], mod: ModuleType, caster: ModuleType,
                  kind: str = "proxmox_virtual_environment_vm", name: str = "vm") -> list[str]:
    """Import, check and taint the seed's VMs that are on Proxmox but not in the workspace's
    state (see the module docstring). Returns the addresses tainted (to be replaced by the
    apply). Raises the seed's SeedError when an imported VM isn't the seed's own."""
    wid = w["id"]
    have = set(caster._addresses(s, wid))
    missing = [(k, vmid) for k, vmid in mod.VM_IDS.items()
               if vm_address(kind, name, k) not in have and vmid in mod.VMIDS]
    if not missing:
        return []
    caster._close_runs(s, wid)  # Caster runs one operation per workspace at a time
    node = node_of(mod, caster)
    adopted: list[str] = []
    for key, vmid in missing:
        address, vm_name = vm_address(kind, name, key), f"{mod.VM_PREFIX}{key}"
        try:
            res = s.api.post(f"/api/workspaces/{wid}/resources/actions/import",
                             {"resourceAddress": address, "resourceId": f"{node}/{vmid}"}) or {}
        except Exception as e:  # noqa: BLE001 - the apply that follows reports the real problem
            s.log(f"orphan check: import of VM {vmid} not possible ({type(e).__name__}: {str(e)[:160]}); "
                  "applying as is")
            continue
        if address not in set(caster._addresses(s, wid)):
            first = next((str(x).strip().splitlines()[0] for x in res.get("errors") or [] if str(x).strip()), "")
            s.log(f"orphan check: no VM {vmid} on Proxmox to adopt"
                  f"{f' (import: {first[:160]})' if first else ''}")
            continue
        why = _is_ours(_attributes(s, wid, address), vm_name, vmid)
        if why is not None:
            s.api.post(f"/api/workspaces/{wid}/resources/actions/remove", {"resourceAddresses": [address]})
            raise mod.SeedError(f"VM {vmid} on Proxmox is in the seed's block but {why}: it isn't the "
                                f"seed's {vm_name}, so it was left alone (and taken out of the state again); "
                                "move or delete it, then seed again")
        s.api.post(f"/api/workspaces/{wid}/resources/actions/taint",
                   {"selectAll": False, "resourceAddresses": [address]})
        s.log(f"orphan check: VM {vmid} {vm_name} was on Proxmox but not in the state (an apply cut "
              "off before it saved): imported and tainted, so the apply replaces it")
        s.stats.updated += 1
        adopted.append(address)
    return adopted


def healing_deploy(mod: ModuleType, caster: ModuleType, deploy: Callable[..., Any],
                   kind: str, name: str) -> Callable[..., Any]:
    def wrapped(s: Any, w: dict[str, Any] | None = None) -> Any:
        w = w or mod.workspace(s)
        if w is not None:
            adopt_orphans(s, w, mod, caster, kind, name)
        return deploy(s, w)

    wrapped.__wrapped__ = deploy  # type: ignore[attr-defined]
    wrapped.vmheal = True  # type: ignore[attr-defined]
    return wrapped


@contextmanager
def installed(pkg: ModuleType) -> Iterator[None]:
    """Within the block, the HEALED seed modules' `deploy` checks for orphans first."""
    restore: list[tuple[ModuleType, Callable[..., Any]]] = []
    try:
        available = set(pkg.available())
        caster = pkg.module("caster") if "caster" in available else None
        for app, (kind, name) in HEALED.items():
            if caster is None or app not in available:
                continue
            mod = pkg.module(app)
            deploy = getattr(mod, "deploy", None)
            if deploy is None or getattr(deploy, "vmheal", False):
                continue
            mod.deploy = healing_deploy(mod, caster, deploy, kind, name)
            restore.append((mod, deploy))
    except Exception:  # noqa: BLE001 - a broken module fails its own seed, not every seed
        pass
    try:
        yield
    finally:
        for mod, deploy in restore:
            mod.deploy = deploy
