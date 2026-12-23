"""The TopoMojo seed (seed/topomojo.py) against an in-memory fake of its API.

The fake answers like TopoMojo does where the seed depends on it: an unknown id is a 400
`ResourceNotFound`, the workspace import (admin upload) keeps the ids it's given, and deleting
a workspace removes its templates, workers, document and challenge. The live check is
tests/test_seed_live.py (marked `live`)."""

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
from seed import ids, topomojo  # noqa: E402
from seed.core import SeedError  # noqa: E402

STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {"topomojo": {"base_url": "http://topomojo.test", "client": "topomojo.ui"}},
    "users": {"passwords": {"admin": "pw"}},
}, "<test>")

WS = topomojo.WORKSPACE_ID
GAMEBOARD = {"id": "c02bc9a0-b673-57f8-8d43-fc0b49133f82", "name": "Gameboard", "role": "user",
             "serviceAccountClientId": "gameboard.engine", "isAdmin": True}

NOT_FOUND = (400, {"message": "ResourceNotFound"})


def camel(d):
    return {k[0].lower() + k[1:]: v for k, v in d.items()}


class FakeTopoMojo:
    """Keycloak's token endpoint and the TopoMojo routes the seed calls."""

    def __init__(self):
        self.users = {GAMEBOARD["id"]: dict(GAMEBOARD)}
        self.stock: dict[str, dict] = {}
        self.workspaces: dict[str, dict] = {}
        self.templates: dict[str, dict] = {}     # workspace templates, by id
        self.games: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and "keycloak" not in c[1]]

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        u = urllib.parse.urlparse(url)
        if u.netloc == "keycloak.test":
            return 200, json.dumps({"access_token": "tok", "expires_in": 300}).encode()
        assert u.netloc == "topomojo-api.test", url
        if u.path == "/api/admin/upload":
            return self.upload(headers, body)
        data = json.loads(body) if body else None
        status, obj = self.route(method, u.path, data)
        return status, (json.dumps(obj).encode() if obj is not None else b"")

    def upload(self, headers, body):
        boundary = headers["Content-Type"].split("boundary=")[1].encode()
        part = body.split(b"--" + boundary)[1]
        payload = json.loads(part.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0])
        out = []
        for w in payload:
            if w["Id"] in self.workspaces:
                out.append(f"Duplicate: {w['Name']}")
                continue
            ws = camel({k: v for k, v in w.items() if k not in ("Templates", "Workers", "Challenge")})
            ws["challenge"] = json.loads(w["Challenge"])
            ws["document"] = ""
            ws["workers"] = [camel(x) for x in w["Workers"]]
            self.workspaces[w["Id"]] = ws
            for t in w["Templates"]:
                self.templates[t["Id"]] = {**camel(t), "isHidden": False}
            out.append(f"Success: {w['Name']}")
        return 200, json.dumps(out).encode()

    def view(self, wid):
        ws = self.workspaces[wid]
        return {**{k: v for k, v in ws.items() if k not in ("challenge", "document")},
                "templates": [t for t in self.templates.values() if t["workspaceId"] == wid]}

    def route(self, method, path, data):  # noqa: C901 - one branch per route
        if path == "/api/users" and method == "GET":
            return 200, list(self.users.values())
        if path == "/api/user" and method == "POST":
            self.users[data["id"]] = {**self.users.get(data["id"], {}), **data}
            return 200, self.users[data["id"]]
        if m := re.fullmatch(r"/api/template-detail(?:/(\w+))?", path):
            tid = m[1] or data["id"]
            if method == "GET":
                return (200, self.stock[tid]) if tid in self.stock else NOT_FOUND
            self.stock[tid] = dict(data)
            return 200, data
        if path == "/api/workspace/priv" and method == "PUT":
            self.workspaces[data["id"]].update(data)
            return 200, self.view(data["id"])
        if m := re.fullmatch(r"/api/workspace/(\w+)", path):
            if m[1] not in self.workspaces:
                return NOT_FOUND
            if method == "GET":
                return 200, self.view(m[1])
            if method == "DELETE":
                del self.workspaces[m[1]]
                self.templates = {k: t for k, t in self.templates.items() if t["workspaceId"] != m[1]}
                return 200, None
        if m := re.fullmatch(r"/api/workspace/(\w+)/games", path):
            gone = [g for g in self.games.values() if g["workspaceId"] == m[1]]
            for g in gone:
                del self.games[g["id"]]
            return 200, gone
        if m := re.fullmatch(r"/api/workspace/(\w+)/worker/([\w-]+)", path):
            ws = self.workspaces[m[1]]
            ws["workers"] = [w for w in ws["workers"] if w["subjectId"] != m[2]]
            return 200, None
        if path == "/api/template" and method == "PUT":
            self.templates[data["id"]].update(data)
            return 200, self.templates[data["id"]]
        if m := re.fullmatch(r"/api/template/(\w+)", path):
            return (200, self.templates.pop(m[1])) if m[1] in self.templates else NOT_FOUND
        if m := re.fullmatch(r"/api/(document|challenge)/(\w+)", path):
            ws = self.workspaces.get(m[2])
            if ws is None:
                return NOT_FOUND
            if method == "PUT":
                ws[m[1]] = data
                return 200, None
            return 200, ws[m[1]]
        if path == "/api/gamespaces":
            return 200, list(self.games.values())
        if m := re.fullmatch(r"/api/gamespace/(\w+)", path):
            return 200, self.games.pop(m[1], None)
        raise AssertionError(f"unexpected {method} {path}")

    def add_game(self, user, wid=WS):
        gid = uuid.uuid4().hex
        self.games[gid] = {"id": gid, "workspaceId": wid, "managerId": ids.user_id(user),
                           "players": [{"subjectId": ids.user_id(user)}]}
        return gid


def run(fake, reset=False):
    logs = []
    (result,) = seed.run(STACK, ["topomojo"], reset=reset, transport=fake, log=logs.append)
    return result, logs


def app(fake):
    return seed.Session(STACK, fake, log=lambda m: None).app("topomojo")


def test_content_follows_the_storyboard():
    assert topomojo.WORKSPACE_NAME == "Brightwater HMI forensics"
    assert re.fullmatch(r"[0-9a-f]{32}", WS) and WS == ids.TOPOMOJO_WORKSPACE
    assert "<!-- cut -->" in topomojo.DOCUMENT
    assert len(topomojo.VARIANTS) == 2 and len(topomojo.QUESTIONS) == 3
    assert abs(sum(q[2] for q in topomojo.QUESTIONS) - 1.0) < 1e-9
    for v in topomojo.VARIANTS:  # the evidence on screen answers the questions
        assert v.file in v.evidence and v.source in v.evidence
        assert v.started + ":" in v.evidence and v.early + ":" in v.evidence
        assert v.early != v.started
    assert {v.file for v in topomojo.VARIANTS} == {"hsm_patch.exe", "recipe_sync.exe"}
    # the Gameboard service user isn't one of the seed's users
    assert "gameboard.engine" not in topomojo.USERS and "Gameboard" not in topomojo.USERS
    assert topomojo.USERS["planner"] == topomojo.ROLE_CREATOR


def test_seed_is_idempotent_and_leaves_gameboard_alone():
    fake = FakeTopoMojo()
    r1, logs = run(fake)
    assert r1.ok, logs
    ws = fake.workspaces[WS]
    assert ws["name"] == topomojo.WORKSPACE_NAME and ws["audience"] == "everyone"
    assert ws["document"] == topomojo.DOCUMENT
    assert len(ws["challenge"]["variants"]) == 2
    assert sorted(t["name"] for t in fake.view(WS)["templates"]) == ["analyst", "eng-ws-03", "hsm-hmi-02"]
    assert {t["parentId"] for t in fake.view(WS)["templates"]} == set(fake.stock)
    assert [w["subjectId"] for w in ws["workers"]] == [ids.user_id("planner")]
    assert fake.users[ids.user_id("planner")]["role"] == topomojo.ROLE_CREATOR
    assert fake.users[GAMEBOARD["id"]] == GAMEBOARD
    before = copy.deepcopy((fake.workspaces, fake.templates, fake.stock, fake.users))
    fake.calls.clear()
    r2, logs = run(fake)
    assert r2.ok and r2.stats.changes == 0, logs
    assert fake.writes() == []
    assert (fake.workspaces, fake.templates, fake.stock, fake.users) == before
    assert not any(GAMEBOARD["id"] in url for _, url in fake.calls)


def test_seed_repairs_a_take():
    fake = FakeTopoMojo()
    assert run(fake)[0].ok
    ws = fake.workspaces[WS]
    ws["document"] += "\n\nWork alone. You have one hour."           # document scene
    ws["challenge"]["variants"][0]["sections"][0]["questions"][2]["answer"] = "9:99"
    ws["workers"].append({"subjectId": ids.user_id("ic-1"), "subjectName": "x", "permission": 1})
    extra = uuid.uuid4().hex
    fake.templates[extra] = {"id": extra, "name": "extra", "workspaceId": WS}
    fake.workspaces[WS]["audience"] = ""
    r, logs = run(fake)
    assert r.ok, logs
    ws = fake.workspaces[WS]
    assert ws["document"] == topomojo.DOCUMENT and ws["audience"] == "everyone"
    assert ws["challenge"]["variants"][0]["sections"][0]["questions"][2]["answer"] == "02:14"
    assert [w["subjectId"] for w in ws["workers"]] == [ids.user_id("planner")]
    assert extra not in fake.templates
    assert run(fake)[0].stats.changes == 0


def test_a_missing_template_rebuilds_the_workspace():
    fake = FakeTopoMojo()
    assert run(fake)[0].ok
    del fake.templates[topomojo.template_id("analyst")]
    r, logs = run(fake)
    assert r.ok, logs
    assert topomojo.template_id("analyst") in fake.templates
    assert run(fake)[0].stats.changes == 0


def test_reset_and_scene_helpers():
    fake = FakeTopoMojo()
    assert run(fake)[0].ok
    s = app(fake)
    other = fake.add_game("ot-1", wid="0" * 32)          # another workspace's gamespace stays
    fake.add_game("ot-1")
    fake.add_game("soc-1")
    assert topomojo.end_gamespaces(s, "ot-1") == 1
    assert topomojo.end_gamespaces(s) == 1
    assert list(fake.games) == [other]
    with pytest.raises(SeedError):
        topomojo.delete_templates_named(s, "hsm")
    extra = uuid.uuid4().hex
    fake.templates[extra] = {"id": extra, "name": "new-box-1", "workspaceId": WS}
    assert topomojo.delete_templates_named(s, "new-box") == 1
    r, logs = run(fake, reset=True)
    assert r.ok, logs
    assert WS in fake.workspaces and fake.stock and fake.users[GAMEBOARD["id"]] == GAMEBOARD


def test_the_transforms_lab():
    """"Ransom note triage": a transform used in the note, the answer and the HMI's guest
    settings; its own workspace, so the HMI challenge Gameboard solves keeps its answers."""
    fake = FakeTopoMojo()
    r, logs = run(fake)
    assert r.ok, logs
    rid = topomojo.RANSOM_ID
    assert re.fullmatch(r"[0-9a-f]{32}", rid) and rid != WS
    ws = fake.workspaces[rid]
    assert ws["name"] == "Ransom note triage" and ws["audience"] == "everyone"
    spec = ws["challenge"]
    assert spec["transforms"] == [{"key": "recovery_id", "value": "hex:8"}]
    section = spec["variants"][0]["sections"][0]
    assert "##recovery_id##" in section["text"]
    assert [q["answer"] for q in section["questions"]] == ["##recovery_id##"]
    (t,) = fake.view(rid)["templates"]
    assert t["name"] == "hsm-hmi-02" and "recovery_id=##recovery_id##" in t["guestinfo"]
    # the HMI workspace is untouched: no transforms, three fixed answers
    assert fake.workspaces[WS]["challenge"]["transforms"] == []
    # a take that edits the transform is repaired, and then nothing changes
    spec["transforms"][0]["value"] = "hex:12"
    fake.templates[t["id"]]["guestinfo"] = ""
    r, logs = run(fake)
    assert r.ok and r.stats.changes == 2, logs
    assert fake.workspaces[rid]["challenge"]["transforms"][0]["value"] == "hex:8"
    assert run(fake)[0].stats.changes == 0
    s = app(fake)
    fake.add_game("ot-2", wid=rid)
    assert topomojo.end_gamespaces(s, "ot-2", workspace_id=rid) == 1
