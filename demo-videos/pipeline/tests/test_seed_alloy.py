"""The Alloy seed (seed/alloy.py) against an in-memory fake of its API.

The live check is tests/test_seed_live.py (marked `live`)."""

import json
import re
import urllib.parse
import uuid

import pytest

from demo_videos import seeding
from demo_videos.stack import parse as parse_stack

from .conftest import REPO

seed = seeding.package(REPO)
from seed import alloy, ids  # noqa: E402
from seed.core import AppSeed, Api  # noqa: E402

STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {"alloy": {"base_url": "http://alloy.test", "client": "alloy.ui"}},
    "users": {"passwords": {"admin": "pw", "soc-1": "pw"}},
}, "<test>")

SCENARIO_TEMPLATE = "99a7732e-9daf-4ae1-8417-88a5c0be25bd"


class FakeAlloy:
    """Keycloak's token endpoint and the Alloy routes the seed calls."""

    def __init__(self, steamfitter=True):
        self.users: dict[str, dict] = {}
        self.templates: dict[str, dict] = {}
        self.events: dict[str, dict] = {}
        self.memberships: dict[str, dict] = {}
        self.scenario_templates = ([{"id": SCENARIO_TEMPLATE, "name": ids.STEAMFITTER_TEMPLATE_NAME}]
                                   if steamfitter else [])
        self.calls: list[tuple[str, str]] = []

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and "keycloak" not in c[1]]

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        u = urllib.parse.urlparse(url)
        if u.netloc == "keycloak.test":
            return 200, json.dumps({"access_token": "tok", "expires_in": 300}).encode()
        assert u.netloc == "alloy-api.test", url
        data = json.loads(body) if body else None
        try:
            status, obj = self.route(method, u.path, data)
        except KeyError:
            return 404, b'{"title":"not found"}'
        return status, (json.dumps(obj).encode() if obj is not None else b"")

    def route(self, method, path, data):
        if path == "/api/users":
            if method == "GET":
                return 200, list(self.users.values())
            self.users[data["id"]] = dict(data)
            return 201, data
        if m := re.fullmatch(r"/api/users/([^/]+)", path):
            self.users[m[1]]  # 404 if missing
            self.users[m[1]] = dict(data)
            return 200, data
        if path == "/api/scenariotemplates":
            return 200, self.scenario_templates
        if path == "/api/eventtemplates":
            if method == "GET":
                return 200, list(self.templates.values())
            t = {**data, "id": data.get("id") or str(uuid.uuid4())}
            self.templates[t["id"]] = t
            return 201, t
        if m := re.fullmatch(r"/api/eventtemplates/([^/]+)", path):
            if method == "GET":
                return 200, self.templates[m[1]]
            if method == "PUT":
                self.templates[m[1]].update(data)
                return 200, self.templates[m[1]]
            if method == "DELETE":
                self.templates.pop(m[1])
                for k in [k for k, e in self.events.items() if e["eventTemplateId"] == m[1]]:
                    self.events.pop(k)
                return 204, None
        if m := re.fullmatch(r"/api/eventtemplates/([^/]+)/memberships", path):
            return 200, [x for x in self.memberships.values() if x["eventTemplateId"] == m[1]]
        if m := re.fullmatch(r"/api/eventtemplates/memberships/([^/]+)", path):
            self.memberships.pop(m[1])
            return 204, None
        if m := re.fullmatch(r"/api/eventtemplates/([^/]+)/events", path):
            if method == "GET":
                return 200, [e for e in self.events.values() if e["eventTemplateId"] == m[1]]
            e = {"id": str(uuid.uuid4()), "eventTemplateId": m[1], "name": "launch", "status": "Creating"}
            self.events[e["id"]] = e
            return 201, e
        if path == "/api/events":
            return 200, list(self.events.values())
        if m := re.fullmatch(r"/api/events/([^/]+)/end", path):
            assert method == "DELETE" and self.events[m[1]]["status"] == "Active"
            self.events[m[1]]["status"] = "Ended"
            return 200, self.events[m[1]]
        if m := re.fullmatch(r"/api/events/([^/]+)", path):
            if method == "GET":
                return 200, self.events[m[1]]
            self.events.pop(m[1])
            return 204, None
        raise AssertionError(f"unexpected {method} {path}")


def run(fake):
    s = AppSeed("alloy", Api("http://alloy-api.test", lambda: "tok", fake), log=lambda m: None, stack=STACK)
    alloy.seed(s)
    return s


def test_ids_and_names():
    assert alloy.TEMPLATE_ID == ids.seed_id("alloy", "eventtemplate", "soc-practice")
    assert alloy.TEMPLATE_NAME not in alloy.CAMERA_TEMPLATE_NAMES
    assert alloy.CLONE_NAME == alloy.TEMPLATE_NAME + " - clone"
    assert len(alloy.TEMPLATE_DESCRIPTION) < 80  # Alloy's admin list cuts longer ones
    assert len(alloy.CAMERA_TEMPLATE_DESCRIPTION) < 80
    assert alloy.CAMERA_TEMPLATE_HOURS < alloy.TEMPLATE_HOURS  # the plant team's shorter version
    # a launch of either template leaves a scenario the seed recognises
    _views, scenarios = alloy.launch_names()
    assert scenarios == ("Brightwater injects- ", "Brightwater plant OT injects- ")
    # Alloy forwards the user's token: it needs every linked app's audience
    for aud in ("alloy", "player", "caster", "steamfitter"):
        assert aud in alloy.SCOPE.split()


def test_seed_links_the_three_apps_and_is_idempotent():
    fake = FakeAlloy()
    s = run(fake)
    t = fake.templates[alloy.TEMPLATE_ID]
    # the Player view template (named in Alloy's editor), not the exercise view
    assert t["viewId"] == ids.PLAYER_TEMPLATE_VIEW != ids.PLAYER_VIEW
    assert t["directoryId"] == ids.CASTER_DIRECTORY
    assert t["scenarioTemplateId"] == SCENARIO_TEMPLATE
    assert t["isPublished"] is True and t["durationHours"] == alloy.TEMPLATE_HOURS
    assert set(fake.users) == {ids.user_id(u) for u in ids.USERS}
    assert s.stats.created == len(ids.USERS) + 1
    fake.calls.clear()
    s2 = run(fake)
    assert (s2.stats.created, s2.stats.updated, s2.stats.deleted) == (0, 0, 0)
    assert fake.writes() == []


def test_missing_steamfitter_template_is_left_unlinked_then_filled_in():
    fake = FakeAlloy(steamfitter=False)
    run(fake)
    assert fake.templates[alloy.TEMPLATE_ID]["scenarioTemplateId"] is None
    fake.scenario_templates = [{"id": SCENARIO_TEMPLATE, "name": ids.STEAMFITTER_TEMPLATE_NAME}]
    s = run(fake)
    assert fake.templates[alloy.TEMPLATE_ID]["scenarioTemplateId"] == SCENARIO_TEMPLATE
    assert s.stats.updated == 1


def test_seed_deletes_events_camera_templates_and_members():
    fake = FakeAlloy()
    run(fake)
    for name in alloy.CAMERA_TEMPLATE_NAMES:
        fake.templates[name] = {"id": name, "name": name}
    fake.events["e1"] = {"id": "e1", "eventTemplateId": alloy.TEMPLATE_ID, "name": "old take", "status": "Failed"}
    fake.memberships["m1"] = {"id": "m1", "eventTemplateId": alloy.TEMPLATE_ID, "userId": "x"}
    s = run(fake)
    assert set(fake.templates) == {alloy.TEMPLATE_ID}
    assert fake.events == {} and fake.memberships == {}
    assert s.stats.deleted == 4


def test_seed_and_reset_leave_other_peoples_events_alone():
    """On a shared Alloy, the seed ends and deletes only the events of its own templates (the
    seeded one and the ones the video makes on camera), never another template's."""
    fake = FakeAlloy()
    run(fake)
    fake.templates["theirs"] = {"id": "theirs", "name": "Red team range"}
    fake.templates["clone"] = {"id": "clone", "name": alloy.CAMERA_TEMPLATE_NAME}
    fake.events["mine"] = {"id": "mine", "eventTemplateId": alloy.TEMPLATE_ID, "name": "take", "status": "Ended"}
    fake.events["cam"] = {"id": "cam", "eventTemplateId": "clone", "name": "cam take", "status": "Failed"}
    theirs = {"id": "e-theirs", "eventTemplateId": "theirs", "name": "red team", "status": "Active"}
    fake.events["e-theirs"] = dict(theirs)
    s = run(fake)
    assert fake.events == {"e-theirs": theirs} and "theirs" in fake.templates
    assert ("DELETE", "http://alloy-api.test/api/events/e-theirs/end") not in fake.calls
    alloy.reset(s)
    assert fake.events == {"e-theirs": theirs} and "theirs" in fake.templates
    assert not any("e-theirs" in url for method, url in fake.calls if method != "GET")


def test_reset_deletes_the_template():
    fake = FakeAlloy()
    s = run(fake)
    alloy.reset(s)
    assert fake.templates == {}


def test_delete_camera_template_refuses_the_seeded_name():
    s = AppSeed("alloy", Api("http://alloy-api.test", lambda: "tok", FakeAlloy()), log=lambda m: None)
    with pytest.raises(ValueError):
        alloy.delete_camera_template(s, (alloy.TEMPLATE_NAME,))


def test_wait_event_returns_on_status():
    fake = FakeAlloy()
    s = run(fake)
    fake.events["e1"] = {"id": "e1", "eventTemplateId": alloy.TEMPLATE_ID, "name": "x", "status": "Failed"}
    assert alloy.wait_event(s, "e1", ("Failed",), timeout_s=1)["status"] == "Failed"
    assert [e["id"] for e in alloy.events(s, "Failed")] == ["e1"]


def test_seed_ends_a_running_event_before_deleting_it():
    fake = FakeAlloy()
    run(fake)
    fake.events["e1"] = {"id": "e1", "eventTemplateId": alloy.TEMPLATE_ID, "name": "take", "status": "Active"}
    run(fake)
    assert ("DELETE", "http://alloy-api.test/api/events/e1/end") in fake.calls
    assert fake.events == {}


OTHER_STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {app: {"base_url": f"http://{app}.test", "client": f"{app}.ui",
                   "vars": {"api_url": f"http://{app}-api.test"}}
             for app in ("alloy", "player", "caster", "steamfitter")},
    "users": {"passwords": {"admin": "pw"}},
}, "<test>")


class FakeOthers:
    """Player views, Caster workspaces and Steamfitter scenarios, for clear_launches()."""

    def __init__(self):
        soc1 = ids.user_id("soc-1")
        self.rows = {
            "player-api.test": {"/api/views": [
                {"id": ids.PLAYER_VIEW, "name": "Brightwater Ransomware Exercise"},
                {"id": "v-take", "name": alloy.TEMPLATE_NAME + " - SOC Analyst 1"},
                {"id": "v-other", "name": "Brightwater Tabletop Drill"},
                {"id": "v-by-id", "name": "renamed copy"}]},
            "caster-api.test": {f"/api/directories/{ids.CASTER_DIRECTORY}/workspaces": [
                {"id": "w-soc", "name": "soc"},
                {"id": "w-take", "name": f"soc_analyst_1-{soc1}"}]},
            "steamfitter-api.test": {"/api/scenarios": [
                {"id": "s-seed", "name": "Brightwater injects - exercise day"},
                {"id": "s-planner", "name": "Brightwater injects - Exercise Planner"},
                {"id": "s-take", "name": "Brightwater injects- SOC Analyst 1"}]},
        }
        self.deleted: list[str] = []

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlparse(url)
        if u.netloc == "keycloak.test":
            return 200, json.dumps({"access_token": "tok", "expires_in": 300}).encode()
        if method == "GET":
            return 200, json.dumps(self.rows[u.netloc][u.path]).encode()
        assert method == "DELETE", url
        self.deleted.append(u.path.rsplit("/", 1)[1])
        return 204, b""


def test_clear_launches_deletes_only_what_launches_left():
    fake = FakeOthers()
    s = AppSeed("alloy", Api("http://alloy-api.test", lambda: "tok", fake), log=lambda m: None, stack=OTHER_STACK)
    n = alloy.clear_launches(s, {"view": {"v-by-id"}})
    assert sorted(fake.deleted) == ["s-take", "v-by-id", "v-take", "w-take"]
    assert n == 4 and s.stats.deleted == 4
