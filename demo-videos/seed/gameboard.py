"""Gameboard: the game "Brightwater Skills Day", its challenges from TopoMojo, sponsors for
every user, and five competing teams that have already played, so the scoreboard is alive.

What it creates (docs/scenario.md, docs/storyboards/gameboard.md):

- **sponsors** (Gameboard's word for the organization a player plays for), with fixed ids:
  Security Operations, Plant Engineering, Mill Operations and Corporate IT;
- a Gameboard **user** for every seed user, with a sponsor and the "default sponsor" flag
  cleared (so no "Select your sponsor" banner), and for the ten players of the competing
  teams, who exist only in Gameboard (they never sign in);
- three small TopoMojo workspaces that only Gameboard uses (audience `gameboard`, so they
  don't show in TopoMojo's own lists), imported with fixed ids: "Phishing triage",
  "Historian log review" and "Badge reader audit". The first two are challenges of the game;
  the third is the one the admin adds on camera. The fourth TopoMojo challenge, "Brightwater
  HMI forensics", is the TopoMojo seed's workspace (ids.TOPOMOJO_WORKSPACE); if it's missing,
  this seed runs the TopoMojo seed first;
- the game "Brightwater Skills Day" (Gameboard picks game ids, so it's found by name):
  competitive, teams of one or two, 60-minute sessions, enrollment and play open from
  1 Nov 2026 to 31 Dec 2027, with the three challenges (`SPECS`) on its board;
- the competing teams (`TEAMS`): each is enrolled, starts its session, launches its
  challenges through TopoMojo and submits answers (some wrong, for partial scores), so the
  scoreboard shows real scores: 420, 290, 220, 135 and 50.

The game is an owned container: specs that aren't in `SPECS` (the one the admin adds on
camera) and players that aren't on a seeded team (the SOC team the video enrolls) are
deleted on every run. A competing team whose score or roster isn't what `TEAMS` says is
unenrolled and played again.

`reset()` deletes the game (Gameboard removes its specs, players and challenges) and the
three workspaces. Sponsors and users stay.

Scene helpers (seed/README.md): `game_id()`, `remove_extra_spec()`, `unenroll()`,


"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from . import ids
from .core import AppSeed, HttpError, SeedError

CLIENT = "gameboard.ui"
SCOPE = "openid gameboard"

GAME_NAME = "Brightwater Skills Day"
SESSION_MINUTES = 60
#: Fixed, so the dates on camera don't move between takes.
OPENS = "2026-11-01T13:00:00+00:00"
CLOSES = "2027-12-31T23:00:00+00:00"
WHEN_CREATED = "2026-11-17T14:00:00+00:00"

GAME_MARKDOWN = ("Brightwater Steel Works' first skills day for the security and plant teams. "
                 "Form a team of one or two, start your session, and solve as many challenges "
                 "as you can in an hour.")


def _gid(kind: str, key: str) -> str:
    return ids.seed_id("gameboard", kind, key)


# -- sponsors and users ---------------------------------------------------------------------

SPONSORS: dict[str, str] = {
    "soc": "Security Operations",
    "plant-eng": "Plant Engineering",
    "mill-ops": "Mill Operations",
    "corp-it": "Corporate IT",
}


def sponsor_id(key: str) -> str:
    return _gid("sponsor", key)


#: Keycloak seed user -> sponsor key.
USER_SPONSOR: dict[str, str] = {
    "admin": "corp-it", "planner": "corp-it", "facilitator": "corp-it",
    "soc-1": "soc", "soc-2": "soc",
    "ot-1": "plant-eng", "ot-2": "plant-eng",
    "ic-1": "mill-ops", "ic-2": "mill-ops",
}


# -- challenges -----------------------------------------------------------------------------

@dataclass(frozen=True)
class Question:
    text: str
    example: str
    answer: str
    weight: float


@dataclass(frozen=True)
class Workspace:
    """A TopoMojo workspace this seed owns: one variant, one set of questions."""
    key: str
    name: str
    description: str
    evidence: str
    questions: tuple[Question, ...]

    @property
    def id(self) -> str:
        return uuid.UUID(_gid("topomojo-workspace", self.key)).hex


WORKSPACES: tuple[Workspace, ...] = (
    Workspace(
        "phishing", "Phishing triage",
        "Trace an invoice email from the inbox to the workstation that opened it.",
        """\
```
From:      "Coilworks Billing" <billing@coilworks-invoices.example>
Subject:   Invoice 44817 overdue
Attached:  INV-44817.xlsm
07:42:10   INV-44817.xlsm opened on OFF-WS-12 (macro enabled)
```""",
        (Question("Which domain sent the invoice?", "domain.example", "coilworks-invoices.example", 0.5),
         Question("What is the attachment called?", "name.ext", "INV-44817.xlsm", 0.25),
         Question("Which workstation opened it?", "HOST-NAME", "OFF-WS-12", 0.25)),
    ),
    Workspace(
        "historian", "Historian log review",
        "Find who deleted tags from the plant historian, and from where.",
        """\
```
03:05:51  Login     svc_backup   from ENG-WS-03
03:06:14  Delete    42 tags      area HSM/line2
03:06:20  Logout    svc_backup
```""",
        (Question("Which account signed in to the historian?", "account", "svc_backup", 0.5),
         Question("Which machine did it come from?", "HOST-NAME", "ENG-WS-03", 0.25),
         Question("How many tags were deleted?", "number", "42", 0.25)),
    ),
    Workspace(
        "badges", "Badge reader audit",
        "Work out whose badge opened the server room overnight.",
        """\
```
01:12:07  Door SRV-1   granted   badge B-2290
01:12:09  Door SRV-1   opened
01:31:44  Door SRV-1   granted   badge B-2290
```""",
        (Question("Which badge opened the server room?", "B-0000", "B-2290", 0.5),
         Question("How many times was it opened?", "number", "2", 0.5)),
    ),
)
WORKSPACE = {w.key: w for w in WORKSPACES}

#: The TopoMojo seed's challenge (seed/topomojo.py): its first variant's answers.
HMI = "hmi"
HMI_NAME = "Brightwater HMI forensics"


@dataclass(frozen=True)
class Spec:
    """A challenge on the game's board: a TopoMojo workspace, its points and its place."""
    key: str
    external_id: str
    name: str
    description: str
    points: int
    x: float
    y: float
    r: float = 0.06


SPECS: tuple[Spec, ...] = (
    Spec("phishing", WORKSPACE["phishing"].id, WORKSPACE["phishing"].name,
         WORKSPACE["phishing"].description, 100, 0.25, 0.35),
    Spec(HMI, ids.TOPOMOJO_WORKSPACE, HMI_NAME,
         "Trace how ransomware reached the hot strip mill HMI.", 200, 0.5, 0.5),
    Spec("historian", WORKSPACE["historian"].id, WORKSPACE["historian"].name,
         WORKSPACE["historian"].description, 120, 0.75, 0.35),
)
SPEC = {s.key: s for s in SPECS}

#: The challenge the admin adds on camera (not on the seeded board).
EXTRA = Spec("badges", WORKSPACE["badges"].id, WORKSPACE["badges"].name,
             WORKSPACE["badges"].description, 100, 0.5, 0.8)


def hmi_answers() -> tuple[str, ...]:
    from . import topomojo
    return topomojo.answers(topomojo.VARIANTS[0])


def answers(spec_key: str) -> tuple[str, ...]:
    if spec_key == HMI:
        return hmi_answers()
    return tuple(q.answer for q in WORKSPACE[spec_key].questions)


def weights(spec_key: str) -> tuple[float, ...]:
    if spec_key == HMI:
        from . import topomojo
        return tuple(q[2] for q in topomojo.QUESTIONS)
    return tuple(q.weight for q in WORKSPACE[spec_key].questions)


# -- teams ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Team:
    """A team and what it solved: spec key -> which answers are right (by question index)."""
    key: str
    name: str
    sponsor: str
    members: tuple[tuple[str, str], ...]        # (user key, display name); the first is captain
    solves: dict[str, tuple[int, ...]] = field(default_factory=dict)

    def score(self) -> int:
        total = 0.0
        for spec_key, right in self.solves.items():
            w = weights(spec_key)
            total += SPEC[spec_key].points * sum(w[i] for i in right)
        return int(round(total))


ALL3 = (0, 1, 2)

# Scores must come out whole: Gameboard keeps TopoMojo's question weights as float32, so a
# partial solve of the HMI challenge (weights 0.4/0.3/0.3) shows as 240.00000953674316 on the
# scoreboard. Partial solves use this seed's workspaces (weights 0.5/0.25/0.25) only.

TEAMS: tuple[Team, ...] = (
    Team("melt-shop", "Melt Shop Responders", "plant-eng",
         (("dwhitfield", "Dana Whitfield"), ("mlindqvist", "Marco Lindqvist")),
         {"phishing": ALL3, HMI: ALL3, "historian": ALL3}),                    # 420
    Team("blue-furnace", "Blue Furnace", "soc",
         (("praman", "Priya Raman"), ("tbrennan", "Tom Brennan")),
         {HMI: ALL3, "historian": (0, 1)}),                                    # 290
    Team("coil-yard", "Coil Yard Watch", "mill-ops",
         (("lkovac", "Lena Kovac"), ("sortega", "Sam Ortega")),
         {"phishing": ALL3, "historian": ALL3}),                               # 220
    Team("night-shift", "Night Shift Analysts", "soc",
         (("jmbeki", "Jules Mbeki"), ("achen", "Ava Chen")),
         {"phishing": (0, 1), "historian": (0,)}),                             # 135
    Team("help-desk", "Help Desk Heroes", "corp-it",
         (("oprice", "Owen Price"), ("nhaddad", "Nadia Haddad")),
         {"phishing": (0,)}),                                                  # 50
)

#: The team the video enrolls and plays on camera (not seeded on a normal run).
VIDEO_TEAM = Team("video", "SOC Day Shift", "soc",
                  (("soc-1", ids.USERS["soc-1"]), ("soc-2", ids.USERS["soc-2"])),
                  {HMI: ALL3})


def member_id(user: str) -> str:
    """A Gameboard user id: Keycloak's for the seed users, a fixed seed id for the others."""
    if user in ids.USERS:
        return ids.user_id(user)
    return _gid("user", user)


# -- bodies ---------------------------------------------------------------------------------

def game_body() -> dict[str, Any]:
    """The GameDetail fields the seed owns (POST /api/game, merged into PUT /api/game)."""
    return {
        "name": GAME_NAME,
        "competition": "Brightwater Skills Day",
        "season": "2026",
        "track": "Security and OT",
        "division": "",
        "sponsor": sponsor_id("corp-it"),
        "gameMarkdown": GAME_MARKDOWN,
        "registrationMarkdown": "",
        "gameStart": OPENS, "gameEnd": CLOSES,
        "registrationOpen": OPENS, "registrationClose": CLOSES,
        "registrationType": "open",
        "registrationConstraint": "",
        "maxAttempts": 3,
        "minTeamSize": 1, "maxTeamSize": 2,
        "sessionMinutes": SESSION_MINUTES, "sessionLimit": 0,
        "gamespaceLimitPerSession": 3,
        "isPublished": True, "isFeatured": True,
        "requireSponsoredTeam": False, "requireSynchronizedStart": False,
        "allowLateStart": False, "allowPublicScoreboardAccess": True,
        "allowPreview": True, "allowReset": False,
        "cardText1": "Brightwater", "cardText2": "Skills Day", "cardText3": "Teams of 1-2",
        "mode": "vm", "playerMode": "competition",
    }


GAME_COMPARE = [k for k in game_body() if k not in ("gameStart", "gameEnd", "registrationOpen",
                                                      "registrationClose")]


def spec_body(spec: Spec, game: str) -> dict[str, Any]:
    return {"gameId": game, "externalId": spec.external_id, "name": spec.name,
            "description": spec.description, "gameEngineType": "topoMojo", "points": spec.points,
            "x": spec.x, "y": spec.y, "r": spec.r, "disabled": False, "isHidden": False,
            "tag": ""}


SPEC_COMPARE = ["name", "description", "points", "x", "y", "r", "disabled", "isHidden"]


def challenge_spec(w: Workspace) -> dict[str, Any]:
    """The TopoMojo ChallengeSpec of one of this seed's workspaces."""
    return {
        "text": "", "maxPoints": 100, "maxAttempts": 3, "transforms": [],
        "variants": [{
            "text": "", "iso": None,
            "sections": [{
                "name": "Questions", "preReqPrevSection": 0, "preReqTotal": 0, "score": 0,
                "text": "### Evidence\n\n" + w.evidence + "\n",
                "questions": [{"text": q.text, "hint": "", "answer": q.answer, "example": q.example,
                               "weight": q.weight, "penalty": 0, "grader": "MatchAlpha",
                               "hidden": False} for q in w.questions],
            }],
        }],
    }


def workspace_body(w: Workspace) -> dict[str, Any]:
    """ChangedWorkspace (TopoMojo admin PUT /api/workspace/priv)."""
    return {"id": w.id, "name": w.name, "description": w.description, "tags": "gameboard",
            "author": "Gameboard", "audience": "gameboard", "templateScope": "",
            "templateLimit": 0, "durationMinutes": SESSION_MINUTES}


def import_data(w: Workspace) -> list[dict[str, Any]]:
    b = workspace_body(w)
    return [{
        "Id": w.id, "Name": b["name"], "Description": b["description"], "Tags": b["tags"],
        "Author": b["author"], "Audience": b["audience"], "TemplateScope": "",
        "TemplateLimit": b["templateLimit"], "DurationMinutes": b["durationMinutes"],
        "WhenCreated": WHEN_CREATED, "LastActivity": WHEN_CREATED,
        "Challenge": json.dumps(challenge_spec(w)), "Workers": [], "Templates": [],
    }]


# -- seed and reset -------------------------------------------------------------------------


def seed(s: AppSeed) -> None:
    sponsors(s)
    users(s)
    topo_workspaces(s)
    game = ensure_game(s)
    specs(s, game)
    teams(s, game)


def reset(s: AppSeed) -> None:
    game = find_game(s)
    if game is not None:
        for p in managers_last(players(s, game["id"])):
            _unenroll(s, p)
        # Gameboard's DELETE takes a body (DeleteGameRequest); without one it answers 415
        s.api.request("DELETE", f"/api/game/{game['id']}", {"allowPlayerDeletion": True},
                      missing_ok=True)
        s.log(f"- game '{GAME_NAME}'")
        s.stats.deleted += 1
    t = _topomojo(s)
    for w in WORKSPACES:
        if _topo_find(t, f"/api/workspace/{w.id}") is not None:
            t.api.request("DELETE", f"/api/workspace/{w.id}/games", missing_ok=True)
            t.api.request("DELETE", f"/api/workspace/{w.id}", missing_ok=True)
            s.log(f"- TopoMojo workspace '{w.name}'")
            s.stats.deleted += 1


def sponsors(s: AppSeed) -> None:
    have = {x["id"]: x for x in s.api.get("/api/sponsors") or []}
    for key, name in SPONSORS.items():
        sid = sponsor_id(key)
        body = {"id": sid, "name": name}
        existing = have.get(sid)
        if existing is not None and existing.get("name") == name:
            s.stats.unchanged += 1
            continue
        s.log(f"{'~' if existing else '+'} sponsor '{name}'")
        s.api.post("/api/sponsors", [body])
        if existing:
            s.stats.updated += 1
        else:
            s.stats.created += 1


def _users_wanted() -> dict[str, tuple[str, str]]:
    """user id -> (display name, sponsor id), for every user the seed keeps."""
    want = {ids.user_id(u): (ids.USERS[u], sponsor_id(k)) for u, k in USER_SPONSOR.items()}
    for t in TEAMS:
        for key, name in t.members:
            want[member_id(key)] = (name, sponsor_id(t.sponsor))
    return want


def find(s: AppSeed, path: str) -> Any:
    """GET, or None when the object doesn't exist (Gameboard's validators answer 400 or 404
    for an unknown id)."""
    try:
        return s.api.find(path)
    except HttpError as e:
        if e.status in (400, 404):
            return None
        raise


def users(s: AppSeed) -> None:
    for uid, (name, sponsor) in _users_wanted().items():
        have = find(s, f"/api/user/{uid}")
        if have is None:
            s.log(f"+ user {name}")
            s.api.post("/api/user", {"id": uid, "defaultName": name, "sponsorId": sponsor,
                                     "unsetDefaultSponsorFlag": True})
            s.stats.created += 1
            continue
        if have.get("sponsorId") == sponsor and not have.get("hasDefaultSponsor"):
            s.stats.unchanged += 1
            continue
        s.log(f"~ user {name}: sponsor")
        s.api.put("/api/user", {"id": uid, "sponsorId": sponsor})
        s.stats.updated += 1


# -- TopoMojo -------------------------------------------------------------------------------


def _topomojo(s: AppSeed) -> AppSeed:
    """An AppSeed for TopoMojo with the same stack and transport (its changes are logged
    under gameboard and counted here)."""
    from . import Session
    sess = Session(s.stack, s.api._transport, lambda m: None)
    t = sess.app("topomojo")
    t._log = lambda m: s.log("topomojo: " + m.split(": ", 1)[-1])
    return t


def _topo_find(t: AppSeed, path: str) -> Any:
    from . import topomojo
    return topomojo.find(t, path)


def _merge(s: AppSeed, t: AppSeed) -> None:
    s.stats.created += t.stats.created
    s.stats.updated += t.stats.updated
    s.stats.deleted += t.stats.deleted
    s.stats.unchanged += t.stats.unchanged
    t.stats.created = t.stats.updated = t.stats.deleted = t.stats.unchanged = 0


def topo_workspaces(s: AppSeed) -> None:
    from . import topomojo
    t = _topomojo(s)
    if _topo_find(t, f"/api/workspace/{ids.TOPOMOJO_WORKSPACE}") is None:
        s.log(f"TopoMojo has no '{HMI_NAME}' yet: running the TopoMojo seed first")
        topomojo.seed(t)
        _merge(s, t)
    for w in WORKSPACES:
        ws = _topo_find(t, f"/api/workspace/{w.id}")
        if ws is None:
            s.log(f"+ TopoMojo workspace '{w.name}' (imported)")
            _import(t, w)
            s.stats.created += 1
            ws = t.api.get(f"/api/workspace/{w.id}")
        t.ensure("workspace", f"'{w.name}'", workspace_body(w), existing=ws,
                 create="/api/workspace", update="/api/workspace/priv",
                 compare=["name", "description", "audience", "durationMinutes"])
        want = challenge_spec(w)
        have = t.api.get(f"/api/challenge/{w.id}") or {}
        if topomojo._normal(have) == topomojo._normal(want):
            t.stats.unchanged += 1
        else:
            s.log(f"~ TopoMojo challenge of '{w.name}'")
            t.api.put(f"/api/challenge/{w.id}", want)
            t.stats.updated += 1
    _merge(s, t)


def _import(t: AppSeed, w: Workspace) -> None:
    from . import topomojo
    ctype, body = topomojo.multipart("files", "_data.json", json.dumps(import_data(w)).encode(),
                                     "application/json")
    api = t.api
    url = api.url("/api/admin/upload")
    status, raw = api._transport("POST", url, {"Authorization": f"Bearer {api._token()}",
                                              "Content-Type": ctype, "Accept": "application/json"}, body)
    if status >= 400:
        raise HttpError("POST", url, status, raw)
    result = json.loads(raw) if raw.strip() else []
    if not any(str(r).startswith("Success") for r in result):
        raise SeedError(f"TopoMojo didn't import '{w.name}': {result}")


# -- the game -------------------------------------------------------------------------------


def find_game(s: AppSeed) -> dict[str, Any] | None:
    for g in s.api.get("/api/games?WantsAll=true&Take=500") or []:
        if g.get("name") == GAME_NAME:
            return g
    return None


def game_id(s: AppSeed) -> str:
    g = find_game(s)
    if g is None:
        raise SeedError(f"no game '{GAME_NAME}': run demo-videos seed --app gameboard")
    return g["id"]


def ensure_game(s: AppSeed) -> str:
    want = game_body()
    g = find_game(s)
    if g is None:
        s.log(f"+ game '{GAME_NAME}'")
        g = s.api.post("/api/game", want)
        s.stats.created += 1
        return g["id"]
    g = s.api.get(f"/api/game/{g['id']}")
    from .core import differences
    diff = differences(want, g, GAME_COMPARE) + [
        k for k in ("gameStart", "gameEnd", "registrationOpen", "registrationClose")
        if not _same_time(want[k], g.get(k))]
    if not diff:
        s.stats.unchanged += 1
        return g["id"]
    s.log(f"~ game '{GAME_NAME}': {', '.join(diff[:6])}")
    s.api.put("/api/game", {**g, **want, "id": g["id"]})
    s.stats.updated += 1
    return g["id"]


def _same_time(a: Any, b: Any) -> bool:
    from .core import _as_datetime
    da, db = _as_datetime(str(a or "")), _as_datetime(str(b or ""))
    return da is not None and db is not None and da == db


def game_specs(s: AppSeed, game: str) -> list[dict[str, Any]]:
    return s.api.get(f"/api/game/{game}/specs") or []


def specs(s: AppSeed, game: str) -> None:
    have = {x.get("externalId"): x for x in game_specs(s, game)}
    keep = []
    for spec in SPECS:
        existing = have.get(spec.external_id)
        body = spec_body(spec, game)
        if existing is not None:
            body["id"] = existing["id"]
        got = s.ensure("challenge", f"'{spec.name}'", body, existing=existing,
                       create="/api/challengespec", update="/api/challengespec",
                       compare=SPEC_COMPARE)
        keep.append((got or {}).get("id") or (existing or {}).get("id"))
    s.prune("challenge", have.values(), [k for k in keep if k], "/api/challengespec/{id}")


def spec_ids(s: AppSeed, game: str) -> dict[str, str]:
    """Spec key -> Gameboard spec id (the seeded specs and the extra one, if it's there)."""
    by_ext = {x.get("externalId"): x["id"] for x in game_specs(s, game)}
    out = {}
    for spec in (*SPECS, EXTRA):
        if spec.external_id in by_ext:
            out[spec.key] = by_ext[spec.external_id]
    return out


# -- players and teams ----------------------------------------------------------------------


def players(s: AppSeed, game: str) -> list[dict[str, Any]]:
    return s.api.get(f"/api/players?gid={game}&take=500") or []


def managers_last(ps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Players in an order Gameboard lets us unenroll them: a team's captain (role manager)
    can't leave while teammates remain."""
    return sorted(ps, key=lambda p: str(p.get("role") or "").lower() == "manager")


def _unenroll(s: AppSeed, p: dict[str, Any]) -> None:
    s.api.request("DELETE", f"/api/player/{p['id']}", missing_ok=True)


def scoreboard_scores(s: AppSeed, game: str) -> dict[str, float]:
    """Team id -> total score, from the game's scoreboard."""
    out: dict[str, float] = {}
    board = s.api.get(f"/api/game/{game}/scoreboard") or {}
    for row in board.get("teams") or []:
        score = row.get("score") or {}
        tid = row.get("id") or score.get("teamId")
        if tid:
            out[tid] = float(score.get("scoreOverall") or 0)
    return out


def _team_state(team: Team, ps: list[dict[str, Any]], scores: dict[str, float]) -> tuple[bool, list[dict]]:
    """Whether the team is as seeded, and its player records."""
    wanted = {member_id(k) for k, _ in team.members}
    mine = [p for p in ps if p.get("userId") in wanted]
    if len(mine) != len(team.members) or len({p.get("teamId") for p in mine}) != 1:
        return False, mine
    if any(p.get("approvedName") != team.name for p in mine):
        return False, mine
    tid = mine[0]["teamId"]
    if team.solves and abs(scores.get(tid, -1) - team.score()) > 0.5:
        return False, mine
    return True, mine


def teams(s: AppSeed, game: str) -> None:
    ps = players(s, game)
    scores = scoreboard_scores(s, game)
    keep_users = {member_id(k) for t in TEAMS for k, _ in t.members}
    for p in managers_last(ps):
        if p.get("userId") not in keep_users:
            _unenroll(s, p)
            s.log(f"- player {p.get('approvedName') or p.get('name') or p['id']} (not in the seed)")
            s.stats.deleted += 1
    ids_ = spec_ids(s, game)
    for team in TEAMS:
        ok, mine = _team_state(team, ps, scores)
        if ok:
            s.stats.unchanged += 1
            continue
        s.log(f"~ team '{team.name}': playing it again (score {team.score()})")
        for p in managers_last(mine):
            _unenroll(s, p)
        play_team(s, game, team, ids_)
        s.stats.updated += 1


def enroll_team(s: AppSeed, game: str, team: Team, *, approved: bool = True,
                members: int | None = None) -> dict[str, Any]:
    """Enroll the captain, name the team (approved, or pending if not `approved`), add the
    other members (the first `members` of them, captain included). Returns the captain's
    player record."""
    roster = team.members[:members] if members else team.members
    captain_key = roster[0][0]
    captain = s.api.post("/api/player", {"userId": member_id(captain_key), "gameId": game})
    names = {"name": team.name, "approvedName": team.name if approved else captain.get("approvedName")}
    s.api.put("/api/player", {"id": captain["id"], **names})
    for key, _ in roster[1:]:
        s.api.put(f"/api/team/{captain['teamId']}/players",
                  {"teamId": captain["teamId"], "userId": member_id(key)})
    for p in players(s, game):
        if p.get("teamId") == captain["teamId"] and p["id"] != captain["id"]:
            s.api.put("/api/player", {"id": p["id"], **names})
    return next(p for p in players(s, game) if p["id"] == captain["id"])


def play_team(s: AppSeed, game: str, team: Team, spec_ids_: dict[str, str] | None = None,
              start: bool = True, solve: bool = True, approved: bool = True,
              members: int | None = None) -> dict[str, Any]:
    captain = enroll_team(s, game, team, approved=approved, members=members)
    if not start:
        return captain
    s.api.put(f"/api/player/{captain['id']}/start")
    if not solve:
        return captain
    spec_ids_ = spec_ids_ or spec_ids(s, game)
    for spec_key, right in team.solves.items():
        solve_challenge(s, captain["teamId"], spec_ids_[spec_key], spec_key, right)
    return captain


def solve_challenge(s: AppSeed, team_id: str, spec: str, spec_key: str, right: tuple[int, ...]) -> None:
    """Launch the team's challenge (variant 1, so the answers are known), submit answers
    with only `right` correct, then stop its gamespace."""
    started = s.api.post("/api/challenge", {"challengeSpecId": spec, "teamId": team_id,
                                            "variantIndex": 1})
    ch = (started or {}).get("challenge") or started
    good = answers(spec_key)
    submitted = [{"answer": a if i in right else "unknown"} for i, a in enumerate(good)]
    for attempt in range(5):
        try:
            s.api.put("/api/challenge/grade", {"id": ch["id"], "sectionIndex": 0,
                                               "questions": submitted})
            break
        except HttpError as e:
            if attempt == 4 or e.status < 500:
                raise
            time.sleep(2)
    s.api.request("PUT", "/api/challenge/stop", {"id": ch["id"]}, missing_ok=True)


# -- scene helpers --------------------------------------------------------------------------


def remove_extra_spec(s: AppSeed) -> int:
    """Delete the challenge the admin adds on camera, if a take left it on the board."""
    game = game_id(s)
    n = 0
    for x in game_specs(s, game):
        if x.get("externalId") == EXTRA.external_id:
            s.api.request("DELETE", f"/api/challengespec/{x['id']}", missing_ok=True)
            n += 1
    return n


def add_extra_spec(s: AppSeed) -> None:
    """Put the extra challenge on the board, as the admin scene leaves it, at its own spot on
    the map (EXTRA's x, y and r). Added in the admin UI, as the game scene does, it gets
    Gameboard's default spot and size instead, which can land on another challenge's circle."""
    game = game_id(s)
    existing = next((x for x in game_specs(s, game) if x.get("externalId") == EXTRA.external_id), None)
    body = spec_body(EXTRA, game)
    if existing is not None:
        body = {**existing, **{k: body[k] for k in ("x", "y", "r")}}
    s.ensure("challenge", f"'{EXTRA.name}'", body, existing=existing,
             create="/api/challengespec", update="/api/challengespec", compare=["x", "y", "r"])


def unenroll(s: AppSeed, *users: str) -> int:
    """Unenroll seed users (default: the video team) from the game; their challenges are
    archived and their gamespaces end."""
    game = game_id(s)
    want = {member_id(u) for u in (users or [k for k, _ in VIDEO_TEAM.members])}
    n = 0
    for p in managers_last(players(s, game)):
        if p.get("userId") in want:
            _unenroll(s, p)
            n += 1
    return n


#: How far the video's team has got, scene by scene.
STAGES = ("none", "captain", "team", "started", "solved")


def video_team_stage(s: AppSeed, game: str) -> tuple[str, bool, list[dict[str, Any]]]:
    """(stage, name approved, player records) of the video's team as it is now. "other"
    when it matches no stage (a take stopped halfway)."""
    users = [member_id(k) for k, _ in VIDEO_TEAM.members]
    ps = [p for p in players(s, game) if p.get("userId") in users]
    captain = next((p for p in ps if p.get("userId") == users[0]), None)
    if not ps:
        return "none", False, ps
    if captain is None or len({p.get("teamId") for p in ps}) != 1 \
            or any(p.get("name") != VIDEO_TEAM.name for p in ps):
        return "other", False, ps
    approved = all(p.get("approvedName") == VIDEO_TEAM.name for p in ps)
    if len(ps) == 1:
        return ("captain" if not _started(captain) else "other"), approved, ps
    if not _started(captain):
        return "team", approved, ps
    score = scoreboard_scores(s, game).get(captain["teamId"], 0)
    if abs(score - VIDEO_TEAM.score()) < 0.5:
        return "solved", approved, ps
    return ("started" if score == 0 else "other"), approved, ps


def _started(p: dict[str, Any]) -> bool:
    b = str(p.get("sessionBegin") or "")
    return bool(b) and not b.startswith("0001")


def ensure_video_team(s: AppSeed, stage: str, *, approved: bool = False) -> dict[str, Any] | None:
    """Put the video's team ("SOC Day Shift": soc-1 captain, soc-2) at `stage` (`STAGES`):
    not enrolled, the captain alone with the team named, both players, the session started,
    or the HMI challenge solved. The name is pending unless `approved`. Rebuilt from scratch
    unless it's already exactly that. Returns the captain's player record (None for
    "none")."""
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage!r}")
    game = game_id(s)
    have, have_approved, ps = video_team_stage(s, game)
    if have == stage and (stage == "none" or have_approved == approved):
        return next((p for p in ps if p.get("userId") == member_id("soc-1")), None)
    for p in managers_last(ps):
        _unenroll(s, p)
    if stage == "none":
        return None
    n = STAGES.index(stage)
    return play_team(s, game, VIDEO_TEAM, start=n >= 3, solve=n >= 4, approved=approved,
                     members=1 if stage == "captain" else None)


def invite_code(s: AppSeed, captain: dict[str, Any]) -> str:
    """A fresh team-up code for the captain's team (it invalidates earlier codes)."""
    got = s.api.post(f"/api/player/{captain['id']}/invite") or {}
    return got["code"]


def approve_names(s: AppSeed) -> int:
    """Approve every pending team name in the game (what the admin does on camera)."""
    game = game_id(s)
    n = 0
    for p in players(s, game):
        if p.get("name") and p.get("name") != p.get("approvedName"):
            s.api.put("/api/player", {"id": p["id"], "name": p["name"], "approvedName": p["name"]})
            n += 1
    return n
