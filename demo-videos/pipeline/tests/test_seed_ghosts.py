"""The GHOSTS seed (seed/ghosts.py) against an in-memory fake of its API.

The fake copies GHOSTS 9.8.1's quirks the seed works around: no sign-in, machines that are
only marked deleted and can't be updated, activity that arrives through the client results
queue, group and saved-timeline ids the server picks, and groups GHOSTS makes by itself when
a machine is created. The live check is tests/test_seed_live.py (marked `live`)."""

import copy
import json
import re
import urllib.parse
import uuid

from demo_videos import seeding
from demo_videos.stack import parse as parse_stack

from .conftest import REPO

seed = seeding.package(REPO)
from seed import Session, ghosts  # noqa: E402

STACK = parse_stack({
    "keycloak": {"url": "http://keycloak.test", "realm": "crucible"},
    "apps": {"ghosts": {"base_url": "http://ghosts.test", "client": None}},
    "users": {"passwords": {"admin": "pw"}},
}, "<test>")

DEMO_MACHINE = "a0000001-0000-0000-0000-000000000001"
DEMO_NPC = "013fb18e-09d6-4426-855e-b2c1a7612e94"


class FakeGhosts:
    def __init__(self, demo=True):
        self.machines: dict[str, dict] = {}
        self.activity: list[dict] = []
        self.groups: dict[int, dict] = {}
        self.timelines: dict[str, dict] = {}
        self.npcs: dict[str, dict] = {}
        self.queue: list[dict] = []
        self.health: list[dict] = []
        self.reports: list[str] = []  # machine ids in the order their results were written
        self.calls: list[tuple[str, str, dict]] = []
        self._gid = 0
        self.auto = True  # process the client results queue before every GET (time passes)
        if demo:  # what SeedDemoData leaves
            self.machines[DEMO_MACHINE] = {"id": DEMO_MACHINE, "name": "WS-SOC-01", "status": "Active"}
            self.activity.append({"machineId": DEMO_MACHINE, "handler": "BrowserChrome",
                                  "command": "https://siem.atropia.mil/alerts", "createdUtc": "2026-12-01T09:53:00"})
            self.npcs[DEMO_NPC] = {"id": DEMO_NPC, "npcProfile": {"id": DEMO_NPC, "name": {"first": "Nolan"},
                                                                  "accounts": [{"url": "Instagram"}]}}
            self.new_group("Test group")

    def new_group(self, name, machines=()):
        self._gid += 1
        self.groups[self._gid] = {"id": self._gid, "name": name, "status": "Active",
                                  "groupMachines": [{"id": n, "groupId": self._gid, "machineId": m}
                                                    for n, m in enumerate(machines)]}
        return self.groups[self._gid]

    def writes(self):
        return [c[:2] for c in self.calls if c[0] != "GET"]

    def process_queue(self):
        """QueueSyncService: turn the posted client results into activity rows."""
        for item in self.queue:
            self.machines[item["id"]]["statusUp"] = "Up"  # any report: LastReportedUtc = now
            self.reports.append(item["id"])
            for line in item["log"].split("\n"):
                kind, when, data = line.split("|", 2)
                assert kind in ("TIMELINE", "HEALTH")
                d = json.loads(data)
                if kind == "HEALTH":
                    self.health.append({"machineId": item["id"], "createdUtc": when, **d})
                    continue
                self.activity.append({"machineId": item["id"], "handler": d["Handler"], "command": d["Command"],
                                      "commandArg": d["CommandArg"], "result": d["Result"],
                                      "createdUtc": when.replace(" ", "T") + ".0"})
        self.queue.clear()

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlparse(url)
        assert u.netloc == "ghosts-api.test", url  # never Keycloak: GHOSTS has no sign-in
        assert "Authorization" not in headers
        self.calls.append((method, u.path, headers))
        data = json.loads(body) if body else None
        status, obj = self.route(method, u.path, u.query, data, headers)
        return status, (json.dumps(obj).encode() if obj is not None else b"")

    def route(self, method, path, query, data, headers):
        if method == "GET" and self.auto:
            self.process_queue()
        if path == "/api/machines" and method == "GET":
            return 200, [copy.deepcopy(m) for m in reversed(list(self.machines.values()))
                         if m["status"] == "Active"]
        if path == "/api/machines" and method == "POST":
            if data["id"] not in self.machines:  # an existing (even deleted) id: nothing happens
                self.machines[data["id"]] = {**data, "status": "Active", "statusUp": "Up"}
                for pattern in ("BRIGHTWATER-STEEL-*", data["name"].rsplit("-", 1)[0] + "-*"):
                    if not any(g["name"] == pattern for g in self.groups.values()):
                        self.new_group(pattern, [data["id"]])
            return 201, data
        if m := re.fullmatch(r"/api/machines/([^/]+)", path):
            if method == "PUT":
                return 500, "System.InvalidOperationException: The instance of entity type 'Machine' cannot be tracked"
            if method == "DELETE":
                self.machines[m.group(1)]["status"] = "Deleted"
                return 204, None
        if m := re.fullmatch(r"/api/machines/([^/]+)/activity", path):
            if method == "POST":
                return 204, None  # 9.8.1 never saves it
            take = int(urllib.parse.parse_qs(query).get("take", ["25"])[0])
            rows = [a for a in self.activity if a["machineId"] == m.group(1)]
            return 200, sorted(rows, key=lambda a: a["createdUtc"], reverse=True)[:take]
        if path == "/api/clientresults" and method == "POST":
            self.queue.append({"id": headers["ghosts-id"], "log": data["Log"]})
            return 204, None
        if path == "/api/machinegroups" and method == "GET":
            return 200, copy.deepcopy(list(self.groups.values()))
        if path == "/api/machinegroups" and method == "POST":
            assert data["groupMachines"] == []
            self.new_group(data["name"])
            return 201, data
        if m := re.fullmatch(r"/api/machinegroups/(\d+)", path):
            assert method == "DELETE"
            self.groups.pop(int(m.group(1)))
            return 204, None
        if m := re.fullmatch(r"/api/machinegroups/(\d+)/([^/]+)", path):
            g = self.groups[int(m.group(1))]
            if method == "POST":
                g["groupMachines"].append({"id": 99, "groupId": g["id"], "machineId": m.group(2)})
            else:
                g["groupMachines"] = [x for x in g["groupMachines"] if x["machineId"] != m.group(2)]
            return 200, g
        if path == "/api/savedtimelines":
            if method == "GET":
                return 200, copy.deepcopy(list(self.timelines.values()))
            t = {**copy.deepcopy(data), "id": str(uuid.uuid4())}
            self.timelines[t["id"]] = t
            return 201, t
        if m := re.fullmatch(r"/api/savedtimelines/([^/]+)", path):
            if method == "PUT":
                self.timelines[m.group(1)].update(copy.deepcopy(data))
                return 200, self.timelines[m.group(1)]
            if method == "DELETE":
                self.timelines.pop(m.group(1))
                return 204, None
        if path == "/api/npcs":
            if method == "GET":
                return 200, copy.deepcopy(list(self.npcs.values()))
            nid = data["id"]
            self.npcs[nid] = {"id": nid, "npcProfile": copy.deepcopy(data)}
            return 200, self.npcs[nid]
        if m := re.fullmatch(r"/api/npcs/([^/]+)", path):
            nid = m.group(1)
            if method == "GET":
                return (200, copy.deepcopy(self.npcs[nid])) if nid in self.npcs else (404, None)
            if method == "PUT":
                self.npcs[nid]["npcProfile"] = {**copy.deepcopy(data), "id": nid}
                return 200, self.npcs[nid]
            if method == "DELETE":
                self.npcs.pop(nid, None)
                return 204, None
        raise AssertionError(f"fake GHOSTS has no route {method} {path}")


def run(fake, reset=False):
    logs = []
    (result,) = seed.run(STACK, ["ghosts"], reset=reset, transport=fake, log=logs.append)
    return result, logs


def app(fake):
    return Session(STACK, transport=fake, log=lambda m: None).app("ghosts")


def active(fake):
    return {m["name"] for m in fake.machines.values() if m["status"] == "Active"}


def test_content_follows_the_storyboard():
    assert set(ghosts.GROUPS.values()) == {"Mill office staff", "Engineers", "Control room operators"}
    hosts = [m.host for m in ghosts.MACHINES]
    assert len(set(hosts)) == len(hosts)
    assert {"BF-HMI-01", "HSM-HMI-02", "OFF-WS-12", "ENG-WS-03"} <= set(hosts)  # docs/scenario.md hosts
    assert {m.group for m in ghosts.MACHINES} == set(ghosts.GROUPS)
    people = [m.person for m in ghosts.MACHINES]
    assert len({p.key for p in people}) == len(people) and len({p.photo for p in people}) == len(people)
    for key, rels in ghosts.RELATIONSHIPS.items():
        assert key in {p.key for p in people} and all(o in {p.key for p in people} for o, _ in rels)
    assert set(ghosts.GROUP_TIMELINE.values()) == set(ghosts.TIMELINES)
    assert ghosts.ENGINEERS_TIMELINE in ghosts.TIMELINES
    for m in ghosts.MACHINES:
        assert m.activity, m.host
        for t, *_ in m.activity:
            assert re.fullmatch(r"\d\d:\d\d", t)


def test_nothing_real_on_camera():
    """Every web address the seed shows is under .example, and no profile names a real brand."""
    text = json.dumps([ghosts.npc_profile(m) for m in ghosts.MACHINES] + [ghosts.activity_records(m)
                       for m in ghosts.MACHINES] + [ghosts.TIMELINES])
    for host in re.findall(r"https?://([a-z0-9.-]+)", text) + re.findall(r'"url": "([a-z0-9.-]+)"', text):
        assert host.endswith(".example"), host
    for brand in ("gmail", "Instagram", "Facebook", "WhatsApp", "Medium", ".mil", ".com", "Steelers"):
        assert brand.lower() not in text.lower(), brand
    for m in ghosts.MACHINES:
        profile = ghosts.npc_profile(m)
        assert profile["rank"] is None and profile["unit"] is None  # no "Military Service" section
        assert profile["employment"]["employmentRecords"][0]["company"] == "Brightwater Steel Works"


def test_seed_leaves_other_data_alone_and_is_idempotent():
    """GHOSTS's own demo data (SeedDemoData), or anyone else's on a shared GHOSTS, isn't the
    seed's: it stays (GHOSTS can't bring a deleted machine back). The groups GHOSTS makes by
    itself for the seed's machines are pruned."""
    fake = FakeGhosts()
    r1, logs = run(fake)
    assert r1.ok, logs
    assert active(fake) == {m.host for m in ghosts.MACHINES} | {"WS-SOC-01"}
    assert set(fake.npcs) == {ghosts.npc_id(m.person.key) for m in ghosts.MACHINES} | {DEMO_NPC}
    assert sorted(g["name"] for g in fake.groups.values()) == sorted([*ghosts.GROUPS.values(), "Test group"])
    left = [m for m in logs if "left alone" in m]
    assert any("WS-SOC-01" in m for m in left) and any("Nolan" in m for m in left)
    assert any("Test group" in m for m in left)
    engineers = next(g for g in fake.groups.values() if g["name"] == "Engineers")
    assert {x["machineId"] for x in engineers["groupMachines"]} == {
        ghosts.machine_id(h) for h in ("ENG-WS-03", "ENG-WS-04", "ENG-WS-06")}
    assert sorted(t["name"] for t in fake.timelines.values()) == sorted(ghosts.TIMELINES)
    eng = ghosts.machine_id("ENG-WS-03")
    rows = [a for a in fake.activity if a["machineId"] == eng]
    assert len(rows) == len(next(m for m in ghosts.MACHINES if m.host == "ENG-WS-03").activity)
    priya = fake.npcs[ghosts.npc_id("praman")]["npcProfile"]
    assert priya["workstation"]["name"] == "ENG-WS-03"
    assert {r["with"] for r in priya["relationships"]} == {ghosts.npc_id(k) for k in ("ghalloran", "lbrandt", "kmoore")}
    # never the broken routes
    assert not [c for c in fake.calls if c[0] == "PUT" and c[1].startswith("/api/machines/")]
    assert not [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/activity")]

    before = copy.deepcopy((fake.machines, fake.activity, fake.groups, fake.timelines, fake.npcs))
    fake.calls.clear()
    r2, logs = run(fake)
    assert r2.ok and r2.stats.changes == 0, logs
    # only the check-in heartbeat writes: one health report per machine
    assert fake.writes() == [("POST", "/api/clientresults")] * len(ghosts.MACHINES)
    assert (fake.machines, fake.activity, fake.groups, fake.timelines, fake.npcs) == before


def test_foreign_objects_survive_a_seed_and_a_reset():
    """On a shared GHOSTS, only what the seed made is pruned (its machine ids or domain, its
    NPC ids or email domain, its group and timeline names, the groups GHOSTS made for its
    machines); everything else survives a seed and a reset."""
    fake = FakeGhosts(demo=False)
    run(fake)
    theirs = "b0000002-0000-0000-0000-000000000002"
    fake.machines[theirs] = {"id": theirs, "name": "RED-WS-01", "fqdn": "red-ws-01.red.example", "status": "Active"}
    fake.new_group("Red team", [theirs])
    fake.new_group("RED-*", [theirs])
    fake.timelines["t-theirs"] = {"id": "t-theirs", "name": "Red team day", "timeLineHandlers": []}
    fake.timelines["t-copy"] = {"id": "t-copy", "name": "Copy of Engineering workday", "timeLineHandlers": []}
    nid = "c0000003-0000-0000-0000-000000000003"
    fake.npcs[nid] = {"id": nid, "npcProfile": {"id": nid, "name": {"first": "Rex", "last": "Red"},
                                                 "email": "rred@red.example"}}
    # the seed's own leftovers: a retired host, a stray persona, duplicates of its names
    old = ghosts.machine_id("CR-WS-01")
    fake.machines[old] = {"id": old, "name": "cr-ws-01", "fqdn": f"cr-ws-01.{ghosts.DOMAIN}", "status": "Active"}
    fake.new_group("BRIGHTWATER-STEEL-CR-*", [old])
    fake.new_group("Engineers")
    fake.timelines["t-dup"] = {"id": "t-dup", "name": ghosts.ENGINEERS_TIMELINE, "timeLineHandlers": []}
    stray = ghosts.npc_id("someone-retired")
    fake.npcs[stray] = {"id": stray, "npcProfile": {"id": stray, "name": {"first": "Old"},
                                                     "email": f"old@{ghosts.DOMAIN}"}}
    foreign = (copy.deepcopy(fake.machines[theirs]), copy.deepcopy(fake.npcs[nid]),
               {k: fake.timelines[k] for k in ("t-theirs", "t-copy")})
    for reset in (False, True):
        r, logs = run(fake, reset=reset)
        assert r.ok, logs
        assert fake.machines[theirs] == foreign[0] and fake.npcs[nid] == foreign[1]
        assert {k: fake.timelines.get(k) for k in ("t-theirs", "t-copy")} == foreign[2]
        assert {"Red team", "RED-*"} <= {g["name"] for g in fake.groups.values()}
        assert any("left alone" in m and "RED-WS-01" in m for m in logs)
    assert fake.machines[old]["status"] == "Deleted" and stray not in fake.npcs and "t-dup" not in fake.timelines
    names = sorted(g["name"] for g in fake.groups.values())
    assert names == sorted([*ghosts.GROUPS.values(), "Red team", "RED-*"])
    assert not [c for c in fake.calls if c[0] != "GET" and (theirs in c[1] or nid in c[1] or "t-theirs" in c[1])]


def test_seed_repairs_a_take_and_reset():
    fake = FakeGhosts(demo=False)
    run(fake)
    s = app(fake)
    eng = next(t for t in fake.timelines.values() if t["name"] == ghosts.ENGINEERS_TIMELINE)
    eng["timeLineHandlers"][3]["utcTimeOff"] = "23:00:00"  # what the push scene saves
    fake.timelines["x"] = {"id": "x", "name": ghosts.ENGINEERS_TIMELINE, "timeLineHandlers": []}  # a duplicate
    ghosts.reset_timelines(s)
    assert eng["id"] in fake.timelines and "x" not in fake.timelines
    assert fake.timelines[eng["id"]]["timeLineHandlers"][3]["utcTimeOff"] == ghosts.DAY_OFF
    g = next(g for g in fake.groups.values() if g["name"] == "Engineers")
    g["groupMachines"].append({"id": 7, "groupId": g["id"], "machineId": ghosts.machine_id("OFF-WS-12")})
    r, logs = run(fake)
    assert r.ok and r.stats.deleted == 1, logs
    r, logs = run(fake, reset=True)
    assert r.ok, logs
    assert len(fake.groups) == 3 and len(fake.timelines) == 3 and len(fake.npcs) == len(ghosts.MACHINES)
    assert len(fake.activity) == sum(len(m.activity) for m in ghosts.MACHINES)  # not posted twice
    r, logs = run(fake)
    assert r.stats.changes == 0, logs


def test_a_deleted_or_changed_machine_is_an_error():
    """GHOSTS can't bring back a deleted machine or update one: the seed says so."""
    fake = FakeGhosts(demo=False)
    run(fake)
    fake.machines[ghosts.machine_id("OFF-WS-07")]["status"] = "Deleted"
    r, logs = run(fake)
    assert not r.ok and "OFF-WS-07" in r.error and "new host" in r.error
    fake.machines[ghosts.machine_id("OFF-WS-07")]["status"] = "Active"
    fake.machines[ghosts.machine_id("OFF-WS-07")]["ipAddress"] = "10.0.0.1"
    r, logs = run(fake)
    assert not r.ok and "can't update" in r.error


def test_activity_waits_for_the_queue():
    fake = FakeGhosts(demo=False)
    run(fake)
    fake.activity.clear()
    fake.auto = False
    clock = iter(range(0, 1000, 5))
    slept = []
    s = app(fake)
    real_route = fake.route

    def route(method, path, query, data, headers):  # the queue is written on the third poll
        if path.endswith("/activity") and method == "GET" and len(slept) >= 2:
            fake.process_queue()
        return real_route(method, path, query, data, headers)

    fake.route = route
    ghosts.seed_activity(s, wait_s=60, sleep=slept.append, clock=lambda: next(clock))
    assert len(slept) == 2 and len(fake.activity) == sum(len(m.activity) for m in ghosts.MACHINES)
    fake.activity.clear()
    fake.route = real_route
    try:
        ghosts.seed_activity(s, wait_s=20, sleep=lambda s: None, clock=lambda: next(clock))
    except Exception as e:  # noqa: BLE001
        assert "didn't record" in str(e)
    else:
        raise AssertionError("seed_activity didn't give up")


def test_check_in_marks_every_machine_up_without_activity():
    """GHOSTS shows a machine Down 30 min after its last report: check_in reports health for
    each (reported in a fixed order), adds no activity line and renames nothing."""
    fake = FakeGhosts(demo=False)
    run(fake)
    for m in fake.machines.values():
        m["statusUp"] = "Down"
    before = copy.deepcopy(fake.activity)
    names = {i: m["name"] for i, m in fake.machines.items()}
    fake.reports.clear()
    ghosts.check_in(app(fake), sleep=lambda s: None)
    assert all(m["statusUp"] == "Up" for m in fake.machines.values())
    assert fake.activity == before and {i: m["name"] for i, m in fake.machines.items()} == names
    assert fake.reports == [ghosts.machine_id(m.host) for m in reversed(ghosts.MACHINES)]
    assert {h["machineId"] for h in fake.health} == set(fake.machines)
    assert not [c for c in fake.calls if c[1] == "/api/clientid"]  # that one lowercases the name


def test_check_in_gives_up_when_machines_stay_down():
    fake = FakeGhosts(demo=False)
    run(fake)
    fake.auto = False  # the queue is never written
    for m in fake.machines.values():
        m["statusUp"] = "Down"
    clock = iter(range(0, 1000, 5))
    try:
        ghosts.check_in(app(fake), wait_s=20, sleep=lambda s: None, clock=lambda: next(clock))
    except Exception as e:  # noqa: BLE001
        assert "Down" in str(e)
    else:
        raise AssertionError("check_in didn't give up")


def test_health_log_line():
    kind, when, data = ghosts.health_log("2026-12-02 19:00:00").split("|", 2)
    assert kind == "HEALTH" and when == "2026-12-02 19:00:00"
    assert {"LoggedOnUsers", "Errors", "Stats"} <= set(json.loads(data))


def test_client_log_lines():
    rec = ghosts.activity_records(ghosts.MACHINES[0])[0]
    line = ghosts.client_log([rec])
    kind, when, data = line.split("|", 2)
    assert kind == "TIMELINE" and when == f"{ghosts.DAY} 12:04:00"
    assert json.loads(data)["Handler"] == "BrowserChrome"


def test_no_sign_in_means_no_token():
    """CLIENT = None: no Keycloak call, no Authorization header (seed and not_ready)."""
    fake = FakeGhosts(demo=False)
    run(fake)
    calls = []

    def transport(method, url, headers, body):
        calls.append((url, headers))
        return 404, b""

    assert seeding.not_ready(REPO, STACK, ["ghosts"], transport=transport) == []
    assert calls == [("http://ghosts-api.test/", {})]
