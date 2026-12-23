"""The CITE seed module (seed/cite.py), against an in-memory fake of CITE's API.

The fake copies CITE's behaviour where the seed depends on it (cite.api 1.14.0):
- creating an evaluation copies its scoring model (new ids) and adds a "Default Move" 0
  with an official submission;
- creating a move, a team or a team membership creates the submissions that go with it;
- the evaluation's submission list stops at the current move;
- only a team's members score and submit for it, and only an Official Scorer the official
  submission (an administrator can't).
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
from seed import cite, ids  # noqa: E402

STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {"cite": {"base_url": "http://cite.test", "client": "cite.ui"}},
    "users": {"passwords": {u: f"pw-{u}" for u in ids.USERS}},
}, "<test>")


def new_id():
    return str(uuid.uuid4())


class FakeCite:
    def __init__(self):
        self.t: dict[str, dict[str, dict]] = {}
        self.calls: list[tuple[str, str, str]] = []

    def table(self, name):
        return self.t.setdefault(name, {})

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and "keycloak" not in c[1]]

    def ok(self, obj, status=200):
        return status, json.dumps(obj).encode()

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlparse(url)
        if u.netloc == "keycloak.test":
            form = dict(urllib.parse.parse_qsl(body.decode()))
            assert form["password"] == f"pw-{form['username']}"
            return self.ok({"access_token": f"tok-{form['username']}", "expires_in": 300})
        assert u.netloc == "cite-api.test", url
        user = headers["Authorization"].removeprefix("Bearer tok-")
        self.calls.append((method, u.path, user))
        data = json.loads(body) if body else None
        try:
            return self.route(method, u.path, data, user)
        except KeyError:
            return 404, b'{"title":"not found"}'
        except PermissionError:
            return 403, b'{"title":"forbidden"}'

    # -- CITE's side effects ------------------------------------------------------------

    def new_submission(self, ev_id, move, team=None, user=None):
        ev = self.table("evaluations")[ev_id]
        model = self.table("models")[ev["scoringModelId"]]
        sid = new_id()
        cats = [{"id": new_id(), "scoringCategoryId": c["id"], "submissionId": sid, "score": 0,
                 "submissionOptions": [{"id": new_id(), "scoringOptionId": o["id"], "isSelected": False}
                                       for o in c["scoringOptions"]]}
                for c in model["scoringCategories"]]
        self.table("subs")[sid] = {"id": sid, "evaluationId": ev_id, "teamId": team, "userId": user,
                                   "moveNumber": move, "status": "Active", "score": 0,
                                   "scoreIsAnAverage": False, "submissionCategories": cats}

    def members(self, team):
        return [m for m in self.table("tmembers").values() if m["teamId"] == team]

    def may_score(self, sub, user):
        uid = ids.user_id(user)
        if sub["userId"]:
            return sub["userId"] == uid
        if sub["teamId"]:
            return any(m["userId"] == uid and m["roleId"] in (cite.TEAM_SUBMITTER, cite.TEAM_CONTRIBUTOR)
                       for m in self.members(sub["teamId"]))
        teams = [t["id"] for t in self.table("teams").values() if t["evaluationId"] == sub["evaluationId"]]
        return any(m["userId"] == uid and m["roleId"] == cite.TEAM_OFFICIAL_SCORER
                   for t in teams for m in self.members(t))

    def rescore(self, sub):
        model_opts = {o["id"]: o for m in self.table("models").values()
                      for c in m["scoringCategories"] for o in c["scoringOptions"]}
        sub["score"] = sum(model_opts[o["scoringOptionId"]]["value"]
                           for c in sub["submissionCategories"] for o in c["submissionOptions"] if o["isSelected"])

    def delete_evaluation(self, ev_id):
        self.table("evaluations").pop(ev_id)
        for name, key in (("teams", "evaluationId"), ("moves", "evaluationId"), ("subs", "evaluationId"),
                          ("actions", "evaluationId"), ("duties", "evaluationId"), ("emembers", "evaluationId")):
            for k in [k for k, v in self.table(name).items() if v[key] == ev_id]:
                self.table(name).pop(k)
        teams = set(self.table("teams"))
        for k in [k for k, v in self.table("tmembers").items() if v["teamId"] not in teams]:
            self.table("tmembers").pop(k)

    # -- routes ---------------------------------------------------------------------------

    def route(self, method, path, data, user):  # noqa: C901 - one fake API
        T = self.table
        p = path.removeprefix("/api")
        if m := re.fullmatch(r"/evaluations/([^/]+)/(moves|teams|actions|duties|memberships|submissions)", p):
            ev, what = m.groups()
            if method == "POST":
                return self.ok(self._add("emembers", {**data, "id": new_id()}), 201)
            if ev not in T("evaluations"):
                raise KeyError(ev)
            table = {"memberships": "emembers", "submissions": "subs"}.get(what, what)
            rows = [r for r in T(table).values() if r.get("evaluationId") == ev]
            if what == "submissions":
                rows = [r for r in rows if r["moveNumber"] <= T("evaluations")[ev]["currentMoveNumber"]]
            if what == "duties":
                rows = [{**r, "users": [{"id": x} for x in r.get("_users", [])]} for r in rows]
            return self.ok(rows)
        if m := re.fullmatch(r"/evaluations/([^/]+)/teams/([^/]+)/actions", p):
            return self.ok([r for r in T("actions").values() if r["teamId"] == m.group(2)])
        if m := re.fullmatch(r"/evaluations/([^/]+)/move/(\d+)", p):
            T("evaluations")[m.group(1)]["currentMoveNumber"] = int(m.group(2))
            return self.ok(T("evaluations")[m.group(1)])
        if method == "POST" and p == "/evaluations":
            tmpl = T("models")[data["scoringModelId"]]
            copy = json.loads(json.dumps(tmpl))
            copy.update(id=new_id(), description=tmpl["description"] + " => on " + data["description"],
                        evaluationId=data["id"])
            for c in copy["scoringCategories"]:
                c["id"] = new_id()
                for o in c["scoringOptions"]:
                    o["id"] = new_id()
            T("models")[copy["id"]] = copy
            ev = self._add("evaluations", {**data, "scoringModelId": copy["id"]})
            mid = new_id()
            T("moves")[mid] = {"id": mid, "evaluationId": ev["id"], "moveNumber": 0, "description": "Default Move"}
            self.new_submission(ev["id"], 0)
            return self.ok(ev, 201)
        if method == "POST" and p == "/scoringModels":
            body = json.loads(json.dumps(data))
            for c in body.get("scoringCategories", []):
                c["id"] = new_id()
                for o in c["scoringOptions"]:
                    o["id"] = new_id()
            return self.ok(self._add("models", body), 201)
        if method == "POST" and p == "/teams":
            team = self._add("teams", data)
            for mv in T("moves").values():
                if mv["evaluationId"] == team["evaluationId"]:
                    self.new_submission(team["evaluationId"], mv["moveNumber"], team["id"])
            return self.ok(team, 201)
        if m := re.fullmatch(r"/teams/([^/]+)/memberships", p):
            if method == "GET":
                return self.ok(self.members(m.group(1)))
            mem = self._add("tmembers", {**data, "id": new_id()})
            ev = T("teams")[mem["teamId"]]["evaluationId"]
            for mv in T("moves").values():
                if mv["evaluationId"] == ev:
                    self.new_submission(ev, mv["moveNumber"], mem["teamId"], mem["userId"])
            return self.ok(mem, 201)
        if method == "POST" and p == "/moves":
            mv = self._add("moves", data)
            ev = mv["evaluationId"]
            self.new_submission(ev, mv["moveNumber"])
            for t in [t for t in T("teams").values() if t["evaluationId"] == ev]:
                self.new_submission(ev, mv["moveNumber"], t["id"])
                for mem in self.members(t["id"]):
                    self.new_submission(ev, mv["moveNumber"], t["id"], mem["userId"])
            return self.ok(mv, 201)
        if m := re.fullmatch(r"/actions/([^/]+)/(check|uncheck)", p):
            T("actions")[m.group(1)]["isChecked"] = m.group(2) == "check"
            return self.ok(T("actions")[m.group(1)])
        if method == "POST" and p == "/actions":
            return self.ok(self._add("actions", {**data, "isChecked": False}), 201)
        if m := re.fullmatch(r"/duties/([^/]+)/users/([^/]+)/(add|remove)", p):
            users = T("duties")[m.group(1)].setdefault("_users", [])
            users.append(m.group(2)) if m.group(3) == "add" else users.remove(m.group(2))
            return self.ok({})
        if m := re.fullmatch(r"/submissions/([^/]+)(/clear)?", p):
            sub = T("subs")[m.group(1)]
            if method == "DELETE":
                T("subs").pop(sub["id"])
                return 204, b""
            if not self.may_score(sub, user):
                raise PermissionError
            if m.group(2):
                for c in sub["submissionCategories"]:
                    for o in c["submissionOptions"]:
                        o["isSelected"] = False
            else:
                sub["status"] = data["status"]
            self.rescore(sub)
            return self.ok(sub)
        if m := re.fullmatch(r"/submissionOptions/([^/]+)/select", p):
            for sub in T("subs").values():
                for c in sub["submissionCategories"]:
                    if any(o["id"] == m.group(1) for o in c["submissionOptions"]):
                        if not self.may_score(sub, user):
                            raise PermissionError
                        assert sub["status"] == "Active", "a Complete submission can't be scored"
                        for o in c["submissionOptions"]:
                            o["isSelected"] = o["id"] == m.group(1)
                        self.rescore(sub)
                        return self.ok(sub)
            raise KeyError(m.group(1))
        # plain collections and items
        names = {"users": "users", "teamTypes": "teamtypes", "scoringModels": "models", "evaluations": "evaluations",
                 "teams": "teams", "moves": "moves", "actions": "actions", "duties": "duties",
                 "Teams/Memberships": "tmembers", "teams/memberships": "tmembers",
                 "evaluations/memberships": "emembers"}
        for prefix, table in sorted(names.items(), key=lambda x: -len(x[0])):
            if p == f"/{prefix}":
                if method == "GET":
                    return self.ok(list(T(table).values()))
                if method == "POST":
                    if data.get("id") in T(table):
                        return 409, b"{}"
                    return self.ok(self._add(table, data), 201)
            if m := re.fullmatch(rf"/{re.escape(prefix)}/([^/]+)", p):
                oid = m.group(1)
                if method == "GET":
                    return self.ok(T(table)[oid])
                if method == "PUT":
                    T(table)[oid] = {**T(table)[oid], **data}
                    return self.ok(T(table)[oid])
                if method == "DELETE":
                    if table == "evaluations":
                        self.delete_evaluation(oid)
                    else:
                        T(table).pop(oid)
                    return 204, b""
        raise AssertionError(f"fake CITE has no route {method} {path}")

    def _add(self, table, obj):
        obj = dict(obj)
        obj.setdefault("id", new_id())
        self.table(table)[obj["id"]] = obj
        return obj


def run(fake, reset=False):
    logs = []
    (res,) = seed.run(STACK, ["cite"], reset=reset, transport=fake, log=logs.append)
    assert res.ok, "\n".join(logs)
    return res, logs


def team_sub(fake, team, move=1):
    return next(s for s in fake.table("subs").values()
                if s["teamId"] == (cite.team_id(team) if team else None) and s["userId"] is None
                and s["moveNumber"] == move)


def test_cite_seed_builds_the_evaluation_and_is_idempotent():
    fake = FakeCite()
    res, _ = run(fake)
    assert res.stats.created > 50
    ev = fake.table("evaluations")[cite.EVALUATION_ID]
    assert ev["currentMoveNumber"] == 1 and ev["showAdvanceButton"] is True
    # the template is gone; the evaluation's copy has the seed's name and structure
    assert cite.TEMPLATE_ID not in fake.table("models")
    model = fake.table("models")[ev["scoringModelId"]]
    assert model["description"] == cite.MODEL_NAME
    assert [c["description"] for c in model["scoringCategories"]] == [
        "Functional impact", "Information impact", "Safety impact", "Recoverability"]
    assert sorted(m["moveNumber"] for m in fake.table("moves").values()) == [1, 2, 3]
    assert not [s for s in fake.table("subs").values() if s["moveNumber"] == 0]
    # the other teams and the official score have submitted move 1; SOC's is empty and open
    assert team_sub(fake, cite.OT)["score"] == 32 and team_sub(fake, cite.OT)["status"] == "Complete"
    assert team_sub(fake, cite.IC)["score"] == 24
    assert team_sub(fake, None)["score"] == 48 and team_sub(fake, None)["status"] == "Complete"
    assert team_sub(fake, cite.SOC)["score"] == 0 and team_sub(fake, cite.SOC)["status"] == "Active"
    # scores went in as the team members, never as admin
    assert {u for m, p, u in fake.writes() if "submission" in p.lower() and m != "DELETE"} == {"ot-1", "ic-1", "facilitator"}
    fake.calls.clear()
    res2, logs = run(fake)
    assert res2.stats.changes == 0, logs
    assert fake.writes() == []


def test_cite_seed_repairs_drift_and_scene_helpers():
    fake = FakeCite()
    run(fake)
    s = seed.Session(STACK, transport=fake, log=lambda m: None).app("cite")
    # what the video does on camera: SOC scores and submits, an action is ticked, the move advances
    cite.set_team_score(s, scored=True)
    assert team_sub(fake, cite.SOC)["score"] == cite.score_of(cite.SOC_MOVE1) == 40
    assert team_sub(fake, cite.SOC)["status"] == "Complete"
    aid = cite.action_id(cite.SOC, 1, 1)
    fake.table("actions")[aid]["isChecked"] = True
    cite.set_move(s, 2)
    fake.table("actions")["x"] = {"id": "x", "evaluationId": cite.EVALUATION_ID, "teamId": cite.team_id(cite.SOC),
                                       "description": "Take action"}
    res, logs = run(fake)
    assert res.stats.changes > 0
    assert fake.table("evaluations")[cite.EVALUATION_ID]["currentMoveNumber"] == 1
    assert fake.table("actions")[aid]["isChecked"] is False
    assert "x" not in fake.table("actions")
    assert team_sub(fake, cite.SOC)["score"] == 0 and team_sub(fake, cite.SOC)["status"] == "Active"
    assert run(fake)[0].stats.changes == 0
    cite.reset_actions(s)  # nothing to do
    assert run(fake)[0].stats.changes == 0


def test_cite_seed_rebuilds_when_the_scoring_model_changes(monkeypatch):
    fake = FakeCite()
    run(fake)
    old_model = fake.table("evaluations")[cite.EVALUATION_ID]["scoringModelId"]
    changed = (cite.CATEGORIES[0], cite.CATEGORIES[1], cite.CATEGORIES[2],
               cite.Category("recoverability", "Recovery effort", cite.CATEGORIES[3].options))
    monkeypatch.setattr(cite, "CATEGORIES", changed)
    res, logs = run(fake)
    assert any("rebuilding the evaluation" in line for line in logs)
    ev = fake.table("evaluations")[cite.EVALUATION_ID]
    assert ev["scoringModelId"] != old_model and old_model not in fake.table("models")
    assert team_sub(fake, cite.OT)["score"] == 32
    assert run(fake)[0].stats.changes == 0


def test_cite_reset_recreates_everything():
    fake = FakeCite()
    run(fake)
    res, _ = run(fake, reset=True)
    assert res.stats.deleted >= 2 and res.stats.created > 50
    assert len(fake.table("models")) == 1
    assert run(fake)[0].stats.changes == 0


def test_cite_content_follows_the_storyboard():
    assert ids.CITE_EVALUATION == cite.EVALUATION_ID
    assert {c.name for c in cite.CATEGORIES} >= {"Functional impact", "Information impact", "Safety impact",
                                                  "Recoverability"}
    assert max(cite.VALUES) * len(cite.CATEGORIES) == 100
    assert set(cite.MOVES) == {1, 2, 3}
    for (team, move), choices in cite.SCORES.items():
        assert set(choices) == {c.key for c in cite.CATEGORIES} and move <= cite.START_MOVE
    # the group average means something: two other teams have scored move 1
    others = [cite.score_of(cite.SCORES[(t, 1)]) for t in (cite.OT, cite.IC)]
    assert all(others) and cite.score_of(cite.SCORES[("official", 1)]) not in (*others, cite.score_of(cite.SOC_MOVE1))
    every = ([cite.team_id(k) for k in cite.TEAMS] + [cite.team_type_id(k) for k in cite.TEAM_TYPES]
             + [cite.move_id(n) for n in cite.MOVES]
             + [cite.action_id(t, m, n) for (t, m), xs in cite.ACTIONS.items() for n in range(1, len(xs) + 1)]
             + [cite.duty_id(t, k) for t, ds in cite.DUTIES.items() for k, _, _ in ds]
             + [cite.EVALUATION_ID, cite.TEMPLATE_ID])
    assert len(every) == len(set(every))
    for team, (_n, _s, _t, members) in cite.TEAMS.items():
        assert set(members) <= set(ids.USERS)
    for who, user in cite.SCORER.items():
        team = cite.EXCON if who == "official" else who
        assert user in cite.TEAMS[team][3]


@pytest.mark.parametrize("text", [o for c in cite.CATEGORIES for o in c.options])
def test_cite_option_text_is_short(text):
    assert len(text) <= 40  # one line on the scoresheet, next to its points
