"""GHOSTS: the Brightwater machines, machine groups, timelines, NPC personas and activity.

GHOSTS has no sign-in (`CLIENT = None`: no token). Its API ships demo data (`SeedDemoData`:
machines such as WS-SOC-01 with activity on made-up military sites, and 20 random NPCs whose
profiles list real web brands). This module seeds, and owns, only the Brightwater objects:

- ten machines (fixed ids) for the mill's office, engineering and control room, each with a
  day of activity records on 17 Nov 2026 (the exercise day), as a GHOSTS client would have
  reported them;
- three machine groups, "Mill office staff", "Engineers" and "Control room operators"
  (GHOSTS numbers groups itself, so they're matched by name);
- three saved timelines, one per group (matched by name);
- ten NPC personas (fixed ids), one per machine, employed by Brightwater Steel Works;
- the seed's own leftovers are pruned: a machine with a seed id (`machine_id`, also of
  RETIRED_HOSTS) or the seed's domain that isn't in MACHINES (GHOSTS only marks a machine
  deleted), an NPC with a seed id or the seed's email domain that isn't a persona here, a
  second group or saved timeline with a seed name, and the groups GHOSTS makes by itself
  (names ending in "*") whose machines are all the seed's.

Everything else is someone else's, on a shared GHOSTS, and is left alone and logged: other
machines (GHOSTS can't bring a deleted machine back), NPCs, groups and saved timelines,
GHOSTS's own demo data included (the scenes find the seed's objects by name), and the
scenarios, objectives and executions. The videos' GHOSTS (deploy/ghosts/compose.yaml) loads no
demo data: `ApplicationSettings__SeedDemoData` is false.

There are no GHOSTS clients in the mocked stack, so machines never check in: the activity is
seeded through the API (`POST /api/machines/{id}/activity`) and can't be deleted (no DELETE
route), so the seed adds only the records that are missing.

`reset()` deletes the seeded groups, saved timelines and NPCs, by their seed names and ids
(machines stay: a deleted machine is only hidden). Scene helper: `reset_timelines()` puts the saved timelines back
after the push scene edits one.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from . import ids
from .core import AppSeed, SeedError, differences, same

CLIENT = None  # GHOSTS has no sign-in
SCOPE = None

DOMAIN = "brightwater-steel.example"
DAY = "2026-11-17"  # the exercise day (Gallery's articles are dated the same)
COMPANY = "Brightwater Steel Works"
WORK_ADDRESS = {"addressType": "Employment", "name": COMPANY, "address1": "1 Furnace Road",
                "address2": None, "city": "Brightwater", "state": "Pennsylvania", "postalCode": "15099"}


def machine_id(host: str) -> str:
    return ids.seed_id("ghosts", "machine", host)


def npc_id(key: str) -> str:
    return ids.seed_id("ghosts", "npc", key)


def _left_alone(s: AppSeed, kind: str, labels: list[str]) -> None:
    """Log the objects that aren't the seed's (someone else's, on a shared GHOSTS)."""
    if labels:
        shown = sorted(map(str, labels))
        more = f" and {len(shown) - 8} more" if len(shown) > 8 else ""
        s.log(f"= {len(shown)} {kind}(s) not the seed's, left alone: {', '.join(shown[:8])}{more}")


# -- machines and their people ------------------------------------------------------------


@dataclass(frozen=True)
class Person:
    key: str            # stable key (the NPC id)
    first: str
    last: str
    sex: str            # "Male" / "Female" (GHOSTS BiologicalSex)
    born: str           # YYYY-MM-DD
    title: str
    department: str
    since: str          # YYYY-MM-DD
    photo: str          # one of the API's bundled avatars (config/photos/<sex>/original/)
    interests: tuple[tuple[str, int], ...] = ()
    strengths: tuple[str, ...] = ()
    weaknesses: tuple[str, ...] = ()

    @property
    def username(self) -> str:
        return (self.first[0] + self.last).lower()

    @property
    def name(self) -> str:
        return f"{self.first} {self.last}"


@dataclass(frozen=True)
class Machine:
    host: str
    ip: str
    group: str          # key of GROUPS
    person: Person
    activity: tuple[tuple[str, str, str, str, str], ...] = field(default=())
    # (time HH:MM UTC, handler, command, commandArg, result)


OFFICE, ENGINEERS, CONTROL = "office", "engineers", "control-room"

#: key -> group name (docs/scenario.md "GHOSTS groups")
GROUPS: dict[str, str] = {
    OFFICE: "Mill office staff",
    ENGINEERS: "Engineers",
    CONTROL: "Control room operators",
}

INTRANET = f"https://intranet.{DOMAIN}"

MACHINES: tuple[Machine, ...] = (
    # -- the business network: the mill office -------------------------------------------
    Machine("OFF-WS-07", "10.11.10.7", OFFICE,
            Person("dkowalczyk", "Dana", "Kowalczyk", "Female", "1984-03-09", "Payroll specialist",
                   "Human Resources", "2015-06-01", "female/original/171.jpg",
                   (("Gardening", 72), ("Polka music", 40)), ("Attention to detail",), ("Impatient on the phone",)),
            (("12:04", "BrowserChrome", f"{INTRANET}/hr/timesheets", "", "200 OK"),
             ("12:40", "Excel", "Open", "Overtime - week 46.xlsx", "Saved"),
             ("13:22", "Outlook", "SendEmail", "Overtime approvals for the melt shop", "Sent"),
             ("15:05", "BrowserChrome", "https://benefits-portal.example/enrollment", "", "200 OK"),
             ("17:30", "Outlook", "ReadEmail", "RE: Holiday schedule 2027", "Read"))),
    Machine("OFF-WS-12", "10.11.10.12", OFFICE,
            Person("mdelvecchio", "Marcy", "Delvecchio", "Female", "1979-11-21", "Accounts payable clerk",
                   "Finance", "2011-02-14", "female/original/175.jpg",
                   (("Baking", 81), ("High school football", 66)), ("Vendor relations",), ("Clicks before reading",)),
            (("12:02", "Outlook", "ReadEmail", "Invoice 0298 from Allegheny Rail Freight", "Read"),
             ("12:15", "Excel", "Open", "AP aging - November.xlsx", "Saved"),
             ("13:10", "BrowserChrome", f"{INTRANET}/finance/vendors", "", "200 OK"),
             ("14:48", "Outlook", "SendEmail", "Payment run for Friday", "Sent"),
             ("16:20", "Outlook", "ReadEmail", "Invoice 0302 from Three Forks Coke Supply", "Read"),
             ("16:24", "Word", "Create", "Remittance advice 0302.docx", "Saved"))),
    Machine("OFF-WS-15", "10.11.10.15", OFFICE,
            Person("rostrowski", "Ray", "Ostrowski", "Male", "1971-07-30", "Purchasing agent",
                   "Purchasing", "2004-09-13", "male/original/172.jpg",
                   (("Fishing", 88), ("Hockey", 75)), ("Negotiation",), ("Leaves tabs open",)),
            (("12:30", "BrowserChrome", "https://refractory-catalog.example/bricks", "", "200 OK"),
             ("13:45", "Outlook", "SendEmail", "Quote request: tuyere coolers", "Sent"),
             ("15:10", "Excel", "Open", "Spares inventory - blast furnace.xlsx", "Saved"),
             ("18:02", "BrowserChrome", f"{INTRANET}/purchasing/requisitions", "", "200 OK"))),
    Machine("OFF-WS-21", "10.11.10.21", OFFICE,
            Person("tyablonski", "Tom", "Yablonski", "Male", "1990-01-17", "Shipping scheduler",
                   "Logistics", "2018-04-02", "male/original/176.jpg",
                   (("Bowling", 70), ("Craft beer", 58)), ("Keeps the trucks moving",), ("Shortcuts on paperwork",)),
            (("12:10", "BrowserChrome", "https://rail-tracking.example/shipments", "", "200 OK"),
             ("13:00", "Excel", "Open", "Coil shipments - week 47.xlsx", "Saved"),
             ("14:30", "Outlook", "SendEmail", "Truck schedule for Thursday coils", "Sent"))),
    # -- engineering workstations -------------------------------------------------------
    Machine("ENG-WS-03", "10.11.20.3", ENGINEERS,
            Person("praman", "Priya", "Raman", "Female", "1988-05-04", "Process control engineer",
                   "Engineering", "2016-08-22", "female/original/186.jpg",
                   (("Rock climbing", 77), ("Chess", 64)), ("PLC troubleshooting",), ("Takes on too much",)),
            (("12:06", "BrowserChrome", f"{INTRANET}/engineering/drawings", "", "200 OK"),
             ("12:31", "Outlook", "SendEmail", "RE: Line 2 speed trim change", "Sent"),
             ("13:15", "Ssh", "hist-01", "tail -n 50 /var/log/historian/collector.log", "exit 0"),
             ("14:02", "Word", "Create", "Change request CR-2291 - descaler timing.docx", "Saved"),
             ("15:22", "Excel", "Open", "Furnace 1 thermocouple trend.xlsx", "Saved"),
             ("16:05", "Ssh", "plc-gw-01", "show status", "exit 0"),
             ("18:30", "Rdp", "HSM-HMI-02", "", "Connected"))),
    Machine("ENG-WS-04", "10.11.20.4", ENGINEERS,
            Person("ghalloran", "Greg", "Halloran", "Male", "1976-12-02", "Electrical engineer",
                   "Engineering", "2007-03-05", "male/original/192.jpg",
                   (("Woodworking", 83), ("Baseball", 69)), ("Drives and motors",), ("Slow to answer email",)),
            (("12:20", "BrowserChrome", "https://drive-docs.example/manuals/af650", "", "200 OK"),
             ("13:40", "Excel", "Open", "Motor load survey - hot strip mill.xlsx", "Saved"),
             ("15:00", "Ssh", "plc-gw-01", "ping -c 4 10.11.30.2", "exit 0"),
             ("17:15", "Outlook", "SendEmail", "Outage window for the coiler drive", "Sent"))),
    Machine("ENG-WS-06", "10.11.20.6", ENGINEERS,
            Person("lbrandt", "Lena", "Brandt", "Female", "1993-09-15", "Metallurgical engineer",
                   "Quality", "2020-01-13", "female/original/183.jpg",
                   (("Running", 74), ("Photography", 61)), ("Root cause analysis",), ("Perfectionist",)),
            (("12:45", "Excel", "Open", "Coil tensile results - heat 58812.xlsx", "Saved"),
             ("14:10", "Word", "Create", "Customer complaint 1187 - edge cracks.docx", "Saved"),
             ("16:40", "BrowserChrome", f"{INTRANET}/quality/lab-results", "", "200 OK"))),
    # -- the control room ---------------------------------------------------------------
    Machine("BF-HMI-01", "10.11.30.1", CONTROL,
            Person("wzelinski", "Walt", "Zelinski", "Male", "1968-02-26", "Blast furnace operator",
                   "Iron Making", "1995-10-09", "male/original/174.jpg",
                   (("Deer hunting", 85), ("Football", 92)), ("Reads the furnace by feel",),
                   ("Distrusts new screens",)),
            (("12:00", "BrowserChrome", f"{INTRANET}/ops/shift-handover", "", "200 OK"),
             ("14:00", "Excel", "Open", "Cast log - furnace 1.xlsx", "Saved"),
             ("19:55", "Outlook", "SendEmail", "Shift report: furnace 1, day shift", "Sent"))),
    Machine("HSM-HMI-02", "10.11.30.2", CONTROL,
            Person("kmoore", "Keisha", "Moore", "Female", "1985-06-11", "Hot strip mill operator",
                   "Rolling", "2009-07-20", "female/original/185.jpg",
                   (("Softball", 79), ("Gospel choir", 71)), ("Calm under pressure",), ("Skips the checklist",)),
            (("12:05", "BrowserChrome", f"{INTRANET}/ops/rolling-schedule", "", "200 OK"),
             ("13:30", "Excel", "Open", "Roll change log.xlsx", "Saved"),
             ("16:45", "BrowserChrome", f"{INTRANET}/ops/delay-codes", "", "200 OK"),
             ("19:50", "Outlook", "SendEmail", "Shift report: hot strip mill", "Sent"))),
    # CR-WS-02, not -01: a stray client check-in on 2 Dec 2026 renamed CR-WS-01 in GHOSTS,
    # which can't update a machine back (see seed_machines)
    Machine("CR-WS-02", "10.11.30.10", CONTROL,
            Person("fnovak", "Frank", "Novak", "Male", "1972-08-19", "Shift supervisor",
                   "Operations", "1998-05-18", "male/original/179.jpg",
                   (("Golf", 66), ("Grilling", 80)), ("Keeps the crews together",), ("Hates paperwork",)),
            (("12:00", "Outlook", "ReadEmail", "Production plan for 17 November", "Read"),
             ("12:20", "Word", "Create", "Safety huddle notes.docx", "Saved"),
             ("15:35", "BrowserChrome", f"{INTRANET}/ops/production-dashboard", "", "200 OK"),
             ("20:10", "Outlook", "SendEmail", "Day shift summary", "Sent"))),
)

#: Hosts earlier versions of the seed made (machine_id of each): pruned like any seed machine
#: that's no longer in MACHINES.
RETIRED_HOSTS = ("CR-WS-01",)


def is_seed_machine(m: dict[str, Any]) -> bool:
    """A machine the seed made: a seed id (of a host in MACHINES or RETIRED_HOSTS), or the
    seed's domain."""
    seeded = {machine_id(h) for h in (*(x.host for x in MACHINES), *RETIRED_HOSTS)}
    return (str(m.get("id") or "").lower() in seeded
            or str(m.get("fqdn") or "").lower().endswith("." + DOMAIN))


def is_seed_npc(n: dict[str, Any]) -> bool:
    """An NPC the seed made: a persona's id, or an email address in the seed's domain."""
    if str(n.get("id") or "").lower() in {npc_id(m.person.key) for m in MACHINES}:
        return True
    return str((n.get("npcProfile") or {}).get("email") or "").lower().endswith("@" + DOMAIN)


#: Who works with whom (Relationships tab and social graph): person key -> [(other, type)].
RELATIONSHIPS: dict[str, list[tuple[str, str]]] = {
    "fnovak": [("wzelinski", "Direct Report"), ("kmoore", "Direct Report"), ("praman", "Teammate")],
    "kmoore": [("fnovak", "Supervisor"), ("wzelinski", "Teammate"), ("praman", "Teammate")],
    "wzelinski": [("fnovak", "Supervisor"), ("kmoore", "Teammate")],
    "praman": [("ghalloran", "Teammate"), ("lbrandt", "Teammate"), ("kmoore", "Teammate")],
    "ghalloran": [("praman", "Teammate"), ("lbrandt", "Teammate")],
    "lbrandt": [("praman", "Teammate"), ("ghalloran", "Teammate")],
    "mdelvecchio": [("rostrowski", "Teammate"), ("dkowalczyk", "Friend")],
    "rostrowski": [("mdelvecchio", "Teammate"), ("tyablonski", "Teammate")],
    "dkowalczyk": [("mdelvecchio", "Friend")],
    "tyablonski": [("rostrowski", "Teammate")],
}


def phone(n: int) -> str:
    """A 555 number (reserved for fiction) in Pittsburgh's area code."""
    return f"(412) 555-{n:04d}"


def machine_body(m: Machine) -> dict[str, Any]:
    return {
        "id": machine_id(m.host), "name": m.host, "fqdn": f"{m.host.lower()}.{DOMAIN}",
        "domain": DOMAIN.split(".")[0].upper(), "host": m.host, "hostIp": m.ip, "ipAddress": m.ip,
        "currentUsername": m.person.username, "clientVersion": "9.8.1", "status": "Active",
    }


MACHINE_COMPARE = ["name", "fqdn", "domain", "host", "hostIp", "ipAddress", "currentUsername"]


def activity_records(m: Machine) -> list[dict[str, Any]]:
    return [{"machineId": machine_id(m.host), "createdUtc": f"{DAY}T{t}:00", "handler": h, "command": c,
             "commandArg": a, "result": r} for t, h, c, a, r in m.activity]


def npc_profile(m: Machine, with_relationships: bool = True) -> dict[str, Any]:
    p = m.person
    i = MACHINES.index(m)
    rels = [{"id": n, "with": npc_id(other), "type": kind}
            for n, (other, kind) in enumerate(RELATIONSHIPS.get(p.key, []))] if with_relationships else []
    return {
        "id": npc_id(p.key),
        "name": {"prefix": None, "first": p.first, "middle": None, "last": p.last, "suffix": None},
        "biologicalSex": p.sex,
        "birthdate": f"{p.born}T00:00:00Z",
        "email": f"{p.username}@{DOMAIN}",
        "homePhone": phone(100 + i * 7),
        "cellPhone": phone(300 + i * 11),
        "address": [{"addressType": "Home", "name": None, "address1": f"{210 + i * 37} Mill Street",
                     "address2": None, "city": "Brightwater", "state": "Pennsylvania", "postalCode": "15099"}],
        "workstation": {"name": m.host, "domain": DOMAIN, "username": p.username, "password": None,
                        "ipAddress": m.ip},
        "accounts": [{"id": 0, "url": f"intranet.{DOMAIN}", "username": p.username, "password": None},
                     {"id": 1, "url": f"vpn.{DOMAIN}", "username": p.username, "password": None}],
        "employment": {"employmentRecords": [{
            "company": COMPANY, "organization": COMPANY, "department": p.department, "jobTitle": p.title,
            "startDate": f"{p.since}T00:00:00Z", "endDate": None, "level": 2, "salary": 0,
            "manager": "00000000-0000-0000-0000-000000000000", "emailSuffix": None,
            "email": f"{p.username}@{DOMAIN}", "address": WORK_ADDRESS, "phone": phone(9000 + i),
            "employmentStatus": "FullTime"}]},
        "attributes": {"Group": GROUPS[m.group], "Shift": "Days"},
        "preferences": [{"id": n, "score": score, "name": name, "meta": None}
                        for n, (name, score) in enumerate(p.interests)],
        "career": {"workEthic": 70 + i, "teamValue": 60 + i * 2,
                   "strengths": [{"name": x} for x in p.strengths],
                   "weaknesses": [{"name": x} for x in p.weaknesses]},
        "mentalHealth": {"interpersonalSkills": 60 + i * 3, "adherenceToPolicy": 55 + i * 4,
                         "enthusiasmAndAttitude": 65 + i, "openToFeedback": 58 + i * 2,
                         "generalPerformance": 70 + i, "overallPerformance": 72 + i, "iq": 100 + i * 2,
                         "spideySense": 40 + i, "senseSomethingIsWrongQuotient": 45 + i,
                         "happyQuotient": 60 + i, "melancholyQuotient": 20 + i},
        "relationships": rels,
        # nothing military, no finances or insider-threat record (GHOSTS fills empty defaults)
        "rank": None, "unit": None, "finances": None, "motivationalProfile": None, "insiderThreat": None, "foreignTravel": None,
        "photoLink": f"config/photos/{p.photo}",
    }


# -- saved timelines ----------------------------------------------------------------------


def _handler(kind: str, on: str, off: str, events: list[tuple[str, list[Any], int]],
             args: dict[str, Any] | None = None, initial: str = "") -> dict[str, Any]:
    return {"handlerType": kind, "initial": initial, "utcTimeOn": on, "utcTimeOff": off,
            "handlerArgs": args or {}, "loop": True, "scheduleType": "Other", "schedule": None,
            "timeLineEvents": [{"command": c, "commandArgs": a, "delayAfter": d, "delayBefore": 0,
                                "trackableId": None} for c, a, d in events]}


# Work hours are UTC: 12:00-20:30 UTC is 07:00-15:30 in Pittsburgh in November.
DAY_ON, DAY_OFF = "12:00:00", "20:30:00"

ENGINEERS_TIMELINE = "Engineering workday"

TIMELINES: dict[str, list[dict[str, Any]]] = {
    "Mill office workday": [
        _handler("BrowserChrome", DAY_ON, DAY_OFF, [
            ("browse", [f"{INTRANET}/"], 600000),
            ("browse", [f"{INTRANET}/finance/vendors"], 900000),
            ("browse", ["https://rail-tracking.example/shipments"], 900000)],
            {"stickiness": 60, "stickiness-depth-min": 2, "stickiness-depth-max": 8}, "about:blank"),
        _handler("Outlook", DAY_ON, DAY_OFF, [
            ("create", ["CurrentUser", "Random", "", "", "Random", "Random", "PlainText", ""], 1200000),
            ("reply", ["CurrentUser", "All", "All", "All", "Parent", "Random+Parent", "Parent", ""], 1800000)]),
        _handler("Excel", DAY_ON, DAY_OFF, [("create", ["%homedrive%%homepath%\\Documents"], 2400000)]),
        _handler("Word", DAY_ON, DAY_OFF, [("create", ["%homedrive%%homepath%\\Documents"], 3600000)]),
    ],
    ENGINEERS_TIMELINE: [
        _handler("BrowserChrome", DAY_ON, DAY_OFF, [
            ("browse", [f"{INTRANET}/engineering/drawings"], 900000),
            ("browse", ["https://drive-docs.example/manuals/af650"], 1200000)],
            {"stickiness": 75, "stickiness-depth-min": 3, "stickiness-depth-max": 10}, "about:blank"),
        _handler("Outlook", DAY_ON, DAY_OFF, [
            ("create", ["CurrentUser", "Random", "", "", "Random", "Random", "PlainText", ""], 1800000)]),
        _handler("Word", DAY_ON, DAY_OFF, [("create", ["%homedrive%%homepath%\\Documents"], 3600000)]),
        _handler("Ssh", DAY_ON, DAY_OFF, [
            ("random", ["hist-01|engineer|tail -n 50 /var/log/historian/collector.log"], 2700000),
            ("random", ["plc-gw-01|engineer|show status"], 3600000)],
            {"CommandTimeout": 1000, "TimeBetweenCommandsMin": 1000, "TimeBetweenCommandsMax": 5000}),
    ],
    "Control room shift": [
        _handler("BrowserChrome", "00:00:00", "24:00:00", [
            ("browse", [f"{INTRANET}/ops/rolling-schedule"], 1800000),
            ("browse", [f"{INTRANET}/ops/production-dashboard"], 1200000)],
            {"stickiness": 40, "stickiness-depth-min": 1, "stickiness-depth-max": 4}, "about:blank"),
        _handler("Excel", "00:00:00", "24:00:00", [("create", ["%homedrive%%homepath%\\Documents"], 3600000)]),
        _handler("Outlook", "00:00:00", "24:00:00", [
            ("create", ["CurrentUser", "Random", "", "", "Random", "Random", "PlainText", ""], 7200000)]),
    ],
}

#: The saved timeline each group runs (for the group's "Apply Timeline").
GROUP_TIMELINE = {OFFICE: "Mill office workday", ENGINEERS: ENGINEERS_TIMELINE, CONTROL: "Control room shift"}


# -- seeding ------------------------------------------------------------------------------


def seed_machines(s: AppSeed) -> None:
    """GHOSTS 9.8.1 can't update a machine (PUT /api/machines/{id} fails with an EF tracking
    error) and only marks a deleted one deleted (a POST with its id then does nothing). So
    seeded machines are created once and never deleted; to change one, give it a new host.
    Machines that aren't the seed's (is_seed_machine) are left alone."""
    have = {str(m["id"]).lower(): m for m in s.api.get("/api/machines") or []}
    keep = []
    # GHOSTS lists machines newest report first: create the last one first, so a fresh
    # database lists them in the order above
    for m in reversed(MACHINES):
        body = machine_body(m)
        keep.append(body["id"])
        existing = have.get(body["id"])
        if existing is None:
            s.log(f"+ machine {m.host}")
            s.stats.created += 1
            s.api.post("/api/machines", body)
            continue
        diff = differences(body, existing, MACHINE_COMPARE)
        if diff:
            raise SeedError(f"machine {m.host} differs ({', '.join(diff)}), and GHOSTS can't update a "
                            "machine: give it a new host name in seed/ghosts.py")
        s.stats.unchanged += 1
    _left_alone(s, "machine", [m.get("name") or m.get("id") for m in have.values() if not is_seed_machine(m)])
    s.prune("machine", [m for m in have.values() if is_seed_machine(m)], keep, "/api/machines/{id}")
    listed = {str(m["id"]).lower() for m in s.api.get("/api/machines") or []}
    hidden = [m.host for m in MACHINES if machine_id(m.host) not in listed]
    if hidden:
        raise SeedError(f"machines {', '.join(hidden)} were deleted in GHOSTS, which only hides a deleted "
                        "machine and can't bring it back: give them new host names in seed/ghosts.py")


def _activity_key(a: dict[str, Any]) -> tuple[str, str, str, str]:
    return (a.get("handler") or "", a.get("command") or "", a.get("commandArg") or "",
            str(a.get("createdUtc") or "").replace(" ", "T")[:16])


def client_log(records: list[dict[str, Any]]) -> str:
    """The records as a GHOSTS client's results log: one `TIMELINE|<time>|<json>` line each."""
    lines = []
    for r in records:
        data = {"Handler": r["handler"], "Command": r["command"], "CommandArg": r["commandArg"],
                "Result": r["result"]}
        lines.append(f"TIMELINE|{r['createdUtc'].replace('T', ' ')}|{json.dumps(data)}")
    return "\n".join(lines)


def seed_activity(s: AppSeed, wait_s: float = 60.0, sleep=time.sleep, clock=time.monotonic) -> None:
    """Each machine's day of activity, posted the way a GHOSTS client reports it
    (`POST /api/clientresults` with the machine's id in `ghosts-id`): GHOSTS's own
    `POST /api/machines/{id}/activity` never saves (9.8.1). Results are queued and written
    every 10 s, so this waits until they show, or a second run would post them again.
    Records can't be deleted, so only the missing ones are posted."""
    pending: dict[str, int] = {}
    for m in MACHINES:
        mid = machine_id(m.host)
        have = s.api.get(f"/api/machines/{mid}/activity?skip=0&take=500") or []
        seen = {_activity_key(a) for a in have}
        missing = []
        for rec in activity_records(m):
            if _activity_key(rec) in seen:
                s.stats.unchanged += 1
                continue
            s.log(f"+ activity {m.host} {rec['createdUtc'][11:16]} {rec['handler']} {rec['command']}")
            s.stats.created += 1
            missing.append(rec)
        if missing:
            s.api.request("POST", "/api/clientresults", {"Log": client_log(missing)},
                          headers={"ghosts-id": mid, "ghosts-name": m.host})
            pending[mid] = len(have) + len(missing)
    deadline = clock() + wait_s
    while pending:
        for mid in list(pending):
            if len(s.api.get(f"/api/machines/{mid}/activity?skip=0&take=500") or []) >= pending[mid]:
                del pending[mid]
        if not pending:
            break
        if clock() > deadline:
            raise SeedError(f"GHOSTS didn't record the posted activity within {wait_s:.0f} s")
        sleep(2.0)


def seed_groups(s: AppSeed) -> dict[str, int]:
    """The three groups with their machines; returns group key -> GHOSTS group id. Prunes a
    second group with a seed name, and the groups GHOSTS makes by itself (names ending in
    "*") whose machines are all the seed's; leaves every other group alone."""
    have = s.api.get("/api/machinegroups") or []
    by_name: dict[str, dict[str, Any]] = {}
    extra, theirs = [], []
    seeded = {machine_id(m.host) for m in MACHINES} | {machine_id(h) for h in RETIRED_HOSTS}
    for g in have:
        members = {str(x.get("machineId") or "").lower() for x in g.get("groupMachines") or []}
        if g.get("name") in GROUPS.values() and g["name"] not in by_name:
            by_name[g["name"]] = g
        elif g.get("name") in GROUPS.values():  # a second group with a seed name
            extra.append(g)
        elif str(g.get("name") or "").endswith("*") and members and members <= seeded:
            extra.append(g)  # GHOSTS made it by itself, for the seed's machines
        else:
            theirs.append(g)
    _left_alone(s, "machine group", [g.get("name") or g.get("id") for g in theirs])
    out = {}
    for key, name in GROUPS.items():
        g = by_name.get(name)
        if g is None:
            s.log(f"+ machine group {name!r}")
            s.stats.created += 1
            s.api.post("/api/machinegroups", {"name": name, "groupMachines": [], "status": "Active"})
            g = next(x for x in s.api.get("/api/machinegroups") or [] if x.get("name") == name)
        else:
            s.stats.unchanged += 1
        gid = int(g["id"])
        out[key] = gid
        want = {machine_id(m.host) for m in MACHINES if m.group == key}
        members = {str(x["machineId"]).lower() for x in g.get("groupMachines") or []}
        host = {machine_id(m.host): m.host for m in MACHINES}
        for mid in sorted(want - members, key=lambda x: host[x]):
            s.log(f"+ machine group {name!r}: {host[mid]}")
            s.stats.created += 1
            s.api.post(f"/api/machinegroups/{gid}/{mid}")
        for mid in sorted(members - want):
            s.log(f"- machine group {name!r}: {host.get(mid, mid)} (not in the seed)")
            s.stats.deleted += 1
            s.api.request("DELETE", f"/api/machinegroups/{gid}/{mid}", missing_ok=True)
        s.stats.unchanged += len(want & members)
    s.prune("machine group", extra, [], "/api/machinegroups/{id}")
    return out


def reset_timelines(s: AppSeed) -> None:
    """The saved timelines as seeded (the push scene edits one on camera). A second one with
    a seed name is deleted; any other saved timeline is left alone."""
    have = s.api.get("/api/savedtimelines") or []
    by_name: dict[str, dict[str, Any]] = {}
    extra, theirs = [], []
    for t in have:
        if t.get("name") in TIMELINES and t["name"] not in by_name:
            by_name[t["name"]] = t
        elif t.get("name") in TIMELINES:  # a second one with a seed name
            extra.append(t)
        else:
            theirs.append(t)
    _left_alone(s, "saved timeline", [t.get("name") or t.get("id") for t in theirs])
    for name, handlers in TIMELINES.items():
        body = {"name": name, "timeLineHandlers": handlers}
        t = by_name.get(name)
        s.ensure("saved timeline", repr(name), body, existing=t, create="/api/savedtimelines",
                 update=f"/api/savedtimelines/{t['id']}" if t else None)
    s.prune("saved timeline", extra, [], "/api/savedtimelines/{id}")


def timeline_id(s: AppSeed, name: str) -> str:
    return next(t["id"] for t in s.api.get("/api/savedtimelines") or [] if t.get("name") == name)


def seed_npcs(s: AppSeed) -> None:
    have = {str(n["id"]).lower(): n for n in s.api.get("/api/npcs") or []}
    keep = [npc_id(m.person.key) for m in MACHINES]
    _left_alone(s, "NPC", [_npc_label(n) for n in have.values() if not is_seed_npc(n)])
    s.prune("NPC", [n for n in have.values() if is_seed_npc(n)], keep, "/api/npcs/{id}", label=_npc_label)
    # first create the missing ones without relationships (a relationship needs the other
    # NPC to exist, and GHOSTS mirrors it into the social graph only on update) ...
    fresh = set()
    for m in MACHINES:
        nid = npc_id(m.person.key)
        if nid not in have:
            s.log(f"+ NPC {m.person.name}")
            s.stats.created += 1
            s.api.post("/api/npcs", npc_profile(m, with_relationships=False))
            fresh.add(nid)
    # ... then make every profile match, relationships included
    for m in MACHINES:
        nid = npc_id(m.person.key)
        body = npc_profile(m)
        existing = s.api.get(f"/api/npcs/{nid}").get("npcProfile") or {}
        diff = [k for k in body if not same(body[k], existing.get(k))]
        if not diff:
            if nid not in fresh:
                s.stats.unchanged += 1
            continue
        if nid not in fresh:
            s.log(f"~ NPC {m.person.name}: {', '.join(diff[:4])}")
            s.stats.updated += 1
        s.api.put(f"/api/npcs/{nid}", body)


def _npc_label(n: dict[str, Any]) -> str:
    name = (n.get("npcProfile") or {}).get("name") or {}
    return " ".join(x for x in (name.get("first"), name.get("last")) if x) or str(n.get("id"))


def health_log(when: str) -> str:
    """One client health report, as a GHOSTS client sends it: `HEALTH|<time>|<json>`."""
    data = {"Permssions": "User", "LoggedOnUsers": [], "Internet": True, "ExecutionTime": 0,
            "Errors": [], "Stats": {}}
    return f"HEALTH|{when}|{json.dumps(data)}"


def check_in(s: AppSeed, wait_s: float = 45.0, sleep=time.sleep, clock=time.monotonic) -> None:
    """Report health for every machine, as its client would on its regular check-in, so the
    Machines page shows it Up: GHOSTS marks a machine Down 30 min after its last report, and
    there are no clients here. Goes through `POST /api/clientresults` with `ghosts-id`, which
    stamps the machine's last report without touching its name (a `/api/clientid` check-in
    would lowercase it), and adds a health record, not an activity line. GHOSTS lists machines
    newest report first and writes the queued reports as one batch: after a check-in the page
    lists the office machines first (OFF-WS-07 … CR-WS-02), as the narration names them. Not
    counted as a change: it's a heartbeat, and it runs on every seed and take."""
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    for m in reversed(MACHINES):
        s.api.request("POST", "/api/clientresults", {"Log": health_log(when)},
                      headers={"ghosts-id": machine_id(m.host), "ghosts-name": m.host})
        sleep(0.1)
    want = {machine_id(m.host) for m in MACHINES}
    deadline = clock() + wait_s
    while True:
        down = [m.get("name") for m in s.api.get("/api/machines") or []
                if str(m.get("id")).lower() in want and m.get("statusUp") != "Up"]
        if not down:
            return
        if clock() > deadline:
            raise SeedError(f"GHOSTS still shows {', '.join(map(str, down))} Down after a check-in")
        sleep(2.0)


def seed(s: AppSeed) -> None:
    seed_machines(s)
    seed_activity(s)
    seed_groups(s)
    reset_timelines(s)
    seed_npcs(s)
    check_in(s)


def reset(s: AppSeed) -> None:
    for g in s.api.get("/api/machinegroups") or []:
        if g.get("name") in GROUPS.values():
            s.delete("machine group", repr(g["name"]), f"/api/machinegroups/{g['id']}", check=False)
    for t in s.api.get("/api/savedtimelines") or []:
        if t.get("name") in TIMELINES:
            s.delete("saved timeline", repr(t["name"]), f"/api/savedtimelines/{t['id']}", check=False)
    for m in MACHINES:
        s.delete("NPC", m.person.name, f"/api/npcs/{npc_id(m.person.key)}")
