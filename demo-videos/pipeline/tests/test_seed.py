"""The seed framework (seed/), its Gallery and Player modules, and `demo-videos seed`.

Everything runs against an in-memory fake of the app APIs and Keycloak (`FakeStack`), so no
stack is needed. The live check is tests/test_seed_live.py (marked `live`)."""

import copy
import json
import re
import shutil
import urllib.error
import urllib.parse
import uuid
from pathlib import Path

import pytest
import yaml

from demo_videos import cli, render, seeding, seedretry
from demo_videos.manifest import check_video_file, parse_video
from demo_videos.stack import parse as parse_stack

from .conftest import REPO

seed = seeding.package(REPO)
from seed import core, gallery, ids, player  # noqa: E402


# -- a fake stack ---------------------------------------------------------------------------


STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {
        "gallery": {"base_url": "http://gallery.test", "client": "gallery.ui"},
        "player": {"base_url": "http://player.test", "client": "player.ui",
                   "vars": {"api_url": "http://player-api.test"}},
        "cite": {"base_url": "http://cite.test", "client": "cite.ui"},
    },
    "users": {"passwords": {"admin": "pw"}},
}, "<test>")


#: Player's "View Admin" team role (the fake's id).
VIEW_ADMIN_ROLE = "1c0e8b56-3b4e-4b44-8d5f-0c9b3e1f6a01"


def view_rows(fake, table, view_id=ids.PLAYER_VIEW):
    """The rows of a Player table (pteams, papps) that belong to one view."""
    return [v for v in fake.table(table).values() if v.get("viewId") == view_id]


class FakeStack:
    """Keycloak's token endpoint plus just enough of Gallery's and Player's REST APIs:
    tables of objects, with the routes the seed modules call. Counts requests by method."""

    def __init__(self):
        self.t: dict[str, dict[str, dict]] = {}
        self.calls: list[tuple[str, str]] = []
        self.fail: re.Pattern | None = None
        self.users_seen = 0

    def table(self, name):
        return self.t.setdefault(name, {})

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and "keycloak" not in c[1]]

    # Gallery and Player list routes: path regex -> (table, field the group matches)
    LISTS = [
        (r"/api/collections/([^/]+)/cards", "cards", "collectionId"),
        (r"/api/collections/([^/]+)/articles", "articles", "collectionId"),
        (r"/api/collections/([^/]+)/memberships", "cmembers", "collectionId"),
        (r"/api/exhibits/([^/]+)/memberships", "emembers", "exhibitId"),
        (r"/api/exhibits/([^/]+)/teams", "teams", "exhibitId"),
        (r"/api/exhibits/([^/]+)/teamusers", "teamusers", "exhibitId"),
        (r"/api/exhibits/([^/]+)/teamcards", "teamcards", "exhibitId"),
        (r"/api/exhibits/([^/]+)/teamarticles", "teamarticles", "exhibitId"),
        (r"/api/views/([^/]+)/teams", "pteams", "viewId"),
        (r"/api/views/([^/]+)/applications", "papps", "viewId"),
        (r"/api/views/([^/]+)/files", "pfiles", "viewId"),  # view uploads (the Player video's brief)
        (r"/api/teams/([^/]+)/application-instances", "pinsts", "teamId"),
    ]
    ITEMS = {
        "gallery": [
            ("/api/collections/memberships/", "cmembers"), ("/api/exhibits/memberships/", "emembers"),
            ("/api/collections/", "collections"), ("/api/cards/", "cards"), ("/api/articles/", "articles"),
            ("/api/exhibits/", "exhibits"), ("/api/teams/", "teams"), ("/api/teamusers/", "teamusers"),
            ("/api/teamcards/", "teamcards"), ("/api/teamarticles/", "teamarticles"), ("/api/users/", "users"),
        ],
        "player": [
            ("/api/views/", "views"), ("/api/teams/", "pteams"), ("/api/users/", "pusers"),
            ("/api/applications/", "papps"), ("/api/application-instances/", "pinsts"),
            ("/api/files/", "pfiles"), ("/api/team-roles/", "proles"),
        ],
    }
    CREATE = {
        "gallery": {"/api/collections": "collections", "/api/cards": "cards", "/api/articles": "articles",
                    "/api/exhibits": "exhibits", "/api/teams": "teams", "/api/teamusers": "teamusers",
                    "/api/teamcards": "teamcards", "/api/teamarticles": "teamarticles", "/api/users": "users"},
        "player": {"/api/views": "views", "/api/users": "pusers"},
    }

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        u = urllib.parse.urlparse(url)
        if u.netloc == "keycloak.test":
            form = dict(urllib.parse.parse_qsl(body.decode()))
            assert form["username"] == "admin" and form["password"] == "pw" and form["grant_type"] == "password"
            return 200, json.dumps({"access_token": f"tok-{form['client_id']}", "expires_in": 300}).encode()
        assert headers["Authorization"].startswith("Bearer tok-")
        if self.fail and self.fail.search(url):
            return 500, b'{"title":"boom"}'
        app = "player" if u.netloc == "player-api.test" else "gallery"
        assert u.netloc in ("player-api.test", "gallery-api.test"), url
        data = json.loads(body) if body else None
        try:
            return self.route(app, method, u.path, data)
        except KeyError:
            return 404, b'{"title":"not found","status":404}'

    def key_of(self, table, row, key):
        if table in ("teamusers", "teamcards") and key == "exhibitId":  # by the team's exhibit
            return (self.table("teams").get(row.get("teamId")) or {}).get("exhibitId")
        return row.get(key)

    def ok(self, obj, status=200):
        return status, json.dumps(obj).encode()

    def new(self, table, obj):
        obj = dict(obj)
        obj.setdefault("id", str(uuid.uuid4()))
        obj["dateCreated"] = "2026-12-02T03:00:00.1234567Z"  # .NET: 7 digits
        self.table(table)[obj["id"]] = obj
        return obj

    def cascade(self, table, oid):
        """Gallery and Player delete what hangs off a deleted object."""
        children = {
            "collections": [("cards", "collectionId"), ("articles", "collectionId"), ("cmembers", "collectionId"),
                            ("exhibits", "collectionId")],
            "exhibits": [("teams", "exhibitId"), ("emembers", "exhibitId"), ("teamarticles", "exhibitId")],
            "teams": [("teamusers", "teamId"), ("teamcards", "teamId")],
            "views": [("pteams", "viewId"), ("papps", "viewId")],
            "pteams": [("pinsts", "teamId")],
        }
        if table == "pteams":  # Player team members (keyed by (team, user))
            for k in [k for k in self.table("pmembers") if k[0] == oid]:
                self.table("pmembers").pop(k)
        for child, key in children.get(table, []):
            for cid in [k for k, v in self.table(child).items() if v.get(key) == oid]:
                self.table(child).pop(cid, None)
                self.cascade(child, cid)

    def route(self, app, method, path, data):
        if method == "GET":
            for rx, table, key in self.LISTS:
                if m := re.fullmatch(rx, path):
                    return self.ok([v for v in self.table(table).values() if self.key_of(table, v, key) == m.group(1)])
            if m := re.fullmatch(r"/api/teams/([^/]+)/users", path):  # Player team members
                return self.ok([self.table("pusers")[u] for (t, u) in self.table("pmembers") if t == m.group(1)])
            if app == "player" and path == "/api/views":
                return self.ok(list(self.table("views").values()))
            if app == "player" and path == "/api/team-roles":  # built-in team roles + custom ones
                return self.ok([{"id": player.TEAM_ROLE_MEMBER, "name": "View Member"},
                                {"id": player.TEAM_ROLE_OBSERVER, "name": "Observer"},
                                {"id": VIEW_ADMIN_ROLE, "name": "View Admin"}]
                               + list(self.table("proles").values()))
            if m := re.fullmatch(r"/api/users/([^/]+)/views/([^/]+)/team-memberships", path):
                teams = {k for k, v in self.table("pteams").items() if v.get("viewId") == m.group(2)}
                return self.ok([v for (t, u), v in self.table("pmembers").items() if u == m.group(1) and t in teams])
        if app == "player":
            if m := re.fullmatch(r"/api/teams/([^/]+)/users/([^/]+)", path):
                key = (m.group(1), m.group(2))
                if method == "POST":  # Player: a user's first team in a view is their primary team
                    view = self.table("pteams")[key[0]]["viewId"]
                    first = not any(u == key[1] and self.table("pteams").get(t, {}).get("viewId") == view
                                    for (t, u) in self.table("pmembers"))
                    self.table("pmembers")[key] = {"id": str(uuid.uuid4()), "teamId": key[0], "userId": key[1],
                                                   "roleId": None, "isPrimary": first}
                    return 200, b""
                if method == "DELETE":
                    self.table("pmembers").pop(key)
                    return 204, b""
            if method == "PUT" and (m := re.fullmatch(r"/api/team-memberships/([^/]+)", path)):
                (row,) = [v for v in self.table("pmembers").values() if v["id"] == m.group(1)]
                row["roleId"] = data["roleId"]
                return self.ok(row)
            if method == "POST" and (m := re.fullmatch(r"/api/views/([^/]+)/teams", path)):
                return self.ok(self.new("pteams", {**data, "viewId": m.group(1)}), 201)
            if method == "POST" and (m := re.fullmatch(r"/api/views/([^/]+)/applications", path)):
                return self.ok(self.new("papps", {k: v for k, v in data.items() if k != "id"}), 201)
            if method == "POST" and (m := re.fullmatch(r"/api/teams/([^/]+)/application-instances", path)):
                return self.ok(self.new("pinsts", {**data, "teamId": m.group(1)}), 201)
        if app == "gallery" and method == "POST":
            if m := re.fullmatch(r"/api/(collections|exhibits)/([^/]+)/memberships", path):
                table = "cmembers" if m.group(1) == "collections" else "emembers"
                return self.ok(self.new(table, {k: v for k, v in data.items() if k != "id"}), 201)
        if method == "POST" and path in self.CREATE[app]:
            table = self.CREATE[app][path]
            if data.get("id") in self.table(table):
                return 409, b'{"title":"exists"}'
            obj = self.new(table, {k: v for k, v in data.items() if k != "createAdminTeam"})
            if table in ("collections", "exhibits"):  # the creator becomes Manager
                mt, key = ("cmembers", "collectionId") if table == "collections" else ("emembers", "exhibitId")
                self.new(mt, {key: obj["id"], "userId": ids.user_id("admin"), "roleId": gallery.ROLE_MANAGER})
            if table == "articles":  # the API echoes the date in its own format
                obj["datePosted"] = obj["datePosted"].replace("Z", "+00:00")
            return self.ok(obj, 201)
        for prefix, table in self.ITEMS[app]:
            if path.startswith(prefix) and "/" not in path[len(prefix):]:
                oid = path[len(prefix):]
                rows = self.table(table)
                if method == "GET":
                    return self.ok(rows[oid])
                if method == "PUT":
                    rows[oid] = {**rows[oid], **{k: v for k, v in data.items() if k != "id"}}
                    return self.ok(rows[oid])
                if method == "DELETE":
                    if table == "views" and any(v.get("parentViewId") == oid for v in rows.values()):
                        # Player: FK_views_views_parent_view_id (an Alloy launch's copy)
                        return 500, b'{"title":"An error occurred while saving the entity changes.","status":500}'
                    rows.pop(oid)
                    self.cascade(table, oid)
                    return 204, b""
        raise AssertionError(f"fake stack has no route {method} {path}")


def run(fake, apps=("gallery",), reset=False):
    logs = []
    results = seed.run(STACK, list(apps), reset=reset, transport=fake, log=logs.append)
    return results, logs


# -- ids ------------------------------------------------------------------------------------


def test_seed_id_is_fixed_and_distinct():
    a = ids.seed_id("gallery", "article", "m2-hmi-dark")
    assert a == ids.seed_id("gallery", "article", "m2-hmi-dark") == ids.seed_id("Gallery", "Article", "M2-HMI-DARK")
    assert uuid.UUID(a).version == 5
    assert a == str(uuid.uuid5(ids.SEED_NAMESPACE, "gallery/article/m2-hmi-dark"))
    assert a != ids.seed_id("gallery", "card", "m2-hmi-dark") != ids.seed_id("player", "article", "m2-hmi-dark")
    # pinned: changing the namespace or the scheme would orphan every seeded object
    assert ids.GALLERY_EXHIBIT == str(uuid.uuid5(uuid.UUID("3b0f5e2a-8c41-4d7e-9f26-6a1d2c9b7e05"),
                                                 "gallery/exhibit/brightwater"))
    with pytest.raises(ValueError):
        ids.seed_id("gallery", "article")
    with pytest.raises(ValueError):
        ids.seed_id("gallery", "article", "")


#: The seed users' Keycloak ids, pinned: objects in a stack's databases refer to them, and
#: deploy/stack/seed-users.py creates the users with them. They must never change.
PINNED_USER_IDS = {
    "admin": "0f8e7a63-eaee-52d3-8e2f-feec26bcb37c",
    "planner": "913c72ec-b742-50d5-82e3-0d1603188683",
    "facilitator": "a83e229c-5480-5eb5-a10f-d3d347bb3b5f",
    "soc-1": "41a670b5-3a35-5cb1-ad50-7634502d3846",
    "soc-2": "964c1af5-b9e2-5af1-b78d-cdbf12e71729",
    "ot-1": "18862356-0df4-53a5-aeb4-68dbc427319a",
    "ot-2": "845d355f-d521-5f02-aeaa-4c016558aaa7",
    "ic-1": "f503b911-e794-56ed-9878-f34cd85b814c",
    "ic-2": "155916c0-cc8e-55c5-a610-18e303f18860",
}


def test_user_ids_are_pinned():
    assert set(ids.USERS) == set(PINNED_USER_IDS)
    for name, uid in PINNED_USER_IDS.items():
        assert ids.user_id(name) == uid, name
    members = [m for _, _, ms in ids.TEAMS.values() for m in ms]
    assert sorted(members) == sorted(u for u in ids.USERS if u[-2:] in ("-1", "-2"))


def test_the_stack_config_can_rename_the_seed_client_and_scope():
    """A deployment that names its OIDC clients differently (gallery-ui for gallery.ui) sets
    apps.<app>.vars.seed_client / seed_scope; without them the module's CLIENT and SCOPE."""
    renamed = parse_stack({
        "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
        "apps": {
            "gallery": {"base_url": "http://gallery.test", "client": "gallery-ui",
                        "vars": {"seed_client": "gallery-ui", "seed_scope": "openid gallery-api"}},
            "player": {"base_url": "http://player.test", "client": "player.ui",
                       "vars": {"api_url": "http://player-api.test"}},
            "cite": {"base_url": "http://cite.test", "client": "cite.ui"},
        },
        "users": {"passwords": {"admin": "pw"}},
    }, "<test>")
    assert seed.client_scope(renamed, "gallery") == ("gallery-ui", "openid gallery-api")
    assert seed.client_scope(STACK, "gallery") == (gallery.CLIENT, gallery.SCOPE)
    assert seed.client_scope(renamed, "player") == (player.CLIENT, player.SCOPE)
    from seed import ghosts
    assert ghosts.CLIENT is None and seed.client_scope(renamed, "ghosts") == (None, ghosts.SCOPE)

    fake = FakeStack()
    forms = []
    inner = fake.__call__

    def transport(method, url, headers, body):
        if urllib.parse.urlparse(url).netloc == "keycloak.test":
            forms.append(dict(urllib.parse.parse_qsl(body.decode())))
        return inner(method, url, headers, body)

    (r,) = seed.run(renamed, ["gallery"], transport=transport, log=lambda m: None)
    assert r.ok, r.error
    assert forms and all(f["client_id"] == "gallery-ui" and f["scope"] == "openid gallery-api" for f in forms)


def test_gallery_ids_are_unique():
    all_ids = ([gallery.COLLECTION_ID, gallery.EXHIBIT_ID] + [a.id for a in gallery.ARTICLES]
               + [gallery.card_id(k) for k in gallery.CARDS] + [gallery.team_id(k) for k in ids.TEAMS])
    assert len(all_ids) == len(set(all_ids))


# -- the comparison -------------------------------------------------------------------------


@pytest.mark.parametrize("desired,actual,equal", [
    (None, "", True), ("", None, True), ("a", "a", True), ("a", "b", False),
    ("2026-11-17T15:05:00Z", "2026-11-17T15:05:00+00:00", True),
    ("2026-11-17T15:05:00Z", "2026-11-17T15:05:00.0000000Z", True),
    ("2026-11-17T15:05:00Z", "2026-11-17T10:05:00-05:00", True),
    ("2026-11-17T15:05:00Z", "2026-11-17T15:06:00Z", False),
    ("3B0F5E2A-8C41-4D7E-9F26-6A1D2C9B7E05", "3b0f5e2a-8c41-4d7e-9f26-6a1d2c9b7e05", True),
    ("Red", "red", True), ("Plant OT", "plant ot", False),
    (1, 1.0, True), (0, False, False), (True, True, True),
    ({"a": 1}, {"a": 1, "b": 2}, True), ([1, 2], [1, 2], True), ([1], [1, 2], False),
])
def test_same(desired, actual, equal):
    assert core.same(desired, actual) is equal


# -- ensure(), against a fake API -----------------------------------------------------------


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, json.loads(body) if body else None))
        return 200, json.dumps({"id": "x", **(json.loads(body) if body else {})}).encode()


def test_ensure_creates_updates_and_leaves_alone():
    rec = Recorder()
    s = core.AppSeed("t", core.Api("http://api.test", lambda: "tok", rec), log=lambda m: None)
    body = {"id": "x", "name": "N", "move": 1}
    s.ensure("thing", "N", body, existing=None, create="/things", update="/things/x")
    s.ensure("thing", "N", body, existing={"id": "x", "name": "N", "move": 1, "extra": 5},
             create="/things", update="/things/x")
    s.ensure("thing", "N", body, existing={"id": "x", "name": "N", "move": 2}, create="/things", update="/things/x")
    s.ensure("thing", "N", body, existing={"id": "x", "name": "old", "move": 1}, create="/things",
             recreate="/things/x")
    s.ensure("thing", "N", body, existing={"id": "x", "name": "other", "move": 1}, create="/things",
             update="/things/x", compare=["move"])  # name not compared
    assert [(m, u) for m, u, _ in rec.calls] == [
        ("POST", "http://api.test/things"), ("PUT", "http://api.test/things/x"),
        ("DELETE", "http://api.test/things/x"), ("POST", "http://api.test/things")]
    assert (s.stats.created, s.stats.updated, s.stats.unchanged, s.stats.deleted) == (1, 2, 2, 0)
    with pytest.raises(core.SeedError, match="can't be updated"):
        s.ensure("thing", "N", body, existing={"id": "x", "name": "z"}, create="/things")


def test_prune_and_delete():
    rec = Recorder()
    s = core.AppSeed("t", core.Api("http://api.test", lambda: "tok", rec), log=lambda m: None)
    n = s.prune("thing", [{"id": "A", "name": "keep"}, {"id": "b", "name": "go"}], ["a"], "/things/{id}")
    assert n == 1 and rec.calls[-1][:2] == ("DELETE", "http://api.test/things/b")
    assert s.delete("thing", "t", "/things/c") and s.stats.deleted == 2


def test_http_errors_carry_the_response():
    def t(method, url, headers, body):
        return 400, b'{"title":"Name is required"}'

    api = core.Api("http://api.test/", lambda: "tok", t)
    with pytest.raises(core.HttpError, match=r"POST http://api.test/x -> HTTP 400: .*Name is required"):
        api.post("/x", {})


# -- the Gallery and Player seeds, end to end against the fake --------------------------------


def test_gallery_seed_is_idempotent():
    fake = FakeStack()
    (r1,), logs = run(fake)
    assert r1.ok and r1.stats.created > 50 and r1.stats.updated == 0
    assert len(fake.table("articles")) == len(gallery.ARTICLES)
    assert len(fake.table("cards")) == 4 and len(fake.table("teams")) == 3
    assert len(fake.table("teamusers")) == 7  # six participants and the facilitator (observer)
    assert sum(tu["isObserver"] for tu in fake.table("teamusers").values()) == 1
    assert fake.table("exhibits")[gallery.EXHIBIT_ID]["showAdvanceButton"] is True
    assert fake.table("exhibits")[gallery.EXHIBIT_ID]["currentMove"] == 1
    before = copy.deepcopy(fake.t)
    fake.calls.clear()
    (r2,), logs = run(fake)
    assert r2.ok and r2.stats.changes == 0, logs
    assert fake.writes() == [] and fake.t == before
    assert any("0 change(s)" in line for line in logs)


def test_gallery_seed_repairs_drift_and_prunes_leftovers():
    fake = FakeStack()
    run(fake)
    ex = fake.table("exhibits")[gallery.EXHIBIT_ID]
    ex["currentMove"], ex["currentInject"] = 2, 0  # the video advanced the move
    art = fake.table("articles")[gallery.ARTICLES[0].id]
    art["name"] = "edited on camera"
    fake.new("articles", {"collectionId": gallery.COLLECTION_ID, "name": "Scratch article"})  # made on camera
    fake.new("teamusers", {"exhibitId": gallery.EXHIBIT_ID, "teamId": gallery.team_id("soc"),
                           "userId": ids.user_id("planner")})
    fake.table("cmembers").clear()
    (r,), logs = run(fake)
    assert r.ok and (r.stats.updated, r.stats.deleted) == (2, 2), logs
    assert r.stats.created == 3  # the collection memberships
    assert fake.table("exhibits")[gallery.EXHIBIT_ID]["currentMove"] == 1
    assert fake.table("articles")[gallery.ARTICLES[0].id]["name"] == gallery.ARTICLES[0].name
    assert not any(a["name"] == "Scratch article" for a in fake.table("articles").values())
    assert run(fake)[0][0].stats.changes == 0


def test_gallery_reset_recreates_everything():
    fake = FakeStack()
    run(fake)
    first = {t: sorted(rows) for t, rows in fake.t.items() if t not in ("cmembers", "emembers")}
    fake.new("userarticles", {"exhibitId": gallery.EXHIBIT_ID})  # read state, not seeded
    (r,), logs = run(fake, reset=True)
    assert r.ok and r.reset and r.stats.deleted == 2
    assert {t: sorted(rows) for t, rows in fake.t.items() if t not in ("cmembers", "emembers", "userarticles")} \
        == first  # the same fixed ids again
    assert any("- exhibit" in line for line in logs) and any("- collection" in line for line in logs)
    assert run(fake)[0][0].stats.changes == 0


def player_tabs(fake, team_key):
    """The application names on one team's tab list, in display order."""
    names = {k: v["name"] for k, v in fake.table("papps").items()}
    insts = [i for i in fake.table("pinsts").values() if i["teamId"] == player.team_id(team_key)]
    return [names[i["applicationId"]] for i in sorted(insts, key=lambda i: i["displayOrder"])]


def test_player_seed_links_the_gallery_exhibit():
    fake = FakeStack()
    (g, p), logs = run(fake, apps=("gallery", "player"))
    assert g.ok and p.ok, logs
    apps = {a["name"]: a for a in fake.table("papps").values()}
    assert apps["Gallery"]["url"] == f"http://gallery.test/?exhibit={ids.GALLERY_EXHIBIT}"
    assert apps["CITE"]["url"] == f"http://cite.test/?evaluation={ids.CITE_EVALUATION}"
    assert apps["Virtual Machines"]["applicationTemplateId"] == player.VM_TEMPLATE
    assert apps["SOC Runbook"]["embeddable"] is False and "example.org" in apps["SOC Runbook"]["url"]
    # the Gallery tab, which the Gallery video's view needs, is still on every response team
    for key in ids.TEAMS:
        assert player_tabs(fake, key)[0] == "Gallery"
    assert fake.table("views")[ids.PLAYER_VIEW]["name"] == "Brightwater Ransomware Exercise"
    assert [r.stats.changes for r in run(fake, apps=("gallery", "player"))[0]] == [0, 0]
    (p2,), _ = run(fake, apps=("player",), reset=True)
    assert p2.ok and len(view_rows(fake, "papps")) == 4
    assert sorted(a["name"] for a in view_rows(fake, "papps", ids.PLAYER_TEMPLATE_VIEW)) == [
        "CITE", "Gallery", "SOC Runbook"]
    assert run(fake, apps=("player",))[0][0].stats.changes == 0


def test_player_seed_teams_tabs_and_roles():
    fake = FakeStack()
    (p,), logs = run(fake, apps=("player",))
    assert p.ok, logs
    teams = {v["name"]: v for v in view_rows(fake, "pteams")}
    assert sorted(teams) == ["Exercise Control", "Incident Command", "Plant OT", "SOC"]
    assert teams["Exercise Control"]["roleId"] == player.TEAM_ROLE_OBSERVER
    assert {teams[n]["roleId"] for n in ("SOC", "Plant OT", "Incident Command")} == {player.TEAM_ROLE_MEMBER}
    # per-team tabs (the storyboard: which team sees which application)
    assert player_tabs(fake, "soc") == ["Gallery", "CITE", "Virtual Machines", "SOC Runbook"]
    assert player_tabs(fake, "plant-ot") == ["Gallery", "CITE", "Virtual Machines"]
    assert player_tabs(fake, "incident-command") == ["Gallery", "CITE"]
    assert player_tabs(fake, player.CONTROL_TEAM) == ["Gallery", "CITE", "Virtual Machines", "SOC Runbook"]
    # members: two participants per response team, plus the facilitator everywhere, as an
    # Observer on the response teams, with Exercise Control as primary team
    fac = ids.user_id("facilitator")
    rows = {t: v for (t, u), v in fake.table("pmembers").items() if u == fac}
    assert len(rows) == 4 and rows[player.team_id(player.CONTROL_TEAM)]["isPrimary"]
    assert rows[player.team_id(player.CONTROL_TEAM)]["roleId"] is None
    assert all(rows[player.team_id(k)]["roleId"] == player.TEAM_ROLE_OBSERVER for k in ids.TEAMS)
    view_teams = {v["id"] for v in view_rows(fake, "pteams")}
    assert len([k for k in fake.table("pmembers") if k[0] in view_teams]) == 10
    # a default team, which Alloy needs for an event template on the view
    assert fake.table("views")[ids.PLAYER_VIEW]["defaultTeamId"] == player.team_id(player.DEFAULT_TEAM)
    assert fake.table("views")[ids.PLAYER_VIEW]["isTemplate"] is False
    assert run(fake, apps=("player",))[0][0].stats.changes == 0


def test_player_seed_view_template_for_alloy():
    """The view template Alloy's event templates link: isTemplate, the exercise teams with no
    participants, SOC as default team, and admin on its Admin team (Alloy names only view
    templates the editing user is a member of)."""
    fake = FakeStack()
    (p,), logs = run(fake, apps=("player",))
    assert p.ok, logs
    view = fake.table("views")[ids.PLAYER_TEMPLATE_VIEW]
    assert view["name"] == player.TEMPLATE_VIEW_NAME and view["isTemplate"] is True
    teams = {v["name"]: v for v in view_rows(fake, "pteams", ids.PLAYER_TEMPLATE_VIEW)}
    assert sorted(teams) == ["Admin", "Exercise Control", "Incident Command", "Plant OT", "SOC"]
    assert teams["Admin"]["roleId"] == VIEW_ADMIN_ROLE
    assert view["defaultTeamId"] == teams["SOC"]["id"] == player.template_team_id("soc")
    members = [(t, u) for (t, u) in fake.table("pmembers") if t in {v["id"] for v in teams.values()}]
    assert members == [(teams["Admin"]["id"], ids.user_id("admin"))]
    tabs = {name: [fake.table("papps")[i["applicationId"]]["name"]
                   for i in sorted((i for i in fake.table("pinsts").values() if i["teamId"] == t["id"]),
                                   key=lambda i: i["displayOrder"])]
            for name, t in teams.items()}
    assert tabs["SOC"] == ["Gallery", "CITE", "SOC Runbook"]
    assert tabs["Plant OT"] == ["Gallery", "CITE"] and tabs["Admin"] == []
    # a stray member is pruned; the exercise view is untouched by all this
    fake.table("pmembers")[(teams["SOC"]["id"], ids.user_id("soc-1"))] = {"id": "x", "teamId": teams["SOC"]["id"],
                                                                       "userId": ids.user_id("soc-1")}
    (p2,), logs = run(fake, apps=("player",))
    assert p2.stats.changes == 1 and any("template team member" in x for x in logs)
    assert run(fake, apps=("player",))[0][0].stats.changes == 0


def test_player_seed_deletes_the_view_made_on_camera():
    fake = FakeStack()
    run(fake, apps=("player",))
    s = seed.Session(STACK, transport=fake, log=lambda m: None).app("player")
    for name in (player.DRAFT_VIEW_NAME, "New View"):
        fake.new("views", {"name": name})
    assert player.delete_draft_view(s) == 2
    assert player.delete_draft_view(s) == 0
    fake.new("views", {"name": player.DRAFT_VIEW_NAME})
    (p,), logs = run(fake, apps=("player",))
    assert p.ok and p.stats.changes == 1 and any("- view 'Brightwater Tabletop Drill'" in x for x in logs)
    assert [v["name"] for v in fake.table("views").values()] == [player.VIEW_NAME, player.TEMPLATE_VIEW_NAME]
    with pytest.raises(ValueError):
        player.delete_draft_view(s, (player.VIEW_NAME,))


def test_player_seed_deletes_the_brief_and_custom_role_made_on_camera():
    fake = FakeStack()
    run(fake, apps=("player",))
    s = seed.Session(STACK, transport=fake, log=lambda m: None).app("player")
    other = fake.new("pfiles", {"name": "other.pdf", "viewId": player.VIEW_ID})
    fake.new("pfiles", {"name": player.BRIEF_FILE, "viewId": player.VIEW_ID})
    fake.new("papps", {"name": player.BRIEF_FILE, "viewId": player.VIEW_ID})
    fake.new("proles", {"name": player.CUSTOM_ROLE_NAME})
    assert player.delete_brief(s) == 2 and player.delete_brief(s) == 0
    assert player.delete_custom_role(s) == 1 and player.delete_custom_role(s) == 0
    assert list(fake.table("pfiles")) == [other["id"]]
    # every seed run removes them too, and leaves the built-in roles alone
    fake.new("pfiles", {"name": player.BRIEF_FILE, "viewId": player.VIEW_ID})
    fake.new("proles", {"name": player.CUSTOM_ROLE_NAME})
    (p,), _ = run(fake, apps=("player",))
    assert p.ok and p.stats.deleted == 2
    assert not fake.table("proles") and list(fake.table("pfiles")) == [other["id"]]
    (p,), _ = run(fake, apps=("player",))
    assert p.ok and p.stats.changes == 0


def test_one_app_failing_does_not_stop_the_others():
    fake = FakeStack()
    fake.fail = re.compile(r"gallery-api\.test/api/collections")
    (g, p), logs = run(fake, apps=("gallery", "player"))
    assert not g.ok and "HTTP 500" in g.error and p.ok
    assert any("seed gallery: FAILED" in line for line in logs)


def test_unknown_app_is_an_error():
    with pytest.raises(core.SeedError, match="no seed module for nope"):
        seed.run(STACK, ["nope"], transport=FakeStack())


def test_scene_helpers():
    fake = FakeStack()
    run(fake)
    s = seed.Session(STACK, transport=fake, log=lambda m: None).app("gallery")
    gallery.set_move(s, 2, 0)
    assert fake.table("exhibits")[gallery.EXHIBIT_ID]["currentMove"] == 2
    fake.new("articles", {"collectionId": gallery.COLLECTION_ID, "name": "Take article"})
    assert gallery.delete_article(s, "Take article") == 1
    assert gallery.delete_article(s, "Take article") == 0
    with pytest.raises(ValueError):
        gallery.delete_article(s, gallery.ARTICLES[0].name)


def test_api_url_from_vars_or_derived():
    assert seed.api_url(STACK, "player") == "http://player-api.test"
    assert seed.api_url(STACK, "gallery") == "http://gallery-api.test"


# -- the Gallery content --------------------------------------------------------------------


def test_gallery_content_follows_the_storyboard():
    arts = gallery.ARTICLES
    assert 10 <= len(arts) <= 14
    assert {a.move for a in arts} == {0, 1, 2}
    assert {gallery.CARDS[k][0] for k in gallery.CARDS} == {"Intel", "News", "Social Media", "Plant Reports"}
    hmi = next(a for a in arts if "HMI screens going dark" in a.name)
    assert hmi.teams == (gallery.OT,) and gallery.CARDS[hmi.card][0] == "Plant Reports"
    news = [a for a in arts if a.move == 2 and a.card == "news" and gallery.IC in a.teams and "Line down" in a.name]
    assert news, "a local news story about the line going down reaches Incident Command in move 2"
    days = {a.date_posted[:10] for a in arts}
    assert days == {gallery.EXERCISE_DAY}
    for a in arts:
        assert a.card in gallery.CARDS and set(a.teams) <= set(ids.TEAMS)
        for t in a.teams:  # a team gets an article only on a card its wall shows
            assert t in gallery.CARDS[a.card][2], (a.key, t)
        text = " ".join([a.name, a.summary, *a.paragraphs]).lower()
        assert "lorem" not in text and "ipsum" not in text
        assert len(a.name) <= 61 and len(a.summary) <= 110  # headlines fit two lines on a card
    # the exhibit can advance from its start to move 2 in one step: no later inject in move 1
    assert max(a.inject for a in arts if a.move == gallery.START_MOVE) == gallery.START_INJECT
    assert any(a.move == 2 for a in arts)


# -- the manifest key and the content hash ----------------------------------------------------


@pytest.fixture
def seeded_repo(repo):
    shutil.copytree(REPO / "seed", repo / "seed", ignore=shutil.ignore_patterns("__pycache__"))
    return repo


def selftest(repo, **changes):
    vy = repo / "videos" / "_selftest" / "video.yaml"
    data = yaml.safe_load(vy.read_text())
    data.update(changes)
    vy.write_text(yaml.safe_dump(data, sort_keys=False))
    return vy


def errs(issues):
    return [str(i) for i in issues if i.level == "error"]


def test_manifest_seed_key(seeded_repo):
    vy = selftest(seeded_repo, seed=["gallery", "player"])
    video, issues = check_video_file(vy, seeded_repo)
    assert errs(issues) == [] and video.seed == ["gallery", "player"]
    video, issues = check_video_file(selftest(seeded_repo, seed=["gallery", "nope", "gallery"]), seeded_repo)
    e = errs(issues)
    assert any("seed[1]: error: no seed module for 'nope'" in x for x in e)
    assert any("seed[2]: error: 'gallery' is listed twice" in x for x in e)
    _, issues = parse_video({**yaml.safe_load(vy.read_text()), "seed": "gallery"})
    assert any("'seed' must be a list" in x for x in errs(issues))
    _, issues = parse_video({**yaml.safe_load(vy.read_text()), "seed": [1]})
    assert any("'seed' must be a list" in x for x in errs(issues))
    data = yaml.safe_load(vy.read_text())
    data.pop("seed")
    video, issues = parse_video(data)
    assert errs(issues) == [] and video.seed == []


def test_cli_validate_reports_unknown_seed(seeded_repo, capsys):
    selftest(seeded_repo, seed=["nope"])
    assert cli.main(["validate"]) == 1
    assert "no seed module for 'nope'" in capsys.readouterr().err


def test_content_hash_includes_the_seed(seeded_repo):
    root = seeded_repo
    (c,) = render.find_videos(root)
    labels = [lbl for lbl, _ in render.hash_inputs(root, c.yaml.parent, c.video)]
    assert not any(lbl.startswith("seed/") for lbl in labels)  # no seed: key, no seed files
    selftest(root, seed=["gallery"])
    (c,) = render.find_videos(root)
    labels = [lbl for lbl, _ in render.hash_inputs(root, c.yaml.parent, c.video)]
    assert {"seed/__init__.py", "seed/core.py", "seed/ids.py", "seed/gallery.py"} <= set(labels)
    assert "seed/player.py" not in labels
    h1 = c.hash
    (root / "seed" / "player.py").write_text("# another app's seed changed\n")
    assert render.find_videos(root)[0].hash == h1
    g = root / "seed" / "gallery.py"
    g.write_text(g.read_text() + "\n# edited\n")
    h2 = render.find_videos(root)[0].hash
    assert h2 != h1
    (root / "seed" / "gallery").mkdir()
    (root / "seed" / "gallery" / "extra.yaml").write_text("a: 1\n")
    assert render.find_videos(root)[0].hash != h2


# -- demo-videos render ------------------------------------------------------------------------


class StageRunner:
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def __call__(self, argv, log, env):
        self.calls.append(argv)
        with log.open("a") as f:
            f.write(f"fake {argv[0]}\n")
        if argv[0] == self.fail:
            with log.open("a") as f:
                f.write("seed gallery: FAILED: HttpError: boom\n")
            return 1
        if argv[0] == "assemble":
            out = Path(argv[argv.index("--out") + 1])
            out.mkdir(parents=True, exist_ok=True)
            for ext in ("mp4", "vtt", "srt", "md", "chapters.txt"):
                (out / f"demo-videos-selftest.{ext}").write_text(ext)
            (out / "timeline.json").write_text(json.dumps({"duration_s": 1.0}))
        return 0


@pytest.fixture
def render_env(seeded_repo, tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_VIDEOS_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("DEMO_VIDEOS_GIT_COMMIT", "abc")
    monkeypatch.delenv("DEMO_VIDEOS_PUBLISHED", raising=False)
    # a second video with the same content and no seed
    shutil.copytree(seeded_repo / "videos" / "_selftest", seeded_repo / "videos" / "plain")
    vy = seeded_repo / "videos" / "plain" / "video.yaml"
    vy.write_text(vy.read_text().replace("id: _selftest", "id: plain"))
    selftest(seeded_repo, seed=["gallery", "player"])
    return seeded_repo, tmp_path / "data" / "published"


def test_render_seeds_first(render_env):
    root, pub = render_env
    run_ = StageRunner()
    rc, builds = render.render(root, video="_selftest",
                               opts=render.RenderOptions(runner=run_, stack_config="/etc/stack.yaml"))
    assert rc == 0
    assert run_.calls[0] == ["seed", "--reset", "--wait-s", str(render.SEED_WAIT_S),
                             "--app", "gallery", "--app", "player",
                             "--ensure", "caster_proxmox", "--ensure", "player_vms",  # SEED_ENSURE
                             "--stack-config", "/etc/stack.yaml"]
    assert [c[0] for c in run_.calls] == ["seed", "record", "narrate", "assemble"]
    assert "seed_s" in builds[0].status["timings"]


def test_seed_failure_fails_only_the_seeded_video(render_env):
    root, pub = render_env
    run_ = StageRunner(fail="seed")
    rc, builds = render.render(root, changed=True, opts=render.RenderOptions(runner=run_))
    assert rc == 1
    by = {b.cand.id: b.status for b in builds}
    assert by["_selftest"]["state"] == "failed" and by["_selftest"]["stage"] == "seed"
    assert "stage seed failed" in by["_selftest"]["error"]
    assert "seed gallery: FAILED" in by["_selftest"]["log_tail"]
    assert by["plain"]["state"] == "done"
    assert [c[0] for c in run_.calls].count("record") == 1  # only the plain video recorded


# -- waiting for the stack (while it restarts) ------------------------------------------------


class StartingStack(FakeStack):
    """Refuses connections (like a restarting pod) for the first `down` requests to each host
    in `hosts`, then behaves like FakeStack; `api_status` overrides the API's answer."""

    def __init__(self, down=0, hosts=("keycloak.test",), api_status=None):
        super().__init__()
        self.down, self.hosts, self.api_status, self.refused = down, hosts, api_status, 0

    def __call__(self, method, url, headers, body):
        host = urllib.parse.urlparse(url).netloc
        if host in self.hosts and self.refused < self.down:
            self.refused += 1
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        if self.api_status and "-api." in host:
            return self.api_status, b"Bad Gateway"
        if "-api." in host and urllib.parse.urlparse(url).path == "/":  # the readiness probe
            self.calls.append((method, url))
            assert headers["Authorization"].startswith("Bearer tok-")
            return 404, b""
        return super().__call__(method, url, headers, body)


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def test_not_ready_when_keycloak_refuses():
    fake = StartingStack(down=99)
    why = seeding.not_ready(REPO, STACK, ["gallery", "player"], transport=fake)
    assert len(why) == 2 and all("no token yet" in w and "Connection refused" in w for w in why)
    assert seeding.not_ready(REPO, STACK, ["gallery", "player"], transport=StartingStack()) == []


def test_not_ready_when_the_api_answers_5xx():
    why = seeding.not_ready(REPO, STACK, ["player"], transport=StartingStack(api_status=502))
    assert why == ["player: API http://player-api.test answers HTTP 502"]


def test_not_ready_skips_an_app_the_stack_config_does_not_have():
    """No wait brings an app the stack config doesn't have (its seed fails and says so), so
    not_ready skips it, and wait_ready says once that it doesn't wait for it."""
    fake = StartingStack()
    assert seeding.not_ready(REPO, STACK, ["gallery", "topomojo", "caster_proxmox"], transport=fake) == []
    assert not any("topomojo" in url or "caster" in url for _, url in fake.calls)
    clock, logs = Clock(), []
    assert seeding.wait_ready(REPO, STACK, ["topomojo", "gallery"], 30, log=logs.append, transport=fake,
                              clock=clock, sleep=clock.sleep)
    assert logs == ["demo-videos seed: not waiting for topomojo: the stack config has no app 'topomojo'"]


def test_cli_seed_wait_reports_errors_instead_of_a_traceback(monkeypatch, tmp_path, capsys):
    stack_file = tmp_path / "stack.yaml"
    stack_file.write_text(yaml.safe_dump({"keycloak": {"url": "http://keycloak.test"},
                                          "apps": {"gallery": {"base_url": "http://gallery.test"}},
                                          "users": {"passwords": {"admin": "pw"}}}))

    def boom(*a, **kw):
        raise ImportError("no seed package at /nowhere/seed")
    monkeypatch.setattr(seeding, "wait_ready", boom)
    monkeypatch.setattr(seedretry, "run", lambda *a, **kw: [])
    assert cli.main(["seed", "--app", "gallery", "--wait-s", "30", "--stack-config", str(stack_file)]) == 2
    assert "demo-videos seed: no seed package at /nowhere/seed" in capsys.readouterr().err


def test_wait_ready_waits_until_the_stack_answers():
    fake, clock, logs = StartingStack(down=3), Clock(), []
    assert seeding.wait_ready(REPO, STACK, ["gallery"], 60, log=logs.append, transport=fake,
                              interval_s=5, clock=clock, sleep=clock.sleep)
    assert fake.refused == 3 and clock.sleeps == [5, 5, 5]
    assert len(logs) == 1 and "waiting for the stack: gallery: no token yet" in logs[0]  # logged once
    # then seeding works against the same stack
    assert all(r.ok for r in seeding.run(REPO, STACK, ["gallery"], transport=fake))


def test_wait_ready_gives_up_after_the_timeout():
    clock, logs = Clock(), []
    assert not seeding.wait_ready(REPO, STACK, ["gallery"], 12, log=logs.append,
                                  transport=StartingStack(down=999), interval_s=5,
                                  clock=clock, sleep=clock.sleep)
    assert clock.t == 12 and "still not ready after 12 s" in logs[-1]


def test_cli_seed_wait_option(monkeypatch, tmp_path):
    stack_file = tmp_path / "stack.yaml"
    stack_file.write_text(yaml.safe_dump({"keycloak": {"url": "http://keycloak.test"},
                                          "apps": {"gallery": {"base_url": "http://gallery.test"}},
                                          "users": {"passwords": {"admin": "pw"}}}))
    waited = []
    monkeypatch.setattr(seeding, "wait_ready", lambda root, stack, apps, t, **kw: waited.append((apps, t)) or True)
    monkeypatch.setattr(seeding, "run", lambda *a, **kw: [])
    monkeypatch.setattr(seedretry, "run", lambda *a, **kw: [])
    assert cli.main(["seed", "--app", "gallery", "--stack-config", str(stack_file)]) == 0
    assert waited == []  # no wait by default
    assert cli.main(["seed", "--app", "gallery", "--wait-s", "30", "--stack-config", str(stack_file)]) == 0
    assert waited == [(["gallery"], 30.0)]


# -- the CLI ----------------------------------------------------------------------------------


def test_cli_seed_list(capsys):
    assert cli.main(["seed", "--list"]) == 0
    out = capsys.readouterr().out.split()
    assert "gallery" in out and "player" in out and "core" not in out


def test_cli_seed_json(tmp_path, monkeypatch, capsys):
    fake = FakeStack()
    stack_file = tmp_path / "stack.yaml"
    stack_file.write_text(yaml.safe_dump({
        "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
        "apps": {"gallery": {"base_url": "http://gallery.test"}},
        "users": {"passwords": {"admin": "pw"}},
    }))
    real_run = seeding.run
    monkeypatch.setattr(seeding, "run", lambda *a, **kw: real_run(*a, **kw, transport=fake))
    out = tmp_path / "r.json"
    assert cli.main(["seed", "--app", "gallery", "--stack-config", str(stack_file), "--json", str(out)]) == 0
    assert cli.main(["seed", "--app", "gallery", "--stack-config", str(stack_file), "--json", str(out)]) == 0
    rep = json.loads(out.read_text())
    assert rep["ok"] and rep["changes"] == 0 and rep["apps"][0]["app"] == "gallery"
    assert "demo-videos seed: OK: 0 change(s) in total" in capsys.readouterr().out
    assert cli.main(["seed", "--app", "nope", "--stack-config", str(stack_file)]) == 2


def test_seed_order_follows_seed_after():
    """An app runs after the apps it links by name (seeding.SEED_AFTER), so a reset of all of
    them doesn't leave Alloy pointing at the Steamfitter template that Steamfitter's reset
    deleted; otherwise in the given order."""
    every = seeding.available(REPO)
    ordered = seeding.seed_order(every)
    assert sorted(ordered) == sorted(every) and seeding.order_problems(ordered) == []
    assert ordered.index("steamfitter") < ordered.index("alloy")
    assert seeding.seed_order(["gameboard", "gallery", "topomojo"]) == ["gallery", "topomojo", "gameboard"]
    assert seeding.seed_order(["cite", "gallery"]) == ["cite", "gallery"]  # no link: as given
    assert seeding.seed_order(["alloy", "steamfitter", "alloy"]) == ["steamfitter", "alloy"]


def all_apps_stack(tmp_path, apps=None):
    stack_file = tmp_path / "stack.yaml"
    names = apps if apps is not None else sorted(
        {getattr(seed.module(a), "STACK_APP", a) for a in seeding.available(REPO)})
    stack_file.write_text(yaml.safe_dump({"keycloak": {"url": "http://keycloak.test"},
                                          "apps": {a: {"base_url": f"http://{a}.test"} for a in names},
                                          "users": {"passwords": {"admin": "pw"}}}))
    return stack_file


def test_cli_seed_runs_every_app_in_seed_after_order(monkeypatch, tmp_path):
    ran = []
    monkeypatch.setattr(seedretry, "run", lambda root, stack, apps, **kw: ran.append((apps, kw["reset"])) or [])
    assert cli.main(["seed", "--reset", "--stack-config", str(all_apps_stack(tmp_path))]) == 0
    ((apps, reset),) = ran
    assert reset and apps == seeding.seed_order(seeding.available(REPO))
    assert apps.index("steamfitter") < apps.index("alloy")


def test_cli_seed_skips_apps_the_stack_config_does_not_have(monkeypatch, tmp_path, capsys):
    """With no --app, only the modules whose stack app is in the stack config: neither
    stack.example.yaml nor aspire.yaml has GraySpace, and a stack without Caster has none of
    the three modules that seed through it."""
    ran = []
    monkeypatch.setattr(seedretry, "run", lambda root, stack, apps, **kw: ran.append(apps) or [])
    have = ["alloy", "blueprint", "cite", "gallery", "gameboard", "ghosts", "player", "steamfitter", "topomojo"]
    assert cli.main(["seed", "--stack-config", str(all_apps_stack(tmp_path, have))]) == 0
    skipped = {"caster", "caster_proxmox", "player_vms", "grayspace"}
    assert ran == [[a for a in seeding.seed_order(seeding.available(REPO)) if a not in skipped]]
    out = capsys.readouterr().out
    for app in skipped:
        assert f"demo-videos seed: skipping {app}: the stack config has no app" in out
    # the stack examples: everything but GraySpace
    for example in ("stack.example.yaml", "aspire.yaml"):
        ran.clear()
        assert cli.main(["seed", "--stack-config", str(REPO / "deploy/stack" / example)]) == 0
        assert ran == [[a for a in seeding.seed_order(seeding.available(REPO)) if a != "grayspace"]], example
    # no app in the stack config at all: a usage error, not every app
    assert cli.main(["seed", "--stack-config", str(all_apps_stack(tmp_path, []))]) == 2
    assert "no app with a seed module is in the stack config" in capsys.readouterr().err


def test_cli_seed_app_the_stack_config_lacks_fails(monkeypatch, tmp_path, capsys):
    """An explicit --app the stack config doesn't have isn't skipped: the real seed runs it,
    fails before it calls anything, and says the stack config has no such app."""
    calls = []

    def transport(method, url, headers, body):
        calls.append((method, url))
        raise AssertionError(f"no request expected: {method} {url}")

    real_run = seeding.run
    monkeypatch.setattr(seeding, "run", lambda *a, **kw: real_run(*a, **kw, transport=transport))
    have = ["alloy", "blueprint", "cite", "gallery", "gameboard", "ghosts", "player", "steamfitter", "topomojo"]
    assert cli.main(["seed", "--app", "grayspace", "--stack-config", str(all_apps_stack(tmp_path, have))]) == 1
    assert calls == []
    out = capsys.readouterr().out
    assert "seed grayspace: FAILED: SeedError: the stack config has no app 'grayspace'" in out, out
    assert "demo-videos seed: FAILED: 0 change(s) in total; grayspace FAILED" in out, out


def test_player_reset_deletes_alloy_launch_copies_of_the_template():
    """2026-12-03: an Alloy take stopped before ending its event, so its copy of the view
    template (parentViewId = the template) made Player's DELETE of the template fail with
    HTTP 500, and every later Player reset with it."""
    fake = FakeStack()
    (p,), logs = run(fake, apps=("player",))
    assert p.ok, logs
    copy = fake.new("views", {"name": "Brightwater SOC practice range - SOC Analyst 1",
                              "parentViewId": ids.PLAYER_TEMPLATE_VIEW})
    by_name = fake.new("views", {"name": "Brightwater SOC practice range - SOC Analyst 2"})
    other = fake.new("views", {"name": "Someone else's view"})
    (p2,), logs = run(fake, apps=("player",), reset=True)
    assert p2.ok, logs
    views = fake.table("views")
    assert copy["id"] not in views and by_name["id"] not in views
    assert other["id"] in views  # not a launch copy: left alone
    assert ids.PLAYER_TEMPLATE_VIEW in views and ids.PLAYER_VIEW in views  # seeded again
    assert any("an Alloy launch's copy" in line for line in logs)
