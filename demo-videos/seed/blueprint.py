"""Blueprint: the MSEL "Brightwater Ransomware" (docs/scenario.md, docs/storyboards/blueprint.md).

A MSEL (master scenario events list) is the exercise plan: its teams, the outside
organizations injects come from, the people writing it, the moves, and the injects (scenario
events) on a timeline. What this module creates, all with fixed ids:

- Blueprint users for every seed user; planner gets Blueprint's "Content Developer" role;
- the MSEL "Brightwater Ransomware" (`MSEL_ID`), status Approved, starting `START` and
  running 8 hours, with Player, Gallery and CITE turned on for the push (Steamfitter and
  Caster off);
- the contributors: the unit "ARCRT Exercise Cell" (planner and facilitator) on the MSEL,
  with their MSEL roles: planner Owner (which can do everything); facilitator Editor and Move
  Editor (and, for a push, CITE Facilitator and Gallery Observer);
- teams SOC, Plant OT, Incident Command (CITE team type "Response team") and Exercise
  Control (CITE "Exercise control"), with their members;
- outside organizations that injects come from (a local paper, the HMI vendor, the mill's
  head office, its insurer);
- moves 0 (briefing) to 3 (detection, containment, recovery) with their situations;
- data fields: Blueprint's Gallery article fields (as in its "Crucible MSEL" template), plus
  "Delivery Method" (Gallery, Email, Phone call, In person);
- three Gallery cards and the MSEL's own CITE scoring model ("Brightwater Ransomware
  impact", the same four categories as the CITE video's model);
- the Player tabs a pushed view gets (Gallery and CITE, as URL templates Blueprint fills
  in);
- ten injects across moves 1-3; four go to Gallery as articles.

**The push.** Pushing creates objects in Player, Gallery and CITE that are named after the
MSEL ("Brightwater Ransomware") and whose teams have this module's team ids, so it never
touches the objects the other videos seed ("Brightwater Ransomware Exercise", "Brightwater
Steel Works ransomware"). Every seed run, and `pull()` in a scene's setup, removes a push:
Blueprint's own "Remove Integrations", then anything still named `MSEL_NAME` in those apps.

`reset()` removes a push and deletes the MSEL (Blueprint cascades to everything in it).
"""

from __future__ import annotations

import time
from typing import Any

from . import ids
from .core import AppSeed, Api, SeedError, Tokens

CLIENT = "blueprint.ui"
SCOPE = "openid blueprint"

MSEL_ID = ids.seed_id("blueprint", "msel", "brightwater")
MSEL_NAME = "Brightwater Ransomware"
MSEL_DESCRIPTION = ("A one-day exercise for the Allegheny Regional Cyber Response Team: ransomware at "
                    "Brightwater Steel Works, from the first phishing email to restarting the line.")
#: The exercise day (in the future, so pushing doesn't move the start time to "now").
START = "2027-03-16T08:00:00Z"
START_EPOCH = 1805184000  # START as a Unix time (a unit test checks it)
DURATION_S = 8 * 3600

# Blueprint's built-in system role ids (Blueprint.Api.Data SystemRoleDefaults)
ROLE_CONTENT_DEVELOPER = "d80b73c3-95d7-4468-8650-c62bbd082507"
SYSTEM_ROLES = {"planner": ROLE_CONTENT_DEVELOPER}

#: username -> (MSEL roles, CITE evaluation role, Gallery exhibit role)
COLLABORATORS: dict[str, tuple[tuple[str, ...], str | None, str | None]] = {
    "planner": (("Owner",), None, None),
    "facilitator": (("Editor", "MoveEditor"), "Facilitator", "Observer"),
}

#: The contributors' unit (Blueprint units are system-wide groups of people; the MSEL's
#: Contributors tab lists the units on it, with each member's MSEL roles).
UNIT_ID = ids.seed_id("blueprint", "unit", "exercise-cell")
UNIT = ("ARCRT Exercise Cell", "ARCRT", "The exercise planners and facilitators", ["planner", "facilitator"])

EXCON = "exercise-control"
#: key -> (name, short name, CITE team type, members)
TEAMS: dict[str, tuple[str, str, str, list[str]]] = {
    **{k: (name, short, ids.CITE_TEAM_TYPE_RESPONSE, members) for k, (name, short, members) in ids.TEAMS.items()},
    EXCON: ("Exercise Control", "EXCON", ids.CITE_TEAM_TYPE_CONTROL, ["facilitator"]),
}

#: key -> (name, short name, summary)
ORGANIZATIONS: dict[str, tuple[str, str, str]] = {
    "head-office": ("Brightwater Head Office", "BSW-HQ", "The mill's leadership and corporate communications"),
    "hmi-vendor": ("Furnace Hill Automation", "FHA", "Supplier and support for the mill's HMIs"),
    "newspaper": ("Riverbend Daily News", "RDN", "The local paper covering the Mon Valley"),
    "insurer": ("Ridgeline Mutual Insurance", "RMI", "The mill's cyber insurer"),
}

#: move number -> (description, seconds after the start, situation)
MOVES: dict[int, tuple[str, int, str]] = {
    0: ("Briefing", 0, "Teams sign in, read the exercise briefing and check their tools."),
    1: ("Detection", 1800,
        "The SOC sees a suspicious sign-in from office workstation OFF-WS-12 after a phishing email. "
        "Overnight, engineering workstations ENG-WS-03 and ENG-WS-04 stopped responding."),
    2: ("Containment", 3 * 3600,
        "The ransomware has reached the OT network. The hot strip mill's HMI screens are going dark, "
        "and operators have moved the line to manual control."),
    3: ("Recovery", 6 * 3600,
        "The hot strip mill is down and a local reporter is asking questions. Leadership must decide "
        "when to restart the line and what to say in public."),
}

#: key -> (name, description)
CARDS: dict[str, tuple[str, str]] = {
    "intel": ("Intel", "Alerts and analysis for the response teams"),
    "plant": ("Plant Reports", "Reports from the mill's control rooms"),
    "news": ("News", "Local news coverage of the incident"),
}

DELIVERY = ("Gallery", "Email", "Phone call", "In person")

#: key -> (name, data type, display order, on the event list, gallery article parameter, options)
DATA_FIELDS: dict[str, tuple[str, str, int, bool, str | None, tuple[str, ...]]] = {
    "name": ("Name", "String", 1, True, "Name", ()),
    "summary": ("Summary", "String", 2, False, "Summary", ()),
    "description": ("Description", "Html", 3, False, "Description", ()),
    "from": ("From Org", "Organization", 4, True, "FromOrg", ()),
    "to": ("To Org", "TeamsMultiple", 5, True, "ToOrg", ()),
    "delivery": ("Delivery Method", "String", 6, True, None, DELIVERY),
    "status": ("Status", "String", 7, False, "Status", ()),
    "source-type": ("Source Type", "SourceType", 8, False, "SourceType", ()),
    "source-name": ("Source Name", "String", 9, False, "SourceName", ()),
    "date-posted": ("Date Posted", "DateTime", 10, False, "DatePosted", ()),
    "card": ("Card", "Card", 11, False, "CardId", ()),
    "url": ("Url", "Url", 12, False, "Url", ()),
    "new-tab": ("Open In New Tab", "Boolean", 13, False, "OpenInNewTab", ()),
}


class Inject:
    def __init__(self, key: str, at_s: int, name: str, delivery: str, frm: str, to: str, summary: str,
                 description: str, card: str | None = None, source_type: str = "", source_name: str = "",
                 status: str = "Yellow"):
        self.key, self.at_s, self.name, self.delivery = key, at_s, name, delivery
        self.frm, self.to, self.summary, self.description = frm, to, summary, description
        self.card, self.source_type, self.source_name, self.status = card, source_type, source_name, status

    @property
    def to_gallery(self) -> bool:
        return self.delivery == "Gallery"


#: The injects, in time order (seconds after START). Gallery ones become articles.
INJECTS: tuple[Inject, ...] = (
    Inject("m1-phish", 2100, "Invoice email with an odd attachment", "Gallery", "BSW-HQ", "SOC",
           "An office manager forwards an invoice email that OFF-WS-12 opened.",
           "<p>Accounts payable forwarded an invoice from an unknown supplier. The attachment asked to "
           "enable macros, and OFF-WS-12 opened it at 07:52.</p>",
           card="intel", source_type="Email", source_name="Brightwater accounts payable"),
    Inject("m1-signin", 3000, "Suspicious sign-in from OFF-WS-12", "Gallery", "EXCON", "SOC",
           "An admin account signed in from OFF-WS-12 at 03:10, outside working hours.",
           "<p>The domain controller logged a sign-in by an administrator account from OFF-WS-12 at "
           "03:10. Nobody was on shift in the office.</p>",
           card="intel", source_type="Intel", source_name="Mill SOC monitoring"),
    Inject("m1-eng-offline", 4800, "Engineering workstations stop responding", "Phone call", "EXCON", "OT",
           "The control room calls: ENG-WS-03 and ENG-WS-04 are offline.",
           "<p>A control room operator calls Plant OT. Two engineering workstations didn't come back "
           "after the overnight patch window.</p>"),
    Inject("m1-leadership", 6300, "Leadership asks for a status update", "Email", "BSW-HQ", "IC",
           "The plant manager wants to know if production is at risk.",
           "<p>The plant manager emails Incident Command and asks whether the mill can run its "
           "afternoon schedule.</p>"),
    Inject("m2-hmi-dark", 11400, "HMI screens going dark on the hot strip mill", "Gallery", "EXCON", "OT",
           "Operators report HSM-HMI-02 screens going black, one after another.",
           "<p>The hot strip mill's operators report that HSM-HMI-02 screens are going black one after "
           "another. The line is running on manual control.</p>",
           card="plant", source_type="Reporting", source_name="Hot strip mill control room", status="Orange"),
    Inject("m2-vendor", 13200, "Vendor offers clean HMI images", "Email", "FHA", "OT",
           "Furnace Hill Automation can ship known-good HMI images today.",
           "<p>The HMI vendor offers known-good images for the HMIs and asks for remote access to help "
           "rebuild them.</p>"),
    Inject("m2-reporter", 15300, "Reporter calls about the stopped line", "Phone call", "RDN", "IC",
           "A reporter asks why the hot strip mill stopped at midday.",
           "<p>A reporter from the Riverbend Daily News calls the front desk and asks why the hot strip "
           "mill stopped at midday.</p>"),
    Inject("m3-news", 22200, "Line down at Brightwater Steel Works, crews sent home", "Gallery", "RDN", "IC, OT",
           "Local news reports that the mill's hot strip line is down.",
           "<p>The hot strip line at Brightwater Steel Works stopped on Tuesday, and the afternoon crew "
           "was sent home. The company hasn't said why.</p>",
           card="news", source_type="News", source_name="Riverbend Daily News", status="Red"),
    Inject("m3-insurer", 24300, "Insurer asks for the incident timeline", "Email", "RMI", "IC",
           "The insurer wants a timeline before it approves outside help.",
           "<p>Ridgeline Mutual asks for a first incident timeline before it approves the outside "
           "recovery team.</p>"),
    Inject("m3-restart", 27000, "Decide when to restart the line", "In person", "EXCON", "IC, OT",
           "The facilitator asks for a restart decision and a public statement.",
           "<p>The facilitator asks Incident Command and Plant OT for a restart decision and a "
           "statement the mill can give in public.</p>"),
)

#: The MSEL's own scoring model, pushed to CITE (as a copy of seed/cite.py's categories).
SCORING_MODEL_NAME = "Brightwater Ransomware impact"

#: The Player tabs a pushed view gets, as Blueprint URL templates (its push fills them in;
#: the Player Apps tab shows the templates, never a host name).
PLAYER_APPS: dict[str, tuple[str, str, str]] = {
    "gallery": ("Gallery", "{galleryUrl}?section=archive&exhibit={galleryExhibitId}{theme}",
                "{galleryUrl}/assets/img/archive-blue.png"),
    "cite": ("CITE", "{citeUrl}?evaluation={citeEvaluationId}{theme}", "{playerUrl}/assets/img/SP_Icon_Assessment.png"),
}


#: Fields Blueprint's API writes as strings ("2100") although they are numbers.
_NUMERIC = {"deltaSeconds", "displayOrder", "moveNumber", "durationSeconds", "timeDisplayOrder",
            "moveDisplayOrder", "groupDisplayOrder", "integrationTargetDisplayOrder", "groupOrder", "move",
            "inject", "value", "scoringWeight", "moveNumberFirstDisplay", "moveNumberLastDisplay"}


def norm(x: Any) -> Any:
    """An API answer with its numeric strings turned back into numbers (on `_NUMERIC` keys)."""
    if isinstance(x, list):
        return [norm(i) for i in x]
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            if k in _NUMERIC and isinstance(v, str):
                try:
                    v = int(v) if v.lstrip("-").isdigit() else float(v)
                except ValueError:
                    pass
            out[k] = norm(v) if isinstance(v, (list, dict)) else v
        return out
    return x


def _get(s: AppSeed, path: str) -> Any:
    return norm(s.api.get(path))


def team_id(key: str) -> str:
    return ids.seed_id("blueprint", "team", key)


def org_id(key: str) -> str:
    return ids.seed_id("blueprint", "organization", key)


def move_id(n: int) -> str:
    return ids.seed_id("blueprint", "move", str(n))


def card_id(key: str) -> str:
    return ids.seed_id("blueprint", "card", key)


def field_id(key: str) -> str:
    return ids.seed_id("blueprint", "data-field", key)


def event_id(key: str) -> str:
    return ids.seed_id("blueprint", "scenario-event", key)


def app_id(key: str) -> str:
    return ids.seed_id("blueprint", "player-application", key)


def at(seconds: int) -> str:
    """START plus `seconds`, as an ISO timestamp."""
    t = time.gmtime(START_EPOCH + seconds)
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", t)


def move_of(seconds: int) -> int:
    return max(n for n, (_d, start, _s) in MOVES.items() if start <= seconds)


def values(inj: Inject) -> dict[str, str]:
    """An inject's data values by data field key ('' for none)."""
    v = {"name": inj.name, "summary": inj.summary, "description": inj.description, "from": inj.frm,
         "to": inj.to, "delivery": inj.delivery, "status": "", "source-type": "", "source-name": "",
         "date-posted": "", "card": "", "url": "", "new-tab": ""}
    if inj.to_gallery:
        v.update({"status": inj.status, "source-type": inj.source_type, "source-name": inj.source_name,
                  "date-posted": at(inj.at_s), "card": card_id(inj.card) if inj.card else "",
                  "url": f"https://news.example.org/brightwater/{inj.key}", "new-tab": "false"})
    return v


# -- the seed --------------------------------------------------------------------------------


def seed(s: AppSeed) -> None:
    users(s)
    pull(s)
    _msel(s)
    _unit(s)
    _collaborators(s)
    _teams(s)
    _organizations(s)
    _moves(s)
    _cards(s)
    _data_fields(s)
    _events(s)
    _scoring_model(s)
    _player_apps(s)


def reset(s: AppSeed) -> None:
    pull(s)
    s.delete("MSEL", repr(MSEL_NAME), f"/api/msels/{MSEL_ID}")
    s.delete("unit", repr(UNIT[0]), f"/api/units/{UNIT_ID}")


def users(s: AppSeed) -> None:
    for username, name in ids.USERS.items():
        uid = ids.user_id(username)
        body: dict[str, Any] = {"id": uid, "name": name}
        compare = ["name"]
        if username != "admin":  # admin's rights come from Keycloak's Administrator role
            body["roleId"] = SYSTEM_ROLES.get(username)
            compare.append("roleId")
        s.ensure_by_id("user", username, body, path=f"/api/users/{uid}", create="/api/users", compare=compare)


def msel_body() -> dict[str, Any]:
    return {
        "id": MSEL_ID, "name": MSEL_NAME, "description": MSEL_DESCRIPTION, "status": "Approved",
        "usePlayer": True, "playerIntegrationType": "Deploy",
        "useGallery": True, "galleryIntegrationType": "Deploy",
        "useCite": True, "citeIntegrationType": "Deploy", "citeScoringModelId": None,
        "useSteamfitter": False, "steamfitterIntegrationType": "Deploy", "steamfitterScenarioStartMode": "Manual",
        "useCaster": False, "casterDirectoryId": None, "casterIntegrationType": "Deploy",
        "articleMarking": None, "articleMarkingText": None,
        "isTemplate": False, "startTime": START, "durationSeconds": DURATION_S,
        "showTimeOnScenarioEventList": True, "showTimeOnExerciseView": True, "timeDisplayOrder": 1,
        "showMoveOnScenarioEventList": True, "showMoveOnExerciseView": True, "moveDisplayOrder": 0,
        "showGroupOnScenarioEventList": False, "showGroupOnExerciseView": False, "groupDisplayOrder": 2,
        "showIntegrationTargetOnScenarioEventList": False, "showIntegrationTargetOnExerciseView": False,
        "integrationTargetDisplayOrder": 3,
        "showTimeOnAssessorView": False, "showMoveOnAssessorView": False, "showGroupOnAssessorView": False,
        "showIntegrationTargetOnAssessorView": False, "hideNamesOnAssessorView": False,
    }


_MSEL_COMPARE = ["name", "description", "status", "usePlayer", "useGallery", "useCite", "useSteamfitter",
                 "useCaster", "isTemplate", "startTime", "durationSeconds", "showTimeOnScenarioEventList",
                 "showTimeOnExerciseView", "showMoveOnScenarioEventList", "showMoveOnExerciseView",
                 "showGroupOnScenarioEventList", "showIntegrationTargetOnScenarioEventList", "moveDisplayOrder",
                 "timeDisplayOrder"]


def _msel(s: AppSeed) -> None:
    s.ensure("MSEL", repr(MSEL_NAME), msel_body(), existing=get_msel(s), create="/api/msels",
             update=f"/api/msels/{MSEL_ID}", compare=_MSEL_COMPARE)


def _unit(s: AppSeed) -> None:
    name, short, desc, members = UNIT
    s.ensure_by_id("unit", repr(name), {"id": UNIT_ID, "name": name, "shortName": short, "description": desc},
                   path=f"/api/units/{UNIT_ID}", create="/api/units", compare=["name", "shortName", "description"])
    # The unit's members as Blueprint users. Blueprint after 1.10.0 has no unfiltered GET unitusers
    # (cmu-sei/blueprint.api#265), so a membership's own id is never seen: it's matched, and
    # deleted, by unit and user.
    have = {str(u["id"]).lower(): u for u in s.api.get(f"/api/units/{UNIT_ID}/users") or [] if u}
    for user in members:
        uid = ids.user_id(user)
        body = {"userId": uid, "unitId": UNIT_ID}
        s.ensure("unit member", f"{user} in {short}", body, existing=body if uid in have else None,
                 create="/api/unitusers")
    s.prune("unit member", have.values(), [ids.user_id(u) for u in members],
            f"/api/units/{UNIT_ID}/users/{{id}}", label=lambda u: f"{u.get('name') or u.get('id')} in {short}")
    mus = s.api.get(f"/api/msels/{MSEL_ID}/mselunits") or []
    mu = next((m for m in mus if str(m.get("unitId")).lower() == UNIT_ID), None)
    s.ensure("MSEL unit", short, {"mselId": MSEL_ID, "unitId": UNIT_ID}, existing=mu, create="/api/mselunits",
             compare=["unitId"])
    s.prune("MSEL unit", [m for m in mus if str(m.get("unitId")).lower() != UNIT_ID], [], "/api/mselunits/{id}",
            label=lambda m: str(m.get("unitId")))


def _collaborators(s: AppSeed) -> None:
    have = _get(s, f"/api/msels/{MSEL_ID}/usermselroles") or []
    for user, (roles, cite_role, gallery_role) in COLLABORATORS.items():
        uid = ids.user_id(user)
        mine = [r for r in have if str(r.get("userId")).lower() == uid]
        have_roles = {str(r.get("role")).lower(): r for r in mine}
        for role in roles:
            if role.lower() in have_roles:
                s.stats.unchanged += 1
                continue
            s.log(f"+ MSEL role {role} for {user}")
            s.api.put(f"/api/msels/{MSEL_ID}/user/{uid}/role/{role}/add")
            s.stats.created += 1
        for r in mine:
            if str(r.get("role")).lower() not in {x.lower() for x in roles}:
                s.log(f"- MSEL role {r.get('role')} for {user} (not in the seed)")
                s.api.delete(f"/api/usermselroles/{r['id']}")
                s.stats.deleted += 1
        kept = [r for r in mine if str(r.get("role")).lower() in {x.lower() for x in roles}]
        new_rows = len(kept) < len(roles)
        if not new_rows and all((r.get("citeEvaluationRole") or None) == cite_role and
                                (r.get("galleryExhibitRole") or None) == gallery_role for r in kept):
            s.stats.unchanged += 1
            continue
        if new_rows and not (cite_role or gallery_role):
            continue  # new rows start with no integration roles
        s.log(f"~ integration roles for {user}: CITE {cite_role}, Gallery {gallery_role}")
        s.api.put(f"/api/msels/{MSEL_ID}/users/{uid}/integrationroles",
                  {"citeEvaluationRole": cite_role, "galleryExhibitRole": gallery_role,
                   "steamfitterScenarioRole": None})
        s.stats.updated += 1
    wanted = {ids.user_id(u) for u in COLLABORATORS}
    for r in have:
        if str(r.get("userId")).lower() not in wanted:
            s.log(f"- MSEL role {r.get('role')} for {r.get('userId')} (not in the seed)")
            s.api.delete(f"/api/usermselroles/{r['id']}")
            s.stats.deleted += 1


def _teams(s: AppSeed) -> None:
    have = {str(t["id"]).lower(): t for t in _get(s, f"/api/msels/{MSEL_ID}/teams") or []}
    for key, (name, short, cite_type, _members) in TEAMS.items():
        tid = team_id(key)
        s.ensure("team", repr(name), {"id": tid, "name": name, "shortName": short, "mselId": MSEL_ID,
                                      "citeTeamTypeId": cite_type, "email": None, "canTeamLeaderInvite": False,
                                      "canTeamMemberInvite": False, "casterTeamVariable": None},
                 existing=have.get(tid), create="/api/teams", update=f"/api/teams/{tid}",
                 compare=["name", "shortName", "citeTeamTypeId"])
    s.prune("team", have.values(), [team_id(k) for k in TEAMS], "/api/teams/{id}")
    team_users = _get(s, f"/api/msels/{MSEL_ID}/teamusers") or []
    for key, (name, _short, _type, members) in TEAMS.items():
        tid = team_id(key)
        mine = [tu for tu in team_users if str(tu.get("teamId")).lower() == tid]
        have_users = {str(tu["userId"]).lower(): tu for tu in mine}
        for user in members:
            uid = ids.user_id(user)
            s.ensure("team member", f"{user} on {name}", {"userId": uid, "teamId": tid},
                     existing=have_users.get(uid), create="/api/teamusers")
        keep = {ids.user_id(u) for u in members}
        s.prune("team member", [tu for tu in mine if str(tu["userId"]).lower() not in keep], [],
                "/api/teamusers/{id}", label=lambda tu, n=name: f"{tu.get('userId')} on {n}")


def _organizations(s: AppSeed) -> None:
    have = {str(o["id"]).lower(): o for o in _get(s, f"/api/msels/{MSEL_ID}/organizations") or []}
    for key, (name, short, summary) in ORGANIZATIONS.items():
        oid = org_id(key)
        s.ensure("organization", repr(name),
                 {"id": oid, "name": name, "shortName": short, "summary": summary, "description": f"<p>{summary}.</p>",
                  "email": None, "isTemplate": False, "mselId": MSEL_ID},
                 existing=have.get(oid), create="/api/organizations", update=f"/api/organizations/{oid}",
                 compare=["name", "shortName", "summary", "description"])
    s.prune("organization", have.values(), [org_id(k) for k in ORGANIZATIONS], "/api/organizations/{id}")


def _moves(s: AppSeed) -> None:
    have = {str(m["id"]).lower(): m for m in _get(s, f"/api/msels/{MSEL_ID}/moves") or []}
    # another move holding a seeded move number would block it: prune first
    s.prune("move", have.values(), [move_id(n) for n in MOVES], "/api/moves/{id}", label="description")
    for n, (desc, start, situation) in MOVES.items():
        mid = move_id(n)
        s.ensure("move", f"{n} {desc!r}",
                 {"id": mid, "moveNumber": n, "description": desc, "deltaSeconds": start,
                  "moveStartTime": at(start), "situationTime": at(start), "situationDescription": situation,
                  "mselId": MSEL_ID},
                 existing=have.get(mid), create="/api/moves", update=f"/api/moves/{mid}",
                 compare=["moveNumber", "description", "deltaSeconds", "situationTime", "situationDescription"])


def _cards(s: AppSeed) -> None:
    have = {str(c["id"]).lower(): c for c in _get(s, f"/api/msels/{MSEL_ID}/cards") or []}
    for key, (name, desc) in CARDS.items():
        cid = card_id(key)
        s.ensure("card", repr(name), {"id": cid, "mselId": MSEL_ID, "name": name, "description": desc, "move": 0,
                                      "inject": 0, "isTemplate": False},
                 existing=have.get(cid), create="/api/cards", update=f"/api/cards/{cid}",
                 compare=["name", "description", "move", "inject"])
    s.prune("card", have.values(), [card_id(k) for k in CARDS], "/api/cards/{id}")
    # every team sees every card on its Gallery wall
    have_ct = _get(s, f"/api/msels/{MSEL_ID}/teamcards") or []
    for key in CARDS:
        cid = card_id(key)
        for tkey, (tname, *_rest) in TEAMS.items():
            tid = team_id(tkey)
            ct = next((x for x in have_ct if str(x.get("cardId")).lower() == cid and str(x.get("teamId")).lower() == tid), None)
            s.ensure("card team", f"{CARDS[key][0]} for {tname}",
                     {"cardId": cid, "teamId": tid, "isShownOnWall": True, "canPostArticles": False},
                     existing=ct, create="/api/teamcards", update=f"/api/teamcards/{ct['id']}" if ct else None,
                     compare=["isShownOnWall", "canPostArticles"])


def _data_fields(s: AppSeed) -> None:
    have = {str(d["id"]).lower(): d for d in _get(s, f"/api/msels/{MSEL_ID}/dataFields") or []}
    s.prune("data field", have.values(), [field_id(k) for k in DATA_FIELDS], "/api/dataFields/{id}")
    for key, (name, dtype, order, on_list, gallery, options) in sorted(DATA_FIELDS.items(), key=lambda kv: kv[1][2]):
        fid = field_id(key)
        body = {"id": fid, "mselId": MSEL_ID, "name": name, "dataType": dtype, "displayOrder": order,
                "onScenarioEventList": on_list, "onExerciseView": key in ("name", "from", "to", "summary"),
                "isChosenFromList": bool(options), "isMultiSelect": False,
                "dataOptions": [{"optionName": o, "optionValue": o, "displayOrder": i + 1} for i, o in enumerate(options)],
                "galleryArticleParameter": gallery, "isShownOnDefaultTab": True, "isOnlyShownToOwners": False,
                "isTemplate": False, "isInformationField": False, "isFacilitationField": False,
                "isAssessorVisible": False}
        existing = have.get(fid)
        got = s.ensure("data field", repr(name), body, existing=existing, create="/api/dataFields",
                       update=f"/api/dataFields/{fid}",
                       compare=["name", "dataType", "displayOrder", "onScenarioEventList", "onExerciseView",
                                "isChosenFromList", "galleryArticleParameter", "isShownOnDefaultTab"])
        if existing is not None:
            _options(s, fid, name, options)
        del got


def _options(s: AppSeed, fid: str, name: str, options: tuple[str, ...]) -> None:
    have = sorted(_get(s, f"/api/datafields/{fid}/dataOptions") or [], key=lambda o: o.get("displayOrder", 0))
    if [o.get("optionName") for o in have] == list(options):
        s.stats.unchanged += 1
        return
    s.log(f"~ options of {name!r}: {[o.get('optionName') for o in have]} -> {list(options)}")
    for o in have:
        s.api.delete(f"/api/dataOptions/{o['id']}")
    for i, o in enumerate(options):
        s.api.post("/api/dataOptions", {"dataFieldId": fid, "optionName": o, "optionValue": o, "displayOrder": i + 1})
    s.stats.updated += 1


def _event_body(inj: Inject) -> dict[str, Any]:
    return {"id": event_id(inj.key), "mselId": MSEL_ID, "deltaSeconds": inj.at_s, "groupOrder": 0,
            "isHidden": False, "rowMetadata": None, "scenarioEventType": "Inject",
            "integrationTarget": "Gallery" if inj.to_gallery else None}


def _events(s: AppSeed) -> None:
    have = {str(e["id"]).lower(): e for e in _get(s, f"/api/msels/{MSEL_ID}/scenarioEvents") or []}
    s.prune("inject", have.values(), [event_id(i.key) for i in INJECTS], "/api/scenarioEvents/{id}",
            label=lambda e: str(e.get("id")))
    for inj in INJECTS:
        body = _event_body(inj)
        vals = values(inj)
        create = {**body, "dataValues": [{"dataFieldId": field_id(k), "value": v or None} for k, v in vals.items()]}
        existing = have.get(body["id"])
        if existing is None:
            s.ensure("inject", repr(inj.name), create, existing=None, create="/api/scenarioEvents")
            continue
        s.ensure("inject", repr(inj.name), body, existing=existing, create="/api/scenarioEvents",
                 update=f"/api/scenarioEvents/{body['id']}",
                 compare=["deltaSeconds", "isHidden", "scenarioEventType", "integrationTarget"])
    # data values (ids are Blueprint's: matched by event and field)
    dvs = _get(s, f"/api/msels/{MSEL_ID}/datavalues") or []
    by = {(str(d.get("scenarioEventId")).lower(), str(d.get("dataFieldId")).lower()): d for d in dvs}
    for inj in INJECTS:
        eid = event_id(inj.key)
        for key, value in values(inj).items():
            fid = field_id(key)
            d = by.get((eid, fid))
            body = {"scenarioEventId": eid, "dataFieldId": fid, "value": value or None}
            s.ensure("data value", f"{DATA_FIELDS[key][0]} of {inj.key}", body, existing=d, create="/api/dataValues",
                     update=f"/api/dataValues/{d['id']}" if d else None, compare=["value"])


def scoring_model_body() -> dict[str, Any]:
    from . import cite  # the CITE video's categories: the same impact questions
    return {
        "mselId": MSEL_ID, "description": SCORING_MODEL_NAME, **{k: v for k, v in cite.MODEL_SETTINGS.items()},
        "categories": [
            {"id": ids.seed_id("blueprint", "scoring-category", c.key), "displayOrder": i + 1,
             "description": c.name, "calculationEquation": "{sum}", "isModifierRequired": False,
             "scoringWeight": 1, "moveNumberFirstDisplay": 1, "moveNumberLastDisplay": max(MOVES),
             "scoringOptionSelection": "Single",
             "options": [{"id": ids.seed_id("blueprint", "scoring-option", c.key, str(j)), "displayOrder": j + 1,
                          "description": o, "isModifier": False, "value": cite.VALUES[j]}
                         for j, o in enumerate(c.options)]}
            for i, c in enumerate(cite.CATEGORIES)],
    }


def _model_shape(m: dict[str, Any]) -> list[tuple]:
    return [(c.get("displayOrder"), c.get("description"), str(c.get("scoringOptionSelection")).lower(),
             c.get("moveNumberFirstDisplay"), c.get("moveNumberLastDisplay"),
             tuple((o.get("displayOrder"), o.get("description"), float(o.get("value") or 0))
                   for o in sorted(c.get("options") or [], key=lambda o: o.get("displayOrder", 0))))
            for c in sorted(m.get("categories") or [], key=lambda c: c.get("displayOrder", 0))]


def _scoring_model(s: AppSeed) -> None:
    want = scoring_model_body()
    have = norm(s.api.find(f"/api/msels/{MSEL_ID}/scoringmodel"))
    if have and have.get("description") == want["description"] and _model_shape(have) == _model_shape(want):
        s.stats.unchanged += 1
        return
    s.log(f"{'~' if have else '+'} scoring model {SCORING_MODEL_NAME!r}")
    s.api.put(f"/api/msels/{MSEL_ID}/scoringmodel", want)
    if have:
        s.stats.updated += 1
    else:
        s.stats.created += 1


def _player_apps(s: AppSeed) -> None:
    have = {str(a["id"]).lower(): a for a in _get(s, f"/api/msels/{MSEL_ID}/playerApplications") or []}
    for key, (name, url, icon) in PLAYER_APPS.items():
        aid = app_id(key)
        s.ensure("Player application", repr(name),
                 {"id": aid, "mselId": MSEL_ID, "name": name, "url": url, "icon": icon, "embeddable": True,
                  "loadInBackground": False, "isTemplate": False},
                 existing=have.get(aid), create="/api/playerApplications", update=f"/api/playerApplications/{aid}",
                 compare=["name", "url", "icon", "embeddable"])
    s.prune("Player application", have.values(), [app_id(k) for k in PLAYER_APPS], "/api/playerApplications/{id}")
    have_pt = _get(s, f"/api/msels/{MSEL_ID}/teamplayerApplications") or []
    keep = []
    for key in PLAYER_APPS:
        aid = app_id(key)
        for tkey, (tname, *_rest) in TEAMS.items():
            tid = team_id(tkey)
            pt = next((x for x in have_pt if str(x.get("playerApplicationId")).lower() == aid
                       and str(x.get("teamId")).lower() == tid), None)
            got = s.ensure("Player tab", f"{PLAYER_APPS[key][0]} for {tname}",
                           {"playerApplicationId": aid, "teamId": tid, "displayOrder": list(PLAYER_APPS).index(key) + 1},
                           existing=pt, create="/api/teamplayerApplications",
                           update=f"/api/teamplayerApplications/{pt['id']}" if pt else None, compare=["displayOrder"])
            keep.append(str(got.get("id") or ""))
    s.prune("Player tab", have_pt, keep, "/api/teamplayerApplications/{id}", label=lambda x: str(x.get("id")))


# -- the push and its cleanup (scene helpers) ------------------------------------------------

_INTEGRATION_KEYS = ("playerViewId", "galleryCollectionId", "galleryExhibitId", "citeEvaluationId",
                     "steamfitterScenarioId", "casterWorkspaceId")


def get_msel(s: AppSeed) -> dict[str, Any] | None:
    return norm(s.api.find(f"/api/msels/{MSEL_ID}"))


def is_pushed(m: dict[str, Any] | None) -> bool:
    return bool(m) and (any(m.get(k) for k in _INTEGRATION_KEYS) or
                        str(m.get("status")) in ("Pushing", "Pulling", "Deployed"))


def _wait(s: AppSeed, done, what: str, timeout_s: float) -> dict[str, Any] | None:
    t0 = time.monotonic()
    while True:
        m = get_msel(s)
        if done(m):
            return m
        if time.monotonic() - t0 > timeout_s:
            raise SeedError(f"the MSEL didn't finish {what} within {timeout_s:.0f} s "
                            f"(status {m and m.get('status')}, {m and m.get('integrationStatus')})")
        time.sleep(1.0)


def pull(s: AppSeed, timeout_s: float = 180) -> bool:
    """Remove a push: Blueprint's Remove Integrations (it deletes the Player view, the Gallery
    collection and the CITE evaluation it made), then anything named MSEL_NAME left in those
    apps. Returns whether something was removed."""
    removed = False
    m = get_msel(s)
    if m and str(m.get("status")) in ("Pushing", "Pulling") and str(m.get("integrationStatus") or "").startswith("ERROR"):
        # a failed push stays "Pushing" with its error: cancel it, or else start the MSEL over
        s.log(f"- failed push of {MSEL_NAME!r}: {str(m.get('integrationStatus'))[:80]}")
        s.api.request("POST", f"/api/msels/{MSEL_ID}/integrations/cancel", {}, missing_ok=True)
        try:
            m = _wait(s, lambda x: not x or str(x.get("status")) not in ("Pushing", "Pulling"), "cancelling", 30)
        except SeedError:
            s.log(f"- MSEL {MSEL_NAME!r} (stuck after a failed push; seeded again)")
            s.api.request("DELETE", f"/api/msels/{MSEL_ID}", missing_ok=True)
            m = None
        s.stats.deleted += 1
        removed = True
    if m and str(m.get("status")) == "Pushing":
        m = _wait(s, lambda x: not x or str(x.get("status")) != "Pushing", "pushing", timeout_s)
    if is_pushed(m):
        s.log(f"- push of {MSEL_NAME!r} (Remove Integrations)")
        if str(m.get("status")) != "Pulling":
            s.api.request("DELETE", f"/api/msels/{MSEL_ID}/integrations")
        _wait(s, lambda x: not is_pushed(x), "removing its integrations", timeout_s)
        s.stats.deleted += 1
        removed = True
    removed = cleanup_pushed_objects(s) > 0 or removed
    return removed


def _other_api(s: AppSeed, app: str) -> Api:
    """Another app's API, as the seed user (for objects the push left in it)."""
    from . import api_url, client_scope, module
    if s.stack is None:
        raise SeedError("no stack config: can't reach the other apps")
    mod = module(app)
    client, scope = client_scope(s.stack, app, mod)
    transport = s.api._transport  # noqa: SLF001 - the same HTTP layer (a fake one in tests)
    tokens = Tokens(s.stack, transport)
    return Api(api_url(s.stack, getattr(mod, "STACK_APP", app)), lambda: tokens.get(client, scope), transport)


#: The seeded objects in the other apps, which cleanup must never touch.
PROTECTED = {ids.PLAYER_VIEW, ids.GALLERY_COLLECTION, ids.CITE_EVALUATION}


def cleanup_pushed_objects(s: AppSeed) -> int:
    """Delete what a push made in Player, Gallery and CITE (named MSEL_NAME) that Blueprint no
    longer points at, such as what a failed or cancelled push left. Never a seeded object."""
    if s.stack is None:
        return 0
    n = 0
    targets = (("player", "/api/views", "name", "/api/views/{id}", "Player view"),
               ("gallery", "/api/collections", "name", "/api/collections/{id}", "Gallery collection"),
               ("cite", "/api/evaluations", "description", "/api/evaluations/{id}", "CITE evaluation"),
               ("cite", "/api/scoringModels", "description", "/api/scoringModels/{id}", "CITE scoring model"))
    for app, path, key, delete, kind in targets:
        api = _other_api(s, app)
        names = (MSEL_NAME,) if kind != "CITE scoring model" else (SCORING_MODEL_NAME, f"{MSEL_NAME} Scoring Model")
        for obj in api.get(path) or []:
            if obj.get(key) in names and str(obj.get("id")).lower() not in PROTECTED:
                if kind == "CITE scoring model" and _in_use(api, obj):
                    continue
                s.log(f"- {kind} {obj.get(key)!r} {obj.get('id')} (left by a push)")
                api.delete(delete.format(**obj))
                s.stats.deleted += 1
                n += 1
    return n


def _in_use(api: Api, model: dict[str, Any]) -> bool:
    """Whether a CITE evaluation still uses this scoring model (an evaluation's own copy)."""
    return any(str(e.get("scoringModelId")).lower() == str(model.get("id")).lower()
               for e in api.get("/api/evaluations") or [])


def push(s: AppSeed, timeout_s: float = 240) -> dict[str, Any]:
    """Push the MSEL (for scenes that start from a pushed MSEL) and wait until it's deployed."""
    m = get_msel(s)
    if m and str(m.get("status")) == "Deployed" and m.get("galleryExhibitId"):
        return m
    pull(s)
    s.log(f"+ push of {MSEL_NAME!r}")
    s.api.post(f"/api/msels/{MSEL_ID}/integrations")
    m = _wait(s, lambda x: x and str(x.get("status")) not in ("Pushing", "Approved") or
              (x and str(x.get("integrationStatus") or "").startswith("ERROR")), "pushing", timeout_s)
    if str(m.get("status")) != "Deployed":
        raise SeedError(f"the push ended {m.get('status')}: {m.get('integrationStatus')}")
    return m
