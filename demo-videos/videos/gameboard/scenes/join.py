"""gameboard / join: soc-2 opens the skills day, enrolls, and joins the captain's team with
its team-up code. The team shows "SOC Day Shift": the enroll scene says an admin approves the
name, so here it's already approved (saying it's pending again would repeat that).

setup() puts the video's team at "captain" (soc-1 enrolled alone, the name approved) and
generates a fresh code (gameboard.invite_code), which run() types."""

import re

from demo_videos import seeding

TEAM = "SOC Day Shift"

#: The seeded game (seed/gameboard.py GAME_NAME): a stack can have games of its own, listed first.
GAME = "Brightwater Skills Day"
#: The seeded game's card texts (seed/gameboard.py cardText1 and cardText2): a card shows
#: these, not the game's name or id.
CARD_BADGE = "Brightwater"
CARD_TITLE = "Skills Day"


def _exactly(text):
    return re.compile(rf"^\s*{re.escape(text)}\s*$")


def game_card(page):
    """The seeded game's card on the home page (its first, the Featured one): the one whose
    badge and title are exactly the seeded game's, so a "Skills Day Archive" listed first
    isn't it."""
    return (page.locator(".hover-wrapper")
            .filter(has=page.locator("app-game-card .game-front .cool-badge", has_text=_exactly(CARD_BADGE)))
            .filter(has=page.locator("app-game-card .game-tag-bg h1", has_text=_exactly(CARD_TITLE)))
            .first)


def open_button(page):
    """The Open Game button on the seeded game's card (its overlay shows once it's hovered)."""
    return game_card(page).get_by_role("button", name="Open Game")


def setup(demo, vars):
    gameboard = seeding.module("gameboard")
    s = seeding.app(vars["stack"], "gameboard", log=lambda m: None)
    captain = gameboard.ensure_video_team(s, "captain", approved=True)
    vars["code"] = gameboard.invite_code(s, captain)
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(game_card(page), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page
    enroll = page.locator("app-player-enroll")

    demo.beat("redeem")
    demo.hover(game_card(page), dwell_s=0.6)
    demo.click(open_button(page))
    with demo.hidden():
        demo.wait(enroll.get_by_role("button", name="Enroll", exact=True), timeout_s=20)
    demo.scroll(to=enroll.get_by_role("button", name="Enroll", exact=True))
    demo.click(enroll.get_by_role("button", name="Enroll", exact=True))
    demo.click(enroll.get_by_role("button", name="Confirm"), submits=True)
    if demo.dry_run:
        for b in ("joined",):
            demo.beat(b)
        return
    team_up = enroll.get_by_placeholder("Enter your invitation code here to join a team")
    with demo.hidden():
        demo.wait(team_up, timeout_s=20)
    demo.scroll(to=team_up)
    demo.type(team_up, vars["code"])
    demo.click(enroll.get_by_role("button", name="Join"), submits=True)

    demo.beat("joined")
    status = page.locator("app-player-session")
    name = status.locator(".team-leader-name-text").get_by_text(TEAM, exact=True)
    with demo.hidden():
        demo.wait(name, timeout_s=20)
    demo.hover(status.get_by_text("TEAM", exact=False).first, dwell_s=0.8)
    demo.hover(name, dwell_s=0.8)
    with demo.keep():
        demo.hover(status.get_by_text("SOC Analyst 2", exact=True), dwell_s=1.0)
