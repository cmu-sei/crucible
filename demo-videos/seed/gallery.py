"""Gallery: the Brightwater collection, its cards and articles, and the exercise exhibit.

What it creates (docs/scenario.md, docs/storyboards/gallery.md):

- the collection "Brightwater Steel Works ransomware" with the cards Intel, News, Social
  Media and Plant Reports, and 13 articles over moves 0-2 (one exercise day);
- the exhibit "Brightwater Ransomware Exercise" on it, at move 1 (inject 1), with the teams
  SOC, Plant OT and Incident Command, two participants each;
- which team sees which card and which article: Plant OT alone gets the operator's report of
  HMI screens going dark, and Incident Command gets the local news story about the line
  going down in move 2;
- the Gallery users for every seed user, and memberships: planner manages the collection
  and the exhibit, facilitator manages the exhibit (to advance the move) and observes the
  collection;
- facilitator is an exhibit observer attached to Incident Command, so their wall shows a
  team's cards (switchable to any team) and, with `showAdvanceButton`, the Advance button.

`reset()` deletes the exhibit and the collection (Gallery cascades to their cards, articles,
teams, team links and the participants' read state), so `--reset` gives fresh unread counts.

Helpers for scene setup (see seed/README.md): `set_move()`, `delete_article()`.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import ids
from .core import AppSeed

CLIENT = "gallery.ui"
SCOPE = "openid gallery"

COLLECTION_ID = ids.GALLERY_COLLECTION
EXHIBIT_ID = ids.GALLERY_EXHIBIT
COLLECTION_NAME = "Brightwater Steel Works ransomware"
COLLECTION_DESCRIPTION = (
    "Scenario information for the Brightwater Steel Works ransomware exercise, run by the "
    "Allegheny Regional Cyber Response Team."
)
EXHIBIT_NAME = "Brightwater Ransomware Exercise"
EXHIBIT_DESCRIPTION = "Multi-team exercise: SOC, Plant OT and Incident Command."
#: Where the exhibit starts; the video advances it to move 2.
START_MOVE, START_INJECT = 1, 1

# Gallery's built-in role ids (Gallery.Api.Data: CollectionRole, ExhibitRole)
ROLE_MANAGER = "1a3f26cd-9d99-4b98-b914-12931e786198"
ROLE_OBSERVER = "39aa296e-05ba-4fb0-8d74-c92cf3354c6f"
ROLE_MEMBER = "f870d8ee-7332-4f7f-8ee0-63bd07cfd7e4"

#: Memberships: username -> role id. admin gets Manager when it creates the objects.
COLLECTION_MEMBERS = {"admin": ROLE_MANAGER, "planner": ROLE_MANAGER, "facilitator": ROLE_OBSERVER}
EXHIBIT_MEMBERS = {"admin": ROLE_MANAGER, "planner": ROLE_MANAGER, "facilitator": ROLE_MANAGER}

SOC, OT, IC = "soc", "plant-ot", "incident-command"
ALL = (SOC, OT, IC)

#: Exhibit observers: username -> the team they are attached to. An observer can switch the
#: wall to any team, and as an exhibit manager also sees the wall's Advance button, which is
#: how the facilitator advances the move on camera (videos/gallery, scene "advance").
OBSERVERS = {"facilitator": IC}

#: card key -> (name, description, teams whose wall shows it)
CARDS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "intel": ("Intel", "Threat intelligence and indicators from the response team and partners.", ALL),
    "news": ("News", "Local and regional news coverage.", ALL),
    "social": ("Social Media", "Public posts that mention the mill.", ALL),
    "plant": ("Plant Reports", "Reports from the control rooms and plant operations.", (OT, IC)),
}


@dataclass(frozen=True)
class Article:
    key: str
    card: str
    move: int
    inject: int
    teams: tuple[str, ...]
    name: str
    summary: str
    paragraphs: tuple[str, ...]
    source_type: str  # News, Social, Email, Phone, Intel, Reporting, Orders
    source_name: str
    time: str  # HH:MM on the exercise day, as shown on screen
    status: str = "Gray"  # Gray, Red, Orange, Yellow, Green

    @property
    def id(self) -> str:
        return ids.seed_id("gallery", "article", self.key)

    @property
    def date_posted(self) -> str:
        h, m = (int(x) for x in self.time.split(":"))
        return f"{EXERCISE_DAY}T{h + UTC_OFFSET_H:02d}:{m:02d}:00Z"


#: The exercise day (a Tuesday). Gallery shows post times in the browser's time zone, and the
#: recorder's Chromium runs in UTC, so times are stored as UTC with no offset: what the
#: screen shows matches the clock times in the article text (Eastern time in the story).
EXERCISE_DAY = "2026-11-17"
UTC_OFFSET_H = 0

ARTICLES: tuple[Article, ...] = (
    # -- move 0: background, before the exercise starts ---------------------------------
    Article(
        "m0-phishing-advisory", "intel", 0, 0, ALL,
        "Advisory: invoice phishing aimed at Mon Valley mills",
        "Regional response team warns of macro-laden invoice emails sent to metals producers.",
        ("Since Friday, at least four manufacturers in the Mon Valley have received emails that "
         "look like overdue invoices from a freight broker. The attached spreadsheet asks the "
         "reader to enable macros.",
         "The macro installs a loader that phones home over HTTPS. Block the sender domain "
         "freightline-billing.example and report any opened attachments."),
        "Intel", "Allegheny Regional Cyber Response Team", "06:30", "Yellow"),
    Article(
        "m0-caster-restart", "news", 0, 0, ALL,
        "Brightwater restarts No. 2 caster after maintenance",
        "The mill's second caster is running again after a two-week rebuild.",
        ("Brightwater Steel Works restarted its No. 2 continuous caster on Monday after a "
         "planned two-week rebuild. The company says the hot strip mill is back at full "
         "schedule for winter orders.",
         "About 1,400 people work at the riverfront plant."),
        "News", "Monview Daily Record", "06:45"),
    # -- move 1: detection -------------------------------------------------------------
    Article(
        "m1-off-ws-12-beacon", "intel", 1, 0, (SOC, IC),
        "OFF-WS-12 beaconing to an unknown external host",
        "An accounts payable workstation opened an invoice attachment and now calls out every 60 seconds.",
        ("At 07:58 a user in accounts payable opened Invoice_0311.xlsm on OFF-WS-12. Since then "
         "the workstation has made an HTTPS connection to 203.0.113.47 every 60 seconds.",
         "The sender matches this morning's regional phishing advisory. The workstation is "
         "still on the network."),
        "Reporting", "Brightwater SOC", "08:12", "Orange"),
    Article(
        "m1-email-lockout", "social", 1, 0, ALL,
        "Office staff post about being locked out of email",
        "Employees are complaining in public about lost access to email and shared drives.",
        ("\"Anyone else at Brightwater locked out of email this morning? Whole office is "
         "back on the phones.\"",
         "The post has 38 replies. Several say files on the shared drive now end in .bwlock."),
        "Social", "@monview_marla", "08:40", "Yellow"),
    Article(
        "m1-eng-ws-03-slow", "plant", 1, 0, (OT,),
        "ENG-WS-03 unresponsive in the melt shop engineering office",
        "An engineering workstation is pegged at full CPU by an unknown service.",
        ("Controls engineers report that ENG-WS-03 stopped responding during a ladder logic "
         "review. Task Manager shows a service named svcupd using all four cores.",
         "Project files on the engineering share have been renamed with a .bwlock extension. "
         "ENG-WS-04 looks normal so far."),
        "Reporting", "Melt shop controls engineering", "08:55", "Orange"),
    Article(
        "m1-lockharbor", "intel", 1, 1, ALL,
        "Ransomware identified as LockHarbor",
        "The .bwlock extension and ransom note match the LockHarbor ransomware family.",
        ("Samples from OFF-WS-12 and ENG-WS-03 match LockHarbor. The family spreads over SMB "
         "with stolen domain credentials and stops services before it encrypts.",
         "In earlier incidents it reached plant networks through engineering workstations. "
         "Isolate engineering hosts from the OT network until they are checked."),
        "Intel", "Allegheny Regional Cyber Response Team", "09:20", "Red"),
    # -- move 2: containment of the spread into OT ---------------------------------------
    Article(
        "m2-hmi-dark", "plant", 2, 0, (OT,),
        "Operator report: HMI screens going dark on the hot strip mill",
        "HSM-HMI-02 screens went black one after another, and a ransom note appeared.",
        ("At 09:58 the operator screens on HSM-HMI-02 went black one after another. A ransom "
         "note came up on the second display.",
         "The crew moved the finishing stands to manual control. BF-HMI-01 on the blast "
         "furnace is still responding. HIST-01 stopped updating trends at 09:52."),
        "Reporting", "Hot strip mill control room, B shift", "10:05", "Red"),
    Article(
        "m2-historian-callout", "intel", 2, 0, (SOC, OT),
        "Process historian HIST-01 contacted the same external host",
        "Firewall logs show HIST-01 reached 203.0.113.47 shortly before the HMI failures.",
        ("Firewall logs show HIST-01 opened two connections to 203.0.113.47 at 09:47. The "
         "historian sits in the plant DMZ and should not reach the internet.",
         "Traffic came through a firewall rule added for a vendor support session last year."),
        "Reporting", "Brightwater SOC", "10:20", "Red"),
    Article(
        "m2-manual-control", "plant", 2, 0, (OT, IC),
        "Hot strip mill in manual control; blast furnace stable",
        "Operations has stopped rolling and is holding the furnace at reduced wind.",
        ("Rolling on the hot strip mill has stopped. Slabs are being held in the reheat "
         "furnace. The blast furnace is stable at reduced wind and casting continues.",
         "Operations estimates it can hold this state for about eight hours without a "
         "decision on restart."),
        "Reporting", "Plant operations manager", "10:30", "Orange"),
    Article(
        "m2-line-down", "news", 2, 0, (IC,),
        "Line down at Brightwater Steel Works, crews sent home",
        "Workers say a computer problem stopped the mill's main rolling line this morning.",
        ("The hot strip mill at Brightwater Steel Works stopped late this morning. Workers "
         "leaving the plant said a computer problem shut down the line, and the second "
         "shift was told not to report.",
         "The company has not answered calls asking whether the outage is a cyberattack."),
        "News", "Monview Daily Record", "10:35", "Red"),
    Article(
        "m2-quiet-stacks", "social", 2, 0, (OT, IC),
        "Residents notice the mill has gone quiet",
        "A photo of idle stacks at the mill is being shared widely.",
        ("\"Never seen Brightwater this quiet on a weekday. No steam off the mill at all.\"",
         "The photo of the riverfront has been shared about 600 times in an hour."),
        "Social", "@riverroad_runs", "10:40", "Yellow"),
    Article(
        "m2-leak-site", "intel", 2, 0, (SOC, IC),
        "Leak site lists Brightwater with a 72-hour countdown",
        "The LockHarbor leak site posted screenshots of accounting folders.",
        ("A LockHarbor leak site added an entry for brightwater-steel at 10:44. It shows "
         "screenshots of accounts payable folders and a 72-hour countdown.",
         "No ransom amount is posted yet."),
        "Intel", "Allegheny Regional Cyber Response Team", "10:48", "Red"),
    Article(
        "m2-reporter-email", "news", 2, 0, (IC,),
        "Reporter asks whether the shutdown is a cyberattack",
        "A local news site wants a statement from the plant before 1 p.m.",
        ("A reporter emailed the plant's communications office asking whether the shutdown "
         "is a cyberattack and whether customer data was taken.",
         "The story runs at 1 p.m. with or without a statement."),
        "Email", "Allegheny Riverwire", "10:50", "Orange"),
)


def card_id(key: str) -> str:
    return ids.seed_id("gallery", "card", key)


def team_id(key: str) -> str:
    return ids.seed_id("gallery", "team", key)


def _link_id(kind: str, *keys: str) -> str:
    return ids.seed_id("gallery", kind, *keys)


# -- seed and reset ---------------------------------------------------------------------


def seed(s: AppSeed) -> None:
    api = s.api
    users(s)

    # the collection, its memberships, cards and articles
    s.ensure_by_id("collection", repr(COLLECTION_NAME),
                   {"id": COLLECTION_ID, "name": COLLECTION_NAME, "description": COLLECTION_DESCRIPTION},
                   path=f"/api/collections/{COLLECTION_ID}", create="/api/collections")
    _memberships(s, "collection", COLLECTION_ID, COLLECTION_MEMBERS,
                 list_path=f"/api/collections/{COLLECTION_ID}/memberships",
                 create=f"/api/collections/{COLLECTION_ID}/memberships",
                 item_path="/api/collections/memberships/{id}", parent_key="collectionId")

    cards = {c["id"]: c for c in api.get(f"/api/collections/{COLLECTION_ID}/cards") or []}
    for key, (name, desc, _teams) in CARDS.items():
        cid = card_id(key)
        s.ensure("card", repr(name),
                 {"id": cid, "collectionId": COLLECTION_ID, "name": name, "description": desc,
                  "move": 0, "inject": 0},
                 existing=cards.get(cid), create="/api/cards", update=f"/api/cards/{cid}")
    s.prune("card", cards.values(), [card_id(k) for k in CARDS], "/api/cards/{id}")

    articles = {a["id"]: a for a in api.get(f"/api/collections/{COLLECTION_ID}/articles") or []}
    for a in ARTICLES:
        s.ensure("article", repr(a.name), article_body(a), existing=articles.get(a.id),
                 create="/api/articles", update=f"/api/articles/{a.id}")
    s.prune("article", articles.values(), [a.id for a in ARTICLES], "/api/articles/{id}")

    # the exhibit, its memberships and teams
    s.ensure_by_id("exhibit", repr(EXHIBIT_NAME), exhibit_body(), path=f"/api/exhibits/{EXHIBIT_ID}",
                   create="/api/exhibits")
    _memberships(s, "exhibit", EXHIBIT_ID, EXHIBIT_MEMBERS,
                 list_path=f"/api/exhibits/{EXHIBIT_ID}/memberships",
                 create=f"/api/exhibits/{EXHIBIT_ID}/memberships",
                 item_path="/api/exhibits/memberships/{id}", parent_key="exhibitId")

    teams = {t["id"]: t for t in api.get(f"/api/exhibits/{EXHIBIT_ID}/teams") or []}
    for key, (name, short, _members) in ids.TEAMS.items():
        tid = team_id(key)
        s.ensure("team", repr(name),
                 {"id": tid, "exhibitId": EXHIBIT_ID, "name": name, "shortName": short},
                 existing=teams.get(tid), create="/api/teams", update=f"/api/teams/{tid}",
                 compare=["name", "shortName", "exhibitId"])
    s.prune("team", teams.values(), [team_id(k) for k in ids.TEAMS], "/api/teams/{id}")

    # who is on which team
    team_users = {tu["id"]: tu for tu in api.get(f"/api/exhibits/{EXHIBIT_ID}/teamusers") or []}
    want_tu = []
    placements = [(key, user, False) for key, (_n, _s, members) in ids.TEAMS.items() for user in members]
    placements += [(key, user, True) for user, key in OBSERVERS.items()]
    for key, user, observer in placements:
        name = ids.TEAMS[key][0]
        tuid = _link_id("teamuser", key, user)
        want_tu.append(tuid)
        s.ensure("team user", f"{user} on {name}" + (" (observer)" if observer else ""),
                 {"id": tuid, "teamId": team_id(key), "userId": ids.user_id(user), "isObserver": observer},
                 existing=team_users.get(tuid), create="/api/teamusers", recreate=f"/api/teamusers/{tuid}")
    s.prune("team user", team_users.values(), want_tu, "/api/teamusers/{id}",
            label=lambda tu: f"{(tu.get('user') or {}).get('name') or tu.get('userId')} on team {tu.get('teamId')}")

    # which team's wall shows which card
    team_cards = {tc["id"]: tc for tc in api.get(f"/api/exhibits/{EXHIBIT_ID}/teamcards") or []}
    want_tc = []
    for ckey, (cname, _desc, teams_of_card) in CARDS.items():
        for tkey in teams_of_card:
            tcid = _link_id("teamcard", tkey, ckey)
            want_tc.append(tcid)
            s.ensure("team card", f"{cname} for {ids.TEAMS[tkey][0]}",
                     {"id": tcid, "teamId": team_id(tkey), "cardId": card_id(ckey), "move": 0, "inject": 0,
                      "isShownOnWall": True, "canPostArticles": False},
                     existing=team_cards.get(tcid), create="/api/teamcards", update=f"/api/teamcards/{tcid}")
    s.prune("team card", team_cards.values(), want_tc, "/api/teamcards/{id}", label="id")

    # which team receives which article
    team_articles = {ta["id"]: ta for ta in api.get(f"/api/exhibits/{EXHIBIT_ID}/teamarticles") or []}
    want_ta = []
    for a in ARTICLES:
        for tkey in a.teams:
            taid = _link_id("teamarticle", tkey, a.key)
            want_ta.append(taid)
            s.ensure("team article", f"{a.key} for {ids.TEAMS[tkey][0]}",
                     {"id": taid, "exhibitId": EXHIBIT_ID, "teamId": team_id(tkey), "articleId": a.id},
                     existing=team_articles.get(taid), create="/api/teamarticles",
                     recreate=f"/api/teamarticles/{taid}")
    s.prune("team article", team_articles.values(), want_ta, "/api/teamarticles/{id}", label="id")


def reset(s: AppSeed) -> None:
    """Delete the exhibit and the collection; Gallery deletes everything under them."""
    s.delete("exhibit", repr(EXHIBIT_NAME), f"/api/exhibits/{EXHIBIT_ID}")
    s.delete("collection", repr(COLLECTION_NAME), f"/api/collections/{COLLECTION_ID}")


def users(s: AppSeed) -> None:
    """A Gallery user for every seed user (Gallery also adds one at first sign-in)."""
    for username, name in ids.USERS.items():
        uid = ids.user_id(username)
        s.ensure_by_id("user", username, {"id": uid, "name": name}, path=f"/api/users/{uid}",
                       create="/api/users", compare=["name"])


def exhibit_body(move: int = START_MOVE, inject: int = START_INJECT) -> dict:
    return {"id": EXHIBIT_ID, "collectionId": COLLECTION_ID, "name": EXHIBIT_NAME,
            "description": EXHIBIT_DESCRIPTION, "currentMove": move, "currentInject": inject,
            "showAdvanceButton": True}


def article_body(a: Article) -> dict:
    return {
        "id": a.id, "collectionId": COLLECTION_ID, "exhibitId": None, "cardId": card_id(a.card),
        "name": a.name, "summary": a.summary,
        "description": "".join(f"<p>{p}</p>" for p in a.paragraphs),
        "move": a.move, "inject": a.inject, "status": a.status, "sourceType": a.source_type,
        "sourceName": a.source_name, "url": None, "datePosted": a.date_posted, "openInNewTab": False,
    }


def _memberships(s: AppSeed, kind: str, parent_id: str, members: dict[str, str], *, list_path: str,
                 create: str, item_path: str, parent_key: str) -> None:
    """Memberships matched by user (the API picks their ids)."""
    current = s.api.get(list_path) or []
    by_user = {str(m.get("userId")).lower(): m for m in current if m.get("userId")}
    keep = []
    for user, role in members.items():
        uid = ids.user_id(user)
        have = by_user.get(uid)
        body = {parent_key: parent_id, "userId": uid, "roleId": role}
        if have:
            keep.append(have["id"])
            body["id"] = have["id"]
        s.ensure(f"{kind} membership", user, body, existing=have, create=create,
                 update=item_path.format(id=have["id"]) if have else None, compare=["roleId"])
    s.prune(f"{kind} membership", [m for m in current if m.get("userId")], keep, item_path,
            label=lambda m: str(m.get("userId")))


# -- helpers for scene setup -------------------------------------------------------------


def set_move(s: AppSeed, move: int = START_MOVE, inject: int = START_INJECT) -> None:
    """Put the exhibit at `move`/`inject` (default: where the seed starts it)."""
    s.ensure_by_id("exhibit", repr(EXHIBIT_NAME), exhibit_body(move, inject), path=f"/api/exhibits/{EXHIBIT_ID}",
                   create="/api/exhibits")


def delete_article(s: AppSeed, name: str) -> int:
    """Delete every article named `name` in the collection: what a scene that creates an
    article on camera calls in its setup(). Seeded articles can't be deleted this way."""
    seeded = {a.name for a in ARTICLES}
    if name in seeded:
        raise ValueError(f"{name!r} is a seeded article; use a name that is not in the seed")
    items = [a for a in s.api.get(f"/api/collections/{COLLECTION_ID}/articles") or [] if a.get("name") == name]
    return s.prune("article", items, [], "/api/articles/{id}")
