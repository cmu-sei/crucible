"""Alloy: the event template "Brightwater SOC practice range".

What it creates (docs/storyboards/alloy.md):

- Alloy users for every seed user, with no system role (`admin` is Alloy's Administrator
  already; a published template is open to every signed-in user);
- the event template "Brightwater SOC practice range" (fixed id), published, 4 hours, linking
  the Player view template "Brightwater Exercise Template" (ids.PLAYER_TEMPLATE_VIEW,
  seed/player.py), the Caster directory "team-range" (ids.CASTER_DIRECTORY) and the
  Steamfitter scenario template "Brightwater injects" (Steamfitter picks its ids, so it's
  looked up by name through Alloy's own list, ids.STEAMFITTER_TEMPLATE_NAME).

Every run ends and deletes the events of the seeded template and of the templates the video
makes on camera (the launches of earlier takes; any other event is left alone), deletes what
launches left in the other apps (`clear_launches`: their
Steamfitter scenarios, which stay "ended" after an end, and any Player view copy or Caster
workspace an interrupted launch or end left), and deletes the templates the video makes on
camera (`CAMERA_TEMPLATE_NAMES`: the clone of the seeded template, before and after it's
renamed). `reset()` also deletes the seeded template. No seeded object in Player, Caster or
Steamfitter is written. A Player view template or Steamfitter template that doesn't exist yet (a fresh stack seeds
alloy first) is left unlinked with a log line, and the next run links it.

A launch works end to end: Alloy copies the Player view (it
needs the view's default team, set by seed/player.py), plans and applies a new workspace in
"team-range" (its variables have defaults, seed/caster.py), and starts a scenario from the
Steamfitter template, in about 12 s.

Alloy's template dialog names a Player view only when it is a Player view template
(`isTemplate`) that the signed-in user is a member of: Alloy's `GET /api/views` returns
Player's `GET /api/users/{id}/views` for that user (the views where they're on a team), and
the UI keeps the templates. The exercise view "Brightwater Ransomware Exercise" is neither
for `admin`, so a template on it showed its id. The template links the view template
instead, which has `admin` on its Admin team (seed/player.py); a launch copies it, with its
teams and applications, and Alloy puts the user who launched on SOC, its default team.

The admin's clone on camera ("Brightwater OT practice range", `CAMERA_TEMPLATE_NAME`) is the
plant team's shorter version: 2 hours and the Steamfitter template "Brightwater plant OT
injects" (ids.STEAMFITTER_OT_TEMPLATE_NAME, seed/steamfitter.py) instead of the SOC injects.
"""

from __future__ import annotations

import time
from typing import Any

from . import ids
from .core import Api, AppSeed, SeedError, Tokens

CLIENT = "alloy.ui"
#: Alloy forwards the user's token to Player, Caster and Steamfitter, so it needs their audiences.
SCOPE = "openid alloy player player-vm caster steamfitter"

TEMPLATE_ID = ids.seed_id("alloy", "eventtemplate", "soc-practice")
TEMPLATE_NAME = "Brightwater SOC practice range"
#: Alloy's admin list cuts descriptions at about 80 characters: keep it shorter.
TEMPLATE_DESCRIPTION = "Your own copy of the Brightwater exercise for the SOC team."
TEMPLATE_HOURS = 4

#: The template the admin makes on camera (videos/alloy, scene "new-template"): Alloy's Clone
#: names the copy "<name> - clone", and the scene renames it.
CAMERA_TEMPLATE_NAME = "Brightwater OT practice range"
CLONE_NAME = TEMPLATE_NAME + " - clone"
#: What the scene changes in the clone: the plant team's version is shorter and runs the
#: control-room injects.
CAMERA_TEMPLATE_DESCRIPTION = "A shorter, control-room version of the exercise for the Plant OT team."
CAMERA_TEMPLATE_HOURS = 2
CAMERA_TEMPLATE_NAMES = (CAMERA_TEMPLATE_NAME, CLONE_NAME)

def users(s: AppSeed) -> None:
    have = {str(u["id"]).lower(): u for u in s.api.get("/api/users") or []}
    for username, name in ids.USERS.items():
        uid = ids.user_id(username)
        body = {"id": uid, "name": name, "roleId": None}
        s.ensure("user", username, body, existing=have.get(uid), create="/api/users",
                 update=f"/api/users/{uid}", compare=["name", "roleId"])


def scenario_template_id(s: AppSeed) -> str | None:
    """Steamfitter's "Brightwater injects", as Alloy lists it (Steamfitter picks its ids)."""
    for t in s.api.get("/api/scenariotemplates") or []:
        if t.get("name") == ids.STEAMFITTER_TEMPLATE_NAME:
            return str(t["id"]).lower()
    return None


def view_template_id(s: AppSeed) -> str | None:
    """The Player view template, if Player has it (Alloy refuses a template on a view it
    can't find). Without the Player API in the stack config (unit tests), assumed there."""
    pl = _other_api(s, "player")
    if pl is None or pl.find(f"/api/views/{ids.PLAYER_TEMPLATE_VIEW}") is not None:
        return ids.PLAYER_TEMPLATE_VIEW
    return None


def template_body(s: AppSeed) -> dict[str, Any]:
    stid = scenario_template_id(s)
    if stid is None:
        s.log(f"! Steamfitter template {ids.STEAMFITTER_TEMPLATE_NAME!r} not found yet: left unlinked")
    vid = view_template_id(s)
    if vid is None:
        s.log(f"! Player view template {ids.PLAYER_TEMPLATE_VIEW} not found yet (seed player): left unlinked")
    return {"id": TEMPLATE_ID, "name": TEMPLATE_NAME, "description": TEMPLATE_DESCRIPTION,
            "durationHours": TEMPLATE_HOURS, "viewId": vid, "directoryId": ids.CASTER_DIRECTORY,
            "scenarioTemplateId": stid, "isPublished": True, "useDynamicHost": False}


#: Event statuses after which Alloy does nothing more with an event.
DONE = ("Ended", "Expired", "Failed")
#: Statuses of an event that is running or on its way there: End it before deleting it, so
#: Alloy destroys its range and deletes its view copy.
RUNNING = ("Active",)


def _other_api(s: AppSeed, app: str) -> Api | None:
    """Another app's API as the seed user (None when the stack config doesn't have the app,
    as in unit tests)."""
    from . import api_url, client_scope, module
    if s.stack is None or app not in s.stack.apps:
        return None
    mod = module(app)
    client, scope = client_scope(s.stack, app, mod)
    transport = s.api._transport  # noqa: SLF001 - the same HTTP layer
    tokens = Tokens(s.stack, transport)
    return Api(api_url(s.stack, app), lambda: tokens.get(client, scope), transport)


def launch_names() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Name prefixes of what a launch makes: Player views "<template> - <user>" and
    Steamfitter scenarios "<scenario template>- <user>" (Alloy's own spelling, no space before
    the dash, unlike Steamfitter's "<template> - <user>")."""
    views = tuple(f"{n} - " for n in (TEMPLATE_NAME, *CAMERA_TEMPLATE_NAMES))
    scenarios = tuple(f"{n}- " for n in (ids.STEAMFITTER_TEMPLATE_NAME, ids.STEAMFITTER_OT_TEMPLATE_NAME))
    return views, scenarios


def end_event(s: AppSeed, event: dict[str, Any], timeout_s: float = 180) -> dict[str, Any]:
    """End a running event (Alloy destroys the range and deletes the view copy) and wait."""
    eid = event["id"]
    if event.get("status") not in DONE:
        if event.get("status") not in RUNNING:  # still launching or ending: let it get there
            event = wait_event(s, eid, (*DONE, *RUNNING), timeout_s)
        if event.get("status") in RUNNING:
            s.log(f"~ event {event.get('name')!r}: end")
            s.api.request("DELETE", f"/api/events/{eid}/end")
            event = wait_event(s, eid, DONE, timeout_s)
    return event


def demo_template_ids(s: AppSeed) -> set[str]:
    """The ids of the demo's event templates: the seeded one, and the ones the video makes on
    camera (CAMERA_TEMPLATE_NAMES), looked up by name."""
    out = {TEMPLATE_ID}
    for t in s.api.get("/api/eventtemplates") or []:
        if t.get("name") in CAMERA_TEMPLATE_NAMES:
            out.add(str(t["id"]).lower())
    return out


def delete_events(s: AppSeed) -> int:
    """End and delete the events of the demo's templates (demo_template_ids: the launches of
    earlier takes), then delete what those launches left in the other apps (clear_launches).
    Any other event is someone else's, on a shared Alloy: left alone. Returns how many events
    were deleted."""
    n = 0
    left: dict[str, set[str]] = {"view": set(), "workspace": set(), "scenario": set()}
    mine = demo_template_ids(s)
    for e in s.api.get("/api/events") or []:
        if str(e.get("eventTemplateId") or "").lower() not in mine:
            continue
        e = end_event(s, e)
        for kind in left:
            if e.get(f"{kind}Id"):
                left[kind].add(str(e[f"{kind}Id"]).lower())
        s.delete("event", repr(e.get("name")), f"/api/events/{e['id']}", check=False)
        n += 1
    clear_launches(s, left)
    return n


def clear_launches(s: AppSeed, ids_left: dict[str, set[str]] | None = None) -> int:
    """Delete what launches leave behind outside Alloy: their Steamfitter scenarios (ending an
    event leaves its scenario "ended"), and any Player view copy or Caster workspace an
    interrupted launch or end didn't remove. Matched by the ids the events had and by the
    names Alloy gives them; never a seeded object. Returns how many were deleted."""
    ids_left = ids_left or {}
    view_prefixes, scenario_prefixes = launch_names()
    n = 0

    def gone(kind: str, label: str, api: Api, path: str) -> None:
        nonlocal n
        api.delete(path)
        s.log(f"- {kind} {label} (left by a launch)")
        s.stats.deleted += 1
        n += 1

    sf = _other_api(s, "steamfitter")
    if sf is not None:
        for sc in sf.get("/api/scenarios") or []:
            sid, name = str(sc.get("id")).lower(), str(sc.get("name") or "")
            if sid in ids_left.get("scenario", ()) or name.startswith(scenario_prefixes):
                gone("Steamfitter scenario", repr(name), sf, f"/api/scenarios/{sc['id']}")
    pl = _other_api(s, "player")
    if pl is not None:
        for v in pl.get("/api/views") or []:
            vid, name = str(v.get("id")).lower(), str(v.get("name") or "")
            if vid in (ids.PLAYER_VIEW, ids.PLAYER_TEMPLATE_VIEW):
                continue
            if vid in ids_left.get("view", ()) or name.startswith(view_prefixes):
                gone("Player view", repr(name), pl, f"/api/views/{v['id']}")
    ca = _other_api(s, "caster")
    if ca is not None:
        from . import caster
        seeded = {name for name, _n in caster.WORKSPACES.values()}
        for w in ca.get(f"/api/directories/{ids.CASTER_DIRECTORY}/workspaces") or []:
            wid, name = str(w.get("id")).lower(), str(w.get("name") or "")
            if name in seeded:
                continue
            if wid in ids_left.get("workspace", ()) or _is_launch_workspace(name):
                gone("Caster workspace", repr(name), ca, f"/api/workspaces/{w['id']}")
    return n


def _is_launch_workspace(name: str) -> bool:
    """Alloy names a launch's workspace "<username>-<user id>"."""
    return any(name.lower().endswith("-" + ids.user_id(u)) for u in ids.USERS)


def delete_camera_template(s: AppSeed, names: tuple[str, ...] = CAMERA_TEMPLATE_NAMES) -> int:
    """Delete the template(s) the video creates on camera. Refuses the seeded name."""
    if TEMPLATE_NAME in names:
        raise ValueError(f"{TEMPLATE_NAME!r} is the seeded template")
    items = [t for t in s.api.get("/api/eventtemplates") or [] if t.get("name") in names]
    return s.prune("event template", items, [TEMPLATE_ID], "/api/eventtemplates/{id}")


def seed(s: AppSeed) -> None:
    users(s)
    delete_events(s)
    delete_camera_template(s)
    s.ensure_by_id("event template", repr(TEMPLATE_NAME), template_body(s),
                   path=f"/api/eventtemplates/{TEMPLATE_ID}", create="/api/eventtemplates",
                   compare=["name", "description", "durationHours", "viewId", "directoryId",
                            "scenarioTemplateId", "isPublished", "useDynamicHost"])
    # no per-template members: admin needs none, and the template is public
    s.prune("template membership", s.api.get(f"/api/eventtemplates/{TEMPLATE_ID}/memberships") or [], [],
            "/api/eventtemplates/memberships/{id}", label=lambda m: str(m.get("userId")))


def reset(s: AppSeed) -> None:
    delete_events(s)
    delete_camera_template(s)
    s.delete("event template", repr(TEMPLATE_NAME), f"/api/eventtemplates/{TEMPLATE_ID}")


# -- scene helpers ----------------------------------------------------------------------

def events(s: AppSeed, status: str | None = None) -> list[dict[str, Any]]:
    """The events of the seeded template (with `status`: only those, e.g. "Failed")."""
    out = [e for e in s.api.get(f"/api/eventtemplates/{TEMPLATE_ID}/events") or []]
    return [e for e in out if status is None or e.get("status") == status]


def launch_as(stack: Any, user: str) -> dict[str, Any]:
    """Launch the seeded template as `user` (the scene's participant), off camera."""
    from . import api_url, client_scope
    from .core import Api, Tokens, urllib_transport
    client, scope = client_scope(stack, "alloy")
    tokens = Tokens(stack, urllib_transport, user)
    api = Api(api_url(stack, "alloy"), lambda: tokens.get(client, scope), urllib_transport)
    return api.post(f"/api/eventtemplates/{TEMPLATE_ID}/events") or {}


def wait_event(s: AppSeed, event_id: str, statuses: tuple[str, ...], timeout_s: float = 240) -> dict[str, Any]:
    """Poll an event until its status is one of `statuses`. A launch takes about 12 s to
    Active (Planning at 2 s, Applying at 6 s), and ending it about as long."""
    deadline = time.monotonic() + timeout_s
    while True:
        e = s.api.get(f"/api/events/{event_id}") or {}
        if e.get("status") in statuses:
            return e
        if time.monotonic() > deadline:
            raise SeedError(f"event {event_id} still {e.get('status')!r} after {timeout_s:.0f} s")
        time.sleep(1)


def active_event(stack: Any, s: AppSeed, user: str = "soc-1") -> dict[str, Any]:
    """The seeded template's active event owned by `user`, launched (off camera) if there
    isn't one, for scenes that start from a launched event. Any other event of the demo's
    templates is ended and deleted first (delete_events)."""
    uid = ids.user_id(user)
    mine = [e for e in events(s) if str(e.get("userId")).lower() == uid and e.get("status") not in DONE]
    if mine:
        e = mine[0]
        if e.get("status") not in RUNNING:
            e = wait_event(s, e["id"], (*DONE, *RUNNING))
        if e.get("status") in RUNNING:
            return e
    delete_events(s)
    e = launch_as(stack, user)
    e = wait_event(s, e["id"], (*DONE, *RUNNING))
    if e.get("status") not in RUNNING:
        raise SeedError(f"the launch as {user} ended {e.get('status')!r}: {e.get('errorMessage')}")
    return e
