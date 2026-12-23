"""gameboard / join: soc-2 opens the skills day, enrolls, and joins the captain's team with
its team-up code. The team shows "SOC Day Shift": the enroll scene says an admin approves the
name, so here it's already approved (saying it's pending again would repeat that).

setup() puts the video's team at "captain" (soc-1 enrolled alone, the name approved) and
generates a fresh code (gameboard.invite_code), which run() types."""

from demo_videos import seeding

TEAM = "SOC Day Shift"


def setup(demo, vars):
    gameboard = seeding.module("gameboard")
    s = seeding.app(vars["stack"], "gameboard", log=lambda m: None)
    captain = gameboard.ensure_video_team(s, "captain", approved=True)
    vars["code"] = gameboard.invite_code(s, captain)
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(page.locator(".hover-wrapper").first, timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page
    enroll = page.locator("app-player-enroll")

    demo.beat("redeem")
    demo.hover(page.locator(".hover-wrapper").first, dwell_s=0.6)
    demo.click(page.get_by_role("button", name="Open Game"))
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
