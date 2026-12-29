"""gameboard / game: the admin opens "Brightwater Skills Day" from the admin game list, reads
the game center's numbers, then the game's challenges (the settings form is cut: scrolling
through it said little), and adds the TopoMojo workspace "Badge reader audit" from the search.

Adds a challenge spec to the game, so setup() removes it first (gameboard.remove_extra_spec);
a seed run removes it too. setup() also unenrolls the video's team, so the game center counts
the five seeded teams, as the narration says."""

import importlib.util
from pathlib import Path

from demo_videos import seeding

REUSES = ["gameboard/scenes/scoreboard.py"]  # show_only_game() is loaded from it: in the footage fingerprint

_spec = importlib.util.spec_from_file_location("gameboard_scoreboard", Path(__file__).with_name("scoreboard.py"))
_scoreboard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_scoreboard)
show_only_game = _scoreboard.show_only_game

#: The seeded game (seed/gameboard.py GAME_NAME): a stack can have games of its own, listed first.
GAME = "Brightwater Skills Day"
EXTRA = "Badge reader audit"
SPECS = ("Phishing triage", "Brightwater HMI forensics", "Historian log review")


def setup(demo, vars):
    gameboard = seeding.module("gameboard")
    s = seeding.app(vars["stack"], "gameboard", log=lambda m: None)
    gameboard.remove_extra_spec(s)
    gameboard.ensure_video_team(s, "none")  # the game center counts five teams
    page = demo.page
    page.reload(wait_until="load")
    show_only_game(demo)
    page.wait_for_timeout(1000)


def spec(page, name):
    return page.locator("app-challenge-spec-editor").filter(has_text=name)


def run(demo, vars):
    page = demo.page

    demo.beat("list")
    card = page.locator("app-game-card").filter(has_text=GAME)
    demo.hover(page.get_by_role("link", name="Games", exact=True), dwell_s=0.6)
    demo.hover(card.get_by_text("Skills Day", exact=True), dwell_s=1.0)
    demo.hover(card, dwell_s=0.6)
    demo.click(card)
    stat = page.locator("app-big-stat")
    with demo.hidden():
        demo.wait(stat.filter(has_text="Top Performance"), timeout_s=20)
        page.wait_for_load_state("networkidle")

    demo.beat("center")
    demo.hover(page.get_by_role("heading", name=GAME, level=1), dwell_s=0.6)
    demo.hover(stat.filter(has_text="Total teams"), dwell_s=0.7)
    demo.hover(stat.filter(has_text="Top Performance"), dwell_s=0.9)

    demo.beat("challenges")
    tab = page.get_by_role("link", name="Challenges (3)")
    demo.scroll(to=tab)
    demo.click(tab)
    with demo.hidden():
        demo.wait(spec(page, SPECS[2]), timeout_s=20)
    demo.scroll(to=spec(page, SPECS[1]).get_by_text("Points", exact=True))
    for name in ("Brightwater HMI forensics", "Historian log review"):
        demo.scroll(to=spec(page, name).locator("input").nth(1))
        demo.hover(spec(page, name).get_by_text(name, exact=True), dwell_s=0.5)
        demo.hover(spec(page, name).locator("input").nth(1), dwell_s=0.4)

    demo.beat("search")
    demo.scroll(to=page.get_by_role("button", name="Search"))
    demo.click(page.get_by_role("button", name="Search"))
    box = page.locator("app-spec-browser input#search-input")
    demo.type(box, "badge")
    result = page.locator("app-spec-browser .card").filter(has_text=EXTRA)
    with demo.hidden():
        demo.wait(result, timeout_s=20)
    demo.hover(result, dwell_s=0.6)
    demo.click(result, submits=True)

    demo.beat("added")
    demo.click(page.get_by_role("button", name="Edit"))
    if not demo.dry_run:
        added = spec(page, EXTRA)
        with demo.hidden():
            demo.wait(added, timeout_s=20)
        demo.scroll(to=added, center=True)  # not on the bottom edge
        demo.hover(added.get_by_text(EXTRA, exact=True), dwell_s=0.6)
        with demo.keep():
            demo.hover(added.locator("input").nth(1), dwell_s=1.2)
