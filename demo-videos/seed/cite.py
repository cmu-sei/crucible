"""CITE: the Brightwater evaluation, its scoring model, moves, teams, actions and duties, and
the other teams' and the official scores.

What it creates (docs/scenario.md, docs/storyboards/cite.md):

- the evaluation "Brightwater Ransomware Exercise" (ids.CITE_EVALUATION), at **move 1** of
  moves 1-3 (detection, containment, recovery), with a situation for each move and the
  Advance button on;
- its scoring model "Brightwater incident impact": four categories (functional impact,
  information impact, safety impact, recoverability), four options each worth 0, 8, 16 or 25
  points, so a move's score runs from 0 to 100, and four severity levels for the score
  summary;
- the teams SOC, Plant OT and Incident Command (team type "Response team", which shows its
  group average), two participants each (the first a Submitter, the second a Contributor),
  and Exercise Control (team type "Exercise control"), where the facilitator is the
  Official Scorer;
- per team and move, the team's actions (a checklist) and duties (who does what);
- move 1 scores: Plant OT and Incident Command have scored and submitted, and the facilitator
  has scored the official assessment, so the group average and the official score mean
  something. SOC's move 1 is empty and open: the video scores and submits it on camera.
- planner gets CITE's "Content Developer" system role (the admin pages); facilitator is
  an evaluation Facilitator (observes every team and advances the move).

CITE copies a scoring model into every evaluation it creates, with new ids. So the seed
creates a template with the fixed id `TEMPLATE_ID`, creates the evaluation from it and
deletes the template; afterwards it checks the evaluation's own copy, matched by
description. The copy can't take new categories once submissions exist (CITE builds each
submission's categories when the submission is created), so when its structure differs
from the seed, the seed rebuilds the whole evaluation. Submission ids are CITE's too: they
are matched by (team, user, move).

Scores are given the way people give them: through each team member's own token (CITE lets
only a team's members score and submit for it, even for an administrator), with the
passwords from the stack config.

`reset()` deletes the evaluation (CITE cascades to its teams, moves, memberships,
submissions, actions and duties) and its scoring model.

Helpers for scene setup (see seed/README.md): `set_move()`, `set_team_score()`,
`reset_actions()`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from . import ids
from .core import AppSeed, Api, SeedError, Tokens

CLIENT = "cite.ui"
SCOPE = "openid cite"

EVALUATION_ID = ids.CITE_EVALUATION
EVALUATION_NAME = "Brightwater Ransomware Exercise"
TEMPLATE_ID = ids.seed_id("cite", "scoring-model", "brightwater-template")
MODEL_NAME = "Brightwater incident impact"
#: Where the evaluation starts; the video advances it to move 2.
START_MOVE = 1

# CITE's built-in role ids (Cite.Api.Data: TeamRoleDefaults, EvaluationRole, SystemRole)
TEAM_SUBMITTER = "1cfce79f-f344-4cb1-b33a-55de8dc1ccb3"
TEAM_CONTRIBUTOR = "c442cf49-e26e-45c5-be7c-00e710d2e055"
TEAM_OFFICIAL_SCORER = "1a88f86f-8e34-4bc2-b5b3-7777f70059f1"
EVAL_FACILITATOR = "7c366199-f795-4a04-b360-e8705e77a053"
SYSTEM_CONTENT_DEVELOPER = "d80b73c3-95d7-4468-8650-c62bbd082507"

SOC, OT, IC, EXCON = "soc", "plant-ot", "incident-command", "exercise-control"
RESPONSE_TEAMS = (SOC, OT, IC)

# -- the scoring model --------------------------------------------------------------------


@dataclass(frozen=True)
class Category:
    key: str
    name: str
    options: tuple[str, str, str, str]   # worth 0, 8, 16 and 25 points


VALUES = (0, 8, 16, 25)

CATEGORIES: tuple[Category, ...] = (
    Category("functional", "Functional impact", (
        "No effect on operations",
        "Some business services slowed",
        "A plant system is degraded",
        "A production line has stopped",
    )),
    Category("information", "Information impact", (
        "No data affected",
        "Business data exposed",
        "Engineering files encrypted",
        "Control or safety data lost",
    )),
    Category("safety", "Safety impact", (
        "No safety concern",
        "Equipment at risk",
        "Operators working without HMIs",
        "Risk to people on the floor",
    )),
    Category("recoverability", "Recoverability", (
        "Restored with our own staff",
        "Needs outside help",
        "Restore time unknown",
        "Can't be restored from backups",
    )),
)

#: Severity levels for the score summary: (name, minimum score, color, description).
SEVERITY_LEVELS = (
    ("Low", 0, "#3d7d46", "Little effect on the mill"),
    ("Medium", 30, "#c99a06", "Business or plant services degraded"),
    ("High", 55, "#d0650f", "A line or critical data lost"),
    ("Severe", 80, "#c41230", "A threat to safety or the mill itself"),
)

MODEL_SETTINGS: dict[str, Any] = {
    "calculationEquation": "{sum}",
    "status": "Active",
    "hideScoresOnScoreSheet": False,
    "displayCommentTextBoxes": False,
    "displayScoringModelByMoveNumber": False,
    "showPastSituationDescriptions": True,
    "useSubmit": True,
    "useUserScore": False,
    "useTeamScore": True,
    "useTeamAverageScore": False,
    "useTypeAverageScore": True,
    "useOfficialScore": True,
    "rightSideDisplay": "ScoreSummary",
    "rightSideHtmlBlock": None,
    "rightSideEmbeddedUrl": None,
}

# -- moves, teams, actions, duties ----------------------------------------------------------

#: move number -> (description, situation time, situation description)
MOVES: dict[int, tuple[str, str, str]] = {
    1: ("Detection", "2026-11-17T08:40:00Z",
        "The SOC sees a suspicious sign-in from office workstation OFF-WS-12 after a phishing "
        "email. Overnight, engineering workstations ENG-WS-03 and ENG-WS-04 stopped "
        "responding."),
    2: ("Containment", "2026-11-17T11:15:00Z",
        "The ransomware has reached the OT network. The hot strip mill's HMI screens are going "
        "dark, and operators have moved the line to manual control."),
    3: ("Recovery", "2026-11-17T15:30:00Z",
        "The hot strip mill is down and a local reporter is asking questions. Leadership must "
        "decide when to restart the line and what to say in public."),
}

EVALUATION_SITUATION = MOVES[START_MOVE][2]

TEAM_TYPES: dict[str, tuple[str, bool, bool]] = {
    # key: (name, showTeamTypeAverage, isOfficialScoreContributor)
    "response": ("Response team", True, False),
    "control": ("Exercise control", False, False),
}

#: key -> (name, short name, team type, {user: team role})
TEAMS: dict[str, tuple[str, str, str, dict[str, str]]] = {
    SOC: ("SOC", "SOC", "response", {"soc-1": TEAM_SUBMITTER, "soc-2": TEAM_CONTRIBUTOR}),
    OT: ("Plant OT", "OT", "response", {"ot-1": TEAM_SUBMITTER, "ot-2": TEAM_CONTRIBUTOR}),
    IC: ("Incident Command", "IC", "response", {"ic-1": TEAM_SUBMITTER, "ic-2": TEAM_CONTRIBUTOR}),
    EXCON: ("Exercise Control", "EXCON", "control", {"facilitator": TEAM_OFFICIAL_SCORER}),
}

#: (team, move) -> the team's actions for that move, in order
ACTIONS: dict[tuple[str, int], tuple[str, ...]] = {
    (SOC, 1): (
        "Pull sign-in logs for OFF-WS-12",
        "Quarantine the phishing email on MAIL-01",
        "Check ENG-WS-03 and ENG-WS-04 for the same malware",
        "Brief Incident Command on what's confirmed",
    ),
    (SOC, 2): (
        "Isolate the engineering workstations",
        "Share indicators with Plant OT",
        "Preserve disk images of infected hosts",
    ),
    (SOC, 3): (
        "Confirm backups are clean before restore",
        "Reset passwords for affected accounts",
    ),
    (OT, 1): (
        "Confirm HMI and historian status with the control room",
        "Check HIST-01 for unusual sign-ins",
        "Review remote access into the OT network",
    ),
    (OT, 2): (
        "Move the hot strip mill to manual control",
        "Disconnect BF-HMI-01 and HSM-HMI-02 from the network",
        "Stop the historian service on HIST-01",
    ),
    (OT, 3): (
        "Rebuild the HMIs from known-good images",
        "Test the line before restart",
    ),
    (IC, 1): (
        "Open an incident bridge",
        "Notify plant leadership",
        "Decide who speaks for the mill",
    ),
    (IC, 2): (
        "Decide whether to stop the line",
        "Prepare a holding statement for the press",
    ),
    (IC, 3): (
        "Approve the restart plan",
        "Brief employees and the public",
    ),
}

#: team -> [(duty key, duty name, [users])]
DUTIES: dict[str, tuple[tuple[str, str, tuple[str, ...]], ...]] = {
    SOC: (("lead", "Lead analyst", ("soc-1",)),
          ("scribe", "Scribe", ("soc-2",)),
          ("liaison", "Liaison to Incident Command", ("soc-1",))),
    OT: (("lead", "Control systems lead", ("ot-1",)),
         ("floor", "Control room contact", ("ot-2",))),
    IC: (("commander", "Incident commander", ("ic-1",)),
         ("comms", "Public information officer", ("ic-2",))),
}

# -- scores ---------------------------------------------------------------------------------

#: (team or "official", move) -> chosen option index (0-3) per category key. Teams not listed
#: here, and SOC's move 1 (scored on camera), start empty. Each listed submission is Complete.
SCORES: dict[tuple[str, int], dict[str, int]] = {
    (OT, 1): {"functional": 1, "information": 2, "safety": 0, "recoverability": 1},       # 32
    (IC, 1): {"functional": 1, "information": 1, "safety": 0, "recoverability": 1},       # 24
    ("official", 1): {"functional": 2, "information": 2, "safety": 0, "recoverability": 2},  # 48
}

#: What SOC picks on camera for move 1, and what scene setups use when they need SOC's move 1
#: already submitted: 8 + 16 + 0 + 16 = 40.
SOC_MOVE1: dict[str, int] = {"functional": 1, "information": 2, "safety": 0, "recoverability": 2}

#: Who gives each score (a team's Submitter; the official score's Official Scorer).
SCORER = {SOC: "soc-1", OT: "ot-1", IC: "ic-1", "official": "facilitator"}

#: Planner and facilitator rights (admin is CITE's Administrator already).
SYSTEM_ROLES = {"planner": SYSTEM_CONTENT_DEVELOPER}
EVALUATION_MEMBERS = {"facilitator": EVAL_FACILITATOR}


def team_id(key: str) -> str:
    return ids.seed_id("cite", "team", key)


def team_type_id(key: str) -> str:
    return ids.seed_id("cite", "team-type", key)


def move_id(n: int) -> str:
    return ids.seed_id("cite", "move", str(n))


def action_id(team: str, move: int, n: int) -> str:
    return ids.seed_id("cite", "action", team, str(move), str(n))


def duty_id(team: str, key: str) -> str:
    return ids.seed_id("cite", "duty", team, key)


def score_of(choices: dict[str, int]) -> int:
    return sum(VALUES[i] for i in choices.values())


# -- the seed ---------------------------------------------------------------------------------


def seed(s: AppSeed) -> None:
    users(s)
    team_types(s)
    model = _evaluation(s)
    _model_settings(s, model)
    _teams(s)
    _moves(s)
    _actions(s)
    _duties(s)
    _evaluation_settings(s)
    _scores(s)


def reset(s: AppSeed) -> None:
    ev = s.api.find(f"/api/evaluations/{EVALUATION_ID}")
    s.delete("evaluation", repr(EVALUATION_NAME), f"/api/evaluations/{EVALUATION_ID}")
    if ev and ev.get("scoringModelId"):
        s.delete("scoring model", repr(MODEL_NAME), f"/api/scoringModels/{ev['scoringModelId']}")
    s.delete("scoring model template", repr(MODEL_NAME), f"/api/scoringModels/{TEMPLATE_ID}")


def users(s: AppSeed) -> None:
    for username, name in ids.USERS.items():
        uid = ids.user_id(username)
        body = {"id": uid, "name": name, "roleId": SYSTEM_ROLES.get(username)}
        compare = ["name", "roleId"] if username != "admin" else ["name"]
        if username == "admin":
            body.pop("roleId")
        s.ensure_by_id("user", username, body, path=f"/api/users/{uid}", create="/api/users",
                       compare=compare)


def team_types(s: AppSeed) -> None:
    have = {t["id"]: t for t in s.api.get("/api/teamTypes") or []}
    for key, (name, show_avg, official) in TEAM_TYPES.items():
        tid = team_type_id(key)
        s.ensure("team type", repr(name),
                 {"id": tid, "name": name, "showTeamTypeAverage": show_avg,
                  "isOfficialScoreContributor": official},
                 existing=have.get(tid), create="/api/teamTypes", update=f"/api/teamTypes/{tid}")


def template_body() -> dict[str, Any]:
    """The scoring model as CITE's create request takes it (categories and options inline)."""
    return {
        "id": TEMPLATE_ID, "description": MODEL_NAME, **MODEL_SETTINGS,
        "severityLevels": [{"name": n, "minimumScore": m, "color": c, "description": d}
                           for n, m, c, d in SEVERITY_LEVELS],
        "scoringCategories": [
            {"displayOrder": i + 1, "description": c.name, "calculationEquation": "{sum}",
             "isModifierRequired": False, "scoringWeight": 1, "moveNumberFirstDisplay": 1,
             "moveNumberLastDisplay": max(MOVES), "scoringOptionSelection": "Single",
             "scoringOptions": [{"displayOrder": j + 1, "description": o, "isModifier": False,
                                 "value": VALUES[j]} for j, o in enumerate(c.options)]}
            for i, c in enumerate(CATEGORIES)],
    }


def structure(categories: Iterable[dict[str, Any]]) -> list[tuple]:
    """The parts of a scoring model's categories that submissions depend on, comparable
    between the seed's template and CITE's answer."""
    out = []
    for c in sorted(categories, key=lambda c: c.get("displayOrder", 0)):
        opts = tuple((o.get("displayOrder"), o.get("description"), float(o.get("value", 0)),
                      bool(o.get("isModifier")))
                     for o in sorted(c.get("scoringOptions") or [], key=lambda o: o.get("displayOrder", 0)))
        out.append((c.get("displayOrder"), c.get("description"), c.get("calculationEquation"),
                    float(c.get("scoringWeight", 0)), str(c.get("scoringOptionSelection")).lower(),
                    c.get("moveNumberFirstDisplay"), c.get("moveNumberLastDisplay"), opts))
    return out


def _evaluation(s: AppSeed) -> dict[str, Any]:
    """The evaluation and its scoring model copy; rebuilds both if the copy's structure is
    not the seed's. Returns the copy."""
    want = structure(template_body()["scoringCategories"])
    ev = s.api.find(f"/api/evaluations/{EVALUATION_ID}")
    if ev:
        model = s.api.find(f"/api/scoringModels/{ev['scoringModelId']}")
        if model and structure(model.get("scoringCategories") or []) == want:
            s.stats.unchanged += 1
            return model
        s.log("~ evaluation: its scoring model differs from the seed; rebuilding the evaluation")
        reset(s)
    # the template (fixed id), the evaluation made from it, then the template goes again
    s.api.request("DELETE", f"/api/scoringModels/{TEMPLATE_ID}", missing_ok=True)
    s.api.post("/api/scoringModels", template_body())
    s.log(f"+ evaluation {EVALUATION_NAME!r}")
    s.stats.created += 1
    ev = s.api.post("/api/evaluations", _evaluation_body())
    s.api.delete(f"/api/scoringModels/{TEMPLATE_ID}")
    # CITE starts every evaluation with a "Default Move" 0 (and its official submission)
    for m in s.api.get(f"/api/evaluations/{EVALUATION_ID}/moves") or []:
        if m["moveNumber"] not in MOVES:
            s.api.delete(f"/api/moves/{m['id']}")
    for sub in s.api.get(f"/api/evaluations/{EVALUATION_ID}/submissions") or []:
        if sub["moveNumber"] not in MOVES:
            s.api.delete(f"/api/submissions/{sub['id']}")
    return s.api.get(f"/api/scoringModels/{ev['scoringModelId']}")


def _evaluation_body(move: int = START_MOVE) -> dict[str, Any]:
    return {"id": EVALUATION_ID, "description": EVALUATION_NAME, "status": "Active",
            "currentMoveNumber": move, "situationTime": MOVES[move][1],
            "situationDescription": MOVES[move][2], "scoringModelId": TEMPLATE_ID,
            "galleryExhibitId": None, "showAdvanceButton": True, "hideNamesFromObservers": False}


def _evaluation_settings(s: AppSeed, move: int = START_MOVE) -> None:
    body = _evaluation_body(move)
    body.pop("scoringModelId")
    s.ensure_by_id("evaluation", repr(EVALUATION_NAME), body, path=f"/api/evaluations/{EVALUATION_ID}",
                   create="/api/evaluations",
                   compare=["description", "status", "currentMoveNumber", "situationTime",
                            "situationDescription", "galleryExhibitId", "showAdvanceButton"])
    members = s.api.get(f"/api/evaluations/{EVALUATION_ID}/memberships") or []
    for user, role in EVALUATION_MEMBERS.items():
        uid = ids.user_id(user)
        have = next((m for m in members if str(m.get("userId")).lower() == uid), None)
        s.ensure("evaluation membership", user,
                 {"evaluationId": EVALUATION_ID, "userId": uid, "roleId": role}, existing=have,
                 create=f"/api/evaluations/{EVALUATION_ID}/memberships",
                 update=f"/api/evaluations/memberships/{have['id']}" if have else None,
                 compare=["roleId"])


def _model_settings(s: AppSeed, model: dict[str, Any]) -> None:
    body = {"id": model["id"], "evaluationId": EVALUATION_ID, "description": MODEL_NAME,
            **MODEL_SETTINGS,
            "severityLevels": [{"name": n, "minimumScore": m, "color": c, "description": d}
                               for n, m, c, d in SEVERITY_LEVELS]}
    s.ensure("scoring model", repr(MODEL_NAME), body, existing=model, create="/api/scoringModels",
             update=f"/api/scoringModels/{model['id']}")


def _teams(s: AppSeed) -> None:
    have = {t["id"]: t for t in s.api.get(f"/api/evaluations/{EVALUATION_ID}/teams") or []}
    for key, (name, short, ttype, _members) in TEAMS.items():
        tid = team_id(key)
        s.ensure("team", repr(name),
                 {"id": tid, "name": name, "shortName": short, "evaluationId": EVALUATION_ID,
                  "teamTypeId": team_type_id(ttype), "hideScoresheet": False},
                 existing=have.get(tid), create="/api/teams", update=f"/api/teams/{tid}",
                 compare=["name", "shortName", "teamTypeId", "hideScoresheet"])
    s.prune("team", have.values(), [team_id(k) for k in TEAMS], "/api/teams/{id}")
    for key, (name, _short, _type, members) in TEAMS.items():
        tid = team_id(key)
        have_m = {str(m.get("userId")).lower(): m for m in s.api.get(f"/api/teams/{tid}/memberships") or []}
        for user, role in members.items():
            uid = ids.user_id(user)
            m = have_m.get(uid)
            s.ensure("team membership", f"{user} on {name}",
                     {"teamId": tid, "userId": uid, "roleId": role}, existing=m,
                     create=f"/api/teams/{tid}/memberships",
                     update=f"/api/Teams/Memberships/{m['id']}" if m else None, compare=["roleId"])
        want = {ids.user_id(u) for u in members}
        s.prune("team membership", [m for u, m in have_m.items() if u not in want], [],
                "/api/teams/memberships/{id}", label=lambda m, n=name: f"{m.get('userId')} on {n}")


def _moves(s: AppSeed) -> None:
    have = {m["id"]: m for m in s.api.get(f"/api/evaluations/{EVALUATION_ID}/moves") or []}
    for n, (desc, when, situation) in MOVES.items():
        mid = move_id(n)
        s.ensure("move", f"{n} {desc!r}",
                 {"id": mid, "evaluationId": EVALUATION_ID, "moveNumber": n, "description": desc,
                  "situationTime": when, "situationDescription": situation},
                 existing=have.get(mid), create="/api/moves", update=f"/api/moves/{mid}")
    s.prune("move", have.values(), [move_id(n) for n in MOVES], "/api/moves/{id}",
            label=lambda m: f"{m.get('moveNumber')} {m.get('description')!r}")


def action_body(team: str, move: int, n: int, text: str, checked: bool = False) -> dict[str, Any]:
    return {"id": action_id(team, move, n), "evaluationId": EVALUATION_ID, "teamId": team_id(team),
            "moveNumber": move, "injectNumber": 0, "actionNumber": n, "description": text,
            "isChecked": checked}


def _actions(s: AppSeed) -> None:
    have = {a["id"]: a for a in s.api.get(f"/api/evaluations/{EVALUATION_ID}/actions") or []}
    keep = []
    for (team, move), texts in ACTIONS.items():
        for n, text in enumerate(texts, start=1):
            body = action_body(team, move, n, text)
            keep.append(body["id"])
            _ensure_action(s, body, have.get(body["id"]))
    s.prune("action", have.values(), keep, "/api/actions/{id}", label="description")


def _ensure_action(s: AppSeed, body: dict[str, Any], existing: dict[str, Any] | None) -> None:
    aid = body["id"]
    s.ensure("action", repr(body["description"]), {k: v for k, v in body.items() if k != "isChecked"},
             existing=existing, create="/api/actions", update=f"/api/actions/{aid}",
             compare=["teamId", "moveNumber", "injectNumber", "actionNumber", "description"])
    if existing is not None and bool(existing.get("isChecked")) != body["isChecked"]:
        s.log(f"~ action {body['description']!r}: isChecked -> {body['isChecked']}")
        s.api.put(f"/api/actions/{aid}/{'check' if body['isChecked'] else 'uncheck'}")
        s.stats.updated += 1


def _duties(s: AppSeed) -> None:
    have = {d["id"]: d for d in s.api.get(f"/api/evaluations/{EVALUATION_ID}/duties") or []}
    keep = []
    for team, duties in DUTIES.items():
        for key, name, people in duties:
            did = duty_id(team, key)
            keep.append(did)
            s.ensure("duty", f"{name!r} ({team})",
                     {"id": did, "evaluationId": EVALUATION_ID, "teamId": team_id(team), "name": name},
                     existing=have.get(did), create="/api/duties", update=f"/api/duties/{did}",
                     compare=["teamId", "name"])
            now = {str(u.get("id")).lower() for u in (have.get(did) or {}).get("users") or []}
            want = {ids.user_id(u) for u in people}
            for uid in sorted(want - now):
                s.log(f"+ {name} ({team}): {uid}")
                s.api.put(f"/api/duties/{did}/users/{uid}/add")
                s.stats.created += 1
            for uid in sorted(now - want):
                s.log(f"- {name} ({team}): {uid}")
                s.api.put(f"/api/duties/{did}/users/{uid}/remove")
                s.stats.deleted += 1
    s.prune("duty", have.values(), keep, "/api/duties/{id}")


# -- submissions ------------------------------------------------------------------------------


@dataclass
class Scorer:
    """Signed in as one seed user, for scoring and submitting as that user."""

    api: Api
    user: str
    model: dict[str, Any] = field(default_factory=dict)


def _as_user(s: AppSeed, user: str) -> Api:
    """The CITE API with `user`'s token (CITE lets only a team's members score for it). Uses
    the transport of the admin session (`s.api`)."""
    if s.stack is None:
        raise SeedError("scoring needs the stack config (passwords)")
    from . import client_scope
    client, scope = client_scope(s.stack, "cite")
    transport = s.api._transport  # noqa: SLF001 - the same HTTP layer, another user
    tokens = Tokens(s.stack, transport, user)
    return Api(s.api.base_url, lambda: tokens.get(client, scope), transport)


def _option_ids(model: dict[str, Any]) -> dict[tuple[str, int], str]:
    """(category key, option index) -> scoring option id in the evaluation's model."""
    by_name = {c.name: c for c in CATEGORIES}
    out = {}
    for cat in model.get("scoringCategories") or []:
        c = by_name.get(cat.get("description"))
        if c is None:
            continue
        for opt in cat.get("scoringOptions") or []:
            if opt.get("description") in c.options:
                out[(c.key, c.options.index(opt["description"]))] = opt["id"]
    return out


def submissions(s: AppSeed) -> list[dict[str, Any]]:
    return s.api.get(f"/api/evaluations/{EVALUATION_ID}/submissions") or []


def find_submission(subs: list[dict[str, Any]], who: str, move: int) -> dict[str, Any] | None:
    """The team submission of `who` (a team key) or the official one ("official")."""
    tid = None if who == "official" else team_id(who)
    for sub in subs:
        if sub.get("userId") is None and sub.get("moveNumber") == move and \
                (str(sub.get("teamId")).lower() if sub.get("teamId") else None) == tid and \
                not sub.get("scoreIsAnAverage"):
            return sub
    return None


def _selected(sub: dict[str, Any], options: dict[tuple[str, int], str]) -> dict[str, str]:
    """Scoring option ids selected in a submission -> their submission option ids."""
    out = {}
    for cat in sub.get("submissionCategories") or []:
        for o in cat.get("submissionOptions") or []:
            if o.get("isSelected"):
                out[str(o["scoringOptionId"]).lower()] = o["id"]
    return out


def set_score(s: AppSeed, who: str, move: int, choices: dict[str, int] | None, complete: bool,
              *, model: dict[str, Any] | None = None, subs: list[dict[str, Any]] | None = None) -> bool:
    """Make one team's (or the official) submission for `move` have exactly `choices`
    selected (None: nothing) and be Complete or Active. Scores as the team's scorer.
    Returns whether anything changed."""
    model = model or s.api.get(f"/api/scoringModels/{s.api.get(f'/api/evaluations/{EVALUATION_ID}')['scoringModelId']}")
    sub = find_submission(subs if subs is not None else submissions(s), who, move)
    if sub is None:
        raise SeedError(f"no submission for {who} in move {move}")
    options = _option_ids(model)
    want = {options[(k, i)].lower() for k, i in (choices or {}).items()}
    have = _selected(sub, options)
    status = "Complete" if complete else "Active"
    if set(have) == want and str(sub.get("status")).lower() == status.lower():
        s.stats.unchanged += 1
        return False
    api = _as_user(s, SCORER[who])
    label = f"{who} move {move}"
    if set(have) != want:
        if str(sub.get("status")).lower() == "complete":
            api.put(f"/api/submissions/{sub['id']}", {"status": "Active"})
        if have:
            api.put(f"/api/submissions/{sub['id']}/clear")
        # submission option ids for the wanted scoring options
        so_ids = {str(o["scoringOptionId"]).lower(): o["id"]
                  for cat in sub.get("submissionCategories") or [] for o in cat.get("submissionOptions") or []}
        for opt in sorted(want):
            api.put(f"/api/submissionOptions/{so_ids[opt]}/select")
        s.log(f"~ submission {label}: score {score_of(choices or {})}")
    api.put(f"/api/submissions/{sub['id']}", {"status": status})
    if str(sub.get("status")).lower() != status.lower():
        s.log(f"~ submission {label}: status -> {status}")
    s.stats.updated += 1
    return True


def _scores(s: AppSeed) -> None:
    model = s.api.get(f"/api/scoringModels/{s.api.get(f'/api/evaluations/{EVALUATION_ID}')['scoringModelId']}")
    subs = submissions(s)   # CITE lists the moves up to the current one (START_MOVE)
    for move in range(1, START_MOVE + 1):
        for who in (*RESPONSE_TEAMS, "official"):
            choices = SCORES.get((who, move))
            set_score(s, who, move, choices, complete=choices is not None, model=model, subs=subs)


# -- scene helpers ------------------------------------------------------------------------------


def set_move(s: AppSeed, move: int = START_MOVE) -> None:
    """Put the evaluation at `move` (the seed's start: move 1)."""
    s.api.put(f"/api/evaluations/{EVALUATION_ID}/move/{move}")


def set_team_score(s: AppSeed, scored: bool, team: str = SOC, move: int = START_MOVE) -> None:
    """SOC's move 1 as the video needs it: empty and open (`scored=False`, the seed's state)
    or scored as SOC_MOVE1 and submitted (`scored=True`)."""
    set_score(s, team, move, SOC_MOVE1 if scored else None, complete=scored)


def reset_actions(s: AppSeed, team: str = SOC) -> None:
    """Uncheck a team's actions (the video checks some on camera)."""
    have = {a["id"]: a for a in s.api.get(f"/api/evaluations/{EVALUATION_ID}/teams/{team_id(team)}/actions") or []}
    for (t, move), texts in ACTIONS.items():
        if t != team:
            continue
        for n, text in enumerate(texts, start=1):
            body = action_body(t, move, n, text)
            _ensure_action(s, body, have.get(body["id"]))
