"""The Caster seed (seed/caster.py) and its scene helpers, against an in-memory fake of
Caster's API (the routes the module calls, as in Caster 3.8's Swagger document).

Terraform doesn't run here: a run goes Planning -> Planned on create and Applied on apply,
and an apply puts the workspace's planned addresses into its state."""

import copy
import json
import re
import urllib.parse
import uuid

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
        if path == "/api/assignments" and method == "POST":
            for c in data["changes"]:
                es = next(x for x in self.sets if x["id"] == c["environmentSetId"])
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
