"""gameboard / enroll: soc-1 opens the skills day from the home page, enrolls (and becomes
the team's captain), names the team "SOC Day Shift" (the name waits for an admin's
approval), and generates a team-up code.

Enrolls soc-1, so setup() unenrolls the video's team first (gameboard.ensure_video_team
"none"); a seed run does too."""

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
    gameboard.ensure_video_team(s, "none")
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(game_card(page), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def open_game(demo, page):
    """Hover the seeded game's card on the home page (its overlay shows the dates), and open it."""
    demo.hover(game_card(page), dwell_s=1.0)
    demo.click(open_button(page))
    with demo.hidden():
        demo.wait(page.get_by_role("heading", name="Enrollment"), timeout_s=20)
        page.wait_for_load_state("networkidle")


def run(demo, vars):
    page = demo.page
    enroll = page.locator("app-player-enroll")

    demo.beat("home")
    open_game(demo, page)
    info = page.locator("app-game-info")
    demo.scroll(to=info.get_by_text("Team Size", exact=True))
    demo.hover(info.get_by_text("Session", exact=True), dwell_s=0.6)
    demo.hover(info.get_by_text("Team Size", exact=True), dwell_s=0.6)

    demo.beat("enroll")
    demo.scroll(to=enroll.get_by_role("button", name="Enroll", exact=True))
    demo.click(enroll.get_by_role("button", name="Enroll", exact=True))
    demo.click(enroll.get_by_role("button", name="Confirm"), submits=True)
    if demo.dry_run:
        for b in ("name", "code"):
            demo.beat(b)
        return
    with demo.hidden():
        demo.wait(page.locator("#name-input"), timeout_s=20)
    demo.hover(page.locator("app-player-session").get_by_text("PLAYER", exact=False).first, dwell_s=0.7)

    demo.beat("name")
    demo.type(page.locator("#name-input"), TEAM, clear=True)
    demo.click(page.locator("#name-update-button"), submits=True)
    pending = enroll.get_by_text("pending approval", exact=False)
    with demo.hidden():
        demo.wait(pending, timeout_s=20)
    demo.hover(pending, dwell_s=1.0)

    demo.beat("code")
    code = enroll.locator("input[placeholder^='Generate a code']")
    demo.scroll(to=code)
    demo.hover(enroll.get_by_role("heading", name="Captains"), dwell_s=0.5)
    demo.click(enroll.locator("button").filter(has=page.locator("svg[data-icon=arrows-spin]")), submits=True)
    with demo.hidden():
        demo.wait(lambda: bool(code.input_value()), timeout_s=10)
    with demo.keep():
        demo.hover(code, dwell_s=1.5)
