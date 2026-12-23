"""Player: real VMs for the Player video, deployed through Caster.

Optional: it needs Proxmox. When Caster has no Environment Set "Proxmox" (seed/README.md,
"Proxmox"), `seed()` logs that it skipped and changes nothing, and the run still succeeds;
the Player video's `vms` scene then has no VMs to show.

What it creates:

- in Caster's "Proxmox demo" project (`seed/caster_proxmox.py`, which this module runs after:
  `demo-videos seed` runs the modules in `demo_videos.seeding.seed_order()`, alphabetical
  except where its SEED_AFTER says an app must wait for another, and neither module is in
  SEED_AFTER), the root directory **"player-vms"** (`DIRECTORY_ID`) with
  the Caster video's `seed/caster/demo-vms/main.tf` and `variables.tf` (the same files, read
  when the seed runs), and one workspace, "player", whose `player.auto.tfvars` (`TFVARS`, put
  back if edited) names the VMs `pl-demo-desktop` (Ubuntu Desktop, VMID 12201) and
  `pl-demo-server` (Alpine, 12202), in their own block (12200-12299), and registers them in
  Player on the team **SOC** of the view "Brightwater Ransomware Exercise" (`seed/player.py`:
  the team whose "Virtual Machines" tab the Player video opens);
- then, unless the workspace's state already has both VMs and both Player registrations, a
  Caster plan and apply of that workspace (a few minutes: two linked clones, started). The VMs
  stay up, so the Player video opens a live console with nothing run on camera.

Why through Caster: Caster already holds the Proxmox token and the Player service user's
password (Environment Sets "Proxmox" and "Player", seed/README.md), so whatever runs this
seed needs no credentials of its own, and a destroy removes the VMs and their Player
registrations together.

Not in any video's `seed:` list, so in no content hash: `demo-videos seed` with no `--app`
runs it, after `caster_proxmox` and `player`, and so does the Player video's seed stage
(`demo-videos seed --ensure player_vms`). A Player reset deletes
the view and its teams, but not the VMs in Player VM API: the next seed recreates the team
with the same id (`ids.seed_id("player", "team", "soc")`), and the VMs are on it again.

`reset()`: a Caster destroy of the workspace (the VMs and their registrations), then the
state emptied, the workspace and the directory deleted, and, as a backstop, any VM left in the
block with the prefix (`caster.proxmox_cleanup(vmids=VMIDS, prefix=VM_PREFIX)`, never a
template) deleted through the Proxmox API when the seed has `$PROXMOX_CREDENTIALS_DIR`. If
the destroy fails and there's no backstop, the reset stops with an error and deletes nothing.
"""

from __future__ import annotations

from typing import Any

from . import caster, caster_proxmox, ids
from .core import AppSeed, SeedError

CLIENT = "caster.ui"
SCOPE = "openid caster"
STACK_APP = "caster"

PROJECT_ID = caster_proxmox.PROJECT_ID
PROJECT_NAME = caster_proxmox.PROJECT_NAME
DIRECTORY_ID = ids.seed_id("caster", "directory", "proxmox-demo", "player-vms")
DIRECTORY_NAME = "player-vms"
WORKSPACE_NAME = "player"
TFVARS_NAME = "player.auto.tfvars"

#: The Player video's VMs: their own block and prefix (the Caster video's are 12100-12199,
#: "bw-demo-"), so neither reset touches the other's.
VMIDS = range(12200, 12300)
VM_PREFIX = "pl-demo-"
VM_IDS = {"desktop": 12201, "server": 12202}
#: The Player team whose VM list gets them: SOC of "Brightwater Ransomware Exercise".
TEAM_KEY = "soc"
PLAYER_TEAM_ID = ids.seed_id("player", "team", TEAM_KEY)

TFVARS = f"""\
# The Player video's VMs (seed/player_vms.py; put back by every seed run)
name_prefix    = "{VM_PREFIX}"
vm_ids         = {{ desktop = {VM_IDS["desktop"]}, server = {VM_IDS["server"]} }}
player_team_id = "{PLAYER_TEAM_ID}" # Brightwater Ransomware Exercise > SOC
"""

#: What the workspace's state has once applied (Caster's resource addresses).
EXPECTED = tuple(f'{kind}.vm["{key}"]' for kind in ("crucible_player_virtual_machine",
                                                       "proxmox_virtual_environment_vm") for key in VM_IDS)
PLAN_TIMEOUT_S = 300
APPLY_TIMEOUT_S = 900


def backstop(s: AppSeed) -> int | None:
    return caster.proxmox_cleanup(s, vmids=VMIDS, prefix=VM_PREFIX)


def workspace(s: AppSeed) -> dict[str, Any] | None:
    for w in s.api.get(f"/api/directories/{DIRECTORY_ID}/workspaces") or []:
        if w["name"] == WORKSPACE_NAME:
            return w
    return None


def _check_sets(s: AppSeed) -> None:
    """Both Environment Sets must be on "Proxmox demo" (seed/caster_proxmox.py assigns them):
    without them the run would fail inside Terraform, minutes later."""
    sets = s.api.get("/api/environment-sets") or []
    for name in caster.ENVIRONMENT_SET_NAMES:
        es = next((x for x in sets if str(x.get("name") or "").strip().lower() == name.lower()), None)
        if es is None:
            raise SeedError(f"Caster has no Environment Set {name!r} (seed/README.md, \"Proxmox\"): "
                            "the Player video's VMs can't be deployed")
        if PROJECT_ID not in {str(p.get("projectId") or p.get("id") or "").lower() for p in es.get("projects") or []}:
            raise SeedError(f"the Environment Set {name!r} isn't on project {PROJECT_NAME!r}: run "
                            "demo-videos seed --app caster_proxmox first")


def seed(s: AppSeed) -> None:
    if not caster_proxmox.proxmox_configured(s):
        s.log(caster_proxmox.skip_message("the Player video's VMs"))
        return
    if s.api.find(f"/api/projects/{PROJECT_ID}") is None:
        raise SeedError(f"no Caster project {PROJECT_NAME!r}: run demo-videos seed --app caster_proxmox first")
    files = caster.demo_files()
    s.ensure_by_id("directory", DIRECTORY_NAME,
                   {"id": DIRECTORY_ID, "name": DIRECTORY_NAME, "projectId": PROJECT_ID, "parentId": None},
                   path=f"/api/directories/{DIRECTORY_ID}", create="/api/directories",
                   compare=["name", "projectId", "parentId"])
    w = s.ensure("workspace", WORKSPACE_NAME, {"name": WORKSPACE_NAME, "directoryId": DIRECTORY_ID},
                 existing=workspace(s), create="/api/workspaces", compare=["name"])
    items = s.api.get(f"/api/directories/{DIRECTORY_ID}/files") or []
    caster._files(s, DIRECTORY_ID, files, items=items)
    caster._files(s, DIRECTORY_ID, {TFVARS_NAME: TFVARS}, workspace_id=w["id"], items=items,
                  workspace_name=WORKSPACE_NAME)
    deploy(s, w)


def deploy(s: AppSeed, w: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Plan and apply the workspace unless its state already has every EXPECTED resource.
    Returns the applied run, or None when nothing had to run."""
    w = w or workspace(s)
    if w is None:
        raise SeedError(f"no Caster workspace {DIRECTORY_NAME}/{WORKSPACE_NAME}: run demo-videos seed --app player_vms")
    have = set(caster._addresses(s, w["id"]))
    if all(a in have for a in EXPECTED):
        s.stats.unchanged += 1
        return None
    _check_sets(s)
    caster._close_runs(s, w["id"])
    s.log(f"apply: {DIRECTORY_NAME}/{WORKSPACE_NAME} (the Player video's VMs "
          f"{', '.join(VM_PREFIX + k for k in VM_IDS)}; missing {sorted(set(EXPECTED) - have)})")
    run = s.api.post("/api/runs", {"workspaceId": w["id"], "isDestroy": False})
    run = caster.wait_run(s, run["id"], ("Planned", "Applied"), PLAN_TIMEOUT_S)
    if run.get("status") != "Applied":
        s.api.post(f"/api/runs/{run['id']}/actions/apply")
        run = caster.wait_run(s, run["id"], ("Applied",), APPLY_TIMEOUT_S)
    s.stats.created += 1
    return run


def reset(s: AppSeed) -> None:
    if s.api.find(f"/api/directories/{DIRECTORY_ID}") is not None:
        for w in s.api.get(f"/api/directories/{DIRECTORY_ID}/workspaces") or []:
            caster._empty_state(s, w["id"], w["name"], backstop=backstop)
            s.delete("workspace", f"{DIRECTORY_NAME}/{w['name']}", f"/api/workspaces/{w['id']}")
        s.delete("directory", DIRECTORY_NAME, f"/api/directories/{DIRECTORY_ID}")
    backstop(s)  # anything a destroy missed
