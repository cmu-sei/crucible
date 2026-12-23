"""GraySpace (simulation mode): the Brightwater enclave and the deployments the GraySpace video
starts from. Point a stack config fragment (deploy/stack/grayspace.example.yaml) at a GraySpace
in simulation mode, such as the one deploy/grayspace/ runs.

GraySpace has no Keycloak: the seed calls its Terrain API (openapi/grayspace-v1.json at
3fb894b) with the service token, `$GRAYSPACE_API_TOKEN`, else the file of that name in
`apps.grayspace.vars.secrets_dir` (a directory with one file per key, if you keep them there). Scenes sign in with GraySpace's local accounts (`admin`,
`builder`; `$GRAYSPACE_SEED_PASSWORD` or the file of that name) through `sign_in()`.

The starting state (seed/README.md, "GraySpace"):

- **Deployment `net1` "Brightwater exercise"**: the bootstrap deployment, whose core (the shipped
  `grayspace/2026.11`, scope full) is live at boot. It holds the enclave spec "brightwater" and
  one running instance of it, `bw`, for the map, instance and failure scenes. No runtime change
  is left on the core: tracked changes (interfaces shut from the map) are discarded and every
  router stopped from the UI is started again.
- **Deployment `bwr` "Brightwater rehearsal"**: an empty deployment for the build wizard (no core,
  no draft, no instance), with the same enclave spec stored so the wizard's Enclaves step lists
  it. A run that finds it used (a core, a saved draft, an instance or a job) deletes and creates
  it again: in simulation a deployment's delete always succeeds and is instant.
- `builder` has build access to both. Enclaves and instances that aren't in the seed are
  deleted from both deployments (they are the seed's containers); other deployments are left
  alone.

`reset()` destroys the `bw` instance and deletes the enclave specs in `net1`, discards its core
changes, and deletes `bwr`; `seed()` then builds everything again.

Every name here is fictional (docs/scenario.md). The shipped core serves only real TLDs, so the
enclave's domains are invented `.com` names, checked to be unregistered (NXDOMAIN) on
2026-12-08: `brightwater-steel.com` and `riverbend-courier.com`.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from .core import Api, AppSeed, HttpError, SeedError

CLIENT = None  # no Keycloak; the API gets the service token (api())
SCOPE = ""

#: The directory with the files GRAYSPACE_API_TOKEN and GRAYSPACE_SEED_PASSWORD, when the stack
#: config's apps.grayspace.vars.secrets_dir doesn't name one (None: the environment only).
SECRETS_DIR: str | None = None

CORE_VERSION = "grayspace/2026.11"
CORE_SCOPE = "full"

#: The bootstrap deployment (GRAYSPACE_BOOTSTRAP_DEPLOYMENTS, deploy/grayspace/values.yaml).
MAP_DEPLOYMENT = "net1"
MAP_NAME = "Brightwater exercise"
MAP_DESCRIPTION = "The exercise internet, with the Brightwater Steel Works enclave"
#: The empty deployment the wizard scene builds (an id matches ^[a-z][a-z0-9]{0,3}$).
WIZARD_DEPLOYMENT = "bwr"
WIZARD_NAME = "Brightwater rehearsal"
WIZARD_DESCRIPTION = "A rehearsal range for the Brightwater exercise"
DEPLOYMENTS = (MAP_DEPLOYMENT, WIZARD_DEPLOYMENT)

MEMBERS = [{"user": "builder", "access": "build"}]
USERS = ("admin", "builder")  # GRAYSPACE_SEED_USERS in deploy/grayspace/environment.sh

ENCLAVE = "brightwater"
INSTANCE = "bw"  # the instance id: the spec's prefix
DOMAIN = "brightwater-steel.com"
NEWS_DOMAIN = "riverbend-courier.com"

#: The enclave spec (examples/slices/meridian-bank.yaml's format): the mill's business site
#: on Comcast in Ashburn, a DMZ with the public web, mail and VPN portal hosts, the office LAN
#: with the file server and four office desktops (GHOSTS clients), and the "local news" site
#: on the internet, on Lumen in Ashburn. Five host types: Ubuntu LXC, Ubuntu VM, Ubuntu
#: desktop, and the GHOSTS Pandora container for the news site.
SPEC: dict[str, Any] = {
    "apiVersion": "grayspace/v1",
    "kind": "Slice",
    "slug": ENCLAVE,
    "prefix": INSTANCE,
    "description": "Brightwater Steel Works: the mill's business site, and the Riverbend Courier",
    "sites": [
        {
            "name": "mill",
            "attach": {"isp": "Comcast", "location": "Ashburn"},
            "segments": [
                {"name": "office-lan"},
                {"name": "dmz", "cidr": "192.168.30.0/24"},
            ],
        },
    ],
    "hosts": [
        {"name": "web", "segment": "dmz", "image": "grayspace-ubuntu-lxc", "roles": ["web"], "publish": True},
        {"name": "mail", "segment": "dmz", "image": "grayspace-ubuntu-lxc", "roles": ["mail"], "publish": True},
        {"name": "vpn", "segment": "dmz", "image": "grayspace-ubuntu-vm", "roles": ["web"], "publish": True,
         "labels": {"service": "vpn-portal"}},
        {"name": "files", "segment": "office-lan", "image": "grayspace-ubuntu-vm", "roles": ["file"]},
        {"name": "office", "count": 4, "segment": "office-lan", "image": "grayspace-desktop",
         "roles": ["ghosts-client"], "labels": {"ghosts.pool": "mill-office"}},
        {"name": "news", "internet": {"isp": "Lumen", "location": "Ashburn"}, "image": "ghosts-pandora",
         "env": {"MODE_TYPE": "website", "SITE_TYPE": "news", "SITE_NAME": "Riverbend Courier"}},
    ],
    "dns": {
        "domains": [
            {"domain": DOMAIN, "hosting_server": "dns-aws"},
            {"domain": NEWS_DOMAIN, "hosting_server": "dns-cloudflare"},
        ],
        "records": [
            {"name": f"www.{DOMAIN}", "host": "web"},
            {"name": f"mail.{DOMAIN}", "host": "mail"},
            {"name": f"vpn.{DOMAIN}", "host": "vpn"},
            {"name": DOMAIN, "type": "MX", "data": f"10 mail.{DOMAIN}."},
            {"name": f"www.{NEWS_DOMAIN}", "host": "news"},
        ],
    },
    "tls": [
        {"host": "web", "names": [f"www.{DOMAIN}"], "ca": "ca-graytrust"},
        {"host": "vpn", "names": [f"vpn.{DOMAIN}"], "ca": "ca-graytrust"},
        {"host": "news", "names": [f"www.{NEWS_DOMAIN}"], "ca": "ca-securesign"},
    ],
    "role_vars": {
        "web": {"site_title": "Brightwater Steel Works"},
        "mail": {"domain": DOMAIN},
        "file": {"share_name": "mill-shared"},
        # where office desktops would fetch the GHOSTS client in a real range (never reached
        # in simulation): a management name, fictional like the rest
        "ghosts-client": {
            "client_url": "http://ghosts.mgmt.example/clients/ghosts-client-universal-linux-x64.tar.gz",
            "api_url": "http://ghosts.mgmt.example:5000/api",
            "api_host": "ghosts.mgmt.example",
        },
    },
}

JOB_TIMEOUT_S = 300.0
WORKER_TIMEOUT_S = 120.0
POLL_S = 2.0
_sleep = time.sleep  # tests replace it
_clock = time.monotonic

# -- the token, the password and the API -----------------------------------------------------


def _vars(stack: Any) -> dict[str, Any]:
    cfg = (getattr(stack, "apps", None) or {}).get("grayspace")
    return dict(getattr(cfg, "vars", None) or {}) if cfg is not None else {}


def _secret(stack: Any, key: str) -> str:
    if os.environ.get(key):
        return os.environ[key]
    where = _vars(stack).get("secrets_dir") or SECRETS_DIR
    value = ""
    if where:
        try:
            value = (Path(str(where)) / key).read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
    if not value:
        raise SeedError(f"grayspace: no {key}: set ${key}"
                        + (f" or put it in {where}/{key}" if where else
                           " (or a file of that name in apps.grayspace.vars.secrets_dir)"))
    return value


def token(stack: Any) -> str:
    return _secret(stack, "GRAYSPACE_API_TOKEN")


def password(stack: Any, user: str = "builder") -> str:
    """A seed user's password (every seed user has the same one, GRAYSPACE_SEED_PASSWORD)."""
    if user not in USERS:
        raise SeedError(f"grayspace: {user!r} is not a seed user ({', '.join(USERS)})")
    return _secret(stack, "GRAYSPACE_SEED_PASSWORD")


def api(s: AppSeed) -> Api:
    """The AppSeed's API with the service token (the framework gives it none: CLIENT = None)."""
    if not getattr(s.api, "_grayspace", False):
        tok = token(s.stack)
        s.api = Api(s.api.base_url, lambda: tok, s.api._transport)
        s.api._grayspace = True
    return s.api


def dpath(deployment: str, path: str) -> str:
    """A path on one deployment's worker (the control plane forwards /deployments/<id>/...)."""
    return f"/deployments/{deployment}/{path.lstrip('/')}"


def _request(s: AppSeed, method: str, path: str, body: Any = None, *, missing_ok: bool = False,
             retry_s: float = 0.0) -> Any:
    """A call that waits (up to `retry_s`) while a worker is starting (503)."""
    deadline = _clock() + retry_s
    while True:
        try:
            return api(s).request(method, path, body, missing_ok=missing_ok)
        except HttpError as e:
            if e.status != 503 or _clock() >= deadline:
                raise
        _sleep(POLL_S)


# -- jobs ------------------------------------------------------------------------------


def wait_job(s: AppSeed, deployment: str, job: dict[str, Any] | str, what: str,
             timeout_s: float = JOB_TIMEOUT_S) -> dict[str, Any]:
    """Poll a job until it ends; raise unless it succeeded."""
    jid = job if isinstance(job, str) else job["id"]
    deadline = _clock() + timeout_s
    while True:
        rec = _request(s, "GET", dpath(deployment, f"/api/v1/jobs/{jid}"), retry_s=WORKER_TIMEOUT_S)
        state = rec.get("state")
        if state == "succeeded":
            return rec
        if state in ("failed", "cancelled"):
            raise SeedError(f"{what}: job {jid} {state} at stage {rec.get('stage')}: {rec.get('error')}")
        if _clock() >= deadline:
            raise SeedError(f"{what}: job {jid} still {state} (stage {rec.get('stage')}) after {timeout_s:.0f} s")
        _sleep(POLL_S)


# -- deployments -------------------------------------------------------------------------


def deployments(s: AppSeed) -> dict[str, dict[str, Any]]:
    return {d["id"]: d for d in _request(s, "GET", "/api/v1/deployments", retry_s=WORKER_TIMEOUT_S) or []}


def wait_worker(s: AppSeed, deployment: str) -> dict[str, Any]:
    deadline = _clock() + WORKER_TIMEOUT_S
    while True:
        d = _request(s, "GET", f"/api/v1/deployments/{deployment}")
        state = (d.get("worker") or {}).get("state")
        if state == "running":
            return d
        if state == "crashed" or _clock() >= deadline:
            raise SeedError(f"deployment {deployment}: worker {state}: {(d.get('worker') or {}).get('error')}")
        _sleep(POLL_S)


def _members(d: dict[str, Any]) -> list[dict[str, str]]:
    return sorted(({"user": m.get("user"), "access": m.get("access")} for m in d.get("members") or []),
                  key=lambda m: m["user"] or "")


def ensure_members(s: AppSeed, deployment: str, d: dict[str, Any]) -> None:
    want = sorted(MEMBERS, key=lambda m: m["user"])
    if _members(d) == want:
        s.stats.unchanged += 1
        return
    s.log(f"~ deployment {deployment} members: {_members(d)} -> {want}")
    _request(s, "PUT", f"/api/v1/deployments/{deployment}/members", {"members": want})
    s.stats.updated += 1


def _core_status(d: dict[str, Any]) -> str:
    return str(((d.get("core") or d.get("base") or {}).get("status")) or "not_deployed")


def used(d: dict[str, Any]) -> list[str]:
    """Why a wizard deployment isn't fresh any more (empty: it is)."""
    out = []
    if _core_status(d) != "not_deployed":
        out.append(f"core {_core_status(d)}")
    summary = d.get("summary") or {}
    if (summary.get("draft") or {}).get("saved"):
        out.append("a saved draft")
    if summary.get("instances_live") or summary.get("instances_failed"):
        out.append("instances")
    job = summary.get("active_job") or {}
    if job and not job.get("finished"):
        out.append(f"a {job.get('kind') or 'running'} job")
    return out


def create_wizard_deployment(s: AppSeed) -> dict[str, Any]:
    body = {"id": WIZARD_DEPLOYMENT, "name": WIZARD_NAME, "description": WIZARD_DESCRIPTION,
            "placement": {"connection": "simulated"}, "options": {"player": False}}
    _request(s, "POST", "/api/v1/deployments", body)
    return wait_worker(s, WIZARD_DEPLOYMENT)


def delete_deployment(s: AppSeed, deployment: str, label: str) -> None:
    _request(s, "DELETE", f"/api/v1/deployments/{deployment}", missing_ok=True)
    s.log(f"- deployment {deployment} {label}")
    s.stats.deleted += 1


# -- enclaves and instances ------------------------------------------------------------


def validate_enclave(s: AppSeed, deployment: str, spec: dict[str, Any] = SPEC, *, core: bool = True) -> list[dict]:
    """The spec's findings as the instance `bw` (whose own prefix, hostnames and DNS names
    don't count as taken), against the deployed core or, for the wizard's deployment that has
    none yet (`core=False`), the shipped core it will deploy. Raises on errors."""
    slug = spec["slug"]
    query = f"instance={spec['prefix']}" + ("" if core else f"&core={CORE_VERSION}&scope={CORE_SCOPE}")
    res = _request(s, "POST", dpath(deployment, f"/api/v1/enclaves/{slug}/validate?{query}"), spec,
                   retry_s=WORKER_TIMEOUT_S) or {}
    findings = res.get("findings") or []
    errors = [f for f in findings if f.get("severity") == "error"]
    if errors or res.get("valid") is False:
        detail = "; ".join(f"{f.get('code')} at {f.get('path')}: {f.get('message')}" for f in errors[:5])
        raise SeedError(f"enclave {slug} in {deployment} is not valid: {detail or res}")
    return findings


def put_enclave(s: AppSeed, deployment: str, spec: dict[str, Any] = SPEC, *, core: bool = True) -> str:
    """Validate the spec (validate_enclave), then store it. The store is content-addressed:
    the same spec again is no new version (`created: false`). Returns its version."""
    slug = spec["slug"]
    validate_enclave(s, deployment, spec, core=core)
    res = _request(s, "PUT", dpath(deployment, f"/api/v1/enclaves/{slug}"), spec, retry_s=WORKER_TIMEOUT_S) or {}
    if res.get("created"):
        s.log(f"+ enclave '{slug}' in {deployment} ({str(res.get('version'))[:19]})")
        s.stats.created += 1
    else:
        s.stats.unchanged += 1
    return str(res.get("version") or "")


def instances(s: AppSeed, deployment: str) -> dict[str, dict[str, Any]]:
    items = _request(s, "GET", dpath(deployment, "/api/v1/instances"), retry_s=WORKER_TIMEOUT_S) or []
    return {i["id"]: i for i in items}


def _enclave_ref(inst: dict[str, Any]) -> dict[str, Any]:
    return inst.get("enclave") or inst.get("slice") or {}


def destroy_instance(s: AppSeed, deployment: str, iid: str, why: str = "") -> bool:
    """Destroy one instance and wait; False if there was nothing to destroy."""
    inst = _request(s, "GET", dpath(deployment, f"/api/v1/instances/{iid}"), missing_ok=True)
    if inst is None or inst.get("state") == "destroyed":
        return False
    if inst.get("state") == "destroying":
        _wait_state(s, deployment, iid, "destroyed")
    else:
        try:
            res = _request(s, "DELETE", dpath(deployment, f"/api/v1/instances/{iid}"))
        except HttpError as e:
            if e.status != 409:
                raise
            res = None  # being destroyed already
        if res and res.get("job"):
            wait_job(s, deployment, res["job"], f"destroy instance {iid}")
        else:
            _wait_state(s, deployment, iid, "destroyed")
    s.log(f"- instance {iid} in {deployment}{why}")
    s.stats.deleted += 1
    return True


def _wait_state(s: AppSeed, deployment: str, iid: str, state: str) -> None:
    deadline = _clock() + JOB_TIMEOUT_S
    while True:
        inst = _request(s, "GET", dpath(deployment, f"/api/v1/instances/{iid}"), missing_ok=True)
        if inst is None or inst.get("state") == state:
            return
        if _clock() >= deadline:
            raise SeedError(f"instance {iid} in {deployment}: still {inst.get('state')}, not {state}")
        _sleep(POLL_S)


def ensure_instance(s: AppSeed, deployment: str, version: str) -> None:
    """One `ready` instance of the enclave at `version`: created if missing, rebuilt if it
    failed or was built from another version."""
    inst = _request(s, "GET", dpath(deployment, f"/api/v1/instances/{INSTANCE}"), missing_ok=True)
    state = (inst or {}).get("state")
    if state in ("creating", "updating", "pending", "queued"):
        _wait_state(s, deployment, INSTANCE, "ready")
        inst = _request(s, "GET", dpath(deployment, f"/api/v1/instances/{INSTANCE}"), missing_ok=True)
        state = (inst or {}).get("state")
    ref = _enclave_ref(inst or {})
    if inst is not None and state == "ready" and ref.get("slug") == ENCLAVE and (not version or ref.get("version") == version):
        s.stats.unchanged += 1
        return
    if inst is not None and state not in (None, "destroyed"):
        why = f" (rebuilt: {state}, from {ref.get('slug')} {str(ref.get('version'))[:19]})"
        destroy_instance(s, deployment, INSTANCE, why)
    res = _request(s, "POST", dpath(deployment, "/api/v1/instances"),
                   {"enclave": ENCLAVE, "version": version or None, "prefix": INSTANCE})
    wait_job(s, deployment, res["job"], f"create instance {INSTANCE}")
    s.log(f"+ instance {INSTANCE} of '{ENCLAVE}' in {deployment}")
    s.stats.created += 1


def prune_enclaves(s: AppSeed, deployment: str, keep: tuple[str, ...] = (ENCLAVE,),
                   why: str = " (not in the seed)") -> None:
    """Delete the enclave specs that aren't in `keep` (and their instances first)."""
    items = _request(s, "GET", dpath(deployment, "/api/v1/enclaves"), retry_s=WORKER_TIMEOUT_S) or []
    live = instances(s, deployment)
    for e in items:
        slug = e.get("slug")
        if not slug or slug == "base" or e.get("kind") == "base" or slug in keep:
            continue
        for iid, inst in live.items():
            if _enclave_ref(inst).get("slug") == slug:
                destroy_instance(s, deployment, iid, f" (of '{slug}'){why}")
        _request(s, "DELETE", dpath(deployment, f"/api/v1/enclaves/{slug}"), missing_ok=True)
        s.log(f"- enclave '{slug}' in {deployment}{why}")
        s.stats.deleted += 1


def prune_instances(s: AppSeed, deployment: str, keep: tuple[str, ...] = (INSTANCE,)) -> None:
    for iid, inst in instances(s, deployment).items():
        if iid not in keep and inst.get("state") != "destroyed":
            destroy_instance(s, deployment, iid, " (not in the seed)")


# -- the core's runtime state -------------------------------------------------------------


def discard_changes(s: AppSeed, deployment: str = MAP_DEPLOYMENT) -> None:
    """Undo tracked core changes (an interface shut from the map, link conditions)."""
    ch = _request(s, "GET", dpath(deployment, "/api/v1/changes"), missing_ok=True, retry_s=WORKER_TIMEOUT_S) or {}
    n = len(ch.get("changes") or [])
    if not n:
        s.stats.unchanged += 1
        return
    _request(s, "POST", dpath(deployment, "/api/v1/changes/discard"))
    s.log(f"~ core of {deployment}: {n} tracked change(s) discarded")
    s.stats.updated += 1


def start_routers(s: AppSeed, deployment: str = MAP_DEPLOYMENT) -> None:
    """Start every core router or host stopped from the UI (a router failure scene)."""
    items = _request(s, "GET", dpath(deployment, "/api/v1/containers"), missing_ok=True, retry_s=WORKER_TIMEOUT_S) or []
    if isinstance(items, dict):
        items = items.get("containers") or items.get("items") or []
    stopped = [c for c in items if isinstance(c, dict) and c.get("status") == "stopped"]
    for c in stopped:
        name = c.get("hostname") or c.get("name")
        _request(s, "POST", dpath(deployment, f"/api/v1/containers/{name}/start"))
        s.log(f"~ {name} in {deployment}: started")
        s.stats.updated += 1
    if not stopped:
        s.stats.unchanged += 1


def ensure_core(s: AppSeed, d: dict[str, Any]) -> None:
    """The map deployment's core is live; deploy it again if someone destroyed it."""
    if _core_status(d) not in ("not_deployed", "destroyed", "failed"):
        s.stats.unchanged += 1
        return
    res = _request(s, "POST", dpath(MAP_DEPLOYMENT, "/api/v1/core/deploy"),
                   {"version": CORE_VERSION, "scope": CORE_SCOPE}, retry_s=WORKER_TIMEOUT_S)
    wait_job(s, MAP_DEPLOYMENT, (res or {}).get("job") or res, f"deploy the core of {MAP_DEPLOYMENT}")
    s.log(f"+ core {CORE_VERSION} ({CORE_SCOPE}) in {MAP_DEPLOYMENT}")
    s.stats.created += 1


# -- seed and reset ---------------------------------------------------------------------------


def seed(s: AppSeed) -> None:
    api(s)
    have = deployments(s)
    # the map deployment: the bootstrap one, renamed, its core as deployed, the enclave running
    if MAP_DEPLOYMENT not in have:
        raise SeedError(f"no deployment {MAP_DEPLOYMENT}: GraySpace bootstraps it "
                        "(GRAYSPACE_BOOTSTRAP_DEPLOYMENTS=net1, deploy/grayspace/values.yaml)")
    d = have[MAP_DEPLOYMENT]
    s.ensure("deployment", f"{MAP_DEPLOYMENT} '{MAP_NAME}'", {"name": MAP_NAME, "description": MAP_DESCRIPTION},
             existing=d, create="/api/v1/deployments", update=f"/api/v1/deployments/{MAP_DEPLOYMENT}",
             update_method="PATCH")
    ensure_members(s, MAP_DEPLOYMENT, d)
    ensure_core(s, d)
    discard_changes(s, MAP_DEPLOYMENT)
    start_routers(s, MAP_DEPLOYMENT)
    prune_enclaves(s, MAP_DEPLOYMENT)
    prune_instances(s, MAP_DEPLOYMENT)
    version = put_enclave(s, MAP_DEPLOYMENT)
    ensure_instance(s, MAP_DEPLOYMENT, version)

    # the wizard's deployment: empty but for the enclave spec
    w = have.get(WIZARD_DEPLOYMENT)
    if w is not None and used(w):
        delete_deployment(s, WIZARD_DEPLOYMENT, f"(used: {', '.join(used(w))}; made again)")
        w = None
    if w is None:
        w = create_wizard_deployment(s)
        s.log(f"+ deployment {WIZARD_DEPLOYMENT} '{WIZARD_NAME}'")
        s.stats.created += 1
    else:
        s.ensure("deployment", f"{WIZARD_DEPLOYMENT} '{WIZARD_NAME}'",
                 {"name": WIZARD_NAME, "description": WIZARD_DESCRIPTION}, existing=w,
                 create="/api/v1/deployments", update=f"/api/v1/deployments/{WIZARD_DEPLOYMENT}",
                 update_method="PATCH")
    ensure_members(s, WIZARD_DEPLOYMENT, w)
    prune_enclaves(s, WIZARD_DEPLOYMENT)
    put_enclave(s, WIZARD_DEPLOYMENT, core=False)


def reset(s: AppSeed) -> None:
    api(s)
    have = deployments(s)
    if MAP_DEPLOYMENT in have:
        for iid, inst in instances(s, MAP_DEPLOYMENT).items():
            if inst.get("state") != "destroyed":
                destroy_instance(s, MAP_DEPLOYMENT, iid)
        prune_enclaves(s, MAP_DEPLOYMENT, keep=(), why="")
        discard_changes(s, MAP_DEPLOYMENT)
        start_routers(s, MAP_DEPLOYMENT)
    if WIZARD_DEPLOYMENT in have:
        delete_deployment(s, WIZARD_DEPLOYMENT, f"'{WIZARD_NAME}'")


# -- scene helpers ------------------------------------------------------------------------------


def reset_wizard(s: AppSeed) -> None:
    """The wizard's deployment back to empty, for a take of the wizard scene."""
    api(s)
    w = deployments(s).get(WIZARD_DEPLOYMENT)
    if w is not None and used(w):
        delete_deployment(s, WIZARD_DEPLOYMENT, f"(used: {', '.join(used(w))}; made again)")
        w = None
    if w is None:
        w = create_wizard_deployment(s)
        s.stats.created += 1
    ensure_members(s, WIZARD_DEPLOYMENT, w)
    prune_enclaves(s, WIZARD_DEPLOYMENT)
    put_enclave(s, WIZARD_DEPLOYMENT, core=False)


def reset_core(s: AppSeed) -> None:
    """The map deployment's core as deployed: tracked changes discarded, routers started."""
    api(s)
    discard_changes(s, MAP_DEPLOYMENT)
    start_routers(s, MAP_DEPLOYMENT)


#: The UI's sign-in page (grayspace-web frontend, auth/SignInPage.tsx at 3fb894b).
SIGNIN_PATH = "/signin"
USERNAME = "input#username"
PASSWORD = "input#password"
SUBMIT = "button[type=submit]"


def sign_in(page: Any, stack: Any, user: str = "builder", path: str = "/", timeout_s: float = 30.0) -> None:
    """Sign `user` in to GraySpace through its sign-in page, off camera (in a scene's setup()),
    then open `path`. GraySpace keeps the session in the tab's sessionStorage, so the scene's
    page itself must sign in: the recorder's Keycloak `login:` doesn't apply to it."""
    base = stack.resolve(stack.app("grayspace").base_url).rstrip("/")
    pw = password(stack, user)
    page.goto(base + SIGNIN_PATH, wait_until="domcontentloaded", timeout=timeout_s * 1000)
    page.locator(USERNAME).wait_for(state="visible", timeout=timeout_s * 1000)
    page.locator(USERNAME).fill(user)
    page.locator(PASSWORD).fill(pw)
    page.locator(SUBMIT).click()
    page.wait_for_url(lambda url: SIGNIN_PATH not in url, timeout=timeout_s * 1000)
    if path:
        page.goto(base + "/" + path.lstrip("/"), wait_until="domcontentloaded", timeout=timeout_s * 1000)
