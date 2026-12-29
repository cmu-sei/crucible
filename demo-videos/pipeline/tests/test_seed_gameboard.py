"""The Gameboard seed (seed/gameboard.py) against in-memory fakes of the Gameboard and
TopoMojo APIs.

The Gameboard fake answers like Gameboard does where the seed depends on it: it picks game,
spec, player and team ids itself; the seed users' records may already exist (the UI creates
them at sign-in, with the "default sponsor" flag set); a team's score is what its graded
challenges earned, with the spec's points times the weights of the right answers. The
TopoMojo side is tests/test_seed_topomojo.py's fake. The live check is
tests/test_seed_live.py (marked `live`)."""

import copy
import json
import re
import urllib.parse
import uuid

from demo_videos import seeding
from demo_videos.stack import parse as parse_stack

from .conftest import REPO
from .test_seed_topomojo import FakeTopoMojo

seed = seeding.package(REPO)
from seed import gameboard, ids, topomojo  # noqa: E402

ALL3 = gameboard.ALL3

STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {"topomojo": {"base_url": "http://topomojo.test", "client": "topomojo.ui"},
             "gameboard": {"base_url": "http://gameboard.test", "client": "gameboard.ui"}},
    "users": {"passwords": {"admin": "pw"}},
}, "<test>")

NOT_FOUND = (404, {"title": "Not Found"})


class FakeGameboard:
    """Keycloak's token endpoint, the Gameboard routes the seed calls, and TopoMojo."""

    def __init__(self):
        self.topo = FakeTopoMojo()
        self.sponsors: dict[str, dict] = {"default": {"id": "default", "name": "Default"}}
        self.users: dict[str, dict] = {}
        self.games: dict[str, dict] = {}
        self.specs: dict[str, dict] = {}
        self.players: dict[str, dict] = {}
        self.challenges: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and "keycloak" not in c[1]]

    def sign_in(self, user):
        """What the UI does at a first sign-in: a user record with the default sponsor."""
        uid = ids.user_id(user)
        self.users[uid] = {"id": uid, "approvedName": ids.USERS[user], "sponsorId": "default",
                           "hasDefaultSponsor": True}

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlparse(url)
        if u.netloc != "gameboard-api.test":
            return self.topo(method, url, headers, body)
        self.calls.append((method, url))
        data = json.loads(body) if body else None
        q = dict(urllib.parse.parse_qsl(u.query))
        status, obj = self.route(method, u.path, q, data)
        return status, (json.dumps(obj).encode() if obj is not None else b"")

    # -- scores, as Gameboard computes them

    def team_score(self, tid):
        total = 0.0
        for c in self.challenges.values():
            if c["teamId"] == tid:
                total += c["score"]
        return total

    def grade(self, ch, answers):
        spec = self.specs[ch["specId"]]
        key = next(s.key for s in (*gameboard.SPECS, gameboard.EXTRA) if s.external_id == spec["externalId"])
        right = gameboard.answers(key)
        w = gameboard.weights(key)
        ch["score"] = spec["points"] * sum(w[i] for i, a in enumerate(answers) if a["answer"] == right[i])

    def route(self, method, path, q, data):  # noqa: C901 - one branch per route
        if path == "/api/sponsors":
            if method == "GET":
                return 200, list(self.sponsors.values())
            for x in data:
                self.sponsors[x["id"]] = dict(x)
            return 200, None
        if m := re.fullmatch(r"/api/user/([\w-]+)", path):
            return (200, self.users[m[1]]) if m[1] in self.users else NOT_FOUND
        if path == "/api/user" and method == "POST":
            assert data["unsetDefaultSponsorFlag"] is True
            self.users.setdefault(data["id"], {"id": data["id"], "approvedName": data["defaultName"],
                                               "sponsorId": data["sponsorId"], "hasDefaultSponsor": False})
            return 200, {"user": self.users[data["id"]], "isNewUser": True}
        if path == "/api/user" and method == "PUT":
            self.users[data["id"]].update(sponsorId=data["sponsorId"], hasDefaultSponsor=False)
            return 200, self.users[data["id"]]
        if path == "/api/games":
            return 200, list(self.games.values())
        if path == "/api/game":
            if method == "POST":
                gid = str(uuid.uuid4())
                self.games[gid] = {**data, "id": gid}
                return 200, self.games[gid]
            self.games[data["id"]] = dict(data)
            return 200, data
        if m := re.fullmatch(r"/api/game/([\w-]+)", path):
            if method == "GET":
                return 200, self.games[m[1]]
            if not data:  # Gameboard binds a DeleteGameRequest body
                return 415, {"title": "Unsupported Media Type"}
            del self.games[m[1]]
            self.specs = {k: s for k, s in self.specs.items() if s["gameId"] != m[1]}
            self.players = {k: p for k, p in self.players.items() if p["gameId"] != m[1]}
            return 200, None
        if m := re.fullmatch(r"/api/game/([\w-]+)/specs", path):
            return 200, [s for s in self.specs.values() if s["gameId"] == m[1]]
        if m := re.fullmatch(r"/api/game/([\w-]+)/scoreboard", path):
            teams = {p["teamId"] for p in self.players.values() if p["gameId"] == m[1]}
            return 200, {"game": {"id": m[1]}, "teams": [
                {"id": t, "score": {"teamId": t, "scoreOverall": self.team_score(t)}} for t in teams]}
        if path == "/api/challengespec":
            if method == "POST":
                sid = str(uuid.uuid4())
                self.specs[sid] = {**data, "id": sid}
                return 200, self.specs[sid]
            self.specs[data["id"]].update(data)
            return 200, self.specs[data["id"]]
        if m := re.fullmatch(r"/api/challengespec/([\w-]+)", path):
            self.specs.pop(m[1], None)
            return 200, None
        if path == "/api/players":
            return 200, [p for p in self.players.values() if p["gameId"] == q["gid"]]
        if path == "/api/player" and method == "POST":
            user = self.users[data["userId"]]
            assert not user["hasDefaultSponsor"], "CantEnrollWithDefaultSponsor"
            pid = str(uuid.uuid4())
            self.players[pid] = {"id": pid, "userId": data["userId"], "gameId": data["gameId"],
                                 "teamId": uuid.uuid4().hex, "name": "", "role": "manager",
                                 "approvedName": user["approvedName"], "sessionBegin": None}
            return 200, self.players[pid]
        if path == "/api/player" and method == "PUT":
            self.players[data["id"]].update(data)
            return 200, self.players[data["id"]]
        if m := re.fullmatch(r"/api/player/([\w-]+)", path):
            p = self.players[m[1]]
            if p["role"] == "manager" and any(x["teamId"] == p["teamId"] and x["id"] != p["id"]
                                              for x in self.players.values()):
                return 400, {"message": "You're currently the manager of this team."}
            self.players.pop(m[1])
            self.challenges = {k: c for k, c in self.challenges.items()
                               if not (c["teamId"] == p["teamId"] and not any(
                                   x["teamId"] == p["teamId"] for x in self.players.values()))}
            return 200, None
        if m := re.fullmatch(r"/api/player/([\w-]+)/start", path):
            for p in self.players.values():
                if p["teamId"] == self.players[m[1]]["teamId"]:
                    p["sessionBegin"] = "2026-12-02T10:00:00Z"
            return 200, self.players[m[1]]
        if m := re.fullmatch(r"/api/team/(\w+)/players", path):
            captain = next(p for p in self.players.values() if p["teamId"] == m[1])
            assert not captain["sessionBegin"], "SessionAlreadyStarted"
            pid = str(uuid.uuid4())
            self.players[pid] = {**captain, "id": pid, "userId": data["userId"], "role": "member",
                                 "approvedName": self.users[data["userId"]]["approvedName"]}
            return 200, {"player": self.players[pid]}
        if m := re.fullmatch(r"/api/player/([\w-]+)/invite", path):
            return 200, {"code": "code-" + m[1][:6]}
        if path == "/api/challenge" and method == "POST":
            team = [p for p in self.players.values() if p["teamId"] == data["teamId"]]
            assert team and team[0]["sessionBegin"], "session not started"
            cid = str(uuid.uuid4())
            self.challenges[cid] = {"id": cid, "teamId": data["teamId"], "specId": data["challengeSpecId"],
                                    "score": 0.0, "variant": data["variantIndex"]}
            return 200, {"challenge": self.challenges[cid]}
        if path == "/api/challenge/grade":
            self.grade(self.challenges[data["id"]], data["questions"])
            return 200, self.challenges[data["id"]]
        if path == "/api/challenge/stop":
            return 200, self.challenges[data["id"]]
        raise AssertionError(f"unexpected {method} {path}")

    def team_of(self, user):
        uid = gameboard.member_id(user)
        return next((p["teamId"] for p in self.players.values() if p["userId"] == uid), None)


def run(fake, reset=False, apps=("gameboard",)):
    logs = []
    results = seed.run(STACK, list(apps), reset=reset, transport=fake, log=logs.append)
    return results[-1], logs


def app(fake):
    return seed.Session(STACK, fake, log=lambda m: None).app("gameboard")


def test_content():
    assert gameboard.GAME_NAME == "Brightwater Skills Day"
    assert gameboard.SPEC[gameboard.HMI].external_id == ids.TOPOMOJO_WORKSPACE
    assert len({s.external_id for s in (*gameboard.SPECS, gameboard.EXTRA)}) == 4
    for w in gameboard.WORKSPACES:  # the evidence answers the questions
        assert re.fullmatch(r"[0-9a-f]{32}", w.id)
        assert abs(sum(q.weight for q in w.questions) - 1.0) < 1e-9
        for q in w.questions:
            assert q.answer in w.evidence, (w.key, q.answer)
    assert gameboard.hmi_answers() == ("hsm_patch.exe", "ENG-WS-03", "02:14")
    # every seed user gets a sponsor; team names, users and member ids are unique
    assert set(gameboard.USER_SPONSOR) == set(ids.USERS)
    names = [t.name for t in (*gameboard.TEAMS, gameboard.VIDEO_TEAM)]
    assert len(set(names)) == len(names)
    members = [k for t in gameboard.TEAMS for k, _ in t.members]
    assert len(set(members)) == len(members) and not set(members) & set(ids.USERS)
    # a live scoreboard: distinct scores, and the video team lands in the middle
    scores = [t.score() for t in gameboard.TEAMS]
    assert scores == sorted(scores, reverse=True) and len(set(scores)) == len(scores)
    assert scores == [420, 290, 220, 135, 50]
    assert scores[2] > gameboard.VIDEO_TEAM.score() == 200 > scores[3]
    # whole scores: partial solves only where every weight is exact in binary (not HMI's)
    for t in (*gameboard.TEAMS, gameboard.VIDEO_TEAM):
        for key, right in t.solves.items():
            w = gameboard.weights(key)
            assert right == ALL3 or all(x in (0.5, 0.25) for x in w), (t.key, key)
            assert float(gameboard.SPEC[key].points * sum(w[i] for i in right)).is_integer()


def test_seed_is_idempotent_and_plays_the_teams():
    fake = FakeGameboard()
    fake.sign_in("soc-1")                         # a user the UI created at sign-in
    r1, logs = run(fake)
    assert r1.ok, logs
    assert not any(u["hasDefaultSponsor"] for u in fake.users.values())
    assert fake.users[ids.user_id("soc-1")]["sponsorId"] == gameboard.sponsor_id("soc")
    assert ids.TOPOMOJO_WORKSPACE in fake.topo.workspaces       # the TopoMojo seed ran first
    for w in gameboard.WORKSPACES:
        assert fake.topo.workspaces[w.id]["audience"] == "gameboard"
    (game,) = fake.games.values()
    assert game["name"] == gameboard.GAME_NAME and game["maxTeamSize"] == 2
    assert sorted(s["name"] for s in fake.specs.values()) == sorted(s.name for s in gameboard.SPECS)
    for t in gameboard.TEAMS:
        tid = fake.team_of(t.members[0][0])
        assert tid and fake.team_score(tid) == t.score()
        assert {p["approvedName"] for p in fake.players.values() if p["teamId"] == tid} == {t.name}
    assert fake.team_of("soc-1") is None
    before = copy.deepcopy((fake.games, fake.specs, fake.players, fake.challenges, fake.users,
                            fake.sponsors, fake.topo.workspaces))
    fake.calls.clear()
    r2, logs = run(fake)
    assert r2.ok and r2.stats.changes == 0, logs
    assert fake.writes() == []
    assert before == (fake.games, fake.specs, fake.players, fake.challenges, fake.users,
                      fake.sponsors, fake.topo.workspaces)
    # the TopoMojo seed still has nothing to do, and the Gameboard service user is untouched
    assert run(fake, apps=("topomojo",))[0].stats.changes == 0


def test_seed_repairs_a_take():
    fake = FakeGameboard()
    assert run(fake)[0].ok
    s = app(fake)
    gameboard.add_extra_spec(s)                                  # the admin scene
    gameboard.ensure_video_team(s, "solved")                     # the play scene
    assert fake.team_score(fake.team_of("soc-1")) == 200
    melt = fake.team_of("dwhitfield")
    fake.challenges = {k: c for k, c in fake.challenges.items() if c["teamId"] != melt}
    next(g for g in fake.games.values())["sessionMinutes"] = 30
    r, logs = run(fake)
    assert r.ok, logs
    assert fake.team_of("soc-1") is None
    assert all(s["externalId"] != gameboard.EXTRA.external_id for s in fake.specs.values())
    assert fake.team_score(fake.team_of("dwhitfield")) == 420
    assert next(iter(fake.games.values()))["sessionMinutes"] == 60
    assert run(fake)[0].stats.changes == 0


def test_scene_helpers_and_reset():
    fake = FakeGameboard()
    assert run(fake)[0].ok
    s = app(fake)
    game = gameboard.game_id(s)
    captain = gameboard.ensure_video_team(s, "captain")
    assert captain["name"] == gameboard.VIDEO_TEAM.name != captain["approvedName"]  # pending
    assert gameboard.video_team_stage(s, game)[:2] == ("captain", False)
    assert gameboard.invite_code(s, captain)
    for stage in ("team", "started", "solved", "team"):
        captain = gameboard.ensure_video_team(s, stage)
        assert gameboard.video_team_stage(s, game)[:2] == (stage, False), stage
    team = [p for p in fake.players.values() if p["teamId"] == captain["teamId"]]
    assert len(team) == 2 and not captain["sessionBegin"]
    # already as asked: nothing changes
    fake.calls.clear()
    gameboard.ensure_video_team(s, "team")
    assert fake.writes() == []
    captain = gameboard.ensure_video_team(s, "solved", approved=True)
    assert gameboard.video_team_stage(s, game)[:2] == ("solved", True)
    assert fake.team_score(captain["teamId"]) == 200
    gameboard.add_extra_spec(s)
    gameboard.add_extra_spec(s)
    # added in the admin UI, the extra challenge gets Gameboard's default spot on the map,
    # which can sit on another circle: add_extra_spec moves it to its own
    (extra,) = [x for x in fake.specs.values() if x.get("externalId") == gameboard.EXTRA.external_id]
    extra.update({"x": 0.5, "y": 0.5, "r": 0.015})
    gameboard.add_extra_spec(s)
    assert (extra["x"], extra["y"], extra["r"]) == (gameboard.EXTRA.x, gameboard.EXTRA.y, gameboard.EXTRA.r)
    assert len([x for x in fake.specs.values() if x.get("externalId") == gameboard.EXTRA.external_id]) == 1
    assert gameboard.remove_extra_spec(s) == 1
    assert gameboard.unenroll(s) == 2                   # the captain goes last
    assert gameboard.ensure_video_team(s, "none") is None
    r, logs = run(fake, reset=True)
    assert r.ok, logs
    assert len(fake.games) == 1 and len(fake.specs) == len(gameboard.SPECS)
    assert all(w.id in fake.topo.workspaces for w in gameboard.WORKSPACES)
