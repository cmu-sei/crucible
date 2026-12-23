"""The Player video's VMs (seed/player_vms.py): a workspace in Caster's "Proxmox demo" project
with the Caster video's demo-vms files, applied through Caster, and its safe reset. Against
the in-memory fakes of tests/test_seed_caster.py (Terraform doesn't run: an apply puts the
expected addresses in the state and the VMs on the fake Proxmox)."""

import re

import pytest
import yaml

from demo_videos import seeding

from .conftest import REPO
from .test_seed_caster import STACK, FakeCaster, FakeProxmox

seed = seeding.package(REPO)
from seed import caster, caster_proxmox, ids, player, player_vms  # noqa: E402

PVE_VMS = {12201: "pl-demo-desktop", 12202: "pl-demo-server"}


def fake_caster(sets_on_project=True, **kw):
    fake = FakeCaster(**kw)
    fake.real_dirs[player_vms.DIRECTORY_ID] = (list(player_vms.EXPECTED), dict(PVE_VMS))
    # what seed/caster_proxmox.py leaves: the project, with both sets on it
    fake.new("projects", {"id": player_vms.PROJECT_ID, "name": player_vms.PROJECT_NAME})
    for es in fake.sets:
        es["projects"] = ([{"projectId": player_vms.PROJECT_ID, "name": player_vms.PROJECT_NAME}]
                          if sets_on_project else [])
    return fake


def run(fake, reset=False):
    logs = []
    (r,) = seed.run(STACK, ["player_vms"], reset=reset, transport=fake, log=logs.append)
    return r, logs


@pytest.fixture
def pve(monkeypatch):
    p = FakeProxmox()
    api = caster.Proxmox("https://pve.test:8006", "id=secret", "pve", "crucible", p)
    monkeypatch.setattr(caster, "proxmox_api", lambda: api)
    return p


def ws(fake):
    return [w for w in fake.table("ws").values() if w["directoryId"] == player_vms.DIRECTORY_ID]


def test_ids_names_and_tfvars():
    assert player_vms.STACK_APP == "caster" and player_vms.CLIENT == "caster.ui"
    assert player_vms.PROJECT_ID == caster_proxmox.PROJECT_ID
    assert player_vms.DIRECTORY_ID == ids.seed_id("caster", "directory", "proxmox-demo", "player-vms")
    # the team the Player video's "Virtual Machines" tab is on
    assert player_vms.PLAYER_TEAM_ID == player.team_id("soc")
    assert "soc" in player.APP_TEAMS[player.VM_APP_NAME]
    # its own block and prefix: neither the Caster video's (12100-12199, bw-demo-) nor caster/alpine-vm's 12800
    assert all(v in player_vms.VMIDS for v in player_vms.VM_IDS.values())
    assert not set(player_vms.VMIDS) & set(caster.DEMO_VMIDS) and 12800 not in player_vms.VMIDS
    assert player_vms.VM_PREFIX != caster.DEMO_VM_PREFIX
    # the tfvars set only variables demo-vms declares, and every one it needs changed
    declared = set(re.findall(r'variable "([a-z_]+)"', caster.demo_files()["variables.tf"]))
    tfvars = dict(re.findall(r"^([a-z_]+)\s*=\s*(.+)$", player_vms.TFVARS, re.M))
    assert set(tfvars) == {"name_prefix", "vm_ids", "player_team_id"} <= declared
    assert tfvars["name_prefix"] == '"pl-demo-"'
    assert tfvars["vm_ids"] == "{ desktop = 12201, server = 12202 }"
    assert tfvars["player_team_id"].startswith(f'"{player.team_id("soc")}"')
    assert set(player_vms.EXPECTED) == {f'{k}.vm["{n}"]' for k in ("proxmox_virtual_environment_vm",
                                                                    "crucible_player_virtual_machine")
                                        for n in ("desktop", "server")}


def test_seed_order():
    order = seed.available()
    assert order.index("caster_proxmox") < order.index("player_vms")  # the project and its sets first
    assert order.index("player") < order.index("player_vms")


def test_seed_applies_once_and_is_idempotent(pve):
    fake = fake_caster()
    fake.proxmox = pve
    r, logs = run(fake)
    assert r.ok, logs
    d = fake.table("dirs")[player_vms.DIRECTORY_ID]
    assert d["name"] == "player-vms" and d["projectId"] == player_vms.PROJECT_ID and not d.get("parentId")
    (w,) = ws(fake)
    assert w["name"] == "player"
    files = {(f["name"], f.get("workspaceId")): f["content"] for f in fake.files_of(player_vms.DIRECTORY_ID)}
    assert files == {**{(n, None): c for n, c in caster.demo_files().items()},
                     ("player.auto.tfvars", w["id"]): player_vms.TFVARS}
    runs = [x for x in fake.table("runs").values() if x["workspaceId"] == w["id"]]
    assert [x["status"] for x in runs] == ["Applied"] and not runs[0]["isDestroy"]
    assert sorted(fake.table("state")[w["id"]]) == sorted(player_vms.EXPECTED)
    assert {v: pve.vms[v]["name"] for v in PVE_VMS} == PVE_VMS

    r, logs = run(fake)
    assert r.ok and r.stats.changes == 0, logs
    assert len(fake.table("runs")) == 1

    # an edited tfvars is put back (the seed owns it), and nothing is applied again
    tf = next(f for f in fake.files_of(player_vms.DIRECTORY_ID) if f.get("workspaceId"))
    tf["content"] = "name_prefix = \"x-\"\n"
    r, logs = run(fake)
    assert r.ok and fake.table("files")[tf["id"]]["content"] == player_vms.TFVARS, logs
    assert len(fake.table("runs")) == 1

    # VMs gone from the state (a manual destroy): the next seed applies again
    fake.table("state")[w["id"]] = []
    r, logs = run(fake)
    assert r.ok and len(fake.table("runs")) == 2, logs


def test_seed_needs_the_project_and_its_sets():
    fake = FakeCaster()
    r, logs = run(fake)
    assert not r.ok and "Proxmox demo" in (r.error or "") and not fake.table("runs")

    fake = fake_caster(sets_on_project=False)
    r, logs = run(fake)
    assert not r.ok and "isn't on project 'Proxmox demo'" in (r.error or ""), logs
    assert not fake.table("runs")


def test_without_proxmox_both_seeds_skip_and_succeed():
    """No Environment Set "Proxmox" in Caster (Proxmox isn't set up): caster_proxmox and
    player_vms log that they skipped, change nothing and succeed, so `demo-videos seed` passes."""
    fake = FakeCaster(with_set=False)
    logs = []
    results = seed.run(STACK, ["caster_proxmox", "player_vms"], transport=fake, log=logs.append)
    assert [r.ok for r in results] == [True, True], [r.error for r in results]
    assert all(r.stats.changes == 0 for r in results)
    skipped = [m for m in logs if "no Caster Environment Set 'Proxmox'" in m and "skipped" in m]
    assert len(skipped) == 2, logs
    assert not fake.table("projects") and not fake.table("runs")


def test_reset_destroys_first_and_deletes_only_its_vms(pve):
    fake = fake_caster()
    fake.proxmox = pve
    pve.add(12101, "bw-demo-desktop")          # the Caster video's
    pve.add(12250, "someone-elses")            # in the block, not ours
    pve.add(12901, "ubuntu-26.04.1-desktop-template", template=1, status="stopped")
    run(fake)
    assert set(PVE_VMS) <= set(pve.vms)
    logs = []
    s = seed.Session(STACK, transport=fake, log=logs.append).app("player_vms")
    player_vms.reset(s)
    assert any("running a Caster destroy" in m for m in logs), logs
    assert player_vms.DIRECTORY_ID not in fake.table("dirs") and not ws(fake)
    assert set(pve.vms) == {12101, 12250, 12901}
    assert player_vms.PROJECT_ID in fake.table("projects")  # caster_proxmox's, kept


def test_failed_destroy_uses_its_own_backstop(pve):
    fake = fake_caster(destroy_fails=True)
    run(fake)
    for vmid, name in PVE_VMS.items():
        pve.add(vmid, name)
    pve.add(12101, "bw-demo-desktop")
    pve.add(12203, "pl-demo-template", template=1)  # ours by name, but a template
    s = seed.Session(STACK, transport=fake, log=lambda m: None).app("player_vms")
    player_vms.reset(s)
    assert set(pve.vms) == {12101, 12203} and not ws(fake)


def test_failed_destroy_without_credentials_keeps_everything(monkeypatch):
    monkeypatch.setattr(caster, "proxmox_api", lambda: None)
    fake = fake_caster(destroy_fails=True)
    run(fake)
    r, logs = run(fake, reset=True)
    assert not r.ok and "state is kept" in (r.error or ""), logs
    (w,) = ws(fake)
    assert sorted(fake.table("state")[w["id"]]) == sorted(player_vms.EXPECTED)


def test_in_no_videos_content_hash():
    for vy in sorted((REPO / "videos").glob("*/video.yaml")):
        apps = (yaml.safe_load(vy.read_text()) or {}).get("seed") or []
        labels = [label for label, _p in seeding.hash_files(REPO, apps)]
        assert "seed/player_vms.py" not in labels, (vy, labels)
