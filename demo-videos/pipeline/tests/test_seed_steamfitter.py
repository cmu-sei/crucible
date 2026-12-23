"""The Steamfitter seed (seed/steamfitter.py) against an in-memory fake of its API.

Steamfitter picks every id itself, so the fake does too; the seed matches objects by name.
The live check is tests/test_seed_live.py (marked `live`)."""

import copy
import json
import re
import urllib.parse
import uuid

from demo_videos import seeding
from demo_videos.stack import parse as parse_stack

from .conftest import REPO

seed = seeding.package(REPO)
from seed import ids, steamfitter  # noqa: E402

STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {"steamfitter": {"base_url": "http://steamfitter.test", "client": "steamfitter.ui"}},
    "users": {"passwords": {"admin": "pw"}},
}, "<test>")


class FakeSteamfitter:
    """Keycloak's token endpoint and the Steamfitter routes the seed calls."""

    def __init__(self):
        self.t: dict[str, dict[str, dict]] = {}
        self.calls: list[tuple[str, str]] = []

    def table(self, name):
        return self.t.setdefault(name, {})

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and "keycloak" not in c[1]]

    def new(self, table, obj):
        obj = {k: v for k, v in obj.items() if k != "id" or table == "users"}
        obj.setdefault("id", str(uuid.uuid4()))
        self.table(table)[obj["id"]] = obj
        return obj

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        u = urllib.parse.urlparse(url)
        if u.netloc == "keycloak.test":
            return 200, json.dumps({"access_token": "tok", "expires_in": 300}).encode()
        assert u.netloc == "steamfitter-api.test", url
        data = json.loads(body) if body else None
        try:
            status, obj = self.route(method, u.path, data)
        except KeyError:
            return 404, b'{"title":"not found"}'
        return status, (json.dumps(obj).encode() if obj is not None else b"")

    def delete_task(self, tid):
        self.table("tasks").pop(tid)
        for child in [k for k, v in self.table("tasks").items() if v.get("triggerTaskId") == tid]:
            self.delete_task(child)

    def delete_container(self, key, oid):
        for table in ("tasks", "memberships", "vmcredentials", "results"):
            for k in [k for k, v in self.table(table).items() if v.get(key) == oid]:
                self.table(table).pop(k, None)

    def route(self, method, path, data):
        T = self.table
        lists = [
            (r"/api/scenariotemplates/([^/]+)/tasks", "tasks", "scenarioTemplateId"),
            (r"/api/scenarios/([^/]+)/tasks", "tasks", "scenarioId"),
            (r"/api/scenariotemplates/([^/]+)/memberships", "memberships", "scenarioTemplateId"),
            (r"/api/scenarios/([^/]+)/memberships", "memberships", "scenarioId"),
            (r"/api/scenariotemplates/([^/]+)/vmcredentials", "vmcredentials", "scenarioTemplateId"),
            (r"/api/scenarios/([^/]+)/results", "results", "scenarioId"),
        ]
        for rx, table, key in lists:
            if m := re.fullmatch(rx, path):
                if method == "GET":
                    return 200, [v for v in T(table).values() if v.get(key) == m.group(1)]
                if method == "POST" and table == "memberships":
                    return 201, self.new("memberships", data)
        if method == "GET" and path in ("/api/users", "/api/scenariotemplates", "/api/scenarios"):
            return 200, list(T(path.rsplit("/", 1)[1]).values())
        if method == "POST" and path in ("/api/users", "/api/tasks", "/api/vmcredentials"):
            return 201, self.new(path.rsplit("/", 1)[1], data)
        if method == "POST" and path == "/api/scenariotemplates":
            tpl = self.new("scenariotemplates", data)
            self.new("memberships", {"scenarioTemplateId": tpl["id"], "userId": ids.user_id("admin"),
                                     "roleId": steamfitter.ROLE_MANAGER})
            return 201, tpl
        if method == "POST" and (m := re.fullmatch(r"/api/scenariotemplates/([^/]+)/scenarios", path)):
            tpl = T("scenariotemplates")[m.group(1)]
            sc = self.new("scenarios", {"name": tpl["name"] + data["nameSuffix"], "status": "ready",
                                        "viewId": data["viewId"], "view": None, "scenarioTemplateId": tpl["id"]})
            self.new("memberships", {"scenarioId": sc["id"], "userId": ids.user_id("admin"),
                                     "roleId": steamfitter.ROLE_MANAGER})
            copies = {}
            for t in [t for t in T("tasks").values() if t.get("scenarioTemplateId") == tpl["id"]]:
                copies[t["id"]] = self.new("tasks", {**t, "scenarioTemplateId": None, "scenarioId": sc["id"]})
            for c in copies.values():
                if c.get("triggerTaskId"):
                    c["triggerTaskId"] = copies[c["triggerTaskId"]]["id"]
            return 201, sc
        items = [("/api/users/", "users"), ("/api/scenariotemplates/memberships/", "memberships"),
                 ("/api/scenarios/memberships/", "memberships"), ("/api/scenariotemplates/", "scenariotemplates"),
                 ("/api/scenarios/", "scenarios"), ("/api/tasks/", "tasks"), ("/api/vmcredentials/", "vmcredentials")]
        for prefix, table in items:
            if path.startswith(prefix) and "/" not in path[len(prefix):]:
                oid = path[len(prefix):]
                rows = T(table)
                if method == "GET":
                    return 200, rows[oid]
                if method == "PUT":
                    rows[oid] = {**rows[oid], **{k: v for k, v in data.items() if k != "id"}}
                    return 200, rows[oid]
                if method == "DELETE":
                    if table == "tasks":
                        self.delete_task(oid)
                    else:
                        rows.pop(oid)
                    if table == "scenariotemplates":
                        self.delete_container("scenarioTemplateId", oid)
                    if table == "scenarios":
                        self.delete_container("scenarioId", oid)
                    return 204, None
        raise AssertionError(f"fake Steamfitter has no route {method} {path}")


def run(fake, reset=False):
    logs = []
    (result,) = seed.run(STACK, ["steamfitter"], reset=reset, transport=fake, log=logs.append)
    return result, logs


def template_tasks(fake, name=steamfitter.TEMPLATE_NAME):
    """The tasks of the scenario template `name` (the seeded "Brightwater injects")."""
    tids = {k for k, v in fake.table("scenariotemplates").items() if v.get("name") == name}
    return [t for t in fake.table("tasks").values() if t.get("scenarioTemplateId") in tids]


def template_names(fake):
    return sorted(t["name"] for t in fake.table("scenariotemplates").values())


def scenario(fake):
    (sc,) = [s for s in fake.table("scenarios").values() if s["name"] == steamfitter.SCENARIO_NAME]
    return sc


def test_content_follows_the_storyboard():
    names = [t.name for t in steamfitter.TASKS]
    assert len(set(names)) == len(names)
    assert "Drop ransom note on HSM-HMI-02" in names
    assert steamfitter.TEMPLATE_NAME == "Brightwater injects"
    keys = {t.key for t in steamfitter.TASKS}
    seen = set()
    for t in steamfitter.TASKS:  # parents come first, and follow-ons have one
        assert (t.parent is None) == (t.trigger in ("Time", "Manual")), t.key
        assert t.parent is None or (t.parent in keys and t.parent in seen), t.key
        assert t.vm_mask, t.key
        seen.add(t.key)
    triggers = {t.trigger for t in steamfitter.TASKS}
    assert {"Time", "Success", "Failure", "Manual"} <= triggers
    assert any(t.delay_s for t in steamfitter.TASKS)
    # the task a scene adds on camera isn't in the seed
    assert "Stop the historian service on HIST-01" not in names


def test_seed_is_idempotent():
    fake = FakeSteamfitter()
    r1, logs = run(fake)
    assert r1.ok, logs
    assert template_names(fake) == [steamfitter.TEMPLATE_NAME, steamfitter.OT_TEMPLATE_NAME]
    assert len(template_tasks(fake)) == len(steamfitter.TASKS)
    by_name = {t["name"]: t for t in template_tasks(fake)}
    note = by_name["Drop ransom note on HSM-HMI-02"]
    assert by_name[next(t.name for t in steamfitter.TASKS if t.key == "open-invoice")]["id"] == note["triggerTaskId"]
    sc = scenario(fake)
    assert sc["status"] == "ready" and sc["viewId"] == ids.PLAYER_VIEW and sc["view"] == steamfitter.VIEW_NAME
    tpl = steamfitter.find_template(seeding_app(fake))
    assert tpl["defaultVmCredentialId"] in fake.table("vmcredentials")
    assert fake.table("users")[ids.user_id("planner")]["roleId"] == steamfitter.SYSTEM_OBSERVER
    before = copy.deepcopy(fake.table("tasks")), copy.deepcopy(fake.table("scenarios"))
    fake.calls.clear()
    r2, logs = run(fake)
    assert r2.ok and r2.stats.changes == 0, logs
    assert fake.writes() == [] and (fake.table("tasks"), fake.table("scenarios")) == before


def test_seed_plant_ot_template():
    """The plant team's shorter template (Alloy's OT event template links it): 2 hours, the
    control-room tasks, the credential, no memberships but the creator's; nothing in the
    seeded template changes."""
    fake = FakeSteamfitter()
    r, logs = run(fake)
    assert r.ok, logs
    ot = steamfitter.find_ot_template(seeding_app(fake))
    assert ot["name"] == ids.STEAMFITTER_OT_TEMPLATE_NAME == "Brightwater plant OT injects"
    assert ot["durationHours"] == 2 and ot["defaultVmCredentialId"] in fake.table("vmcredentials")
    tasks = template_tasks(fake, steamfitter.OT_TEMPLATE_NAME)
    assert sorted(t["name"] for t in tasks) == sorted(t.name for t in steamfitter.OT_TASKS)
    assert all(t.delay_s or t.trigger == "Manual" for t in steamfitter.OT_TASKS)  # nothing runs at once
    members = [m for m in fake.table("memberships").values() if m.get("scenarioTemplateId") == ot["id"]]
    assert {m["userId"] for m in members} <= {ids.user_id("admin")}
    assert len(template_tasks(fake)) == len(steamfitter.TASKS)
    fake.new("tasks", {"name": "Extra", "scenarioTemplateId": ot["id"]})
    r, logs = run(fake)
    assert r.stats.changes == 1 and any("- task Extra" in x for x in logs), logs
    assert run(fake)[0].stats.changes == 0


def test_seed_repairs_a_take():
    """What a take leaves (a task added on camera, a started scenario) the next seed undoes."""
    fake = FakeSteamfitter()
    run(fake)
    tid = steamfitter.template_id(seeding_app(fake))
    note = next(t for t in template_tasks(fake) if t["name"] == "Drop ransom note on HSM-HMI-02")
    fake.new("tasks", {"name": "Stop the historian service on HIST-01", "scenarioTemplateId": tid,
                       "triggerTaskId": note["id"]})
    sc = scenario(fake)
    sc["status"] = "active"
    fake.new("results", {"scenarioId": sc["id"], "status": "error"})
    r, logs = run(fake)
    assert r.ok, logs
    assert len(template_tasks(fake)) == len(steamfitter.TASKS)
    sc2 = scenario(fake)
    assert sc2["id"] != sc["id"] and sc2["status"] == "ready"
    assert not fake.table("results")
    r, logs = run(fake)
    assert r.stats.changes == 0, logs


def test_reset_and_scene_helpers():
    fake = FakeSteamfitter()
    run(fake)
    r, logs = run(fake, reset=True)
    assert r.ok, logs
    assert len(template_names(fake)) == 2 and len(fake.table("scenarios")) == 1
    s = seeding_app(fake)
    tid = steamfitter.template_id(s)
    fake.new("tasks", {"name": "Extra", "scenarioTemplateId": tid})
    assert steamfitter.delete_task(s, "Extra") == 1
    try:
        steamfitter.delete_task(s, "Drop ransom note on HSM-HMI-02")
    except ValueError:
        pass
    else:
        raise AssertionError("delete_task deleted a seeded task")
    cam = steamfitter.CAMERA_SCENARIO_NAMES[0]
    assert cam == "Brightwater injects - Exercise Planner"
    fake.new("scenarios", {"name": cam, "status": "ready", "scenarioTemplateId": tid})
    fake.new("scenarios", {"name": "Alloy event scenario", "status": "active", "scenarioTemplateId": tid})
    assert steamfitter.delete_scenario(s, cam) == 1
    try:
        steamfitter.delete_scenario(s, steamfitter.SCENARIO_NAME)
    except ValueError:
        pass
    else:
        raise AssertionError("delete_scenario deleted the seeded scenario")
    fake.new("scenarios", {"name": cam, "status": "ready", "scenarioTemplateId": tid})
    r, logs = run(fake)
    assert r.ok and r.stats.deleted == 1, logs
    names = sorted(x["name"] for x in fake.table("scenarios").values())
    assert names == ["Alloy event scenario", steamfitter.SCENARIO_NAME]  # others' scenarios stay
    scenario(fake)["status"] = "ended"
    assert steamfitter.reset_scenario(s)["status"] == "ready"


def seeding_app(fake):
    from seed import Session  # noqa: PLC0415
    return Session(STACK, transport=fake, log=lambda m: None).app("steamfitter")
