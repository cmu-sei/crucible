"""platform / gameboard-scoreboard: the admin on the game's scoreboard, with SOC Day Shift
fourth of six (the Gameboard video's scoreboard.py, whose setup() this script loads from that
file; REUSES puts it in this video's content hash).

setup() also opens the game and its Scoreboard tab off camera. In scoreboard.py the team list
and the team's detail come first (beats this video cuts), and the cut left their last screen
dissolving into the scoreboard at the start of the scene."""

import importlib.util
from pathlib import Path

REUSES = ["gameboard/scenes/scoreboard.py"]

_spec = importlib.util.spec_from_file_location(
    "gameboard_scoreboard", Path(__file__).resolve().parents[2] / "gameboard" / "scenes" / "scoreboard.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
TEAM = _src.TEAM


def board(page):
    return page.locator("table").filter(has_text="CUMULATIVE TIME")


def setup(demo, vars):
    _src.setup(demo, vars)
    page = demo.page
    page.get_by_role("link", name="Scoreboard", exact=True).click()
    demo.wait(board(page).get_by_text(TEAM, exact=True), timeout_s=20)
    page.wait_for_load_state("networkidle")
    board(page).get_by_text("Night Shift Analysts", exact=True).scroll_into_view_if_needed()
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page
    b = board(page)

    demo.beat("board")
    demo.hover(b.get_by_text("Melt Shop Responders", exact=True), dwell_s=0.8)
    demo.hover(b.get_by_text("Blue Furnace", exact=True), dwell_s=0.5)
    with demo.keep():
        demo.hover(b.get_by_text(TEAM, exact=True), dwell_s=1.2)
        demo.hover(b.get_by_text("Night Shift Analysts", exact=True), dwell_s=0.8)
