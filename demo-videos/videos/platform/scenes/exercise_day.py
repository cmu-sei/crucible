"""platform / player-exercise-day: the facilitator in the exercise's Player view on Incident
Command, whose only tabs are Gallery and CITE (so no Virtual Machines tab is ever on screen):
the team name, the Gallery and CITE tabs pointed at (CITE isn't opened: inside Player it would
show the facilitator's own CITE team and the official score too early), then the team menu
over the three response teams, closed with Escape.

A trimmed copy of the Player video's facilitator.py, whose locator helpers it loads from that
file (no second copy; REUSES puts it in this video's content hash). Picking a team saves it as
the facilitator's primary team in Player, so setup() picks Incident Command off camera if an
earlier take (or the Player video, whose setup() picks Exercise Control) left another one.
The scene's `before:` calls put Gallery at move 1, inject 1 and CITE at move 1."""

import importlib.util
from pathlib import Path

from demo_videos import seeding

REUSES = ["player/scenes/facilitator.py"]

_spec = importlib.util.spec_from_file_location(
    "player_facilitator", Path(__file__).resolve().parents[2] / "player" / "scenes" / "facilitator.py")
_fac = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_fac)
tab, team_name = _fac.tab, _fac.team_name

TEAM = "Incident Command"


#: The stack config (vars["stack"]), set by setup() and run(): frame_sel() finds apps by their URLs.
_stack = None


def frame_sel(app):
    """The selector of the iframe that shows `app` (its base_url in the stack config)."""
    return _stack.frame_selector(app)

def frame(page, host):
    return page.locator(frame_sel(host))


def setup(demo, vars):
    global _stack
    _stack = vars["stack"]
    player = seeding.module("player")
    player.delete_brief(seeding.app(vars["stack"], "player", log=lambda m: None))
    page = demo.page
    demo.wait(team_name(page), timeout_s=30)
    if team_name(page).inner_text().strip() != TEAM:
        page.locator('button[aria-label="Select a Team"]').click()
        page.get_by_role("menuitem", name=TEAM, exact=True).click()
        page.wait_for_timeout(1000)
        page.reload(wait_until="load")
    demo.wait(team_name(page).get_by_text(TEAM, exact=True), timeout_s=30)
    demo.wait(tab(page, "CITE"), timeout_s=30)
    demo.wait(frame(page, "gallery"), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)  # the Gallery tab fills in


def run(demo, vars):
    global _stack
    _stack = vars["stack"]
    page = demo.page

    demo.beat("view")
    demo.hover(team_name(page), dwell_s=1.0)
    # over the Gallery tab's content (not the view title or "Team:", whose tooltips show the
    # full name and the team's id)
    demo.move((700, 380))
    demo.pause(1.2)
    demo.move((1250, 560))
    demo.pause(1.2)
    demo.move((1000, 450))
    demo.pause(0.6)

    demo.beat("tabs")
    # the two tabs are pointed at, not opened: CITE's tab would show the facilitator's own
    # CITE team (EXCON) and the official score before the after action explains it
    demo.hover(tab(page, "Gallery"), dwell_s=1.0)
    demo.hover(tab(page, "CITE"), dwell_s=1.4)
    demo.move((700, 380))
    demo.pause(0.8)
    demo.move((1000, 450))
    demo.pause(0.6)

    demo.beat("menu")
    demo.click(page.locator('button[aria-label="Select a Team"]'))
    menu = page.get_by_role("menu")
    demo.wait(menu)
    for name in ("SOC", "Plant OT", TEAM):
        demo.hover(menu.get_by_role("menuitem", name=name, exact=True), dwell_s=0.4)
    with demo.keep():
        demo.key("Escape")
        demo.pause(0.8)
