"""TopoMojo: the workspace "Brightwater HMI forensics", its VM templates, challenge document
and questions, and the users who author and play it.

What it creates (docs/scenario.md, docs/storyboards/topomojo.md):

- three published **stock templates** (no workspace): `hmi-station`, `eng-workstation` and
  `analyst-kit`, the base images an author links into a workspace;
- the workspace "Brightwater HMI forensics" (ids.TOPOMOJO_WORKSPACE), audience `everyone`
  (so any signed-in user can launch it as a gamespace), 60 minutes per gamespace, with:
  - three linked VM templates on the network `ot-lan`: `hsm-hmi-02` (the HMI that went
    dark), `eng-ws-03` (the engineering workstation) and `analyst` (the player's
    forensics workstation);
  - the challenge document (markdown, `DOCUMENT`), with a cut line: the part above it is the
    preview a player sees before launching;
  - the challenge: two variants with the same three questions and different evidence and
    answers (`VARIANTS`); a gamespace draws one at random;
  - planner as the workspace's manager (the author on camera);
- a second, short workspace "Ransom note triage" (`RANSOM_ID`, audience `everyone`, 30
  minutes) for the transforms beat: one linked template `hsm-hmi-02` whose guest settings
  carry `recovery_id=##recovery_id##`, and a challenge with the transform
  `recovery_id = hex:8` used in its note text and as its one answer, so every gamespace
  gets its own recovery ID (and answer). It's separate because Gameboard's seed and video
  solve the HMI workspace with its fixed three answers;
- TopoMojo user records for planner (role Creator, so it can author workspaces) and the
  participants (role User). `admin` is an administrator through Keycloak already.

The `gameboard.engine` service user ("Gameboard", the account Gameboard calls TopoMojo with,
which the deployment makes) is never touched: it isn't in `USERS`, and nothing here lists users to prune them.

TopoMojo picks workspace and linked-template ids itself, except when it imports a
workspace (admin upload of a `_data.json`, TransferService), which keeps the ids it's given.
So the seed imports the workspace with its fixed id, its templates and its workers once,
and keeps it in line through the normal API afterwards. A seeded template that has gone
missing can only come back through an import, so then the workspace is rebuilt.

Inside the workspace, templates that aren't in the seed (one an author added on camera)
are deleted, and so are workers other than the seeded ones.

`reset()` ends the workspaces' gamespaces and deletes the workspaces (TopoMojo removes their
templates, workers and documents). The stock templates stay.

Helpers for scene setup (seed/README.md): `end_gamespaces()`, `delete_templates_named()`,
`reset_workers()`.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from . import ids
from .core import AppSeed, HttpError, SeedError

CLIENT = "topomojo.ui"
SCOPE = "openid topomojo"

WORKSPACE_ID = ids.TOPOMOJO_WORKSPACE
WORKSPACE_NAME = "Brightwater HMI forensics"
AUTHOR = "planner"
#: Fixed so the "created" date on camera doesn't move between takes.
WHEN_CREATED = "2026-11-17T14:00:00+00:00"

# TopoMojo enums (TopoMojo.Api: Permission, UserRole)
PERMISSION_MANAGER = 0xFF
ROLE_USER, ROLE_CREATOR = "user", "creator"


def _tid(kind: str, key: str) -> str:
    """Template ids: TopoMojo writes them as 32 hex digits without dashes."""
    return uuid.UUID(ids.seed_id("topomojo", kind, key)).hex


@dataclass(frozen=True)
class Stock:
    key: str
    name: str
    description: str


@dataclass(frozen=True)
class Linked:
    key: str
    name: str
    parent: str        # a Stock key
    description: str
    networks: str = "ot-lan"
    guestinfo: str = ""


STOCK: tuple[Stock, ...] = (
    Stock("hmi-station", "hmi-station", "Operator HMI station for the mill lines"),
    Stock("eng-workstation", "eng-workstation", "Engineering workstation with the HMI project tools"),
    Stock("analyst-kit", "analyst-kit", "Forensics workstation with disk and log tools"),
)

TEMPLATES: tuple[Linked, ...] = (
    Linked("hsm-hmi-02", "hsm-hmi-02", "hmi-station", "Hot strip mill HMI, as the operators left it"),
    Linked("eng-ws-03", "eng-ws-03", "eng-workstation", "Engineering workstation that pushes HMI updates"),
    Linked("analyst", "analyst", "analyst-kit", "The player's forensics workstation"),
)


def stock_id(key: str) -> str:
    return _tid("stock-template", key)


def template_id(key: str) -> str:
    return _tid("template", key)


WORKSPACE_DESCRIPTION = "Trace how ransomware reached the hot strip mill HMI."

DOCUMENT = """\
# Brightwater HMI forensics

Overnight, the operator screens on the hot strip mill went dark. The HMI **HSM-HMI-02**
showed a ransom note, and the crew moved the line to manual control.

Your job is to work out how the ransomware got onto the HMI.

| Machine | What it is |
|---|---|
| hsm-hmi-02 | The HMI, as the operators left it |
| eng-ws-03 | The engineering workstation that pushes HMI updates |
| analyst | Your forensics workstation |

<!-- cut -->

## What to do

1. Read the file audit excerpt below. The plant team pulled it from the HMI.
2. Find the file that started the encryption, and where it came from.
3. Answer the three questions at the bottom of the page.
"""


@dataclass(frozen=True)
class Variant:
    file: str
    source: str
    started: str       # when the files were renamed: the answer
    early: str         # when the program started, a minute earlier: the video's first try
    evidence: str


VARIANTS: tuple[Variant, ...] = (
    Variant("hsm_patch.exe", "ENG-WS-03", "02:14", "02:13", """\
```
02:09:41  SMB write   C:\\HMI\\Updates\\hsm_patch.exe   from ENG-WS-03
02:13:58  Process     hsm_patch.exe started by svc_hmi
02:14:03  File rename C:\\HMI\\Screens\\line2.scr -> line2.scr.locked
```"""),
    Variant("recipe_sync.exe", "ENG-WS-03", "01:57", "01:56", """\
```
01:52:17  SMB write   C:\\HMI\\Recipes\\recipe_sync.exe   from ENG-WS-03
01:56:40  Process     recipe_sync.exe started by svc_hmi
01:57:12  File rename C:\\HMI\\Screens\\coiler.scr -> coiler.scr.locked
```"""),
)

#: (question, example, weight, grader); the answers come from the variant.
QUESTIONS: tuple[tuple[str, str, float, str], ...] = (
    ("Which file started the encryption?", "name.exe", 0.4, "MatchAlpha"),
    ("Which machine copied it to the HMI?", "HOST-NAME", 0.3, "MatchAlpha"),
    ("At what time did encryption start?", "hh:mm", 0.3, "Match"),
)

MAX_ATTEMPTS = 3

#: TopoMojo user records: username -> role. Only planner needs more than the default.
USERS: dict[str, str] = {
    "planner": ROLE_CREATOR,
    "facilitator": ROLE_USER,
    **{u: ROLE_USER for _, (_, _, members) in ids.TEAMS.items() for u in members},
}


def first_try(v: Variant) -> str:
    """The wrong time the player gives first in the video: when the program started."""
    return v.early


def answers(v: Variant) -> tuple[str, str, str]:
    return (v.file, v.source, v.started)


def variant_text(v: Variant) -> str:
    return "### File audit excerpt from HSM-HMI-02\n\n" + v.evidence + "\n"


def challenge_spec() -> dict[str, Any]:
    """The ChallengeSpec as TopoMojo stores it (camelCase JSON)."""
    return {
        "text": "",
        "maxPoints": 100,
        "maxAttempts": MAX_ATTEMPTS,
        "transforms": [],
        "variants": [{
            "text": "",
            "iso": None,
            "sections": [{
                "name": "Questions",
                "preReqPrevSection": 0,
                "preReqTotal": 0,
                "score": 0,
                "text": variant_text(v),
                "questions": [{
                    "text": q, "hint": "", "answer": a, "example": ex, "weight": w,
                    "penalty": 0, "grader": g, "hidden": False,
                } for (q, ex, w, g), a in zip(QUESTIONS, answers(v), strict=True)],
            }],
        } for v in VARIANTS],
    }


# -- the transforms lab ------------------------------------------------------------------

RANSOM_ID = uuid.UUID(ids.seed_id("topomojo", "workspace", "ransom-note-triage")).hex
RANSOM_NAME = "Ransom note triage"
RANSOM_DESCRIPTION = "Report the recovery ID from the ransom note on the HMI."
#: The transform: TopoMojo replaces ##recovery_id## with 8 random hex digits per gamespace.
TRANSFORM_KEY, TRANSFORM_VALUE = "recovery_id", "hex:8"
TOKEN = f"##{TRANSFORM_KEY}##"

RANSOM_TEMPLATES: tuple[Linked, ...] = (
    Linked("ransom-hmi", "hsm-hmi-02", "hmi-station", "The HMI showing the ransom note",
           guestinfo=f"# shown in the ransom note at boot\n{TRANSFORM_KEY}={TOKEN}"),
)

RANSOM_DOCUMENT = """\
# Ransom note triage

The operator screen **HSM-HMI-02** is showing a ransom note. Before anyone touches the
machine, the incident team needs the note's recovery ID to open a case.

| Machine | What it is |
|---|---|
| hsm-hmi-02 | The HMI showing the ransom note |

<!-- cut -->

## What to do

Read the note on the HMI and enter its recovery ID below.
"""

RANSOM_QUESTION = "What recovery ID does the note give?"


def ransom_note() -> str:
    return ("### Ransom note on HSM-HMI-02\n\n```\nYOUR FILES HAVE BEEN ENCRYPTED.\n"
            f"Recovery ID: {TOKEN}\nSend this ID to get your screens back.\n```\n")


def ransom_spec() -> dict[str, Any]:
    return {
        "text": "", "maxPoints": 100, "maxAttempts": MAX_ATTEMPTS,
        "transforms": [{"key": TRANSFORM_KEY, "value": TRANSFORM_VALUE}],
        "variants": [{
            "text": "", "iso": None,
            "sections": [{
                "name": "Questions", "preReqPrevSection": 0, "preReqTotal": 0, "score": 0,
                "text": ransom_note(),
                "questions": [{"text": RANSOM_QUESTION, "hint": "", "answer": TOKEN,
                               "example": "8 hex digits", "weight": 1, "penalty": 0,
                               "grader": "MatchAlpha", "hidden": False}],
            }],
        }],
    }


@dataclass(frozen=True)
class Lab:
    """A seeded workspace: what the import, the API updates and the comparisons need."""
    id: str
    name: str
    description: str
    tags: str
    duration: int
    templates: tuple[Linked, ...]
    document: str
    spec: Any                  # () -> ChallengeSpec


def _labs() -> tuple[Lab, ...]:
    return (
        Lab(WORKSPACE_ID, WORKSPACE_NAME, WORKSPACE_DESCRIPTION, "ot forensics", 60,
            TEMPLATES, DOCUMENT, challenge_spec),
        Lab(RANSOM_ID, RANSOM_NAME, RANSOM_DESCRIPTION, "ot triage", 30,
            RANSOM_TEMPLATES, RANSOM_DOCUMENT, ransom_spec),
    )


def lab(workspace_id: str = WORKSPACE_ID) -> Lab:
    return next(x for x in _labs() if x.id == workspace_id)


def workspace_body(w: Lab | None = None) -> dict[str, Any]:
    """ChangedWorkspace (the admin's PUT /api/workspace/priv)."""
    w = w or lab()
    return {
        "id": w.id, "name": w.name, "description": w.description,
        "tags": w.tags, "author": ids.USERS[AUTHOR], "audience": "everyone",
        "templateScope": "", "templateLimit": 5, "durationMinutes": w.duration,
    }


def template_body(t: Linked) -> dict[str, Any]:
    """ChangedTemplate (PUT /api/template)."""
    return {"id": template_id(t.key), "name": t.name, "description": t.description,
            "networks": t.networks, "iso": "", "isHidden": False, "guestinfo": t.guestinfo,
            "replicas": 1, "variant": 0}


def workers() -> list[dict[str, Any]]:
    return [{"SubjectId": ids.user_id(AUTHOR), "SubjectName": ids.USERS[AUTHOR],
             "Permission": PERMISSION_MANAGER}]


def import_data(w: Lab | None = None) -> list[dict[str, Any]]:
    """The `_data.json` TopoMojo's import reads: its Data.Workspace entities, PascalCase."""
    w = w or lab()
    b = workspace_body(w)
    return [{
        "Id": w.id, "Name": b["name"], "Description": b["description"],
        "Tags": b["tags"], "Author": b["author"], "Audience": b["audience"],
        "TemplateScope": "", "TemplateLimit": b["templateLimit"],
        "DurationMinutes": b["durationMinutes"], "WhenCreated": WHEN_CREATED,
        "LastActivity": WHEN_CREATED, "Challenge": json.dumps(w.spec()),
        "Workers": [{**x, "WorkspaceId": w.id} for x in workers()],
        "Templates": [{
            "Id": template_id(t.key), "Name": t.name, "Description": t.description,
            "Networks": t.networks, "Guestinfo": t.guestinfo, "ParentId": stock_id(t.parent),
            "IsLinked": True, "Replicas": 1, "Variant": 0, "WorkspaceId": w.id,
            "WhenCreated": WHEN_CREATED,
        } for t in w.templates],
    }]


def multipart(name: str, filename: str, content: bytes, content_type: str) -> tuple[str, bytes]:
    boundary = "demo-videos-" + uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; "
            f"filename=\"{filename}\"\r\nContent-Type: {content_type}\r\n\r\n").encode()
    body += content + f"\r\n--{boundary}--\r\n".encode()
    return f"multipart/form-data; boundary={boundary}", body


def _upload(s: AppSeed, w: Lab | None = None) -> Any:
    ctype, body = multipart("files", "_data.json", json.dumps(import_data(w)).encode(), "application/json")
    api = s.api
    url = api.url("/api/admin/upload")
    status, raw = api._transport("POST", url, {"Authorization": f"Bearer {api._token()}",
                                              "Content-Type": ctype, "Accept": "application/json"}, body)
    if status >= 400:
        raise HttpError("POST", url, status, raw)
    result = json.loads(raw) if raw.strip() else []
    if not any(str(r).startswith("Success") for r in result):
        raise SeedError(f"TopoMojo didn't import the workspace: {result}")
    return result


def find(s: AppSeed, path: str) -> Any:
    """GET, or None when the object doesn't exist: TopoMojo's validators answer 400
    `ResourceNotFound` for an unknown id, and some routes 404."""
    try:
        return s.api.find(path)
    except HttpError as e:
        if e.status == 400 and b"ResourceNotFound" in e.body:
            return None
        raise


# -- seed and reset ----------------------------------------------------------------------


def seed(s: AppSeed) -> None:
    users(s)
    stock(s)
    for w in _labs():
        workspace(s, w)


def reset(s: AppSeed) -> None:
    for w in _labs():
        _reset_one(s, w)


def _reset_one(s: AppSeed, w: Lab) -> None:
    if find(s, f"/api/workspace/{w.id}") is None:
        return
    s.api.request("DELETE", f"/api/workspace/{w.id}/games", missing_ok=True)
    s.delete("workspace", f"'{w.name}'", f"/api/workspace/{w.id}", check=False)


def users(s: AppSeed) -> None:
    have = {u["id"]: u for u in s.api.get("/api/users?take=200") or []}
    for user, role in USERS.items():
        uid = ids.user_id(user)
        body = {"id": uid, "name": ids.USERS[user], "role": role}
        s.ensure("user", user, body, existing=have.get(uid), create="/api/user",
                 update="/api/user", update_method="POST", compare=["name", "role"])


def stock(s: AppSeed) -> None:
    for t in STOCK:
        tid = stock_id(t.key)
        existing = find(s, f"/api/template-detail/{tid}")
        body = {"id": tid, "name": t.name, "description": t.description, "audience": "",
                "networks": "lan", "guestinfo": "", "isPublished": True}
        if existing is None:
            s.ensure("stock template", t.name, {**body, "detail": ""}, existing=None,
                     create="/api/template-detail")
            continue
        s.ensure("stock template", t.name, {**body, "detail": existing.get("detail")},
                 existing=existing, create="/api/template-detail", update="/api/template-detail",
                 compare=["name", "description", "networks", "isPublished"])


def workspace(s: AppSeed, w: Lab | None = None) -> None:
    w = w or lab()
    ws = find(s, f"/api/workspace/{w.id}")
    if ws is not None:
        have = {t["id"]: t for t in ws.get("templates") or []}
        missing = [t.name for t in w.templates if template_id(t.key) not in have]
        if missing:
            s.log(f"~ workspace '{w.name}': template(s) {', '.join(missing)} missing, rebuilding")
            _reset_one(s, w)
            s.stats.deleted -= 1      # counted as one update below
            s.stats.created -= 1
            s.stats.updated += 1
            ws = None
    if ws is None:
        s.log(f"+ workspace '{w.name}' (imported, with {len(w.templates)} template(s))")
        _upload(s, w)
        s.stats.created += 1
        ws = s.api.get(f"/api/workspace/{w.id}")
    s.ensure("workspace", f"'{w.name}'", workspace_body(w), existing=ws,
             create="/api/workspace", update="/api/workspace/priv")
    _templates(s, w, ws)
    _document(s, w)
    _challenge(s, w)
    _workers(s, w, ws)


def _templates(s: AppSeed, w: Lab, ws: dict[str, Any]) -> None:
    have = {t["id"]: t for t in ws.get("templates") or []}
    for t in w.templates:
        tid = template_id(t.key)
        s.ensure("template", t.name, template_body(t), existing=have.get(tid),
                 create="/api/template", update="/api/template",
                 compare=["name", "description", "networks", "guestinfo", "isHidden", "replicas",
                          "variant"])
    s.prune("template", have.values(), [template_id(t.key) for t in w.templates], "/api/template/{id}")


def _document(s: AppSeed, w: Lab) -> None:
    have = s.api.get(f"/api/document/{w.id}") or ""
    if have.replace("\r\n", "\n") == w.document:
        s.stats.unchanged += 1
        return
    s.log(f"~ document of '{w.name}'")
    s.api.put(f"/api/document/{w.id}", w.document)
    s.stats.updated += 1


def _normal(spec: dict[str, Any]) -> Any:
    """The parts of a ChallengeSpec the seed owns, for comparing."""
    return {
        "maxAttempts": spec.get("maxAttempts"), "maxPoints": spec.get("maxPoints"),
        "transforms": [(t.get("key"), t.get("value")) for t in spec.get("transforms") or []],
        "variants": [{
            "text": v.get("text") or "",
            "sections": [{
                "name": x.get("name"),
                "text": x.get("text") or "",
                "questions": [(q.get("text"), q.get("answer"), q.get("example"),
                               round(float(q.get("weight") or 0), 3), str(q.get("grader")).lower())
                              for q in x.get("questions") or []],
            } for x in v.get("sections") or []],
        } for v in spec.get("variants") or []],
    }


def _challenge(s: AppSeed, w: Lab) -> None:
    want = w.spec()
    have = s.api.get(f"/api/challenge/{w.id}") or {}
    if _normal(have) == _normal(want):
        s.stats.unchanged += 1
        return
    s.log(f"~ challenge of '{w.name}'")
    s.api.put(f"/api/challenge/{w.id}", want)
    s.stats.updated += 1


def _workers(s: AppSeed, w: Lab, ws: dict[str, Any]) -> None:
    keep = {ids.user_id(AUTHOR)}
    have = {x["subjectId"]: x for x in ws.get("workers") or []}
    for sid, x in have.items():
        if sid not in keep:
            s.api.request("DELETE", f"/api/workspace/{w.id}/worker/{sid}", missing_ok=True)
            s.log(f"- worker {x.get('subjectName') or sid} (not in the seed)")
            s.stats.deleted += 1
    if ids.user_id(AUTHOR) in have:
        s.stats.unchanged += 1
    else:
        # a missing author can only come back through an import
        s.log(f"~ workspace '{w.name}': author missing, rebuilding")
        _reset_one(s, w)
        _upload(s, w)
        s.stats.updated += 1


# -- scene helpers ------------------------------------------------------------------------


def end_gamespaces(s: AppSeed, user: str | None = None, workspace_id: str = WORKSPACE_ID) -> int:
    """Delete gamespaces of a workspace (the HMI one by default): all of them, or only those
    `user` plays in. Returns how many."""
    if user is None:
        games = s.api.request("DELETE", f"/api/workspace/{workspace_id}/games", missing_ok=True) or []
        return len(games)
    uid = ids.user_id(user)
    n = 0
    for g in s.api.get("/api/gamespaces?filter=all&take=500") or []:
        if g.get("workspaceId") != workspace_id:
            continue
        players = g.get("players") or []
        if any(p.get("subjectId") == uid for p in players) or g.get("managerId") == uid:
            s.api.request("DELETE", f"/api/gamespace/{g['id']}", missing_ok=True)
            n += 1
    return n


def delete_templates_named(s: AppSeed, prefix: str) -> int:
    """Delete the workspace's templates whose name starts with `prefix` (one an author
    added on camera). Refuses a seeded name."""
    if any(t.name.startswith(prefix) for t in TEMPLATES):
        raise SeedError(f"{prefix!r} matches a seeded template")
    ws = s.api.get(f"/api/workspace/{WORKSPACE_ID}")
    n = 0
    for t in ws.get("templates") or []:
        if t["name"].startswith(prefix):
            s.api.request("DELETE", f"/api/template/{t['id']}", missing_ok=True)
            n += 1
    return n


def reset_workers(s: AppSeed, workspace_id: str = WORKSPACE_ID) -> None:
    """Remove every worker but the author (a collaborator who joined on camera)."""
    _workers(s, lab(workspace_id), s.api.get(f"/api/workspace/{workspace_id}"))
