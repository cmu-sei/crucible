"""The GraySpace seed (seed/grayspace.py) against an in-memory fake of GraySpace's control plane
and its simulated deployments (Terrain API, openapi/grayspace-v1.json at 3fb894b).

The fake keeps what the seed relies on: deployments (the bootstrap `net1` with its core live,
others empty), per-deployment enclave stores that are content-addressed (`created: false` for
the same spec), validation as an instance, instances built by jobs, the simulated containers and
tracked core changes. The live run is against a scratch GraySpace (seed/README.md, "GraySpace")."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import urllib.parse
from types import SimpleNamespace

import pytest

from demo_videos import seeding
from demo_videos.stack import parse as parse_stack

from .conftest import REPO

seed = seeding.package(REPO)
from seed import grayspace as gs  # noqa: E402

BASE = "http://grayspace.test"
STACK = parse_stack({"apps": {"grayspace": {"base_url": BASE, "vars": {"api_url": BASE}}}}, "<test>")
TOKEN = "gs_test_token"
IMAGES = {"grayspace-alpine", "grayspace-desktop", "grayspace-ubuntu-lxc", "grayspace-ubuntu-vm", "ghosts-pandora"}
ROLES = {"web", "mail", "file", "dns", "ad-dc", "ghosts-client"}
#: ISPs and locations of the shipped grayspace/2026.11 core that have a customer network
#: (tests/golden/tfvars-full.json at 3fb894b); only the ones the seed uses
ATTACH = {("Comcast", "Ashburn"), ("Comcast", "Chicago"), ("Comcast", "New York"), ("Lumen", "Ashburn"),
          ("Lumen", "Chicago"), ("Lumen", "New York")}
TLDS = {"com", "net", "org", "gov", "mil", "ru", "cn", "jp", "kr", "sg", "io", "au", "br", "mx", "ar", "ai"}
HOSTING = {"dns-aws", "dns-namecheap", "dns-ovh", "dns-cloudflare", "dns-alibaba"}
CAS = {"ca-graytrust", "ca-securesign", "ca-netcert", "ca-cyberlock"}


def version(spec):
    return "sha256:" + hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class FakeGraySpace:
    def __init__(self):
        self.deployments: dict[str, dict] = {}
        self.workers: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.jobs = 0
        self.add_deployment("net1", "net1", core="healthy")

    def add_deployment(self, did, name, core="not_deployed"):
        self.deployments[did] = {"id": did, "name": name, "description": "", "members": [],
                                 "worker": {"state": "running"}, "core": {"status": core},
                                 "summary": {"draft": {"saved": False}, "instances_live": 0, "active_job": None}}
        self.workers[did] = {"enclaves": {}, "instances": {}, "jobs": {}, "changes": [],
                             "containers": [{"name": "lum-seo", "status": "running"},
                                            {"name": "com-ash", "status": "running"}] if core != "not_deployed" else []}

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and "/validate" not in c[1]]

    def job(self, w, kind):
        self.jobs += 1
        j = {"id": f"job{self.jobs}", "kind": kind, "state": "succeeded", "stage": "ready"}
        w["jobs"][j["id"]] = j
        return j

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        u = urllib.parse.urlparse(url)
        assert u.netloc == "grayspace.test", url
        assert headers.get("Authorization") == f"Bearer {TOKEN}", headers
        data = json.loads(body) if body else None
        try:
            status, obj = self.route(method, u.path, urllib.parse.parse_qs(u.query), data)
        except KeyError:
            return 404, b'{"detail":"not found"}'
        return status, (json.dumps(obj).encode() if obj is not None else b"")

    # -- routes ----------------------------------------------------------------------

    def route(self, method, path, q, data):
        if path == "/api/v1/deployments":
            if method == "GET":
                return 200, [self.summary(d) for d in self.deployments.values()]
            assert data["id"] not in self.deployments
            assert re.match(r"^[a-z][a-z0-9]{0,3}$", data["id"])
            self.add_deployment(data["id"], data["name"])
            self.deployments[data["id"]]["description"] = data.get("description", "")
            return 201, self.summary(self.deployments[data["id"]])
        m = re.match(r"^/api/v1/deployments/([^/]+)(/members)?$", path)
        if m:
            d = self.deployments[m.group(1)]
            if m.group(2):
                d["members"] = data["members"]
                return 200, self.summary(d)
            if method == "GET":
                return 200, self.summary(d)
            if method == "PATCH":
                d.update({k: v for k, v in data.items() if k in ("name", "description")})
                return 200, self.summary(d)
            if method == "DELETE":
                del self.deployments[m.group(1)], self.workers[m.group(1)]
                return 204, None
        m = re.match(r"^/deployments/([^/]+)(/.*)$", path)
        if not m:
            raise KeyError(path)
        did, rest = m.groups()
        w = self.workers[did]
        if rest == "/api/v1/enclaves":
            return 200, [{"slug": "base", "kind": "base"}] + [{"slug": k, "latest": v["version"]} for k, v in w["enclaves"].items()]
        m = re.match(r"^/api/v1/enclaves/([^/]+)(/validate)?$", rest)
        if m:
            slug = m.group(1)
            if m.group(2):
                findings = self.validate(did, data, q)
                return 200, {"valid": not any(f["severity"] == "error" for f in findings), "findings": findings}
            if method == "PUT":
                v = version(data)
                created = w["enclaves"].get(slug, {}).get("version") != v
                w["enclaves"][slug] = {"version": v, "spec": copy.deepcopy(data)}
                return 200, {"slug": slug, "version": v, "created": created, "findings": []}
            if method == "DELETE":
                if any(i["state"] != "destroyed" and i["enclave"]["slug"] == slug for i in w["instances"].values()):
                    return 409, {"detail": "has live instances"}
                del w["enclaves"][slug]
                return 204, None
            return 200, w["enclaves"][slug]
        if rest == "/api/v1/instances":
            if method == "GET":
                return 200, list(w["instances"].values())
            e = w["enclaves"][data["enclave"]]
            iid = data["prefix"]
            assert w["instances"].get(iid, {}).get("state") in (None, "destroyed"), "live instance"
            w["instances"][iid] = {"id": iid, "state": "ready", "enclave": {"slug": data["enclave"], "version": e["version"]},
                                   "hosts": [], "sites": []}
            self.deployments[did]["summary"]["instances_live"] += 1
            return 202, {"instance": iid, "job": self.job(w, "create_instance")}
        m = re.match(r"^/api/v1/instances/([^/]+)$", rest)
        if m:
            inst = w["instances"][m.group(1)]
            if method == "DELETE":
                if inst["state"] == "destroyed":
                    return 409, {"detail": "already destroyed"}
                inst["state"] = "destroyed"
                self.deployments[did]["summary"]["instances_live"] -= 1
                return 202, {"instance": inst["id"], "job": self.job(w, "destroy_instance")}
            return 200, inst
        m = re.match(r"^/api/v1/jobs/([^/]+)$", rest)
        if m:
            return 200, w["jobs"][m.group(1)]
        if rest == "/api/v1/changes":
            return 200, {"count": len(w["changes"]), "changes": w["changes"]}
        if rest == "/api/v1/changes/discard":
            w["changes"] = []
            return 200, {"applied": True}
        if rest == "/api/v1/containers":
            return 200, w["containers"]
        m = re.match(r"^/api/v1/containers/([^/]+)/(start|stop)$", rest)
        if m:
            c = next(c for c in w["containers"] if c["name"] == m.group(1))
            c["status"] = "running" if m.group(2) == "start" else "stopped"
            return 200, {"status": "success"}
        if rest == "/api/v1/core/deploy":
            self.deployments[did]["core"]["status"] = "healthy"
            return 202, self.job(w, "deploy_base")
        raise KeyError(rest)

    def summary(self, d):
        return copy.deepcopy(d)

    def validate(self, did, spec, q):
        """A small part of GraySpace's plan checks: what the seed's spec must get right."""
        f = []
        if not q.get("core") and self.deployments[did]["core"]["status"] == "not_deployed":
            f.append({"code": "INVALID_SPEC", "severity": "error", "path": "", "message": "No core is deployed"})
        for i, h in enumerate(spec["hosts"]):
            if h["image"] not in IMAGES:
                f.append({"code": "UNKNOWN_IMAGE", "severity": "error", "path": f"hosts[{i}].image", "message": h["image"]})
            for r in h.get("roles", []):
                if r not in ROLES:
                    f.append({"code": "UNKNOWN_ROLE", "severity": "error", "path": f"hosts[{i}].roles", "message": r})
        for i, d in enumerate(spec["dns"]["domains"]):
            if d["domain"].rsplit(".", 1)[-1] not in TLDS:
                f.append({"code": "UNKNOWN_TLD", "severity": "error", "path": f"dns.domains[{i}]", "message": d["domain"]})
        # an instance with the spec's prefix holds its names, unless validated as that instance
        live = self.workers[did]["instances"].get(spec["prefix"], {})
        if live.get("state") not in (None, "destroyed") and q.get("instance") != [spec["prefix"]]:
            f.append({"code": "PREFIX_TAKEN", "severity": "error", "path": "prefix", "message": spec["prefix"]})
        return f


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setenv("GRAYSPACE_API_TOKEN", TOKEN)
    monkeypatch.setattr(gs, "_sleep", lambda s: None)
    return FakeGraySpace()


def run(fake, reset=False):
    logs: list[str] = []
    (result,) = seed.run(STACK, ["grayspace"], reset=reset, transport=fake, log=logs.append)
    assert result.ok, "\n".join(logs)
    return result, logs


# -- the spec ---------------------------------------------------------------------------------


def hostnames(spec):
    out = [f"{spec['prefix']}-{site['name']}-edge" for site in spec["sites"]]
    for h in spec["hosts"]:
        n = h.get("count")
        out += [f"{spec['prefix']}-{h['name']}-{i:02d}" for i in range(1, n + 1)] if n else [f"{spec['prefix']}-{h['name']}"]
    return out


def test_spec_is_the_brightwater_business_site():
    spec = gs.SPEC
    assert spec["apiVersion"] == "grayspace/v1" and spec["kind"] == "Slice" and spec["slug"] == gs.ENCLAVE
    assert re.match(r"^[a-z][a-z0-9]{0,7}$", spec["prefix"]) and spec["prefix"] == gs.INSTANCE
    by_name = {h["name"]: h for h in spec["hosts"]}
    # web, mail, file server and VPN portal hosts, office desktops with the GHOSTS-client role
    assert {"web", "mail", "files", "vpn", "office", "news"} == set(by_name)
    assert by_name["office"]["roles"] == ["ghosts-client"] and by_name["office"]["count"] >= 2
    assert by_name["files"]["roles"] == ["file"] and by_name["mail"]["roles"] == ["mail"]
    assert by_name["vpn"]["labels"]["service"] == "vpn-portal"
    # several host types and roles
    assert len({h["image"] for h in spec["hosts"]}) >= 3 and {h["image"] for h in spec["hosts"]} <= IMAGES
    assert len({r for h in spec["hosts"] for r in h.get("roles", [])}) >= 4
    # the local news site is an internet host, not on the mill's site
    assert "internet" in by_name["news"] and "segment" not in by_name["news"]
    assert by_name["news"]["env"]["SITE_TYPE"] == "news"
    # attached to ISPs of the shipped core
    attach = [(s["attach"]["isp"], s["attach"]["location"]) for s in spec["sites"]]
    attach.append((by_name["news"]["internet"]["isp"], by_name["news"]["internet"]["location"]))
    assert set(attach) <= ATTACH and len({isp for isp, _ in attach}) >= 2
    assert {d["hosting_server"] for d in spec["dns"]["domains"]} <= HOSTING
    assert {t["ca"] for t in spec["tls"]} <= CAS
    # role_vars the roles require
    assert {"client_url", "api_url"} <= set(spec["role_vars"]["ghosts-client"])
    assert all(len(n) <= 63 for n in hostnames(spec))
    segments = {seg["name"] for s in spec["sites"] for seg in s["segments"]}
    assert all(h["segment"] in segments for h in spec["hosts"] if "segment" in h)


FICTIONAL_DOMAINS = {gs.DOMAIN, gs.NEWS_DOMAIN}


def test_every_name_is_fictional():
    """docs/scenario.md: invented names only. The core serves real TLDs only, so the domains are
    invented .com names (checked unregistered, seed/grayspace.py), and management names .example."""
    assert FICTIONAL_DOMAINS == {"brightwater-steel.com", "riverbend-courier.com"}
    text = json.dumps(gs.SPEC)
    for name in re.findall(r"[a-z0-9.-]+\.(?:com|net|org|io|example)\b", text):
        assert name.endswith(tuple(FICTIONAL_DOMAINS)) or name.endswith(".example"), name
    for d in gs.SPEC["dns"]["domains"]:
        assert d["domain"] in FICTIONAL_DOMAINS
    for r in gs.SPEC["dns"]["records"]:
        assert r["name"].rstrip(".").endswith(tuple(FICTIONAL_DOMAINS))
    assert "Brightwater" in gs.SPEC["description"] and "Riverbend Courier" in text
    assert gs.MAP_NAME.startswith("Brightwater") and gs.WIZARD_NAME.startswith("Brightwater")


def test_deployment_ids_and_stack_fragment():
    for did in gs.DEPLOYMENTS:
        assert re.match(r"^[a-z][a-z0-9]{0,3}$", did)
    import yaml

    example = REPO / "deploy" / "stack" / "grayspace.example.yaml"
    if not example.is_file():
        pytest.skip("deploy/stack/grayspace.example.yaml is missing")
    frag = yaml.safe_load(example.read_text())
    app = frag["apps"]["grayspace"]
    for key, want in (("map_deployment", gs.MAP_DEPLOYMENT), ("wizard_deployment", gs.WIZARD_DEPLOYMENT)):
        assert app.get("vars", {}).get(key, want) == want
    assert app.get("login_path", gs.SIGNIN_PATH) == gs.SIGNIN_PATH
    values = REPO / "deploy" / "grayspace" / "values.yaml"
    if values.is_file():
        text = values.read_text()
        assert f"GRAYSPACE_BOOTSTRAP_DEPLOYMENTS: {gs.MAP_DEPLOYMENT}" in text
        for user in gs.USERS:
            assert f"{user}:{user}" in text  # GRAYSPACE_SEED_USERS name:role


# -- seed, again, reset --------------------------------------------------------------------------


def test_seed_then_again_is_no_change(fake):
    first, logs = run(fake)
    assert first.stats.changes > 0
    d = fake.deployments
    assert d["net1"]["name"] == gs.MAP_NAME and d["net1"]["members"] == gs.MEMBERS
    assert d["bwr"]["name"] == gs.WIZARD_NAME and d["bwr"]["members"] == gs.MEMBERS
    assert d["bwr"]["core"]["status"] == "not_deployed"
    net1, bwr = fake.workers["net1"], fake.workers["bwr"]
    assert set(net1["enclaves"]) == {gs.ENCLAVE} and set(bwr["enclaves"]) == {gs.ENCLAVE}
    assert net1["instances"]["bw"]["state"] == "ready"
    assert net1["instances"]["bw"]["enclave"]["version"] == net1["enclaves"][gs.ENCLAVE]["version"]
    assert not bwr["instances"]
    fake.calls.clear()
    second, logs = run(fake)
    assert second.stats.changes == 0, logs
    assert fake.writes() == [("PUT", f"{BASE}/deployments/net1/api/v1/enclaves/brightwater"),
                             ("PUT", f"{BASE}/deployments/bwr/api/v1/enclaves/brightwater")]


def test_reset_then_seed_builds_it_again(fake):
    run(fake)
    v = fake.workers["net1"]["enclaves"][gs.ENCLAVE]["version"]
    res, logs = run(fake, reset=True)
    assert any("- instance bw in net1" in line for line in logs)
    assert any("- deployment bwr" in line for line in logs)
    assert fake.workers["net1"]["instances"]["bw"]["state"] == "ready"
    assert fake.workers["net1"]["enclaves"][gs.ENCLAVE]["version"] == v
    assert run(fake)[0].stats.changes == 0


def test_a_used_wizard_deployment_is_made_again(fake):
    run(fake)
    fake.deployments["bwr"]["core"]["status"] = "healthy"  # the wizard deployed it
    fake.workers["bwr"]["enclaves"]["scratch"] = {"version": "x", "spec": {}}
    res, logs = run(fake)
    assert any("- deployment bwr" in line and "core healthy" in line for line in logs), logs
    assert fake.deployments["bwr"]["core"]["status"] == "not_deployed"
    assert set(fake.workers["bwr"]["enclaves"]) == {gs.ENCLAVE}
    fake.deployments["bwr"]["summary"]["draft"]["saved"] = True
    assert gs.used(fake.deployments["bwr"]) == ["a saved draft"]
    run(fake)
    assert not gs.used(fake.deployments["bwr"])


def test_leftovers_in_the_map_deployment_are_removed(fake):
    run(fake)
    w = fake.workers["net1"]
    w["enclaves"]["take-leftover"] = {"version": "v1", "spec": {}}
    w["instances"]["tl"] = {"id": "tl", "state": "ready", "enclave": {"slug": "take-leftover", "version": "v1"}}
    w["instances"]["x2"] = {"id": "x2", "state": "ready", "enclave": {"slug": gs.ENCLAVE, "version": "v0"}}
    w["containers"][0]["status"] = "stopped"
    w["changes"] = [{"kind": "interface.down", "target": "lum-seo:eth1"}]
    res, logs = run(fake)
    assert set(w["enclaves"]) == {gs.ENCLAVE}
    assert w["instances"]["tl"]["state"] == "destroyed" and w["instances"]["x2"]["state"] == "destroyed"
    assert all(c["status"] == "running" for c in w["containers"]) and not w["changes"]
    assert res.stats.deleted == 3 and res.stats.updated == 2, logs
    assert run(fake)[0].stats.changes == 0


def test_a_changed_spec_rebuilds_the_instance(fake, monkeypatch):
    run(fake)
    old = fake.workers["net1"]["instances"]["bw"]["enclave"]["version"]
    spec = copy.deepcopy(gs.SPEC)
    spec["description"] += "."
    monkeypatch.setattr(gs, "SPEC", spec)
    monkeypatch.setattr(gs.put_enclave, "__defaults__", (spec,))
    monkeypatch.setattr(gs.validate_enclave, "__defaults__", (spec,))
    res, logs = run(fake)
    inst = fake.workers["net1"]["instances"]["bw"]
    assert inst["state"] == "ready" and inst["enclave"]["version"] != old
    assert any("rebuilt" in line for line in logs), logs


def test_an_invalid_spec_fails_and_stores_nothing(fake, monkeypatch):
    spec = copy.deepcopy(gs.SPEC)
    spec["dns"]["domains"][0]["domain"] = "brightwater-steel.example"  # no TLD server in the core
    monkeypatch.setattr(gs.put_enclave, "__defaults__", (spec,))
    monkeypatch.setattr(gs.validate_enclave, "__defaults__", (spec,))
    logs: list[str] = []
    (result,) = seed.run(STACK, ["grayspace"], transport=fake, log=logs.append)
    assert not result.ok and "UNKNOWN_TLD" in result.error
    assert not fake.workers["net1"]["enclaves"]


def test_the_core_is_deployed_again_if_destroyed(fake):
    fake.deployments["net1"]["core"]["status"] = "not_deployed"
    res, logs = run(fake)
    assert any("+ core grayspace/2026.11 (full) in net1" in line for line in logs)
    assert ("POST", f"{BASE}/deployments/net1/api/v1/core/deploy") in fake.calls


def test_no_bootstrap_deployment_is_an_error(fake):
    del fake.deployments["net1"]
    (result,) = seed.run(STACK, ["grayspace"], transport=fake, log=lambda m: None)
    assert not result.ok and "no deployment net1" in result.error


def test_the_token_comes_from_the_secret_files(fake, monkeypatch, tmp_path):
    monkeypatch.delenv("GRAYSPACE_API_TOKEN")
    (tmp_path / "GRAYSPACE_API_TOKEN").write_text(TOKEN + "\n")
    (tmp_path / "GRAYSPACE_SEED_PASSWORD").write_text("pw\n")
    stack = parse_stack({"apps": {"grayspace": {"base_url": BASE, "vars": {"api_url": BASE, "secrets_dir": str(tmp_path)}}}}, "<t>")
    (result,) = seed.run(stack, ["grayspace"], transport=fake, log=lambda m: None)
    assert result.ok, result.error
    assert gs.password(stack, "builder") == "pw"
    with pytest.raises(seed.SeedError, match="not a seed user"):
        gs.password(stack, "planner")
    empty = parse_stack({"apps": {"grayspace": {"base_url": BASE, "vars": {"secrets_dir": str(tmp_path / "x")}}}}, "<t>")
    with pytest.raises(seed.SeedError, match="no GRAYSPACE_API_TOKEN"):
        gs.token(empty)


def test_a_starting_worker_is_waited_for(fake):
    """A new deployment's worker answers 503 while it starts (the control plane's proxy)."""
    run(fake)
    real = fake.route
    busy = {"n": 2}

    def route(method, path, q, data):
        if path.startswith("/deployments/bwr/") and busy["n"]:
            busy["n"] -= 1
            return 503, {"detail": "starting"}
        return real(method, path, q, data)

    fake.route = route
    assert run(fake)[0].stats.changes == 0 and busy["n"] == 0


# -- scene helpers ---------------------------------------------------------------------------------


def test_scene_helpers(fake):
    run(fake)
    s = seed.Session(STACK, transport=fake, log=lambda m: None).app("grayspace")
    fake.deployments["bwr"]["summary"]["active_job"] = {"kind": "rollout", "finished": None}
    gs.reset_wizard(s)
    assert not gs.used(fake.deployments["bwr"]) and set(fake.workers["bwr"]["enclaves"]) == {gs.ENCLAVE}
    fake.workers["net1"]["containers"][1]["status"] = "stopped"
    gs.reset_core(s)
    assert all(c["status"] == "running" for c in fake.workers["net1"]["containers"])


class FakePage:
    def __init__(self):
        self.url = ""
        self.actions: list[tuple] = []

    def goto(self, url, **kw):
        self.url = url
        self.actions.append(("goto", url))

    def locator(self, sel):
        page = self
        return SimpleNamespace(wait_for=lambda **kw: None,
                               fill=lambda v: page.actions.append(("fill", sel, v)),
                               click=lambda: (page.actions.append(("click", sel)), setattr(page, "url", BASE + "/")))

    def wait_for_url(self, pred, timeout=None):
        assert pred(self.url)


def test_sign_in_fills_the_local_account_form(monkeypatch):
    monkeypatch.setenv("GRAYSPACE_SEED_PASSWORD", "pw")
    page = FakePage()
    gs.sign_in(page, STACK, "builder", path="/d/net1/map")
    assert page.actions == [("goto", BASE + "/signin"), ("fill", gs.USERNAME, "builder"), ("fill", gs.PASSWORD, "pw"),
                            ("click", gs.SUBMIT), ("goto", BASE + "/d/net1/map")]
