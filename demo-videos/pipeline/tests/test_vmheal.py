"""Orphan VMs of the Player video's seed (demo_videos/vmheal.py): a VM an apply cloned on
Proxmox but never saved to the state is imported through Caster and replaced, instead of
failing every apply with "config file already exists". Against the fakes of
tests/test_seed_caster.py, with Caster's import, taint and single-resource routes added."""

import json
import re
import urllib.parse

import pytest

from demo_videos import fingerprint, render, seeding, seedretry, vmheal
from demo_videos.manifest import load_video

from .conftest import REPO
from .test_seed_caster import STACK, FakeProxmox
from .test_seed_player_vms import PVE_VMS, fake_caster, ws

seed = seeding.package(REPO)
from seed import caster, player_vms  # noqa: E402

VM = "proxmox_virtual_environment_vm"
ADDR = {k: f'{VM}.vm["{k}"]' for k in player_vms.VM_IDS}


class OrphanCaster:
    """Wraps the FakeCaster of test_seed_player_vms: an apply of player-vms fails like Proxmox
    does when a VM it would clone already exists (and isn't in the state, or is tainted and so
    replaced); `terraform import` adds a VM that's on the fake Proxmox to the state."""

    def __init__(self, pve, **kw):
        self.fake = fake_caster(**kw)
        self.fake.proxmox = pve
        self.pve = pve
        self.attrs: dict[tuple[str, str], dict] = {}
        self.tainted: set[tuple[str, str]] = set()
        self.imports: list[tuple[str, str]] = []
        self.route_orig = self.fake.route
        self.fake.route = self.route

    def table(self, name):
        return self.fake.table(name)

    def __call__(self, *a):
        return self.fake(*a)

    def route(self, method, path, data):
        path = urllib.parse.unquote(path)
        st = self.table("state")
        if m := re.fullmatch(r"/api/workspaces/([^/]+)/resources/actions/import", path):
            wid = m.group(1)
            node, vmid = data["resourceId"].split("/")
            self.imports.append((data["resourceAddress"], data["resourceId"]))
            assert node == "pve"
            vm = self.pve.vms.get(int(vmid))
            if vm is None:
                return {"resources": [{"address": a} for a in st.get(wid, [])],
                        "errors": ["Error: Cannot import non-existent remote object\n\nWhile attempting ..."]}
            st.setdefault(wid, []).append(data["resourceAddress"])
            self.attrs[(wid, data["resourceAddress"])] = {"name": vm["name"], "vm_id": int(vmid),
                                                          "template": bool(vm["template"]), "node_name": node}
            return {"resources": [{"address": a} for a in st[wid]], "errors": []}
        if m := re.fullmatch(r"/api/workspaces/([^/]+)/resources/actions/taint", path):
            for a in data["resourceAddresses"]:
                assert a in st[m.group(1)] and not data["selectAll"]
                self.tainted.add((m.group(1), a))
            return {"resources": [], "errors": []}
        if m := re.fullmatch(r"/api/workspaces/([^/]+)/resources/(.+)", path):
            if m.group(2) != "actions/remove":
                wid, a = m.groups()
                assert a in st.get(wid, [])
                return {"address": a, "attributes": self.attrs.get((wid, a), {})}
        if m := re.fullmatch(r"/api/runs/([^/]+)/actions/apply", path):
            r = self.table("runs")[m.group(1)]
            w = self.table("ws")[r["workspaceId"]]
            if w["directoryId"] == player_vms.DIRECTORY_ID and not r.get("isDestroy"):
                have = st.get(w["id"], [])
                for key, vmid in player_vms.VM_IDS.items():
                    if ADDR[key] in have and (w["id"], ADDR[key]) in self.tainted:
                        self.pve.vms.pop(vmid)  # replaced: destroyed, cloned again below
                        self.tainted.discard((w["id"], ADDR[key]))
                    elif vmid in self.pve.vms and ADDR[key] not in have:
                        r["status"] = "Failed"  # unable to create VM: config file already exists
                        return r
        return self.route_orig(method, path, data)


@pytest.fixture
def pve(monkeypatch):
    p = FakeProxmox()
    # the heal never needs Proxmox credentials: it goes through Caster
    monkeypatch.setattr(caster, "proxmox_api", lambda: None)
    return p


def seed_run(fake, apps=("player_vms",), **kw):
    logs = []
    results = seedretry.run(REPO, STACK, list(apps), log=logs.append, transport=fake, **kw)
    return results, logs


def orphaned(pve):
    """The state of 2026-12-04: the workspace seeded and applied once, then the state lost while
    both VMs stayed on Proxmox (run 45c9212f cut off before it saved)."""
    fake = OrphanCaster(pve)
    (r,), logs = seed_run(fake)
    assert r.ok, logs
    (w,) = ws(fake)
    fake.table("state")[w["id"]] = []
    fake.imports.clear()
    assert set(PVE_VMS) <= set(pve.vms)
    return fake, w


def test_without_the_heal_the_apply_fails_as_on_the_live_stack(pve):
    fake, _w = orphaned(pve)
    logs = []
    (r,) = seed.run(STACK, ["player_vms"], transport=fake, log=logs.append)  # seed/ alone, no hook
    assert not r.ok and "ended Failed" in (r.error or ""), logs


@pytest.mark.parametrize("retry_s", [0.0, 30.0])
def test_orphans_are_imported_tainted_and_replaced(pve, retry_s):
    fake, w = orphaned(pve)
    pve.add(12101, "bw-demo-desktop")  # the Caster video's: another block
    pve.add(12250, "someone-elses")    # in the block, not one of the seed's VMIDs
    pve.add(12901, "ubuntu-26.04.1-desktop-template", template=1, status="stopped")
    (r,), logs = seed_run(fake, retry_s=retry_s)
    assert r.ok, logs
    assert sorted(fake.imports) == sorted((ADDR[k], f"pve/{v}") for k, v in player_vms.VM_IDS.items())
    assert sum("imported and tainted" in m for m in logs) == 2, logs
    assert sorted(fake.table("state")[w["id"]]) == sorted(player_vms.EXPECTED)
    assert {v: pve.vms[v]["name"] for v in PVE_VMS} == PVE_VMS  # cloned again
    assert {12101, 12250, 12901} <= set(pve.vms)
    runs = [x for x in fake.table("runs").values() if x["workspaceId"] == w["id"]]
    assert [x["status"] for x in runs] == ["Applied", "Applied"]
    # the hook is only there during a seed
    assert not getattr(player_vms.deploy, "vmheal", False)

    # healthy now: nothing imported, nothing applied
    fake.imports.clear()
    (r,), logs = seed_run(fake)
    assert r.ok and r.stats.changes == 0 and not fake.imports, logs


def test_one_orphan_and_one_missing_vm(pve):
    fake, w = orphaned(pve)
    pve.vms.pop(player_vms.VM_IDS["server"])
    (r,), logs = seed_run(fake)
    assert r.ok, logs
    assert any("no VM 12202 on Proxmox to adopt" in m and "non-existent" in m for m in logs), logs
    assert sum("imported and tainted" in m for m in logs) == 1, logs
    assert sorted(fake.table("state")[w["id"]]) == sorted(player_vms.EXPECTED)


def test_no_orphans_no_vms_imports_nothing_harmful(pve):
    fake, w = orphaned(pve)
    for v in PVE_VMS:
        pve.vms.pop(v)
    (r,), logs = seed_run(fake)
    assert r.ok and not fake.tainted, logs
    assert sorted(fake.table("state")[w["id"]]) == sorted(player_vms.EXPECTED)


@pytest.mark.parametrize("name, template", [("pl-demo-other", 0), ("someone-elses", 0), ("pl-demo-desktop", 1)])
def test_a_vm_that_isnt_ours_is_left_alone(pve, name, template):
    fake, w = orphaned(pve)
    vmid = player_vms.VM_IDS["desktop"]
    pve.add(vmid, name, template=template, status="stopped" if template else "running")
    before = json.dumps(pve.vms, sort_keys=True)
    (r,), logs = seed_run(fake)
    assert not r.ok and "left alone" in (r.error or ""), logs
    assert ADDR["desktop"] not in fake.table("state")[w["id"]]  # taken out of the state again
    assert not fake.tainted
    assert json.dumps(pve.vms, sort_keys=True) == before  # nothing on Proxmox changed
    runs = [x for x in fake.table("runs").values() if x["workspaceId"] == w["id"]]
    assert len(runs) == 1  # no apply started


def test_import_refused_falls_through_to_the_apply(pve):
    fake, _w = orphaned(pve)
    orig = fake.route

    def refuse(method, path, data):
        if path.endswith("/resources/actions/import"):
            raise KeyError("403")  # the fake answers 404
        return orig(method, path, data)

    fake.fake.route = refuse
    (r,), logs = seed_run(fake)
    assert not r.ok and any("import of VM 12201 not possible" in m for m in logs), logs


def test_node_comes_from_the_demo_vms_variables():
    assert vmheal.node_of(player_vms, caster) == "pve"

    class Mod:
        TFVARS = 'node = "pve2"\n'

    assert vmheal.node_of(Mod, caster) == "pve2"


def test_only_the_seeds_own_vmids_and_names():
    assert set(vmheal.HEALED) == {"player_vms"}
    assert set(player_vms.VM_IDS.values()) <= set(player_vms.VMIDS)
    assert vmheal._is_ours({"name": "pl-demo-desktop", "vm_id": 12201, "template": False},
                           "pl-demo-desktop", 12201) is None
    assert vmheal._is_ours({"name": "pl-demo-desktop", "vm_id": 12202}, "pl-demo-desktop", 12201)
    assert vmheal._is_ours({"name": "x", "vm_id": 12201}, "pl-demo-desktop", 12201)
    assert vmheal._is_ours({"name": "pl-demo-desktop", "vm_id": 12201, "template": True}, "pl-demo-desktop", 12201)
    assert vmheal._is_ours({}, "pl-demo-desktop", 12201)


def test_vmheal_shapes_no_take_and_no_content_hash():
    assert "vmheal.py" not in fingerprint.RECORDER_MODULES
    assert "seedretry.py" not in fingerprint.RECORDER_MODULES
    for vy in sorted((REPO / "videos").glob("*/video.yaml")):
        video, _issues = load_video(vy, REPO)
        labels = [label for label, _p in render.hash_inputs(REPO, vy.parent, video)]
        assert not any("vmheal" in label or "seedretry" in label for label in labels), (vy, labels)
