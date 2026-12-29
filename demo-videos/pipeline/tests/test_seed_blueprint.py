"""The Blueprint seed (seed/blueprint.py) against an in-memory fake of its API.

The fake answers like Blueprint's main branch after 1.10.0: client-chosen ids, numbers
written as strings ("2100"), a data value created for every (event, data field) pair, unit
members listed only per unit (no GET unitusers), and the other apps' lists for the push
cleanup. The live check is tests/test_seed_live.py (marked `live`)."""

import copy
import json
import re
import urllib.parse
import uuid

from demo_videos import seeding
from demo_videos.stack import parse as parse_stack

from .conftest import REPO

seed = seeding.package(REPO)
from seed import blueprint, ids  # noqa: E402

STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {app: {"base_url": f"http://{app}.test", "client": f"{app}.ui"}
             for app in ("blueprint", "player", "gallery", "cite")},
    "users": {"passwords": {"admin": "pw"}},
}, "<test>")

#: Blueprint's API writes these numbers as strings.
NUMERIC = blueprint._NUMERIC

#: list path suffix under /api/msels/{id}/ -> table
MSEL_LISTS = {"teams": "teams", "teamusers": "teamusers", "organizations": "organizations", "moves": "moves",
              "cards": "cards", "teamcards": "teamcards", "dataFields": "datafields",
              "scenarioEvents": "events", "datavalues": "datavalues", "playerApplications": "playerapps",
              "teamplayerApplications": "teamplayerapps", "usermselroles": "usermselroles",
              "mselunits": "mselunits"}
#: create path -> table
CREATES = {"/api/teams": "teams", "/api/teamusers": "teamusers", "/api/organizations": "organizations",
           "/api/moves": "moves", "/api/cards": "cards", "/api/teamcards": "teamcards",
           "/api/dataFields": "datafields", "/api/dataOptions": "dataoptions", "/api/scenarioEvents": "events",
           "/api/dataValues": "datavalues", "/api/playerApplications": "playerapps",
           "/api/teamplayerApplications": "teamplayerapps", "/api/users": "users", "/api/units": "units",
           "/api/unitusers": "unitusers", "/api/mselunits": "mselunits", "/api/msels": "msels"}
ITEMS = {"teams": "teams", "teamusers": "teamusers", "organizations": "organizations", "moves": "moves",
         "cards": "cards", "teamcards": "teamcards", "dataFields": "datafields", "dataOptions": "dataoptions",
         "scenarioEvents": "events", "dataValues": "datavalues", "playerApplications": "playerapps",
         "teamplayerApplications": "teamplayerapps", "users": "users", "units": "units", "unitusers": "unitusers",
         "mselunits": "mselunits", "msels": "msels", "usermselroles": "usermselroles"}


def stringify(obj):
    return {k: (str(v) if k in NUMERIC and isinstance(v, (int, float)) and not isinstance(v, bool) else v)
            for k, v in obj.items()}


class FakeBlueprint:
    """Keycloak's token endpoint, Blueprint's routes the seed calls, and the other apps' lists."""

    def __init__(self):
        self.t: dict[str, dict[str, dict]] = {}
        self.calls: list[tuple[str, str]] = []
        self.other: dict[str, list[dict]] = {"/api/views": [], "/api/collections": [], "/api/evaluations": [],
                                             "/api/scoringModels": []}
        self.deleted_other: list[str] = []

    def table(self, name):
        return self.t.setdefault(name, {})

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and "keycloak" not in c[1]]

    def new(self, table, obj):
        obj = dict(obj)
        if not obj.get("id"):
            obj["id"] = str(uuid.uuid4())
        self.table(table)[obj["id"]] = obj
        return obj

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        u = urllib.parse.urlparse(url)
        if u.netloc == "keycloak.test":
            return 200, json.dumps({"access_token": "tok", "expires_in": 300}).encode()
        data = json.loads(body) if body else None
        if u.netloc != "blueprint-api.test":
            return self.other_app(method, u.netloc, u.path)
        try:
            status, obj = self.route(method, u.path, data)
        except KeyError:
            return 404, b'{"title":"not found"}'
        if isinstance(obj, dict):
            obj = stringify(obj)
        elif isinstance(obj, list):
            obj = [stringify(o) for o in obj]
        return status, (json.dumps(obj).encode() if obj is not None else b"")

    def other_app(self, method, host, path):
        if method == "GET" and path in self.other:
            return 200, json.dumps(self.other[path]).encode()
        if method == "DELETE":
            self.deleted_other.append(f"{host}{path}")
            for items in self.other.values():
                items[:] = [o for o in items if not path.endswith("/" + o["id"])]
            return 204, b""
        raise AssertionError(f"fake has no route {method} {host}{path}")

    # -- Blueprint ---------------------------------------------------------------

    def add_values_for_event(self, eid, values=()):
        given = {v["dataFieldId"]: v for v in values}
        for f in self.table("datafields").values():
            v = given.get(f["id"], {})
            self.new("datavalues", {"scenarioEventId": eid, "dataFieldId": f["id"], "value": v.get("value")})

    def route(self, method, path, data):
        T = self.table
        if m := re.fullmatch(r"/api/msels/([^/]+)/scoringmodel", path):
            if method == "GET":
                if m.group(1) not in T("scoringmodels"):
                    return 204, None
                return 200, T("scoringmodels")[m.group(1)]
            T("scoringmodels")[m.group(1)] = data
            return 200, data
        if m := re.fullmatch(r"/api/msels/([^/]+)/user/([^/]+)/role/([^/]+)/add", path):
            self.new("usermselroles", {"mselId": m.group(1), "userId": m.group(2), "role": m.group(3),
                                       "citeEvaluationRole": None, "galleryExhibitRole": None})
            return 200, {}
        if m := re.fullmatch(r"/api/msels/([^/]+)/users/([^/]+)/integrationroles", path):
            for r in T("usermselroles").values():
                if r["mselId"] == m.group(1) and r["userId"] == m.group(2):
                    r["citeEvaluationRole"] = data["citeEvaluationRole"]
                    r["galleryExhibitRole"] = data["galleryExhibitRole"]
            return 200, []
        if m := re.fullmatch(r"/api/msels/([^/]+)/([A-Za-z]+)", path):
            mid, kind = m.groups()
            table = MSEL_LISTS[kind]
            if kind == "datavalues":
                evs = {e["id"] for e in T("events").values() if e["mselId"] == mid}
                return 200, [v for v in T(table).values() if v["scenarioEventId"] in evs]
            if kind in ("teamusers", "teamcards", "teamplayerApplications"):
                teams = {t["id"] for t in T("teams").values() if t["mselId"] == mid}
                return 200, [v for v in T(table).values() if v["teamId"] in teams]
            return 200, [v for v in T(table).values() if v.get("mselId") == mid]
        if m := re.fullmatch(r"/api/datafields/([^/]+)/dataOptions", path):
            return 200, [o for o in T("dataoptions").values() if o["dataFieldId"] == m.group(1)]
        if method == "GET" and path == "/api/unitusers":
            return 405, None  # blueprint.api#265 removed the unfiltered list
        if m := re.fullmatch(r"/api/units/([^/]+)/users", path):
            if method != "GET":
                return 405, None
            return 200, [T("users")[u["userId"]] for u in T("unitusers").values() if u["unitId"] == m.group(1)]
        if m := re.fullmatch(r"/api/units/([^/]+)/users/([^/]+)", path):
            if method != "DELETE":
                return 405, None
            (key,) = [k for k, u in T("unitusers").items() if (u["unitId"], u["userId"]) == m.groups()]
            T("unitusers").pop(key)
            return 204, None
        if method == "POST" and path in CREATES:
            table = CREATES[path]
            body = {k: v for k, v in data.items() if k not in ("dataValues", "dataOptions")}
            obj = self.new(table, body)
            if table == "datafields":
                for o in data.get("dataOptions") or []:
                    self.new("dataoptions", {**o, "id": None, "dataFieldId": obj["id"]})
                for e in T("events").values():
                    if e["mselId"] == obj["mselId"]:
                        self.new("datavalues", {"scenarioEventId": e["id"], "dataFieldId": obj["id"], "value": None})
            if table == "events":
                self.add_values_for_event(obj["id"], data.get("dataValues") or [])
                return 201, [obj]
            return 201, obj
        if m := re.fullmatch(r"/api/([A-Za-z]+)/([^/]+)", path):
            table, oid = ITEMS[m.group(1)], m.group(2)
            rows = T(table)
            if method == "GET":
                return 200, rows[oid]
            if method == "PUT":
                rows[oid] = {**rows[oid], **{k: v for k, v in data.items() if k not in ("id", "dataValues")}}
                return 200, [rows[oid]] if table == "events" else rows[oid]
            if method == "DELETE":
                rows.pop(oid, None)
                if table == "msels":
                    self.t = {"users": T("users"), "units": T("units"), "unitusers": T("unitusers")}
                if table == "events":
                    for k in [k for k, v in T("datavalues").items() if v["scenarioEventId"] == oid]:
                        T("datavalues").pop(k)
                return 204, None
        raise AssertionError(f"fake Blueprint has no route {method} {path}")


def run(fake, reset=False):
    logs = []
    (result,) = seed.run(STACK, ["blueprint"], reset=reset, transport=fake, log=logs.append)
    return result, logs


def values_of(fake, key):
    eid = blueprint.event_id(key)
    fields = {f["id"]: f["name"] for f in fake.table("datafields").values()}
    return {fields[v["dataFieldId"]]: v["value"] for v in fake.table("datavalues").values()
            if v["scenarioEventId"] == eid}


def test_content_follows_the_storyboard():
    assert blueprint.MSEL_NAME == "Brightwater Ransomware"
    # never the names the other videos' seeds use in Player, Gallery and CITE
    assert blueprint.MSEL_NAME not in ("Brightwater Ransomware Exercise", "Brightwater Steel Works ransomware",
                                       "Brightwater Tabletop Drill")
    assert blueprint.SCORING_MODEL_NAME != "Brightwater incident impact"
    keys = [i.key for i in blueprint.INJECTS]
    assert len(set(keys)) == len(keys)
    assert {blueprint.move_of(i.at_s) for i in blueprint.INJECTS} == {1, 2, 3}  # three moves
    assert [i.at_s for i in blueprint.INJECTS] == sorted({i.at_s for i in blueprint.INJECTS})  # distinct times
    assert {i.delivery for i in blueprint.INJECTS} == set(blueprint.DELIVERY)
    shorts = {short for _n, short, _t, _m in blueprint.TEAMS.values()}
    orgs = {short for _n, short, _s in blueprint.ORGANIZATIONS.values()}
    for inj in blueprint.INJECTS:
        assert inj.frm in shorts | orgs, inj.key
        assert set(x.strip() for x in inj.to.split(",")) <= shorts, inj.key
        if inj.to_gallery:  # every Gallery article field has a value, so the push warns of nothing
            assert inj.card in blueprint.CARDS and inj.source_type and inj.source_name, inj.key
            gallery_fields = [k for k, f in blueprint.DATA_FIELDS.items() if f[4]]
            assert all(blueprint.values(inj)[k] for k in gallery_fields), inj.key
    # every Gallery article parameter Blueprint knows is mapped to one data field
    params = [f[4] for f in blueprint.DATA_FIELDS.values() if f[4]]
    assert sorted(params) == sorted(["Name", "Summary", "Description", "FromOrg", "ToOrg", "Status", "SourceType",
                                     "SourceName", "DatePosted", "CardId", "Url", "OpenInNewTab"])
    # every team has a CITE team type the CITE seed creates
    for _name, _short, cite_type, _members in blueprint.TEAMS.values():
        assert cite_type in (ids.CITE_TEAM_TYPE_RESPONSE, ids.CITE_TEAM_TYPE_CONTROL)
    assert blueprint.at(0) == blueprint.START  # START_EPOCH matches START
    assert blueprint.at(blueprint.MOVES[3][1]) == "2027-03-16T14:00:00Z"


def test_seed_is_idempotent():
    fake = FakeBlueprint()
    r1, logs = run(fake)
    assert r1.ok, logs
    assert fake.table("msels")[blueprint.MSEL_ID]["name"] == blueprint.MSEL_NAME
    assert len(fake.table("events")) == len(blueprint.INJECTS)
    assert len(fake.table("teams")) == 4 and len(fake.table("moves")) == 4
    assert values_of(fake, "m2-vendor")["Delivery Method"] == "Email"
    assert values_of(fake, "m2-hmi-dark")["Card"] == blueprint.card_id("plant")
    roles = {(r["userId"], r["role"]) for r in fake.table("usermselroles").values()}
    assert (ids.user_id("planner"), "Owner") in roles and (ids.user_id("facilitator"), "MoveEditor") in roles
    assert fake.table("users")[ids.user_id("planner")]["roleId"] == blueprint.ROLE_CONTENT_DEVELOPER
    before = copy.deepcopy(fake.t)
    fake.calls.clear()
    r2, logs = run(fake)
    assert r2.ok and r2.stats.changes == 0, logs
    assert fake.writes() == [] and fake.t == before


def test_seed_repairs_a_take():
    """The delivery method the injects scene changes, and an inject added by hand, go back."""
    fake = FakeBlueprint()
    run(fake)
    eid = blueprint.event_id("m2-vendor")
    fid = blueprint.field_id("delivery")
    (dv,) = [v for v in fake.table("datavalues").values() if v["scenarioEventId"] == eid and v["dataFieldId"] == fid]
    dv["value"] = "Phone call"
    extra = fake.new("events", {"mselId": blueprint.MSEL_ID, "deltaSeconds": 999})
    fake.add_values_for_event(extra["id"])
    r, logs = run(fake)
    assert r.ok and r.stats.changes == 2, logs
    assert values_of(fake, "m2-vendor")["Delivery Method"] == "Email"
    assert extra["id"] not in fake.table("events")
    r, logs = run(fake)
    assert r.stats.changes == 0, logs


def test_cleanup_deletes_only_what_a_push_left():
    fake = FakeBlueprint()
    pushed = str(uuid.uuid4())
    fake.other["/api/views"] = [{"id": ids.PLAYER_VIEW, "name": "Brightwater Ransomware Exercise"},
                                {"id": pushed, "name": blueprint.MSEL_NAME}]
    fake.other["/api/collections"] = [{"id": ids.GALLERY_COLLECTION, "name": "Brightwater Steel Works ransomware"}]
    fake.other["/api/evaluations"] = [{"id": ids.CITE_EVALUATION, "description": "Brightwater Ransomware Exercise",
                                       "scoringModelId": "m1"}]
    fake.other["/api/scoringModels"] = [{"id": "m1", "description": "Brightwater incident impact"}]
    r, logs = run(fake)
    assert r.ok, logs
    assert fake.deleted_other == [f"player-api.test/api/views/{pushed}"]
    assert [v["id"] for v in fake.other["/api/views"]] == [ids.PLAYER_VIEW]


def test_reset_deletes_the_msel_and_unit():
    fake = FakeBlueprint()
    run(fake)
    r, logs = run(fake, reset=True)
    assert r.ok, logs
    assert any("- MSEL" in line for line in logs) and any("- unit" in line for line in logs)
    r, logs = run(fake)
    assert r.stats.changes == 0, logs


def test_unit_members_use_the_per_unit_routes():
    """Blueprint lists a unit's members only as GET units/{id}/users (users, not membership rows)
    and deletes one by unit and user; GET unitusers is a 405."""
    fake = FakeBlueprint()
    r, logs = run(fake)
    assert r.ok, logs
    members = {(u["unitId"], u["userId"]) for u in fake.table("unitusers").values()}
    assert members == {(blueprint.UNIT_ID, ids.user_id(u)) for u in blueprint.UNIT[3]}
    assert ("GET", f"http://blueprint-api.test/api/units/{blueprint.UNIT_ID}/users") in fake.calls
    assert not any(c[1].endswith("/api/unitusers") for c in fake.calls if c[0] == "GET")
    # a member added by hand goes; the seeded members stay
    stray = ids.user_id("soc-1")
    fake.new("unitusers", {"unitId": blueprint.UNIT_ID, "userId": stray})
    fake.calls.clear()
    r, logs = run(fake)
    assert r.ok and r.stats.changes == 1, logs
    assert ("DELETE", f"http://blueprint-api.test/api/units/{blueprint.UNIT_ID}/users/{stray}") in fake.calls
    assert {u["userId"] for u in fake.table("unitusers").values()} == {ids.user_id(u) for u in blueprint.UNIT[3]}
    r, logs = run(fake)
    assert r.stats.changes == 0, logs
