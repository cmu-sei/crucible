"""gameboard / scoreboard: the admin, in the game center's team list (SOC Day Shift playing,
200 points), opens the team's detail (its challenge timeline, session extension,
announcements), then the game's scoreboard (SOC Day Shift fourth of six).

setup() puts the video's team at "solved" with its name approved
(gameboard.ensure_video_team), and the admin's extra challenge on the board, then opens the
game center off camera: a cut from the game list into it read as a glitch (reviewer). The
Reports page is cut too (reviewer: it added little). """

from demo_videos import seeding

TEAM = "SOC Day Shift"

#: The seeded game (seed/gameboard.py GAME_NAME): a stack can have games of its own, listed first.
GAME = "Brightwater Skills Day"


def show_only_game(demo):
    """When the stack has games of its own (a dev stack's test games, say), search for the
    seeded one off camera, so the admin's game list shows its card alone, as in the video."""
    page = demo.page
    cards = page.locator("app-game-card")
    demo.wait(cards.filter(has_text=GAME), timeout_s=30)
    page.wait_for_load_state("networkidle")
    if cards.count() > 1:
        page.get_by_placeholder("Enter name", exact=False).fill(GAME)
        demo.wait(lambda: cards.count() == 1, timeout_s=10)


def setup(demo, vars):
    gameboard = seeding.module("gameboard")
    s = seeding.app(vars["stack"], "gameboard", log=lambda m: None)
    gameboard.add_extra_spec(s)
    gameboard.ensure_video_team(s, "solved", approved=True)
    page = demo.page
    page.reload(wait_until="load")
    show_only_game(demo)
    page.locator("app-game-card").filter(has_text=GAME).click()
    demo.wait(page.get_by_text(TEAM, exact=True).first, timeout_s=20)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page

    demo.beat("teams")
    row = page.locator("app-team-list-card, .team-list-card, li, div.card").filter(
        has=page.get_by_text(TEAM, exact=True)).last
    with demo.hidden():
        demo.wait(page.get_by_text(TEAM, exact=True).first, timeout_s=20)
        page.wait_for_load_state("networkidle")
    team = page.get_by_text(TEAM, exact=True).first
    demo.scroll(to=team)
    demo.hover(team, dwell_s=0.7)
    demo.hover(row.get_by_text("200 points", exact=False), dwell_s=0.8)

    demo.beat("detail")
    demo.click(team)
    modal = page.locator(".modal-content")
    timeline = modal.get_by_role("heading", name="Timeline")
    with demo.hidden():
        demo.wait(timeline, timeout_s=20)
    demo.hover(modal.get_by_text("Brightwater HMI forensics", exact=True), dwell_s=1.0)
    demo.hover(modal.get_by_role("button", name="Extend"), dwell_s=0.6)
    demo.scroll(to=modal.get_by_role("button", name="Announce"))
    demo.hover(modal.get_by_role("button", name="Announce"), dwell_s=0.6)
    demo.key("Escape")  # the modal's OK button sits below the fold
    with demo.hidden():
        demo.wait(lambda: modal.count() == 0, timeout_s=10)

    demo.beat("board")
    tab = page.get_by_role("link", name="Scoreboard", exact=True)
    demo.scroll(to=page.locator("app-big-stat").filter(has_text="Top Performance"))
    demo.click(tab)
    board = page.locator("table").filter(has_text="CUMULATIVE TIME")
    with demo.hidden():
        demo.wait(board.get_by_text(TEAM, exact=True), timeout_s=20)
    demo.scroll(to=board.get_by_text("Night Shift Analysts", exact=True))
    demo.hover(board.get_by_text("Melt Shop Responders", exact=True), dwell_s=0.6)
    with demo.keep():
        demo.hover(board.get_by_text(TEAM, exact=True), dwell_s=1.2)
