"""Fixed ids for everything the seed creates, and the ones apps share.

Every seeded object gets a name-based UUID (version 5), so a second run finds what the first
one made, and other apps can point at it without looking it up:

    seed_id("gallery", "exhibit", "brightwater")  -> always the same UUID

The parts are stable *keys*, not display names: renaming the exhibit on screen keeps its id.
Never change `SEED_NAMESPACE` or an existing key; that would orphan the objects already in
the stack's databases (a `--reset` with the old ids would no longer find them).

User ids are Keycloak's: each seed user's id is fixed to
`uuid5(_USER_NS, "crucible-walkthrough/<username>")` by `user_id()`, and
`deploy/stack/seed-users.py` creates the Keycloak users with those ids (a unit test pins the
values, so they never drift). The prefix is only part of the uuid5 name.
"""

from __future__ import annotations

import uuid

#: The namespace of every seed id. Fixed forever.
SEED_NAMESPACE = uuid.UUID("3b0f5e2a-8c41-4d7e-9f26-6a1d2c9b7e05")

#: Keycloak user ids (deploy/stack/seed-users.py writes the users with them). Fixed forever.
_USER_NS = uuid.UUID("6f1c2b8e-7d3a-4c55-9a40-b1e5c0d2a7f3")
#: From before the rename to demo-videos; changing it would change every seeded user's id.
_USER_PREFIX = "crucible-walkthrough"


def seed_id(app: str, kind: str, *keys: str) -> str:
    """The fixed id of a seeded object: uuid5 of "app/kind/key1/key2..." (lowercase)."""
    if not app or not kind or not keys or not all(keys):
        raise ValueError("seed_id needs an app, a kind and at least one non-empty key")
    name = "/".join([app, kind, *keys]).lower()
    return str(uuid.uuid5(SEED_NAMESPACE, name))


def user_id(username: str) -> str:
    """A seed user's Keycloak id (the `sub` of their tokens)."""
    return str(uuid.uuid5(_USER_NS, f"{_USER_PREFIX}/{username}"))


# -- the seed users (docs/scenario.md, deploy/stack/seed-users.py) -----------------------

#: username -> the name Keycloak shows (first + last name).
USERS: dict[str, str] = {
    "admin": "Exercise Admin",
    "planner": "Exercise Planner",
    "facilitator": "Exercise Facilitator",
    "soc-1": "SOC Analyst 1",
    "soc-2": "SOC Analyst 2",
    "ot-1": "Plant OT Engineer 1",
    "ot-2": "Plant OT Engineer 2",
    "ic-1": "Incident Command Lead 1",
    "ic-2": "Incident Command Member 2",
}

#: The exercise teams: key -> (name, short name, members). Every app that has teams uses
#: these three, with ids seed_id(<app>, "team", <key>).
TEAMS: dict[str, tuple[str, str, list[str]]] = {
    "soc": ("SOC", "SOC", ["soc-1", "soc-2"]),
    "plant-ot": ("Plant OT", "OT", ["ot-1", "ot-2"]),
    "incident-command": ("Incident Command", "IC", ["ic-1", "ic-2"]),
}

# -- ids other apps refer to ------------------------------------------------------------

#: Gallery: the collection "Brightwater Steel Works ransomware" and its exhibit.
GALLERY_COLLECTION = seed_id("gallery", "collection", "brightwater")
GALLERY_EXHIBIT = seed_id("gallery", "exhibit", "brightwater")

#: Player: the view "Brightwater Ransomware Exercise".
PLAYER_VIEW = seed_id("player", "view", "brightwater")

#: CITE: the evaluation "Brightwater Ransomware Exercise".
CITE_EVALUATION = seed_id("cite", "evaluation", "brightwater")

#: Caster: the project "Brightwater" and its "team-range" directory (where the team
#: workspaces live).
CASTER_PROJECT = seed_id("caster", "project", "brightwater")
CASTER_DIRECTORY = seed_id("caster", "directory", "team-range")

#: Steamfitter: the scenario template "Brightwater injects". Steamfitter picks its ids
#: itself (its create forms take no id), so other seeds find it by this name
#: (seed/steamfitter.py `template_id()`).
STEAMFITTER_TEMPLATE_NAME = "Brightwater injects"

#: TopoMojo: the workspace "Brightwater HMI forensics". TopoMojo writes workspace ids as 32
#: hex digits without dashes (Guid "n" format); Gameboard's challenge spec refers to it by this.
TOPOMOJO_WORKSPACE = uuid.UUID(seed_id("topomojo", "workspace", "brightwater-hmi-forensics")).hex

#: CITE: the team types "Response team" and "Exercise control" (seed/cite.py). Blueprint's
#: MSEL teams name them, so its push gives each CITE team a type that already exists.
CITE_TEAM_TYPE_RESPONSE = seed_id("cite", "team-type", "response")
CITE_TEAM_TYPE_CONTROL = seed_id("cite", "team-type", "control")

#: Caster: the project "Brightwater Exercise Network", the Proxmox network the Caster video
#: shows (seed/caster.py). Alloy's template uses CASTER_DIRECTORY above, not this.
CASTER_NETWORK_PROJECT = seed_id("caster", "project", "exercise-network")

#: Player: the view template "Brightwater Exercise Template" (seed/player.py), saved as a
#: Player view template (`isTemplate`). Alloy's event templates copy this view for every
#: launch; the exercise view above stays a normal view.
PLAYER_TEMPLATE_VIEW = seed_id("player", "view", "brightwater-template")

#: Steamfitter: the scenario template "Brightwater plant OT injects", a shorter set of
#: control-room injects (seed/steamfitter.py). Alloy's Plant OT event template uses it.
STEAMFITTER_OT_TEMPLATE_NAME = "Brightwater plant OT injects"
