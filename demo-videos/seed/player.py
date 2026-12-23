"""Player: the exercise view "Brightwater Ransomware Exercise" (docs/scenario.md).

- the view, active, with SOC as its default team (`DEFAULT_TEAM`: Alloy needs one to make
  an event template on the view; it changes nothing the view's members see);
- its teams SOC, Plant OT and Incident Command (team role "View Member"), two participants
  each, and Exercise Control (team role "Observer", which can see every team's view), with
  the facilitator;
- four applications, each on the teams that need it (`APPS`, `APP_TEAMS`):
  - "Gallery", opening the Gallery exhibit (ids.GALLERY_EXHIBIT): every team;
  - "CITE", opening the CITE evaluation (ids.CITE_EVALUATION): every team;
  - "Virtual Machines", Player's VM list (from the built-in application template; the mocked
    stack has no hypervisor, so the list is empty): SOC, Plant OT, Exercise Control;
  - "SOC Runbook", a link to an outside page (example.org, not embeddable: Player opens it
    in a new browser tab): SOC and Exercise Control.

The Gallery video uses only the Gallery application's link to the exhibit; it doesn't open
Player at all.

The Player video's admin creates a second view on camera, `DRAFT_VIEW_NAME`. Every seed run
deletes it (Player picks that view's id, so it's found by name), and so does
`delete_draft_view()`, which the scene's setup calls.

**The view template "Brightwater Exercise Template"** (`TEMPLATE_VIEW_ID`, Player's
`isTemplate`), additive, for Alloy: Alloy's event templates copy a Player view for every
launch, and Alloy's template editor names the view only when it is a view template that the
editing user is a member of (Alloy lists `GET /api/users/{id}/views` for the signed-in user
and keeps the ones with `isTemplate`). So the template has the exercise's teams (SOC, the
default team, Plant OT, Incident Command and Exercise Control, with no participants: Alloy
puts whoever launches an event on the default team of their copy), the Gallery, CITE and SOC
Runbook applications on the same teams as the exercise view, and an "Admin" team (Player's
"View Admin" team role) with `admin`, the user who edits Alloy's templates. The exercise view
stays a normal view, so the Player video's views and teams are unchanged apart from one more
row in the admin's views list.

**Scene leftovers** (Player video, `player-v2-fix`): the admin uploads `BRIEF_FILE` to the
seeded view on camera and adds it as an application for SOC, and creates the team role
`CUSTOM_ROLE_NAME` on the Team Roles page. `delete_brief()` and `delete_custom_role()` remove
them (scene setups call them, and so does every seed run, which counts a change only when
a take left one behind).

`reset()` deletes the seeded view and the view template; Player deletes its teams, memberships and applications
with it.
"""

from __future__ import annotations

from . import ids
from .core import AppSeed, SeedError

CLIENT = "player.ui"
SCOPE = "openid player"

VIEW_ID = ids.PLAYER_VIEW
VIEW_NAME = "Brightwater Ransomware Exercise"
VIEW_DESCRIPTION = "Allegheny Regional Cyber Response Team exercise: ransomware at Brightwater Steel Works."

#: The view's default team (Player's `defaultTeamId`): Alloy needs one to make an event
#: template on the view, and adds whoever launches an event to that team of their copy.
DEFAULT_TEAM = "soc"

#: The view the admin creates on camera (not seeded: deleted by every run), and the name
#: Player gives a view before it's renamed (left over if a take stops half-way).
DRAFT_VIEW_NAME = "Brightwater Tabletop Drill"
NEW_VIEW_NAME = "New View"

#: The file the Player video's admin uploads to the view on camera (videos/player/assets/),
#: and the team role it creates on the Team Roles page. Not seeded: removed by
#: delete_brief() / delete_custom_role() and by every seed run.
BRIEF_FILE = "SOC Shift Brief.pdf"
CUSTOM_ROLE_NAME = "Member with Downloads"

#: Player's built-in team roles.
TEAM_ROLE_MEMBER = "a721a3bf-0ae1-4cd3-9d6f-e56d07260f22"    # "View Member": the team's own view
TEAM_ROLE_OBSERVER = "c875dcce-2488-4e73-8585-8375b4730151"  # "Observer": every team's view

#: Player's application template "Virtual Machines": the id the stack this seed was written
#: against seeded it with. Another deployment's template has another id: set
#: `apps.player.vars.vm_template_id` in the stack config (seed/README.md, "API and tokens").
VM_TEMPLATE = "ace19f19-8916-4169-84de-ad00565d8456"


def vm_template(s: AppSeed) -> str:
    """The "Virtual Machines" application template's id: the stack config's
    `apps.player.vars.vm_template_id`, else VM_TEMPLATE."""
    cfg = (getattr(s.stack, "apps", None) or {}).get("player") if s.stack is not None else None
    v = (getattr(cfg, "vars", None) or {}) if cfg is not None else {}
    return str(v.get("vm_template_id") or VM_TEMPLATE)

#: The facilitators' team, in Player only (the response teams are ids.TEAMS).
CONTROL_TEAM = "exercise-control"
CONTROL = (CONTROL_TEAM, "Exercise Control", ["facilitator"])

#: Player's team menu lists the teams a user is a member of, so the facilitator is also on
#: every response team, with the membership role Observer there (look, don't touch), and
#: Exercise Control as their primary team (the one the view opens on). Picking a team in
#: the menu makes it the primary team, and only the user themselves can change that, so the
#: Player video's facilitator scene picks Exercise Control again off camera.
FACILITATOR = "facilitator"

GALLERY_APP_NAME = "Gallery"
GALLERY_ICON = "assets/img/SP_Icon_Intel.png"
CITE_APP_NAME = "CITE"
VM_APP_NAME = "Virtual Machines"
RUNBOOK_APP_NAME = "SOC Runbook"

#: An outside page (example.org is reserved for examples): not embeddable, so Player opens it
#: in a new browser tab. The video only points at the tab.
RUNBOOK_URL = "https://runbooks.example.org/brightwater/soc-ransomware"


def team_id(key: str) -> str:
    return ids.seed_id("player", "team", key)


def teams() -> dict[str, tuple[str, str, list[str]]]:
    """key -> (name, team role, members): Exercise Control first (a user's first team becomes
    their primary team, so a fresh seed opens the facilitator's view on it), then the
    response teams."""
    out = {CONTROL_TEAM: (CONTROL[1], TEAM_ROLE_OBSERVER, CONTROL[2])}
    out.update({k: (name, TEAM_ROLE_MEMBER, [*members, FACILITATOR]) for k, (name, _short, members) in ids.TEAMS.items()})
    return out


def apps(s: AppSeed) -> list[dict]:
    """The view's applications, in tab order (Player picks their ids: matched by name)."""
    return [
        {"name": GALLERY_APP_NAME, "url": f"{s.ui_url('gallery')}/?exhibit={ids.GALLERY_EXHIBIT}",
         "icon": GALLERY_ICON, "embeddable": True, "loadInBackground": False, "applicationTemplateId": None},
        {"name": CITE_APP_NAME, "url": f"{s.ui_url('cite')}/?evaluation={ids.CITE_EVALUATION}",
         "icon": "assets/img/SP_Icon_Alert.png", "embeddable": True, "loadInBackground": False,
         "applicationTemplateId": None},
        # name, url and icon come from the template (Player fills in {viewId})
        {"name": VM_APP_NAME, "url": None, "icon": None, "embeddable": True, "loadInBackground": False,
         "applicationTemplateId": vm_template(s)},
        {"name": RUNBOOK_APP_NAME, "url": RUNBOOK_URL, "icon": "assets/img/SP_Icon_Help.png",
         "embeddable": False, "loadInBackground": False, "applicationTemplateId": None},
    ]


#: application name -> the teams whose tab list has it.
APP_TEAMS: dict[str, list[str]] = {
    GALLERY_APP_NAME: ["soc", "plant-ot", "incident-command", CONTROL_TEAM],
    CITE_APP_NAME: ["soc", "plant-ot", "incident-command", CONTROL_TEAM],
    VM_APP_NAME: ["soc", "plant-ot", CONTROL_TEAM],
    RUNBOOK_APP_NAME: ["soc", CONTROL_TEAM],
}


#: The view template Alloy copies (see the module docstring).
TEMPLATE_VIEW_ID = ids.PLAYER_TEMPLATE_VIEW
TEMPLATE_VIEW_NAME = "Brightwater Exercise Template"
TEMPLATE_VIEW_DESCRIPTION = "The Brightwater exercise portal that Alloy copies for each launch."
#: The template's applications: the exercise view's, without the VM list (a launch's copy
#: has no VMs to list).
TEMPLATE_APPS = (GALLERY_APP_NAME, CITE_APP_NAME, RUNBOOK_APP_NAME)
#: The template's admin team, as Player's own "create an Admin team" makes it, with the user
#: who edits Alloy's event templates.
TEMPLATE_ADMIN_TEAM = "template-admin"
TEMPLATE_ADMIN_TEAM_NAME = "Admin"
TEMPLATE_ADMIN_ROLE_NAME = "View Admin"
TEMPLATE_ADMINS = ["admin"]


def template_team_id(key: str) -> str:
    return ids.seed_id("player", "template-team", key)


def seed(s: AppSeed) -> None:
    api = s.api
    for username, name in ids.USERS.items():
        uid = ids.user_id(username)
        s.ensure_by_id("user", username, {"id": uid, "name": name}, path=f"/api/users/{uid}",
                       create="/api/users", compare=["name"])

    delete_draft_view(s)
    delete_custom_role(s)
    s.ensure_by_id("view", repr(VIEW_NAME),
                   {"id": VIEW_ID, "name": VIEW_NAME, "description": VIEW_DESCRIPTION, "status": "Active",
                    "isTemplate": False, "createAdminTeam": False},
                   path=f"/api/views/{VIEW_ID}", create="/api/views",
                   compare=["name", "description", "status", "isTemplate"])

    want_teams = teams()
    have_teams = {t["id"]: t for t in api.get(f"/api/views/{VIEW_ID}/teams") or []}
    for key, (name, role, _members) in want_teams.items():
        tid = team_id(key)
        s.ensure("team", repr(name), {"id": tid, "name": name, "roleId": role},
                 existing=have_teams.get(tid), create=f"/api/views/{VIEW_ID}/teams", update=f"/api/teams/{tid}",
                 compare=["name", "roleId"])
    s.prune("team", have_teams.values(), [team_id(k) for k in want_teams], "/api/teams/{id}")
    _default_team(s)

    for key, (name, _role, members) in want_teams.items():
        tid = team_id(key)
        have = {str(u["id"]).lower(): u for u in api.get(f"/api/teams/{tid}/users") or []}
        for user in members:
            uid = ids.user_id(user)
            if uid in have:
                s.stats.unchanged += 1
                continue
            s.log(f"+ team member {user} on {name}")
            api.post(f"/api/teams/{tid}/users/{uid}")
            s.stats.created += 1
        want = {ids.user_id(u) for u in members}
        s.prune("team member", [u for u in have.values() if str(u["id"]).lower() not in want], [],
                f"/api/teams/{tid}/users/{{id}}", label=lambda u, n=name: f"{u.get('name')} on {n}")

    _facilitator_memberships(s)

    delete_brief(s)
    have_apps = api.get(f"/api/views/{VIEW_ID}/applications") or []
    app_ids: dict[str, str] = {}
    for body in apps(s):
        name = body["name"]
        have_app = next((a for a in have_apps if a.get("name") == name), None)
        app = s.ensure("application", name, {**body, "viewId": VIEW_ID}, existing=have_app,
                       create=f"/api/views/{VIEW_ID}/applications",
                       update=f"/api/applications/{have_app['id']}" if have_app else None,
                       compare=["name", "url", "icon", "embeddable", "loadInBackground", "applicationTemplateId"])
        app_ids[name] = str(app["id"]).lower()
    s.prune("application", have_apps, app_ids.values(), "/api/applications/{id}")

    for key, (name, _role, _members) in want_teams.items():
        tid = team_id(key)
        insts = api.get(f"/api/teams/{tid}/application-instances") or []
        keep = []
        order = 0
        for app_name, app_id in app_ids.items():
            if key not in APP_TEAMS[app_name]:
                continue
            inst = next((i for i in insts if str(i.get("applicationId")).lower() == app_id), None)
            got = s.ensure("application instance", f"{app_name} for {name}",
                           {"applicationId": app_id, "displayOrder": order, "teamId": tid}, existing=inst,
                           create=f"/api/teams/{tid}/application-instances",
                           update=f"/api/application-instances/{inst['id']}" if inst else None,
                           compare=["applicationId", "displayOrder"])
            keep.append(got.get("id") or "")
            order += 1
        s.prune("application instance", insts, keep, "/api/application-instances/{id}",
                label=lambda i, n=name: f"{i.get('name') or i.get('applicationId')} for {n}")

    _template_view(s)


def _template_view(s: AppSeed) -> None:
    """The view template "Brightwater Exercise Template" (module docstring): its teams, the
    admin team with `admin`, the default team, its applications and their team tabs."""
    api = s.api
    s.ensure_by_id("view", repr(TEMPLATE_VIEW_NAME),
                   {"id": TEMPLATE_VIEW_ID, "name": TEMPLATE_VIEW_NAME, "description": TEMPLATE_VIEW_DESCRIPTION,
                    "status": "Active", "isTemplate": True, "createAdminTeam": False},
                   path=f"/api/views/{TEMPLATE_VIEW_ID}", create="/api/views",
                   compare=["name", "description", "status", "isTemplate"])

    admin_role = next((r["id"] for r in api.get("/api/team-roles") or []
                       if r.get("name") == TEMPLATE_ADMIN_ROLE_NAME), None)
    if admin_role is None:
        raise SeedError(f"Player has no team role {TEMPLATE_ADMIN_ROLE_NAME!r}")
    want: dict[str, tuple[str, str, list[str]]] = {
        TEMPLATE_ADMIN_TEAM: (TEMPLATE_ADMIN_TEAM_NAME, admin_role, TEMPLATE_ADMINS)}
    want.update({k: (name, role, []) for k, (name, role, _m) in teams().items()})
    have_teams = {t["id"]: t for t in api.get(f"/api/views/{TEMPLATE_VIEW_ID}/teams") or []}
    for key, (name, role, _members) in want.items():
        tid = template_team_id(key)
        s.ensure("template team", repr(name), {"id": tid, "name": name, "roleId": role},
                 existing=have_teams.get(tid), create=f"/api/views/{TEMPLATE_VIEW_ID}/teams",
                 update=f"/api/teams/{tid}", compare=["name", "roleId"])
    s.prune("template team", have_teams.values(), [template_team_id(k) for k in want], "/api/teams/{id}")

    view = api.find(f"/api/views/{TEMPLATE_VIEW_ID}") or {}
    default = template_team_id(DEFAULT_TEAM)
    if str(view.get("defaultTeamId") or "").lower() == default:
        s.stats.unchanged += 1
    else:
        s.log(f"~ view {TEMPLATE_VIEW_NAME!r}: defaultTeamId {view.get('defaultTeamId')} -> {default} ({DEFAULT_TEAM})")
        api.put(f"/api/views/{TEMPLATE_VIEW_ID}", {**view, "defaultTeamId": default})
        s.stats.updated += 1

    for key, (name, _role, members) in want.items():
        tid = template_team_id(key)
        have = {str(u["id"]).lower(): u for u in api.get(f"/api/teams/{tid}/users") or []}
        for user in members:
            if ids.user_id(user) in have:
                s.stats.unchanged += 1
                continue
            s.log(f"+ team member {user} on {name} ({TEMPLATE_VIEW_NAME})")
            api.post(f"/api/teams/{tid}/users/{ids.user_id(user)}")
            s.stats.created += 1
        keep = {ids.user_id(u) for u in members}
        s.prune("template team member", [u for u in have.values() if str(u["id"]).lower() not in keep], [],
                f"/api/teams/{tid}/users/{{id}}", label=lambda u, n=name: f"{u.get('name')} on {n}")

    have_apps = api.get(f"/api/views/{TEMPLATE_VIEW_ID}/applications") or []
    app_ids: dict[str, str] = {}
    for body in apps(s):
        name = body["name"]
        if name not in TEMPLATE_APPS:
            continue
        have_app = next((a for a in have_apps if a.get("name") == name), None)
        app = s.ensure("template application", name, {**body, "viewId": TEMPLATE_VIEW_ID}, existing=have_app,
                       create=f"/api/views/{TEMPLATE_VIEW_ID}/applications",
                       update=f"/api/applications/{have_app['id']}" if have_app else None,
                       compare=["name", "url", "icon", "embeddable", "loadInBackground", "applicationTemplateId"])
        app_ids[name] = str(app["id"]).lower()
    s.prune("template application", have_apps, app_ids.values(), "/api/applications/{id}")

    for key, (name, _role, _members) in want.items():
        tid = template_team_id(key)
        insts = api.get(f"/api/teams/{tid}/application-instances") or []
        keep_insts = []
        order = 0
        for app_name, app_id in app_ids.items():
            if key not in APP_TEAMS[app_name]:
                continue
            inst = next((i for i in insts if str(i.get("applicationId")).lower() == app_id), None)
            got = s.ensure("template application instance", f"{app_name} for {name}",
                           {"applicationId": app_id, "displayOrder": order, "teamId": tid}, existing=inst,
                           create=f"/api/teams/{tid}/application-instances",
                           update=f"/api/application-instances/{inst['id']}" if inst else None,
                           compare=["applicationId", "displayOrder"])
            keep_insts.append(got.get("id") or "")
            order += 1
        s.prune("template application instance", insts, keep_insts, "/api/application-instances/{id}",
                label=lambda i, n=name: f"{i.get('name') or i.get('applicationId')} for {n}")


def _default_team(s: AppSeed) -> None:
    """Set the view's default team (DEFAULT_TEAM) once its teams exist. Alloy refuses an
    event template on a view without one, and puts the user who launches an event on that
    team of the view's copy. It changes nothing a member of the view sees."""
    view = s.api.find(f"/api/views/{VIEW_ID}") or {}
    want = team_id(DEFAULT_TEAM)
    if str(view.get("defaultTeamId") or "").lower() == want:
        s.stats.unchanged += 1
        return
    s.log(f"~ view {VIEW_NAME!r}: defaultTeamId {view.get('defaultTeamId')} -> {want} ({DEFAULT_TEAM})")
    s.api.put(f"/api/views/{VIEW_ID}", {**view, "defaultTeamId": want})
    s.stats.updated += 1


def membership_role(team_key: str, user: str) -> str | None:
    """The role a membership has on top of its team's role (None: the team's own)."""
    if user == FACILITATOR and team_key != CONTROL_TEAM:
        return TEAM_ROLE_OBSERVER
    return None


def _facilitator_memberships(s: AppSeed) -> None:
    uid = ids.user_id(FACILITATOR)
    by_team = {str(m["teamId"]).lower(): m for m in
               s.api.get(f"/api/users/{uid}/views/{VIEW_ID}/team-memberships") or []}
    for key, (name, _role, _members) in teams().items():
        m = by_team.get(team_id(key))
        if m is None:
            continue  # created just now and not listed yet: the next run sets its role
        s.ensure("team membership", f"{FACILITATOR} on {name}", {"roleId": membership_role(key, FACILITATOR)},
                 existing=m, create="", update=f"/api/team-memberships/{m['id']}")


def reset(s: AppSeed) -> None:
    delete_draft_view(s)
    delete_custom_role(s)
    s.delete("view", repr(VIEW_NAME), f"/api/views/{VIEW_ID}")
    delete_launch_copies(s)
    s.delete("view", repr(TEMPLATE_VIEW_NAME), f"/api/views/{TEMPLATE_VIEW_ID}")


def delete_launch_copies(s: AppSeed) -> int:
    """Delete the view copies Alloy launches made of the view template (Player's
    `parentViewId` is the template; names "<event template> - <user>"). Player refuses to
    delete a view that is still a copy's parent (HTTP 500, FK_views_views_parent_view_id), so
    an Alloy take that stopped before ending its event made every later Player reset fail.
    Never deletes a seeded view. Returns how many
    were deleted."""
    from .alloy import launch_names

    prefixes = launch_names()[0]
    n = 0
    for v in s.api.get("/api/views") or []:
        vid, name = str(v.get("id")).lower(), str(v.get("name") or "")
        if vid in (VIEW_ID, TEMPLATE_VIEW_ID):
            continue
        if str(v.get("parentViewId") or "").lower() == TEMPLATE_VIEW_ID or name.startswith(prefixes):
            s.delete("view", f"{name!r} (an Alloy launch's copy)", f"/api/views/{v['id']}", check=False)
            n += 1
    return n


# -- scene helpers ----------------------------------------------------------------------

def delete_draft_view(s: AppSeed, names: tuple[str, ...] = (DRAFT_VIEW_NAME, NEW_VIEW_NAME)) -> int:
    """Delete every view with one of `names` (the one the admin creates on camera, and
    Player's "New View" if a take stopped before renaming it). Refuses the seeded view's
    name. Returns how many were deleted."""
    if VIEW_NAME in names:
        raise ValueError(f"{VIEW_NAME!r} is the seeded view")
    n = 0
    for v in s.api.get("/api/views") or []:
        if v.get("name") in names and str(v.get("id")).lower() != VIEW_ID:
            name = v["name"]
            s.delete("view", repr(name), f"/api/views/{v['id']}", check=False)
            n += 1
    return n


def delete_brief(s: AppSeed) -> int:
    """Delete what the Player video's file upload leaves on the seeded view: the uploaded
    file(s) named BRIEF_FILE and the application "Add as App" made from it (Player deletes
    the teams' tabs with the application). Returns how many objects were deleted."""
    n = 0
    for a in s.api.get(f"/api/views/{VIEW_ID}/applications") or []:
        if a.get("name") == BRIEF_FILE:
            s.delete("application", repr(BRIEF_FILE), f"/api/applications/{a['id']}", check=False)
            n += 1
    for f in s.api.get(f"/api/views/{VIEW_ID}/files?includeAllViewFiles=true") or []:
        if f.get("name") == BRIEF_FILE:
            s.delete("file", repr(BRIEF_FILE), f"/api/files/{f['id']}", check=False)
            n += 1
    return n


def delete_custom_role(s: AppSeed) -> int:
    """Delete the team role the Player video's admin creates on camera (CUSTOM_ROLE_NAME).
    Never touches Player's built-in roles. Returns how many were deleted."""
    n = 0
    for r in s.api.get("/api/team-roles") or []:
        if r.get("name") == CUSTOM_ROLE_NAME:
            s.delete("team role", repr(CUSTOM_ROLE_NAME), f"/api/team-roles/{r['id']}", check=False)
            n += 1
    return n
