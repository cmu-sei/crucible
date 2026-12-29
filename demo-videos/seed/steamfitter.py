"""Steamfitter: the scenario template "Brightwater injects", its task tree, and a scenario.

What it creates (docs/scenario.md, docs/storyboards/steamfitter.md):

- Steamfitter users for every seed user; facilitator gets the system role "Content
  Developer" (create and run their own scenarios), planner the role "Observer" (see
  `SYSTEM_ROLES` for why);
- the scenario template "Brightwater injects" (8 hours), with one VM credential and a task
  tree of attacker injects on the Brightwater plant VMs: time-triggered root tasks, follow-on
  tasks that run on the success or failure of the task above them, and a manual task the
  facilitator runs by hand (`TASKS`). Tasks pick their VMs by name pattern (`vmMask`);
- template memberships: planner is a Manager, facilitator an Observer;
- the scenario "Brightwater injects - exercise day", created from the template, on the
  Player view "Brightwater Ransomware Exercise" (ids.PLAYER_VIEW), status **ready**, with
  facilitator as a Manager and planner as an Observer.

Steamfitter picks every id itself (its create forms have no id), so objects are matched by
name: the template by `TEMPLATE_NAME`, tasks by name inside it, the scenario by
`SCENARIO_NAME`. Other seeds that need the template (Alloy) look it up with
`template_id()`, by the name in `ids.STEAMFITTER_TEMPLATE_NAME`.

The mocked stack has no VMs (the Player view has none) and no hypervisor, so when the
scenario runs, the VM tasks report that their mask matched nothing. Nothing here fakes a
result. The first time-triggered task waits five minutes (`delay_s=300`), so a scene that
starts the scenario ends before any task runs and no error result is ever on camera
(Revision 3, rule 1).

**The second template "Brightwater plant OT injects"** (`OT_TEMPLATE_NAME`), additive, for
Alloy: a shorter, control-room version of the injects for the plant team (2 hours, `OT_TASKS`:
the ransom note on the HMI, the HMI screens going blank, and the facilitator's manual power
off), with the same VM credential. Alloy's "Brightwater OT practice range" event template
(made on camera by cloning the SOC one) links it. No memberships besides the creator's (admin),
so the planner's and facilitator's lists in the Steamfitter video don't change; nothing
creates scenarios from it except Alloy launches, which Alloy's seed cleans up.

`reset()` deletes the scenario and the templates (Steamfitter deletes their tasks, results,
credentials and memberships with them).

The scenario the planner creates from the template on camera (`CAMERA_SCENARIO_NAMES`) is
deleted by every seed run and by `delete_scenario()`.

Helpers for scene setup: `delete_task()` (a task a scene adds on camera), `delete_scenario()`,
`reset_scenario()` (the scenario back to ready, with no results).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import ids
from .core import AppSeed, SeedError, differences

CLIENT = "steamfitter.ui"
SCOPE = "openid steamfitter player player-vm"

TEMPLATE_NAME = ids.STEAMFITTER_TEMPLATE_NAME
TEMPLATE_DESCRIPTION = "Attacker actions on the Brightwater plant VMs, on the exercise clock."
TEMPLATE_HOURS = 8
SCENARIO_SUFFIX = " - exercise day"
SCENARIO_NAME = TEMPLATE_NAME + SCENARIO_SUFFIX
#: The scenario the planner creates from the template on camera: Steamfitter names it
#: "<template> - <the user's name>". Not seeded; the seed deletes it (by this name only, so
#: scenarios other apps create from the template, such as Alloy's events, are left alone).
CAMERA_SCENARIO_NAMES = (TEMPLATE_NAME + " - " + ids.USERS["planner"],)
#: The Player view the scenario runs on (seed/player.py); its VMs are what the masks match.
VIEW_NAME = "Brightwater Ransomware Exercise"

# Steamfitter's built-in role ids (Steamfitter.Api.Data.Models)
SYSTEM_CONTENT_DEVELOPER = "d80b73c3-95d7-4468-8650-c62bbd082507"
ROLE_MANAGER = "1a3f26cd-9d99-4b98-b914-12931e786198"   # template and scenario
ROLE_OBSERVER = "39aa296e-05ba-4fb0-8d74-c92cf3354c6f"  # template and scenario

SYSTEM_OBSERVER = "1da3027e-725d-4753-9455-a836ed9bdb1e"

#: planner is an Observer system-wide: Steamfitter 3.11.2 answers GET /api/tasks/{id} only
#: with the ViewScenarios system permission or a *scenario* role, so a template Manager
#: without it gets 403 when they open one of the template's tasks, and the task tree spins
#: for ever (an upstream bug). The template membership (Manager) is what lets them edit.
SYSTEM_ROLES = {"planner": SYSTEM_OBSERVER, "facilitator": SYSTEM_CONTENT_DEVELOPER}
TEMPLATE_MEMBERS = {"planner": ROLE_MANAGER, "facilitator": ROLE_OBSERVER}
SCENARIO_MEMBERS = {"facilitator": ROLE_MANAGER, "planner": ROLE_OBSERVER}

#: The template's VM credential (the guest commands sign in with it).
CREDENTIAL = {"username": "mill-admin", "password": "Furnace-Line-2026",
              "description": "Local admin on the plant VMs"}


@dataclass(frozen=True)
class Task:
    key: str
    name: str
    description: str
    action: str
    vm_mask: str
    params: dict[str, str] = field(default_factory=dict)
    trigger: str = "Time"        # Time, Success, Failure, Completion, Expiration, Manual
    parent: str | None = None    # the key of the task whose outcome triggers this one
    delay_s: int = 0
    expected: str = ""
    api: str = "vm"


def _cmd(command: str, args: str) -> dict[str, str]:
    return {"CommandText": command, "CommandArgs": args, "CommandWorkDirectory": "", "TimeoutSeconds": "60"}


#: The task tree, parents before children. Names appear on camera: keep them short.
TASKS: tuple[Task, ...] = (
    Task("open-invoice", "Open the invoice attachment on OFF-WS-12",
         "The phishing email's macro runs on the accounts payable workstation.",
         "guest_process_run", "OFF-WS-12",
         _cmd(r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE",
              r"C:\Users\Public\Downloads\Invoice_0311.xlsm"),
         delay_s=300),
    Task("ransom-note", "Drop ransom note on HSM-HMI-02",
         "The ransom note appears on the hot strip mill HMI's desktop.",
         "guest_file_upload_content", "HSM-HMI-02",
         {"GuestFilePath": r"C:\Users\Public\Desktop\BWLOCK_README.txt",
          "GuestFileContent": "Your files are encrypted with .bwlock. Contact us to recover them."},
         trigger="Success", parent="open-invoice"),
    Task("retry-eng", "Open the attachment on ENG-WS-04",
         "If the office workstation is cleaned up first, the attacker tries engineering.",
         "guest_process_run", "ENG-WS-04",
         _cmd(r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE",
              r"C:\Users\Public\Downloads\Invoice_0311.xlsm"),
         trigger="Failure", parent="open-invoice"),
    Task("blank-hmis", "Blank the HMI screens",
         "Every HMI in the plant loses its display, half an hour in.",
         "guest_process_run", "HMI",
         _cmd(r"C:\Windows\System32\taskkill.exe", "/IM hmiview.exe /F"),
         delay_s=1800),
    Task("power-off", "Power off HSM-HMI-02",
         "The facilitator runs this when the plant team pulls the HMI off the network.",
         "vm_hw_power_off", "HSM-HMI-02", {}, trigger="Manual"),
)


OT_TEMPLATE_NAME = ids.STEAMFITTER_OT_TEMPLATE_NAME
OT_TEMPLATE_DESCRIPTION = "Control-room injects on the Brightwater plant HMIs, for the plant team."
OT_TEMPLATE_HOURS = 2

#: The OT template's tasks: the control-room part of TASKS, on a shorter clock.
OT_TASKS: tuple[Task, ...] = (
    Task("ot-ransom-note", "Drop ransom note on HSM-HMI-02",
         "The ransom note appears on the hot strip mill HMI's desktop.",
         "guest_file_upload_content", "HSM-HMI-02",
         {"GuestFilePath": r"C:\Users\Public\Desktop\BWLOCK_README.txt",
          "GuestFileContent": "Your files are encrypted with .bwlock. Contact us to recover them."},
         delay_s=300),
    Task("ot-blank-hmis", "Blank the HMI screens",
         "Every HMI in the plant loses its display, fifteen minutes in.",
         "guest_process_run", "HMI",
         _cmd(r"C:\Windows\System32\taskkill.exe", "/IM hmiview.exe /F"),
         delay_s=900),
    Task("ot-power-off", "Power off HSM-HMI-02",
         "The facilitator runs this when the plant team pulls the HMI off the network.",
         "vm_hw_power_off", "HSM-HMI-02", {}, trigger="Manual"),
)


def task_body(t: Task, template_id: str, parent_id: str | None) -> dict:
    return {
        "name": t.name, "description": t.description, "apiUrl": t.api, "action": t.action,
        "vmMask": t.vm_mask, "vmList": [], "actionParameters": dict(t.params),
        "expectedOutput": t.expected, "expirationSeconds": 0, "delaySeconds": t.delay_s,
        "intervalSeconds": 0, "iterations": 1, "iterationTermination": "IterationCount",
        "triggerCondition": t.trigger, "score": 0, "userExecutable": False, "repeatable": False,
        "executable": True, "scenarioTemplateId": template_id, "scenarioId": None,
        "triggerTaskId": parent_id,
    }


#: Keys compared with what the API has (it adds fields, and fills in the VM's id in the
#: action parameters when a task runs).
TASK_COMPARE = ["name", "description", "apiUrl", "action", "vmMask", "expectedOutput", "delaySeconds",
                "iterations", "triggerCondition", "userExecutable", "repeatable"]


def find_template(s: AppSeed) -> dict | None:
    items = [t for t in s.api.get("/api/scenariotemplates") or [] if t.get("name") == TEMPLATE_NAME]
    if len(items) > 1:
        raise SeedError(f"{len(items)} scenario templates are named {TEMPLATE_NAME!r}; delete the extras")
    return items[0] if items else None


def template_id(s: AppSeed) -> str | None:
    """The seeded template's id (Steamfitter picks it), or None before the first seed."""
    t = find_template(s)
    return t["id"] if t else None


def _camera_scenarios(s: AppSeed) -> None:
    items = [x for x in s.api.get("/api/scenarios") or [] if x.get("name") in CAMERA_SCENARIO_NAMES]
    s.prune("scenario", items, [], "/api/scenarios/{id}")


def find_scenario(s: AppSeed) -> dict | None:
    items = [x for x in s.api.get("/api/scenarios") or [] if x.get("name") == SCENARIO_NAME]
    for extra in items[1:]:
        s.delete("scenario", f"{SCENARIO_NAME!r} (duplicate)", f"/api/scenarios/{extra['id']}", check=False)
    return items[0] if items else None


def seed(s: AppSeed) -> None:
    users(s)
    tpl = find_template(s)
    if tpl is None:
        s.log(f"+ scenario template {TEMPLATE_NAME!r}")
        tpl = s.api.post("/api/scenariotemplates",
                         {"name": TEMPLATE_NAME, "description": TEMPLATE_DESCRIPTION, "durationHours": TEMPLATE_HOURS})
        s.stats.created += 1
    else:
        _template_fields(s, tpl)
    tid = tpl["id"]
    _memberships(s, "template", f"/api/scenariotemplates/{tid}/memberships",
                 f"/api/scenariotemplates/{tid}/memberships", "/api/scenariotemplates/memberships/{id}",
                 {"scenarioTemplateId": tid}, TEMPLATE_MEMBERS)
    cred_changed = _credential(s, tid)
    tasks_changed = _tasks(s, tid)
    _scenario(s, tid, stale=cred_changed or tasks_changed)
    _camera_scenarios(s)
    _ot_template(s)


def find_ot_template(s: AppSeed) -> dict | None:
    items = [t for t in s.api.get("/api/scenariotemplates") or [] if t.get("name") == OT_TEMPLATE_NAME]
    if len(items) > 1:
        raise SeedError(f"{len(items)} scenario templates are named {OT_TEMPLATE_NAME!r}; delete the extras")
    return items[0] if items else None


def _ot_template(s: AppSeed) -> None:
    """The plant team's template (module docstring): fields, credential and task tree."""
    body = {"name": OT_TEMPLATE_NAME, "description": OT_TEMPLATE_DESCRIPTION, "durationHours": OT_TEMPLATE_HOURS}
    tpl = find_ot_template(s)
    if tpl is None:
        s.log(f"+ scenario template {OT_TEMPLATE_NAME!r}")
        tpl = s.api.post("/api/scenariotemplates", body)
        s.stats.created += 1
    else:
        diff = differences(body, tpl)
        if diff:
            s.log(f"~ scenario template {OT_TEMPLATE_NAME!r}: {', '.join(diff)}")
            s.api.put(f"/api/scenariotemplates/{tpl['id']}",
                      {**body, "defaultVmCredentialId": tpl.get("defaultVmCredentialId")})
            s.stats.updated += 1
        else:
            s.stats.unchanged += 1
    tid = tpl["id"]
    _memberships(s, "template", f"/api/scenariotemplates/{tid}/memberships",
                 f"/api/scenariotemplates/{tid}/memberships", "/api/scenariotemplates/memberships/{id}",
                 {"scenarioTemplateId": tid}, {})
    _credential(s, tid)
    _tasks(s, tid, OT_TASKS)


def _template_fields(s: AppSeed, cur: dict) -> None:
    body = {"name": TEMPLATE_NAME, "description": TEMPLATE_DESCRIPTION, "durationHours": TEMPLATE_HOURS}
    diff = differences(body, cur)
    if not diff:
        s.stats.unchanged += 1
        return
    s.log(f"~ scenario template {TEMPLATE_NAME!r}: {', '.join(diff)}")
    s.api.put(f"/api/scenariotemplates/{cur['id']}", {**body, "defaultVmCredentialId": cur.get("defaultVmCredentialId")})
    s.stats.updated += 1


def users(s: AppSeed) -> None:
    current = {str(u["id"]).lower(): u for u in s.api.get("/api/users") or []}
    for username, name in ids.USERS.items():
        uid = ids.user_id(username)
        body = {"id": uid, "name": name}
        compare = ["name"]
        if username in SYSTEM_ROLES:
            body["roleId"] = SYSTEM_ROLES[username]
            compare.append("roleId")
        have = current.get(uid)
        if have and "roleId" not in body:
            body["roleId"] = have.get("roleId")
        s.ensure("user", username, body, existing=have, create="/api/users", update=f"/api/users/{uid}",
                 compare=compare)


def _memberships(s: AppSeed, kind: str, list_path: str, create: str, item_path: str, parent: dict,
                 members: dict[str, str]) -> None:
    current = s.api.get(list_path) or []
    by_user = {str(m.get("userId")).lower(): m for m in current if m.get("userId")}
    for user, role in members.items():
        uid = ids.user_id(user)
        have = by_user.get(uid)
        body = {**parent, "userId": uid, "roleId": role}
        if have:
            body["id"] = have["id"]
        s.ensure(f"{kind} membership", user, body, existing=have, create=create,
                 update=item_path.format(id=have["id"]) if have else None, compare=["roleId"])
    # admin keeps the Manager membership Steamfitter gives the creator; nobody else
    keep = {ids.user_id(u) for u in members} | {ids.user_id("admin")}
    s.prune(f"{kind} membership", [m for m in current if str(m.get("userId")).lower() not in keep], [],
            item_path, label=lambda m: str(m.get("userId")))


def _credential(s: AppSeed, tid: str) -> bool:
    creds = s.api.get(f"/api/scenariotemplates/{tid}/vmcredentials") or []
    have = next((c for c in creds if c.get("username") == CREDENTIAL["username"]), None)
    body = {**CREDENTIAL, "scenarioTemplateId": tid, "scenarioId": None}
    before = s.stats.changes
    cred = s.ensure("vm credential", CREDENTIAL["username"], body, existing=have, create="/api/vmcredentials",
                    update=f"/api/vmcredentials/{have['id']}" if have else None,
                    compare=["username", "password", "description"])
    s.prune("vm credential", [c for c in creds if c is not have], [], "/api/vmcredentials/{id}", label="username")
    tpl = s.api.get(f"/api/scenariotemplates/{tid}")
    if cred.get("id") and str(tpl.get("defaultVmCredentialId") or "").lower() != str(cred["id"]).lower():
        s.log(f"~ scenario template {tpl['name']!r}: default credential -> {CREDENTIAL['username']}")
        s.api.put(f"/api/scenariotemplates/{tid}",
                  {"name": tpl["name"], "description": tpl.get("description"),
                   "durationHours": tpl.get("durationHours"), "defaultVmCredentialId": cred["id"]})
        s.stats.updated += 1
    return s.stats.changes != before


def _tasks(s: AppSeed, tid: str, tasks: tuple[Task, ...] = TASKS) -> bool:
    """The task tree. Tasks whose parent link is wrong are deleted and created again (their
    subtasks go with them, and are created again too). Returns whether anything changed."""
    before = s.stats.changes
    by_key = {t.key: t for t in tasks}
    names = {t.name for t in tasks}
    current = s.api.get(f"/api/scenariotemplates/{tid}/tasks") or []
    # leftovers (a task a scene added on camera) first
    s.prune("task", [x for x in current if x.get("name") not in names], [], "/api/tasks/{id}")
    for t in tasks:
        current = {x["name"]: x for x in s.api.get(f"/api/scenariotemplates/{tid}/tasks") or []}
        parent_id = current[by_key[t.parent].name]["id"] if t.parent else None
        have = current.get(t.name)
        body = task_body(t, tid, parent_id)
        if have and str(have.get("triggerTaskId") or "").lower() != str(parent_id or "").lower():
            s.delete("task", f"{t.name!r} (wrong parent)", f"/api/tasks/{have['id']}", check=False)
            have = None
        params_differ = have is not None and any(
            str((have.get("actionParameters") or {}).get(k, "")) != v for k, v in t.params.items())
        if have and params_differ:
            s.log(f"~ task {t.name!r}: action parameters")
            s.api.put(f"/api/tasks/{have['id']}", body)
            s.stats.updated += 1
            continue
        s.ensure("task", repr(t.name), body, existing=have, create="/api/tasks",
                 update=f"/api/tasks/{have['id']}" if have else None, compare=TASK_COMPARE)
    return s.stats.changes != before


def _scenario(s: AppSeed, tid: str, stale: bool = False) -> None:
    """The scenario: created from the template, ready, with no results. A scenario that has
    run, or whose tasks no longer match the template, is created again."""
    sc = find_scenario(s)
    if sc is not None:
        why = _scenario_problem(s, sc)
        if stale:
            why = why or "the template changed"
        if why:
            s.delete("scenario", f"{SCENARIO_NAME!r} ({why})", f"/api/scenarios/{sc['id']}", check=False)
            sc = None
    if sc is None:
        s.log(f"+ scenario {SCENARIO_NAME!r}")
        sc = s.api.post(f"/api/scenariotemplates/{tid}/scenarios",
                        {"nameSuffix": SCENARIO_SUFFIX, "viewId": ids.PLAYER_VIEW})
        # the view's name, which the UI shows (creating from a template sets only its id)
        sc = s.api.put(f"/api/scenarios/{sc['id']}", _scenario_edit(sc))
        s.stats.created += 1
    else:
        s.stats.unchanged += 1
    _memberships(s, "scenario", f"/api/scenarios/{sc['id']}/memberships",
                 f"/api/scenarios/{sc['id']}/memberships", "/api/scenarios/memberships/{id}",
                 {"scenarioId": sc["id"]}, SCENARIO_MEMBERS)


def _scenario_edit(sc: dict) -> dict:
    return {"name": sc["name"], "description": sc.get("description"), "startDate": sc.get("startDate"),
            "endDate": sc.get("endDate"), "onDemand": sc.get("onDemand", True), "viewId": ids.PLAYER_VIEW,
            "view": VIEW_NAME, "defaultVmCredentialId": sc.get("defaultVmCredentialId")}


def _scenario_problem(s: AppSeed, sc: dict) -> str | None:
    if str(sc.get("status")).lower() != "ready":
        return f"status {sc.get('status')}"
    if str(sc.get("viewId") or "").lower() != ids.PLAYER_VIEW or sc.get("view") != VIEW_NAME:
        return "not on the Brightwater view"
    if s.api.get(f"/api/scenarios/{sc['id']}/results"):
        return "has results"
    names = sorted(x.get("name") for x in s.api.get(f"/api/scenarios/{sc['id']}/tasks") or [])
    if names != sorted(t.name for t in TASKS):
        return "tasks differ from the template"
    return None


def reset(s: AppSeed) -> None:
    _camera_scenarios(s)
    sc = find_scenario(s)
    if sc:
        s.delete("scenario", repr(SCENARIO_NAME), f"/api/scenarios/{sc['id']}", check=False)
    tpl = find_template(s)
    if tpl:
        s.delete("scenario template", repr(TEMPLATE_NAME), f"/api/scenariotemplates/{tpl['id']}", check=False)
    ot = find_ot_template(s)
    if ot:
        s.delete("scenario template", repr(OT_TEMPLATE_NAME), f"/api/scenariotemplates/{ot['id']}", check=False)


# -- helpers for scene setup -------------------------------------------------------------


def delete_task(s: AppSeed, name: str) -> int:
    """Delete every task named `name` in the template: what a scene that adds a task on
    camera calls in its setup(). Seeded tasks can't be deleted this way."""
    if name in {t.name for t in TASKS}:
        raise ValueError(f"{name!r} is a seeded task; use a name that is not in the seed")
    tid = template_id(s)
    if tid is None:
        return 0
    items = [x for x in s.api.get(f"/api/scenariotemplates/{tid}/tasks") or [] if x.get("name") == name]
    return s.prune("task", items, [], "/api/tasks/{id}")


def delete_scenario(s: AppSeed, name: str) -> int:
    """Delete the scenarios named `name` that a scene created on camera (only the names in
    CAMERA_SCENARIO_NAMES)."""
    if name not in CAMERA_SCENARIO_NAMES:
        raise ValueError(f"{name!r} is not a scenario a scene creates; see CAMERA_SCENARIO_NAMES")
    items = [x for x in s.api.get("/api/scenarios") or [] if x.get("name") == name]
    return s.prune("scenario", items, [], "/api/scenarios/{id}")


def reset_scenario(s: AppSeed) -> dict:
    """Put the scenario back to ready with no results (a scene starts it on camera)."""
    tid = template_id(s)
    if tid is None:
        raise SeedError(f"no scenario template {TEMPLATE_NAME!r}; run demo-videos seed --app steamfitter")
    _scenario(s, tid)
    return find_scenario(s)
