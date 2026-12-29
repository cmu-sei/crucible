"""Caster: the "Proxmox demo" project, which gets the Proxmox credentials.

Optional: it needs Proxmox. When Caster has no Environment Set "Proxmox" (you haven't set
Proxmox up for Caster: seed/README.md, "Proxmox"), `seed()` logs that it skipped and changes
nothing, and the run still succeeds.

What it creates:

- **"Proxmox demo"** (`PROJECT_ID`), directory "alpine-vm" (`DIRECTORY_ID`) with
  `caster/alpine-vm/main.tf` and `variables.tf` from the demo-videos root (read when the seed runs,
  so the project always has the files as merged), and one workspace, "demo", whose
  `terraform.auto.tfvars` picks VMID 12800 and a placeholder SSH key.
- The assignments: the Environment Sets "Proxmox" and "Player" (which you create in Caster,
  seed/README.md; Caster can't seed assignments) and the inventory connection "proxmox" go to
  this project. The seed only adds assignments: on a shared Caster, other projects may need
  the sets, so it never takes them off anything. It logs a warning that names each other
  project and project group with a set (all but this one and the Caster video's "Brightwater
  Exercise Network", which `seed/caster.py` assigns them to for its real "demo-vms"
  directory), since their runs get the Proxmox token or the Player service user's password.
  "Player" (the cmu-sei/crucible provider's settings) is what `seed/player_vms.py`'s
  directory "player-vms" in this project needs; a Caster without it is only a warning here.

Not on camera and not in any video's `seed:` list, so no video's content hash includes this
file. It's a module of its own (not part of `seed/caster.py`) for that reason: the Caster
video hashes `seed/caster.py`. `demo-videos seed` with no `--app` seeds it; the Caster
video's `seed --reset --app caster` never touches it.

Owned: the project, the directory, main.tf and variables.tf (their content is put back), the
workspace "demo". Not owned: anything else made in the project, and the workspace's
`terraform.auto.tfvars` once it exists (edit it to use your own key and VMID; the seed only
creates it when it's missing, and only ever changes one thing in it: the all-zero placeholder
key it once wrote, `RETIRED_KEY`, becomes `PLACEHOLDER_KEY`). `reset()` deletes the project, unless a workspace still has
resources in its state (real VMs: destroy them first), and then it changes nothing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import ids
from .core import AppSeed, SeedError

CLIENT = "caster.ui"
SCOPE = "openid caster"
STACK_APP = "caster"

#: The names of the Environment Sets and the inventory connection you create in Caster
#: (seed/README.md, "Proxmox"; the tests check they agree with seed/caster.py).
ENVIRONMENT_SET_NAME = "Proxmox"
PLAYER_SET_NAME = "Player"
CONNECTION_NAME = "proxmox"

PROJECT_ID = ids.seed_id("caster", "project", "proxmox-demo")
#: The projects the seed gives the sets: this one and the Caster video's (seed/caster.py). Any
#: other project or group with them is logged as a warning, and kept.
ALLOWED_PROJECTS = {PROJECT_ID: "Proxmox demo", ids.CASTER_NETWORK_PROJECT: "Brightwater Exercise Network"}
PROJECT_NAME = "Proxmox demo"
PROJECT_DESCRIPTION = ("One Alpine VM on the project's Proxmox share (caster/alpine-vm), with the "
                       "Proxmox Environment Set.")
DIRECTORY_ID = ids.seed_id("caster", "directory", "proxmox-demo", "alpine-vm")
DIRECTORY_NAME = "alpine-vm"
WORKSPACE_NAME = "demo"
TFVARS_NAME = "terraform.auto.tfvars"

#: caster/alpine-vm at the demo-videos root: the files the directory holds.
SOURCE_DIR = Path(__file__).resolve().parent.parent / "caster" / "alpine-vm"
SOURCE_FILES = ("main.tf", "variables.tf")

#: A real ed25519 public key whose private half was discarded when it was made (ssh-keygen),
#: so nobody can sign in with it. Not the all-zero key: that's a small-order point, and
#: signatures for it can be forged.
PLACEHOLDER_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJz2S82yttDN8avDbp1WR6CIzw/m7iDbHjYUO8qm6GvH placeholder"
#: The placeholder the seed wrote before (the all-zero key, forgeable). A workspace tfvars
#: that still has it gets PLACEHOLDER_KEY in its place, and nothing else changes.
RETIRED_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA placeholder"

TFVARS = f"""\
# This workspace's variables (caster/alpine-vm/README.md). The seed creates this file once and
# never changes it: put your own SSH public key here, and a free VMID in 12000-12899.
vm_id          = 12800
vm_name        = "caster-demo"
ssh_public_key = "{PLACEHOLDER_KEY}"
"""


def source_files() -> dict[str, str]:
    out = {}
    for name in SOURCE_FILES:
        p = SOURCE_DIR / name
        if not p.is_file():
            raise SeedError(f"{p} is missing: the Proxmox demo's files come from caster/alpine-vm/")
        out[name] = p.read_text(encoding="utf-8")
    return out


def _environment_set(s: AppSeed, name: str = ENVIRONMENT_SET_NAME, required: bool = True,
                     quiet: bool = False) -> dict[str, Any] | None:
    sets = s.api.get("/api/environment-sets") or []
    found = [x for x in sets if str(x.get("name") or "").strip().lower() == name.lower()]
    if not found:
        msg = (f"Caster has no Environment Set {name!r}: create it in Caster "
               "(seed/README.md, \"Proxmox\")")
        if required:
            raise SeedError(msg)
        if not quiet:
            s.log(f"WARNING: {msg}")
        return None
    return found[0]


def _save(s: AppSeed, f: dict[str, Any], content: str) -> None:
    """Save a file's new content: Caster only takes changes from the lock holder."""
    fid = f["id"]
    s.stats.updated += 1
    if f.get("lockedById"):
        s.api.post(f"/api/files/{fid}/actions/force-unlock")
    s.api.post(f"/api/files/{fid}/actions/lock")
    try:
        s.api.put(f"/api/files/{fid}", {"name": f["name"], "content": content})
    finally:
        s.api.post(f"/api/files/{fid}/actions/unlock")


def _files(s: AppSeed, wanted: dict[str, str], workspace_id: str) -> None:
    items = [f for f in s.api.get(f"/api/directories/{DIRECTORY_ID}/files") or [] if not f.get("isDeleted")]
    shared = {f["name"]: f for f in items if not f.get("workspaceId")}
    for name, content in wanted.items():
        f = shared.get(name)
        if f is not None and f.get("content") is None:
            f = s.api.get(f"/api/files/{f['id']}")
        if f is not None and (f.get("content") or "") != content:
            s.log(f"~ file {name}: content")
            _save(s, f, content)
            continue
        s.ensure("file", name, {"name": name, "content": content, "directoryId": DIRECTORY_ID},
                 existing=f, create="/api/files", compare=["name", "content"])
    mine = [f for f in items if str(f.get("workspaceId") or "").lower() == workspace_id.lower()]
    tfvars = next((f for f in mine if f["name"] == TFVARS_NAME), None)
    if tfvars is not None:
        # the user's file, but for the retired placeholder key, which the seed put there
        if tfvars.get("content") is None:
            tfvars = s.api.get(f"/api/files/{tfvars['id']}")
        if RETIRED_KEY in (tfvars.get("content") or ""):
            _swap_retired_key(s, tfvars)
        else:
            s.stats.unchanged += 1
    else:
        s.ensure("file", f"{TFVARS_NAME} in workspace {WORKSPACE_NAME}",
                 {"name": TFVARS_NAME, "content": TFVARS, "directoryId": DIRECTORY_ID,
                  "workspaceId": workspace_id}, existing=None, create="/api/files")


def _swap_retired_key(s: AppSeed, f: dict[str, Any]) -> None:
    """Swap the retired placeholder key for PLACEHOLDER_KEY in the workspace's own tfvars file,
    which is the user's: never take another user's lock, and swap it in the content as it is
    once the seed holds the lock, so an edit saved meanwhile survives."""
    fid, where = f["id"], f"file {TFVARS_NAME} in workspace {WORKSPACE_NAME}"
    if f.get("lockedById"):
        s.log(f"! {where}: has the retired placeholder SSH key, but it's locked (someone is editing "
              "it): left alone; the next seed swaps it")
        return
    s.api.post(f"/api/files/{fid}/actions/lock")
    try:
        latest = s.api.get(f"/api/files/{fid}") or {}
        content = latest.get("content") or ""
        if RETIRED_KEY not in content:
            s.stats.unchanged += 1
            return
        s.api.put(f"/api/files/{fid}", {"name": latest.get("name") or TFVARS_NAME,
                                        "content": content.replace(RETIRED_KEY, PLACEHOLDER_KEY)})
        s.stats.updated += 1
        s.log(f"~ {where}: retired placeholder SSH key replaced; apply the workspace again for a VM "
              "made with it (caster/alpine-vm/README.md)")
    finally:
        s.api.post(f"/api/files/{fid}/actions/unlock")


def _set_changes(s: AppSeed, es: dict[str, Any]) -> list[dict[str, Any]]:
    """Put the set on this project. Never takes it off another project or group (on a shared
    Caster, they may be real projects that need it): logs a warning that names every project
    and project group but ALLOWED_PROJECTS that has it, since their runs get its secrets."""
    name, set_id = es.get("name"), es["id"]
    projects = {str(p.get("projectId") or p.get("id") or "").lower() for p in es.get("projects") or []}
    changes: list[dict[str, Any]] = []
    if PROJECT_ID not in projects:
        s.log(f"+ Environment Set {name!r} on project {PROJECT_NAME!r}")
        s.stats.created += 1
        changes.append({"operation": "Add", "projectId": PROJECT_ID, "environmentSetId": set_id})
    else:
        s.stats.unchanged += 1
    others = [f"project {p.get('name')!r}" for p in es.get("projects") or []
              if str(p.get("projectId") or p.get("id") or "").lower() not in ALLOWED_PROJECTS]
    others += [f"project group {g.get('name')!r}" for g in es.get("projectGroups") or []]
    if others:
        s.log(f"WARNING: Environment Set {name!r} is also on {', '.join(others)}: their runs get its "
              f"secrets too; the seed leaves them as they are")
    return changes


def _assignments(s: AppSeed) -> None:
    changes = _set_changes(s, _environment_set(s))
    player = _environment_set(s, PLAYER_SET_NAME, required=False)
    if player is not None:
        changes += _set_changes(s, player)

    connections = s.api.get(f"/api/projects/{PROJECT_ID}/inventory/connections") or []
    if any(str(c.get("name") or "").lower() == CONNECTION_NAME for c in connections):
        s.stats.unchanged += 1
    else:
        s.log(f"+ inventory connection {CONNECTION_NAME!r} on project {PROJECT_NAME!r}")
        s.stats.created += 1
        changes.append({"operation": "Add", "projectId": PROJECT_ID, "connectionName": CONNECTION_NAME})
    if changes:
        s.api.post("/api/assignments", {"changes": changes})


def proxmox_configured(s: AppSeed) -> bool:
    """Whether Caster has the Environment Set "Proxmox". Without it the Proxmox demo, and the
    Player video's VMs (seed/player_vms.py), are skipped: they are optional."""
    return _environment_set(s, required=False, quiet=True) is not None


def skip_message(what: str) -> str:
    return f"no Caster Environment Set {ENVIRONMENT_SET_NAME!r}: {what} skipped; see seed/README.md, \"Proxmox\""


def seed(s: AppSeed) -> None:
    if not proxmox_configured(s):
        s.log(skip_message(f"project {PROJECT_NAME!r}"))
        return
    files = source_files()
    s.ensure_by_id("project", repr(PROJECT_NAME),
                   {"id": PROJECT_ID, "name": PROJECT_NAME, "description": PROJECT_DESCRIPTION},
                   path=f"/api/projects/{PROJECT_ID}", create="/api/projects",
                   compare=["name", "description"])
    s.ensure_by_id("directory", DIRECTORY_NAME,
                   {"id": DIRECTORY_ID, "name": DIRECTORY_NAME, "projectId": PROJECT_ID, "parentId": None},
                   path=f"/api/directories/{DIRECTORY_ID}", create="/api/directories",
                   compare=["name", "projectId", "parentId"])
    have = {w["name"]: w for w in s.api.get(f"/api/directories/{DIRECTORY_ID}/workspaces") or []}
    w = s.ensure("workspace", WORKSPACE_NAME, {"name": WORKSPACE_NAME, "directoryId": DIRECTORY_ID},
                 existing=have.get(WORKSPACE_NAME), create="/api/workspaces", compare=["name"])
    _files(s, files, str(w["id"]))
    _assignments(s)


def reset(s: AppSeed) -> None:
    if s.api.find(f"/api/projects/{PROJECT_ID}") is None:
        return
    for d in s.api.get(f"/api/projects/{PROJECT_ID}/directories") or []:
        for w in s.api.get(f"/api/directories/{d['id']}/workspaces") or []:
            if s.api.get(f"/api/workspaces/{w['id']}/resources") or []:
                s.log(f"reset: workspace {w['name']} still has resources (VMs on Proxmox): destroy "
                      f"them first; {PROJECT_NAME!r} is kept")
                return
    s.delete("project", repr(PROJECT_NAME), f"/api/projects/{PROJECT_ID}")
