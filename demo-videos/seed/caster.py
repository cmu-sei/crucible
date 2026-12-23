"""Caster: two projects, each a directory tree of Terraform files with one workspace per team.

What it creates (docs/storyboards/caster.md):

- **"Brightwater Exercise Network"** (ids.CASTER_NETWORK_PROJECT), the project the Caster
  video shows: real HCL for an exercise network on Proxmox, written for the `bpg/proxmox`
  provider (0.106.0) and the `cmu-sei/crucible` provider (~> 2.5, which registers the VMs in
  Player), modelled on the Caster projects `cmu-sei/crucible-development` seeds
  (`scripts/setup-crucible-proxmox.sh`: projects 1 and 2 and the routed topology). The root
  directory "exercise-network" holds what every team shares (`providers.tf`, `range.tf`,
  `variables.tf`); its child "team-network" the team's networks and VMs (`network.tf`,
  `router.tf`, `workstations.tf`, `cloud-init.tf`, `servers.tf`, `player.tf`), and the
  workspaces `soc`, `plant-ot` and `incident-command`, each with its `team.auto.tfvars`.
  That tree needs a whole range and those provider versions, so it is never planned: the
  video shows its files, workspaces and variables only.
  Beside it, the root directory **"demo-vms"** (`DEMO_DIR_ID`) is real and runs: `main.tf`
  and `variables.tf` from `seed/caster/demo-vms/` (bpg/proxmox 0.125.0, the version Caster's
  mirror has) clone one Ubuntu Desktop (`bw-demo-desktop`, VMID 12101) and one Alpine server
  (`bw-demo-server`, 12102) from two Proxmox templates (seed/README.md, "Proxmox") onto
  the bridge in `variables.tf`, and registers
  both in Player (`cmu-sei/crucible` 2.8.0, `crucible_player_virtual_machine`) on the team
  Plant OT of the view "Brightwater Ransomware Exercise", with one workspace, "demo" (no
  tfvars: every variable has a default). The project gets the Environment Sets "Proxmox"
  (the Proxmox endpoint and token) and "Player" (Player's APIs and the service user's
  sign-in), which the seed (re)assigns every run; `seed/caster_proxmox.py` keeps them on this
  project and "Proxmox demo" only. (The Player video's own VMs come from the same files in
  "Proxmox demo": `seed/player_vms.py`.)
- **"Brightwater"** (ids.CASTER_PROJECT), the null-resource range that Alloy's event template
  launches (ids.CASTER_DIRECTORY, "team-range"): `brightwater/versions.tf` and
  `variables.tf`, and in "team-range" one file per network of `null_resource`s and a
  `random_password`, plus the same three team workspaces. Its variables have **defaults**
  (team "team", octet 10), so a workspace that Alloy creates, which sets none of them, plans
  and applies. (A `local_file` would be planned again on every run: each run gets a fresh
  working directory.) It isn't on camera in the Caster video.

Workspaces start empty (no state, no runs). `reset()` empties every workspace's state and
deletes both projects. A workspace whose state has real VMs (`proxmox_*` resources: the
demo-vms workspace after an apply; and `crucible_*`: their Player registrations) is destroyed first, with a Caster destroy run, before
anything empties its state or deletes it; then, as a backstop, `proxmox_cleanup()` deletes
any VM left in the video's block (VMIDs 12100-12199, names starting "bw-demo-", never a
template) through the Proxmox API, when the seed has Proxmox credentials (the directory
`$PROXMOX_CREDENTIALS_DIR`: seed/README.md, "Proxmox"). If the destroy fails and there's no
backstop, the reset stops with an error and deletes nothing.

Without Proxmox (Caster has no Environment Set "Proxmox"), the seed still makes every project,
directory, file and workspace, and logs a warning: only the demo-vms runs can't work.

Scene helpers: `fresh_file()` (a file with no version history, as seeded and unlocked),
`reset_workspace()` and `apply_workspace()` (for "team-range": empty state and no runs; plan
and apply through the API); for demo-vms, `plan_demo_vms()`, `apply_demo_vms()`,
`destroy_demo_vms()` and `reset_demo_vms()`.
"""

from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import ids
from .core import AppSeed, SeedError

CLIENT = "caster.ui"
SCOPE = "openid caster"

#: Caster's built-in project role "Manager".
PROJECT_ROLE_MANAGER = "1a3f26cd-9d99-4b98-b914-12931e786198"
PROJECT_MANAGERS = ("planner",)
TFVARS_NAME = "team.auto.tfvars"


@dataclass(frozen=True)
class Tree:
    """One Caster project: its directories (id, name, parent id), their files, and the
    directory whose workspaces are the teams'."""

    project_id: str
    name: str
    description: str
    dirs: tuple[tuple[str, str, str | None], ...]
    files: dict[str, dict[str, str]]
    workspace_dir: str
    workspaces: dict[str, str] = field(default_factory=dict)  # team key -> workspace name
    tfvars: Any = None  # team key -> the workspace's team.auto.tfvars
    #: directory id -> its workspaces (no tfvars), for directories other than workspace_dir
    more_workspaces: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: the project gets the Environment Set "Proxmox" (real VMs)
    proxmox: bool = False


#: team key -> (workspace name, number). Workspace names are Terraform workspace names; the
#: number is the second octet of the team's addresses (10.<n>.0.0/16) in both projects.
WORKSPACES: dict[str, tuple[str, int]] = {"soc": ("soc", 11), "plant-ot": ("plant-ot", 12),
                                          "incident-command": ("incident-command", 13)}


# -- "Brightwater Exercise Network": the exercise network on Proxmox (on camera) -----------

NET_PROJECT_ID = ids.CASTER_NETWORK_PROJECT
NET_PROJECT_NAME = "Brightwater Exercise Network"
NET_PROJECT_DESCRIPTION = "Each team's copy of the exercise network, on the range's Proxmox cluster."
NET_ROOT_DIR_ID = ids.seed_id("caster", "directory", "exercise-network")
NET_ROOT_DIR_NAME = "exercise-network"
NET_TEAM_DIR_ID = ids.seed_id("caster", "directory", "team-network")
NET_TEAM_DIR_NAME = "team-network"

PROVIDERS_TF = """\
terraform {
  required_version = ">= 1.9"

  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "0.106.0"
    }
    crucible = {
      source  = "cmu-sei/crucible"
      version = "~> 2.5"
    }
  }
}

# Endpoint and API token come from the project's environment:
# PROXMOX_VE_ENDPOINT and PROXMOX_VE_API_TOKEN.
provider "proxmox" {
  insecure = false

  # cloud-init snippets are uploaded to the node over SSH
  ssh {
    agent    = false
    username = "terraform"
  }
}

# Registers the VMs in Player (SEI_CRUCIBLE_* environment variables).
provider "crucible" {
  client_scopes = ["player", "player-vm"]
}
"""

RANGE_TF = """\
# Range-wide settings: the same for every team
locals {
  node_name = "pve-01"
  datastore = "local-lvm"
  sdn_zone  = "range"

  # VM ids of the templates that team VMs are cloned from
  templates = {
    router  = 9000 # Debian 12 router
    desktop = 9001 # Debian 12 XFCE workstation
    server  = 9002 # Debian 12 cloud image
  }

  # The team's address block: 10.<team_number>.0.0/16
  prefix = "10.${var.team_number}"
}
"""

NET_VARIABLES_TF = """\
# Set for each team in its workspace (team.auto.tfvars)
variable "team_name" {
  description = "Short team name, used in VM and network names"
  type        = string
}

variable "team_number" {
  description = "Second octet of the team's addresses"
  type        = number
}

variable "player_team_id" {
  description = "The Player team that sees these VMs"
  type        = string
}

variable "workstation_count" {
  description = "How many workstations the team gets"
  type        = number
  default     = 3
}

# Set by Alloy when it launches an exercise
variable "user_id" {
  type    = string
  default = null
}
"""

NETWORK_TF = """\
# The team's own networks: one SDN vnet per segment
locals {
  segments = {
    users   = 10 # workstations: 10.<team>.10.0/24
    servers = 20 # servers:      10.<team>.20.0/24
  }
}

# Applies the vnets' removal on destroy; every vnet depends on it.
resource "proxmox_sdn_applier" "finalizer" {
  on_create = false
}

resource "proxmox_sdn_vnet" "segment" {
  for_each = local.segments

  id    = "t${var.team_number}${each.value}"
  zone  = local.sdn_zone
  alias = "${var.team_name}-${each.key}"

  depends_on = [proxmox_sdn_applier.finalizer]
}

# Makes the vnets exist on the node before any VM attaches to them.
resource "proxmox_sdn_applier" "apply" {
  on_destroy = false

  lifecycle {
    replace_triggered_by = [proxmox_sdn_vnet.segment]
  }

  depends_on = [proxmox_sdn_vnet.segment]
}
"""

ROUTER_TF = """\
# The team's router: one leg on the range uplink, one on each segment
resource "proxmox_virtual_environment_vm" "router" {
  name      = "${var.team_name}-router"
  node_name = local.node_name
  tags      = ["range", var.team_name]

  clone {
    vm_id = local.templates.router
  }

  cpu {
    cores = 1
  }

  memory {
    dedicated = 512
  }

  agent {
    enabled = true
  }

  # net0: the range uplink
  network_device {
    bridge = "vmbr0"
  }

  # net1, net2: the users and servers segments
  dynamic "network_device" {
    for_each = proxmox_sdn_vnet.segment
    content {
      bridge = network_device.value.id
    }
  }

  depends_on = [proxmox_sdn_applier.apply]
}
"""

WORKSTATIONS_MEMORY = "    dedicated = 4096\n"
WORKSTATIONS_TF = """\
# Team workstations, cloned from the desktop template
resource "proxmox_virtual_environment_vm" "workstation" {
  count     = var.workstation_count
  name      = format("%s-ws-%02d", var.team_name, count.index + 1)
  node_name = local.node_name
  tags      = ["range", var.team_name, "workstation"]

  clone {
    vm_id = local.templates.desktop
  }

  cpu {
    cores = 2
  }

  memory {
    dedicated = 4096
  }

  disk {
    datastore_id = local.datastore
    interface    = "scsi0"
    size         = 40
  }

  network_device {
    bridge = proxmox_sdn_vnet.segment["users"].id
  }

  # cloud-init: a fixed address on the users segment
  initialization {
    ip_config {
      ipv4 {
        address = "${local.prefix}.10.${101 + count.index}/24"
        gateway = "${local.prefix}.10.1"
      }
    }
  }

  depends_on = [proxmox_sdn_applier.apply]
}
"""

CLOUD_INIT_TF = """\
# The team's servers, and what cloud-init installs on each at first boot
locals {
  servers = {
    files    = { host = 10, packages = ["samba"] }
    intranet = { host = 20, packages = ["nginx"] }
  }
}

resource "proxmox_virtual_environment_file" "user_data" {
  for_each     = local.servers
  content_type = "snippets"
  datastore_id = "local"
  node_name    = local.node_name

  source_raw {
    file_name = "${var.team_name}-${each.key}.yaml"
    data      = <<-EOF
      #cloud-config
      hostname: ${var.team_name}-${each.key}
      timezone: America/New_York
      package_update: true
      packages: ${jsonencode(each.value.packages)}
    EOF
  }
}
"""

SERVERS_TF = """\
# Team servers, cloned from the cloud image template
resource "proxmox_virtual_environment_vm" "server" {
  for_each  = local.servers
  name      = "${var.team_name}-${each.key}"
  node_name = local.node_name
  tags      = ["range", var.team_name, "server"]

  clone {
    vm_id = local.templates.server
  }

  cpu {
    cores = 2
  }

  memory {
    dedicated = 2048
  }

  disk {
    datastore_id = local.datastore
    interface    = "scsi0"
    size         = 32
  }

  network_device {
    bridge = proxmox_sdn_vnet.segment["servers"].id
  }

  initialization {
    user_data_file_id = proxmox_virtual_environment_file.user_data[each.key].id
    ip_config {
      ipv4 {
        address = "${local.prefix}.20.${each.value.host}/24"
        gateway = "${local.prefix}.20.1"
      }
    }
  }

  depends_on = [proxmox_sdn_applier.apply]
}
"""

PLAYER_TF = """\
# Register every team VM in Player, so the team opens its consoles there
locals {
  team_vms = merge(
    { router = proxmox_virtual_environment_vm.router },
    { for i, vm in proxmox_virtual_environment_vm.workstation : "ws-${i + 1}" => vm },
    proxmox_virtual_environment_vm.server,
  )
}

resource "crucible_player_virtual_machine" "vm" {
  for_each   = local.team_vms
  name       = each.value.name
  team_ids   = [var.player_team_id]
  user_id    = var.user_id
  embeddable = true

  proxmox_vm_info {
    id   = each.value.vm_id
    node = local.node_name
  }
}
"""

#: team key -> workstations (the tfvars set it; the default is 3)
WORKSTATION_COUNTS = {"soc": 4, "plant-ot": 3, "incident-command": 2}


def net_tfvars(team: str) -> str:
    name, number = WORKSPACES[team]
    display = ids.TEAMS[team][0]
    return (f'team_name         = "{name}"\n'
            f"team_number       = {number}\n"
            f'player_team_id    = "{ids.seed_id("player", "team", team)}" # {display}\n'
            f"workstation_count = {WORKSTATION_COUNTS[team]}\n")


# -- "demo-vms": two real VMs on Proxmox, in the same project -----------------------------

#: A root directory of its own (not under exercise-network: Caster runs a workspace with its
#: parent directories' files too, and those name providers the stack can't install).
DEMO_DIR_ID = ids.seed_id("caster", "directory", "exercise-network", "demo-vms")
DEMO_DIR_NAME = "demo-vms"
DEMO_WORKSPACE = "demo"
DEMO_SOURCE = Path(__file__).resolve().parent / "caster" / "demo-vms"
DEMO_FILE_NAMES = ("main.tf", "variables.tf")
#: The VMIDs reserved for the video, and the prefix its VMs' names have. The backstop
#: deletes only VMs that match both (other tasks use the block too).
DEMO_VMIDS = range(12100, 12200)
DEMO_VM_PREFIX = "bw-demo-"
#: Resources in a workspace's state that are real (destroy before emptying the state): VMs
#: on Proxmox, and their registrations in Player.
REAL_RESOURCE_PREFIXES = ("proxmox_", "crucible_")
#: The Environment Sets you create in Caster (seed/README.md, "Proxmox"; seed/caster_proxmox.py
#: has the same names; the tests check they agree): the Proxmox
#: endpoint and token (bpg/proxmox), and Player's APIs and sign-in (cmu-sei/crucible).
ENVIRONMENT_SET_NAME = "Proxmox"
PLAYER_SET_NAME = "Player"
ENVIRONMENT_SET_NAMES = (ENVIRONMENT_SET_NAME, PLAYER_SET_NAME)


def demo_files() -> dict[str, str]:
    out = {}
    for name in DEMO_FILE_NAMES:
        p = DEMO_SOURCE / name
        if not p.is_file():
            raise SeedError(f"{p} is missing: demo-vms' files come from seed/caster/demo-vms/")
        out[name] = p.read_text(encoding="utf-8")
    return out


NETWORK = Tree(
    project_id=NET_PROJECT_ID, name=NET_PROJECT_NAME, description=NET_PROJECT_DESCRIPTION,
    dirs=((NET_ROOT_DIR_ID, NET_ROOT_DIR_NAME, None), (NET_TEAM_DIR_ID, NET_TEAM_DIR_NAME, NET_ROOT_DIR_ID),
          (DEMO_DIR_ID, DEMO_DIR_NAME, None)),
    files={
        NET_ROOT_DIR_ID: {"providers.tf": PROVIDERS_TF, "range.tf": RANGE_TF, "variables.tf": NET_VARIABLES_TF},
        NET_TEAM_DIR_ID: {"network.tf": NETWORK_TF, "router.tf": ROUTER_TF, "workstations.tf": WORKSTATIONS_TF,
                          "cloud-init.tf": CLOUD_INIT_TF, "servers.tf": SERVERS_TF, "player.tf": PLAYER_TF},
        DEMO_DIR_ID: demo_files(),
    },
    workspace_dir=NET_TEAM_DIR_ID,
    workspaces={team: name for team, (name, _n) in WORKSPACES.items()},
    tfvars=net_tfvars,
    more_workspaces={DEMO_DIR_ID: (DEMO_WORKSPACE,)},
    proxmox=True,
)


# -- "Brightwater": the null-resource range that Alloy launches (off camera) ---------------

PROJECT_ID = ids.CASTER_PROJECT
PROJECT_NAME = "Brightwater"
PROJECT_DESCRIPTION = "Team ranges for the Brightwater Steel Works ransomware exercise."
ROOT_DIR_ID = ids.seed_id("caster", "directory", "brightwater")
ROOT_DIR_NAME = "brightwater"
RANGE_DIR_ID = ids.CASTER_DIRECTORY
RANGE_DIR_NAME = "team-range"

VERSIONS_TF = """\
# Providers for every Brightwater team range.
terraform {
  required_providers {
    null   = { source = "hashicorp/null" }
    random = { source = "hashicorp/random" }
  }
}
"""

#: Defaults, so a workspace with no variables of its own plans: Alloy's launch creates a new
#: workspace in team-range and sets only view_id, user_id, username and exercise_id.
VARIABLES_TF = """\
variable "team_name" {
  description = "The team this range belongs to"
  type        = string
  default     = "team"
}

variable "team_octet" {
  description = "Second octet of the team's address block (10.x.0.0/16)"
  type        = number
  default     = 10
}
"""

BUSINESS_LAN_TF = """\
# Business LAN: the mill's office network
locals {
  business_hosts = {
    "bw-dc-01"   = 10
    "bw-mail-01" = 11
    "bw-file-01" = 12
  }
}

resource "null_resource" "office_host" {
  for_each = local.business_hosts
  triggers = {
    hostname = each.key
    address  = "10.${var.team_octet}.10.${each.value}"
    network  = "business"
  }
}
"""

ENGINEERING_TF = """\
# Engineering workstations, between the office and the plant floor
locals {
  engineering_hosts = {
    "eng-ws-01" = 21
    "eng-ws-02" = 22
    "eng-ws-03" = 23
  }
}

resource "null_resource" "eng_host" {
  for_each = local.engineering_hosts
  triggers = {
    hostname = each.key
    address  = "10.${var.team_octet}.20.${each.value}"
    network  = "engineering"
  }
}
"""

OT_NETWORK_TF = """\
# OT network: the hot strip mill's HMIs and the plant historian
locals {
  ot_hosts = {
    "hsm-hmi-01"   = 31
    "hsm-hmi-02"   = 32
    "historian-01" = 40
  }
}

resource "null_resource" "ot_host" {
  for_each = local.ot_hosts
  triggers = {
    hostname = each.key
    address  = "10.${var.team_octet}.30.${each.value}"
    network  = "ot"
  }
}

resource "random_password" "hmi_operator" {
  length  = 16
  special = false
}
"""

OUTPUTS_TF = """\
# The range inventory: every host and its address
output "hosts" {
  value = merge(
    { for k, r in null_resource.office_host : k => r.triggers.address },
    { for k, r in null_resource.eng_host : k => r.triggers.address },
    { for k, r in null_resource.ot_host : k => r.triggers.address },
  )
}
"""

#: directory id -> {file name: content}
DIRECTORY_FILES: dict[str, dict[str, str]] = {
    ROOT_DIR_ID: {"versions.tf": VERSIONS_TF, "variables.tf": VARIABLES_TF},
    RANGE_DIR_ID: {
        "business-lan.tf": BUSINESS_LAN_TF,
        "engineering.tf": ENGINEERING_TF,
        "ot-network.tf": OT_NETWORK_TF,
        "outputs.tf": OUTPUTS_TF,
    },
}


def tfvars(team: str) -> str:
    name, octet = WORKSPACES[team]
    display = ids.TEAMS[team][0]
    return f'team_name  = "{name}"  # {display}\nteam_octet = {octet}\n'


RANGE = Tree(
    project_id=PROJECT_ID, name=PROJECT_NAME, description=PROJECT_DESCRIPTION,
    dirs=((ROOT_DIR_ID, ROOT_DIR_NAME, None), (RANGE_DIR_ID, RANGE_DIR_NAME, ROOT_DIR_ID)),
    files=DIRECTORY_FILES,
    workspace_dir=RANGE_DIR_ID,
    workspaces={team: name for team, (name, _n) in WORKSPACES.items()},
    tfvars=tfvars,
)

#: Both projects: the Proxmox one first (the video's), then Alloy's.
TREES = (NETWORK, RANGE)


# -- seed ------------------------------------------------------------------------------


def _users(s: AppSeed) -> None:
    for username in ("admin", *PROJECT_MANAGERS):
        uid = ids.user_id(username)
        s.ensure_by_id("user", username, {"id": uid, "name": ids.USERS[username]},
                       path=f"/api/users/{uid}", create="/api/users", compare=["name"])


def _memberships(s: AppSeed, t: Tree) -> None:
    pid = t.project_id
    have = {str(m.get("userId")).lower(): m for m in s.api.get(f"/api/projects/{pid}/memberships") or []}
    for username in PROJECT_MANAGERS:
        uid = ids.user_id(username)
        m = have.get(uid)
        if m is None:
            s.log(f"+ project membership {username} ({t.name})")
            s.stats.created += 1
            m = s.api.post(f"/api/projects/{pid}/memberships", {"userId": uid})
            m = next((x for x in s.api.get(f"/api/projects/{pid}/memberships") or []
                      if str(x.get("userId")).lower() == uid), m) or {}
            if str(m.get("roleId") or "").lower() != PROJECT_ROLE_MANAGER and m.get("id"):
                s.api.put("/api/projects/memberships", {"id": m["id"], "roleId": PROJECT_ROLE_MANAGER})
        elif str(m.get("roleId") or "").lower() != PROJECT_ROLE_MANAGER:
            s.log(f"~ project membership {username} ({t.name}): role -> Manager")
            s.stats.updated += 1
            s.api.put("/api/projects/memberships", {"id": m["id"], "roleId": PROJECT_ROLE_MANAGER})
        else:
            s.stats.unchanged += 1


def _files(s: AppSeed, directory_id: str, wanted: dict[str, str], workspace_id: str | None = None,
           items: list[dict[str, Any]] | None = None, workspace_name: str = "") -> None:
    """Make the directory's files (or one workspace's files) exactly `wanted`."""
    if items is None:
        items = s.api.get(f"/api/directories/{directory_id}/files") or []
    mine = [f for f in items if str(f.get("workspaceId") or "").lower() == str(workspace_id or "").lower()
            and not f.get("isDeleted")]
    by_name = {f["name"]: f for f in mine}
    where = f" in workspace {workspace_name}" if workspace_name else ""
    for name, content in wanted.items():
        f = by_name.get(name)
        if f is not None and f.get("content") is None:
            f = s.api.get(f"/api/files/{f['id']}")
        body: dict[str, Any] = {"name": name, "content": content, "directoryId": directory_id}
        if workspace_id:
            body["workspaceId"] = workspace_id
        if f is not None and (f.get("content") or "") != content:
            # Caster only takes changes from the lock holder: take the lock (from whoever
            # holds it, such as the planner after an on-camera edit), save, let go.
            fid = f["id"]
            s.log(f"~ file {name}{where}: content")
            s.stats.updated += 1
            if f.get("lockedById"):
                s.api.post(f"/api/files/{fid}/actions/force-unlock")
            s.api.post(f"/api/files/{fid}/actions/lock")
            try:
                s.api.put(f"/api/files/{fid}", {"name": name, "content": content})
            finally:
                s.api.post(f"/api/files/{fid}/actions/unlock")
            continue
        if f is not None and f.get("lockedById"):
            s.api.post(f"/api/files/{f['id']}/actions/force-unlock")  # unchanged, but left locked
        s.ensure("file", f"{name}{where}", body, existing=f, create="/api/files", compare=["name", "content"])
    s.prune("file", mine, [f["id"] for f in mine if f["name"] in wanted], "/api/files/{id}",
            label=lambda f: f"{f.get('name')}{where}")


def _workspaces(s: AppSeed, t: Tree) -> dict[str, dict[str, Any]]:
    have = {w["name"]: w for w in s.api.get(f"/api/directories/{t.workspace_dir}/workspaces") or []}
    out = {}
    for team, name in t.workspaces.items():
        out[team] = s.ensure("workspace", name, {"name": name, "directoryId": t.workspace_dir},
                             existing=have.get(name), create="/api/workspaces", compare=["name"])
    for w in have.values():
        if w["name"] not in t.workspaces.values():
            _empty_state(s, w["id"], w["name"])
            s.api.delete(f"/api/workspaces/{w['id']}")
            s.log(f"- workspace {w['name']} (not in the seed)")
            s.stats.deleted += 1
    return out


def _more_workspaces(s: AppSeed, t: Tree) -> None:
    for did, names in t.more_workspaces.items():
        have = {w["name"]: w for w in s.api.get(f"/api/directories/{did}/workspaces") or []}
        for name in names:
            s.ensure("workspace", name, {"name": name, "directoryId": did},
                     existing=have.get(name), create="/api/workspaces", compare=["name"])
        for w in have.values():
            if w["name"] not in names:
                _empty_state(s, w["id"], w["name"])
                s.api.delete(f"/api/workspaces/{w['id']}")
                s.log(f"- workspace {w['name']} (not in the seed)")
                s.stats.deleted += 1


def assign_environment_sets(s: AppSeed, project_id: str, project_name: str, what: str) -> list[str]:
    """Assign the Environment Sets "Proxmox" and "Player" (ENVIRONMENT_SET_NAMES) to a project
    (Caster can't seed assignments; deleting the project drops them). Only adds, as
    seed/caster_proxmox.py does, which warns about every other project that has the sets.
    Returns the names of the sets Caster doesn't have (logged as a warning)."""
    sets = s.api.get("/api/environment-sets") or []
    missing = []
    for name in ENVIRONMENT_SET_NAMES:
        es = next((x for x in sets if str(x.get("name") or "").strip().lower() == name.lower()), None)
        if es is None:
            s.log(f"WARNING: Caster has no Environment Set {name!r} (seed/README.md, \"Proxmox\"): "
                  f"{project_name!r} can't run {what}")
            missing.append(name)
            continue
        have = {str(p.get("projectId") or p.get("id") or "").lower() for p in es.get("projects") or []}
        if project_id in have:
            s.stats.unchanged += 1
            continue
        s.log(f"+ Environment Set {name!r} on project {project_name!r}")
        s.stats.created += 1
        s.api.post("/api/assignments", {"changes": [{"operation": "Add", "projectId": project_id,
                                                     "environmentSetId": es["id"]}]})
    return missing


def _environment_set(s: AppSeed, t: Tree) -> None:
    assign_environment_sets(s, t.project_id, t.name, DEMO_DIR_NAME)


def terraform_version(s: AppSeed) -> str | None:
    """The Terraform version for the projects' top-level directories (their subdirectories and
    workspaces inherit it): the stack config's `apps.caster.vars.terraform_version`, else None
    (Caster's default version). Set it when that default is older than the seed's Terraform
    (versions.tf names provider sources, which needs 0.13 or later)."""
    cfg = (getattr(s.stack, "apps", None) or {}).get("caster") if s.stack is not None else None
    v = (getattr(cfg, "vars", None) or {}) if cfg is not None else {}
    return str(v["terraform_version"]) if v.get("terraform_version") else None


def _seed_tree(s: AppSeed, t: Tree) -> None:
    s.ensure_by_id("project", repr(t.name),
                   {"id": t.project_id, "name": t.name, "description": t.description},
                   path=f"/api/projects/{t.project_id}", create="/api/projects",
                   compare=["name", "description"])
    _memberships(s, t)
    version = terraform_version(s)
    for did, name, parent in t.dirs:
        body = {"id": did, "name": name, "projectId": t.project_id, "parentId": parent}
        compare = ["name", "projectId", "parentId"]
        if version and parent is None:
            body["terraformVersion"] = version
            compare.append("terraformVersion")
        s.ensure_by_id("directory", name, body,
                       path=f"/api/directories/{did}", create="/api/directories",
                       compare=compare)
    # directories that aren't in the seed (made on camera)
    keep = {did for did, _n, _p in t.dirs}
    for d in _directories(s, t.project_id):
        if d["id"] not in keep and (d.get("parentId") in keep or not d.get("parentId")):
            for w in s.api.get(f"/api/directories/{d['id']}/workspaces") or []:
                _empty_state(s, w["id"], w["name"])
            s.prune("directory", [d], [], "/api/directories/{id}")

    if t.proxmox:
        _environment_set(s, t)
    workspaces = _workspaces(s, t)
    _more_workspaces(s, t)
    for dir_id, wanted in t.files.items():
        items = s.api.get(f"/api/directories/{dir_id}/files") or []
        _files(s, dir_id, wanted, items=items)
        if dir_id == t.workspace_dir:
            for team, w in workspaces.items():
                _files(s, dir_id, {TFVARS_NAME: t.tfvars(team)}, workspace_id=w["id"], items=items,
                       workspace_name=w["name"])


def seed(s: AppSeed) -> None:
    _users(s)
    for t in TREES:
        _seed_tree(s, t)


def _directories(s: AppSeed, project_id: str) -> list[dict[str, Any]]:
    """Every directory of the project, the nested ones too."""
    out: dict[str, dict[str, Any]] = {}  # the project list may include nested ones too
    todo = list(s.api.get(f"/api/projects/{project_id}/directories") or [])
    while todo:
        d = todo.pop(0)
        if d["id"] in out:
            continue
        out[d["id"]] = d
        todo += s.api.get(f"/api/directories/{d['id']}/children") or []
    return list(out.values())


# -- state -----------------------------------------------------------------------------


_OPEN_RUN = ("Queued", "Planning", "Planned", "ApplyQueued", "Applying")


def _close_runs(s: AppSeed, workspace_id: str, timeout_s: float = 600) -> None:
    for run in s.api.get(f"/api/workspaces/{workspace_id}/runs") or []:
        status = run.get("status")
        if status not in _OPEN_RUN:
            continue
        if status == "Planned":
            s.api.post(f"/api/runs/{run['id']}/actions/reject")
        elif status in ("Queued", "Planning"):
            s.api.post(f"/api/runs/{run['id']}/actions/cancel")
        deadline = time.monotonic() + timeout_s
        while s.api.get(f"/api/runs/{run['id']}").get("status") in _OPEN_RUN:
            if time.monotonic() > deadline:
                raise SeedError(f"Caster run {run['id']} in workspace {workspace_id} is still open")
            time.sleep(2)


def _addresses(s: AppSeed, workspace_id: str) -> list[str]:
    res = s.api.get(f"/api/workspaces/{workspace_id}/resources") or []
    return [r["address"] for r in res if r.get("address")]


def _is_real(address: str) -> bool:
    """A resource that exists outside Caster (a VM on Proxmox, its registration in Player).
    Addresses can be in a module: module.x.proxmox_virtual_environment_vm.y."""
    return any(part.startswith(REAL_RESOURCE_PREFIXES) for part in address.split("."))


def _destroy(s: AppSeed, workspace_id: str, name: str = "") -> None:
    """A Caster destroy run (plan, then apply) on the workspace. Raises SeedError if it fails."""
    s.log(f"destroy: workspace {name or workspace_id} has real resources: running a Caster destroy")
    run = s.api.post("/api/runs", {"workspaceId": workspace_id, "isDestroy": True})
    run = wait_run(s, run["id"], ("Planned", "Applied"), timeout_s=300)
    if run.get("status") != "Applied":
        s.api.post(f"/api/runs/{run['id']}/actions/apply")
        wait_run(s, run["id"], ("Applied",), timeout_s=600)
    s.stats.deleted += 1


def _empty_state(s: AppSeed, workspace_id: str, name: str = "",
                 backstop: Callable[[AppSeed], int | None] | None = None) -> int:
    """Remove every resource from a workspace's state. Returns how many were removed. A run
    that's still open (a plan nobody applied, left by a take) is rejected or cancelled
    first: Caster allows one operation per workspace at a time.

    null/random/local resources are only dropped from the state. Real ones (`proxmox_*`:
    VMs, `crucible_*`: their Player registrations) are destroyed first with a Caster destroy
    run; if that fails, `backstop` (default `proxmox_cleanup()`, the video's VMs) deletes the
    VMs through the Proxmox API, and if it can't (no credentials), this raises and leaves the
    state alone, so nothing is orphaned. (A backstop deletes VMs only: a Player registration
    of a deleted VM is left, and shows as an unknown VM.)"""
    _close_runs(s, workspace_id)
    if any(_is_real(a) for a in _addresses(s, workspace_id)):
        try:
            _destroy(s, workspace_id, name)
        except SeedError as e:
            s.log(f"destroy: {e}; trying the Proxmox backstop")
            if (backstop or proxmox_cleanup)(s) is None:
                raise SeedError(f"workspace {name or workspace_id} has real VMs in its state and the destroy "
                                f"failed ({e}); no Proxmox credentials for the backstop, so the state is kept: "
                                "destroy them in Caster first") from e
        _close_runs(s, workspace_id)
    res = s.api.get(f"/api/workspaces/{workspace_id}/resources") or []
    addresses = [r["address"] for r in res if r.get("address")]
    if addresses:
        s.api.post(f"/api/workspaces/{workspace_id}/resources/actions/remove",
                   {"resourceAddresses": addresses})
    return len(addresses)


def reset(s: AppSeed) -> None:
    for t in TREES:
        if s.api.find(f"/api/projects/{t.project_id}") is not None:
            for d in _directories(s, t.project_id):
                for w in s.api.get(f"/api/directories/{d['id']}/workspaces") or []:
                    _empty_state(s, w["id"], w["name"])
            s.delete("project", repr(t.name), f"/api/projects/{t.project_id}")
        if t.proxmox:
            proxmox_cleanup(s)  # the backstop: anything a destroy missed


def workspace(s: AppSeed, team: str, tree: Tree = RANGE) -> dict[str, Any]:
    name = tree.workspaces[team]
    for w in s.api.get(f"/api/directories/{tree.workspace_dir}/workspaces") or []:
        if w["name"] == name:
            return w
    raise SeedError(f"no Caster workspace {name!r}: run demo-videos seed --app caster")


def reset_workspace(s: AppSeed, team: str, tree: Tree = RANGE) -> dict[str, Any]:
    """A team's workspace as seeded: no state and no run history (the workspace is deleted
    and created again), the seeded files. Returns the new workspace."""
    w = workspace(s, team, tree)
    _empty_state(s, w["id"], w["name"])
    s.api.delete(f"/api/workspaces/{w['id']}")
    s.log(f"- workspace {w['name']} (reset)")
    seed(s)
    return workspace(s, team, tree)


def fresh_file(s: AppSeed, name: str, directory_id: str = NET_TEAM_DIR_ID) -> None:
    """Delete one seeded file of a directory and create it again: as seeded, unlocked, and
    with a single version (the edit scene shows the file's versions)."""
    seeded = next((t.files.get(directory_id, {}) for t in TREES if directory_id in t.files), {})
    if name not in seeded:
        raise SeedError(f"{name!r} is not a seeded file of directory {directory_id}")
    for f in s.api.get(f"/api/directories/{directory_id}/files") or []:
        if f["name"] == name and not f.get("workspaceId"):
            if f.get("lockedById"):
                s.api.post(f"/api/files/{f['id']}/actions/force-unlock")
            s.delete("file", name, f"/api/files/{f['id']}", check=False)
    seed(s)


def wait_run(s: AppSeed, run_id: str, states: tuple[str, ...], timeout_s: float = 180) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while True:
        run = s.api.get(f"/api/runs/{run_id}")
        if run.get("status") in states:
            return run
        if str(run.get("status", "")).startswith(("Failed", "Rejected")):
            raise SeedError(f"Caster run {run_id} ended {run.get('status')}")
        if time.monotonic() > deadline:
            raise SeedError(f"Caster run {run_id} still {run.get('status')} after {timeout_s:.0f} s")
        time.sleep(2)


def apply_workspace(s: AppSeed, team: str) -> dict[str, Any]:
    """Plan and apply a team's "team-range" workspace through the API (off camera; the
    Proxmox project can't run here). Returns the run."""
    w = workspace(s, team)
    run = s.api.post("/api/runs", {"workspaceId": w["id"], "isDestroy": False})
    wait_run(s, run["id"], ("Planned", "Applied"))
    s.api.post(f"/api/runs/{run['id']}/actions/apply")
    return wait_run(s, run["id"], ("Applied",))


# -- demo-vms: scene helpers -----------------------------------------------------------


def demo_workspace(s: AppSeed) -> dict[str, Any]:
    for w in s.api.get(f"/api/directories/{DEMO_DIR_ID}/workspaces") or []:
        if w["name"] == DEMO_WORKSPACE:
            return w
    raise SeedError(f"no Caster workspace {DEMO_DIR_NAME}/{DEMO_WORKSPACE}: run demo-videos seed --app caster")


def plan_demo_vms(s: AppSeed, timeout_s: float = 300) -> dict[str, Any]:
    """Start a plan in demo-vms/demo and wait until it's Planned. Returns the run."""
    w = demo_workspace(s)
    _close_runs(s, w["id"])
    run = s.api.post("/api/runs", {"workspaceId": w["id"], "isDestroy": False})
    return wait_run(s, run["id"], ("Planned", "Applied"), timeout_s)


def apply_demo_vms(s: AppSeed, run: dict[str, Any] | None = None, timeout_s: float = 600) -> dict[str, Any]:
    """Apply a Planned run of demo-vms/demo (plan one first if `run` is None): the two VMs
    are created and started. Returns the Applied run."""
    run = run or plan_demo_vms(s)
    if run.get("status") != "Applied":
        s.api.post(f"/api/runs/{run['id']}/actions/apply")
    return wait_run(s, run["id"], ("Applied",), timeout_s)


def destroy_demo_vms(s: AppSeed) -> None:
    """Destroy what demo-vms/demo built (a Caster destroy run, if its state has VMs), then
    the backstop (proxmox_cleanup). The workspace and its run history stay."""
    w = demo_workspace(s)
    _empty_state(s, w["id"], w["name"])
    proxmox_cleanup(s)


def reset_demo_vms(s: AppSeed) -> dict[str, Any]:
    """demo-vms/demo as seeded: its VMs destroyed, no state, no run history (the workspace is
    deleted and created again). Returns the new workspace."""
    w = demo_workspace(s)
    _empty_state(s, w["id"], w["name"])
    proxmox_cleanup(s)
    s.api.delete(f"/api/workspaces/{w['id']}")
    s.log(f"- workspace {DEMO_DIR_NAME}/{w['name']} (reset)")
    seed(s)
    return demo_workspace(s)


# -- the Proxmox backstop --------------------------------------------------------------

#: (method, url, headers, body) -> (status, body), as core.Transport
ProxmoxTransport = Callable[[str, str, dict[str, str], "bytes | None"], tuple[int, bytes]]


class Proxmox:
    """The few Proxmox VE API calls the backstop needs, with the project's API token."""

    def __init__(self, url: str, token: str, node: str, pool: str, transport: ProxmoxTransport):
        self.base = url.rstrip("/") + "/api2/json"
        self.node, self.pool = node, pool
        self._auth = f"PVEAPIToken={token}"
        self._transport = transport

    def call(self, method: str, path: str, params: dict[str, Any] | None = None) -> Any:
        url = self.base + path
        body = None
        headers = {"Authorization": self._auth, "Accept": "application/json"}
        if params and method in ("GET", "DELETE"):
            url += "?" + urllib.parse.urlencode(params)
        elif params:
            body = urllib.parse.urlencode(params).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        status, raw = self._transport(method, url, headers, body)
        if status >= 400:
            # Proxmox's error bodies don't echo the token
            raise SeedError(f"Proxmox {method} {path}: HTTP {status} {raw[:200].decode('utf-8', 'replace')}")
        return (json.loads(raw) if raw.strip() else {}).get("data")

    def wait_task(self, upid: Any, timeout_s: float = 120) -> None:
        if not isinstance(upid, str) or not upid.startswith("UPID:"):
            return
        deadline = time.monotonic() + timeout_s
        path = f"/nodes/{self.node}/tasks/{urllib.parse.quote(upid, safe='')}/status"
        while True:
            st = self.call("GET", path) or {}
            if st.get("status") == "stopped":
                if st.get("exitstatus") not in (None, "OK") and not str(st.get("exitstatus")).startswith("WARNINGS"):
                    raise SeedError(f"Proxmox task {upid} ended {st.get('exitstatus')}")
                return
            if time.monotonic() > deadline:
                raise SeedError(f"Proxmox task {upid} still running after {timeout_s:.0f} s")
            time.sleep(1)

    def pool_vms(self) -> list[dict[str, Any]]:
        data = self.call("GET", f"/pools/{urllib.parse.quote(self.pool, safe='')}") or {}
        return [m for m in data.get("members") or [] if m.get("type") == "qemu"]


def is_demo_vm(vm: dict[str, Any], vmids: range = DEMO_VMIDS, prefix: str = DEMO_VM_PREFIX) -> bool:
    """One of the video's VMs: in the reserved block, named with the prefix, not a template."""
    try:
        vmid = int(vm.get("vmid"))
    except (TypeError, ValueError):
        return False
    return vmid in vmids and str(vm.get("name") or "").startswith(prefix) and not vm.get("template")


def _tls_transport(ca_file: Path) -> ProxmoxTransport:
    ctx = ssl.create_default_context(cafile=str(ca_file))

    def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    return transport


def proxmox_api() -> Proxmox | None:
    """From the directory $PROXMOX_CREDENTIALS_DIR (one file per key: url, token, node, pool,
    ca.crt; seed/README.md, "Proxmox"), or None when it isn't set or is incomplete."""
    env = os.environ.get("PROXMOX_CREDENTIALS_DIR")
    if not env:
        return None
    d = Path(env)
    keys = ("url", "token", "node", "pool", "ca.crt")
    if not all((d / k).is_file() for k in keys):
        return None
    v = {k: (d / k).read_text().strip() for k in ("url", "token", "node", "pool")}
    return Proxmox(v["url"], v["token"], v["node"], v["pool"], _tls_transport(d / "ca.crt"))


def proxmox_cleanup(s: AppSeed, api: Proxmox | None = None, vmids: range = DEMO_VMIDS,
                    prefix: str = DEMO_VM_PREFIX) -> int | None:
    """Delete the video's VMs that are still on Proxmox (`is_demo_vm`: by default VMIDs
    12100-12199 in our pool, names starting "bw-demo-", never templates; seed/player_vms.py
    passes its own block and prefix): stop, then delete with their disks. Returns how many it
    deleted, or None when there are no Proxmox credentials."""
    api = api or proxmox_api()
    if api is None:
        s.log("proxmox backstop: no Proxmox credentials ($PROXMOX_CREDENTIALS_DIR); skipped")
        return None
    n = 0
    for vm in api.pool_vms():
        if not is_demo_vm(vm, vmids, prefix):
            continue
        vmid, node = int(vm["vmid"]), vm.get("node") or api.node
        base = f"/nodes/{node}/qemu/{vmid}"
        cfg = api.call("GET", f"{base}/config") or {}
        if cfg.get("template") or not str(cfg.get("name") or "").startswith(prefix):
            continue  # changed since the pool listing: not ours to delete
        if (api.call("GET", f"{base}/status/current") or {}).get("status") != "stopped":
            api.wait_task(api.call("POST", f"{base}/status/stop"))
        api.wait_task(api.call("DELETE", base, {"purge": 1, "destroy-unreferenced-disks": 1}))
        s.log(f"- Proxmox VM {vmid} {vm.get('name')} (backstop)")
        s.stats.deleted += 1
        n += 1
    return n
