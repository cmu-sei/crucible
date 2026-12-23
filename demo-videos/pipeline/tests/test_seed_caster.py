"""The Caster seed (seed/caster.py) and its scene helpers, against an in-memory fake of
Caster's API (the routes the module calls, as in Caster 3.8's Swagger document).

Terraform doesn't run here: a run goes Planning -> Planned on create and Applied on apply,
and an apply puts the workspace's planned addresses into its state."""

import copy
import json
import re
import subprocess
import urllib.parse
import uuid
from pathlib import Path

import pytest

from demo_videos import seeding
from demo_videos.stack import parse as parse_stack

from .conftest import REPO

seed = seeding.package(REPO)
from seed import caster, core, ids  # noqa: E402

STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {"caster": {"base_url": "http://caster.test", "client": "caster.ui"}},
    "users": {"passwords": {"admin": "pw"}},
}, "<test>")

ADDRESSES = ['null_resource.ot_host["hsm-hmi-01"]', "random_password.hmi_operator"]
DEMO_ADDRESSES = ['crucible_player_virtual_machine.vm["desktop"]', 'crucible_player_virtual_machine.vm["server"]',
                  'proxmox_virtual_environment_vm.vm["desktop"]', 'proxmox_virtual_environment_vm.vm["server"]']
SET_ID = str(uuid.uuid4())
PLAYER_SET_ID = str(uuid.uuid4())
OTHER_PROJECT = str(uuid.uuid4())


class FakeCaster:
    def __init__(self, with_set=True, destroy_fails=False):
        self.t: dict[str, dict[str, dict]] = {}
        self.calls: list[tuple[str, str]] = []
        self.destroy_fails = destroy_fails
        self.proxmox = None  # a FakeProxmox: applies and destroys in demo-vms change its VMs
        #: directory id -> (state after an apply, {vmid: name} on Proxmox): real VMs
        self.real_dirs = {caster.DEMO_DIR_ID: (DEMO_ADDRESSES, {12101: "bw-demo-desktop", 12102: "bw-demo-server"})}
        self.sets = [{"id": SET_ID, "name": "Proxmox", "projectGroups": [],
                      "projects": [{"projectId": OTHER_PROJECT, "name": "Proxmox demo"}]},
                     {"id": PLAYER_SET_ID, "name": "Player", "projectGroups": [],
                      "projects": [{"projectId": OTHER_PROJECT, "name": "Proxmox demo"}]}] if with_set else []

    def table(self, name):
        return self.t.setdefault(name, {})

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and "keycloak" not in c[1]]

    def new(self, table, obj):
        obj = dict(obj)
        obj["id"] = obj.get("id") or str(uuid.uuid4())
        self.table(table)[obj["id"]] = obj
        return obj

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        u = urllib.parse.urlparse(url)
        if u.netloc == "keycloak.test":
            form = dict(urllib.parse.parse_qsl(body.decode()))
            assert form["client_id"] == "caster.ui" and form["scope"] == "openid caster"
            return 200, json.dumps({"access_token": "tok", "expires_in": 300}).encode()
        assert u.netloc == "caster-api.test", url
        data = json.loads(body) if body else None
        try:
            out = self.route(method, u.path, data)
        except KeyError:
            return 404, b'{"title":"not found"}'
        if out is None:
            return 204, b""
        return 200, json.dumps(out).encode()

    def files_of(self, did):
        return [f for f in self.table("files").values() if f["directoryId"] == did]

    def delete_directory(self, did):
        for c in [d for d in self.table("dirs").values() if d.get("parentId") == did]:
            self.delete_directory(c["id"])
        for w in [w for w in self.table("ws").values() if w["directoryId"] == did]:
            assert not self.table("state").get(w["id"]), "Caster refuses to delete a workspace with state"
            self.table("ws").pop(w["id"])
            for r in [r for r in self.table("runs").values() if r["workspaceId"] == w["id"]]:
                self.table("runs").pop(r["id"])
        for f in self.files_of(did):
            self.table("files").pop(f["id"])
        self.table("dirs").pop(did)

    def route(self, method, path, data):  # noqa: C901 - one fake API
        T = self.table
        if m := re.fullmatch(r"/api/(users|projects|directories|files|workspaces|runs)/([^/]+)", path):
            table = {"users": "users", "projects": "projects", "directories": "dirs", "files": "files",
                     "workspaces": "ws", "runs": "runs"}[m.group(1)]
            oid = m.group(2)
            if oid == "memberships":
                pass
            elif method == "GET":
                return T(table)[oid]
            elif method == "PUT":
                if table == "files":
                    f = T("files")[oid]
                    assert f.get("lockedById") == ids.user_id("admin"), "Caster: only the lock holder saves"
                    f["versions"] = f.get("versions", 1) + 1
                T(table)[oid] = {**T(table)[oid], **data}
                return T(table)[oid]
            elif method == "DELETE":
                if table == "projects":
                    for es in self.sets:  # Caster drops a deleted project's assignments
                        es["projects"] = [p for p in es["projects"] if p["projectId"] != oid]
                    for d in [d for d in T("dirs").values() if d["projectId"] == oid and not d.get("parentId")]:
                        self.delete_directory(d["id"])
                    T("members").clear()
                elif table == "dirs":
                    self.delete_directory(oid)
                elif table == "ws":
                    assert not T("state").get(oid), "Caster refuses to delete a workspace with state"
                    for f in [f for f in T("files").values() if f.get("workspaceId") == oid]:
                        T("files").pop(f["id"])
                    for r in [r for r in T("runs").values() if r["workspaceId"] == oid]:
                        T("runs").pop(r["id"])
                T(table).pop(oid)
                return None
        if method == "POST" and path in ("/api/users", "/api/projects", "/api/directories", "/api/files",
                                         "/api/workspaces"):
            table = {"/api/users": "users", "/api/projects": "projects", "/api/directories": "dirs",
                     "/api/files": "files", "/api/workspaces": "ws"}[path]
            if data.get("id") in T(table):
                raise AssertionError("duplicate id")
            return self.new(table, data)
        if m := re.fullmatch(r"/api/projects/([^/]+)/memberships", path):
            if method == "GET":
                return [x for x in T("members").values() if x["projectId"] == m.group(1)]
            return self.new("members", {**data, "projectId": m.group(1), "roleId": "member-role"})
        if path == "/api/projects/memberships" and method == "PUT":
            T("members")[data["id"]]["roleId"] = data["roleId"]
            return T("members")[data["id"]]
        if m := re.fullmatch(r"/api/projects/([^/]+)/directories", path):
            T("projects")[m.group(1)]
            return [d for d in T("dirs").values() if d["projectId"] == m.group(1) and not d.get("parentId")]
        if m := re.fullmatch(r"/api/directories/([^/]+)/(children|files|workspaces)", path):
            did, what = m.groups()
            T("dirs")[did]
            if what == "children":
                return [d for d in T("dirs").values() if d.get("parentId") == did]
            if what == "files":
                return [{k: v for k, v in f.items() if k != "content"} for f in self.files_of(did)]
            return [w for w in T("ws").values() if w["directoryId"] == did]
        if m := re.fullmatch(r"/api/files/([^/]+)/actions/(lock|unlock|force-unlock)", path):
            f = T("files")[m.group(1)]
            if m.group(2) == "lock":
                assert not f.get("lockedById"), "file is locked by someone else"
                f["lockedById"] = ids.user_id("admin")
            else:
                f["lockedById"] = None
            return f
        if m := re.fullmatch(r"/api/workspaces/([^/]+)/(runs|resources)", path):
            if m.group(2) == "runs":
                return [r for r in T("runs").values() if r["workspaceId"] == m.group(1)]
            return [{"address": a} for a in T("state").get(m.group(1), [])]
        if m := re.fullmatch(r"/api/workspaces/([^/]+)/resources/actions/remove", path):
            st = T("state").setdefault(m.group(1), [])
            for a in data["resourceAddresses"]:
                st.remove(a)
            return None
        if path == "/api/environment-sets" and method == "GET":
            return self.sets
        if m := re.fullmatch(r"/api/projects/([^/]+)/inventory/connections", path):
            return [c for c in T("connections").values() if c["projectId"] == m.group(1)]
        if path == "/api/assignments" and method == "POST":
            for c in data["changes"]:
                if "connectionName" in c:
                    assert c["operation"] == "Add" and c["projectId"] in T("projects")
                    self.new("connections", {"projectId": c["projectId"], "name": c["connectionName"]})
                    continue
                es = next(x for x in self.sets if x["id"] == c["environmentSetId"])
                if c["operation"] == "Remove":  # Caster would; the seed must never ask
                    if "projectGroupId" in c:
                        es["projectGroups"] = [g for g in es["projectGroups"]
                                               if g["projectGroupId"] != c["projectGroupId"]]
                    else:
                        es["projects"] = [p for p in es["projects"] if p["projectId"] != c["projectId"]]
                    continue
                assert c["operation"] == "Add" and c["projectId"] in T("projects")
                es["projects"].append({"projectId": c["projectId"], "name": T("projects")[c["projectId"]]["name"]})
            return {}
        if path == "/api/runs" and method == "POST":
            return self.new("runs", {**data, "status": "Planned"})
        if m := re.fullmatch(r"/api/runs/([^/]+)/actions/(apply|reject|cancel)", path):
            r = T("runs")[m.group(1)]
            if m.group(2) == "apply":
                w = T("ws")[r["workspaceId"]]
                if r.get("isDestroy"):
                    if self.destroy_fails:
                        r["status"] = "Failed"
                        return r
                    T("state")[w["id"]] = []
                    if self.proxmox and w["directoryId"] in self.real_dirs:
                        for vmid in self.real_dirs[w["directoryId"]][1]:
                            self.proxmox.vms.pop(vmid, None)
                elif w["directoryId"] in self.real_dirs:
                    state, vms = self.real_dirs[w["directoryId"]]
                    T("state")[w["id"]] = list(state)
                    if self.proxmox:
                        for vmid, name in vms.items():
                            self.proxmox.add(vmid, name)
                else:
                    T("state")[w["id"]] = list(ADDRESSES)
                r["status"] = "Applied"
            else:
                r["status"] = "Rejected"
            return r
        raise AssertionError(f"fake Caster has no route {method} {path}")


def run(fake, reset=False):
    logs = []
    (r,) = seed.run(STACK, ["caster"], reset=reset, transport=fake, log=logs.append)
    return r, logs


def session(fake):
    return seed.Session(STACK, transport=fake, log=lambda m: None).app("caster")


def range_files(fake, workspace=None, directory=None):
    directory = directory or caster.RANGE_DIR_ID
    return {f["name"]: f["content"] for f in fake.files_of(directory)
            if f.get("workspaceId") == workspace}


def net_files(fake, workspace=None):
    return range_files(fake, workspace, caster.NET_TEAM_DIR_ID)


def ws_in(fake, directory):
    return sorted(w["name"] for w in fake.table("ws").values() if w["directoryId"] == directory)


# -- content --------------------------------------------------------------------------


def test_caster_ids_and_names():
    assert caster.PROJECT_ID == ids.CASTER_PROJECT == ids.seed_id("caster", "project", "brightwater")
    assert caster.RANGE_DIR_ID == ids.CASTER_DIRECTORY
    assert caster.NET_PROJECT_ID == ids.CASTER_NETWORK_PROJECT
    every = {caster.PROJECT_ID, caster.ROOT_DIR_ID, caster.RANGE_DIR_ID,
             caster.NET_PROJECT_ID, caster.NET_ROOT_DIR_ID, caster.NET_TEAM_DIR_ID}
    assert len(every) == 6
    # the scenes hard-code the on-camera project's id in start_url and _tree.py
    text = (REPO / "videos/caster/video.yaml").read_text() + (REPO / "videos/caster/scenes/_tree.py").read_text()
    assert text.count(ids.CASTER_NETWORK_PROJECT) >= 2 and ids.CASTER_PROJECT not in text
    assert set(caster.WORKSPACES) == set(ids.TEAMS)
    assert len({o for _, o in caster.WORKSPACES.values()}) == 3
    for t in caster.TREES:
        assert set(t.workspaces) == set(ids.TEAMS)


def _resources(text):
    return set(re.findall(r'resource\s+"([a-z0-9_]+)"', text))


def test_alloy_range_uses_only_the_allowed_providers_and_has_defaults():
    every = "\n".join(c for files in caster.RANGE.files.values() for c in files.values())
    kinds = _resources(every)
    assert kinds and {k.split("_")[0] for k in kinds} <= {"null", "random", "local"}
    assert "module " not in every and "provider \"" not in every
    assert set(re.findall(r'source\s*=\s*"([^"]+)"', every)) <= {"hashicorp/null", "hashicorp/random",
                                                                  "hashicorp/local"}
    # Alloy's launch sets none of these: every variable needs a default (caster-v2)
    blocks = re.findall(r'variable "([a-z_]+)" \{(.*?)\n\}', caster.VARIABLES_TF, re.S)
    assert {n for n, _ in blocks} == {"team_name", "team_octet"}
    assert all("default" in body for _, body in blocks)
    assert 'default     = "team"' in caster.VARIABLES_TF and "default     = 10" in caster.VARIABLES_TF
    for files in caster.RANGE.files.values():
        for name, c in files.items():
            assert c.count("{") == c.count("}") and c.count("(") == c.count(")"), name


def test_proxmox_project_is_real_hcl():
    """The on-camera project: bpg/proxmox 0.106.0 and cmu-sei/crucible ~> 2.5, VMs cloned
    from templates with CPU, memory, disk and NIC, SDN vnets per team, cloud-init, Player
    registration. (Checked with terraform init + validate + fmt against the real providers
    when it was written; Terraform can't install them here.)"""
    root, team = caster.NETWORK.files[caster.NET_ROOT_DIR_ID], caster.NETWORK.files[caster.NET_TEAM_DIR_ID]
    illustrative = {d: f for d, f in caster.NETWORK.files.items() if d != caster.DEMO_DIR_ID}
    assert 'source  = "bpg/proxmox"\n      version = "0.106.0"' in root["providers.tf"]
    assert 'source  = "cmu-sei/crucible"\n      version = "~> 2.5"' in root["providers.tf"]
    every = "\n".join([*root.values(), *team.values()])
    assert _resources(every) == {"proxmox_sdn_applier", "proxmox_sdn_vnet", "proxmox_virtual_environment_vm",
                                 "proxmox_virtual_environment_file", "crucible_player_virtual_machine"}
    ws = team["workstations.tf"]
    for block in ("clone {", "cpu {", "memory {", "disk {", "network_device {", "initialization {"):
        assert block in ws, block
    assert ws.count(caster.WORKSTATIONS_MEMORY) == 1  # the edit scene changes this line
    assert "#cloud-config" in team["cloud-init.tf"] and "user_data_file_id" in team["servers.tf"]
    # no secrets or in-cluster hosts in the files
    assert "api_token" not in every and "svc.cluster" not in every and "password" not in every
    for files in illustrative.values():
        for name, c in files.items():
            assert c.count("{") == c.count("}") and c.count("(") == c.count(")") and c.count("[") == c.count("]"), name
            assert all(len(line) <= 90 for line in c.splitlines()), name  # fits the editor
            assert c.count("\n") <= 42, name  # about one editor screen


def test_tfvars_per_team():
    t = caster.tfvars("soc")
    assert 'team_name  = "soc"' in t and "team_octet = 11" in t
    assert "team_octet = 12" in caster.tfvars("plant-ot")
    n = caster.net_tfvars("soc")
    assert 'team_name         = "soc"' in n and "team_number       = 11" in n and "workstation_count = 4" in n
    assert ids.seed_id("player", "team", "soc") in n
    assert "team_number       = 12" in caster.net_tfvars("plant-ot") and "workstation_count = 3" in caster.net_tfvars("plant-ot")


# -- seed, reset and helpers ------------------------------------------------------------


def test_caster_seed_is_idempotent():
    fake = FakeCaster()
    r, logs = run(fake)
    assert r.ok, logs
    assert fake.table("projects")[caster.PROJECT_ID]["name"] == "Brightwater"
    assert fake.table("projects")[caster.NET_PROJECT_ID]["name"] == "Brightwater Exercise Network"
    assert {d["name"] for d in fake.table("dirs").values()} == {"brightwater", "team-range", "exercise-network",
                                                                 "team-network", "demo-vms"}
    assert ws_in(fake, caster.DEMO_DIR_ID) == ["demo"]
    assert range_files(fake, directory=caster.DEMO_DIR_ID) == caster.demo_files()
    assert [es["name"] for es in fake.sets] == ["Proxmox", "Player"]
    for es in fake.sets:
        assert sorted(p["projectId"] for p in es["projects"]) == sorted([OTHER_PROJECT, caster.NET_PROJECT_ID])
    assert ws_in(fake, caster.RANGE_DIR_ID) == ws_in(fake, caster.NET_TEAM_DIR_ID) == ["incident-command", "plant-ot", "soc"]
    assert range_files(fake) == caster.DIRECTORY_FILES[caster.RANGE_DIR_ID]
    assert net_files(fake) == caster.NETWORK.files[caster.NET_TEAM_DIR_ID]
    soc = caster.workspace(session(fake), "soc")
    assert range_files(fake, soc["id"]) == {caster.TFVARS_NAME: caster.tfvars("soc")}
    nsoc = caster.workspace(session(fake), "soc", caster.NETWORK)
    assert net_files(fake, nsoc["id"]) == {caster.TFVARS_NAME: caster.net_tfvars("soc")}
    members = list(fake.table("members").values())
    assert {m["projectId"] for m in members} == {caster.PROJECT_ID, caster.NET_PROJECT_ID}
    assert all(m["userId"] == ids.user_id("planner") and m["roleId"] == caster.PROJECT_ROLE_MANAGER for m in members)
    before = copy.deepcopy(fake.t)
    fake.calls.clear()
    r2, logs = run(fake)
    assert r2.ok and r2.stats.changes == 0, logs
    assert fake.writes() == [] and fake.t == before


def test_caster_seed_repairs_edits_and_prunes():
    fake = FakeCaster()
    run(fake)
    s = session(fake)
    # the planner's on-camera edit, still locked by the planner
    f = next(f for f in fake.files_of(caster.NET_TEAM_DIR_ID) if f["name"] == "workstations.tf")
    f["content"] = caster.WORKSTATIONS_TF.replace("4096", "8192")
    f["lockedById"] = ids.user_id("planner")
    fake.new("files", {"name": "scratch.tf", "content": "", "directoryId": caster.RANGE_DIR_ID})
    fake.new("ws", {"name": "red-team", "directoryId": caster.RANGE_DIR_ID})
    fake.new("dirs", {"name": "take-dir", "projectId": caster.NET_PROJECT_ID, "parentId": caster.NET_ROOT_DIR_ID})
    caster.apply_workspace(s, "soc")
    r, logs = run(fake)
    assert r.ok, logs
    assert net_files(fake)["workstations.tf"] == caster.WORKSTATIONS_TF
    assert not fake.table("files")[f["id"]].get("lockedById")
    assert "scratch.tf" not in range_files(fake)
    assert ws_in(fake, caster.RANGE_DIR_ID) == ["incident-command", "plant-ot", "soc"]
    assert "take-dir" not in {d["name"] for d in fake.table("dirs").values()}
    assert run(fake)[0].stats.changes == 0


def test_caster_reset_empties_state_and_recreates():
    fake = FakeCaster()
    run(fake)
    caster.apply_workspace(session(fake), "plant-ot")
    r, logs = run(fake, reset=True)
    assert r.ok and r.reset, logs
    assert not any(fake.table("state").values())
    assert not fake.table("runs")
    for did in (caster.ROOT_DIR_ID, caster.RANGE_DIR_ID, caster.NET_ROOT_DIR_ID, caster.NET_TEAM_DIR_ID,
                caster.DEMO_DIR_ID):
        assert did in fake.table("dirs")
    assert run(fake)[0].stats.changes == 0


def test_scene_helpers():
    fake = FakeCaster()
    run(fake)
    s = session(fake)
    old = caster.workspace(s, "soc")["id"]
    run_ = caster.apply_workspace(s, "soc")
    assert run_["status"] == "Applied" and fake.table("state")[old]
    # a plan left open by a failed take is rejected before the reset
    fake.new("runs", {"workspaceId": old, "status": "Planned"})
    new = caster.reset_workspace(s, "soc")
    assert new["id"] != old and not [r for r in fake.table("runs").values() if r["workspaceId"] == new["id"]]
    assert range_files(fake, new["id"]) == {caster.TFVARS_NAME: caster.tfvars("soc")}
    f = next(f for f in fake.files_of(caster.NET_TEAM_DIR_ID) if f["name"] == "workstations.tf")
    f["lockedById"], f["versions"] = None, 1
    fake.table("files")[f["id"]]["lockedById"] = ids.user_id("admin")
    fake.route("PUT", f"/api/files/{f['id']}", {"content": "edited"})
    caster.fresh_file(s, "workstations.tf")
    assert net_files(fake)["workstations.tf"] == caster.WORKSTATIONS_TF
    f = next(f for f in fake.files_of(caster.NET_TEAM_DIR_ID) if f["name"] == "workstations.tf")
    assert f.get("versions", 1) == 1  # recreated, not edited
    with pytest.raises(core.SeedError):
        caster.fresh_file(s, "nope.tf")
    with pytest.raises(core.SeedError, match="no Caster workspace"):
        caster.workspace(s, "soc") and fake.table("ws").clear() or caster.workspace(s, "soc")


def test_caster_video_lists_the_seed():
    from demo_videos.manifest import check_video_file
    video, issues = check_video_file(REPO / "videos/caster/video.yaml", REPO)
    assert [str(i) for i in issues if i.level == "error"] == []
    assert video.seed == ["caster"]


# -- demo-vms: real VMs, the Environment Set, safe reset ------------------------------------


class FakeProxmox:
    """The Proxmox VE API calls of caster.proxmox_cleanup(): pool listing, config, status,
    stop, delete, task status."""

    def __init__(self):
        self.vms: dict[int, dict] = {}
        self.calls: list[tuple[str, str]] = []

    def add(self, vmid, name, template=0, status="running"):
        self.vms[vmid] = {"vmid": vmid, "name": name, "template": template, "status": status, "type": "qemu",
                          "node": "pve"}

    def __call__(self, method, url, headers, body):
        assert headers["Authorization"] == "PVEAPIToken=id=secret"
        u = urllib.parse.urlparse(url)
        path = u.path.removeprefix("/api2/json")
        self.calls.append((method, path))

        def ok(data):
            return 200, json.dumps({"data": data}).encode()

        if method == "GET" and path == "/pools/crucible":
            return ok({"members": list(self.vms.values())})
        if m := re.fullmatch(r"/nodes/pve/tasks/([^/]+)/status", path):
            return ok({"status": "stopped", "exitstatus": "OK"})
        m = re.fullmatch(r"/nodes/pve/qemu/(\d+)(/config|/status/current|/status/stop)?", path)
        assert m, path
        vm = self.vms.get(int(m.group(1)))
        if vm is None:
            return 500, b'{"data":null,"message":"does not exist"}'
        what = m.group(2)
        if method == "GET" and what == "/config":
            return ok({"name": vm["name"], **({"template": 1} if vm["template"] else {})})
        if method == "GET" and what == "/status/current":
            return ok({"status": vm["status"]})
        if method == "POST" and what == "/status/stop":
            vm["status"] = "stopped"
            return ok("UPID:pve:stop")
        if method == "DELETE" and what is None:
            assert vm["status"] == "stopped" and not vm["template"]
            assert dict(urllib.parse.parse_qsl(u.query)) == {"purge": "1", "destroy-unreferenced-disks": "1"}
            self.vms.pop(vm["vmid"])
            return ok("UPID:pve:destroy")
        raise AssertionError(f"fake Proxmox has no route {method} {path}")


@pytest.fixture
def pve(monkeypatch):
    p = FakeProxmox()
    api = caster.Proxmox("https://pve.test:8006", "id=secret", "pve", "crucible", p)
    monkeypatch.setattr(caster, "proxmox_api", lambda: api)
    return p


def test_demo_vms_hcl():
    files = caster.demo_files()
    assert set(files) == {"main.tf", "variables.tf"}
    main, variables = files["main.tf"], files["variables.tf"]
    assert 'proxmox  = { source = "bpg/proxmox", version = "0.125.0" }' in main
    assert 'crucible = { source = "cmu-sei/crucible", version = "2.8.0" }' in main
    assert _resources(main) == {"proxmox_virtual_environment_vm", "crucible_player_virtual_machine"}
    # every VM is registered in Player, on the Plant OT team of the exercise view by default
    assert "for_each = proxmox_virtual_environment_vm.vm" in main and "team_ids = [var.player_team_id]" in main
    assert "id   = each.value.vm_id" in main and "node = each.value.node_name" in main
    assert re.search(rf'variable "player_team_id" \{{[^}}]*default\s+= "{ids.seed_id("player", "team", "plant-ot")}"',
                     variables)
    ids_ = re.search(r'variable "vm_ids" \{.*?default = \{\s*desktop = (\d+)\s*server\s*= (\d+)', variables, re.S)
    ids_ = [int(ids_[1]), int(ids_[2])]
    assert ids_ == [12101, 12102] and all(i in caster.DEMO_VMIDS for i in ids_) and 12190 not in ids_
    assert "vm_id     = var.vm_ids[each.key]" in main
    assert 'name      = "${var.name_prefix}${each.key}"' in main
    assert re.search(r'variable "name_prefix" \{[^}]*default = "bw-demo-"', variables)
    assert "full    = false" in main and "retries = 3" in main and "started         = true" in main
    assert 'address = "dhcp"' in main and "disabled = true" in main  # no wait for the agent's IPs
    assert "cores = 2, memory = 2048" in main and "cores = 1, memory = 512" in main
    for v, d in (("desktop_template", "12901"), ("server_template", "12900"), ("bridge", '"vmbr0"'),
                 ("pool", '"crucible"'), ("datastore", '"local-lvm"')):
        assert re.search(rf'variable "{v}" \{{[^}}]*default\s+= {d}\n', variables), v
    every = main + variables
    assert "api_token" not in every and "svc.cluster" not in every and "password" not in every
    from seed import caster_proxmox
    assert f'default     = "{caster_proxmox.PLACEHOLDER_KEY}"' in variables  # a key nobody holds
    for name, c in files.items():
        assert c.count("{") == c.count("}") and c.count("[") == c.count("]"), name
        # fits the editor (the placeholder key's line is the one long line)
        assert all(len(line) <= 90 for line in c.splitlines() if "placeholder" not in line), name
        assert c.count("\n") <= 80, name
    # a root directory of its own: a child of exercise-network would run its providers.tf too
    assert (caster.DEMO_DIR_ID, "demo-vms", None) in caster.NETWORK.dirs


_P = 2**255 - 19
_D = -121665 * pow(121666, -1, _P) % _P


def _ed25519_small_order(point: bytes) -> bool:
    """Whether an encoded Ed25519 point has order 1, 2, 4 or 8 (8 x P is the identity), or
    isn't a point at all. Such a public key accepts forged signatures (RFC 8032, 5.1.3)."""
    y = int.from_bytes(point, "little") & ((1 << 255) - 1)
    sign = point[31] >> 7
    if y >= _P:
        return True
    x2 = (y * y - 1) * pow(_D * y * y + 1, -1, _P) % _P
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P:
        x = x * pow(2, (_P - 1) // 4, _P) % _P
    if (x * x - x2) % _P or (x == 0 and sign):
        return True
    if x & 1 != sign:
        x = _P - x
    pt = (x, y, 1, x * y % _P)  # extended coordinates (X, Y, Z, T)
    for _ in range(3):  # double three times: 8 x P
        X, Y, Z, T = pt
        a, b = (Y - X) * (Y - X) % _P, (Y + X) * (Y + X) % _P
        c, dd = 2 * T * T * _D % _P, 2 * Z * Z % _P
        e, f, g, h = b - a, dd - c, dd + c, b + a
        pt = (e * f % _P, g * h % _P, f * g % _P, e * h % _P)
    return pt[0] % _P == 0 and (pt[1] - pt[2]) % _P == 0


def _ed25519_point(key: str) -> bytes:
    import base64
    import struct
    blob = base64.b64decode(key.split()[1])
    n = struct.unpack(">I", blob[:4])[0]
    assert blob[4:4 + n] == b"ssh-ed25519", key
    (m,) = struct.unpack(">I", blob[4 + n:8 + n])
    point = blob[8 + n:8 + n + m]
    assert m == 32 and len(point) == 32 and len(blob) == 8 + n + m, key
    return point


def test_placeholder_ssh_key_is_a_real_key():
    """The placeholder key's private half was discarded, so nobody can sign in with it. The
    all-zero key (and every other small-order point) is no such key: signatures for it can
    be forged."""
    from seed import caster_proxmox
    zero = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA placeholder"
    assert _ed25519_small_order(_ed25519_point(zero))
    assert _ed25519_small_order((1).to_bytes(32, "little"))  # the identity
    key = caster_proxmox.PLACEHOLDER_KEY
    point = _ed25519_point(key)
    assert point != bytes(32) and not _ed25519_small_order(point)
    assert f'ssh_public_key = "{key}"' in caster_proxmox.TFVARS
    assert caster_proxmox.RETIRED_KEY.split()[1] == zero.split()[1]
    # every ed25519 key in the seed's Terraform and the Proxmox demo is the placeholder (but
    # the retired one, which caster_proxmox.py names to replace it)
    retired = caster_proxmox.RETIRED_KEY.rsplit(" ", 1)[0]
    found = _ed25519_keys(REPO)
    assert any(p.name == "variables.tf" for p, _k in found)
    for p, k in found:
        assert k == key.rsplit(" ", 1)[0] or (k == retired and p.name == "caster_proxmox.py"), p


#: The tracked source files the key scan reads (Terraform, its variables, the docs): never what
#: `terraform init` or a local run leaves (.terraform/, state, lock files, provider binaries),
#: or a developer's own gitignored inputs.
_KEY_SOURCES = {".tf", ".tfvars", ".md"}


def _ed25519_keys(root):
    """(file, key) for every ed25519 key in the seed's Terraform and the Proxmox demo, and in
    the seed's Python modules."""
    tracked = [t for t in subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "seed", "caster"],
                                         capture_output=True, text=True, check=True).stdout.split("\0") if t]
    paths = [root / t for t in tracked
             if Path(t).suffix in _KEY_SOURCES or (Path(t).parent == Path("seed") and t.endswith(".py"))]
    out = []
    for p in sorted(paths):
        if p.is_file():
            for k in re.findall(r"ssh-ed25519 AAAA[A-Za-z0-9+/]{40,}=*", p.read_text(encoding="utf-8")):
                out.append((p, k))
    return out


def test_key_scan_reads_only_source_files(tmp_path):
    """After `terraform init`, a directory has .terraform/ with provider binaries (not UTF-8)
    and lock files, and a developer may keep a gitignored terraform.tfvars with their own key:
    the scan reads the tracked sources only."""
    key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJz2S82yttDN8avDbp1WR6CIzw/m7iDbHjYUO8qm6GvH"
    for d in ("seed/caster/demo-vms", "caster/alpine-vm"):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "variables.tf").write_text(f'default = "{key} placeholder"\n')
        plugin = tmp_path / d / ".terraform/providers/registry.terraform.io/bpg/proxmox/0.125.0/linux_amd64"
        plugin.mkdir(parents=True)
        (plugin / "terraform-provider-proxmox_v0.125.0").write_bytes(b"\x7fELF\xff\xfe" + key.encode() + b"\x80")
        (plugin / "notes.tf").write_text(f'x = "{key[:-1]}A"\n')  # under .terraform: not a source
    (tmp_path / "caster/alpine-vm/README.md").write_text(f"`{key}`\n")
    (tmp_path / "caster/alpine-vm/terraform.tfstate").write_text(f'"{key[:-1]}B"\n')
    (tmp_path / "seed/caster_proxmox.py").write_text(f'K = "{key} placeholder"\n')
    (tmp_path / "caster/alpine-vm/demo defaults.tf").write_text(f'k = "{key[:-1]}C"\n')  # tracked, with a space
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text(".terraform/\n*.tfstate\nterraform.tfvars\n")  # as the repo's
    subprocess.run(["git", "-C", str(tmp_path), "add", "seed", "caster/alpine-vm/variables.tf",
                    "caster/alpine-vm/README.md", "caster/alpine-vm/demo defaults.tf"], check=True)
    # a developer's own, gitignored inputs with their own key: not the repo's sources
    (tmp_path / "caster/alpine-vm/terraform.tfvars").write_text('ssh_public_key = "ssh-ed25519 '
                                                                 'AAAAC3NzaC1lZDI1NTE5AAAAIOwn1mine0000000000000000000000000000000000 me"\n')
    found = sorted(str(p.relative_to(tmp_path)) for p, k in _ed25519_keys(tmp_path) if k == key)
    assert found == ["caster/alpine-vm/README.md", "caster/alpine-vm/variables.tf",
                     "seed/caster/demo-vms/variables.tf", "seed/caster_proxmox.py"]
    # the tracked file with a space in its name is read: its other key is found
    assert [(str(p.relative_to(tmp_path)), k) for p, k in _ed25519_keys(tmp_path) if k != key] == \
        [("caster/alpine-vm/demo defaults.tf", f"{key[:-1]}C")]


def test_proxmox_demo_adds_the_sets_and_takes_them_off_nobody():
    """On a shared Caster, other projects and project groups may have the sets: the seed puts
    them on "Proxmox demo" and leaves everyone else's alone, with a warning that names who
    else gets the Proxmox token and the Player password."""
    from seed import caster_proxmox
    fake = FakeCaster()
    group = {"projectGroupId": str(uuid.uuid4()), "name": "Range builders"}
    for es in fake.sets:
        es["projects"] = [{"projectId": OTHER_PROJECT, "name": "Red team range"},
                          {"projectId": caster.NET_PROJECT_ID, "name": "Brightwater Exercise Network"}]
    fake.sets[0]["projectGroups"].append(group)
    before = copy.deepcopy(fake.sets)
    logs = []
    (r,) = seed.run(STACK, ["caster_proxmox"], transport=fake, log=logs.append)
    assert r.ok, r.error
    for es, old in zip(fake.sets, before):
        assert es["projects"] == [*old["projects"], {"projectId": caster_proxmox.PROJECT_ID, "name": "Proxmox demo"}]
        assert es["projectGroups"] == old["projectGroups"]
    assert [c["name"] for c in fake.table("connections").values()] == ["proxmox"]
    warn = [m for m in logs if "WARNING" in m]
    assert len(warn) == 2 and all("Red team range" in m and "Brightwater Exercise Network" not in m for m in warn)
    assert "'Proxmox'" in warn[0] and "project group 'Range builders'" in warn[0] and "'Player'" in warn[1]
    assert "Range builders" not in warn[1]
    assert r.stats.deleted == 0
    # a second run changes nothing, and warns again
    logs.clear()
    (r,) = seed.run(STACK, ["caster_proxmox"], transport=fake, log=logs.append)
    assert r.ok and r.stats.changes == 0 and len([m for m in logs if "WARNING" in m]) == 2


RETIRED_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA placeholder"


def _demo_tfvars(fake):
    from seed import caster_proxmox
    (f,) = [f for f in fake.files_of(caster_proxmox.DIRECTORY_ID)
            if f["name"] == caster_proxmox.TFVARS_NAME and f.get("workspaceId")]
    return f


def test_proxmox_demo_replaces_the_retired_placeholder_key():
    """A workspace seeded before the placeholder changed has the all-zero key in its
    terraform.auto.tfvars: the seed swaps that one value for the new placeholder, keeps the
    user's other settings, logs it, and leaves a key of the user's own alone."""
    from seed import caster_proxmox
    fake = FakeCaster()
    (r,) = seed.run(STACK, ["caster_proxmox"], transport=fake, log=lambda m: None)
    assert r.ok, r.error
    f = _demo_tfvars(fake)
    old = (caster_proxmox.TFVARS.replace(caster_proxmox.PLACEHOLDER_KEY, RETIRED_KEY)
           .replace("vm_id          = 12800", "vm_id          = 12842")
           + 'template_vmid  = 12950\n')
    f["content"] = old
    logs = []
    (r,) = seed.run(STACK, ["caster_proxmox"], transport=fake, log=logs.append)
    assert r.ok, r.error
    f = _demo_tfvars(fake)
    assert f["content"] == old.replace(RETIRED_KEY, caster_proxmox.PLACEHOLDER_KEY)
    assert "12842" in f["content"] and "template_vmid  = 12950" in f["content"]
    assert not f.get("lockedById") and r.stats.updated == 1
    assert any("retired placeholder SSH key" in m and caster_proxmox.TFVARS_NAME in m for m in logs), logs
    # a key of the user's own is theirs: nothing changes
    mine = old.replace(RETIRED_KEY, "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJz2S82yttDN8avDbp1WR6CIzw/m7iDbHjYUO8qm6GvI me")
    f["content"] = mine
    (r,) = seed.run(STACK, ["caster_proxmox"], transport=fake, log=lambda m: None)
    assert r.ok and r.stats.changes == 0
    assert _demo_tfvars(fake)["content"] == mine


def test_environment_set_name_agrees():
    from seed import caster_proxmox
    assert caster.ENVIRONMENT_SET_NAME == caster_proxmox.ENVIRONMENT_SET_NAME
    assert caster.PLAYER_SET_NAME == caster_proxmox.PLAYER_SET_NAME == "Player"
    assert set(caster_proxmox.ALLOWED_PROJECTS) == {caster_proxmox.PROJECT_ID, caster.NET_PROJECT_ID}
    assert not caster.RANGE.proxmox  # Alloy's "Brightwater" never gets the token


def test_seed_without_the_set_still_seeds():
    fake = FakeCaster(with_set=False)
    r, logs = run(fake)
    assert r.ok, logs
    assert any("no Environment Set 'Proxmox'" in m for m in logs)


def test_demo_vms_apply_and_reset_destroy_first(pve):
    fake = FakeCaster()
    fake.proxmox = pve
    pve.add(12190, "ubuntu-desktop-clone-test")  # another task's VM in the block
    pve.add(12901, "ubuntu-26.04.1-desktop-template", template=1, status="stopped")
    pve.add(12900, "alpine-3.24.4-template", template=1, status="stopped")
    run(fake)
    s = session(fake)
    planned = caster.plan_demo_vms(s)
    assert planned["status"] == "Planned"
    applied = caster.apply_demo_vms(s, planned)
    assert applied["status"] == "Applied" and set(pve.vms) == {12101, 12102, 12190, 12900, 12901}
    w = caster.demo_workspace(s)
    assert fake.table("state")[w["id"]] == DEMO_ADDRESSES
    r, logs = run(fake, reset=True)
    assert r.ok, logs
    # a destroy run first, then the state is empty: Caster refuses to delete a workspace with state
    destroys = [x for x in fake.table("runs").values() if x.get("isDestroy")]
    assert destroys == []  # the project was deleted with its runs, and seeded again
    assert set(pve.vms) == {12190, 12900, 12901}  # only the video's VMs went
    assert any("running a Caster destroy" in m for m in logs)
    # both sets are on the recreated project again
    for es in fake.sets:
        assert caster.NET_PROJECT_ID in {p["projectId"] for p in es["projects"]}, es["name"]
    assert run(fake)[0].stats.changes == 0


def test_backstop_deletes_only_the_videos_vms(pve):
    fake = FakeCaster()
    run(fake)
    s = session(fake)
    pve.add(12101, "bw-demo-desktop")
    pve.add(12102, "bw-demo-server", status="stopped")
    pve.add(12190, "ubuntu-desktop-clone-test")      # in the block, not ours
    pve.add(12150, "bw-demo-template", template=1)    # ours by name, but a template
    pve.add(12800, "bw-demo-elsewhere")               # ours by name, outside the block
    pve.add(12901, "ubuntu-26.04.1-desktop-template", template=1, status="stopped")
    assert caster.proxmox_cleanup(s) == 2
    assert set(pve.vms) == {12190, 12150, 12800, 12901}
    assert ("POST", "/nodes/pve/qemu/12101/status/stop") in pve.calls
    assert ("POST", "/nodes/pve/qemu/12102/status/stop") not in pve.calls  # already stopped
    assert caster.proxmox_cleanup(s) == 0


def test_failed_destroy_uses_the_backstop(pve):
    fake = FakeCaster(destroy_fails=True)
    run(fake)
    s = session(fake)
    caster.apply_demo_vms(s)
    pve.add(12101, "bw-demo-desktop")
    pve.add(12102, "bw-demo-server")
    w = caster.reset_demo_vms(s)
    assert not pve.vms and w["name"] == "demo"
    assert not [x for x in fake.table("runs").values() if x["workspaceId"] == w["id"]]


def test_failed_destroy_without_credentials_keeps_everything(monkeypatch):
    monkeypatch.setattr(caster, "proxmox_api", lambda: None)
    fake = FakeCaster(destroy_fails=True)
    run(fake)
    s = session(fake)
    caster.apply_demo_vms(s)
    r, logs = run(fake, reset=True)
    assert not r.ok and "state is kept" in (r.error or ""), logs
    w = caster.demo_workspace(s)
    assert fake.table("state")[w["id"]] == DEMO_ADDRESSES  # not orphaned
    assert caster.NET_PROJECT_ID in fake.table("projects")


def test_destroy_demo_vms_keeps_the_workspace(pve):
    fake = FakeCaster()
    fake.proxmox = pve
    run(fake)
    s = session(fake)
    caster.apply_demo_vms(s)
    w = caster.demo_workspace(s)
    caster.destroy_demo_vms(s)
    assert not pve.vms and fake.table("state")[w["id"]] == [] and caster.demo_workspace(s)["id"] == w["id"]


def test_proxmox_api_needs_the_mounted_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("PROXMOX_CREDENTIALS_DIR", str(tmp_path))
    assert caster.proxmox_api() is None
    for k, v in {"url": "https://pve.test:8006", "token": "id=secret", "node": "pve",
                 "pool": "crucible"}.items():
        (tmp_path / k).write_text(v + "\n")
    assert caster.proxmox_api() is None  # no ca.crt: no unverified TLS


def _seed_with_a_retired_key(fake):
    from seed import caster_proxmox
    (r,) = seed.run(STACK, ["caster_proxmox"], transport=fake, log=lambda m: None)
    assert r.ok, r.error
    f = _demo_tfvars(fake)
    f["content"] = caster_proxmox.TFVARS.replace(caster_proxmox.PLACEHOLDER_KEY, RETIRED_KEY)
    return f


def test_the_key_swap_never_takes_another_users_lock():
    """An operator editing the workspace's tfvars holds its lock: the seed leaves the file (and
    the lock) alone and says so, rather than forcing the lock and overwriting their edit."""
    fake = FakeCaster()
    f = _seed_with_a_retired_key(fake)
    f["lockedById"] = ids.user_id("planner")
    before = f["content"]
    logs = []
    (r,) = seed.run(STACK, ["caster_proxmox"], transport=fake, log=logs.append)
    assert r.ok, r.error
    f = _demo_tfvars(fake)
    assert f["content"] == before and f["lockedById"] == ids.user_id("planner")
    assert not any(p.endswith("/actions/force-unlock") for _, p in fake.calls)
    assert any("retired placeholder" in m and "locked" in m for m in logs), logs


def test_the_key_swap_keeps_an_edit_made_before_it_took_the_lock():
    """The seed swaps the key in the file's content as it is once it holds the lock, so an
    operator's save between the seed's read and its lock survives."""
    from seed import caster_proxmox
    fake = FakeCaster()
    f = _seed_with_a_retired_key(fake)
    edited = f["content"].replace("vm_id          = 12800", "vm_id          = 12877")
    real = fake.__call__

    def edit_then_lock(method, url, *a, **kw):
        if url.endswith(f"/api/files/{f['id']}/actions/lock"):
            fake.table("files")[f["id"]]["content"] = edited  # the operator saved just now
        return real(method, url, *a, **kw)

    (r,) = seed.run(STACK, ["caster_proxmox"], transport=edit_then_lock, log=lambda m: None)
    assert r.ok, r.error
    assert _demo_tfvars(fake)["content"] == edited.replace(RETIRED_KEY, caster_proxmox.PLACEHOLDER_KEY)
