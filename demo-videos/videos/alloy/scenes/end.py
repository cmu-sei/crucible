"""alloy / end: SOC Analyst 1 opens the template's page, where their event is active, and
ends it (End Event, then the confirmation). The page shows Status: Ending while Caster
destroys the range and Alloy deletes the view copy (about 12 s, cut), then offers Launch
again; History lists the launch as Ended.

Needs an active event of soc-1's: the launch scene leaves one; run alone, setup() launches
one through the API. Ending leaves the event's Steamfitter scenario "ended": the next take's
setup (and every seed run) deletes it."""

from demo_videos import seeding


def status(page):
    return page.locator("h3").filter(has_text="Status:")


def setup(demo, vars):
    alloy = seeding.module("alloy")
    s = seeding.app(vars["stack"], "alloy", log=lambda m: None)
    alloy.active_event(vars["stack"], s, "soc-1")
    page = demo.page
    page.goto(page.url.split("#")[0].rstrip("/").rsplit("/templates", 1)[0] + f"/templates/{alloy.TEMPLATE_ID}",
              wait_until="load")
    page.get_by_role("button", name="End Event").wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page
    live = not demo.dry_run

    demo.beat("end")
    demo.hover(page.locator("label.duration-label, label.duration-label-warn").first, dwell_s=1.5)
    end = page.get_by_role("button", name="End Event")
    demo.click(end)
    dialog = page.get_by_role("dialog")
    demo.wait(dialog)
    demo.hover(dialog.get_by_text("Are you sure", exact=False), dwell_s=0.8)
    confirm = dialog.get_by_role("button").filter(has_text="Yes").or_(
        dialog.get_by_role("button").filter(has_text="Confirm")).or_(
        dialog.get_by_role("button").filter(has_text="OK"))
    if live:
        demo.click(confirm.first, submits=True)
        demo.wait(page.get_by_text("Status: Ending", exact=True), timeout_s=3)
        demo.hover(status(page), dwell_s=1.5)
    else:
        demo.click(dialog.get_by_role("button").filter(has_text="No").or_(
            dialog.get_by_role("button").filter(has_text="Cancel")).first)

    demo.beat("ended")
    if live:
        launch = page.get_by_role("button", name="Launch", exact=True)
        with demo.hidden():
            demo.wait(launch, timeout_s=120)
            page.wait_for_timeout(800)
        demo.hover(launch, dwell_s=0.8)
    demo.click(page.get_by_text("History", exact=True))
    if live:
        demo.wait(page.get_by_role("row").filter(has_text="Ended").first)
        ended = page.get_by_role("row").filter(has_text="Ended").first
        # walk the row's columns (who, status, when): a still pointer here reads as a freeze
        with demo.keep():
            demo.hover(ended.get_by_role("cell").nth(0), dwell_s=0.9)
            demo.hover(ended.get_by_text("Ended", exact=True), dwell_s=0.9)
            demo.hover(ended.get_by_role("cell").nth(2), dwell_s=0.9)
            demo.hover(ended.get_by_role("cell").nth(3), dwell_s=1.0)
